"""The `usage` kind's 2 -> 3 migration: a session's `unpriced` reason (super-fr#2288, R3).

One new optional field on the `extra="forbid"` `SessionEntry`, which every
released fr reads, so a file carrying it raises in an older fr: a shape change
under `.claude/rules/artifact-versioning.md`. Hence the stamp bump
(`fr.artifacts.registry`), this migration (imported by the package `__init__`)
and the model-driven validator (`fr.artifacts.structure.validate_usage`).

**Stamp-only.** A version-2 file has no reason, which reads as "no reason
recorded", so there is no body to translate. What `fn` owes is the refusal: a
file the live model cannot parse is not certified as version 3, and is left
byte-identical.
"""

from __future__ import annotations

from pathlib import Path

from fr.artifacts.runner import MIGRATIONS, ArtifactMigrationError, SchemaMigration

MIGRATION_NAME = "usage-unpriced-v3"


class UnreadableUsageV2FileError(ArtifactMigrationError):
    """A usage file that does not read as version 2."""


def refuse_unreadable_v2_usage(path: Path) -> None:
    """Raise `UnreadableUsageV2FileError` unless `path` parses as a usage file.

    Recorded by the runner as that one artifact's failure: every other file
    still migrates, this one stays on 2 and is retried next time."""
    from fr.usage.file import UsageFileError, parse_usage

    try:
        parse_usage(path.read_text())
    except (OSError, UsageFileError) as e:
        raise UnreadableUsageV2FileError(
            f"{path}: not a readable version-2 usage file ({e}), so fr will not stamp it "
            "as version 3. Fix the file by hand. It is left on its current version and "
            "will be retried."
        ) from e


USAGE_UNPRICED_V3_MIGRATION = SchemaMigration(
    kind="usage",
    from_version=2,
    to_version=3,
    fn=refuse_unreadable_v2_usage,
    description="usage: add a session's reason for a missing price; stamp only, no body change",
)

MIGRATIONS.register(USAGE_UNPRICED_V3_MIGRATION)
