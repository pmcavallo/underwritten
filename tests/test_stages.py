import copy
import json
import socket
import tomllib

import pytest

from underwritten import ROOT, SYSTEM_IDS, GovernanceError, casefile, stage1, stage2, stage3
from underwritten.adapters import productionproof
from underwritten.adapters.harness import staff_slices
from underwritten.cli import govern, main
from underwritten.record import load_or_new, read_json, validate


def definition(system_id="claims-agent"):
    return read_json(ROOT / "systems" / f"{system_id}.json")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("replay mode tried to open a connection")
    monkeypatch.setattr(socket.socket, "connect", refuse)


@pytest.mark.parametrize("system_id", SYSTEM_IDS)
def test_govern_writes_a_valid_record_scope_and_case_file(system_id, tmp_path):
    record = govern(system_id, tmp_path)
    validate(read_json(tmp_path / "records" / f"{system_id}.json"))
    text = (tmp_path / "casefiles" / f"{system_id}.md").read_text(encoding="utf-8")
    assert "fictional insurer" in text and "synthetic" in text
    assert "—" not in text
    for rule in record["tier"]["data"]["rules"]:
        assert rule["source_url"] in text and rule["verified_on"] in text
    scope = tomllib.loads((tmp_path / "scopes" / f"{system_id}.toml").read_text(encoding="utf-8"))
    assert scope["allowed_tools"] == [s["tool"] for s in definition(system_id)["slices"] if s["allowed"]]
    assert set(scope["rationale"]) == set(scope["allowed_tools"])


