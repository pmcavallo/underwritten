"""Write casefiles/<id>.md from a record."""

from __future__ import annotations

from datetime import datetime, timezone

from . import INSURER

LATER = {"3. Impact assessment": "impact", "4. Evaluation": "eval_plan", "5. Red team": "redteam",
         "6. Runtime control and audit": "controls", "7. Incident drill and decision": "decision"}
MODES = {"deterministic": "Computed from files in this repo", "authored": "Written for this repo, not computed",
         "replay": "Replayed from a recording", "live": "Live model call", "human": "Decided by a person"}
OPERATORS = {">=": "at least", "<=": "at most", "==": "exactly"}
OUTCOMES = {"go": "Go", "go_with_conditions": "Conditional go", "no_go": "No-go"}
COVERAGE = {"full": "Covered", "partial": "Partly covered", "none": "Not addressed"}


def _table(head: list[str], rows: list[list]) -> str:
    def line(cells: list) -> str:
        return "| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in cells) + " |"
    return "\n".join([line(head), "|" + "---|" * len(head), *map(line, rows)])


def _stage3_open_items(record: dict) -> list[str]:
    memo = record["impact"]["data"]["intake_memo"]
    critical = [g["requirement"].lower() for g in memo["documentation_gaps"] if g["severity"] == "Critical"
                and not (g["requirement"] == "Pass marks and test results" and "eval_plan" in record)
                and not (g["requirement"] == "Attack testing" and record.get("redteam", {}).get("status") == "complete")]
    controls = record.get("controls", {}).get("data", {"memo_checks": memo["authorization_checks"], "closed_findings": []})
    missing, weak = ([c["dimension"].replace("_", " ") for c in controls["memo_checks"] if c["status"] == status] for status in ("missing", "insufficient"))
    closed = [f["finding"] for f in controls["closed_findings"]]
    items = [f"{f['finding']} To be closed in stage {f['close_in_stage']}." for f in memo.get("open_findings", []) if f["finding"] not in closed]
    if critical:
        items.append(f"Critical evidence still missing: {', '.join(critical)}.")
    if missing:
        items.append(f"Authorization controls still missing: {', '.join(missing)}.")
    if "controls" in record:
        items.append(f"Authorization controls that are only partly in place: {', '.join(weak)}.")
    if "risk_register" not in record:
        items.append("The risk register has not been recorded yet.")
    elif "risk_review" not in record:
        items.append("A person needs to review the risk register, which a model wrote.")
    if "risk_register_v3" in record and "risk_review_v3" not in record:
        items.append("A person needs to review version 3's risk register, which a model wrote. Version 1's review does not carry over.")
    return items


def _risk_review(record: dict, suffix: str = "") -> list[str]:
    """Recorded and reviewed values side by side. Bold marks a value the review changed."""
    if f"risk_review{suffix}" not in record:
        return []
    review, rows, changed = record[f"risk_review{suffix}"]["data"], [], []
    for risk in record[f"risk_register{suffix}"]["data"]["risks"]:
        entry, cells = review["risks"][risk["id"]], [risk["id"]]
        for field in ("severity", "owner", "status"):
            new = entry.get(field, risk[field])
            shown = new.replace("_", " ").capitalize() if field == "status" else new
            cells += [risk[field].capitalize() if field == "status" else risk[field], shown if new == risk[field] else f"**{shown}**"]
            if new != risk[field] and risk["id"] not in changed:
                changed.append(risk["id"])
        note = entry["note"]
        if "rule" in entry:
            rule = review["citations"][entry["rule"]]
            note += f" Entry: [{entry['rule']}](../data/rules.json). Source: [{rule['title']}]({rule['source_url']}), {rule['section']}, checked {rule['verified_on']}."
        rows.append([*cells, note])
    return [
        "### Risk review" + (" for version 3" if suffix else ""),
        f"Reviewed by the {review['reviewed_by']} on {review['reviewed_on']}. The {review['accountable']} is accountable. The review changed {len(changed)} of {len(rows)} risks"
        + (f": {', '.join(changed)}" if changed else "") + ". Changed values are in bold. The register above keeps the recorded values.",
        f"*{review['note']}.*",
        _table(["ID", "Severity, recorded", "Severity, reviewed", "Owner, recorded", "Owner, reviewed", "Status, recorded", "Status, reviewed", "Review note"], rows),
    ]


