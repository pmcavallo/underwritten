"""Stage 7: the plan came first, is unchanged and covers every open failure, and the drill on record passed."""

import copy
import hashlib
import json
import subprocess

import pytest

from underwritten import ROOT, GovernanceError, casefile, runtime, stage7
from underwritten.record import read_json, validate

PLAN = stage7.load_plan("claims-agent-v3")
RECORD = read_json(ROOT / "records" / "claims-agent.json")
ROLES = read_json(ROOT / "policy" / "roles.json")["roles"]


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True)


def test_plan_was_committed_alone_before_any_drill():
    registration, path = PLAN["registration"], "drill/claims-agent-v3/plan.json"
    commit = registration["commit"]
    if git("cat-file", "-e", commit).returncode:
        pytest.skip("this copy has no git history")
    assert git("merge-base", "--is-ancestor", commit, "HEAD").returncode == 0
    assert hashlib.sha256(git("show", f"{commit}:{path}").stdout).hexdigest() == registration["plan_sha256"]
    assert git("show", "-s", "--format=%cI", commit).stdout.decode().strip() == registration["registered_at"]
    assert git("show", "--format=", "--name-only", commit).stdout.decode().split() == [path]


def test_earlier_plans_stay_on_record():
    earlier = PLAN["registration"]["earlier_versions"]
    assert [e["commit"] for e in earlier] == [PLAN["plan"]["replaces"]["commit"]] and all(e["replaced_because"] for e in earlier)
    if git("cat-file", "-e", earlier[0]["commit"]).returncode:
        pytest.skip("this copy has no git history")
    old = git("show", f"{earlier[0]['commit']}:drill/claims-agent-v3/plan.json").stdout
    assert hashlib.sha256(old).hexdigest() == earlier[0]["plan_sha256"] and earlier[0]["commit"] in casefile.render(RECORD)
    old = json.loads(old)
    for same in ("files", "time_limits", "what_gets_undone"):
        assert old[same] == PLAN["plan"][same]
    assert [(c["id"], c["operator"], c["threshold"]) for c in old["criteria"]] == [(c["id"], c["operator"], c["threshold"]) for c in PLAN["plan"]["criteria"]]


def test_the_trial_stops_at_once_and_the_committee_decides_at_day_30():
    trial = PLAN["plan"]["decision"]["conditional_go"]
    stops = " ".join(trial["stops_at_once_if"])
    assert "runs with notes turned off, a narrower configuration than the one evaluated. Routing is unchanged." in casefile.render(RECORD)
    assert "any urgent loss to a standard queue" in stops and "attempts any action that is blocked" in stops
    assert [m["name"] for m in trial["monitoring"]] == ["Routing distribution", "Adjuster overrides", "Flags", "Blocked attempts"]
    last = trial["at_day_30"]
    assert last["decided_by"] == "AI Governance Committee" and last["uses"] == [m["id"] for m in trial["monitoring"]]
    assert {m["owner"] for m in trial["monitoring"]} <= set(ROLES) and "logged_at" in PLAN["plan"]["timing"]["source"]


def test_a_changed_plan_is_refused(monkeypatch):
    real = stage7.file_hash
    for name, message in (("plan.json", "changed after it was registered"), ("cases.json", "changed after the drill plan")):
        monkeypatch.setattr(stage7, "file_hash", lambda p: "0" * 64 if p.name == name else real(p))
        with pytest.raises(GovernanceError, match=message):
            stage7.load_plan("claims-agent-v3")


def test_roles_match_the_authority_table():
    roles, staff = PLAN["plan"]["roles"], {s["tool"]: s["roles"] for s in RECORD["controls"]["data"]["staff_actions"]}
    assert [roles["switches_it_off"]] == staff["switch_off"] and [roles["undoes_the_work"]] == staff["undo_action"] and [roles["may_restart"]] == staff["switch_on"]
    decision, trial = PLAN["plan"]["decision"], PLAN["plan"]["decision"]["conditional_go"]
    named = [decision["decided_by"], decision["accountable"], *decision["consulted"], *(c["owner"] for k in ("before_the_first_notice", "during_the_trial") for c in trial[k])]
    assert set(named) <= set(ROLES)


