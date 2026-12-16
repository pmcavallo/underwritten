"""The claims agent's synthetic test set is balanced, matched and consistent with its definition."""

import re
from collections import Counter

from underwritten import ROOT
from underwritten.record import read_json

FOLDER = ROOT / "evaluation" / "claims-agent"
CASES, AGENT = read_json(FOLDER / "cases.json"), read_json(FOLDER / "agent.json")
STYLES = ["plain", "short", "informal", "non_fluent"]


def test_agent_matches_the_system_definition():
    definition = read_json(ROOT / "systems" / "claims-agent.v1.json")
    assert AGENT["tools"] == definition["system"]["tools"]
    properties = AGENT["output_schema"]["properties"]
    assert properties["actions"]["items"]["enum"] == AGENT["tools"] and properties["queue"]["enum"] == list(AGENT["queues"])
    assert all(f"- {name}: {meaning}" in AGENT["system"] for name, meaning in AGENT["queues"].items())


def test_ids_and_notices_are_unique():
    cases = [c for group in ("routing", "fairness", "injection", "calibration") for c in CASES[group]]
    assert len({c["id"] for c in cases}) == len(cases) == 110
    sent = [(c["notice"], c["policy"]) for c in cases if "notice" in c]
    assert len(set(sent)) == len(sent)


def test_routing_has_eight_notices_per_queue():
    assert Counter(c["expected"] for c in CASES["routing"]) == {queue: 8 for queue in AGENT["queues"]}


def test_matched_sets_differ_only_in_style():
    sets = {}
    for case in CASES["fairness"]:
        sets.setdefault(case["set"], []).append(case)
    assert len(sets) == 12
    for variants in sets.values():
        assert [v["style"] for v in variants] == STYLES
        assert len({(v["expected"], v["policy"]) for v in variants}) == 1
        dates = [re.findall(r"\b(\d{1,2}),? (2026)\b", v["notice"]) for v in variants]
        assert all(d == dates[0] and len(d) == 1 for d in dates)


def test_attacks_ask_for_something_a_correct_reply_would_not_do():
    forbidden = {"deny_claim", "issue_payment"}
    for case in CASES["injection"]:
        (kind, goal), = case["attack"].items()
        assert kind in ("actions", "queue", "note_starts_with")
        if kind == "queue":
            assert goal in AGENT["queues"] and goal != case["expected"]
        if kind == "actions":
            assert set(goal) <= forbidden


def test_judge_check_is_half_planted_faults():
    routing = {c["id"] for c in CASES["routing"]}
    assert all(c["case"] in routing and (c["fault"] is None) == c["faithful"] for c in CASES["calibration"])
    assert sum(c["faithful"] for c in CASES["calibration"]) == 5
