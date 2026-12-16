"""Adapter for accountability_harness: turns authority slices into its scope file.

Stage 6 will load the file. The format has no field for a kill switch owner,
a rollback owner or a human approval step, so those appear as comments; the
record is the source for them.
"""

from __future__ import annotations

import json

from .. import INSURER


def _text(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def to_scope_toml(system: dict, owner: str, slices: list[dict], confirmation: dict | None) -> str:
    allowed = [s for s in slices if s["allowed"]]
    changing = [s for s in allowed if s["reversibility"] != "no_change"]
    lines = [
        f"# Synthetic scope for {INSURER}, a fictional insurer. Written by stage 2 of Underwritten; do not edit.",
        f"name = {_text(system['id'])}",
        f"description = {_text(system['description'])}",
        'version = "0.1"',
        f"owner = {_text(owner)}",
    ]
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
        if s["human_approval"]:
            lines.append("# A person must approve this action first. This file cannot enforce that.")
        lines += [f"[mutating_tools.{s['tool']}]", f"kind = {_text(s['reversibility'])}", f"how = {_text(s['how_to_undo'])}"]
        if "undo_window" in s:
            lines.append(f"window = {_text(s['undo_window'])}")
    return "\n".join(lines) + "\n"
