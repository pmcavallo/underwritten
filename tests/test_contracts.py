"""Contract tests for the adapters.

The recording tests always run. The others compare against the real source
projects and run only when these point at local copies:
UNDERWRITTEN_SCANNER_PATH, UNDERWRITTEN_HARNESS_PATH and
UNDERWRITTEN_PRODUCTIONPROOF_PATH. None of them makes a model call.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from underwritten import ROOT, SYSTEM_IDS, GovernanceError
from underwritten.adapters import productionproof, scanner
from underwritten.record import read_json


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
    text = productionproof.project_text(read_json(ROOT / "systems" / "claims-agent.json"))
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
