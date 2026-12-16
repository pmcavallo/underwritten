"""Adapter for eu-ai-act-scanner (stage 1).

Normal runs replay recordings/eu-ai-act-scanner/<id>.json. To record again,
with a local copy of the scanner:

    python -m underwritten.adapters.scanner PATH_TO_SCANNER [SYSTEM ...]

The scanner is rule-based and works offline, so recording costs nothing.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .. import ROOT, SYSTEM_IDS, GovernanceError
from ..record import read_json, write_text

ENGINE = "eu-ai-act-scanner"
RECORDINGS = ROOT / "recordings" / ENGINE

# Runs inside the scanner's own process: its package is named `src`.
_WORKER = """
import dataclasses, enum, json, sys
sys.path.insert(0, sys.argv[1])
from src.classifier.classifier import classify
result = dataclasses.asdict(classify(sys.stdin.read()))
print(json.dumps(result, default=lambda v: v.value if isinstance(v, enum.Enum) else str(v)))
"""


def fingerprint(description: str) -> str:
    return hashlib.sha256(description.encode("utf-8")).hexdigest()


def run_source(source: Path, description: str) -> dict:
    """Call the real scanner in its own process, without writing into its folder."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}
    with tempfile.TemporaryDirectory() as cwd:
        done = subprocess.run([sys.executable, "-c", _WORKER, str(source.resolve())], input=description,
                              capture_output=True, encoding="utf-8", env=env, cwd=cwd, timeout=60)
    if done.returncode:
        raise GovernanceError(f"The scanner failed:\n{done.stderr.strip()}")
    return json.loads(done.stdout)


def replay(system_id: str, description: str) -> dict:
    path = RECORDINGS / f"{system_id}.json"
    if not path.exists():
        raise GovernanceError(f"No scanner recording for {system_id}. Record one with: python -m underwritten.adapters.scanner PATH_TO_SCANNER")
    recording = read_json(path)
    if recording["input_sha256"] != fingerprint(description):
        raise GovernanceError(f"The description of {system_id} changed after its scanner output was recorded. Record it again.")
    return recording


def _version(source: Path) -> str:
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(source), *args], capture_output=True, text=True, check=True).stdout.strip()
    changed = git("status", "--porcelain", "--", "src", "data")
    return git("rev-parse", "HEAD") + (" with uncommitted changes" if changed else "")


def record_all(source: Path, system_ids: tuple[str, ...] = SYSTEM_IDS) -> None:
    version = _version(source)
    for system_id in system_ids:
        description = read_json(ROOT / "systems" / f"{system_id}.json")["system"]["description"]
        write_text(RECORDINGS / f"{system_id}.json", json.dumps({
            "engine": ENGINE, "engine_version": version,
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "input_sha256": fingerprint(description), "input": description,
            "output": run_source(source, description),
        }, indent=2) + "\n")
        print(f"Recorded {system_id}")


if __name__ == "__main__":
    if len(sys.argv) < 2 or not set(sys.argv[2:]) <= set(SYSTEM_IDS):
        sys.exit("Usage: python -m underwritten.adapters.scanner PATH_TO_SCANNER [SYSTEM ...]")
    record_all(Path(sys.argv[1]), tuple(sys.argv[2:]) or SYSTEM_IDS)
