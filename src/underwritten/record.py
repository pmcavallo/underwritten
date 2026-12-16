"""The shared record: load, change, validate and save records/<id>.json."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from . import INSURER, ROOT, GovernanceError


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def intake(definition: dict) -> dict:
    """The entry that stage 3 assessed. It differs from the definition once the inventory has moved to a later version."""
    return read_json(ROOT / "systems" / definition["intake"]) if "intake" in definition else definition


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


@cache
def _validator() -> Draft202012Validator:
    schema = read_json(ROOT / "schema" / "record.schema.json")
    return Draft202012Validator(schema, format_checker=FormatChecker())


def validate(record: dict) -> None:
    errors = [f"{'/'.join(map(str, e.absolute_path)) or 'record'}: {e.message}" for e in _validator().iter_errors(record)]
    known = {entry["id"] for entry in record.get("provenance", [])}
    for name, section in record.items():
        if isinstance(section, dict) and "provenance_id" in section and section["provenance_id"] not in known:
            errors.append(f"{name}: provenance_id {section['provenance_id']} has no provenance entry")
    if errors:
        raise GovernanceError("The record does not fit the schema:\n  " + "\n  ".join(errors))


def load_or_new(path: Path, system: dict) -> dict:
    if path.exists():
        record = read_json(path)
        validate(record)
        record["system"] = system
        return record
    return {"schema_version": "1.0", "synthetic_data": True, "insurer": INSURER, "system": system, "provenance": []}


def put(record: dict, section: str, data: Any, *, status: str, engine: str, engine_version: str,
        mode: str, recorded_at: str | None = None, model: str | None = None, cost_usd: float = 0) -> None:
    """Write one section and log where it came from.

    Provenance is append-only. A rerun that changes nothing adds no entry,
    so running the same command twice leaves the file as it was.
    """
    source = {"engine": engine, "engine_version": engine_version, "mode": mode,
              "model": model, "recorded_at": recorded_at, "cost_usd": cost_usd}
    old = record.get(section)
    if old and old["data"] == data and old["status"] == status:
        entry = next(e for e in record["provenance"] if e["id"] == old["provenance_id"])
        if all(entry[key] == value for key, value in source.items()):
            return
    entry_id = f"p{len(record['provenance']) + 1:03d}"
    record["provenance"].append({
        "id": entry_id, "section": section, **source,
        "produced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    record[section] = {"status": status, "provenance_id": entry_id, "data": data}


def save(record: dict, path: Path) -> None:
    validate(record)
    write_text(path, json.dumps(record, indent=2, ensure_ascii=False) + "\n")
