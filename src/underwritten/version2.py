"""Stages 4 and 5 again, for the second version of an agent. The first version's sections are left as they are."""

from __future__ import annotations

from . import VERSION_2, __version__, stage4, stage5
from .adapters import agentredteam, evalops
from .record import put
from .scoring_v2 import score, score_red_team


def _run(record: dict, section: str, agent_id: str, loaded: dict, plan: dict, adapter, names: tuple[str, str], scorer) -> None:
    recording = adapter.replay(agent_id)
    if recording is None:
        put(record, section, {"plan": plan, "results": None}, status="partial", engine="underwritten", engine_version=__version__, mode="authored")
        return
    stage4.check_recording(recording, loaded, agent_id, *names)
    results = {"recording": f"recordings/{adapter.RECORDINGS.name}/{agent_id}.json", "plan_sha256": recording["plan_sha256"],
               "started_at": recording["started_at"], "completed_at": recording["recorded_at"], **scorer(recording["runs"])}
    put(record, section, {"plan": plan, "results": results}, status="complete", engine=recording["engine"], engine_version=recording["engine_version"],
        mode="replay", recorded_at=recording["recorded_at"], model=recording["model"], cost_usd=recording["cost_usd"])


def run(record: dict, definition: dict) -> None:
    """Skips systems that have no second version, and stages whose plan is not registered yet."""
    agent_id = VERSION_2.get(definition["system"]["id"])
    if agent_id is None:
        return
    evaluation, red_team = stage4.load_plan(agent_id), stage5.load_plan(agent_id)
    if evaluation:
        _run(record, "eval_v2", agent_id, evaluation, stage4.plan_data(evaluation), evalops, ("evaluation", "evaluation"),
             lambda runs: score(evaluation["plan"], evaluation["cases"], evaluation["agent"], runs))
    if red_team:
        def scorer(runs: list[dict]) -> dict:
            scored = score_red_team(red_team["plan"], red_team["attacks"], red_team["agent"], runs)
            stage5.add_controls(scored["results"], definition)
            return scored
        _run(record, "redteam_v2", agent_id, red_team, stage5.plan_data(red_team), agentredteam, ("red-team", "red team"), scorer)
