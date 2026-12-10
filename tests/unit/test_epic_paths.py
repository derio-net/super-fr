"""The epic directories in the one paths table (spec 2026-11-29-epics-architect R1, R5)."""

from __future__ import annotations

from pathlib import Path

from fr.artifacts.paths import ARTIFACT_ROOT, KIND_DIRS

from tests.unit.settings_repo import make_repo


def test_the_paths_table_names_the_epic_directories() -> None:
    assert KIND_DIRS["epic"] == f"{ARTIFACT_ROOT}/epics"
    assert KIND_DIRS["epic-archived"] == f"{ARTIFACT_ROOT}/implemented/epics"
    assert KIND_DIRS["journal-epics"] == f"{ARTIFACT_ROOT}/journals/epics"
    assert KIND_DIRS["journal-archived-epics"] == f"{ARTIFACT_ROOT}/implemented/journals/epics"


def test_settings_paths_names_the_epic_variables(tmp_path: Path) -> None:
    from fr.commands.settings_cmd import paths_answers

    root = make_repo(tmp_path)
    answers = paths_answers(root)
    assert answers["FR_EPICS_DIR"] == str(root / f"{ARTIFACT_ROOT}/epics")
    assert answers["FR_ARCHIVED_EPICS_DIR"] == str(root / f"{ARTIFACT_ROOT}/implemented/epics")
    assert answers["FR_EPIC_JOURNALS_DIR"] == str(root / f"{ARTIFACT_ROOT}/journals/epics")
    assert answers["FR_ARCHIVED_EPIC_JOURNALS_DIR"] == str(
        root / f"{ARTIFACT_ROOT}/implemented/journals/epics"
    )
