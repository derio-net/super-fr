"""The `record` kind's 12 -> 13 migration (spec
`2026-11-29-batch-ci-evidence-truth-design.md` R14, Design E).

A step record's `questions.trigger` takes a third value, `answer-reopened-scope`: a new
value of a `Literal` on an `extra="forbid"` model released fr versions read. Every v12
record already names one of the two older triggers (or none), so this rewrites no body;
the runner writes the stamp once `fn` returns.

`fn` refuses to let the runner stamp a record that does not read as version 12. Nothing
was removed or moved, so the live model reads every v12 record; what it would also
accept, and version 12 would not, is exactly the new trigger, so the hop refuses a
record carrying it (no fr at record 12 could have written it). The day a field is
removed, this hop must be pointed at a frozen `RecordV12` like every earlier hop.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from fr.artifacts.record_amendments import guard_v10_record
from fr.artifacts.record_questions import UnreadableRecordError
from fr.artifacts.runner import MIGRATIONS, SchemaMigration

MIGRATION_NAME = "record-reopened"
NEW_TRIGGER = "answer-reopened-scope"

__all__ = ["MIGRATION_NAME", "RECORD_REOPENED_MIGRATION", "guard_v12_record"]


def _carries_the_new_trigger(data: Any) -> bool:
    questions = data.get("questions") if isinstance(data, dict) else None
    return isinstance(questions, dict) and questions.get("trigger") == NEW_TRIGGER


def guard_v12_record(path: Path) -> None:
    """Raise `UnreadableRecordError` unless `path` reads as a record of version 12,
    leaving it untouched either way.

    The readability chain is `guard_v10_record`, not `guard_v11_record`: the v11 guard
    refuses a `lens` journal item, which is exactly what the 11 -> 12 hop added, so a
    valid v12 record may carry one."""
    guard_v10_record(path)
    if _carries_the_new_trigger(yaml.safe_load(path.read_text())):
        raise UnreadableRecordError(
            f"{path}: stamped record version 12 but its `questions.trigger` is "
            f"`{NEW_TRIGGER}`, which no fr at version 12 could write; left as it is (fix the "
            "file by hand)"
        )


RECORD_REOPENED_MIGRATION = SchemaMigration(
    kind="record",
    from_version=12,
    to_version=13,
    fn=guard_v12_record,
    description=f"record: add the `{NEW_TRIGGER}` question-round trigger — stamp only",
)

MIGRATIONS.register(RECORD_REOPENED_MIGRATION)
