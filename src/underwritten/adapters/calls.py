"""Paid model calls: one at a time per key, saved as they arrive, stopped at a spending limit."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from .evalops import cost


class BudgetReached(Exception):
    """Not a RuntimeError: EvalOps' judge catches those and tries again."""


class Calls:
    """Makes each call once, saves every reply as it arrives and stops before the budget is passed."""

    def __init__(self, log: Path, max_usd: float, env_file: str) -> None:
        self.log, self.max_usd, self.env_file = log, max_usd, env_file
        self.lock, self.client = threading.Lock(), None
        self.saved = {}
        if log.exists():
            self.saved = {e["key"]: e for e in map(json.loads, log.read_text(encoding="utf-8").splitlines())}
        self.committed = sum(e["cost_usd"] for e in self.saved.values())

    def _client(self):
        if self.client is None:
            import anthropic
            key = None
            if self.env_file:
                from dotenv import dotenv_values
                key = dotenv_values(self.env_file).get("ANTHROPIC_API_KEY")  # read here only; never put in the environment
            self.client = anthropic.Anthropic(api_key=key)
        return self.client

    def __call__(self, key: str, request: dict) -> dict:
        if key in self.saved:
            return self.saved[key]
        worst = cost(request["model"], len(json.dumps(request, ensure_ascii=False).encode()), request["max_tokens"])
        with self.lock:
            if self.committed + worst > self.max_usd:
                raise BudgetReached(f"The next call could pass the ${self.max_usd:.2f} limit.")
            self.committed += worst
            client = self._client()
        at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        try:
            reply = client.messages.create(**request)
        except BaseException:
            with self.lock:
                self.committed -= worst
            raise
        used = {"input_tokens": reply.usage.input_tokens, "output_tokens": reply.usage.output_tokens}
        entry = {"key": key, "at": at, "model": reply.model, "stop_reason": reply.stop_reason,
                 "text": "".join(b.text for b in reply.content if b.type == "text"),
                 "usage": used, "cost_usd": cost(request["model"], **used)}
        with self.lock:
            self.committed += entry["cost_usd"] - worst
            self.saved[key] = entry
            with self.log.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry
