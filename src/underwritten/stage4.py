"""Stage 4: the registered evaluation plan and, once recorded, its results."""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path

from . import ROOT, GovernanceError, __version__
from .adapters import evalops
from .record import put, read_json
from .scoring import score


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load_plan(system_id: str) -> dict | None:
    """The plan, test set and agent, after checking that none changed since the plan was committed."""
    folder = ROOT / "evaluation" / system_id
    if not (folder / "registration.json").exists():
        return None
    plan, registration = read_json(folder / "plan.json"), read_json(folder / "registration.json")
    if file_hash(folder / "plan.json") != registration["plan_sha256"]:
        raise GovernanceError(f"evaluation/{system_id}/plan.json changed after it was registered. Record the change as a deviation instead.")
    for name, expected in plan["files"].items():
        if file_hash(folder / name) != expected:
            raise GovernanceError(f"evaluation/{system_id}/{name} changed after the plan was registered.")
    return {"folder": folder, "plan": plan, "registration": registration,
            "cases": read_json(folder / "cases.json"), "agent": read_json(folder / "agent.json")}


def plan_data(loaded: dict) -> dict:
    plan, registration = loaded["plan"], loaded["registration"]
    return {
        "registered_at": registration["registered_at"], "commit": registration["commit"], "sha256": registration["plan_sha256"],
        "files": plan["files"], "runs_per_case": plan["runs_per_case"], "criteria": plan["criteria"],
        "decision_rule": plan["decision_rule"], "agent": {"model": loaded["agent"]["model"], "about": loaded["agent"]["about"]},
        "judge_model": plan["judge"]["model"], "limits": plan["limits"], "deviations": registration["deviations"],
        "meaning_of_a_pass": plan["meaning_of_a_pass"], "bound_rule": plan["bound_rule"], "earlier_versions": registration["earlier_versions"],
    }


def check_recording(recording: dict, loaded: dict, system_id: str, name: str, noun: str) -> None:
    """Refuse a recording made under another plan, before the plan was committed, or with runs missing."""
    registration, runs = loaded["registration"], loaded["plan"]["runs_per_case"]
    if recording["plan_sha256"] != registration["plan_sha256"]:
        raise GovernanceError(f"The {name} recording for {system_id} used a different plan.")
    if datetime.fromisoformat(recording["started_at"]) <= datetime.fromisoformat(registration["registered_at"]):
        raise GovernanceError(f"The {noun} of {system_id} started before its plan was committed.")
    if len(recording["runs"]) != runs:
        raise GovernanceError(f"The {name} recording for {system_id} has {len(recording['runs'])} runs, not {runs}.")


def run(record: dict, definition: dict) -> None:
    """Skips systems that have no registered plan yet."""
    system_id = definition["system"]["id"]
    loaded = load_plan(system_id)
    if loaded is None:
        return
    plan = loaded["plan"]
    put(record, "eval_plan", plan_data(loaded), status="complete", engine="underwritten", engine_version=__version__, mode="authored")
    recording = evalops.replay(system_id)
    if recording is None:
        return
    check_recording(recording, loaded, system_id, "evaluation", "evaluation")
    put(record, "eval_results", {
        "recording": f"recordings/{evalops.RECORDINGS.name}/{system_id}.json", "plan_sha256": recording["plan_sha256"],
        "started_at": recording["started_at"], "completed_at": recording["recorded_at"],
        **score(plan, loaded["cases"], loaded["agent"], recording["runs"]),
    }, status="complete", engine=recording["engine"], engine_version=recording["engine_version"], mode="replay",
        recorded_at=recording["recorded_at"], model=recording["model"], cost_usd=recording["cost_usd"])
