"""Stage 3: impact assessment, intake memo and risk register."""

from __future__ import annotations

from . import GovernanceError, __version__
from .adapters import productionproof
from .record import put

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


def run(record: dict, definition: dict) -> None:
    """Skips systems whose impact assessment has not been written yet."""
    if "impact" not in definition:
        return
    check_memo(definition["intake_memo"])
    put(record, "impact", {**definition["impact"], "intake_memo": definition["intake_memo"]},
        status="complete", engine="underwritten", engine_version=__version__, mode="authored")
    system_id = definition["system"]["id"]
    recording = productionproof.replay(system_id, productionproof.project_text(definition))
    if recording is None:
        return
    put(record, "risk_register", build_register(recording, system_id, definition["assignments"]),
        status="awaiting_confirmation", engine=recording["engine"], engine_version=recording["engine_version"],
        mode="replay", recorded_at=recording["recorded_at"], model=recording["model"], cost_usd=recording["cost_usd"])