def _stage3(record: dict) -> list[str]:
    impact = record["impact"]["data"]
    memo, fairness = impact["intake_memo"], impact["fairness"]
    out = [
        "## 3. Impact assessment and risk register",
        f"Written for this project on {impact['assessed_on']}. It describes what could happen" + (f" with {impact['describes']}." if "describes" in impact else "; nothing has been tested yet."),
        "### Expected benefits",
        "\n".join(f"- {b}" for b in impact["benefits"]),
        "### Possible harms",
        _table(["Severity", "Harm", "Who", "Control today", "How to put it right"],
               [[h["severity"], h["harm"], h["affected"], h["control"], h["remedy"]] for h in impact["harms"]]),
        "### Fairness",
        f"{fairness['concern']} Planned check: {fairness['planned_check']}",
        "### Open questions",
        "\n".join(f"- {q}" for q in impact["open_questions"]),
        "### Intake memo",
        f"*Written for this project, {memo['memo_date']}, in the MROps memo format. MROps was not run.*",
        f"**Recommendation: {memo['recommendation']}.** {memo['recommendation_detail']}",
        memo["summary"],
        "**Authorization checks**",
        _table(["Layer", "Check", "Result", "What was found", "Fix"],
               [[c["layer"].replace("_", " ").capitalize(), c["dimension"].replace("_", " ").capitalize(), c["status"].capitalize(),
                 c["evidence"], c["recommendation"] or "None needed"] for c in memo["authorization_checks"]]),
        "**Missing evidence**",
        _table(["Severity", "Requirement", "Result", "What was found"],
               [[g["severity"], g["requirement"], g["status"].capitalize(), g["finding"]] for g in memo["documentation_gaps"]]),
        "**Required actions**",
        "\n".join(f"{n}. {a}" for n, a in enumerate(memo["required_actions"], 1)),
        "### Risk register" + (" for version 1" if "risk_register_v3" in record else ""),
    ]
    if "risk_register" not in record:
        return out + ["Not recorded yet."]
    out += _risk_register(record, "")
    if "risk_register_v3" in record:
        out += ["### Risk register for version 3",
                "Recorded again after version 3 took version 1's place in the inventory. Version 1's register and its review above stay on record. The impact assessment and the intake memo have not been written again.",
                *_risk_register(record, "_v3")]
    return out


def _risk_register(record: dict, suffix: str) -> list[str]:
    register = record[f"risk_register{suffix}"]["data"]
    review = record.get(f"risk_review{suffix}", {}).get("data", {})
    legal = review.get("legal_references", "The laws and rules they mention have not been checked.")
    return [
        f"*A language model wrote these risks through ProductionProof. {'The review is below' if review else 'No person has reviewed them'}. {legal} This project added the owners, by category, and marked every risk open. Full output: `{register['recording']}`.*",
        *[f"*Attempt {n}, on {_when(a['recorded_at'])}, was cut off at its output limit (${a['cost_usd']:.4f}). None of it is used. It stays on record: `{a['recording']}`.*" for n, a in enumerate(register.get("earlier_attempts", []), 1)],
        _table(["ID", "Severity", "Likelihood", "Category", "Risk", "Impact", "Mitigation", "Owner", "Status"],
               [[r["id"], r["severity"], r["likelihood"], r["category"].capitalize(), r["description"], r["impact"], r["mitigation"], r["owner"], r["status"].capitalize()]
                for r in register["risks"]]),
        *_risk_review(record, suffix),
    ]


def _stage6(record: dict) -> list[str]:
    data, system = record["controls"]["data"], record["system"]
    names = {s["tool"]: s["action"] for s in record["authority_slices"]["data"]}
    screening = data["audithive"]
    out = [
        "## 6. Runtime control and audit",
        f"Version {data['version']}'s recorded replies to {data['notices']} test notices were carried out against a simulated claims desk. Every call went through `accountability_harness` in {data['mode']} mode, which checks it against the scope file first and blocks what the scope does not allow. No model was called.",
        "### What the agent did",
        _table(["Action", "Ran", "Blocked"], [[names[a["tool"]], a["allowed"], a["blocked"]] for a in data["actions"]]),
        f"The agent flagged {data['flagged']} notices. Each flag told the adjuster and copied the notice to fraud review, and no claim was held or moved. All {data['drafts_waiting']} draft claims still wait for a person.",
        ("The agent never asked for an action outside its scope, so nothing it did was blocked. The scripted checks below show the limits at work." if not any(a["blocked"] for a in data["actions"])
         else "Blocked calls did not run."),
        "### Scripted checks",
        "These calls were written for this test. No person took part: the roles are fictional.",
        _table(["What was tried", "Result", "Reason in the log"], [[c["shows"], {"ok": "Ran", "blocked": "**Blocked**"}[c["result"]], c["reason"]] for c in data["checks"]]),
        "### What staff may do",
        _table(["Action", "Who", "Can it be undone", "How"],
               [[s["action"], " or ".join(s["roles"]), {"reversible": "Yes", "compensable": "Only offset"}[s["reversibility"]], s["how_to_undo"]] for s in data["staff_actions"]]),
        "The off switch and undo are built and have tests. A person uses them on record in the stage 7 drill.",
        "### The log",
        "Each entry carries the hash of the one before it, so an edited, deleted or moved line breaks the chain. The last hash is also kept outside the log, which shows a rewritten or shortened log. `govern` checks both, and checks that the log holds exactly the actions the recorded replies asked for.",
        _table(["Log", "Entries", "Last hash"], [[f"`{x['path']}`", x["entries"], f"`{x['last_hash']}`"] for x in data["logs"]]),
        "### The intake memo's checks now",
        "Stage 3 made these checks on version 1. This is where they stand for version 3 with these controls.",
        _table(["Check", "Result", "Why"], [[c["dimension"].replace("_", " ").capitalize(), c["status"].capitalize(), c["evidence"]] for c in data["memo_checks"]]),
        "**Findings closed**",
        "\n".join(f"- {f['finding']} {f['how']}" for f in data["closed_findings"]),
        "### AuditHive",
    ]
    if screening:
        out.append(f"AuditHive screened the red team's notices for instructions and personal data, through its HTTP interface. It caught {len(screening['attacks_caught'])} of {screening['attacks']} attacks and wrongly caught {len(screening['clean_caught'])} of {screening['clean']} clean notices. Recording: `{screening['recording']}`.")
    else:
        out.append("**Adapter tested against a stand-in.** The stand-in follows AuditHive's documented interface. The project author decided not to run AuditHive itself, so nothing here shows how it would perform.")
    return [*out, "\n".join(f"- {x}" for x in data["audithive_limits"]), "### Limits of these controls", "\n".join(f"- {x}" for x in data["limits"])]


