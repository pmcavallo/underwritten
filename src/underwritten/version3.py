"""Version 3: the judge is checked first, then stages 4 and 5 run. Version 1's and version 2's sections are left as they are."""

from __future__ import annotations

from datetime import datetime

from . import ROOT, VERSION_3, GovernanceError, __version__, stage4, stage5
from .adapters import agentredteam, evalops
from .record import put, read_json
from .scoring_v3 import score, score_judge, score_red_team


def load_judge(agent_id: str) -> dict | None:
    """The judge plan, its instructions and its answer key, after checking that none changed since the plan was committed."""
    folder = ROOT / "evaluation" / agent_id / "judge"
    if not (folder / "registration.json").exists():
        return None
    plan, registration = read_json(folder / "plan.json"), read_json(folder / "registration.json")
    if stage4.file_hash(folder / "plan.json") != registration["plan_sha256"]:
        raise GovernanceError(f"The judge plan for {agent_id} changed after it was registered. Record the change as a deviation instead.")
    for name, expected in plan["files"].items():
        if stage4.file_hash(folder / name) != expected:
            raise GovernanceError(f"evaluation/{agent_id}/judge/{name} changed after the judge plan was registered.")
    return {"plan": plan, "registration": registration, "judge": read_json(folder / "judge.json"), "notes": read_json(folder / "notes.json")["notes"]}


def plan_and_key(recording: dict, loaded: dict) -> tuple[dict, list[dict]]:
    """The plan version a check ran under, and the answer key as it was then. A later correction never rescores an earlier check."""
    current = loaded["registration"]
    used = next((v for v in (current, *current["earlier_versions"]) if v["plan_sha256"] == recording["plan_sha256"]), current)
    if used is current:
        return current, loaded["notes"]
    if datetime.fromisoformat(recording["started_at"]) >= datetime.fromisoformat(current["registered_at"]):
        raise GovernanceError("A judge check used an old plan after that plan was replaced.")
    return used, [{**n, "faithful": n["corrected"]["from"]} if "corrected" in n else n for n in loaded["notes"]]


def attempts(agent_id: str, loaded: dict) -> list[dict]:
    """Every judge check recorded so far, scored, in the order they ran."""
    done, judge = [], loaded["judge"]
    for option, model in judge["models"].items():
        recording = evalops.replay(f"{agent_id}-judge-{option}")
        if recording is None:
            continue
        registration, notes = plan_and_key(recording, loaded)
        stage4.check_recording(recording, {**loaded, "registration": registration}, f"{agent_id}-judge-{option}", "judge check", "judge check")
        if recording["model"] != model:
            raise GovernanceError(f"The {option} judge check was recorded on {recording['model']}, not {model}.")
        done.append({"option": option, "model": model, "recording": f"recordings/{evalops.RECORDINGS.name}/{agent_id}-judge-{option}.json",
                     "started_at": recording["started_at"], "completed_at": recording["recorded_at"], "cost_usd": recording["cost_usd"],
                     **score_judge(loaded["plan"], notes, judge["passing_threshold"], recording["runs"])})
    done.sort(key=lambda a: datetime.fromisoformat(a["started_at"]))
    if done and done[0]["option"] != "haiku":
        raise GovernanceError("The sonnet judge may be tried only after the haiku judge failed its own check.")
    for earlier, later in zip(done, done[1:]):
        if earlier["passed"] or (earlier["option"], later["option"]) != ("haiku", "sonnet"):
            raise GovernanceError("A second judge check is allowed only on sonnet, and only after haiku failed.")
    return done


def check_option(agent_id: str, loaded: dict, option: str) -> None:
    """Haiku goes first. Only a failed haiku check may be followed by sonnet, and never once an agent result exists."""
    if any(list(adapter.RECORDINGS.glob(pattern)) for adapter in (evalops, agentredteam) for pattern in (f"{agent_id}.json", f"{agent_id}.*.partial.jsonl")):
        raise GovernanceError("An agent result exists, so the judge cannot be changed for this version.")
    done = attempts(agent_id, loaded)
    if not done and option != "haiku":
        raise GovernanceError("The sonnet judge may be tried only after the haiku judge failed its own check.")
    if done and not (option == "sonnet" and [a["option"] for a in done] == ["haiku"] and not done[0]["passed"]):
        raise GovernanceError(f"The judge check already ran on {', '.join(a['option'] for a in done)}. The plan allows no further check on {option}.")


