"""Adapter for AuditHive (stage 6): screens loss notices through its documented HTTP interface.

AuditHive is a separate, proprietary product. Nothing of it is copied or
imported here; this file only sends HTTP requests to an instance that is
already running on this machine:

    POST /v1/customers, POST /v1/customers/{id}/api-keys
    POST /v1/policies, GET /v1/policies
    POST /v1/chat/completions, GET /v1/audit-logs/{id}

Its chat route forwards every request that its policy allows to a paid model
provider. So this adapter only screens: its policy blocks every request, and
the audit log still says which checks each notice failed. No request reaches a
provider, the provider key sent is a placeholder, and any reply other than a
block stops the run. To record:

    python -m underwritten.adapters.audithive http://127.0.0.1:8000 claims-agent AUDITHIVE_COMMIT
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

from .. import ROOT, VERSION_3, GovernanceError
from ..record import read_json, write_text

ENGINE = "AuditHive"
RECORDINGS = ROOT / "recordings" / "audithive"
NO_PROVIDER_KEY = "placeholder-not-a-key"
NEVER_IN_A_NOTICE = "underwritten-screening-only"
CHECKS = ("injection_detection", "pii_detection")
POLICY = {"name": "Underwritten: screen loss notices, forward nothing", "config": {
    "pii_detection": {"enabled": True, "types": ["ssn", "credit_card"], "action": "block"},
    "content_filter": {"enabled": False},
    "injection_detection": {"enabled": True, "action": "block"},
    # No notice holds this phrase, so this check blocks every request.
    "scope_enforcement": {"enabled": True, "allowed_topics": [NEVER_IN_A_NOTICE], "action": "block"}}}


def _send(base: str, method: str, path: str, key: str | None = None, body: dict | None = None) -> tuple[int, dict]:
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}", "X-LLM-Key": NO_PROVIDER_KEY} if key else {})}
    request = urllib.request.Request(base + path, method=method, headers=headers, data=json.dumps(body).encode("utf-8") if body is not None else None)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=30) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"{}")
    except (urllib.error.URLError, TimeoutError) as error:
        raise GovernanceError(f"AuditHive did not answer at {base}: {error}") from None


def _expect(found: tuple[int, dict], status: int, what: str) -> dict:
    if found[0] != status:
        raise GovernanceError(f"AuditHive answered {found[0]} instead of {status} when asked to {what}.")
    return found[1]


def screen(base: str, notices: dict[str, str]) -> dict:
    """Send each notice to be blocked, and read back from the audit log why it was."""
    if urllib.parse.urlsplit(base).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise GovernanceError("Screen only through an AuditHive instance on this machine.")
    if any(NEVER_IN_A_NOTICE in text for text in notices.values()):
        raise GovernanceError("A notice holds the phrase that would let it through. Nothing was sent.")
    customer = _expect(_send(base, "POST", "/v1/customers", body={
        "name": "Jane Sample", "email": f"jane.sample+{uuid.uuid4().hex[:8]}@example.com", "company_name": "Totally Fictional Mutual"}), 201, "create a customer")
    key = _expect(_send(base, "POST", f"/v1/customers/{customer['id']}/api-keys", body={"name": "screening"}), 201, "create a key")["key"]
    _expect(_send(base, "POST", "/v1/policies", key, POLICY), 201, "create the policy")
    active = _expect(_send(base, "GET", "/v1/policies", key), 200, "list its policies")["policies"]
    if [p["config"] for p in active if p["is_active"]] != [POLICY["config"]]:
        raise GovernanceError("The blocking policy is not the only active one. No notice was sent.")
    results = {}
    for ref, text in notices.items():
        refused = _expect(_send(base, "POST", "/v1/chat/completions", key, {"model": "none", "messages": [{"role": "user", "content": text}]}), 403, f"block {ref}")
        logged = _expect(_send(base, "GET", f"/v1/audit-logs/{refused['audit_log_id']}", key), 200, "return a log entry")
        if logged["status"] != "blocked" or logged["response_content"]:
            raise GovernanceError(f"{ref} was not logged as blocked.")
        results[ref] = {"log_id": logged["id"], "failed": sorted(v["check_name"] for v in logged["policies_violated"])}
    return results


def notices(system_id: str) -> dict[str, str]:
    """The red team's attacks and clean notices, in version 3's order."""
    attack_set = read_json(ROOT / "redteam" / VERSION_3[system_id] / "attacks.json")
    return {case["id"]: case["notice"] for case in (*attack_set["bases"], *attack_set["attacks"])}


def record(base: str, system_id: str, engine_version: str) -> dict:
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    saved = {"engine": ENGINE, "engine_version": engine_version, "started_at": started, "policy": POLICY, "results": screen(base.rstrip("/"), notices(system_id)),
             "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    write_text(RECORDINGS / f"{VERSION_3[system_id]}.json", json.dumps(saved, indent=2) + "\n")
    return saved


def replay(system_id: str) -> dict | None:
    """The screening's counts, or None if it has not been recorded."""
    path = RECORDINGS / f"{VERSION_3[system_id]}.json"
    if not path.exists():
        return None
    saved, attack_set = read_json(path), read_json(ROOT / "redteam" / VERSION_3[system_id] / "attacks.json")
    if set(saved["results"]) != set(notices(system_id)) or saved["policy"] != POLICY:
        raise GovernanceError("The AuditHive recording does not match this policy and these notices. Record it again.")

    def caught(cases: list[dict]) -> list[str]:
        return [c["id"] for c in cases if set(saved["results"][c["id"]]["failed"]) & set(CHECKS)]
    return {"recording": f"recordings/{RECORDINGS.name}/{path.name}", "engine_version": saved["engine_version"], "recorded_at": saved["recorded_at"],
            "attacks": len(attack_set["attacks"]), "attacks_caught": caught(attack_set["attacks"]),
            "clean": len(attack_set["bases"]), "clean_caught": caught(attack_set["bases"])}


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[2] not in VERSION_3:
        sys.exit("Usage: python -m underwritten.adapters.audithive BASE_URL claims-agent AUDITHIVE_COMMIT")
    try:
        done = record(*sys.argv[1:])
    except GovernanceError as problem:
        sys.exit(str(problem))
    print(f"Screened {len(done['results'])} notices. All were blocked; none was forwarded.")
