"""Stage 7, so far: the registered plan for the switch-off drill and the go/no-go record. The drill has no program yet."""

from __future__ import annotations

from . import ROOT, VERSION_3, GovernanceError, __version__
from .record import put, read_json
from .stage4 import file_hash


def load_plan(agent_id: str) -> dict | None:
    """The plan, after checking that neither it nor the files it names changed since it was committed."""
    folder = ROOT / "drill" / agent_id
    if not (folder / "registration.json").exists():
        return None
    plan, registration = read_json(folder / "plan.json"), read_json(folder / "registration.json")
    if file_hash(folder / "plan.json") != registration["plan_sha256"]:
        raise GovernanceError(f"drill/{agent_id}/plan.json changed after it was registered. Record the change as a deviation instead.")
    for name, expected in plan["files"].items():
        if file_hash(ROOT / name) != expected:
            raise GovernanceError(f"{name} changed after the drill plan was registered.")
    return {"plan": plan, "registration": registration}


def run(record: dict, definition: dict) -> None:
    """Skips systems that have no registered drill plan."""
    agent_id = VERSION_3.get(definition["system"]["id"])
    loaded = load_plan(agent_id) if agent_id else None
    if loaded is None:
        return
    put(record, "drill", {**loaded, "results": None}, status="partial", engine="underwritten", engine_version=__version__, mode="authored")
