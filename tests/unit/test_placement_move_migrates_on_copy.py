"""The move migrates every artifact it copies out of `repo` (operator decision 2026-12-10).

Under `repo` an archived artifact is frozen and never migrated; once moved it is a merged
feature's root, frozen too, so every read would migrate it in memory, and a hop that writes
a companion file cannot run there at all (rehearse-cutover: ~27 old run cursors skipped on
every read, three stale journals failing `fr validate artifacts`)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.runner import MIGRATIONS
from fr.placement import move_tree

JOURNAL = "journals/plans/2026-01-01-alpha.md"
OLD_JOURNAL = (
    "# Journal: 2026-01-01-alpha\n\n"
    "<!-- fr:journal kind=discovery scope=plan id=d1 created=2026-01-01T10:00:00 -->\n"
    "### d1 · discovery · a thing found\n\nIts body.\n"
)


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=fr-test", "-c", "user.email=fr-test@example.invalid", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def _repo(tmp_path: Path, files: dict[str, str]) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "feat: alpha")
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    return root


def _copied(root: Path, said: list[str]) -> dict[str, bytes]:
    commit = _git(root, "rev-parse", "origin/main")
    return move_tree.read(root, commit, "main", said.append).files()


def test_an_archived_journal_is_copied_at_this_frs_version(tmp_path: Path) -> None:
    archived = f"{paths.ARTIFACT_ROOT}/implemented/{JOURNAL}"
    root = _repo(tmp_path, {archived: OLD_JOURNAL})
    said: list[str] = []
    copied = _copied(root, said)
    text = copied[f"{paths.ARTIFACT_ROOT}/{JOURNAL}"].decode()
    current = MIGRATIONS.kind("journal").current_version
    assert f"fr:journal-schema={current}" in text
    assert "a thing found" in text  # the entries are kept
    assert any(line.startswith("migrated ") for line in said), said


def test_a_file_the_runner_cannot_migrate_is_copied_as_it_is_and_named(tmp_path: Path) -> None:
    # YAML that says what branch it is of, and no cursor the runner can migrate; a cursor that
    # is no YAML at all is refused before (`test_placement_move_run_plan_colocated.py`)
    bad = "schema_version: 5\nbranch: feat/alpha\nthis: is not a cursor\n"
    run = f"{paths.ARTIFACT_ROOT}/implemented/runs/2026-01-01-alpha.yaml"
    root = _repo(tmp_path, {run: bad})
    said: list[str] = []
    copied = _copied(root, said)
    assert copied[f"{paths.ARTIFACT_ROOT}/runs/2026-01-01-alpha.yaml"] == bad.encode()
    assert any("copied as it is" in line and "2026-01-01-alpha.yaml" in line for line in said), said


@pytest.mark.parametrize("archived", [True, False])
def test_a_current_artifact_is_copied_byte_for_byte(tmp_path: Path, archived: bool) -> None:
    current = MIGRATIONS.kind("journal").current_version
    text = f"<!-- fr:journal-schema={current} -->\n{OLD_JOURNAL}"
    where = "implemented/" if archived else ""
    root = _repo(tmp_path, {f"{paths.ARTIFACT_ROOT}/{where}{JOURNAL}": text})
    assert _copied(root, [])[f"{paths.ARTIFACT_ROOT}/{JOURNAL}"] == text.encode()