def test_rerun_changes_nothing(tmp_path):
    govern("claims-agent", tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    govern("claims-agent", tmp_path)
    assert before == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_changed_section_appends_provenance(tmp_path):
    record = govern("claims-agent", tmp_path)
    before = copy.deepcopy(record["provenance"])
    changed = definition()
    changed["inventory"]["users"] = "Claims intake staff"
    stage1.run(record, changed)
    assert record["provenance"][:len(before)] == before
    assert len(record["provenance"]) == len(before) + 1
    validate(record)


@pytest.mark.parametrize("system_id, tier, point", [
    ("claims-agent", "high", "5(d)"), ("life-uw-score", "high", "5(c)"), ("policy-assistant", "medium", None),
    ("reply-drafter", "medium", None), ("vendor-fraud", "high", None),
])
def test_tiers_and_act_labels(system_id, tier, point, tmp_path):
    data = govern(system_id, tmp_path)["tier"]["data"]
    assert (data["proposed"], data["eu_ai_act"]["annex_iii_point"]) == (tier, point)


def test_tier_is_never_confirmed_by_the_code(tmp_path):
    d = definition()
    d["tier_confirmation"] = None
    record = load_or_new(tmp_path / "none.json", d["system"])
    stage1.run(record, d)
    stage2.run(record, d)
    validate(record)
    assert record["tier"]["status"] == "awaiting_confirmation" and record["tier"]["data"]["confirmation"] is None
    assert "**Proposed: high.** Not yet confirmed." in casefile.render(record)


def test_disputed_match_adds_no_act_citation(tmp_path):
    rules = govern("claims-agent", tmp_path)["tier"]["data"]["rules"]
    assert not any("Annex III" in r["section"] for r in rules)


def test_unchecked_scanner_label_stops_stage_1():
    with pytest.raises(GovernanceError, match="has not been checked"):
        stage1.act_label({"subcategory_id": "6a"})


@pytest.mark.parametrize("system_id", SYSTEM_IDS)
def test_confirmed_tier_names_roles_and_carries_the_note(system_id, tmp_path):
    tier = govern(system_id, tmp_path)["tier"]
    confirmation = tier["data"]["confirmation"]
    assert tier["status"] == "complete" and confirmation["tier"] == tier["data"]["proposed"]
    text = (tmp_path / "casefiles" / f"{system_id}.md").read_text(encoding="utf-8")
    assert "by the Compliance Officer" in text and "The AI Governance Committee is accountable" in text
    assert "project author made this decision for demonstration" in text


@pytest.mark.parametrize("field", ["confirmed_by", "accountable"])
def test_a_name_cannot_confirm_a_tier(field, tmp_path):
    d = definition()
    d["tier_confirmation"][field] = "Alex Testperson"
    with pytest.raises(GovernanceError, match="Never put a person's name"):
        stage1.run(load_or_new(tmp_path / "none.json", d["system"]), d)


def test_scanner_dispute_stays_open_until_confirmed(tmp_path):
    open_item = "confirm that the scanner's EU AI Act match is wrong"
    d = definition()
    record = load_or_new(tmp_path / "none.json", d["system"])
    stage2.run(record, d)
    stage1.run(record, d)
    assert open_item not in casefile.render(record) and "**Match rejected.**" in casefile.render(record)
    del d["scanner_review"]["confirmation"]
    stage1.run(record, d)
    validate(record)
    assert open_item in casefile.render(record) and "**Match disputed.**" in casefile.render(record)


def test_a_name_cannot_confirm_a_scanner_review(tmp_path):
    d = definition()
    d["scanner_review"]["confirmation"]["confirmed_by"] = "Alex Testperson"
    with pytest.raises(GovernanceError, match="Never put a person's name"):
        stage1.run(load_or_new(tmp_path / "none.json", d["system"]), d)


def test_irreversible_action_needs_approval():
    d = definition("reply-drafter")
    d["slices"][2]["human_approval"] = False
    with pytest.raises(GovernanceError, match="cannot be undone"):
        stage2.check_slices(d["slices"], d["system"]["tools"])


def test_every_tool_needs_a_slice():
    d = definition()
    with pytest.raises(GovernanceError, match="exactly one authority slice"):
        stage2.check_slices(d["slices"][1:], d["system"]["tools"])


@pytest.mark.parametrize("owner", ["kill_switch_owner", "rollback_owner"])
def test_slice_owners_must_be_known_roles(owner):
    d = definition()
    d["slices"][0][owner] = ""
    with pytest.raises(GovernanceError, match=owner):
        stage2.check_slices(d["slices"], d["system"]["tools"])


def test_validator_must_be_independent():
    a = definition()["assignments"]
    a["validator"] = a["technical_owner"]
    with pytest.raises(GovernanceError, match="independent"):
        stage2.check_assignments(a)


REGISTER = """# Production Risk Assessment

## 1. Executive Summary
Made-up test text.

## 2. Risk Register

| Risk ID | Description | Category | Severity | Likelihood | Impact | Mitigation Strategy | Status |
|---|---|---|---|---|---|---|---|
| R-01 | Notice text steers the agent | **Model risks** | **High** | Medium | Wrong routing | Treat text as data \\| test it | Open |
| R-02 | No drill | Operational | Critical | High | Slow stop | Run a drill | Mitigated |

## 3. Identified Gaps
| Not | a | risk |
"""


def made_up_recording(d, **changes):
    return {"engine": "ProductionProof", "engine_version": "test", "model": "test-model", "recorded_at": "2026-01-01T00:00:00+00:00",
            "stop_reason": "end_turn", "usage": {"input_tokens": 1, "output_tokens": 1}, "cost_usd": 0.001,
            "input_sha256": productionproof.fingerprint(productionproof.project_text(d)), "output": REGISTER, **changes}


@pytest.fixture
def recordings(tmp_path, monkeypatch):
    folder = tmp_path / "productionproof"
    folder.mkdir()
    monkeypatch.setattr(productionproof, "RECORDINGS", folder)
    return folder


def run_stages(d, review=None):
    """Stages 1 and 2 on the inventory's entry, then stage 3 on the one it assessed."""
    current = definition()
    record = load_or_new(ROOT / "no-such-record.json", current["system"])
    stage1.run(record, current)
    stage2.run(record, current)
    stage3.run(record, d, review)
    validate(record)
    return record


def test_stage_3_says_when_the_register_is_not_recorded(recordings):
    record = run_stages(definition("claims-agent.v1"))
    text = casefile.render(record)
    assert "risk_register" not in record and "Not recorded yet." in text and "covers stages 1 to 3" in text
    assert "MROps was not run" in text and record["provenance"][-1]["mode"] == "authored"


def test_stage_3_builds_the_register_from_a_recording(recordings):
    d = definition("claims-agent.v1")
    (recordings / "claims-agent.json").write_text(json.dumps(made_up_recording(d)), encoding="utf-8")
    record = run_stages(d)
    first, second = record["risk_register"]["data"]["risks"]
    assert (first["category"], first["severity"], first["owner"]) == ("model", "High", "AI Engineering Lead")
    assert first["mitigation"] == "Treat text as data | test it"
    assert (second["owner"], second["status"]) == ("Claims Operations Manager", "open")
    assert record["risk_register"]["status"] == "awaiting_confirmation"
    assert (record["provenance"][-1]["model"], record["provenance"][-1]["cost_usd"]) == ("test-model", 0.001)
    assert "No person has reviewed them" in casefile.render(record)


@pytest.mark.parametrize("changes, message", [
    ({"input_sha256": "stale"}, "Record it again"),
    ({"stop_reason": "max_tokens"}, "incomplete"),
    ({"output": "No table here."}, "no risk register table"),
    ({"output": REGISTER.replace("Operational", "Astrology")}, "unknown risk category"),
    ({"output": REGISTER.replace("| Critical |", "| Severe |")}, "unknown severity"),
    ({"output": REGISTER.replace("R-02", "R-01")}, "repeats a risk ID"),
])
def test_bad_recordings_are_refused(recordings, changes, message):
    d = definition("claims-agent.v1")
    (recordings / "claims-agent.json").write_text(json.dumps(made_up_recording(d, **changes)), encoding="utf-8")
    with pytest.raises(GovernanceError, match=message):
        run_stages(d)


def made_up_review(**changes):
    return {"reviewed_by": "Compliance Officer", "accountable": "AI Governance Committee", "reviewed_on": "2026-01-02",
            "note": "Project author review for demonstration; roles are fictional",
            "recording_sha256": productionproof.fingerprint(REGISTER),
            "risks": {"R-01": {"status": "partly_addressed", "note": "Half done.", "severity": "Low", "owner": "Compliance Officer"},
                      "R-02": {"status": "open", "note": "Reviewed, no change."}}, **changes}


def test_review_shows_both_values_and_leaves_the_register_alone(recordings):
    d = definition("claims-agent.v1")
    path = recordings / "claims-agent.json"
    path.write_text(json.dumps(made_up_recording(d)), encoding="utf-8")
    before = path.read_bytes()
    plain, reviewed = run_stages(d), run_stages(d, made_up_review(legal_references="Made-up legal finding."))
    assert "have not been checked" in casefile.render(plain)
    assert "have not been checked" not in casefile.render(reviewed) and "Made-up legal finding." in casefile.render(reviewed)
    assert path.read_bytes() == before
    assert reviewed["risk_register"]["data"] == plain["risk_register"]["data"]
    assert reviewed["risk_register"]["status"] == "complete" and reviewed["provenance"][-1]["mode"] == "human"
    text = casefile.render(reviewed)
    assert "| R-01 | High | **Low** | AI Engineering Lead | **Compliance Officer** | Open | **Partly addressed** | Half done. |" in text
    assert "| R-02 | Critical | Critical | Claims Operations Manager | Claims Operations Manager | Open | Open | Reviewed, no change. |" in text
    assert "changed 1 of 2 risks: R-01" in text and "The AI Governance Committee is accountable. The review" in text and "Project author review for demonstration" in text
    assert "needs to review the risk register" not in text and "No person has reviewed" not in text
    stage3.run(reviewed, d)
    assert "risk_review" not in reviewed and "needs to review the risk register" in casefile.render(reviewed)


@pytest.mark.parametrize("changes, message", [
    ({"reviewed_by": "Alex Testperson"}, "reviewed_by must be .* Never put a person's name"),
    ({"accountable": "Alex Testperson"}, "accountable must be .* Never put a person's name"),
    ({"accountable": None}, "accountable must be"),
    ({"recording_sha256": "0" * 64}, "Review it again"),
    ({"risks": {"R-01": {"status": "open", "note": "x"}}}, "R-02"),
    ({"risks": {"R-01": {"status": "open", "note": "x", "owner": "Alex Testperson"}, "R-02": {"status": "open", "note": "x"}}}, "must name a role"),
    ({"risks": {"R-01": {"status": "open", "note": "x", "severity": "High"}, "R-02": {"status": "open", "note": "x"}}}, "matches the recorded value"),
    ({"risks": {"R-01": {"status": "open", "note": "x", "rule": "no-such-rule"}, "R-02": {"status": "open", "note": "x"}}}, "not in data/rules.json"),
    ({"note": "Something else"}, "Project author review"),
])
def test_bad_reviews_are_refused(recordings, changes, message):
    d = definition("claims-agent.v1")
    (recordings / "claims-agent.json").write_text(json.dumps(made_up_recording(d)), encoding="utf-8")
    with pytest.raises(GovernanceError, match=message):
        run_stages(d, made_up_review(**changes))


def test_review_links_the_rule_it_names(recordings):
    d, review = definition("claims-agent.v1"), made_up_review()
    (recordings / "claims-agent.json").write_text(json.dumps(made_up_recording(d)), encoding="utf-8")
    review["risks"]["R-02"]["rule"] = "naic-bulletin"
    rule = read_json(ROOT / "data" / "rules.json")["naic-bulletin"]
    text = casefile.render(run_stages(d, review))
    assert f"[naic-bulletin](../data/rules.json). Source: [{rule['title']}]({rule['source_url']})" in text


def test_stage_3_assessed_version_1_and_says_so(tmp_path):
    """The inventory moved to version 3. The documents written for version 1 are kept and labeled."""
    old, new = definition("claims-agent.v1"), definition()
    record = govern("claims-agent", tmp_path)
    assert record["impact"]["data"]["intake_memo"] == old["intake_memo"] and "impact" not in new and "intake_memo" not in new
    assert "version 1 of the agent" in record["impact"]["data"]["describes"] and "with version 1 of the agent" in casefile.render(record)


def test_version_3_authority():
    slices = {s["tool"]: s for s in definition()["slices"]}
    agent = read_json(ROOT / "evaluation" / "claims-agent-v3" / "agent.json")
    assert set(slices) == {*agent["tools"], *agent["on_flag"]["effects"], "open_claim"}
    assert {t for t, s in slices.items() if not s["allowed"]} == {"open_claim", "deny_claim", "issue_payment"}
    rules = {t: {r["arg"]: r["allowed"] for r in s["rules"]} for t, s in slices.items() if "rules" in s}
    assert slices["open_draft_claim"]["confirmed_by"] == "Claims Adjuster" and rules["open_draft_claim"] == {"status": ["draft"]}
    assert rules["draft_adjuster_note"]["label"][0].startswith("Unverified draft") and rules["route_claim"]["queue"] == list(agent["queues"])
    assert all(rules[t] == {"effect_on_claim": ["none"]} for t in agent["on_flag"]["effects"])


def test_staff_actions_name_known_roles():
    d = definition()
    assert {r["allowed"][0] for s in staff_slices(d["staff_actions"], d["assignments"]) if s["tool"] == "switch_off" for r in s["rules"]} == {"Claims Operations Manager"}
    d["staff_actions"][0]["roles"] = ["Alex Testperson"]
    with pytest.raises(GovernanceError, match="roles must come from"):
        staff_slices(d["staff_actions"], d["assignments"])


def test_memo_must_cover_all_eight_checks():
    memo = definition("claims-agent.v1")["intake_memo"]
    memo["authorization_checks"][1] = memo["authorization_checks"][0]
    with pytest.raises(GovernanceError, match="eight authorization checks"):
        stage3.check_memo(memo)


def test_recording_stops_at_the_estimate(monkeypatch, capsys):
    monkeypatch.setattr(productionproof, "record", lambda *a: pytest.fail("made a call without approval"))
    assert productionproof.main(["no-such-folder", "claims-agent"]) == 0
    assert "No call made" in capsys.readouterr().out


def test_schema_rejects_a_broken_record(tmp_path):
    record = govern("claims-agent", tmp_path)
    record["synthetic_data"] = False
    record["policy"]["provenance_id"] = "p999"
    with pytest.raises(GovernanceError) as error:
        validate(record)
    assert "synthetic_data" in str(error.value) and "p999" in str(error.value)


def test_command_line(tmp_path, capsys):
    assert main(["all", "--out", str(tmp_path)]) == 0
    assert capsys.readouterr().out.count("tier, confirmed") == 5


def test_committed_outputs_match_the_code(tmp_path):
    """Records, scopes and case files in the repo are what the code writes today."""
    (tmp_path / "records").mkdir()
    for system_id in SYSTEM_IDS:
        saved = read_json(ROOT / "records" / f"{system_id}.json")
        (tmp_path / "records" / f"{system_id}.json").write_text(json.dumps(saved), encoding="utf-8")
        assert govern(system_id, tmp_path) == saved
        for name in (f"scopes/{system_id}.toml", f"casefiles/{system_id}.md"):
            assert (tmp_path / name).read_text(encoding="utf-8") == (ROOT / name).read_text(encoding="utf-8")


def test_a_paid_call_needs_room_under_the_hard_stop_and_replaces_nothing(monkeypatch, recordings, capsys):
    calls = []
    monkeypatch.setattr(productionproof, "record", lambda source, name, *rest: calls.append(name) or {"cost_usd": 0, "usage": {}, "stop_reason": "end_turn", "output": REGISTER})
    run = ["no-such-folder", "claims-agent", "--version", "3", "--approve"]
    assert productionproof.main(run) == 1 and productionproof.main([*run, "--limit", "0.004"]) == 1 and not calls
    assert "more than the limit" in capsys.readouterr().err
    (recordings / "claims-agent-v3.json").write_text("{}", encoding="utf-8")
    assert productionproof.main([*run, "--limit", "0.0045"]) == 1 and not calls
    (recordings / "claims-agent-v3.json").unlink()
    productionproof.main([*run, "--limit", "0.0045"])
    assert calls == ["claims-agent-v3"]


def test_version_3_has_its_own_register_and_version_1s_review_does_not_carry_over(recordings):
    first, current = definition("claims-agent.v1"), definition()
    (recordings / "claims-agent.json").write_text(json.dumps(made_up_recording(first)), encoding="utf-8")
    (recordings / "claims-agent-v3.json").write_text(json.dumps(made_up_recording(current)), encoding="utf-8")
    waiting = {"status": "unreviewed", "recording_sha256": productionproof.fingerprint(REGISTER)}
    record = run_stages(current, made_up_review())
    before = record["risk_register"], record["risk_review"]
    for review in (None, waiting):
        stage3.run(record, current, made_up_review(), review)
        validate(record)
        assert "risk_review_v3" not in record and record["risk_register_v3"]["status"] == "awaiting_confirmation"
        assert "needs to review version 3's risk register" in casefile.render(record)
    stage3.run(record, current, made_up_review(), made_up_review())
    validate(record)
    assert record["risk_register_v3"]["status"] == "complete" and "### Risk review for version 3" in casefile.render(record)
    assert (record["risk_register"], record["risk_review"]) == before
    with pytest.raises(GovernanceError, match="another recording"):
        stage3.run(record, current, made_up_review(), {**waiting, "recording_sha256": "0" * 64})


def test_an_earlier_attempt_is_shown_and_never_used(recordings):
    d = definition("claims-agent.v1")
    cut = made_up_recording(d, stop_reason="max_tokens", output=REGISTER.replace("R-01", "R-99"))
    (recordings / "claims-agent.attempt-1.json").write_text(json.dumps(cut), encoding="utf-8")
    assert "risk_register" not in run_stages(d)
    (recordings / "claims-agent.json").write_text(json.dumps(made_up_recording(d)), encoding="utf-8")
    text = casefile.render(run_stages(d))
    assert "Attempt 1," in text and "claims-agent.attempt-1.json" in text and "R-99" not in text


def test_a_category_with_a_subtype_is_read_and_an_unknown_one_is_still_refused():
    assert productionproof.parse_risks(REGISTER.replace("**Model risks**", "Model: Hallucination"))[0]["category"] == "model"
    with pytest.raises(GovernanceError, match="unknown risk category"):
        productionproof.parse_risks(REGISTER.replace("**Model risks**", "Astrology: Model"))


def test_version_3s_register_is_complete_and_reviewed():
    """Only R-08's status and R-12's owner changed. The register keeps its recorded values."""
    record = json.loads((ROOT / "records" / "claims-agent.json").read_text(encoding="utf-8"))
    risks, text = record["risk_review_v3"]["data"]["risks"], casefile.render(record)
    assert record["risk_register_v3"]["status"] == "complete" and {i for i, r in risks.items() if r["status"] != "open"} == {"R-08"}
    assert not any("severity" in r for r in risks.values()) and {i: r["owner"] for i, r in risks.items() if "owner" in r} == {"R-12": "Compliance Officer"}
    assert "The review changed 2 of 25 risks: R-08, R-12." in text
    assert "| **Not a system risk** | Description ambiguity, not a system risk." in text and "needs to review version 3's risk register" not in text
    assert json.loads((ROOT / "recordings" / "productionproof" / "claims-agent-v3.json").read_text(encoding="utf-8"))["stop_reason"] == "end_turn"
    register = record["risk_register_v3"]["data"]
    assert len(register["risks"]) == 25 and [a["stop_reason"] for a in register["earlier_attempts"]] == ["max_tokens"]
