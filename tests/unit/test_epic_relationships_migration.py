"""The `epic` kind's 1 -> 2 hop (spec 2026-12-batch-epic-relationships R1): stamp only, and a
chart stamped 1 that already holds `## Relationships` is refused, not certified."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts import MIGRATIONS, ArtifactMigrationError
from fr.artifacts.registry import artifact_kind
from fr.artifacts.runner import migrate_text
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.epic_helpers import EPIC, charted, git_repo, write_epic


def test_the_epic_kind_is_at_two_with_a_stamp_only_hop() -> None:
    assert artifact_kind("epic").current_version == 2
    [hop] = MIGRATIONS.chain("epic", 1)
    assert (hop.from_version, hop.to_version) == (1, 2)


def test_a_plain_chart_moves_by_its_stamp_alone() -> None:
    migrated = migrate_text("epic", EPIC, suffix=".md")
    assert migrated == EPIC.replace("fr_schema: 1", "fr_schema: 2", 1)


def test_a_stamp_one_chart_that_holds_the_table_is_refused() -> None:
    with pytest.raises(ArtifactMigrationError, match="set `fr_schema: 2`"):
        migrate_text("epic", charted(stamp=1), suffix=".md")


def _validate(root: Path):  # type: ignore[no-untyped-def]
    return CliRunner().invoke(
        app, ["validate", "artifacts", "--kind", "epic", "--allow-migratable"],
        env={"FR_REPO_ROOT": str(root)},
    )  # fmt: skip


def test_allow_migratable_passes_a_plain_chart_and_fails_one_with_the_table(
    tmp_path: Path,
) -> None:
    root = git_repo(tmp_path / "repo")
    write_epic(root)
    plain = _validate(root)
    assert plain.exit_code == 0, plain.output
    assert "stale, migratable" in plain.output
    write_epic(root, text=charted(stamp=1))
    held = _validate(root)
    assert held.exit_code == 1, held.output
    assert "fr_schema: 2" in held.output
