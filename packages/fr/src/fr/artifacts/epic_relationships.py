"""The `epic` kind's 1 -> 2 hop: the optional `## Relationships` table (spec
2026-12-batch-epic-relationships R1).

Stamp-only. An older fr skips a section it does not know, so it would read a chart with the
table as one without it; the stamp makes its validator say that a newer fr wrote the chart. A
chart stamped 1 that already holds the table was written by hand or re-stamped backwards: the
hop REFUSES it rather than certify it, leaving it byte-identical. The structure validator
reports the same chart (`fr.artifacts.structure.validate_epic`).
"""

from __future__ import annotations

from pathlib import Path

from fr.artifacts.runner import MIGRATIONS, ArtifactMigrationError, SchemaMigration


class RelationshipsAtOneError(ArtifactMigrationError):
    """A chart stamped 1 that holds `## Relationships`."""


def _stamp_only(path: Path) -> None:
    from fr.epic.model import EpicError, parse_epic

    try:
        held = parse_epic(path.read_text()).holds_relationships
    except EpicError:
        return  # the validator reports what the grammar cannot read
    if held:
        raise RelationshipsAtOneError(
            f"{path.name}: stamped epic schema 1 but holds `## Relationships`, which an fr at "
            "schema 1 could not have written: set `fr_schema: 2` once every host runs an fr "
            "that reads the table; left as it is"
        )


MIGRATIONS.register(
    SchemaMigration(
        kind="epic",
        from_version=1,
        to_version=2,
        fn=_stamp_only,
        description="epic 1 -> 2: the optional Relationships table (stamp only)",
    )
)
