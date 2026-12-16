"""Stage 3: impact assessment, intake memo, risk register and its review."""

from __future__ import annotations

from . import ROOT, GovernanceError, __version__
from .adapters import productionproof
from .record import intake, put, read_json
from .stage1 import check_confirmation

# The eight authorization checks in MROps, by layer.
CHECKS = {
    "identity_verification": "tool_permissions", "scope_constraints": "tool_permissions",
    "action_logging": "tool_permissions", "human_approval_gates": "tool_permissions",
    "data_policy_enforcement": "tool_permissions", "context_write_permissions": "context_trust",
    "context_authority_levels": "context_trust", "trust_degradation_rules": "context_trust",
}

# ProductionProof names no owner, so each risk goes to the role that can act on it.
OWNERS = {
    "data": "technical_owner", "model": "technical_owner", "infrastructure": "technical_owner",
    "integration": "technical_owner", "operational": "kill_switch_owner", "compliance": "compliance",
}


def check_memo(memo: dict) -> None:
    layers = {c["dimension"]: c["layer"] for c in memo["authorization_checks"]}
    if layers != CHECKS or len(memo["authorization_checks"]) != len(CHECKS):
        raise GovernanceError("The intake memo must cover each of the eight authorization checks once, in the right layer.")
    for c in memo["authorization_checks"]:
        if (c["status"] == "present") != (c["recommendation"] is None):
            raise GovernanceError(f"{c['dimension']}: give a recommendation when the control is missing or insufficient, and only then.")


def build_register(recording: dict, system_id: str, assignments: dict) -> dict:
    if recording["stop_reason"] != "end_turn":
        raise GovernanceError(f"The ProductionProof recording for {system_id} is incomplete: {recording['stop_reason']}.")
    return {
        "recording": f"recordings/{productionproof.RECORDINGS.name}/{system_id}.json",
        "risks": [{**risk, "owner": assignments[OWNERS[risk["category"]]], "status": "open"}
                  for risk in productionproof.parse_risks(recording["output"])],
    }


def check_review(review: dict, register: dict, recording: dict, assignments: dict) -> None:
    """A review covers every recorded risk, is tied to one recording and names only roles."""
    check_confirmation(review, assignments, by="reviewed_by")
    if review["recording_sha256"] != productionproof.fingerprint(recording["output"]):
        raise GovernanceError("The risk register was recorded again after this review. Review it again.")
    recorded = {risk["id"]: risk for risk in register["risks"]}
    if set(review["risks"]) != set(recorded):
        raise GovernanceError(f"The review must cover each recorded risk once. Check: {sorted(set(review['risks']) ^ set(recorded))}.")
    roles = read_json(ROOT / "policy" / "roles.json")["roles"]
    for risk_id, entry in review["risks"].items():
        if "owner" in entry and entry["owner"] not in roles:
            raise GovernanceError(f"{risk_id}: owner must name a role from policy/roles.json; got {entry['owner']!r}.")
        for field in ("owner", "severity"):
            if entry.get(field) == recorded[risk_id][field]:
                raise GovernanceError(f"{risk_id}: the {field} override matches the recorded value. Remove it.")


def cited_rules(review: dict) -> dict:
    """The checked citations that the review names."""
    rules = read_json(ROOT / "data" / "rules.json")
    cited = {risk_id: entry["rule"] for risk_id, entry in review["risks"].items() if "rule" in entry}
    for risk_id, key in cited.items():
        if key not in rules:
            raise GovernanceError(f"{risk_id}: {key!r} is not in data/rules.json.")
    return {key: rules[key] for key in cited.values()}


def run(record: dict, definition: dict, review: dict | None = None) -> None:
    """Skips systems whose impact assessment has not been written yet."""
    moved, definition = "intake" in definition, intake(definition)
    if "impact" not in definition:
        return
    check_memo(definition["intake_memo"])
    described = {"describes": "version 1 of the agent, which was in the inventory at the time"} if moved else {}
    put(record, "impact", {**definition["impact"], "intake_memo": definition["intake_memo"], **described},
        status="complete", engine="underwritten", engine_version=__version__, mode="authored")
    system_id = definition["system"]["id"]
    recording = productionproof.replay(system_id, productionproof.project_text(definition))
    if recording is None:
        if review:
            raise GovernanceError(f"systems/{system_id}.review.json reviews a risk register that has not been recorded.")
        return
    register = build_register(recording, system_id, definition["assignments"])
    if review:
        check_review(review, register, recording, definition["assignments"])
    put(record, "risk_register", register, status="complete" if review else "awaiting_confirmation",
        engine=recording["engine"], engine_version=recording["engine_version"],
        mode="replay", recorded_at=recording["recorded_at"], model=recording["model"], cost_usd=recording["cost_usd"])
    if review:
        put(record, "risk_review", {**review, "citations": cited_rules(review)}, status="complete", engine="underwritten", engine_version=__version__, mode="human")
    else:
        record.pop("risk_review", None)
