"""govern <system-id>: run the stages built so far and write the case file."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import ROOT, SYSTEM_IDS, VERSION_3, GovernanceError, casefile, stage1, stage2, stage3, stage4, stage5, stage6, stage7, version2, version3, versions
from .adapters.harness import scope_files
from .record import load_or_new, read_json, save, write_text


def govern(system_id: str, out: Path = ROOT) -> dict:
    definition = read_json(ROOT / "systems" / f"{system_id}.json")
    record_path = out / "records" / f"{system_id}.json"
    record = load_or_new(record_path, definition["system"])
    stage1.run(record, definition)
    stage2.run(record, definition)
    reviews = [ROOT / "systems" / f"{name}.review.json" for name in (system_id, VERSION_3.get(system_id))]
    stage3.run(record, definition, *(read_json(path) if path.exists() else None for path in reviews))
    stage4.run(record, definition)
    stage5.run(record, definition)
    version2.run(record, definition)
    version3.run(record, definition)
    versions.run(record, definition)
    stage6.run(record, definition)
    stage7.run(record, definition)
    save(record, record_path)
    for name, text in scope_files(definition).items():
        write_text(out / "scopes" / name, text)
    write_text(out / "casefiles" / f"{system_id}.md", casefile.render(record))
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="govern", description="Run the stages built so far for a system, from recordings. Makes no model calls.")
    parser.add_argument("system", choices=[*SYSTEM_IDS, "all"])
    parser.add_argument("--out", type=Path, default=ROOT, help="folder for records, scopes and case files (default: this repo)")
    args = parser.parse_args(argv)
    for system_id in SYSTEM_IDS if args.system == "all" else [args.system]:
        try:
            record = govern(system_id, args.out)
        except GovernanceError as error:
            print(f"{system_id}: {error}", file=sys.stderr)
            return 1
        tier = record["tier"]["data"]
        state = f"{tier['confirmation']['tier']} tier, confirmed" if tier["confirmation"] else f"{tier['proposed']} tier proposed, needs confirmation"
        print(f"{system_id}: {state}; {len(record['policy']['data']['gaps'])} policy gaps; see casefiles/{system_id}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
