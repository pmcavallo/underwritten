import copy
import json
import socket
import tomllib

import pytest

from underwritten import ROOT, SYSTEM_IDS, GovernanceError, casefile, stage1, stage2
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
