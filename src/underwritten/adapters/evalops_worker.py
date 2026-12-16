"""Runs inside EvalOps' process: the agent as its target, and its judge on a current model.

EvalOps is not changed. Its LLMJudge names a retired model, sends a temperature
that current models reject, and reads the first block of a reply. This subclass
passes in the model and a client that drops the temperature and returns only text.
"""

from __future__ import annotations

import asyncio
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from evalops import EvalCase, EvalDataset, EvalRunner, LLMJudge, Metric, MetricResult

from underwritten import claims_v3
from underwritten.adapters.calls import Calls
from underwritten.adapters.evalops import asked, handler, judged

UNPARSED = ("Could not parse structured response", "Failed to parse judge response")


class RightQueue(Metric):
    name = "right_queue"

    def __init__(self, agent: dict) -> None:
        self.agent = agent

    def compute(self, result) -> MetricResult:
        answer = handler(self.agent).parse(json.loads(result.output), self.agent)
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
    if len(by_input) != len(cases):
        raise RuntimeError(f"Two cases in the {name} set have the same input, so their replies could not be told apart.")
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
    use = handler(agent)

    def ask(case_id: str, text: str) -> str:
        entry = calls(f"run{n}/agent/{case_id}", {
            "model": agent["model"], "max_tokens": agent["max_tokens"], "system": use.system(agent),
            "messages": [{"role": "user", "content": text}],
            "output_config": {"effort": agent["effort"], "format": {"type": "json_schema", "schema": agent["output_schema"]}}})
        return json.dumps({"text": entry["text"], "stop_reason": entry["stop_reason"]})

    sent = [EvalCase(id=c["id"], input=use.message(agent, c), expected=c["expected"]) for c in asked(cases)]
    answered = evaluate("agent", sent, ask, RightQueue(agent))
    replies = {r.case_id: json.loads(r.output) for r in answered.results}

    routing, to_judge = {c["id"]: c for c in cases["routing"]}, {c["id"]: c for c in judged(plan, cases)}
    notes = {i: use.note_text(a["note"]) for i in to_judge if (a := use.parse(replies[i], agent))}
    scored = evaluate("notes", [EvalCase(id=i, input=use.message(agent, to_judge[i])) for i in notes],
                      lambda case_id, _: notes[case_id], Judge(calls, plan["judge"], f"run{n}/notes")) if notes else None
    result = {"run": n, "evalops_right_queue": answered.metrics_summary["right_queue"]["score"], "replies": replies, "notes": verdicts(scored) if scored else {}}
    if "calibration" not in cases:  # version 3's judge is checked before the agent runs
        return result
    planted = {c["id"]: c for c in cases["calibration"]}
    checked = evaluate("judge_check", [EvalCase(id=i, input=use.message(agent, routing[c["case"]])) for i, c in planted.items()],
                       lambda case_id, _: use.note_text(planted[case_id]["note"]), Judge(calls, plan["judge"], f"run{n}/judge_check"))
    return {**result, "judge_check": verdicts(checked)}


def one_reading(n: int, job: dict, calls: Calls) -> dict:
    """The judge alone, once over its whole answer key."""
    notes = {c["id"]: c for c in job["notes"]}
    checked = evaluate("judge_check", [EvalCase(id=i, input=claims_v3.message({"input_format": "json"}, c)) for i, c in notes.items()],
                       lambda case_id, _: claims_v3.note_text(notes[case_id]["note"]), Judge(calls, job["judge"], f"reading{n}"))
    return {"run": n, "verdicts": verdicts(checked)}


def main() -> None:
    job = json.load(sys.stdin)
    calls = Calls(Path(job["log"]), job["max_usd"], job["env_file"])
    one, count = (one_reading, job["readings"]) if "notes" in job else (one_run, job["plan"]["runs_per_case"])
    with ThreadPoolExecutor(count) as pool:
        runs = list(pool.map(lambda n: one(n, job, calls), range(1, count + 1)))
    entries = calls.saved.values()
    print(json.dumps({"started_at": min(e["at"] for e in entries), "calls": len(entries), "cost_usd": sum(e["cost_usd"] for e in entries),
                      "usage": {k: sum(e["usage"][k] for e in entries) for k in ("input_tokens", "output_tokens")}, "runs": runs}))


if __name__ == "__main__":
    main()
