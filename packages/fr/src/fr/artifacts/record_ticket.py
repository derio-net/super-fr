"""Record 13 -> 14: do not infer tickets or edits for an older dispatch."""

from pathlib import Path

import yaml

from fr.artifacts.record_exit_gates import guard_v9_record
from fr.artifacts.record_questions import UnreadableRecordError
from fr.artifacts.runner import MIGRATIONS, SchemaMigration


def guard_v13_record(path: Path) -> None:
    # The older body is additive. Its closed set excludes exactly these fields.
    guard_v9_record(path)
    if {"ticket", "edits"}.intersection(yaml.safe_load(path.read_text()) or {}):
        raise UnreadableRecordError(f"{path}: a version-13 record cannot carry ticket or edits")


MIGRATIONS.register(
    SchemaMigration(
        kind="record",
        from_version=13,
        to_version=14,
        fn=guard_v13_record,
        description="record: issued ticket and owned edits; stamp only",
    )
)
