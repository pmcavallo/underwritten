"""Stage 2: policy gaps, owners and authority slices."""

from __future__ import annotations

import re

from . import ROOT, GovernanceError, __version__
from .record import put, read_json

ASSIGNMENTS = ("business_owner", "technical_owner", "validator", "compliance", "approver", "kill_switch_owner", "rollback_owner")


def policy_sections() -> dict[int, str]:
    text = (ROOT / "policy" / "ai-policy.md").read_text(encoding="utf-8")
    return {int(number): title for number, title in re.findall(r"^## (\d+)\. (.+)$", text, re.M)}


def check_policy(definition: dict) -> dict:
    """Compare the bulletin's guidelines with the insurer's policy. Gaps use the PolicyLens field names."""
    applies = {
        "all": True,
        "predictive": definition["system"]["system_type"] in ("traditional_model", "tool"),
        "third_party": definition["inventory"]["risk_factors"]["third_party_reliance"]["rating"] > 0,
    }
    sections = policy_sections()
    checked, gaps = [], []
    for item in read_json(ROOT / "policy" / "crosswalk.json")["requirements"]:
        if not applies[item["applies_to"]]:
            continue
        citation = "N/A"
        if item["coverage"] != "none":
            number = item["policy_section"]
            if number not in sections:
                raise GovernanceError(f"policy/crosswalk.json cites policy section {number}, which does not exist.")
            citation = f"AI Systems Policy, Section {number}: {sections[number]}"
        checked.append({"guideline": item["guideline"], "requirement": item["requirement"], "coverage": item["coverage"], "policy_citation": citation})
        if item["coverage"] != "full":
            gaps.append({
                "gap_category": item["category"],
                "external_requirement": item["requirement"],
                "external_citation": f"NAIC Model Bulletin, Section 3, guideline {item['guideline']}",
                "internal_coverage": item.get("internal_coverage", "NOT ADDRESSED"),
                "internal_citation": citation,
                "gap_severity": item["severity"],
                "remediation": item["remediation"],
            })
    order = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
    gaps.sort(key=lambda gap: order.index(gap["gap_severity"]))
    return {"requirements_checked": checked, "gaps": gaps}


def check_assignments(assignments: dict) -> None:
    roles = read_json(ROOT / "policy" / "roles.json")["roles"]
    for name in ASSIGNMENTS:
        if assignments.get(name) not in roles:
            raise GovernanceError(f"{name} must name a role from policy/roles.json; got {assignments.get(name)!r}.")
    builders = {assignments["business_owner"], assignments["technical_owner"]}
    if assignments["validator"] in builders:
        raise GovernanceError("The validator must be independent of the business and technical owners.")
    if assignments["approver"] in builders:
        raise GovernanceError("The approver cannot also own the system.")


def build_raci(a: dict) -> list[dict]:
    def row(activity: str, responsible: str, accountable: str, consulted: list[str], informed: list[str]) -> dict:
        return {"activity": activity, "responsible": a[responsible], "accountable": a[accountable],
                "consulted": [a[c] for c in consulted], "informed": [a[i] for i in informed]}
    return [
        row("Register the system and propose its tier", "technical_owner", "business_owner", ["compliance"], ["approver"]),
        row("Confirm the risk tier", "compliance", "approver", ["business_owner", "validator"], ["technical_owner"]),
        row("Build and change the system", "technical_owner", "business_owner", ["validator"], ["compliance"]),
        row("Set pass marks and test before launch", "validator", "approver", ["technical_owner"], ["business_owner", "compliance"]),
        row("Monitor the system in use", "technical_owner", "business_owner", ["compliance"], ["validator"]),
        row("Switch the system off", "kill_switch_owner", "business_owner", ["technical_owner"], ["compliance", "approver"]),
        row("Reverse what the system did", "rollback_owner", "business_owner", ["technical_owner"], ["compliance", "approver"]),
        row("Decide go or no-go", "compliance", "approver", ["business_owner", "validator"], ["technical_owner"]),
    ]


def check_slices(slices: list[dict], tools: list[str]) -> None:
    roles = read_json(ROOT / "policy" / "roles.json")["roles"]
    named = [s["tool"] for s in slices]
    if sorted(named) != sorted(tools):
        raise GovernanceError(f"Each tool needs exactly one authority slice. Tools: {sorted(tools)}. Slices: {sorted(named)}.")
    for s in slices:
        for owner in ("kill_switch_owner", "rollback_owner"):
            if s[owner] not in roles:
                raise GovernanceError(f"{s['tool']}: {owner} must name a role from policy/roles.json; got {s[owner]!r}.")
        if s.get("confirmed_by", roles[0]) not in roles:
            raise GovernanceError(f"{s['tool']}: confirmed_by must name a role from policy/roles.json; got {s['confirmed_by']!r}.")
        if not s["how_to_undo"].strip():
            raise GovernanceError(f"{s['tool']}: how_to_undo is empty.")
        if s["allowed"] and s["reversibility"] == "irreversible" and not s["human_approval"]:
            raise GovernanceError(f"{s['tool']} cannot be undone, so policy section 5 requires a person's approval first.")


def run(record: dict, definition: dict) -> None:
    assignments, slices = definition["assignments"], definition["slices"]
    check_assignments(assignments)
    check_slices(slices, definition["system"]["tools"])
    source = {"engine": "underwritten", "engine_version": __version__}
    put(record, "policy", check_policy(definition), status="complete", mode="deterministic", **source)
    put(record, "owners", {"assignments": assignments, "raci": build_raci(assignments)}, status="complete", mode="deterministic", **source)
    put(record, "authority_slices", slices, status="complete", mode="authored", **source)
