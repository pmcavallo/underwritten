"""Stage 1: inventory entry, proposed risk tier and the rules that may apply."""

from __future__ import annotations

from . import ROOT, GovernanceError, __version__
from .adapters import scanner
from .record import put, read_json
from .stage2 import check_assignments

TIERS = ("low", "medium", "high")


def insurance_tier(factors: dict) -> dict:
    """Rate a system on the five considerations in Section 3 of the NAIC bulletin.

    The bulletin names the considerations. The 0 to 2 ratings, the cutoffs and
    the high-harm rule below are this project's own.
    """
    total = sum(f["rating"] for f in factors.values())
    if factors["potential_harm"]["rating"] == 2 and factors["decision_nature"]["rating"] >= 1:
        return {"tier": "high", "total": total, "reason": "High potential harm, and the system recommends or acts."}
    tier = "high" if total >= 6 else "medium" if total >= 3 else "low"
    return {"tier": tier, "total": total, "reason": f"Ratings add up to {total} of 10. High starts at 6 and medium at 3."}


def act_label(match: dict | None) -> str | None:
    """Translate the scanner's Annex III label into the Act's own."""
    if match is None:
        return None
    labels = read_json(ROOT / "data" / "annex_iii_labels.json")["labels"]
    label = match["subcategory_id"]
    if label not in labels:
        raise GovernanceError(f"Scanner label {label} has not been checked against the Act. Check it, then add it to data/annex_iii_labels.json.")
    return labels[label]["act"]


def applicable_rules(inventory: dict, point: str | None, disputed: bool) -> list[dict]:
    rules = read_json(ROOT / "data" / "rules.json")
    keys = ["naic-bulletin"]
    if inventory["external_consumer_data"]:
        keys.append("colorado-sb21-169")
    if point and not disputed:
        if point != "5(c)":
            raise GovernanceError(f"Annex III point {point} has no checked citation in data/rules.json.")
        keys += ["eu-annex-iii-5c", "eu-article-113"]
    if inventory["people_interact_directly"]:
        keys.append("eu-article-50-1")
    return [rules[key] for key in keys]


def check_confirmation(confirmation: dict, assignments: dict, by: str = "confirmed_by") -> None:
    """Only the RACI's fictional roles may confirm, so a person's name can never be recorded."""
    for field, role in ((by, "compliance"), ("accountable", "approver")):
        if confirmation.get(field) != assignments[role]:
            raise GovernanceError(f"{field} must be the RACI role {assignments[role]!r}. Never put a person's name there.")


def run(record: dict, definition: dict) -> None:
    system, inventory = definition["system"], definition["inventory"]
    put(record, "inventory", inventory, status="complete", engine="underwritten", engine_version=__version__, mode="authored")

    recording = scanner.replay(system["id"], system["description"])
    point = act_label(recording["output"]["annex_iii_match"])
    review = definition["scanner_review"]
    disputed = bool(review and not review["agree"])
    insurance = insurance_tier(inventory["risk_factors"])
    proposed = "high" if point and not disputed else insurance["tier"]

    confirmation = definition["tier_confirmation"]
    check_assignments(definition["assignments"])
    for signed in (confirmation, review and review.get("confirmation")):
        if signed:
            check_confirmation(signed, definition["assignments"])
    if confirmation and TIERS.index(confirmation["tier"]) < TIERS.index(proposed) and not confirmation["rationale"].strip():
        raise GovernanceError("A confirmed tier below the proposed tier needs a written rationale.")
    put(record, "tier", {
        "eu_ai_act": {"scanner_output": recording["output"], "annex_iii_point": point, "review": review},
        "insurance": insurance, "proposed": proposed, "confirmation": confirmation,
        "rules": applicable_rules(inventory, point, disputed),
    }, status="complete" if confirmation else "awaiting_confirmation",
        engine=f"underwritten with {scanner.ENGINE}",
        engine_version=f"underwritten {__version__}; {scanner.ENGINE} {recording['engine_version']}",
        mode="replay", recorded_at=recording["recorded_at"])