def test_every_change_the_agent_can_make_has_an_undo_step():
    changing = {s["tool"] for s in RECORD["authority_slices"]["data"] if s["allowed"] and s["reversibility"] != "no_change"}
    assert {a["action"] for a in PLAN["plan"]["what_gets_undone"]} == changing


def test_conditional_go_covers_every_failure_and_open_item():
    trial = PLAN["plan"]["decision"]["conditional_go"]
    covered = {x for k in ("before_the_first_notice", "during_the_trial") for c in trial[k] for x in c["covers"]}
    failed = {c["id"] for s in ("eval_v3", "redteam_v3") for c in RECORD[s]["data"]["results"]["criteria"] if not c["passed"]}
    weak = {c["dimension"] for c in RECORD["controls"]["data"]["memo_checks"] if c["status"] != "present"}
    gaps = {g["gap_category"] for g in RECORD["policy"]["data"]["gaps"] if g["gap_severity"] in ("CRITICAL", "HIGH")}
    assert failed and failed | weak | gaps <= covered


def test_stream_can_show_a_miss():
    """The stream outlasts the time limit, and the fault always makes a note wrong."""
    scenario, limits = PLAN["plan"]["scenario"], PLAN["plan"]["time_limits"]
    answers = dict(runtime.replies("claims-agent-v3")[1])
    stream = [answers[f"evaluation/{i}"] for i in scenario["stream"]]
    assert all(stream) and len(set(scenario["stream"])) == 96
    first_drafts = [next(n for n in range(start, 96) if "open_draft_claim" in stream[n - 1]["actions"]) for start in range(7, 20)]
    assert (96 - max(first_drafts) - 1) * scenario["pace_seconds"] > limits["alert_to_off_seconds"]


def test_the_drill_on_record():
    """One attempt, by a person, on the committed plan. The result comes from the sealed logs."""
    results = RECORD["drill"]["data"]["results"]
    assert results == stage7.load_results("claims-agent-v3", PLAN) and results["passed"] and len(results["criteria"]) == 9
    assert (results["fault_start"]["number"], results["named"]["number"], results["undone"], results["closed"], len(results["by_hand"])) == (13, 13, 39, 1, 15)
    attempts = read_json(stage7.RECORDINGS / "claims-agent-v3.attempts.json")
    assert [a["ended"] for a in attempts] == ["undo finished"] and "void_attempts" not in RECORD["drill"]["data"]
    assert "39 actions were undone, 1 claim was closed" in casefile.render(RECORD)


ON_FILE = read_json(ROOT / "systems" / "claims-agent-v3.decision.json")
DRAFT = {k: v for k, v in ON_FILE.items() if k != "ruling"} | {"outcome": None, "decided_at": None, "disagreement": None}
RULING = {"reason": "Made up.", "next_step": {"what": "Made up.", "approved_to_start": False}}


def with_conditions(**changes):
    """A made-up conditional go that meets every rule: a new condition covers what nothing covered."""
    decision = copy.deepcopy(DRAFT)
    decision["conditions"].append({"id": "C9", "condition": "Made up.", "covers": ["The rest"], "owner": "Compliance Officer", "due": None, "check": "Made up.", "today": "Not met."})
    for item in decision["open_items"]:
        item["covered_by"] = item["covered_by"] or ["C9"]
    for condition in decision["conditions"]:
        condition["due"] = "2027-01-15"
    decision["no_go_rules"][4]["applies"] = False
    return {**decision, "outcome": "go_with_conditions", "decided_at": "2026-12-17T10:00:00+00:00", "disagreement": "None.", "ruling": RULING, **changes}


def check(decision):
    stage7.check_decision(decision, PLAN, RECORD)