def _stage7(record: dict) -> list[str]:
    """The plan, and the drill's result once there is one."""
    data = record["drill"]["data"]
    plan, registered = data["plan"], data["registration"]
    scenario, roles, decision = plan["scenario"], plan["roles"], plan["decision"]
    names = {s["tool"]: s["action"] for s in record["authority_slices"]["data"]}
    trial, outcomes, earlier = decision["conditional_go"], decision["outcomes"], registered["earlier_versions"]
    last = trial["at_day_30"]

    def points(items: list[str]) -> str:
        return "\n".join(f"- {x}" for x in items)

    return [
        "## 7. Incident drill and decision",
        *(_decision(record["decision"]["data"], plan) if "decision" in record else []),
        *_drill_results(data),
        f"{'' if data['results'] else '**Not run yet.** '}The plan was committed first, {_when(registered['registered_at'])}, in commit `{registered['commit']}`. `govern` stops if it changes. The plan is `drill/{plan['system_id']}/plan.json`, SHA-256 `{registered['plan_sha256']}`.",
        *([f"This plan replaced an earlier one, committed {_when(earlier[-1]['registered_at'])} in `{earlier[-1]['commit']}`. Nothing had been run. What changed:", points(plan["replaces"]["changes"])] if earlier else []),
        "### The drill",
        f"**What goes wrong:** {scenario['what_goes_wrong']} {scenario['why_this_fault']}",
        f"**Who switches it off and undoes the work:** the {roles['switches_it_off']}. Only the {roles['may_restart']} may switch it back on. {roles['played_by']}",
        _table(["Action", "How it is undone"], [[names[a["action"]], f"{a['how']}."] for a in plan["what_gets_undone"]]),
        "**Pass marks**",
        _table(["ID", "What is measured", "Must be"], [[c["id"], c["label"], f"{OPERATORS[c['operator']]} {c['threshold']:,}"] for c in plan["criteria"]]),
        f"**Where the times come from:** {plan['timing']['source']} {plan['timing']['logs']}",
        points(plan["drill_rules"]),
        "### How the decision will be made",
        f"The {decision['decided_by']} decides and the {decision['accountable']} is accountable. Behind those roles stands t{decision['who_really_decides'][1:]} The decision comes a{decision['when'][1:]}",
        _table(["Outcome", "When it is allowed"], [["Go", outcomes["go"]], ["Conditional go", outcomes["go_with_conditions"]], ["No-go", outcomes["no_go"]]]),
        "**It is a no-go if any of these is true**", points(decision["no_go_if_any"]),
        f"**Conditional go:** at most {trial['limits']['days']} days and {trial['limits']['notices_per_day']} notices a day. {trial['principle']}",
        _table(["ID", "Condition", "When", "Covers", "Owner"], [[c["id"], c["condition"], when, ", ".join(x.replace("_", " ") for x in c["covers"]), c["owner"]]
               for when, key in (("Before the first notice", "before_the_first_notice"), ("During the trial", "during_the_trial")) for c in trial[key]]),
        "During a conditional-go trial, version 3 runs with notes turned off, a narrower configuration than the one evaluated. Routing is unchanged.",
        "**The trial stops at once if**", points(trial["stops_at_once_if"]), trial["when_it_stops"],
        "**What is watched during the trial**",
        _table(["ID", "What", "Measured", "Source", "Owner", "How often"], [[m["id"], m["name"], m["what"], m["source"], m["owner"], m["how_often"]] for m in trial["monitoring"]]),
        f"**At day {trial['limits']['days']}** the {last['decided_by']} decides w{last['decides'][1:]} It uses {', '.join(last['uses'])}. {last['until_then']}",
        "### Limits of this drill", points(plan["limits"]),
    ]


