"""Record 14 -> 15: `same_as` on a finding item, a finding that came back (spec
2026-12-batch-review-convergence R16).

Stamp-only: nothing was removed or moved, so the live model reads every version-14 record. What
it would also accept, and version 14 would not, is exactly `same_as`, so the hop refuses a
record carrying it (no fr at record 14 could have written it) and leaves it byte-identical.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from fr.artifacts.record_exit_gates import guard_v9_record
from fr.artifacts.record_questions import UnreadableRecordError
from fr.artifacts.runner import MIGRATIONS, SchemaMigration


def guard_v14_record(path: Path) -> None:
    """Raise `UnreadableRecordError` unless `path` reads as a record of version 14."""
    guard_v9_record(path)
    data = yaml.safe_load(path.read_text()) or {}
    items = data.get("journal") if isinstance(data, dict) else None
    linked = [i.get("id") for i in items or () if isinstance(i, dict) and "same_as" in i]
    if linked:
        raise UnreadableRecordError(
            f"{path}: stamped record version 14 but its journal item(s) {linked} carry "
            "`same_as`, which no fr at version 14 could write; left as it is (fix the file by "
            "hand)"
        )


MIGRATIONS.register(
    SchemaMigration(
        kind="record",
        from_version=14,
        to_version=15,
        fn=guard_v14_record,
        description="record: `same_as` on a finding that came back; stamp only",
    )
)
