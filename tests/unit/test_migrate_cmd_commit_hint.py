"""Run the migration advice against local checkouts, including a shared index (#2115)."""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.epic_root_repos import commit_placement, placed, placement_worktree
from tests.unit.settings_repo import git, make_repo
from tests.unit.stealth_repo import stealth_home
from tests.unit.test_clean_layout import make
from tests.unit.test_placement_quiet import QUIET, push_fr_branch

__all__ = ["stealth_home"]

STALE = "<!-- fr:journal-schema=5 -->\n# Journal: carried\n"


def _migrate(root: Path, *args: str) -> str:
    result = CliRunner().invoke(
        app, ["migrate", "artifacts", "--yes", *args], env={"FR_REPO_ROOT": str(root)}
    )
    assert result.exit_code == 0, result.output
    return result.output


def _commands(output: str) -> list[list[str]]:
    return [shlex.split(line) for line in output.splitlines() if line.strip().startswith("git ")]


def _run_advice(output: str, cwd: Path, *checkouts: Path) -> None:
    commands = _commands(output)
    assert len(commands) == 2 * len(checkouts), output
    for cmd in commands:
        subprocess.run(cmd, cwd=cwd, check=True, capture_output=True)
    for checkout in checkouts:
        assert git(checkout, "diff", "--cached", "--name-only") == "unrelated\n"
        assert not git(checkout, "diff", "--name-only")


def _stage_other(root: Path) -> None:
    (root / "unrelated").write_text("another writer\n")
    git(root, "add", "unrelated")


def _product_file(root: Path) -> None:
    (root / ".fr-isolation-allow").write_text("data/**\n")
    git(root, "add", ".fr-isolation-allow")
    git(root, "commit", "-qm", "old allowlist")


@pytest.mark.parametrize("kind", [paths.QUIET, paths.STEALTH])
@pytest.mark.parametrize("mixed", [False, True])
def test_local_journal_and_optional_product_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str, mixed: bool
) -> None:
    fixture = placed(kind, tmp_path)
    product = fixture.root
    monkeypatch.chdir(product)
    placement = placement_worktree(fixture)
    branch = git(product, "branch", "--show-current").strip()
    feature = make(placement / fixture.prefix, "2026-12", "carried", branch=branch)
    journal = feature / "debug/carried.md"
    commit_placement(fixture, {journal: STALE})
    if mixed:
        _product_file(product)
    _stage_other(product)
    _stage_other(placement)
    before = fixture.tip()
    output = _migrate(product)
    assert "configuration branch" not in output and "uncommitted" in output, output
    assert "journal-schema=6" in journal.read_text()
    assert fixture.tip() == before and git(placement, "rev-parse", "HEAD").strip() == before
    assert not _commands(_migrate(product))
    _run_advice(output, tmp_path, placement, *([product] if mixed else []))
    assert git(placement, "show", "--format=", "--name-only", "HEAD").strip() == (
        journal.relative_to(placement).as_posix()
    )
    if mixed:
        assert git(product, "show", "HEAD:.fr/isolation-allow") == "data/**\n"


def test_product_only_from_a_symlink_with_shell_characters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    top = tmp_path / "work [a] 'here'"
    top.mkdir()
    root = make_repo(top)
    _product_file(root)
    _stage_other(root)
    link = tmp_path / "link"
    link.symlink_to(root)
    monkeypatch.chdir(link)
    output = _migrate(link)
    _run_advice(output, tmp_path, root)
    assert git(root, "show", "HEAD:.fr/isolation-allow") == "data/**\n"


@pytest.mark.parametrize("with_move", [False, True])
def test_published_configuration_only_leaves_product_deletions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, with_move: bool
) -> None:
    root = make_repo(tmp_path)
    old = root / paths.OLD_ARTIFACT_ROOT / "models.yaml"
    if with_move:
        old.parent.mkdir(parents=True)
        old.write_text("opencode:\n  hard: m\n")
        git(root, "add", str(old))
        git(root, "commit", "-qm", "old models")
        git(root, "push", "-q", "origin", "main")
    push_fr_branch(root, QUIET)
    git(root, "fetch", "-q", "origin")
    git(root, "checkout", "-qb", "feat/old")
    monkeypatch.chdir(root)
    output = _migrate(root)
    assert git(tmp_path / "origin.git", "show", "fr-config:.fr/settings.yaml") == QUIET
    assert "configuration branch" in output, output
    if with_move:
        assert ".fr/models.yaml" in output
        _stage_other(root)
        _run_advice(output, tmp_path, root)
        assert not old.exists()
    else:
        assert ".fr/settings.yaml" in output
        assert "not committed" not in output and "uncommitted" not in output
        assert not _commands(output)