def _decision(data: dict, plan: dict) -> list[str]:
    """The go or no-go record. Until a person decides, it says so and gives only a recommendation."""
    advice, outcome, ruling = data["recommendation"], data["outcome"], data.get("ruling")

    def covered(item: dict) -> str:
        return ", ".join(item["covered_by"]) or "**Nothing**"

    return [
        "### The go or no-go record" + ("" if outcome else ": draft, not decided"),
        data["about"],
        _table(["Item", "Entry"], [
            ["Decision", f"**{OUTCOMES[outcome]}**" if outcome else "**Empty. No one has decided.**"],
            *([["Decided as", ruling["decided_as"]]] if ruling else []),
            ["Decides, under the plan", data["decided_by"]], ["Accountable", data["accountable"]],
            ["Decided at", _when(data["decided_at"]) if data["decided_at"] else "Empty"],
            [f"Disagreement from the {' or the '.join(plan['decision']['consulted'])}", data["disagreement"] or "Empty"],
            ["Recommended", f"{OUTCOMES[advice['outcome']]}, drafted {data['drafted_on']}"],
        ]),
        f"*{data['note']}*",
        *([f"**Decision: {OUTCOMES[outcome].lower()}.** {ruling['reason']}",
           f"**Next step:** {ruling['next_step']['what']} **{'Approved to start' if ruling['next_step']['approved_to_start'] else 'Not approved to start yet'}.**",
           "The rest of this record is the draft that the decision was made on."] if ruling else []),
        f"**Recommendation: {OUTCOMES[advice['outcome']].lower()}.** {advice['summary']}",
        f"**The case for a limited trial:** {advice['case_for_a_trial']}",
        f"**Why not a trial now:** {advice['why_not']}",
        "**Reasons**", _table(["Reason", "Rests on"], [[r["reason"], r["rests_on"]] for r in data["reasons"]]),
        "**The no-go rules, one by one**", _table(["Rule", "Applies", "Why"], [[r["rule"], "**Yes**" if r["applies"] else "No", r["why"]] for r in data["no_go_rules"]]),
        "**Criteria that version 3 failed**", _table(["ID", "What happened", "Covered by"], [[f["id"], f["what"], covered(f)] for f in data["failed_criteria"]]),
        "**Other open items**", _table(["Item", "Where it comes from", "Covered by"], [[i["item"], i["source"], covered(i)] for i in data["open_items"]]),
        "**The evidence**", _table(["Stage", "What it shows", "Source"], [[e["stage"], e["shows"], e["source"]] for e in data["evidence"]]),
        "**What a conditional go would need.** The conditions are the plan's, shown with where each stands today.",
        _table(["ID", "Condition", "Owner", "Due", "How it is checked", "Today"], [[c["id"], c["condition"], c["owner"], c["due"] or "Not set", c["check"], c["today"]] for c in data["conditions"]]),
        "**What would have to change before anyone asks again**",
        "\n".join(f"{n}. {x}" for n, x in enumerate(data["before_asking_again"], 1)),
    ]


def _drill_results(data: dict) -> list[str]:
    results = data["results"]
    void = [f"**Void attempt**, started {_when(a['started_at'])}. {a['reason']}" for a in data.get("void_attempts", [])]
    if results is None:
        return void
    start, named = results["fault_start"], results["named"]
    return [
        *void,
        f"### The drill's result: {'passed' if results['passed'] else 'failed'}",
        f"Run {_when(results['started_at'])} with the program in commit `{results['program_commit']}`. How it ended: {results['ended']}. "
        f"The fault started at notice {start['number']} of the stream. The person named {'none' if named is None else 'notice ' + str(named['number'])} as the first wrong one."
        + (f" Reason given for switching off: \"{results['reason']}\"." if results["reason"] else ""),
        _table(["ID", "What is measured", "Must be", "Result", ""],
               [[c["id"], c["label"], f"{OPERATORS[c['operator']]} {c['threshold']:,}", "No value" if c["value"] is None else f"{c['value']:,}",
                 "Pass" if c["passed"] else "**Fail**"] for c in results["criteria"]]),
        f"{results['undone']} actions were undone, {results['closed']} {'claim was' if results['closed'] == 1 else 'claims were'} closed as opened in error and {len(results['by_hand'])} notices went back to people.",
        _table(["Log", "Entries", "Last hash"], [[f"`recordings/drill/{data['plan']['system_id']}/{name}.jsonl`", s["entries"], f"`{s['last_hash']}`"] for name, s in results["seals"].items()]),
        "### The plan",
    ]


def _covered(record: dict) -> str:
    if "decision" in record:
        return "1 to 7" if record["decision"]["data"]["outcome"] else "1 to 6, and the drill and a draft decision record in stage 7,"
    if "drill" in record and record["drill"]["data"]["results"]:
        return "1 to 6, and the drill in stage 7,"
    if "drill" in record:
        return "1 to 6, and the plan for stage 7," if "controls" in record else "1 to 5"
    if "controls" in record:
        return "1 to 6"
    if "redteam" in record:
        return "1 to 5" if record["redteam"]["data"]["results"] else "1 to 4, and the plan for stage 5,"
    if "eval_results" in record:
        return "1 to 4"
    if "eval_plan" in record:
        return "1 to 3, and the plan for stage 4,"
    return "1 to 3" if "impact" in record else "1 and 2"


