"""Underwritten: a fictional insurer's AI systems, taken through a governance lifecycle."""

from pathlib import Path

__version__ = "0.1.0"
INSURER = "Totally Fictional Mutual"
ROOT = Path(__file__).resolve().parents[2]
SYSTEM_IDS = ("claims-agent", "life-uw-score", "policy-assistant", "reply-drafter", "vendor-fraud")


class GovernanceError(Exception):
    """An input breaks a rule. The message says which one and what to do."""
