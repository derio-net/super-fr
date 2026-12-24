"""`fr.epic.root.commit_epic`, the one writer of the epic root (spec 2026-12-09-epics-off-repo
R3; plan phase 1, task 3).

Real quiet and stealth fixtures: the placement branch lives in a LOCAL bare repo, a second
writer is a second clone of it, and an unwritable remote is a pre-receive hook that
declines. git is never mocked.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.epic.root import EpicRootRefused, commit_epic

from tests.unit.epic_root_repos import Placed, placed, push_from, second_clone
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home

__all__ = ["stealth_home"]

KINDS = [paths.QUIET, paths.STEALTH]
NOTE = "notes/a.md"


def _worktree(fixture: Placed) -> Path:
    space = paths.space_for(fixture.root)
    return space.root.parent if fixture.placement == paths.STEALTH else space.root


def _writer(text: str, calls: list[str] | None = None) -> Callable[[Path], list[Path]]:
    def build(epic_root: Path) -> list[Path]:
        if calls is not None:
            calls.append((epic_root / NOTE).read_text() if (epic_root / NOTE).exists() else "")
        target = epic_root / NOTE
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        return [target]

    return build


def _local_ahead(fixture: Placed) -> str:
    wt = _worktree(fixture)
    tracking = f"refs/remotes/origin/{fixture.branch}"
    return git(wt, "rev-list", "--count", f"{tracking}..HEAD").strip()


@pytest.mark.parametrize("kind", KINDS)
def test_one_commit_lands_holding_exactly_the_built_files(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    before = fixture.files()
    sha = commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert sha == fixture.tip()
    assert sorted(set(fixture.files()) - set(before)) == [fixture.rel(NOTE)]
    changed = git(fixture.remote, "show", "--name-only", "--format=", fixture.branch).split()
    assert changed == [fixture.rel(NOTE)]
    assert fixture.show(fixture.rel(NOTE)) == "one\n"
    assert _local_ahead(fixture) == "0"


@pytest.mark.parametrize("kind", KINDS)
def test_it_builds_on_the_fetched_tip(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)  # the placement worktree exists, then falls behind
    other = second_clone(fixture, tmp_path)
    push_from(other, fixture, {NOTE: "theirs\n"})
    seen: list[str] = []
    commit_epic(fixture.root, _writer("mine\n", seen), "chore(epic): a note", retry=False)
    assert seen == ["theirs\n"]
    assert fixture.show(fixture.rel(NOTE)) == "mine\n"


@pytest.mark.parametrize("kind", KINDS)
def test_a_race_without_conflict_lands_on_retry(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    other = second_clone(fixture, tmp_path)
    raced: list[int] = []

    def build(epic_root: Path) -> list[Path]:
        if not raced:
            raced.append(1)
            push_from(other, fixture, {"notes/b.md": "theirs\n"})
        return _writer("mine\n")(epic_root)

    commit_epic(fixture.root, build, "chore(epic): a note", retry=True)
    assert fixture.show(fixture.rel("notes/b.md")) == "theirs\n"
    assert fixture.show(fixture.rel(NOTE)) == "mine\n"


@pytest.mark.parametrize("kind", KINDS)
def test_a_conflicting_race_rebuilds_on_the_new_tip(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    other = second_clone(fixture, tmp_path)
    seen: list[str] = []

    def build(epic_root: Path) -> list[Path]:
        if not seen:
            push_from(other, fixture, {NOTE: "theirs\n"})
        seen.append((epic_root / NOTE).read_text() if (epic_root / NOTE).exists() else "")
        target = epic_root / NOTE
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(seen[-1] + "mine\n")
        return [target]

    commit_epic(fixture.root, build, "chore(epic): a note", retry=True)
    assert seen == ["", "theirs\n"]
    assert fixture.show(fixture.rel(NOTE)) == "theirs\nmine\n"


@pytest.mark.parametrize("kind", KINDS)
def test_without_retry_a_race_is_taken_back(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    other = second_clone(fixture, tmp_path)
    paths.space_for(fixture.root)
    wt = _worktree(fixture)
    local_before = git(wt, "rev-parse", "HEAD").strip()

    def build(epic_root: Path) -> list[Path]:
        theirs = push_from(other, fixture, {NOTE: "theirs\n"})
        built.append(theirs)
        return _writer("mine\n")(epic_root)

    built: list[str] = []
    with pytest.raises(EpicRootRefused, match="moved"):
        commit_epic(fixture.root, build, "chore(epic): a note", retry=False)
    assert git(wt, "rev-parse", "HEAD").strip() == local_before  # the commit taken back
    assert fixture.tip() == built[0]
    assert not (paths.epic_write_root(fixture.root) / NOTE).exists()  # as at the local tip
    assert git(wt, "status", "--porcelain").strip() == ""
    assert _local_ahead(fixture) == "0"


@pytest.mark.parametrize("kind", KINDS)
def test_three_moved_remotes_in_a_row_refuse(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    other = second_clone(fixture, tmp_path)
    calls: list[int] = []

    def build(epic_root: Path) -> list[Path]:
        calls.append(1)
        push_from(other, fixture, {f"notes/race-{len(calls)}.md": "x\n"})
        return _writer("mine\n")(epic_root)

    with pytest.raises(EpicRootRefused, match="3 attempts"):
        commit_epic(fixture.root, build, "chore(epic): a note", retry=True)
    assert len(calls) == 3
    assert fixture.rel(NOTE) not in fixture.files()
    assert _local_ahead(fixture) == "0"
    assert git(_worktree(fixture), "status", "--porcelain").strip() == ""


@pytest.mark.parametrize("kind", KINDS)
def test_an_unwritable_remote_refuses_at_once(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    before = fixture.tip()
    hook = fixture.remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'declined by policy' >&2\nexit 1\n")
    hook.chmod(0o755)
    calls: list[int] = []

    def build(epic_root: Path) -> list[Path]:
        calls.append(1)
        return _writer("mine\n")(epic_root)

    with pytest.raises(EpicRootRefused, match="declined by policy"):
        commit_epic(fixture.root, build, "chore(epic): a note", retry=True)
    assert calls == [1]
    assert fixture.tip() == before
    assert _local_ahead(fixture) == "0"
    assert not (paths.epic_write_root(fixture.root) / NOTE).exists()


@pytest.mark.parametrize("kind", KINDS)
def test_a_dead_connection_is_not_called_a_refusal(kind: str, tmp_path: Path) -> None:
    """gh#1959: nobody refused the push, so the operator retries instead of looking for a
    permission. The fetch URL still answers; port 1 of this host takes no connection."""
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)
    tip = fixture.tip()
    git(_worktree(fixture), "config", "remote.origin.pushurl", "http://127.0.0.1:1/r.git")
    with pytest.raises(EpicRootRefused, match="did not confirm the push") as caught:
        commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert "refused the push" not in str(caught.value)
    assert fixture.tip() == tip and _local_ahead(fixture) == "0"


@pytest.mark.parametrize("kind", KINDS)
def test_a_refusing_build_leaves_the_epic_root_as_it_was(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    before = fixture.tip()

    def build(epic_root: Path) -> list[Path]:
        _writer("half\n")(epic_root)
        raise EpicRootRefused("the builder refused")

    with pytest.raises(EpicRootRefused, match="the builder refused"):
        commit_epic(fixture.root, build, "chore(epic): a note", retry=True)
    assert fixture.tip() == before
    assert not (paths.epic_write_root(fixture.root) / NOTE).exists()
    assert git(_worktree(fixture), "status", "--porcelain").strip() == ""


@pytest.mark.parametrize("kind", KINDS)
def test_a_dirty_epic_root_or_unpushed_commit_refuses(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    note = paths.epic_write_root(fixture.root) / NOTE
    note.write_text("hand edit\n")
    with pytest.raises(EpicRootRefused, match="uncommitted"):
        commit_epic(fixture.root, _writer("two\n"), "chore(epic): a note", retry=True)
    assert note.read_text() == "hand edit\n"
    wt = _worktree(fixture)
    git(wt, "commit", "-qam", "local only")
    with pytest.raises(EpicRootRefused, match="not on the remote"):
        commit_epic(fixture.root, _writer("two\n"), "chore(epic): a note", retry=True)


def test_the_repo_placement_has_no_epic_root_writer(tmp_path: Path) -> None:
    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    with pytest.raises(EpicRootRefused, match="repo placement"):
        commit_epic(root, _writer("x\n"), "chore(epic): a note", retry=True)


@pytest.mark.parametrize("kind", KINDS)
def test_a_failed_first_commit_leaves_nothing_staged(kind: str, tmp_path: Path) -> None:
    """Review p1-r2: the epic root does not exist at the base yet and the commit itself
    fails (signing is forced on with a signer that always fails). The take-back unstages and
    removes the files the attempt added: no file is left staged or on disk."""
    fixture = placed(kind, tmp_path)
    wt = _worktree(fixture)
    assert not paths.epic_write_root(fixture.root).exists()
    git(wt, "config", "commit.gpgSign", "true")
    git(wt, "config", "gpg.program", "false")
    before = fixture.tip()
    with pytest.raises(EpicRootRefused, match="cannot commit"):
        commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert git(wt, "status", "--porcelain").strip() == ""
    assert not (paths.epic_write_root(fixture.root) / NOTE).exists()
    assert fixture.tip() == before


@pytest.mark.parametrize("kind", KINDS)
def test_a_take_back_that_fails_says_so(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review l-errors-r1: when a take-back step fails, the refusal names git's words and the
    base to reset to, instead of claiming nothing was written."""
    import fr.epic.root as root

    fixture = placed(kind, tmp_path)
    real = root._git

    def failing_clean(cwd, *args):  # type: ignore[no-untyped-def]
        if args[:1] == ("clean",):
            return real(cwd, "clean", "--no-such-flag")
        return real(cwd, *args)

    monkeypatch.setattr(root, "_git", failing_clean)

    def refusing(epic_root: Path) -> list[Path]:
        raise EpicRootRefused("the build refused")

    with pytest.raises(EpicRootRefused, match="could not take this attempt back"):
        commit_epic(fixture.root, refusing, "chore(epic): never", retry=False)
