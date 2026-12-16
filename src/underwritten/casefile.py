"""Write casefiles/<id>.md from a record."""

from __future__ import annotations

from . import INSURER

LATER = {"3. Impact assessment": "impact", "4. Evaluation": "eval_results", "5. Red team": "redteam",
         "6. Runtime control and audit": "controls", "7. Incident drill and decision": "decision"}
MODES = {"deterministic": "Computed from files in this repo", "authored": "Written for this repo, not computed",
         "replay": "Replayed from a recording", "live": "Live model call", "human": "Decided by a person"}
COVERAGE = {"full": "Covered", "partial": "Partly covered", "none": "Not addressed"}


def _table(head: list[str], rows: list[list]) -> str:
    def line(cells: list) -> str:
        return "| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in cells) + " |"
    return "\n".join([line(head), "|" + "---|" * len(head), *map(line, rows)])


def render(record: dict) -> str:
    system, inventory, tier = record["system"], record["inventory"]["data"], record["tier"]["data"]
    confirmation, act = tier["confirmation"], tier["eu_ai_act"]
    scan, match = act["scanner_output"], act["scanner_output"]["annex_iii_match"]
    policy, owners = record["policy"]["data"], record["owners"]["data"]
    out = [
        f"# Case file: {system['name']}",
        f"{INSURER} is a fictional insurer. Every policy, claim, document and role in this file is synthetic.",
        "**Decision: none yet.** This file covers stages 1 and 2 of 7.",
    ]

    waiting = []
    if not confirmation:
        waiting.append(f"A person needs to confirm the risk tier. Stage 1 proposes **{tier['proposed']}**.")
    if act["review"] and not act["review"]["agree"] and "confirmation" not in act["review"]:
        waiting.append("A person needs to confirm that the scanner's EU AI Act match is wrong.")
    high = [g["gap_category"].lower() for g in policy["gaps"] if g["gap_severity"] in ("CRITICAL", "HIGH")]
    if high:
        waiting.append(f"Serious policy gaps to close: {', '.join(high)}.")
    if waiting:
        out += ["## Open items", "\n".join(f"- {w}" for w in waiting)]

    out += [
        "## 1. Inventory and risk tier",
        system["description"],
        _table(["Item", "Entry"], [
            ["Purpose", inventory["purpose"]], ["Business area", inventory["business_area"]],
            ["Used by", inventory["users"]], ["People affected", inventory["affected_people"]],
            ["Data", "; ".join(inventory["data_used"])], ["Third parties", inventory["third_party"]],
            ["Life cycle stage", inventory["lifecycle_stage"].capitalize()],
        ]),
        "### Risk tier",
        (f"**Confirmed: {confirmation['tier']}**, by the {confirmation['confirmed_by']} on {confirmation['confirmed_on']}. The {confirmation['accountable']} is accountable. {confirmation['rationale']}\n\n*{confirmation['note']}*"
         if confirmation else f"**Proposed: {tier['proposed']}.** Not yet confirmed."),
        f"{tier['insurance']['reason']} The five considerations come from Section 3 of the NAIC model bulletin. The ratings and cutoffs are this project's own.",
        _table(["Consideration", "Rating (0 to 2)", "Reason"],
               [[k.replace("_", " ").replace("third party", "third-party").capitalize(), v["rating"], v["reason"]] for k, v in inventory["risk_factors"].items()]),
        "### EU AI Act reference check",
        f"The scanner, which matches keywords, returned **{scan['risk_level'].replace('_', ' ')}**"
        + (f" and matched Annex III point {act['annex_iii_point']} (the scanner labels it {match['subcategory_id']})." if match else " with no Annex III match."),
    ]
    if act["review"]:
        signed = act["review"].get("confirmation")
        verdict = "Match accepted" if act["review"]["agree"] else "Match rejected" if signed else "Match disputed"
        out.append(f"**{verdict}.** {act['review']['reason']}")
        if signed:
            out.append(f"Confirmed by the {signed['confirmed_by']} on {signed['confirmed_on']}. The {signed['accountable']} is accountable.\n\n*{signed['note']}*")
    out += [
        "### Rules that may apply",
        _table(["Rule", "Section", "When it applies", "Checked"], [
            [f"[{r['title']}]({r['source_url']})", r["section"], r["applies_when"], r["verified_on"] + (f". {r['note']}" if "note" in r else "")]
            for r in tier["rules"]]),
        "## 2. Policy, owners and authority",
        "### Policy check",
        f"The insurer's policy was compared with {len(policy['requirements_checked'])} guidelines in the NAIC model bulletin. {len(policy['gaps'])} have gaps.",
        _table(["Guideline", "Expectation", "Result", "Policy section"],
               [[c["guideline"], c["requirement"], COVERAGE[c["coverage"]], c["policy_citation"]] for c in policy["requirements_checked"]]),
        "### Gaps",
        _table(["Severity", "Gap", "What the policy says", "Fix"],
               [[g["gap_severity"].capitalize(), g["gap_category"],
                 "Not addressed" if g["internal_coverage"] == "NOT ADDRESSED" else g["internal_coverage"], g["remediation"]] for g in policy["gaps"]]),
        "### Who does what",
        _table(["Activity", "Does the work", "Accountable", "Consulted", "Informed"],
               [[r["activity"], r["responsible"], r["accountable"], ", ".join(r["consulted"]), ", ".join(r["informed"])] for r in owners["raci"]]),
        "### What the system may do",
        _table(["Action", "Allowed", "Person approves first", "Can it be undone", "How", "Switches it off", "Reverses it"],
               [[s["action"], "Yes" if s["allowed"] else "**No**", "N/A" if not s["allowed"] else "Yes" if s["human_approval"] else "No",
                 {"no_change": "Changes nothing", "reversible": "Yes", "compensable": "Only offset", "irreversible": "No"}[s["reversibility"]],
                 s["how_to_undo"] + (f" {s['undo_window']}." if "undo_window" in s else ""), s["kill_switch_owner"], s["rollback_owner"]]
                for s in record["authority_slices"]["data"]]),
        f"These limits are also written to `scopes/{system['id']}.toml`. Nothing enforces them until stage 6.",
    ]

    for title, section in LATER.items():
        if section not in record:
            out += [f"## {title}", "Not run yet."]

    current = {s["provenance_id"] for s in record.values() if isinstance(s, dict) and "provenance_id" in s}
    out += ["## Where each section came from", _table(["Section", "How", "Engine and version", "Recorded", "Produced"], [
        [p["section"].replace("_", " ").capitalize(), MODES[p["mode"]],
         p["engine_version"] if p["engine"] in p["engine_version"] or ";" in p["engine_version"] else f"{p['engine']} {p['engine_version']}",
         p["recorded_at"] or "N/A", p["produced_at"]]
        for p in record["provenance"] if p["id"] in current])]
    return "\n\n".join(out) + "\n"