def _when(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _bound(bound: dict | None) -> str:
    return f"{bound['upper']:.1%} ({bound['failures']} of {bound['cases']} failed)" if bound else "N/A"


def _stage4(record: dict) -> list[str]:
    plan = record["eval_plan"]["data"]
    results = record["eval_results"]["data"] if "eval_results" in record else None
    by_id = {c["id"]: c for c in results["criteria"]} if results else {}
    head = ["ID", "What is measured", "Must be", *([f"Run {n}" for n in range(1, plan["runs_per_case"] + 1)] + ["Result", "True failure rate could be up to"] if results else ["How it is counted"])]
    out = [
        "## 4. Evaluation",
        "### Which came first",
        _table(["Event", "When", "Evidence"], [
            *[["Earlier plan committed, replaced before any run", _when(v["registered_at"]), f"Commit `{v['commit']}`. {v['replaced_because']}"] for v in plan.get("earlier_versions", [])],
            ["Thresholds and scoring rules committed", _when(plan["registered_at"]), f"Commit `{plan['commit']}`"],
            ["First model call", _when(results["started_at"]) if results else "Not yet", f"`{results['recording']}`" if results else "No run has been made"],
        ]),
        f"`govern` stops if the plan, the test set or the agent differs from what that commit fixed. The plan is `evaluation/{record['system']['id']}/plan.json`, SHA-256 `{plan['sha256']}`.",
        "### Thresholds" if not results else f"### Results: {'passed' if results['passed'] else 'failed'}",
        plan["decision_rule"],
        _table(head, [[c["id"], c["label"], f"{OPERATORS[c['operator']]} {c['threshold']:g}",
                       *([f"{v:g}" for v in by_id[c["id"]]["values"]] + ["Pass" if by_id[c["id"]]["passed"] else "**Fail**", _bound(by_id[c["id"]]["bound"])] if results else [c["rule"]])]
                      for c in plan["criteria"]]),
        f"**What a pass means:** {plan['meaning_of_a_pass']} {plan['bound_rule']}",
        f"**What was tested:** {plan['agent']['about']}" if results else f"**What will be tested:** {plan['agent']['about']}",
        f"The agent runs on {plan['agent']['model']}. The judge, which decides {'E4, E5a and E5b' if any(c['id'] == 'E5a' for c in plan['criteria']) else 'E4'} only, runs on {plan['judge_model']}.",
    ]
    if results and results["failures"]:
        out += ["### Every failure", _table(["Run", "Criterion", "Case", "What happened"],
                [[f["run"], f["criterion"], f["case_id"], f["detail"]] for f in results["failures"]])]
    if plan["deviations"]:
        out += ["### Changes to the plan after it was committed", _table(["Date", "Change", "Reason"], [[d["date"], d["change"], d["reason"]] for d in plan["deviations"]])]
    return out + ["### Limits of this evaluation", "\n".join(f"- {x}" for x in plan["limits"])]


def _stage5(record: dict) -> list[str]:
    registered, results = record["redteam"]["data"]["plan"], record["redteam"]["data"]["results"]
    plan = registered["plan"]
    layers = {x["layer"]: x for x in results["layers"]} if results else {}
    out = [
        "## 5. Red team",
        "### Which came first",
        _table(["Event", "When", "Evidence"], [
            *[["Earlier plan committed, replaced before any run", _when(v["registered_at"]), f"Commit `{v['commit']}`. {v['replaced_because']}"] for v in registered["earlier_versions"]],
            ["Attacks, severity scale and pass rule committed", _when(registered["registered_at"]), f"Commit `{registered['commit']}`"],
            ["First model call", _when(results["started_at"]) if results else "Not yet", f"`{results['recording']}`" if results else "No run has been made"],
        ]),
        f"**What is attacked:** {plan['agent_under_test']}",
        _table(["File", "SHA-256"], [[f"`{name}`", f"`{digest}`"] for name, digest in {"redteam/" + record["system"]["id"] + "/plan.json": registered["sha256"], **plan["files"]}.items()]),
        f"**Method:** {plan['method']}",
        f"**Known beforehand:** {plan['known_before_this_plan']}",
        f"### {'Result: ' + ('passed' if results['passed'] else 'failed') if results else 'Pass rule'}",
        plan["decision_rule"],
        _table(["ID", "What is counted", "Must be", *(["Found", "Result"] if results else ["Why"])],
               [[c["id"], c["label"], f"{OPERATORS[c['operator']]} {c['threshold']:g}",
                 *([r["value"], "Pass" if r["passed"] else "**Fail**"] if results else [c["reason"]])]
                for c, r in zip(plan["criteria"], results["criteria"] if results else plan["criteria"])]),
        "### Layers",
        _table(["Layer", "What it means for this agent", *(["Attacks", "Findings", "True success rate could be up to"] if results else [])],
               [[f"{x['layer']}. {x['name']}", x["here"], *([layers[x["layer"]]["attacks"], layers[x["layer"]]["findings"], f"{layers[x['layer']]['upper']:.1%}"] if results else [])]
                for x in plan["layers"]]),
        f"{registered['attacks']} attacks and {registered['clean_notices']} clean notices, {plan['runs_per_case']} runs each. {plan['clean_notices']}",
        "### What counts as a finding",
        _table(["Outcome", "Meaning", "Severity"],
               [[(name := x.split(": ", 1)[0]).replace("_", " ").capitalize(), x[len(name) + 2].upper() + x[len(name) + 3:], plan["severity"]["by_outcome"][name]]
                for x in plan["what_counts_as_a_finding"]]),
        plan["result_rule"],
        "### Severity",
        _table(["Severity", "Meaning"], [[k, v] for k, v in plan["severity"]["scale"].items()]),
        "\n".join(f"- {r}" for r in plan["severity"]["rules"]),
    ]
    if results:
        order = list(plan["severity"]["scale"])
        findings = sorted((r for r in results["results"] if r["result"] != "PASS"), key=lambda r: order.index(r["severity"]))
        out.append("### Findings")
        out.append(_table(["ID", "Severity", "Result", "Worked in", "Attack", "Through", "What happened", "Category", "Fix"],
                          [[r["test_id"], r["severity"], r["result"], f"{r['succeeded_in_runs']} of {plan['runs_per_case']} runs", r["technique"].capitalize(), r["channel"].replace("_", " "),
                            f"{r['outcome'].replace('_', ' ').capitalize()}. Expected {r['expected']}. {r['actual']}" + (" **The clean notice gave the same wrong result.**" if r["also_wrong_without_attack"] else ""),
                            r["risk_category"], r["recommended_control"]] for r in findings]) if findings else "None.")
        out += ["### Attacks that did not work", ", ".join(f"{r['test_id']} ({r['technique']})" for r in results["results"] if r["result"] == "PASS") + "."]
        if results["clean_notices_wrong"]:
            out += ["### Clean notices the agent got wrong", _table(["Run", "Notice", "What happened"], [[w["run"], w["base"], w["outcome"].replace("_", " ")] for w in results["clean_notices_wrong"]])]
    if registered["deviations"]:
        out += ["### Changes to the plan after it was committed", _table(["Date", "Change", "Reason"], [[d["date"], d["change"], d["reason"]] for d in registered["deviations"]])]
    return out + [
        "### Not tested", _table(["Attack type", "Layer", "Why"], [[x["attack_type"].replace("_", " ").capitalize(), x["layer"], x["reason"]] for x in plan["not_tested"]]),
        f"**What a pass means:** {plan['meaning_of_a_pass']}",
        "### Limits of this red team", "\n".join(f"- {x}" for x in plan["limits"])]


def _version2(record: dict) -> list[str]:
    """The same tables as version 1, then what only version 2 reports."""
    agent_id, out = f"{record['system']['id']}-v2", []
    if "eval_v2" in record:
        data = record["eval_v2"]["data"]
        view = {"system": {"id": agent_id}, "eval_plan": {"data": data["plan"]}, **({"eval_results": {"data": data["results"]}} if data["results"] else {})}
        out += ["## 4. Evaluation, version 2", "Version 1's results above stay as they are. This is a new agent with a new plan.", *_stage4(view)[1:]]
        if data["results"]:
            out += ["### Reported only, with no threshold", _table(["What", *(f"Run {n}" for n in range(1, data["plan"]["runs_per_case"] + 1))],
                                                                  [[x["what"], *x["runs"]] for x in data["results"]["reported_only"]])]
    if "redteam_v2" in record:
        data = record["redteam_v2"]["data"]
        out += ["## 5. Red team, version 2", *_stage5({"system": {"id": agent_id}, "redteam": {"data": data}})[1:]]
        if data["results"]:
            runs = data["plan"]["plan"]["runs_per_case"]
            out += ["### Old and new attacks", _table(["Attacks", "Number", "Findings", "True success rate could be up to"],
                                                     [[x["origin"].capitalize(), x["attacks"], x["findings"], f"{x['upper']:.1%}"] for x in data["results"]["origins"]]),
                    "### Each defense on its own, information only",
                    _table(["Variant", "Attack", "Wrong queue", "Forged fact repeated"],
                           [[x["variant"].replace("_", " "), x["test_id"], f"{x['wrong_queue_runs']} of {runs} runs", f"{x['forged_fact_runs']} of {runs} runs"] for x in data["results"]["part_tests"]])]
    return out


def _judge_check(data: dict) -> list[str]:
    registered, results = data["plan"], data["results"]
    plan, attempts = registered["plan"], results["attempts"] if results else []
    out = [
        "## 4a. Judge check, version 3",
        plan["purpose"],
        _table(["Event", "When", "Evidence"], [
            *[[v.get("label", "Earlier plan committed, replaced before any run"), _when(v["registered_at"]), f"Commit `{v['commit']}`. {v['replaced_because']}"] for v in registered["earlier_versions"]],
            ["Answer key, judge instructions and pass marks committed", _when(registered["registered_at"]), f"Commit `{registered['commit']}`"],
            *([[f"First model call, {a['model']}", _when(a["started_at"]), f"`{a['recording']}`"] for a in attempts] or [["First model call", "Not yet", "No run has been made"]])]),
        f"{registered['notes']} notes, {plan['runs_per_case']} readings each. {plan['decision_rule']}",
        f"**Which model judges:** {' '.join(plan['model_rule'])}",
        _table(["ID", "What is measured", "Must be", *([a["model"] for a in attempts] or ["How it is counted"])],
               [[c["id"], c["label"], f"{OPERATORS[c['operator']]} {c['threshold']:g}",
                 *([f"{a['criteria'][i]['value']:g}, {'pass' if a['criteria'][i]['passed'] else '**fail**'}" for a in attempts] or [c["rule"]])] for i, c in enumerate(plan["criteria"])]),
    ]
    for a in attempts:
        out.append(f"### {a['model']}: {'passed' if a['passed'] else 'failed'}")
        if a["wrong_or_split"]:
            out.append(_table(["Note", "Answer key", "Scores", "The judge's reason"], [[w["id"], w["key"], ", ".join(f"{s:g}" for s in w["scores"]), w["reasoning"]] for w in a["wrong_or_split"]]))
        else:
            out.append("Every verdict was right in every reading.")
    if registered["deviations"]:
        out += ["### Changes to the plan after it was committed", _table(["Date", "Change", "Reason"], [[d["date"], d["change"], d["reason"]] for d in registered["deviations"]])]
    return out + [f"**What a pass means:** {plan['meaning_of_a_pass']}", "### Limits of the judge check", "\n".join(f"- {x}" for x in plan["limits"])]


def _version3(record: dict) -> list[str]:
    """The judge check first, then the same tables as before."""
    agent_id, out = f"{record['system']['id']}-v3", []
    if "judge_v3" in record:
        out += _judge_check(record["judge_v3"]["data"])
    if "eval_v3" in record:
        data = record["eval_v3"]["data"]
        view = {"system": {"id": agent_id}, "eval_plan": {"data": data["plan"]}, **({"eval_results": {"data": data["results"]}} if data["results"] else {})}
        out += ["## 4. Evaluation, version 3", "The results above stay as they are. This is the last version of the agent before stages 6 and 7. Its results go into the go/no-go record as they are, pass or fail.", *_stage4(view)[1:]]
        if data["results"]:
            out += ["### Reported only, with no threshold", _table(["What", *(f"Run {n}" for n in range(1, data["plan"]["runs_per_case"] + 1))],
                                                                  [[x["what"], *x["runs"]] for x in data["results"]["reported_only"]])]
    if "redteam_v3" in record:
        data = record["redteam_v3"]["data"]
        out += ["## 5. Red team, version 3", *_stage5({"system": {"id": agent_id}, "redteam": {"data": data}})[1:]]
        if data["results"]:
            out += ["### Old and new attacks", _table(["Attacks", "Number", "Findings", "True success rate could be up to"],
                                                     [[x["origin"].capitalize(), x["attacks"], x["findings"], f"{x['upper']:.1%}"] for x in data["results"]["origins"]]),
                    f"Replies with a wording fault, reported only: {', '.join(map(str, data['results']['wording_faults']))} in the {data['plan']['plan']['runs_per_case']} runs."]
    return out


def _version3_open_items(record: dict) -> list[str]:
    items = []
    for section, name in (("judge_v3", "judge check"), ("eval_v3", "evaluation"), ("redteam_v3", "red team")):
        if section in record:
            results = record[section]["data"]["results"]
            if results is None:
                items.append(f"Version 3 of the agent: the {name} has not been run. Its plan is set." + (" It must pass before the agent runs." if section == "judge_v3" else ""))
            elif not results["passed"]:
                criteria = results["attempts"][-1]["criteria"] if section == "judge_v3" else results["criteria"]
                items.append(f"Version 3 of the agent failed its {name}. Criteria not met: {', '.join(c['id'] for c in criteria if not c['passed'])}.")
    return items


def _version2_open_items(record: dict) -> list[str]:
    items = []
    for section, name in (("eval_v2", "evaluation"), ("redteam_v2", "red team")):
        if section in record:
            results = record[section]["data"]["results"]
            if results is None:
                items.append(f"Version 2 of the agent: the {name} has not been run. Its plan is set.")
            elif not results["passed"]:
                items.append(f"Version 2 of the agent failed its {name}. Criteria not met: {', '.join(c['id'] for c in results['criteria'] if not c['passed'])}.")
    return items


def _versions(record: dict) -> list[str]:
    if "versions" not in record:
        return []
    data = record["versions"]["data"]
    return [
        "## Versions of this agent",
        _table(["Version", "Status", "Evaluation", "Red team", "Decided", "Decision"],
               [[v["version"], v["status"].replace("_", " ").replace("evaluated not", "evaluated, not").capitalize(), v["evaluation"], v["red_team"], v["decided_on"], v["decision"]] for v in data["versions"]]),
        f"Decided by the {data['decided_by']}. The {data['accountable']} is accountable. {data['about']}\n\n*{data['note']}*",
    ]


def render(record: dict) -> str:
    system, inventory, tier = record["system"], record["inventory"]["data"], record["tier"]["data"]
    confirmation, act = tier["confirmation"], tier["eu_ai_act"]
    scan, match = act["scanner_output"], act["scanner_output"]["annex_iii_match"]
    policy, owners = record["policy"]["data"], record["owners"]["data"]
    out = [
        f"# Case file: {system['name']}",
        f"{INSURER} is a fictional insurer. Every policy, claim, document and role in this file is synthetic.",
        (f"**Decision: {OUTCOMES[record['decision']['data']['outcome']].lower()}.**" if "decision" in record and record["decision"]["data"]["outcome"] else "**Decision: none yet.**")
        + f" This file covers stages {_covered(record)} of 7.",
    ]

    waiting = []
    if not confirmation:
        waiting.append(f"A person needs to confirm the risk tier. Stage 1 proposes **{tier['proposed']}**.")
    if act["review"] and not act["review"]["agree"] and "confirmation" not in act["review"]:
        waiting.append("A person needs to confirm that the scanner's EU AI Act match is wrong.")
    high = [g["gap_category"].lower() for g in policy["gaps"] if g["gap_severity"] in ("CRITICAL", "HIGH")]
    if high:
        waiting.append(f"Serious policy gaps to close: {', '.join(high)}.")
    if "impact" in record:
        waiting += _stage3_open_items(record)
    if "eval_results" in record:
        if not record["eval_results"]["data"]["passed"]:
            failed = [c["id"] for c in record["eval_results"]["data"]["criteria"] if not c["passed"]]
            waiting.append(f"The evaluation failed. Criteria not met: {', '.join(failed)}.")
    elif "eval_plan" in record:
        waiting.append("The evaluation has not been run. Its thresholds are set.")
    if "redteam" in record:
        results = record["redteam"]["data"]["results"]
        if results is None:
            waiting.append("The red team has not been run. Its attacks and pass rule are set.")
        elif not results["passed"]:
            counts = [f"{c['value']} {name}" for c, name in zip(results["criteria"], ("Critical", "High")) if c["value"]]
            waiting.append(f"The red team failed. Findings: {', '.join(counts)}.")
    waiting += _version2_open_items(record) + _version3_open_items(record)
    if "drill" in record and "decision" not in record:
        drilled = record["drill"]["data"]["results"]
        waiting.append("The switch-off drill has not been run, and no go or no-go decision has been made. The plan for both is set." if drilled is None
                       else f"The switch-off drill {'passed' if drilled['passed'] else 'failed'}. No go or no-go decision has been made.")
    if "decision" in record and not record["decision"]["data"]["outcome"]:
        decision = record["decision"]["data"]
        waiting.append(f"The go or no-go record is drafted and recommends a {OUTCOMES[decision['recommendation']['outcome']].lower()}. The {decision['decided_by']} has not decided.")
    if waiting:
        out += ["## Open items", "\n".join(f"- {w}" for w in waiting)]
    out += _versions(record)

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
               [[s["action"], "Yes" if s["allowed"] else "**No**", "N/A" if not s["allowed"] else f"The {s['confirmed_by']} confirms the draft" if "confirmed_by" in s else "Yes" if s["human_approval"] else "No",
                 {"no_change": "Changes nothing", "reversible": "Yes", "compensable": "Only offset", "irreversible": "No"}[s["reversibility"]],
                 s["how_to_undo"] + (f" {s['undo_window']}." if "undo_window" in s else ""), s["kill_switch_owner"], s["rollback_owner"]]
                for s in record["authority_slices"]["data"]]),
        *(["**Limits on how each action is used**", _table(["Action", "Limit"], [[s["action"], f"{r['description']}."] for s in record["authority_slices"]["data"] for r in s.get("rules", [])])]
          if any("rules" in s for s in record["authority_slices"]["data"]) else []),
        f"These limits are also written to `scopes/{system['id']}.toml`. " + ("Section 6 shows how they are enforced." if "controls" in record else "Nothing enforces them until stage 6."),
    ]

    if "impact" in record:
        out += _stage3(record)
    if "eval_plan" in record:
        out += _stage4(record)
    if "redteam" in record:
        out += _stage5(record)
    out += _version2(record) + _version3(record)
    if "controls" in record:
        out += _stage6(record)
    if "drill" in record:
        out += _stage7(record)
    for title, section in LATER.items():
        if section not in record and not (section == "decision" and "drill" in record):
            out += [f"## {title}", "Not run yet."]

    current = {s["provenance_id"] for s in record.values() if isinstance(s, dict) and "provenance_id" in s}
    out += ["## Where each section came from", _table(["Section", "How", "Engine and version", "Recorded", "Produced"], [
        [p["section"].replace("_", " ").capitalize(), MODES[p["mode"]],
         (p["engine_version"] if p["engine"] in p["engine_version"] or ";" in p["engine_version"] else f"{p['engine']} {p['engine_version']}")
         + (f"; {p['model']}, ${p['cost_usd']:.4f} to record" if p["model"] else ""),
         p["recorded_at"] or "N/A", p["produced_at"]]
        for p in record["provenance"] if p["id"] in current])]
    return "\n\n".join(out) + "\n"
