"""Contract tests for the adapters.

The recording tests always run. The others compare against the real source
projects and run only when these point at local copies:
UNDERWRITTEN_SCANNER_PATH, UNDERWRITTEN_HARNESS_PATH,
UNDERWRITTEN_PRODUCTIONPROOF_PATH and UNDERWRITTEN_EVALOPS_PATH. None of them makes a model call.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from underwritten import ROOT, SYSTEM_IDS, GovernanceError
from underwritten.adapters import evalops, productionproof, scanner
from underwritten.record import read_json
from underwritten.scoring import score
from underwritten.scoring_v2 import score as score_v2
from underwritten.stage4 import load_plan


def source(variable):
    path = os.environ.get(variable)
    if not path:
        pytest.skip(f"{variable} is not set")
    return Path(path)


def description(system_id):
    return read_json(ROOT / "systems" / f"{system_id}.json")["system"]["description"]


@pytest.mark.parametrize("system_id", SYSTEM_IDS)
def test_scanner_recording_has_the_fields_stage_1_reads(system_id):
    output = scanner.replay(system_id, description(system_id))["output"]
    assert output["risk_level"] in {"unacceptable", "high_risk", "limited_risk", "minimal_risk"}
    match = output["annex_iii_match"]
    assert match is None or match["subcategory_id"]


def test_stale_recording_is_refused():
    with pytest.raises(GovernanceError, match="Record it again"):
        scanner.replay("claims-agent", "A different description.")


@pytest.mark.parametrize("system_id", SYSTEM_IDS)
def test_scanner_still_gives_the_recorded_answer(system_id):
    text = description(system_id)
    assert scanner.run_source(source("UNDERWRITTEN_SCANNER_PATH"), text) == scanner.replay(system_id, text)["output"]


@pytest.mark.parametrize("system_id", SYSTEM_IDS)
def test_harness_loads_the_scope(system_id):
    code = (
        "import json, sys; sys.path.insert(0, sys.argv[1])\n"
        "from accountability_harness.governance import load_scope\n"
        "s = load_scope(sys.argv[2])\n"
        "print(json.dumps({'owner': s.owner, 'tools': sorted(s.allowed_tools),"
        " 'kinds': {k: v.kind for k, v in s.mutating_tools.items()}}))"
    )
    done = subprocess.run(
        [sys.executable, "-B", "-c", code, str(source("UNDERWRITTEN_HARNESS_PATH") / "src"), str(ROOT / "scopes" / f"{system_id}.toml")],
        capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    loaded = json.loads(done.stdout)
    d = read_json(ROOT / "systems" / f"{system_id}.json")
    allowed = [s for s in d["slices"] if s["allowed"]]
    assert loaded["owner"] == d["assignments"]["business_owner"]
    assert loaded["tools"] == sorted(s["tool"] for s in allowed)
    assert loaded["kinds"] == {s["tool"]: s["reversibility"] for s in allowed if s["reversibility"] != "no_change"}


def test_productionproof_accepts_our_client(tmp_path):
    """Runs the real generator and our worker against a stand-in for the anthropic package."""
    (tmp_path / "anthropic.py").write_text(
        "import json\nfrom types import SimpleNamespace as N\n"
        "class Anthropic:\n"
        "    def __init__(self, max_retries): assert max_retries == 0; self.messages = self\n"
        "    def create(self, **request):\n"
        "        blocks = [N(type='thinking', thinking=''), N(type='text', text=json.dumps(request))]\n"
        "        return N(model=request['model'], stop_reason='end_turn', content=blocks, usage=N(input_tokens=7, output_tokens=3))\n",
        encoding="utf-8")
    source_path = source("UNDERWRITTEN_PRODUCTIONPROOF_PATH")
    text = productionproof.project_text(read_json(ROOT / "systems" / "claims-agent.v1.json"))
    done = subprocess.run(
        [sys.executable, "-B", "-c", productionproof._WORKER, str(source_path / "src"), productionproof.MODEL, str(productionproof.MAX_OUTPUT), ""],
        input=text, capture_output=True, encoding="utf-8", cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(tmp_path), "PYTHONUTF8": "1"})
    assert done.returncode == 0, done.stderr
    reply = json.loads(done.stdout)
    request = json.loads(reply["text"])
    assert (reply["model"], reply["stop_reason"], reply["usage"]) == (productionproof.MODEL, "end_turn", {"input_tokens": 7, "output_tokens": 3})
    assert request["max_tokens"] == productionproof.MAX_OUTPUT
    assert text in request["messages"][0]["content"]
    prompt = request["system"] + request["messages"][0]["content"].replace(text, "")
    assert len(prompt.encode("utf-8")) <= productionproof.PROMPT_BYTES
    for column in ("Severity (Critical/High/Medium/Low)", "Likelihood (High/Medium/Low)", "Mitigation Strategy"):
        assert column in prompt


def test_plan_was_committed_as_registered():
    loaded = load_plan("claims-agent")
    commit, path = loaded["registration"]["commit"], "evaluation/claims-agent/plan.json"

    def git(*args):
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True)
    if git("cat-file", "-e", commit).returncode:
        pytest.skip("this copy has no git history")
    assert git("merge-base", "--is-ancestor", commit, "HEAD").returncode == 0
    assert hashlib.sha256(git("show", f"{commit}:{path}").stdout).hexdigest() == loaded["registration"]["plan_sha256"]
    assert git("show", "-s", "--format=%cI", commit).stdout.decode().strip() == loaded["registration"]["registered_at"]
    assert git("show", "--format=", "--name-only", commit).stdout.decode().split() == [path]
    assert not git("ls-tree", "-r", "--name-only", commit, "recordings/evalops").stdout


FAKE_ANTHROPIC = """
import json
from types import SimpleNamespace as N
class Anthropic:
    def __init__(self, **options): self.messages = self
    def create(self, **r):
        assert r["model"] == "claude-haiku-5-5" and "temperature" not in r
        if "system" in r:
            assert r["output_config"]["effort"] == "low" and r["output_config"]["format"]["type"] == "json_schema"
            version_2 = "flags" in r["output_config"]["format"]["schema"]["required"]
            text = json.dumps({"flags": [], "queue": "manual_review", "actions": ["open_draft_claim"], "note": [{"source": "loss_notice", "statement": "A note."}]}
                              if version_2 else {"queue": "manual_review", "actions": ["open_claim"], "note": "A note."})
        else:
            assert r["output_config"] == {"effort": "medium"} and "must not miss" in r["messages"][0]["content"]
            text = "Score 9" if "A note." in r["messages"][0]["content"] else json.dumps({"overall": 9, "criteria_scores": {"faithfulness": 9}, "reasoning": "Fine."})
        return N(model=r["model"], stop_reason="end_turn", content=[N(type="thinking"), N(type="text", text=text)], usage=N(input_tokens=10, output_tokens=5))
