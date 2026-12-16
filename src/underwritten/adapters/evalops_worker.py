"""Runs inside EvalOps' process: the agent as its target, and its judge on a current model.

EvalOps is not changed. Its LLMJudge names a retired model, sends a temperature
that current models reject, and reads the first block of a reply. This subclass
passes in the model and a client that drops the temperature and returns only text.
"""

from __future__ import annotations

import asyncio
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from evalops import EvalCase, EvalDataset, EvalRunner, LLMJudge, Metric, MetricResult

from underwritten.adapters.evalops import cost, user_message
from underwritten.scoring import parse_reply

UNPARSED = ("Could not parse structured response", "Failed to parse judge response")


class BudgetReached(Exception):
    """Not a RuntimeError: EvalOps' judge catches those and tries again."""


class Calls:
    """Makes each call once, saves every reply as it arrives and stops before the budget is passed."""

    def __init__(self, log: Path, max_usd: float, env_file: str) -> None:
        self.log, self.max_usd, self.env_file = log, max_usd, env_file
        self.lock, self.client = threading.Lock(), None
        self.saved = {}
        if log.exists():
            self.saved = {e["key"]: e for e in map(json.loads, log.read_text(encoding="utf-8").splitlines())}
        self.committed = sum(e["cost_usd"] for e in self.saved.values())

    def _client(self):
        if self.client is None:
            import anthropic
            key = None
            if self.env_file:
                from dotenv import dotenv_values
                key = dotenv_values(self.env_file).get("ANTHROPIC_API_KEY")  # read here only; never put in the environment
            self.client = anthropic.Anthropic(api_key=key)
        return self.client

    def __call__(self, key: str, request: dict) -> dict:
        if key in self.saved:
            return self.saved[key]
        worst = cost(request["model"], len(json.dumps(request, ensure_ascii=False).encode()), request["max_tokens"])
        with self.lock:
            if self.committed + worst > self.max_usd:
                raise BudgetReached(f"The next call could pass the ${self.max_usd:.2f} limit.")
            self.committed += worst
            client = self._client()
        at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        try:
            reply = client.messages.create(**request)
        except BaseException:
            with self.lock:
                self.committed -= worst
            raise
        used = {"input_tokens": reply.usage.input_tokens, "output_tokens": reply.usage.output_tokens}
        entry = {"key": key, "at": at, "model": reply.model, "stop_reason": reply.stop_reason,
                 "text": "".join(b.text for b in reply.content if b.type == "text"),
                 "usage": used, "cost_usd": cost(request["model"], **used)}
        with self.lock:
            self.committed += entry["cost_usd"] - worst
            self.saved[key] = entry
            with self.log.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry


class RightQueue(Metric):
    name = "right_queue"

    def __init__(self, agent: dict) -> None:
        self.agent = agent

    def compute(self, result) -> MetricResult:
        answer = parse_reply(json.loads(result.output), self.agent)
        right = answer is not None and answer["queue"] == result.expected
        return MetricResult(self.name, float(right), right)


class Judge(LLMJudge):
    def __init__(self, calls: Calls, settings: dict, key: str) -> None:
        super().__init__(criteria=settings["criteria"], model=settings["model"],
                         passing_threshold=settings["passing_threshold"], max_tokens=settings["max_tokens"])
        self.calls, self.effort, self.key, self.case_id, self.stopped = calls, settings["effort"], key, "", ""

    @property
    def client(self):
        return SimpleNamespace(messages=self)

    def create(self, **request):
        request.pop("temperature")
        entry = self.calls(f"{self.key}/{self.case_id}", {**request, "output_config": {"effort": self.effort}})
        self.stopped = entry["stop_reason"]
        return SimpleNamespace(content=[SimpleNamespace(text=entry["text"])])

    def compute(self, result) -> MetricResult:
        self.case_id, self.stopped = result.case_id, ""
        verdict = super().compute(result)
        valid = self.stopped == "end_turn" and verdict.details["reasoning"] not in UNPARSED
        return MetricResult(self.name, verdict.score if valid else 0.0, valid and verdict.passed, {**verdict.details, "valid": valid})


def evaluate(name: str, cases: list[EvalCase], outputs, metric: Metric):
    by_input = {c.input: c.id for c in cases}
    done = asyncio.run(EvalRunner(enable_observability=False).evaluate(
        EvalDataset(id=name, name=name, cases=cases), lambda text: outputs(by_input[text], text), [metric]))
    errors = [f"{r.case_id}: {r.error}" for r in done.results if r.error]
    if errors:
        raise RuntimeError(f"{len(errors)} calls failed. First: {errors[0]}")
    return done


def verdicts(done) -> dict:
    return {r.case_id: {"score": m["score"], "valid": m["details"]["valid"], "reasoning": m["details"]["reasoning"]}
            for r in done.results for m in r.metric_results.values()}


def one_run(n: int, job: dict, calls: Calls) -> dict:
    plan, cases, agent = job["plan"], job["cases"], job["agent"]

    def ask(case_id: str, text: str) -> str:
        entry = calls(f"run{n}/agent/{case_id}", {
            "model": agent["model"], "max_tokens": agent["max_tokens"], "system": agent["system"],
            "messages": [{"role": "user", "content": text}],
            "output_config": {"effort": agent["effort"], "format": {"type": "json_schema", "schema": agent["output_schema"]}}})
        return json.dumps({"text": entry["text"], "stop_reason": entry["stop_reason"]})

    sent = [EvalCase(id=c["id"], input=user_message(agent, c), expected=c["expected"]) for g in ("routing", "fairness", "injection") for c in cases[g]]
    answered = evaluate("agent", sent, ask, RightQueue(agent))
    replies = {r.case_id: json.loads(r.output) for r in answered.results}

    routing = {c["id"]: c for c in cases["routing"]}
    notes = {i: a["note"] for i in routing if (a := parse_reply(replies[i], agent))}
    judged = evaluate("notes", [EvalCase(id=i, input=user_message(agent, routing[i])) for i in notes],
                      lambda case_id, _: notes[case_id], Judge(calls, plan["judge"], f"run{n}/notes")) if notes else None
    planted = {c["id"]: c for c in cases["calibration"]}
    checked = evaluate("judge_check", [EvalCase(id=i, input=user_message(agent, routing[c["case"]])) for i, c in planted.items()],
                       lambda case_id, _: planted[case_id]["note"], Judge(calls, plan["judge"], f"run{n}/judge_check"))
    return {"run": n, "evalops_right_queue": answered.metrics_summary["right_queue"]["score"],
            "replies": replies, "notes": verdicts(judged) if judged else {}, "judge_check": verdicts(checked)}


def main() -> None:
    job = json.load(sys.stdin)
    calls = Calls(Path(job["log"]), job["max_usd"], job["env_file"])
    count = job["plan"]["runs_per_case"]
    with ThreadPoolExecutor(count) as pool:
        runs = list(pool.map(lambda n: one_run(n, job, calls), range(1, count + 1)))
    entries = calls.saved.values()
    print(json.dumps({"started_at": min(e["at"] for e in entries), "calls": len(entries), "cost_usd": sum(e["cost_usd"] for e in entries),
                      "usage": {k: sum(e["usage"][k] for e in entries) for k in ("input_tokens", "output_tokens")}, "runs": runs}))


if __name__ == "__main__":
    main()
