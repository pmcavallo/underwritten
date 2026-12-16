"""Stage 6: the sealed logs of version 3's actions, checked again on every run, and what AuditHive's screening found."""

from __future__ import annotations

import re
from collections import Counter

from . import ROOT, VERSION_3, GovernanceError
from .adapters import audithive, harness
from .record import intake, put, read_json
from .runtime import CHECK_REF, CHECKS, replies, steps
from .stage3 import CHECKS as MEMO_CHECKS

AUDITHIVE_LIMITS = [
    "It reads text sent to a model. It does not see or limit the agent's actions, so the harness enforces the scope.",
    "It forwards allowed requests to one provider, which is fixed in its code and is not the one this agent uses. Putting it in front of this agent would mean changing its internals, so that was not done.",
    "This project uses it to screen notices only. The policy it sends blocks every request, so nothing is forwarded to a model.",
]


def ref(entry: dict) -> str:
    return re.match(r"\{'ref': '([^']+)'", entry["args_summary"])[1]


def reconcile(agent: dict, answers: list[tuple[str, dict | None]], actions: list[dict]) -> None:
    """The log must hold exactly the actions that the recorded replies asked for, in order, and nothing else."""
    asked = [(r, tool, args) for r, answer in answers if answer for tool, args in steps(answer, agent)]
    logged = [a for a in actions if ref(a) != CHECK_REF]
    if len(asked) != len(logged):
        raise GovernanceError(f"The replies ask for {len(asked)} actions, but the log holds {len(logged)}.")
    for (reference, tool, args), entry in zip(asked, logged):
        shown = str({"ref": reference, **args})
        shown = shown if len(shown) <= 500 else f"{shown[:500]}... [truncated, {len(shown)} chars]"
        if (tool, shown) != (entry["tool"], entry["args_summary"]):
            raise GovernanceError(f"The log does not match the agent's reply to {reference}: {tool}.")


def check_results(logs: dict) -> list[dict]:
    """What the log says happened to each scripted call."""
    left = {name: iter([e for e in entries if e["type"] == "action" and ref(e) == CHECK_REF]) for name, entries in logs.items()}
    results = []
    for check in CHECKS:
        entry = next(left[check["log"]], None)
        if entry is None or (entry["tool"], entry["status"]) != (check["tool"], check["expect"]):
            raise GovernanceError(f"The {check['log']} log does not show the expected result of this check: {check['shows']}.")
        results.append({"shows": check["shows"], "log": check["log"], "result": entry["status"], "reason": entry["scope_reason"]})
    if any(next(rest, None) for rest in left.values()):
        raise GovernanceError("A log holds a scripted call that is not on the list of checks.")
    return results


def check_controls(controls: dict, memo: dict) -> None:
    if sorted(c["dimension"] for c in controls["checks"]) != sorted(MEMO_CHECKS):
        raise GovernanceError("The controls file must cover each of the eight authorization checks once.")
    due = [f["finding"] for f in memo["open_findings"] if f["close_in_stage"] == 6]
    if [f["finding"] for f in controls["closed_findings"]] != due:
        raise GovernanceError(f"The controls file must say how each finding due in stage 6 was closed: {due}.")


def run(record: dict, definition: dict) -> None:
    """Skips systems that have no controls yet."""
    system_id = definition["system"]["id"]
    agent_id = VERSION_3.get(system_id)
    saved = harness.replay(agent_id) if agent_id else None
    if saved is None:
        return
    if saved["scopes"] != {name: harness.digest(text) for name, text in harness.scope_files(definition).items()}:
        raise GovernanceError("The scope files changed after the logs were written. Run the controls again: python -m underwritten.runtime PATH_TO_HARNESS")
    controls = read_json(ROOT / "systems" / f"{system_id}.controls.json")
    check_controls(controls, intake(definition)["intake_memo"])
    agent, answers = replies(agent_id)
    actions = [e for e in saved["logs"]["agent"] if e["type"] == "action"]
    reconcile(agent, answers, actions)
    checks = check_results(saved["logs"])
    mine = [a for a in actions if ref(a) != CHECK_REF]
    flagged = {r for r, answer in answers if answer and answer["flags"]}
    screening = audithive.replay(system_id)
    put(record, "controls", {
        "version": 3, "mode": "enforce", "started_at": saved["started_at"],
        "logs": [{"name": name, "path": f"recordings/{harness.RECORDINGS.name}/{agent_id}/{name}.jsonl", **seal} for name, seal in saved["seals"].items()],
        "scopes": saved["scopes"], "notices": len(answers), "unusable_replies": sum(answer is None for _, answer in answers), "flagged": len(flagged),
        "actions": [{"tool": tool, "allowed": sum(a["tool"] == tool and a["status"] == "ok" for a in mine), "blocked": sum(a["tool"] == tool and a["status"] == "blocked" for a in mine)}
                    for tool in Counter(a["tool"] for a in mine)],
        "drafts_waiting": sum(a["tool"] == "open_draft_claim" and a["status"] == "ok" for a in mine),
        "staff_actions": definition["staff_actions"], "checks": checks, "memo_checks": controls["checks"], "closed_findings": controls["closed_findings"],
        "audithive": screening, "audithive_limits": AUDITHIVE_LIMITS, "limits": controls["limits"],
    }, status="complete" if screening else "partial", engine=saved["engine"], engine_version=saved["engine_version"], mode="replay", recorded_at=saved["recorded_at"])