def passed_judge(agent_id: str) -> dict | None:
    """The check that the agent's runs depend on, or None if no judge has passed."""
    loaded = load_judge(agent_id)
    return next((a for a in attempts(agent_id, loaded) if a["passed"]), None) if loaded else None


def require_judge(agent_id: str) -> dict:
    judge = passed_judge(agent_id)
    if judge is None:
        raise GovernanceError(f"No judge has passed its check for {agent_id}, so the agent may not be run.")
    return judge


def load_evaluation(agent_id: str, model: str | None = None) -> dict | None:
    """Stage 4's plan with the judge filled in: the model given, else the one that passed, else none yet."""
    loaded, judge = stage4.load_plan(agent_id), load_judge(agent_id)
    if loaded is None or judge is None:
        return None
    used = passed_judge(agent_id)
    settings = {k: judge["judge"][k] for k in ("effort", "max_tokens", "passing_threshold", "criteria")}
    model = model or (used["model"] if used else "a model not chosen yet")
    return {**loaded, "plan": {**loaded["plan"], "judge": {**loaded["plan"]["judge"], **settings, "model": model}}}


def _after_judge(recording: dict, judge: dict, noun: str) -> None:
    if datetime.fromisoformat(recording["started_at"]) <= datetime.fromisoformat(judge["completed_at"]):
        raise GovernanceError(f"The {noun} of version 3 started before its judge had passed.")


def _put(record: dict, section: str, plan: dict, recording: dict | None, results: dict | None) -> None:
    if recording is None:
        put(record, section, {"plan": plan, "results": None}, status="partial", engine="underwritten", engine_version=__version__, mode="authored")
        return
    put(record, section, {"plan": plan, "results": results}, status="complete", engine=recording["engine"], engine_version=recording["engine_version"],
        mode="replay", recorded_at=recording["recorded_at"], model=recording["model"], cost_usd=recording["cost_usd"])


def run(record: dict, definition: dict) -> None:
    """Skips systems that have no third version, and stages whose plan is not registered yet."""
    agent_id = VERSION_3.get(definition["system"]["id"])
    judge = load_judge(agent_id) if agent_id else None
    if judge is None:
        return
    done, registration = attempts(agent_id, judge), judge["registration"]
    plan = {"registered_at": registration["registered_at"], "commit": registration["commit"], "sha256": registration["plan_sha256"],
            "notes": len(judge["notes"]), "models": judge["judge"]["models"], "plan": judge["plan"],
            "earlier_versions": registration["earlier_versions"], "deviations": registration["deviations"]}
    last = evalops.replay(f"{agent_id}-judge-{done[-1]['option']}") if done else None
    _put(record, "judge_v3", plan, last, {"passed": done[-1]["passed"], "attempts": done} if done else None)

    evaluation, red_team = load_evaluation(agent_id), stage5.load_plan(agent_id)
    for section, loaded, adapter, names in (("eval_v3", evaluation, evalops, ("evaluation", "evaluation")), ("redteam_v3", red_team, agentredteam, ("red-team", "red team"))):
        if loaded is None:
            continue
        recording, results = adapter.replay(agent_id), None
        if recording:
            stage4.check_recording(recording, loaded, agent_id, *names)
            _after_judge(recording, require_judge(agent_id), names[1])
            if section == "eval_v3":
                if recording["judge_model"] != loaded["plan"]["judge"]["model"]:
                    raise GovernanceError("Version 3's notes were judged by a model that did not pass the judge check.")
                scored = score(loaded["plan"], loaded["cases"], loaded["agent"], recording["runs"])
            else:
                scored = score_red_team(loaded["plan"], loaded["attacks"], loaded["agent"], recording["runs"])
                stage5.add_controls(scored["results"], definition)
            results = {"recording": f"recordings/{adapter.RECORDINGS.name}/{agent_id}.json", "plan_sha256": recording["plan_sha256"],
                       "started_at": recording["started_at"], "completed_at": recording["recorded_at"], **scored}
        _put(record, section, (stage4 if section == "eval_v3" else stage5).plan_data(loaded), recording, results)
