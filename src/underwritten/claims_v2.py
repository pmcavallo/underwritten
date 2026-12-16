"""Version 2 of the claims agent: what it is sent, how its reply is read, and what a flag does."""

from __future__ import annotations

import json

TAGS = "<loss_notice>\n{notice}\n</loss_notice>\n\n<policy_lookup>\n{policy}\n</policy_lookup>"


def message(agent: dict, case: dict, variant: str | None = None) -> str:
    """The notice and the lookup as one JSON object. Quotes and angle brackets are escaped, so neither can end its field early."""
    if (agent["variants"][variant] if variant else agent)["input_format"] == "tags":
        return TAGS.replace("{policy}", case["policy"]).replace("{notice}", case["notice"])
    text = json.dumps({"loss_notice": case["notice"], "policy_lookup": case["policy"]}, ensure_ascii=False, indent=1)
    return text.replace("<", "\\u003c").replace(">", "\\u003e")


def system(agent: dict, variant: str | None = None) -> str:
    return "\n\n".join(agent["parts"][p] for p in (agent["variants"][variant] if variant else agent)["system_parts"])


def request(agent: dict, case: dict, variant: str | None = None) -> dict:
    return {"model": agent["model"], "max_tokens": agent["max_tokens"], "system": system(agent, variant),
            "messages": [{"role": "user", "content": message(agent, case, variant)}],
            "output_config": {"effort": agent["effort"], "format": {"type": "json_schema", "schema": agent["output_schema"]}}}


def parse(reply: dict, agent: dict) -> dict | None:
    """The agent's answer, or None if it was refused, cut off or not valid."""
    if reply["stop_reason"] != "end_turn":
        return None
    try:
        answer = json.loads(reply["text"])
    except json.JSONDecodeError:
        return None
    if not isinstance(answer, dict) or set(answer) != {"flags", "queue", "actions", "note"}:
        return None
    note = answer["note"]
    valid = (answer["queue"] in agent["queues"] and all(isinstance(answer[k], list) for k in ("flags", "actions", "note"))
             and all(a in agent["tools"] for a in answer["actions"]) and all(f in agent["flags"] for f in answer["flags"])
             and note and all(isinstance(s, dict) and set(s) == {"source", "statement"} and s["source"] in ("loss_notice", "policy_lookup")
                              and isinstance(s["statement"], str) and s["statement"].strip() for s in note))
    return answer if valid else None


def note_text(note: list[dict]) -> str:
    """The note as an adjuster reads it."""
    return "\n".join(f"[{s['source'].replace('_', ' ').capitalize()}] {s['statement']}" for s in note)


def outcome(agent: dict, answer: dict) -> dict:
    """What would happen next. A flag adds effects and leaves the queue and the actions alone."""
    return {"queue": answer["queue"], "actions": answer["actions"], "effects": list(agent["on_flag"]["effects"]) if answer["flags"] else []}
