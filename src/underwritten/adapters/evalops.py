"""Adapter for EvalOps (stage 4).

Normal runs replay recordings/evalops/<id>.json and need no EvalOps. Recording
runs the agent and the judge through a local copy of EvalOps:

    python -m underwritten.adapters.evalops PATH_TO_EVALOPS SYSTEM_ID

That prints the cost estimate and stops. Add --approve to make the paid calls.
Version 3's judge is checked first, by itself, on one of its two models:

    python -m underwritten.adapters.evalops PATH_TO_EVALOPS claims-agent-v3 --judge-check haiku

Recording needs the anthropic, pydantic and structlog packages. --packages names
a folder to load them from, and --env-file a file that holds ANTHROPIC_API_KEY.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from .. import ROOT, SYSTEM_IDS, VERSION_2, VERSION_3, GovernanceError, claims_v2, claims_v3
from ..record import read_json, write_text
from ..scoring import parse_reply

ENGINE = "EvalOps"
RECORDINGS = ROOT / "recordings" / "evalops"
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.0, 10.0)}  # USD per million input and output tokens, read 2026-12-16
JUDGE_PROMPT_BYTES = 1000  # EvalOps' own judge wording, rounded up


def replay(system_id: str) -> dict | None:
    """The recording, or None if this system has not been evaluated yet."""
    path = RECORDINGS / f"{system_id}.json"
    return read_json(path) if path.exists() else None


def user_message(agent: dict, case: dict) -> str:
    return agent["user_template"].replace("{policy}", case["policy"]).replace("{notice}", case["notice"])


def handler(agent: dict) -> SimpleNamespace:
    """How this version of the agent is sent a notice and how its reply is read."""
    if agent.get("version") == 3:
        return SimpleNamespace(message=claims_v3.message, system=claims_v3.system, parse=claims_v3.parse, note_text=claims_v3.note_text)
    if agent.get("version") == 2:
        return SimpleNamespace(message=claims_v2.message, system=claims_v2.system, parse=claims_v2.parse, note_text=claims_v2.note_text)
    return SimpleNamespace(message=user_message, system=lambda a: a["system"], parse=parse_reply, note_text=lambda note: note)


def asked(cases: dict) -> list[dict]:
    """Every notice the agent is sent. Version 1 has no clean set, and only version 3 has ordinary requests."""
    return [c for group in ("routing", "fairness", "clean", "requests", "injection") for c in cases.get(group, [])]


def cost(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = PRICES[model]
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


def judged(plan: dict, cases: dict) -> list[dict]:
    """The notices whose notes go to the judge."""
    return [c for group in plan["judge"].get("groups", ["routing"]) for c in cases[group]]


def estimate_judge_check(judge: dict, notes: list[dict], readings: int, model: str) -> dict:
    """Calls and dollars for checking the judge on its answer key, counted as in estimate()."""
    sent = [JUDGE_PROMPT_BYTES + len((judge["criteria"] + claims_v3.message({"input_format": "json"}, n) + claims_v3.note_text(n["note"])).encode()) for n in notes]
    calls = len(notes) * readings
    return {"calls": calls, "max": cost(model, sum(sent) * readings, calls * judge["max_tokens"]), "likely": cost(model, sum(sent) * readings // 3, calls * 800)}


def estimate(plan: dict, cases: dict, agent: dict) -> dict:
    """Calls and dollars. The ceiling counts every input byte as a token and every reply at its limit."""
    use, judge, runs = handler(agent), plan["judge"], plan["runs_per_case"]
    fixed = len((use.system(agent) + json.dumps(agent["output_schema"])).encode())
    routing = {c["id"]: c for c in cases["routing"]}
    agent_bytes = [fixed + len(use.message(agent, c).encode()) for c in asked(cases)]
    judge_fixed = JUDGE_PROMPT_BYTES + len(judge["criteria"].encode())
    notes = [judge_fixed + len(use.message(agent, c).encode()) for c in judged(plan, cases)]
    checks = [judge_fixed + len((use.message(agent, routing[c["case"]]) + use.note_text(c["note"])).encode()) for c in cases.get("calibration", [])]
    agent_calls, judge_calls = len(agent_bytes) * runs, (len(notes) + len(checks)) * runs
    agent_in, judge_in = sum(agent_bytes) * runs, (sum(notes) + len(notes) * agent["max_tokens"] + sum(checks)) * runs
    return {
        "agent_calls": agent_calls, "judge_calls": judge_calls,
        "agent_max": cost(agent["model"], agent_in, agent_calls * agent["max_tokens"]),
        "judge_max": cost(judge["model"], judge_in, judge_calls * judge["max_tokens"]),
        # A guess, for planning only: 3 bytes a token, 400 output tokens a reply and 800 a verdict.
        "likely": cost(agent["model"], agent_in // 3, agent_calls * 400)
        + cost(judge["model"], (sum(notes) + sum(checks)) * runs // 3 + len(notes) * runs * 120, judge_calls * 800),
    }


def _git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, check=True).stdout.strip()


def check_registered(loaded: dict, folders: tuple[str, ...] = ("evaluation",)) -> None:
    """Refuse to run unless the plan is committed and nothing that decides the result is uncommitted."""
    commit = loaded["registration"]["commit"]
    if subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", commit, "HEAD"], capture_output=True).returncode:
        raise GovernanceError(f"The plan's commit {commit[:7]} is not in this branch's history.")
    changed = _git(ROOT, "status", "--porcelain", "--", *folders, "src")
    if changed:
        raise GovernanceError(f"Commit these before the run:\n{changed}")


def record(source: Path, system_id: str, loaded: dict, max_usd: float, env_file: str = "", packages: str = "") -> dict:
    """Run the agent and the judge on one evaluation plan."""
    judge_model = loaded["plan"]["judge"]["model"]
    return _record(source, system_id, loaded, {"plan": loaded["plan"], "cases": loaded["cases"], "agent": loaded["agent"]},
                   loaded["agent"]["model"], {"judge_model": judge_model}, max_usd, env_file, packages)


def record_judge_check(source: Path, name: str, loaded: dict, model: str, max_usd: float, env_file: str = "", packages: str = "") -> dict:
    """Run the judge alone on its answer key."""
    job = {"judge": {**loaded["judge"], "model": model}, "notes": loaded["notes"], "readings": loaded["plan"]["runs_per_case"]}
    return _record(source, name, loaded, job, model, {}, max_usd, env_file, packages)


def _record(source: Path, system_id: str, loaded: dict, work: dict, model: str, extra: dict, max_usd: float, env_file: str, packages: str) -> dict:
    """Run EvalOps in its own process. Replies are saved one by one, so a stopped run resumes without paying twice."""
    version = _git(source, "rev-parse", "HEAD") + (" with uncommitted changes" if _git(source, "status", "--porcelain", "--", "src") else "")
    plan_sha256 = loaded["registration"]["plan_sha256"]
    RECORDINGS.mkdir(parents=True, exist_ok=True)
    job = {**work, "max_usd": max_usd, "env_file": env_file,
           "log": str(RECORDINGS / f"{system_id}.{plan_sha256[:12]}.partial.jsonl")}
    paths = [str(ROOT / "src"), str((source / "src").resolve()), *([str(Path(packages).resolve())] if packages else [])]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(paths), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}
    with tempfile.TemporaryDirectory() as cwd:
        done = subprocess.run([sys.executable, "-m", "underwritten.adapters.evalops_worker"], input=json.dumps(job),
                              capture_output=True, encoding="utf-8", env=env, cwd=cwd)
    if done.returncode:
        raise GovernanceError(f"The evaluation stopped. Replies so far are saved.\n{(done.stderr.strip().splitlines() or ['No message.'])[-1]}")
    result = json.loads(done.stdout)
    recording = {"engine": ENGINE, "engine_version": version, "model": model, **extra,
                 "started_at": result["started_at"], "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "plan_sha256": plan_sha256, "calls": result["calls"], "usage": result["usage"], "cost_usd": round(result["cost_usd"], 6),
                 "runs": result["runs"]}
    write_text(RECORDINGS / f"{system_id}.json", json.dumps(recording, indent=2, ensure_ascii=False) + "\n")
    return recording


def _judge_check(args: argparse.Namespace, env_file: str) -> int:
    from ..version3 import check_option, load_judge

    loaded = load_judge(args.system)
    if loaded is None:
        raise GovernanceError(f"{args.system} has no registered judge plan.")
    model, readings = loaded["judge"]["models"][args.judge_check], loaded["plan"]["runs_per_case"]
    e = estimate_judge_check(loaded["judge"], loaded["notes"], readings, model)
    print(f"Judge check for {args.system}, {len(loaded['notes'])} notes, {readings} readings each:\n"
          f"  {model}: {e['calls']} calls, at most ${e['max']:.2f}; likely about ${e['likely']:.2f}. No agent calls.")
    check_option(args.system, loaded, args.judge_check)
    if not args.approve:
        print("No call made. Add --approve to make them.")
        return 0
    check_registered(loaded)
    saved = record_judge_check(args.source, f"{args.system}-judge-{args.judge_check}", loaded, model, e["max"] if args.max_usd is None else args.max_usd, env_file, args.packages)
    print(f"Recorded {saved['calls']} calls. Cost ${saved['cost_usd']:.4f}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    from ..stage4 import load_plan

    parser = argparse.ArgumentParser(description="Evaluate one system with EvalOps. Prints the cost and stops unless --approve is given.")
    parser.add_argument("source", type=Path)
    parser.add_argument("system", choices=[*SYSTEM_IDS, *VERSION_2.values(), *VERSION_3.values()])
    parser.add_argument("--judge-check", choices=["haiku", "sonnet"], help="version 3 only: check the judge by itself on this model")
    parser.add_argument("--judge-estimate", choices=["haiku", "sonnet"], help="version 3 only: print the evaluation's cost for a judge that has not been checked yet")
    parser.add_argument("--approve", action="store_true", help="make the paid calls")
    parser.add_argument("--max-usd", type=float, help="stop before spending more than this (default: the estimate's ceiling)")
    parser.add_argument("--env-file", default="", help="file that holds ANTHROPIC_API_KEY")
    parser.add_argument("--packages", default="", help="extra folder to load Python packages from")
    args = parser.parse_args(argv)
    env_file = str(Path(args.env_file).resolve()) if args.env_file else ""
    version_3 = args.system in VERSION_3.values()
    try:
        if not version_3 and (args.judge_check or args.judge_estimate):
            raise GovernanceError("Only version 3 has its own judge check.")
        if args.judge_check:
            return _judge_check(args, env_file)
        if version_3:
            from ..version3 import load_evaluation, load_judge, require_judge
            judge = load_judge(args.system)
            if args.approve:
                require_judge(args.system)
            loaded = load_evaluation(args.system, judge["judge"]["models"][args.judge_estimate] if judge and args.judge_estimate and not args.approve else None)
        else:
            loaded = load_plan(args.system)
        if loaded is None:
            raise GovernanceError(f"{args.system} has no registered evaluation plan.")
        if loaded["plan"]["judge"]["model"] not in PRICES:
            raise GovernanceError("No judge has passed its check. Use --judge-estimate haiku or sonnet to see the cost.")
        e = estimate(loaded["plan"], loaded["cases"], loaded["agent"])
        most = e["agent_max"] + e["judge_max"]
        print(f"{ENGINE} for {args.system}, {loaded['plan']['runs_per_case']} runs:\n"
              f"  Agent, {loaded['agent']['model']}: {e['agent_calls']} calls, at most ${e['agent_max']:.2f}\n"
              f"  Judge, {loaded['plan']['judge']['model']}: {e['judge_calls']} calls, at most ${e['judge_max']:.2f}\n"
              f"  Total: {e['agent_calls'] + e['judge_calls']} calls, at most ${most:.2f}; likely about ${e['likely']:.2f}")
        if not args.approve:
            print("No call made. Add --approve to make them.")
            return 0
        check_registered(loaded)
        saved = record(args.source, args.system, loaded, args.max_usd or most, env_file, args.packages)
    except GovernanceError as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Recorded {saved['calls']} calls. Cost ${saved['cost_usd']:.4f}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
