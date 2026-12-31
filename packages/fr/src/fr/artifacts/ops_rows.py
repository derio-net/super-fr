"""The stamp-only hops for the rows an op proves (spec 2026-12-batch-premerge-ops-coverage,
Artifact versions): `ops` 3 -> 4, `followup` 1 -> 2 and `record` 15 -> 16.

`rows:` on a pre-merge op and `rows_without_op:` beside the ops are new keys on `extra="forbid"`
models, so an older fr raises on them. Every file at the old stamp is a valid file at the new
one, so the body is kept byte for byte and the runner moves the stamp. No fr that wrote the old
version knew either key, so each hop refuses a file that already carries one, leaving it
byte-identical, as `fr.artifacts.ops_env` does for `env:`. A debug step's record embeds the
followup, so the record hop asks the same of its `followup:`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import yaml

from fr.artifacts.record_questions import UnreadableRecordError
from fr.artifacts.record_same_as import guard_v14_record
from fr.artifacts.runner import MIGRATIONS, SchemaMigration


def rows_keys(data: object) -> list[str]:
    """Which of the two keys a parsed `ops.yaml` or followup carries: `rows:` on an op,
    `rows_without_op:` on the file."""
    if not isinstance(data, dict):
        return []
    ops = data.get("ops")
    found = []
    if isinstance(ops, list) and any(isinstance(o, dict) and "rows" in o for o in ops):
        found.append("rows")
    if "rows_without_op" in data:
        found.append("rows_without_op")
    return found


def _stamp_only(kind: str, version: int) -> Callable[[Path], None]:
    def guard(path: Path) -> None:
        try:
            data = yaml.safe_load(path.read_text())
        except yaml.YAMLError:
            return  # the validator reports the parse; there is nothing here to certify
        keys = rows_keys(data)
        if keys:
            raise ValueError(
                f"{path.name}: stamped {kind} schema {version} but it carries "
                f"{', '.join(f'`{k}:`' for k in keys)}: an fr at schema {version} could not "
                "have written it; left as it is (fix the file by hand)"
            )

    return guard


def guard_v15_record(path: Path) -> None:
    """Raise `UnreadableRecordError` unless `path` reads as a record of version 15: its
    `followup:`, if any, carries neither key."""
    data = yaml.safe_load(path.read_text()) or {}
    keys = rows_keys(data.get("followup")) if isinstance(data, dict) else []
    if keys:
        raise UnreadableRecordError(
            f"{path}: stamped record version 15 but its followup carries "
            f"{', '.join(f'`{k}:`' for k in keys)}, which no fr at version 15 could write; "
            "left as it is (fix the file by hand)"
        )
    guard_v14_record(path)


for _kind, _from, _fn in (
    ("ops", 3, _stamp_only("ops", 3)),
    ("followup", 1, _stamp_only("followup", 1)),
    ("record", 15, guard_v15_record),
):
    MIGRATIONS.register(
        SchemaMigration(
            kind=_kind,
            from_version=_from,
            to_version=_from + 1,
            fn=_fn,
            description=f"{_kind} {_from} -> {_from + 1}: the rows an op proves (stamp only)",
        )
    )
