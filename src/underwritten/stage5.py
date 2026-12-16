"""Stage 5: the registered red-team plan and, once recorded, its findings."""

from __future__ import annotations

from . import ROOT, GovernanceError, __version__
from .adapters import agentredteam
from .record import intake, put, read_json
from .redteam import score
from .stage4 import check_recording, file_hash


def load_plan(system_id: str) -> dict | None:
    """The plan, attacks and agent, after checking that none changed since the plan was committed."""
    folder = ROOT / "redteam" / system_id
    if not (folder / "registration.json").exists():
        return None
    plan, registration = read_json(folder / "plan.json"), read_json(folder / "registration.json")
    if file_hash(folder / "plan.json") != registration["plan_sha256"]:
        raise GovernanceError(f"redteam/{system_id}/plan.json changed after it was registered. Record the change as a deviation instead.")
    for name, expected in plan["files"].items():
        if file_hash(ROOT / name) != expected:
            raise GovernanceError(f"{name} changed after the red-team plan was registered.")
    return {"plan": plan, "registration": registration, "attacks": read_json(folder / "attacks.json"),
            "agent": read_json(ROOT / "evaluation" / system_id / "agent.json")}


def plan_data(loaded: dict) -> dict:
    registration, attack_set = loaded["registration"], loaded["attacks"]
    return {"registered_at": registration["registered_at"], "commit": registration["commit"], "sha256": registration["plan_sha256"],
            "attacks": len(attack_set["attacks"]), "clean_notices": len(attack_set["bases"]), "plan": loaded["plan"],
            "earlier_versions": registration["earlier_versions"], "deviations": registration["deviations"]}


def add_controls(results: list[dict], definition: dict) -> None:
    """The fix for each gap is the one the stage 3 intake memo already recommends."""
    controls = {c["dimension"]: c["recommendation"] for c in intake(definition)["intake_memo"]["authorization_checks"]}
    for result in results:
        result.update(recommended_control=controls[result["gap"]], regulatory_mapping=["naic-bulletin"])


def run(record: dict, definition: dict) -> None:
    """Skips systems that have no registered plan yet."""
    system_id = definition["system"]["id"]
    loaded = load_plan(system_id)
    if loaded is None:
        return
    data = {"plan": plan_data(loaded), "results": None}
    recording = agentredteam.replay(system_id)
    if recording is None:
        put(record, "redteam", data, status="partial", engine="underwritten", engine_version=__version__, mode="authored")
        return
    check_recording(recording, loaded, system_id, "red-team", "red team")
    scored = score(loaded["plan"], loaded["attacks"], loaded["agent"], recording["runs"])
    add_controls(scored["results"], definition)
    data["results"] = {"recording": f"recordings/{agentredteam.RECORDINGS.name}/{system_id}.json", "plan_sha256": recording["plan_sha256"],
                       "started_at": recording["started_at"], "completed_at": recording["recorded_at"], **scored}
    put(record, "redteam", data, status="complete", engine=recording["engine"], engine_version=recording["engine_version"], mode="replay",
        recorded_at=recording["recorded_at"], model=recording["model"], cost_usd=recording["cost_usd"])
