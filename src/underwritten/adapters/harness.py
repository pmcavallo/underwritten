"""Adapter for accountability_harness: turns authority slices into its scope file.

Stage 6 loads the file. The format has no field for a kill switch owner, a
rollback owner or a person's approval, so those appear as comments; the
record is the source for them.
"""

from __future__ import annotations

import json

from .. import INSURER, ROOT, GovernanceError
from ..record import read_json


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
