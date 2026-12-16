"""The status of each version of an agent, and the results it must agree with."""

from __future__ import annotations

from . import ROOT, GovernanceError, __version__
from .record import put, read_json

RESULTS = {1: ("eval_results", "redteam"), 2: ("eval_v2", "redteam_v2"), 3: ("eval_v3", "redteam_v3")}


def _outcome(record: dict, section: str) -> str:
    data = record.get(section, {}).get("data", {})
    results = data if section == "eval_results" else data.get("results")
    return ("Passed" if results["passed"] else "Failed") if results else "Not run"


def run(record: dict, definition: dict) -> None:
    """Skips systems with one version. A status that disagrees with the recorded results is refused."""
    path = ROOT / "systems" / f"{definition['system']['id']}.versions.json"
    if not path.exists():
        return
    data, roles = read_json(path), read_json(ROOT / "policy" / "roles.json")["roles"]
    if not {data["decided_by"], data["accountable"]} <= set(roles):
        raise GovernanceError(f"{path.name}: decided_by and accountable must be roles from policy/roles.json.")
    for entry in data["versions"]:
        found = tuple(_outcome(record, section) for section in RESULTS[entry["version"]])
        if found != (entry["evaluation"], entry["red_team"]):
            raise GovernanceError(f"{path.name}: version {entry['version']} is listed as {entry['evaluation']} and {entry['red_team']}, but the results say {found[0]} and {found[1]}.")
    put(record, "versions", data, status="complete", engine="underwritten", engine_version=__version__, mode="human")
