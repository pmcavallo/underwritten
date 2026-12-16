"""Stage 7, before the drill: the plan came first, is unchanged and covers every open failure."""

import hashlib
import subprocess

import pytest

from underwritten import ROOT, GovernanceError, casefile, runtime, stage7
from underwritten.record import read_json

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


def test_no_drill_and_no_decision_yet():
    assert RECORD["drill"]["status"] == "partial" and RECORD["drill"]["data"]["results"] is None and "decision" not in RECORD
    assert "**Decision: none yet.**" in casefile.render(RECORD) and not (ROOT / "recordings" / "drill").exists()
