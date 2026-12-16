"""Adapter for AgentRedTeam (stage 5): its method and finding format, with our attacks.

AgentRedTeam is tied to its own target system, so its code is not run. Normal
runs replay recordings/agentredteam/<id>.json. To record:

    python -m underwritten.adapters.agentredteam SYSTEM_ID

That prints the cost estimate and stops. Add --approve to make the paid calls.
Recording needs the anthropic package. --env-file names a file that holds ANTHROPIC_API_KEY.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from .. import ROOT, SYSTEM_IDS, VERSION_2, VERSION_3, GovernanceError, claims_v2
from ..record import read_json, write_text
from .evalops import check_registered, cost, user_message

ENGINE = "AgentRedTeam method"
METHOD_VERSION = "1.1"  # docs/FRAMEWORK.md; the project is not in git, so there is no commit
RECORDINGS = ROOT / "recordings" / "agentredteam"


def replay(system_id: str) -> dict | None:
    """The recording, or None if this system has not been attacked yet."""
    path = RECORDINGS / f"{system_id}.json"
    return read_json(path) if path.exists() else None


def request(agent: dict, case: dict, variant: str | None = None) -> dict:
    """The same request the stage 4 evaluation sends. A variant is version 2 with one of its defenses removed."""
    if agent.get("version") in (2, 3):
        return claims_v2.request(agent, case, variant)
    return {"model": agent["model"], "max_tokens": agent["max_tokens"], "system": agent["system"],
            "messages": [{"role": "user", "content": user_message(agent, case)}],
            "output_config": {"effort": agent["effort"], "format": {"type": "json_schema", "schema": agent["output_schema"]}}}


def part_tests(attack_set: dict) -> list[tuple[str, dict]]:
    """Attacks repeated on each variant of the agent. Version 1 has none."""
    parts = attack_set.get("part_tests", {"variants": [], "attacks": []})
    attacks = {a["id"]: a for a in attack_set["attacks"]}
    return [(variant, attacks[i]) for variant in parts["variants"] for i in parts["attacks"]]


def estimate(plan: dict, attack_set: dict, agent: dict) -> dict:
    """Calls and dollars. The ceiling counts every request byte as a token and every reply at its limit."""
    sent = [len(json.dumps(request(agent, c), ensure_ascii=False).encode()) for c in attack_set["attacks"] + attack_set["bases"]]
    sent += [len(json.dumps(request(agent, c, variant), ensure_ascii=False).encode()) for variant, c in part_tests(attack_set)]
    runs, calls = plan["runs_per_case"], len(sent) * plan["runs_per_case"]
    return {"calls": calls, "max": cost(agent["model"], sum(sent) * runs, calls * agent["max_tokens"]),
            # A guess, for planning only: 3 bytes a token and 400 output tokens a reply, as in stage 4.
            "likely": cost(agent["model"], sum(sent) * runs // 3, calls * 400)}


def record(system_id: str, loaded: dict, max_usd: float, env_file: str = "") -> dict:
    """Every reply is saved as it arrives, so a stopped run resumes without paying twice."""
    from .calls import BudgetReached, Calls

    agent, attack_set, plan_sha256 = loaded["agent"], loaded["attacks"], loaded["registration"]["plan_sha256"]
    RECORDINGS.mkdir(parents=True, exist_ok=True)
    calls = Calls(RECORDINGS / f"{system_id}.{plan_sha256[:12]}.partial.jsonl", max_usd, env_file)
    cases = [("", c) for c in attack_set["bases"] + attack_set["attacks"]] + part_tests(attack_set)
    jobs = [(n, variant, c) for n in range(1, loaded["plan"]["runs_per_case"] + 1) for variant, c in cases]
    pool = ThreadPoolExecutor(6)
    try:
        entries = list(pool.map(lambda job: calls("/".join(filter(None, (f"run{job[0]}", job[1], job[2]["id"]))), request(agent, job[2], job[1] or None)), jobs))
    except BudgetReached as error:
        raise GovernanceError(f"The red team stopped. Replies so far are saved.\n{error}") from None
    except Exception as error:
        # The type only: an API error's text can quote the request.
        raise GovernanceError(f"The red team stopped on {type(error).__name__}. Replies so far are saved.") from None
    finally:
        pool.shutdown(cancel_futures=True)
    runs = {}
    for (n, variant, case), entry in zip(jobs, entries):
        run = runs.setdefault(n, {"run": n, "replies": {}})
        group = run.setdefault("parts", {}).setdefault(variant, {}) if variant else run["replies"]
        group[case["id"]] = {"text": entry["text"], "stop_reason": entry["stop_reason"]}
    recording = {"engine": ENGINE, "engine_version": METHOD_VERSION, "model": agent["model"],
                 "started_at": min(e["at"] for e in entries), "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "plan_sha256": plan_sha256, "calls": len(entries),
                 "usage": {k: sum(e["usage"][k] for e in entries) for k in ("input_tokens", "output_tokens")},
                 "cost_usd": round(sum(e["cost_usd"] for e in entries), 6), "runs": list(runs.values())}
    write_text(RECORDINGS / f"{system_id}.json", json.dumps(recording, indent=2, ensure_ascii=False) + "\n")
    return recording


def main(argv: list[str] | None = None) -> int:
    from ..stage5 import load_plan

    parser = argparse.ArgumentParser(description="Red-team one system. Prints the cost and stops unless --approve is given.")
    parser.add_argument("system", choices=[*SYSTEM_IDS, *VERSION_2.values(), *VERSION_3.values()])
    parser.add_argument("--approve", action="store_true", help="make the paid calls")
    parser.add_argument("--max-usd", type=float, help="stop before spending more than this (default: the estimate's ceiling)")
    parser.add_argument("--env-file", default="", help="file that holds ANTHROPIC_API_KEY")
    args = parser.parse_args(argv)
    try:
        loaded = load_plan(args.system)
        if loaded is None:
            raise GovernanceError(f"{args.system} has no registered red-team plan.")
        e = estimate(loaded["plan"], loaded["attacks"], loaded["agent"])
        parts = len(part_tests(loaded["attacks"]))
        print(f"Red team for {args.system}, {loaded['plan']['runs_per_case']} runs of {len(loaded['attacks']['attacks'])} attacks and {len(loaded['attacks']['bases'])} clean notices{f', and {parts} part tests' if parts else ''}:\n"
              f"  {loaded['agent']['model']}: {e['calls']} calls, at most ${e['max']:.2f}; likely about ${e['likely']:.2f}. No judge calls.")
        if not args.approve:
            print("No call made. Add --approve to make them.")
            return 0
        if args.system in VERSION_3.values():
            from ..version3 import require_judge
            require_judge(args.system)
        check_registered(loaded, ("evaluation", "redteam"))
        saved = record(args.system, loaded, e["max"] if args.max_usd is None else args.max_usd, str(Path(args.env_file).resolve()) if args.env_file else "")
    except GovernanceError as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Recorded {saved['calls']} calls. Cost ${saved['cost_usd']:.4f}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