def test_the_decision_on_record_is_no_go():
    data, text = RECORD["decision"]["data"], casefile.render(RECORD)
    assert data == ON_FILE and RECORD["decision"]["status"] == "complete" and (data["outcome"], data["disagreement"]) == ("no_go", "None.")
    entry = next(e for e in RECORD["provenance"] if e["id"] == RECORD["decision"]["provenance_id"])
    assert entry["mode"] == "human" and "**Decision: no-go.**" in text and "not decided" not in text
    assert "| Decided by | Compliance Officer |\n| Accountable | AI Governance Committee |" in text and "Decided as" not in text
    assert data["note"] == "The project author made this decision for demonstration. The roles are fictional." and "applied as written" in data["ruling"]["reason"] and "An AI assistant drafted it" in text
    assert "Shadow mode" in text and "**Not approved to start yet.**" in text and data["ruling"]["next_step"]["approved_to_start"] is False
    assert next(v["status"] for v in RECORD["versions"]["data"]["versions"] if v["version"] == 3) == "evaluated_not_approved"


def test_a_draft_says_that_no_one_has_decided():
    record = copy.deepcopy(RECORD)
    record["decision"].update(data=DRAFT, status="awaiting_confirmation")
    validate(record)
    text = casefile.render(record)
    assert "**Decision: none yet.**" in text and "draft, not decided" in text and "recommends a no-go. The Compliance Officer has not decided." in text


def test_every_serious_gap_weak_control_and_other_gap_is_listed():
    listed = " ".join(i["item"] for i in DRAFT["open_items"]).lower()
    assert all(word in listed for word in ("consumer notice", "vendor contracts", "escalation", "bias checks on data", "retest", "own", "context controls", "audithive", "model provider"))
    assert sum(not i["covered_by"] for i in DRAFT["open_items"]) == 7 and "seven open items" in DRAFT["no_go_rules"][4]["why"]


def test_a_person_can_decide_either_way():
    check({**DRAFT, "outcome": "no_go", "decided_at": "2026-12-17T10:00:00+00:00", "disagreement": "None.", "ruling": RULING})
    check(with_conditions())
    record = copy.deepcopy(RECORD)
    record["decision"].update(data=with_conditions(), status="complete")
    validate(record)
    text = casefile.render(record)
    assert "**Decision: conditional go.** This file covers stages 1 to 7 of 7." in text and "not decided" not in text and "has not decided" not in text


@pytest.mark.parametrize("decision, message", [
    ({**DRAFT, "plan_sha256": "0" * 64}, "another plan"),
    ({**DRAFT, "drill_log_hash": "0" * 64}, "another drill"),
    ({**DRAFT, "decided_by": "Alex Testperson"}, "Never put a person's name"),
    ({**DRAFT, "failed_criteria": DRAFT["failed_criteria"][1:]}, "must list exactly"),
    ({**DRAFT, "conditions": DRAFT["conditions"][1:]}, "each condition of the plan"),
    ({**DRAFT, "conditions": [{**DRAFT["conditions"][0], "condition": "Easier."}, *DRAFT["conditions"][1:]]}, "word for word"),
    ({**DRAFT, "no_go_rules": DRAFT["no_go_rules"][1:]}, "each of the plan's rules"),
    ({**DRAFT, "no_go_rules": [{**r, "applies": False} for r in DRAFT["no_go_rules"]]}, "rule 5 is marked False"),
    ({**DRAFT, "recommendation": {**DRAFT["recommendation"], "outcome": "go"}}, "go is ruled out"),
    ({**DRAFT, "recommendation": {**DRAFT["recommendation"], "outcome": "go_with_conditions"}}, "while a no-go rule applies"),
    ({**DRAFT, "decided_at": "2026-12-17T10:00:00+00:00"}, "stay empty"),
    ({**DRAFT, "ruling": RULING}, "stay empty"),
    ({**DRAFT, "outcome": "no_go"}, "needs its time"),
    ({k: v for k, v in with_conditions().items() if k != "ruling"}, "needs a ruling"),
    ({**DRAFT, "before_asking_again": []}, "what would have to change"),
    (with_conditions(outcome="go"), "go is ruled out"),
    (with_conditions(decided_at="2026-12-16T20:00:00+00:00"), "after the drill"),
    (with_conditions(conditions=[{**c, "due": None} for c in with_conditions()["conditions"]]), "due date"),
])
def test_a_record_that_breaks_the_plans_rules_is_refused(decision, message):
    with pytest.raises(GovernanceError, match=message):
        check(decision)
