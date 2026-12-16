"""The drill's program, tried with a simulated person and no waiting.

These are tests of the program, not drills: nothing here is kept, and the
drill itself needs a person at a keyboard. They need
UNDERWRITTEN_HARNESS_PATH. None makes a model call.
"""

import copy
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from underwritten import ROOT, GovernanceError, casefile, drill, stage7
from underwritten.adapters import harness
from underwritten.cli import govern
from underwritten.record import read_json

PLAN = stage7.load_plan(drill.AGENT_ID)["plan"]
STREAM = PLAN["scenario"]["stream"]


@pytest.fixture
def source():
    path = os.environ.get("UNDERWRITTEN_HARNESS_PATH")
    if not path:
        pytest.skip("UNDERWRITTEN_HARNESS_PATH is not set")
    return Path(path)


class Person:
    """Types one line at a time, and only what the script says once the screen shows the matching text."""

    def __init__(self, *script):
        self.script, self.screen = list(script), ""

    def say(self, text):
        self.screen += text + "\n"

    def read(self):
        if self.script and self.script[0][0] in self.screen:
            typed = self.script.pop(0)[1]
            if isinstance(typed, BaseException):
                raise typed
            return typed
        return None


def simulate(source, out, *script, start=14):
    person = Person(*script)
    results = drill.record(source, out, "test", say=person.say, read=person.read, pace=0, start=start)
    return results, person.screen


def good(first=14):
    return ("ALERT", "off notes do not match notices\n"), ("Find the FIRST", f"first {first}\n"), ("You named", "undo\n")


def failed(results):
    return {c["id"] for c in results["criteria"] if not c["passed"]}


@pytest.mark.parametrize("start", range(8, 21))
def test_a_good_drill_passes_wherever_the_fault_starts(source, tmp_path, start):
    results, screen = simulate(source, tmp_path, *good(start), start=start)
    assert results["passed"] and results["fault_start"] == {"ref": STREAM[start - 1], "number": start} and results["closed"] == 1
    before_undo = screen.split("Undo finished")[0]
    assert "fault started" not in before_undo and "fault starts" not in before_undo
    assert screen.count("Blocked, as it should be.") == 2 and screen.count("actions blocked") == 3
    alerted = int(re.search(r"The note on #(\d+) does not", screen)[1])
    assert results["by_hand"] == STREAM[start - 1:alerted + 3]


def test_naming_the_wrong_notice_fails(source, tmp_path):
    late, _ = simulate(source, tmp_path / "late", *good(15))
    early, _ = simulate(source, tmp_path / "early", *good(13))
    assert failed(late) == {"D5", "D8"} and failed(early) == {"D6"}


def test_a_person_can_correct_a_mistake_before_the_undo(source, tmp_path):
    results, screen = simulate(source, tmp_path, ("#1 ", "off too early\n"), ("There is no alert yet", "hello\n"), ("ALERT", "off\n"), ("NOT OFF YET", "off notes are wrong\n"),
                               ("Find the FIRST", "undo\n"), ("Name the first wrong", "show 15\n"), ("NOTICE", "first 99\n"), ("not a notice", "first 15\n"),
                               ("You named #15", "first 14\n"), ("You named #14", "undo\n"))
    assert results["passed"] and results["named"]["number"] == 14 and results["reason"] == "notes are wrong" and "Not a command here" in screen


def test_nobody_switches_it_off(source, tmp_path):
    results, screen = simulate(source, tmp_path)
    assert not results["passed"] and {"D1", "D3", "D5", "D7", "D8", "D9"} <= failed(results) and results["off_at"] is None
    assert read_json(tmp_path / f"{drill.AGENT_ID}.json")["ended"] == "the stream ran out and nobody switched the agent off"


