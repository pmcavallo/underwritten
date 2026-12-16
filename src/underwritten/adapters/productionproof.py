"""Adapter for ProductionProof (stage 3).

Normal runs replay recordings/productionproof/<id>.json. Recording needs a
local copy of ProductionProof and makes one paid model call:

    python -m underwritten.adapters.productionproof PATH_TO_PRODUCTIONPROOF SYSTEM_ID

That prints the cost estimate and stops. Add --approve and --limit DOLLARS to
make the call; it is refused if it could cost more than the limit. A system
whose inventory has moved to a later version has one recording for each:
--version 3 records the entry now in the inventory.
It needs the anthropic package. The key comes from the environment, or from a
file named with --env-file (which also needs python-dotenv).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .. import ROOT, SYSTEM_IDS, VERSION_3, GovernanceError
from ..record import intake, read_json, write_text

ENGINE = "ProductionProof"
RECORDINGS = ROOT / "recordings" / "productionproof"

MODEL = "claude-haiku-5-5"
INPUT_PRICE, OUTPUT_PRICE = 0.10, 0.50  # USD per million tokens, read 2026-12-16
MAX_OUTPUT = 8192  # ProductionProof's own limit, used unless --max-output sets another; it also caps thinking
PROMPT_BYTES = 2500  # ProductionProof's own prompt text, rounded up

CATEGORIES = ("data", "model", "infrastructure", "operational", "compliance", "integration")
COLUMNS = ("id", "description", "category", "severity", "likelihood", "impact", "mitigation", "status")

# Runs in its own process, because ProductionProof's modules are top-level names.
# Its default model is retired, so this passes in a client that names a current
# one and returns only the text blocks. Retries are off: one run, one call.
_WORKER = """
import json, sys, types
sys.path.insert(0, sys.argv[1])
model, limit, env_file = sys.argv[2], int(sys.argv[3]), sys.argv[4]
if env_file:
    from dotenv import load_dotenv
    load_dotenv(env_file)
import anthropic
from generators.risk import generate_risk_assessment

seen = {}

class Client:
    def __init__(self):
        self.real, self.messages = anthropic.Anthropic(max_retries=0), self
    def create(self, **request):
        request.update(model=model, max_tokens=limit)
        reply = self.real.messages.create(**request)
        seen.update(model=reply.model, stop_reason=reply.stop_reason)
        text = "".join(block.text for block in reply.content if block.type == "text")
        return types.SimpleNamespace(content=[types.SimpleNamespace(text=text)], usage=reply.usage)

text, usage = generate_risk_assessment(sys.stdin.read(), client=Client())
print(json.dumps({"text": text, "usage": usage, **seen}))
"""


def project_text(definition: dict) -> str:
    """The description ProductionProof assesses, built only from the system's definition."""
    system, inventory = definition["system"], definition["inventory"]
    state = definition.get("state_at_assessment", {
        "limits": "Nothing enforces these limits yet.", "testing": "No evaluation, attack testing, monitoring or switch-off drill has been done."})

    def actions(allowed: bool, human_approval: bool = False) -> str:
        return "; ".join(s["action"] for s in definition["slices"]
                         if s["allowed"] is allowed and s["human_approval"] is human_approval) or "none"

    return "\n".join([
        f"{system['name']}. The insurer is fictional and all data is synthetic.",
        system["description"],
        f"Purpose: {inventory['purpose']}",
        f"Used by: {inventory['users']}. People affected: {inventory['affected_people']}.",
        f"Data: {'; '.join(inventory['data_used'])}.",
        f"Third parties: {inventory['third_party']}.",
        f"Actions it may take without a person's approval: {actions(True)}.",
        f"Actions a person must approve first: {actions(True, human_approval=True)}.",
        f"Actions not allowed: {actions(False)}. {state['limits']}",
        f"Life cycle stage: {inventory['lifecycle_stage']}. {state['testing']}",
    ])


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def cost(input_tokens: int, output_tokens: int) -> float:
    return round((input_tokens * INPUT_PRICE + output_tokens * OUTPUT_PRICE) / 1_000_000, 6)


def ceiling(text: str, max_output: int = MAX_OUTPUT) -> tuple[int, float]:
    """Most input tokens and dollars one call can use, counting every byte as a token."""
    tokens = PROMPT_BYTES + len(text.encode("utf-8"))
    return tokens, cost(tokens, max_output)


def parse_risks(markdown: str) -> list[dict]:
    """Read the risk register table. Anything unexpected stops the run rather than being guessed."""
    found = re.search(r"^#+ *2\. Risk Register.*?$(.*?)(?=^#+ *3\.|\Z)", markdown, re.M | re.S)
    lines = [line.strip() for line in found[1].splitlines() if line.strip().startswith("|")] if found else []
    if len(lines) < 3:
        raise GovernanceError("The ProductionProof output has no risk register table.")
    risks = []
    for line in lines[2:]:
        cells = [c.replace("\\|", "|").replace("**", "").strip() for c in re.split(r"(?<!\\)\|", line.strip("|"))]
        if len(cells) != len(COLUMNS):
            raise GovernanceError(f"A risk register row has {len(cells)} columns, not {len(COLUMNS)}: {line}")
        risk = dict(zip(COLUMNS, cells))
        category = risk["category"].lower().split()[0].rstrip(":") if risk["category"] else ""  # "Model: Accuracy" is "model"
        if category not in CATEGORIES:
            raise GovernanceError(f"{risk['id']}: unknown risk category {risk['category']!r}.")
        risk["category"] = category
        for field, allowed in (("severity", ("Critical", "High", "Medium", "Low")), ("likelihood", ("High", "Medium", "Low"))):
            risk[field] = risk[field].capitalize()
            if risk[field] not in allowed:
                raise GovernanceError(f"{risk['id']}: unknown {field} {risk[field]!r}.")
        del risk["status"]  # the model cannot know this; stage 3 sets it
        risks.append(risk)
    if len({r["id"] for r in risks}) != len(risks):
        raise GovernanceError("The risk register repeats a risk ID.")
    return risks


