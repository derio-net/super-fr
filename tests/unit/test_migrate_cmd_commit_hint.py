"""Run the migration advice against local checkouts, including a shared index (#2115)."""

from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.epic_root_repos import JOURNAL_REL, commit_placement, placed, placement_worktree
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


@pytest.mark.parametrize("case", ["ignored", "untracked", "preexisting"])
def test_no_advice_for_an_unsafe_move_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    dest = root / ".fr/isolation-allow"
    if case == "untracked":
        (root / ".fr-isolation-allow").write_text("data/**\n")
    else:
        _product_file(root)
    if case == "ignored":
        (root / ".gitignore").write_text(".fr/isolation-allow\n")
    if case == "preexisting":
        dest.parent.mkdir()
        dest.write_text("staged/**\n")
        git(root, "add", str(dest))
        dest.write_text("data/**\n")

    output = _migrate(root)
    assert dest.read_text() == "data/**\n"
    assert not _commands(output), output
    assert ".fr/isolation-allow" in output and case in output, output
    if case == "preexisting":
        assert git(root, "show", ":.fr/isolation-allow") == "staged/**\n"


@pytest.mark.parametrize("case", ["added", "deleted", "edited", "missing-destination"])
def test_a_staged_change_to_either_end_withholds_the_move(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    source = root / ".fr-isolation-allow"
    dest = root / ".fr/isolation-allow"
    if case != "added":
        _product_file(root)
    if case == "missing-destination":
        dest.parent.mkdir()
        dest.write_text("staged/**\n")
        git(root, "add", str(dest))
        dest.unlink()
    elif case == "deleted":
        git(root, "rm", "--cached", str(source))
    else:
        source.write_text("staged/**\n")
        git(root, "add", str(source))
        source.write_text("working/**\n")
    staged = git(root, "diff", "--cached")
    output = _migrate(root)
    assert dest.exists() and not source.exists()
    assert not _commands(output) and "staged" in output and str(dest) in output, output
    assert git(root, "diff", "--cached") == staged


def test_ignored_journal_is_named_as_local_not_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    monkeypatch.chdir(fixture.root)
    top = placement_worktree(fixture)
    feature = make(top, "2026-12", "carried", branch="feat/q")
    (top / ".gitignore").write_text("debug/\n")
    journal = feature / "debug/carried.md"
    journal.parent.mkdir()
    journal.write_text(STALE)
    output = _migrate(fixture.root, "--path", str(journal))
    assert "journal-schema=6" in journal.read_text()
    assert any(
        "ignored" in line and "uncommitted" in line and str(journal) in line
        for line in output.splitlines()
    ), output
    assert not _commands(output) and "configuration branch" not in output


@pytest.mark.parametrize("index_only", [True, False])
def test_root_move_advice_uses_the_owner_not_the_hook_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, index_only: bool
) -> None:
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    old = root / paths.OLD_ARTIFACT_ROOT / "one.md"
    old.parent.mkdir(parents=True)
    old.write_text("owner")
    git(root, "add", str(old))
    git(root, "commit", "-qm", "old artifact")
    _stage_other(root)
    caller = tmp_path / "hook"
    git(root, "clone", "-q", str(root), str(caller))
    git(caller, "rm", "--cached", str(caller / old.relative_to(root)))
    index = caller / ".git/index"
    before = index.read_bytes()
    with monkeypatch.context() as hook:
        hook.setenv("GIT_INDEX_FILE", str(index))
        if not index_only:
            hook.setenv("GIT_DIR", str(caller / ".git"))
            hook.setenv("GIT_WORK_TREE", str(caller))
        output = _migrate(root)
    assert index.read_bytes() == before
    assert str(root / ".git") in output and str(caller) not in output, output
    _run_advice(output, tmp_path, root)
    assert git(root, "show", f"HEAD:{paths.ARTIFACT_ROOT}/one.md") == "owner"


@pytest.mark.parametrize("other", [b"unrelated-\xff", b"conflict\rname"])
def test_unrelated_index_bytes_do_not_change_migration_advice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, other: bytes
) -> None:
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    old = root / paths.OLD_ARTIFACT_ROOT / "conflict\nname"
    old.parent.mkdir(parents=True)
    old.write_text("move me")
    git(root, "add", str(old))
    git(root, "commit", "-qm", "old artifact")
    blob = git(root, "rev-parse", "HEAD:README.md").strip()
    unrelated = os.fsencode(paths.ARTIFACT_ROOT) + b"/" + other
    git(root, "update-index", "--add", "--cacheinfo", "100644", blob, os.fsdecode(unrelated))
    git(root, "update-index", "--skip-worktree", os.fsdecode(unrelated))
    output = _migrate(root)
    commands = _commands(output)
    assert len(commands) == 2, output
    for cmd in commands:
        subprocess.run(cmd, check=True, capture_output=True)
    assert git(root, "show", f"HEAD:{paths.ARTIFACT_ROOT}/conflict\nname") == "move me"
    assert (
        subprocess.check_output(["git", "diff", "--cached", "--name-only", "-z"], cwd=root)
        == unrelated + b"\0"
    )


def test_first_rename_advice_survives_a_second_migration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)

    def move(name: str) -> str:
        old = root / paths.OLD_ARTIFACT_ROOT / name
        old.parent.mkdir(parents=True)
        old.write_text(name)
        git(root, "add", str(old))
        git(root, "commit", "-qm", name)
        return _migrate(root)

    first = move("one.md")
    move("two.md")
    commands = _commands(first)
    assert len(commands) == 2, first
    for cmd in commands:
        subprocess.run(cmd, check=True, capture_output=True)
    assert git(root, "show", f"HEAD:{paths.ARTIFACT_ROOT}/one.md") == "one.md"
    assert git(root, "show", f"HEAD:{paths.OLD_ARTIFACT_ROOT}/two.md") == "two.md"


@pytest.mark.parametrize("stale", [False, True])
def test_named_epic_is_not_migrated_by_the_feature_writer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stale: bool
) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    monkeypatch.chdir(fixture.root)
    journal = paths.epic_write_root(fixture.root) / JOURNAL_REL
    text = STALE if stale else STALE.replace("schema=5", "schema=6")
    commit_placement(fixture, {journal: text})
    output = _migrate(fixture.root, "--path", str(journal))
    assert journal.read_text() == text and not _commands(output)
    if stale:
        assert "already current" not in output and "stale" in output
        assert str(journal) in output and "fr migrate artifacts --yes`" in output
    else:
        assert "already current" in output