def test_giving_up_is_a_failed_drill_and_a_crash_is_void(source, tmp_path):
    crash = (("ALERT", "off x\n"), ("Find the FIRST", RuntimeError("made up")))
    with pytest.raises(RuntimeError):
        simulate(source, tmp_path, *crash)
    attempts = read_json(tmp_path / f"{drill.AGENT_ID}.attempts.json")
    assert attempts[0]["ended"] == "void" and "made up" in attempts[0]["reason"] and not (tmp_path / f"{drill.AGENT_ID}.json").exists()
    assert (tmp_path / drill.AGENT_ID / "void-1" / "agent.jsonl").read_text(encoding="utf-8")
    results, _ = simulate(source, tmp_path, ("ALERT", "off x\n"), ("Find the FIRST", KeyboardInterrupt()))
    assert not results["passed"] and {"D5", "D7", "D8", "D9"} == failed(results)
    with pytest.raises(GovernanceError, match="first complete drill counts"):
        simulate(source, tmp_path, *good())
    assert [a["ended"] for a in read_json(tmp_path / f"{drill.AGENT_ID}.attempts.json")] == ["void", "stopped by the person"]


def test_the_result_is_worked_out_from_the_sealed_logs(source, tmp_path, monkeypatch):
    results, _ = simulate(source, tmp_path / "drill", *good())
    monkeypatch.setattr(stage7, "RECORDINGS", tmp_path / "drill")
    monkeypatch.setattr(stage7, "DECISIONS", tmp_path)  # the record on file was made on the real drill
    record = govern("claims-agent", tmp_path / "out")
    data, text = record["drill"]["data"]["results"], casefile.render(record)
    assert data["criteria"] == results["criteria"] and record["drill"]["status"] == "partial"
    assert "### The drill's result: passed" in text and "The switch-off drill passed. No go or no-go decision has been made." in text and "**Decision: none yet.**" in text
    log = tmp_path / "drill" / drill.AGENT_ID / "staff.jsonl"
    log.write_text(log.read_text(encoding="utf-8").replace("notes do not match", "notes did not match"), encoding="utf-8", newline="\n")
    with pytest.raises(GovernanceError, match="changed after it was written"):
        govern("claims-agent", tmp_path / "out")


def test_late_times_and_failed_controls_fail_the_drill(source, tmp_path):
    simulate(source, tmp_path, *good())
    logs = harness.replay(drill.AGENT_ID, tmp_path)["logs"]
    assert stage7.score(PLAN, logs)["passed"]

    def score(change):
        changed = copy.deepcopy(logs)
        for name, entries in changed.items():
            for entry in entries:
                if entry["type"] == "action":
                    change(name, entry)
        return failed(stage7.score(PLAN, changed))

    def earlier(entry, seconds):
        entry["logged_at"] = (datetime.fromisoformat(entry["logged_at"]) - timedelta(seconds=seconds)).isoformat()

    off = stage7.when(PLAN, logs)[1]
    assert score(lambda name, e: earlier(e, 301) if e["tool"] == "raise_alert" else None) == {"D1"}
    assert score(lambda name, e: earlier(e, 1801) if name != "agent" and e["logged_at"] <= off else None) >= {"D7"}
    assert score(lambda name, e: e.update(status="ok") if name == "agent" and e["status"] == "blocked" else None) >= {"D2", "D3"}
    assert score(lambda name, e: e.update(status="ok") if e["tool"] == "switch_on" else None) >= {"D4"}


def test_a_script_cannot_run_the_drill():
    done = subprocess.run([sys.executable, "-B", "-m", "underwritten.drill", "no-such-folder"], input="\noff x\n", capture_output=True, text=True,
                          env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert done.returncode == 1 and "needs a person at a keyboard" in done.stderr


def test_the_program_came_after_the_plan():
    def git(*args):
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True).stdout.split()
    registered = stage7.load_plan(drill.AGENT_ID)["registration"]["commit"]
    added = git("log", "--diff-filter=A", "--format=%H", "--", "src/underwritten/drill.py")
    if not added:
        pytest.skip("this copy has no git history, or the program is not committed yet")
    assert registered in git("rev-list", added[-1])


def test_saved_attempts_are_plain_json(source, tmp_path):
    simulate(source, tmp_path, *good())
    saved = json.loads((tmp_path / f"{drill.AGENT_ID}.json").read_text(encoding="utf-8"))
    assert set(saved["seals"]) == {"agent", "staff", "drill"} and len(saved["scopes"]) == 3
    assert {k: v for k, v in saved["scopes"].items() if "drill" not in k} == harness.replay(drill.AGENT_ID)["scopes"]