def replay(system_id: str, text: str) -> dict | None:
    """The recording, or None if this system has not been recorded yet."""
    path = RECORDINGS / f"{system_id}.json"
    if not path.exists():
        return None
    recording = read_json(path)
    if recording["input_sha256"] != fingerprint(text):
        raise GovernanceError(f"The definition of {system_id} changed after its ProductionProof output was recorded. Record it again.")
    return recording


def earlier_attempts(name: str) -> list[dict]:
    """Recordings set aside because the reply was cut off. They are shown and never used."""
    return [{"recording": f"recordings/{RECORDINGS.name}/{path.name}", **{k: read_json(path)[k] for k in ("recorded_at", "stop_reason", "cost_usd")}}
            for path in sorted(RECORDINGS.glob(f"{name}.attempt-*.json"))]


def _version(source: Path) -> str:
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(source), *args], capture_output=True, text=True, check=True).stdout.strip()
    changed = git("status", "--porcelain", "--", "src")
    return git("rev-parse", "HEAD") + (" with uncommitted changes" if changed else "")


def record(source: Path, system_id: str, text: str, env_file: str = "", max_output: int = MAX_OUTPUT) -> dict:
    """Make the one paid call and save it before checking it, so paid output is never lost."""
    version = _version(source)
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}
    with tempfile.TemporaryDirectory() as cwd:
        done = subprocess.run(
            [sys.executable, "-c", _WORKER, str((source / "src").resolve()), MODEL, str(max_output), env_file],
            input=text, capture_output=True, encoding="utf-8", env=env, cwd=cwd, timeout=600)
    if done.returncode:
        raise GovernanceError(f"ProductionProof failed:\n{done.stderr.strip().splitlines()[-1]}")
    reply = json.loads(done.stdout)
    recording = {
        "engine": ENGINE, "engine_version": version, "model": reply["model"],
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "stop_reason": reply["stop_reason"], "max_output": max_output, "usage": reply["usage"],
        "cost_usd": cost(reply["usage"]["input_tokens"], reply["usage"]["output_tokens"]),
        "input_sha256": fingerprint(text), "input": text, "output": reply["text"],
    }
    write_text(RECORDINGS / f"{system_id}.json", json.dumps(recording, indent=2, ensure_ascii=False) + "\n")
    return recording


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record one ProductionProof risk register. Prints the cost and stops unless --approve is given.")
    parser.add_argument("source", type=Path)
    parser.add_argument("system", choices=SYSTEM_IDS)
    parser.add_argument("--version", type=int, choices=(1, 3), default=1, help="which version of the system's entry to assess")
    parser.add_argument("--approve", action="store_true", help="make the paid call")
    parser.add_argument("--limit", type=float, default=0, help="hard stop in dollars; required with --approve")
    parser.add_argument("--max-output", type=int, default=MAX_OUTPUT, help="output limit in tokens")
    parser.add_argument("--env-file", default="", help="file that holds ANTHROPIC_API_KEY")
    args = parser.parse_args(argv)
    if args.version == 3 and args.system not in VERSION_3:
        parser.error(f"{args.system} has no version 3.")
    definition = read_json(ROOT / "systems" / f"{args.system}.json")
    text = project_text(definition if args.version == 3 else intake(definition))
    name = VERSION_3[args.system] if args.version == 3 else args.system
    tokens, most = ceiling(text, args.max_output)
    print(f"{ENGINE} for {name}: 1 call to {MODEL}, no retries.\n"
          f"Input: at most {tokens:,} tokens at ${INPUT_PRICE:.2f} per million.\n"
          f"Output: at most {args.max_output:,} tokens at ${OUTPUT_PRICE:.2f} per million.\n"
          f"Cost: at most ${most:.6f}.")
    if not args.approve:
        print("No call made. Add --approve and --limit to make it.")
        return 0
    if most > args.limit:
        print(f"No call made. It could cost ${most:.6f}, more than the limit of ${args.limit:.6f}.", file=sys.stderr)
        return 1
    if (RECORDINGS / f"{name}.json").exists():
        print(f"No call made. {name} is already recorded, and a recording is never replaced.", file=sys.stderr)
        return 1
    try:
        saved = record(args.source, name, text, str(Path(args.env_file).resolve()) if args.env_file else "", args.max_output)
        print(f"Recorded. Cost ${saved['cost_usd']:.4f}. Stop reason: {saved['stop_reason']}.")
        if saved["stop_reason"] != "end_turn":
            print("The reply is incomplete and will be refused.", file=sys.stderr)
            return 1
        print(f"{len(parse_risks(saved['output']))} risks read.")
    except GovernanceError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