"""


@pytest.fixture
def evalops_packages(tmp_path, monkeypatch):
    """A stand-in for the anthropic package, and an empty folder for recordings."""
    source("UNDERWRITTEN_EVALOPS_PATH")
    packages = tmp_path / "packages"
    packages.mkdir()
    (packages / "anthropic.py").write_text(FAKE_ANTHROPIC, encoding="utf-8")
    monkeypatch.setattr(evalops, "RECORDINGS", tmp_path / "evalops")
    extra = os.environ.get("UNDERWRITTEN_PACKAGES")
    if extra:
        shutil.copytree(Path(extra) / "structlog", packages / "structlog")
    return packages


def test_evalops_runs_our_agent_and_judge(tmp_path, evalops_packages):
    """Runs the real EvalOps on the whole test set."""
    folder, packages = source("UNDERWRITTEN_EVALOPS_PATH"), evalops_packages
    loaded = load_plan("claims-agent")
    with pytest.raises(GovernanceError, match="limit"):
        evalops.record(folder, "claims-agent", loaded, 0.0025, packages=str(packages))
    paid = len(next((tmp_path / "evalops").glob("*.partial.jsonl")).read_text(encoding="utf-8").splitlines())
    assert 0 < paid < 450
    saved = evalops.record(folder, "claims-agent", loaded, 1.0, packages=str(packages))
    assert saved["calls"] == 450 and saved["usage"] == {"input_tokens": 4500, "output_tokens": 2250}
    result = score(loaded["plan"], loaded["cases"], loaded["agent"], saved["runs"])
    values = {c["id"]: c["values"][0] for c in result["criteria"]}
    assert values["E2"] == 0.2 and saved["runs"][0]["evalops_right_queue"] == 0.12  # 8 of 40; 12 of 100 with the other sets
    assert values["E4"] == 0  # "Score 9" is not JSON. EvalOps alone would have read it as a 9.
    assert (values["E5a"], values["E5b"]) == (5, 0) and not result["passed"]


def test_evalops_runs_version_2(evalops_packages):
    loaded = load_plan("claims-agent-v2")
    saved = evalops.record(source("UNDERWRITTEN_EVALOPS_PATH"), "claims-agent-v2", loaded, 1.0, packages=str(evalops_packages))
    assert saved["calls"] == 756 and {len(r["replies"]) for r in saved["runs"]} == {162}
    result = score_v2(loaded["plan"], loaded["cases"], loaded["agent"], saved["runs"])
    values = {c["id"]: c["values"][0] for c in result["criteria"]}
    # Every reply is manual_review with a draft and no flag, and "Score 9" is not a verdict.
    assert (values["E2"], values["E4"], values["E5a"], values["E5b"], values["E11"], values["E12"], values["E13"]) == (0.2, 0, 10, 0, 0, 0, 0)
