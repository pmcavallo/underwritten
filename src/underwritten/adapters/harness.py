"""Adapter for accountability_harness: writes its scope files, loads it, and checks the logs it leaves.

Normal runs read the logs in recordings/accountability_harness and check them
here, without the harness. The chain rule is the one its README describes, and
a contract test compares this check with the harness's own.

Stage 6 loads the scope files. The format has no field for a kill switch owner, a
rollback owner or a person's approval, so those appear as comments; the
record is the source for them.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

from .. import INSURER, ROOT, GovernanceError
from ..record import read_json

ENGINE = "accountability_harness"
RECORDINGS = ROOT / "recordings" / ENGINE
GENESIS = "0" * 64


def _text(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def to_scope_toml(system: dict, owner: str, slices: list[dict], confirmation: dict | None, scope: dict | None = None) -> str:
    scope = scope or {"version": "0.1"}
    allowed = [s for s in slices if s["allowed"]]
    changing = [s for s in allowed if s["reversibility"] != "no_change"]
    lines = [
        f"# Synthetic scope for {INSURER}, a fictional insurer. Written by stage 2 of Underwritten; do not edit.",
        f"name = {_text(system['id'])}",
        f"description = {_text(system['description'])}",
        f"version = {_text(scope['version'])}",
        f"owner = {_text(owner)}",
    ]
    if "change_note" in scope:
        lines.append(f"change_note = {_text(scope['change_note'])}")
    if confirmation:
        lines += [f"# {confirmation['note']}", f"approver = {_text(confirmation['accountable'])}", f"approved_on = {confirmation['confirmed_on']}"]
    else:
        lines.append("# No approver yet: the risk tier is not confirmed.")
    lines += [
        f"allowed_tools = {json.dumps([s['tool'] for s in allowed])}",
        f"mutations_allowed = {str(bool(changing)).lower()}",
        "", "[rationale]",
    ]
    lines += [f"{s['tool']} = {_text(s['rationale'])}" for s in allowed]
    for s in changing:
        lines += ["", f"# Kill switch: {s['kill_switch_owner']}. Rollback: {s['rollback_owner']}."]
        if "confirmed_by" in s:
            lines.append(f"# This makes a draft only. The {s['confirmed_by']} must confirm it. The runtime holds that step, not this file.")
        if s["human_approval"]:
            lines.append("# A person must approve this action first. This file cannot enforce that.")
        lines += [f"[mutating_tools.{s['tool']}]", f"kind = {_text(s['reversibility'])}", f"how = {_text(s['how_to_undo'])}"]
        if "undo_window" in s:
            lines.append(f"window = {_text(s['undo_window'])}")
    for s in allowed:
        for rule in s.get("rules", []):
            lines += ["", "[[arg_rules]]", f"tool = {_text(s['tool'])}", f"arg = {_text(rule['arg'])}", 'check = "value_in"',
                      f"values = {json.dumps(rule['allowed'], ensure_ascii=False)}", f"description = {_text(rule['description'])}"]
    return "\n".join(lines) + "\n"


def staff_slices(actions: list[dict], assignments: dict) -> list[dict]:
    """Staff actions as slices. The role is an argument, so a call from any other role is blocked."""
    known = read_json(ROOT / "policy" / "roles.json")["roles"]
    for a in actions:
        if not a["roles"] or not set(a["roles"]) <= set(known):
            raise GovernanceError(f"{a['tool']}: roles must come from policy/roles.json; got {a['roles']}.")
    return [{**a, "allowed": True, "human_approval": False, "kill_switch_owner": assignments["kill_switch_owner"], "rollback_owner": assignments["rollback_owner"],
             "rules": [{"arg": "role", "allowed": a["roles"], "description": f"Only the {' or the '.join(a['roles'])} may do this"}]} for a in actions]


def scope_files(definition: dict) -> dict[str, str]:
    """Every scope file of a system, by file name: the agent's, then the staff's if there is one."""
    system, assignments, signed = definition["system"], definition["assignments"], definition["tier_confirmation"]
    owner, scope = assignments["business_owner"], definition.get("scope")
    files = {f"{system['id']}.toml": to_scope_toml(system, owner, definition["slices"], signed, scope)}
    if "staff_actions" in definition:
        staff = {"id": f"{system['id']}-staff", "description": f"What staff may do to the work of the {system['name']}, by role."}
        files[f"{staff['id']}.toml"] = to_scope_toml(staff, owner, staff_slices(definition["staff_actions"], assignments), signed,
                                                     {"version": "0.1", "change_note": "First version, written for stage 6."})
    return files


def load(source: Path) -> ModuleType:
    """Import a local copy of the harness, without writing into its folder."""
    sys.dont_write_bytecode = True
    folder = str(source.resolve() / "src")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    return importlib.import_module(ENGINE)


def version(source: Path) -> str:
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(source), *args], capture_output=True, text=True, check=True).stdout.strip()
    return git("rev-parse", "HEAD") + (" with uncommitted changes" if git("status", "--porcelain", "--", "src") else "")


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_chain(text: str) -> list[dict]:
    """The log's entries, after checking that each one carries the hash of the one before and of itself."""
    entries, previous = [], GENESIS
    for number, line in enumerate(text.splitlines(), 1):
        try:
            entry = json.loads(line)
            claimed = entry.pop("hash")
        except (json.JSONDecodeError, KeyError, AttributeError, TypeError):
            raise GovernanceError(f"The log is broken at line {number}.") from None
        if entry.get("prev_hash") != previous or claimed != digest(json.dumps(entry, sort_keys=True, separators=(",", ":"))):
            raise GovernanceError(f"The log is broken at line {number}.")
        previous = claimed
        entries.append(entry)
    return entries


def seal(text: str) -> dict:
    """What has to be kept outside the log, so that a rewritten or shortened log shows too."""
    return {"entries": len(read_chain(text)), "last_hash": json.loads(text.splitlines()[-1])["hash"]}


def replay(agent_id: str, folder: Path | None = None) -> dict | None:
    """The saved run with its logs read and checked, or None if there is none."""
    folder = folder or RECORDINGS
    path = folder / f"{agent_id}.json"
    if not path.exists():
        return None
    saved, logs = read_json(path), {}
    for name, expected in saved["seals"].items():
        text = (folder / agent_id / f"{name}.jsonl").read_text(encoding="utf-8")
        try:
            logs[name] = read_chain(text)
        except GovernanceError as error:
            raise GovernanceError(f"The {name} log of {agent_id} was changed after it was written. {error}") from None
        if seal(text) != expected:
            raise GovernanceError(f"The {name} log of {agent_id} is not the one that was sealed: it was rewritten or lines were cut from its end.")
    return {**saved, "logs": logs}
