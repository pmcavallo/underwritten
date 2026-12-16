"""Stage 3: impact assessment, intake memo, risk register and its review.

A later version of a system gets its own register and its own review. The
first version's stay as they were, and its review does not carry over.
"""

from __future__ import annotations

from . import ROOT, VERSION_3, GovernanceError, __version__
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

CUT_OFF = "The model's reply reached its output limit and stops after the register, in a later section. The register is whole, and nothing from the later sections is used."


def check_memo(memo: dict) -> None:
    layers = {c["dimension"]: c["layer"] for c in memo["authorization_checks"]}
    if layers != CHECKS or len(memo["authorization_checks"]) != len(CHECKS):
        raise GovernanceError("The intake memo must cover each of the eight authorization checks once, in the right layer.")
    for c in memo["authorization_checks"]:
        if (c["status"] == "present") != (c["recommendation"] is None):
            raise GovernanceError(f"{c['dimension']}: give a recommendation when the control is missing or insufficient, and only then.")


def build_register(recording: dict, system_id: str, assignments: dict) -> dict:
    """A reply cut off at its output limit is accepted only if the next section follows the register, and the register says so."""
    cut = recording["stop_reason"] != "end_turn"
    if cut and not (recording["stop_reason"] == "max_tokens" and productionproof.register_is_whole(recording["output"])):
        raise GovernanceError(f"The ProductionProof recording for {system_id} is incomplete: {recording['stop_reason']}.")
    return {
        **({"note": CUT_OFF} if cut else {}),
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


def run(record: dict, definition: dict, review: dict | None = None, review_v3: dict | None = None) -> None:
    """Skips systems whose impact assessment has not been written yet."""
    current, moved, definition = definition, "intake" in definition, intake(definition)
    if "impact" not in definition:
        return
    check_memo(definition["intake_memo"])
    described = {"describes": "version 1 of the agent, which was in the inventory at the time"} if moved else {}
    put(record, "impact", {**definition["impact"], "intake_memo": definition["intake_memo"], **described},
        status="complete", engine="underwritten", engine_version=__version__, mode="authored")
    system_id = definition["system"]["id"]
    _register(record, definition, system_id, "", review)
    if moved and system_id in VERSION_3:
        _register(record, current, VERSION_3[system_id], "_v3", review_v3)


def _register(record: dict, definition: dict, name: str, suffix: str, review: dict | None) -> None:
    """The register recorded under this name and its review, as risk_register and risk_review plus the suffix."""
    recording = productionproof.replay(name, productionproof.project_text(definition))
    if recording is None:
        if review:
            raise GovernanceError(f"systems/{name}.review.json reviews a risk register that has not been recorded.")
        return
    register = build_register(recording, name, definition["assignments"])
    if review and review.get("status") == "unreviewed":
        if review["recording_sha256"] != productionproof.fingerprint(recording["output"]):
            raise GovernanceError(f"systems/{name}.review.json was made for another recording.")
        review = None
    if review:
        check_review(review, register, recording, definition["assignments"])
    put(record, f"risk_register{suffix}", register, status="complete" if review else "awaiting_confirmation",
        engine=recording["engine"], engine_version=recording["engine_version"],
        mode="replay", recorded_at=recording["recorded_at"], model=recording["model"], cost_usd=recording["cost_usd"])
    if review:
        put(record, f"risk_review{suffix}", {**review, "citations": cited_rules(review)}, status="complete", engine="underwritten", engine_version=__version__, mode="human")
    else:
        record.pop(f"risk_review{suffix}", None)
