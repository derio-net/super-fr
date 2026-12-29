"""`fr.epic.root.commit_epic`, the one writer of the epic root (specs 2026-12-09-epics-off-repo
R3 and 2026-12-batch-epic-write-isolation R1-R3, R5-R7, R11).

Real quiet and stealth fixtures: the placement branch lives in a LOCAL bare repo, a second
writer is a second clone of it, and an unwritable remote is a pre-receive hook that
declines. git is never mocked.
"""

from __future__ import annotations

import errno
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
from typing import Any

import pytest
from fr import scratch
from fr.artifacts import paths
from fr.cli import app
from fr.epic.root import SCRATCH_PREFIX, EpicRootRefused, commit_epic
from fr.git_policy.boundaries import Receipt, marker
from fr.placement import quiet, stealth
from fr.triage import gitseam
from typer.testing import CliRunner

from tests.unit.epic_root_repos import (
    OTHERS,
    Placed,
    commit_placement,
    placed,
    push_from,
    second_clone,
    shared_work,
    unpublished_commit,
)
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


def test_the_repo_placement_has_no_epic_root_writer(tmp_path: Path) -> None:
    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    with pytest.raises(EpicRootRefused, match="repo placement"):
        commit_epic(root, _writer("x\n"), "chore(epic): a note", retry=True)


@pytest.mark.parametrize("kind", KINDS)
def test_a_failed_first_commit_leaves_nothing_staged(kind: str, tmp_path: Path) -> None:
    """Review p1-r2: the epic root does not exist at the base yet and the commit itself
    fails (signing is forced on with a signer that always fails). No file is left staged or on
    disk in the shared worktree."""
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


# --- beside other sessions' unpublished work (spec 2026-12-batch-epic-write-isolation) --------


def _changed(fixture: Placed, commit: str) -> list[str]:
    return git(fixture.remote, "show", "--name-only", "--format=", commit).split()


def _decline(fixture: Placed) -> None:
    hook = fixture.remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'declined by policy' >&2\nexit 1\n")
    hook.chmod(0o755)


def _leftovers(fixture: Placed) -> list[str]:
    """The private checkouts still registered or on disk."""
    listed = git(_worktree(fixture), "worktree", "list", "--porcelain")
    here = [str(p) for p in scratch.scratch_root().glob(f"{SCRATCH_PREFIX}{os.getpid()}-*")]
    return [line for line in listed.splitlines() if SCRATCH_PREFIX in line] + here


@pytest.mark.parametrize("kind", KINDS)
def test_it_lands_one_commit_beside_unpublished_work_and_leaves_that_alone(
    kind: str, tmp_path: Path
) -> None:
    fixture = placed(kind, tmp_path)
    work = shared_work(fixture)
    before, tip = work.state(), fixture.tip()
    sha = commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert sha == fixture.tip()
    assert git(fixture.remote, "rev-list", f"{tip}..{fixture.branch}").split() == [sha]
    assert git(fixture.remote, "rev-parse", f"{sha}^").strip() == tip
    assert _changed(fixture, sha) == [fixture.rel(NOTE)]
    assert work.state() == before
    assert _leftovers(fixture) == []


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("why", ["build", "interrupt", "declined", "moved"])
def test_a_write_that_does_not_land_leaves_no_trace(why: str, kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    work = shared_work(fixture)
    other = second_clone(fixture, tmp_path)
    before = work.state()
    raised: type[BaseException] = KeyboardInterrupt if why == "interrupt" else EpicRootRefused
    if why == "declined":
        _decline(fixture)

    def build(epic_root: Path) -> list[Path]:
        written = _writer("half\n")(epic_root)
        if why == "build":
            raise EpicRootRefused(f"{written[0]} is refused; so is {epic_root}")
        if why == "interrupt":
            raise KeyboardInterrupt
        if why == "moved":
            push_from(other, fixture, {"notes/theirs.md": "x\n"})
        return written

    with pytest.raises(raised) as caught:
        commit_epic(fixture.root, build, "chore(epic): a note", retry=False)
    assert work.state() == before
    assert fixture.rel(NOTE) not in fixture.files()
    assert _leftovers(fixture) == []
    assert SCRATCH_PREFIX not in str(caught.value)
    if why == "build":
        assert str(caught.value) == f"{paths.EPIC_ROOT_DIR}/{NOTE} is refused; so is epics"


@pytest.mark.parametrize("kind", KINDS)
def test_an_unfinished_rebase_does_not_stop_it(kind: str, tmp_path: Path) -> None:
    """HEAD of the shared worktree is then on no branch, between the commits being moved."""
    fixture = placed(kind, tmp_path)
    here = paths.space_for(fixture.root).root / OTHERS / "evidence/a.md"
    commit_placement(fixture, {here: "published\n"})
    unpublished_commit(fixture, {here: "mine\n"})
    push_from(second_clone(fixture, tmp_path), fixture, {f"../{OTHERS}/evidence/a.md": "theirs\n"})
    wt = _worktree(fixture)
    git(wt, "fetch", "-q", "origin")
    with pytest.raises(subprocess.CalledProcessError):
        git(wt, "rebase", f"origin/{fixture.branch}")
    before = git(wt, "status", "--porcelain=v2", "--branch"), git(wt, "rev-parse", "HEAD")
    sha = commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert sha == fixture.tip()
    assert (git(wt, "status", "--porcelain=v2", "--branch"), git(wt, "rev-parse", "HEAD")) == before


def test_a_runs_unpublished_boundary_at_the_tip_does_not_stop_it(tmp_path: Path) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    paths.space_for(fixture.root)
    wt = _worktree(fixture)
    receipt = Receipt("key", "payload", "owner", "product", "tree", "destination")
    git(wt, "commit", "--allow-empty", "-qm", "chore(fr): result" + receipt.trailers())
    boundary = git(wt, "rev-parse", "HEAD")
    sha = commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert sha == fixture.tip()
    assert git(wt, "rev-parse", "HEAD") == boundary


@pytest.fixture
def busy() -> Iterator[Callable[[Path], None]]:
    """Another process that holds the shared worktree's lock until the test ends."""
    held: list[subprocess.Popen[str]] = []

    def hold(worktree: Path) -> None:
        git_dir = git(worktree, "rev-parse", "--absolute-git-dir").strip()
        code = (
            "import fcntl, sys\n"
            "f = open(sys.argv[1], 'a')\n"
            "fcntl.flock(f, fcntl.LOCK_EX)\n"
            "print('held', flush=True)\n"
            "sys.stdin.read()\n"
        )
        held.append(
            subprocess.Popen(
                [sys.executable, "-c", code, f"{git_dir}/{quiet.LOCK_NAME}"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
            )
        )
        assert held[-1].stdout is not None and held[-1].stdout.readline() == "held\n"

    yield hold
    for process in held:
        process.communicate("")


@pytest.mark.parametrize("kind", KINDS)
def test_a_busy_shared_worktree_is_neither_waited_for_nor_moved(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, busy: Callable[[Path], None]
) -> None:
    monkeypatch.setattr(quiet, "LOCK_WAIT_SECONDS", 0.2)
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)
    wt = _worktree(fixture)
    head = git(wt, "rev-parse", "HEAD")
    busy(wt)
    waits: list[bool] = []
    held = quiet.worktree_held

    def recorded(worktree: Path, *, wait: bool) -> AbstractContextManager[bool]:
        waits.append(wait)
        return held(worktree, wait=wait)

    monkeypatch.setattr(quiet, "worktree_held", recorded)
    assert commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert git(wt, "rev-parse", "HEAD") == head
    assert waits == [False], "tried once, for a run's step can hold it for a minute"


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("state", ["busy", "rebasing"])
def test_no_epic_command_needs_the_shared_worktree(
    state: str,
    kind: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    busy: Callable[[Path], None],
) -> None:
    """What the commands ask before and after the write needs neither its lock nor its branch."""
    monkeypatch.setattr(quiet, "LOCK_WAIT_SECONDS", 0.2)
    fixture = placed(kind, tmp_path)
    work = shared_work(fixture)
    wt = _worktree(fixture)
    if state == "busy":
        busy(wt)
    else:
        git(wt, "checkout", "-q", "--detach")
        git_dir = git(wt, "rev-parse", "--absolute-git-dir").strip()
        (Path(git_dir) / "rebase-merge").mkdir()
    before = work.state()
    monkeypatch.chdir(fixture.root)
    for argv in (
        ("epic", "create", "demo"),
        ("journal", "add", "--scope", "epic", "--slug", "demo", "--kind", "discovery",
         "--id", "a1", "--title", "a finding", "--body", "b"),
        ("journal", "render", "--scope", "epic", "--slug", "demo"),
        ("epic", "edit", "demo"),
        ("epic", "save", "demo"),
        ("epic", "check", "demo", "--offline"),
        ("migrate", "artifacts", "--yes"),
    ):  # fmt: skip
        stealth.reset_caches()  # as a process of its own
        result = CliRunner().invoke(
            app, list(argv), env={**os.environ, "FR_REPO_ROOT": str(fixture.root)}
        )
        # under stealth the feature's own part of a migration needs the clone synced
        feature_too = argv[0] == "migrate" and kind == paths.STEALTH
        assert result.exit_code == (2 if feature_too else 0), (argv, result.output)
        if feature_too:
            assert "epic root" not in result.output, "the epic root's part is not refused"
        if "render" in argv:
            assert "a finding" in result.output
    assert "a finding" in fixture.show(fixture.rel("demo/journal.md"))
    assert work.state() == before


@pytest.mark.parametrize("kind", KINDS)
def test_unpublished_work_on_another_epic_does_not_stop_it(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    epics = paths.epic_write_root(fixture.root)
    head = unpublished_commit(fixture, {epics / "other/epic.md": "x\n"})
    (epics / "third").mkdir()
    (epics / "third/epic.md").write_text("not committed\n")
    assert commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert git(_worktree(fixture), "rev-parse", "HEAD").strip() == head
    assert fixture.rel("other/epic.md") not in fixture.files()


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("how", ["commit", "changed", "staged", "new"])
def test_unpublished_work_on_the_same_epic_refuses_by_name(
    how: str, kind: str, tmp_path: Path
) -> None:
    fixture = placed(kind, tmp_path)
    commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    wt = _worktree(fixture)
    git(wt, "merge", "-q", "--ff-only", f"origin/{fixture.branch}")
    note = paths.epic_write_root(fixture.root) / NOTE
    named = f"epics/{NOTE}"
    if how == "commit":
        named = unpublished_commit(fixture, {note: "mine\n"})[:7]
    elif how == "new":
        note.with_name("b.md").write_text("mine\n")
        named = "epics/notes/b.md"
    else:
        note.write_text("mine\n")
        if how == "staged":
            git(wt, "add", str(note))
    before, tip = git(wt, "status", "--porcelain=v2", "--branch"), fixture.tip()
    with pytest.raises(EpicRootRefused, match="epic notes has an unpublished change") as caught:
        commit_epic(fixture.root, _writer("two\n"), "chore(epic): a note", retry=True)
    assert named in str(caught.value) and SCRATCH_PREFIX not in str(caught.value)
    assert "discard" not in str(caught.value), "it may be another session's"
    assert fixture.tip() == tip
    assert git(wt, "status", "--porcelain=v2", "--branch") == before


@pytest.mark.parametrize("kind", KINDS)
def test_with_nothing_unpublished_the_shared_worktree_moves_to_the_new_tip(
    kind: str, tmp_path: Path
) -> None:
    fixture = placed(kind, tmp_path)
    here = paths.space_for(fixture.root).root / OTHERS / "evidence/a.md"
    commit_placement(fixture, {here: "published\n"})
    here.write_text("changed, not committed\n")
    sha = commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    wt = _worktree(fixture)
    assert git(wt, "rev-parse", "HEAD").strip() == sha
    assert (paths.epic_write_root(fixture.root) / NOTE).read_text() == "one\n"
    assert here.read_text() == "changed, not committed\n"


@pytest.mark.parametrize("kind", KINDS)
def test_it_runs_no_hook_of_the_repository(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)
    common = git(_worktree(fixture), "rev-parse", "--path-format=absolute", "--git-common-dir")
    hooks = Path(common.strip()) / "hooks"
    hooks.mkdir(exist_ok=True)
    for name in ("post-checkout", "pre-commit", "commit-msg", "post-commit", "post-merge",
                 "post-index-change"):  # fmt: skip
        (hooks / name).write_text(f"#!/bin/sh\necho {name} >> {tmp_path}/hooks-ran\n")
        (hooks / name).chmod(0o755)
    commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert not (tmp_path / "hooks-ran").exists()


@pytest.mark.parametrize("kind", KINDS)
def test_a_checkout_a_killed_write_left_is_removed_by_the_next(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)
    dead = subprocess.Popen([sys.executable, "-c", ""])
    dead.wait()
    left = scratch.scratch_root() / f"{SCRATCH_PREFIX}{dead.pid}-left"
    git(_worktree(fixture), "worktree", "add", "-q", "--detach", str(left), "HEAD")
    commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert not left.exists() and _leftovers(fixture) == []


@pytest.mark.parametrize("kind", KINDS)
def test_a_link_for_the_epic_root_is_refused_by_its_name(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    other = second_clone(fixture, tmp_path)
    link = other / fixture.rel("x")
    link.parent.parent.mkdir(exist_ok=True)
    link.parent.symlink_to(tmp_path)
    git(other, "add", "-A")
    git(other, "commit", "-qm", "a link")
    git(other, "push", "-q", "origin", f"HEAD:{fixture.branch}")
    with pytest.raises(EpicRootRefused, match="is a link") as caught:
        commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert SCRATCH_PREFIX not in str(caught.value)
    assert not (tmp_path / "notes").exists()


@pytest.mark.parametrize("kind", KINDS)
def test_an_os_error_refuses_and_names_no_private_path(kind: str, tmp_path: Path) -> None:
    """Review p1-r6: a failed rename prints two paths. Lens l-errors-r4: a full disk ends a
    command with a refusal, not with a traceback."""
    fixture = placed(kind, tmp_path)

    def build(epic_root: Path) -> list[Path]:
        os.replace(epic_root / "no.md", epic_root / "yes.md")
        return []

    with pytest.raises(EpicRootRefused) as caught:
        commit_epic(fixture.root, build, "chore(epic): a note", retry=True)
    assert "'epics/no.md' -> 'epics/yes.md'; nothing was written" in str(caught.value)


@pytest.mark.parametrize("kind", KINDS)
def test_a_write_of_several_epics_is_refused_for_any_of_them(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    unpublished_commit(fixture, {paths.epic_write_root(fixture.root) / "zz/epic.md": "mine\n"})
    tip = fixture.tip()

    def build(epic_root: Path) -> list[Path]:
        written = [epic_root / slug / "epic.md" for slug in ("aa", "zz")]
        for path in written:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("migrated\n")
        return written

    with pytest.raises(EpicRootRefused, match="epic zz has an unpublished change"):
        commit_epic(fixture.root, build, "chore(epic): migrate", retry=False)
    assert fixture.tip() == tip


# --- what holds while others work at the same moment (review p1-r9) ----------------------------


@pytest.mark.parametrize("kind", KINDS)
def test_the_tracking_ref_is_never_set_back(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another session fetches a newer tip between this write's push and its own record of it."""
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)
    other, wt = second_clone(fixture, tmp_path), _worktree(fixture)
    push = gitseam.push_ref_cas

    def then_a_newer_tip(*args: Any, **kwargs: Any) -> bool:
        landed = push(*args, **kwargs)
        push_from(other, fixture, {"theirs/epic.md": "newer\n"})
        git(wt, "fetch", "-q", "origin")
        return landed

    monkeypatch.setattr(gitseam, "push_ref_cas", then_a_newer_tip)
    assert commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert git(wt, "rev-parse", f"refs/remotes/origin/{fixture.branch}").strip() == fixture.tip()


@pytest.mark.parametrize("kind", KINDS)
def test_the_shared_worktree_stays_while_a_publication_is_unconfirmed(
    kind: str, tmp_path: Path
) -> None:
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)
    wt = _worktree(fixture)
    head = git(wt, "rev-parse", "HEAD")
    publishing = marker(wt)
    publishing.parent.mkdir(parents=True, exist_ok=True)
    publishing.write_text(f"key {head.strip()}")
    assert commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert git(wt, "rev-parse", "HEAD") == head


@pytest.mark.parametrize("kind", KINDS)
def test_a_commit_of_the_same_epic_that_a_rebase_has_not_reached_refuses(
    kind: str, tmp_path: Path
) -> None:
    fixture = placed(kind, tmp_path)
    here = paths.space_for(fixture.root).root / OTHERS / "evidence/a.md"
    commit_placement(fixture, {here: "published\n"})
    unpublished_commit(fixture, {here: "mine\n"})
    waiting = unpublished_commit(fixture, {paths.epic_write_root(fixture.root) / NOTE: "mine\n"})
    push_from(second_clone(fixture, tmp_path), fixture, {f"../{OTHERS}/evidence/a.md": "theirs\n"})
    wt = _worktree(fixture)
    git(wt, "fetch", "-q", "origin")
    with pytest.raises(subprocess.CalledProcessError):
        git(wt, "rebase", f"origin/{fixture.branch}")
    with pytest.raises(EpicRootRefused, match=waiting[:7]):
        commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert fixture.rel(NOTE) not in fixture.files()


@pytest.mark.parametrize("kind", KINDS)
def test_a_change_that_another_command_was_only_moving_does_not_refuse(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It holds the lock while its files look changed, and is done when this write has it."""
    fixture = placed(kind, tmp_path)
    moving = paths.epic_write_root(fixture.root) / NOTE
    moving.parent.mkdir(parents=True)
    moving.write_text("half moved\n")
    held = quiet.worktree_held

    @contextmanager
    def once_it_is_done(worktree: Path, *, wait: bool) -> Iterator[bool]:
        with held(worktree, wait=wait) as got:
            if wait:
                moving.unlink()
            yield got

    monkeypatch.setattr(quiet, "worktree_held", once_it_is_done)
    assert commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)


@pytest.mark.parametrize("kind", KINDS)
def test_a_tip_in_the_old_layout_is_refused(kind: str, tmp_path: Path) -> None:
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)
    other = second_clone(fixture, tmp_path)
    tip = push_from(other, fixture, {"../features/feat__old/OWNER": "feat/old\n"})
    with pytest.raises(EpicRootRefused, match="old layout"):
        commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert fixture.tip() == tip


@pytest.mark.parametrize("broken", ["mkdtemp", "gettempdir"])
def test_no_usable_temporary_directory_is_a_refusal(
    broken: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens l-errors-r4: with what to do about it, and no traceback."""
    fixture = placed(paths.QUIET, tmp_path)
    paths.space_for(fixture.root)
    monkeypatch.chdir(fixture.root)

    def unusable(*_args: object, **_kwargs: object) -> str:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(scratch.tempfile, broken, unusable)
    for argv in (("epic", "create", "demo"), ("epic", "close", "demo", "--offline")):
        result = CliRunner().invoke(
            app, list(argv), env={**os.environ, "FR_REPO_ROOT": str(fixture.root)}
        )
        assert result.exit_code == 2, (argv, result.exception)
        assert "No space left on device" in result.output and "TMPDIR" in result.output


# --- a move forward that something cuts (lens l-errors-r2) --------------------------------------


def _with_a_filter(fixture: Placed, tmp_path: Path, script: str) -> None:
    """The remote holds a file that the shared worktree does not, and that git writes there
    through *script* (`$git` is the git that runs it). Other checkouts get it as it is."""
    paths.space_for(fixture.root)
    wt = _worktree(fixture)
    code = tmp_path / "smudge.sh"
    code.write_text(
        "#!/bin/sh\n"
        f'if [ "$(pwd -P)" = "{wt.resolve()}" ]; then\n'
        "git=$PPID\n"
        'while ! ps -o comm= -p "$git" | grep -q git; do\n'
        "git=$(ps -o ppid= -p \"$git\" | tr -d ' '); done\n"
        f"{script}\nfi\nexec cat\n"
    )
    common = git(wt, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    (Path(common) / "info").mkdir(exist_ok=True)
    (Path(common) / "info/attributes").write_text("*.slow filter=slow\n")
    git(wt, "config", "filter.slow.smudge", f"sh {code}")
    push_from(
        second_clone(fixture, tmp_path), fixture, {"notes/a-first.md": "a\n", "notes/x.slow": "x\n"}
    )


@pytest.mark.parametrize("kind", KINDS)
def test_a_killed_move_forward_is_said_and_the_write_counts(
    kind: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture = placed(kind, tmp_path)
    theirs = paths.space_for(fixture.root).root / OTHERS / "evidence/a.md"
    commit_placement(fixture, {theirs: "published\n"})
    _with_a_filter(fixture, tmp_path, 'kill -9 "$git"')
    theirs.write_text("a session is writing this\n")
    theirs.with_name("new.md").write_text("and this\n")
    sha = commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert sha == fixture.tip()
    said = capsys.readouterr().err
    wt = _worktree(fixture)
    assert sha is not None and sha[:12] in said and "landed" in said
    assert str(wt) in said and "was not moved" in said
    lock = Path(git(wt, "rev-parse", "--absolute-git-dir").strip()) / "index.lock"
    assert lock.exists() and str(lock) in said
    # what a session wrote cannot be told from what the move left, so no file is named
    assert f"git -C {wt} status" in said and "sk the sessions" in said and " put " not in said
    assert not any(name in said for name in ("a-first.md", "evidence/a.md", "new.md"))


def test_a_slow_move_forward_is_not_cut(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The limit that every other git call has would leave the worktree half moved."""
    import fr.git

    fixture = placed(paths.QUIET, tmp_path)
    _with_a_filter(fixture, tmp_path, "sleep 2")
    answer = fr.git.git_answer

    def limited(root: Path, *args: str, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return answer(root, *args, **({**kwargs, "timeout": 0.5} if "merge" in args else kwargs))

    monkeypatch.setattr(fr.git, "git_answer", limited)
    sha = commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    wt = _worktree(fixture)
    assert git(wt, "rev-parse", "HEAD").strip() == sha
    assert git(wt, "status", "--porcelain").strip() == ""


def test_ctrl_c_during_the_move_forward_waits_for_it_and_says_what_landed(tmp_path: Path) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    moving = tmp_path / "moving"
    _with_a_filter(fixture, tmp_path, f"touch {moving}; sleep 1")
    code = (
        "import signal, sys\nfrom pathlib import Path\nfrom fr.epic.root import commit_epic\n"
        # a test runner in the background of a shell ignores it, and so would this process
        "signal.signal(signal.SIGINT, signal.default_int_handler)\n"
        "def build(top):\n"
        "    p = top / 'notes/a.md'; p.parent.mkdir(parents=True, exist_ok=True)\n"
        "    p.write_text('one'); return [p]\n"
        "commit_epic(Path(sys.argv[1]), build, 'chore(epic): a note', retry=True)\n"
        "print('went on')\n"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", code, str(fixture.root)], cwd=fixture.root, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
    )  # fmt: skip
    while not moving.exists() and process.poll() is None:
        time.sleep(0.02)
    os.killpg(process.pid, signal.SIGINT)  # to all of its group, as a terminal sends it
    out, said = process.communicate(timeout=60)
    assert "KeyboardInterrupt" in said and "went on" not in out, said
    wt, tip = _worktree(fixture), fixture.tip()
    assert git(wt, "rev-parse", "HEAD").strip() == tip
    assert git(wt, "status", "--porcelain").strip() == ""
    assert "landed" in said and tip[:12] in said


@pytest.mark.parametrize("kind", KINDS)
def test_a_file_in_the_way_leaves_the_shared_worktree_as_it_is_without_a_word(
    kind: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture = placed(kind, tmp_path)
    there = paths.epic_write_root(fixture.root) / "other/epic.md"
    push_from(second_clone(fixture, tmp_path), fixture, {"other/epic.md": "theirs\n"})
    there.parent.mkdir(parents=True)
    there.write_text("begun here\n")
    wt = _worktree(fixture)
    head = git(wt, "rev-parse", "HEAD")
    assert commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert git(wt, "rev-parse", "HEAD") == head and there.read_text() == "begun here\n"
    assert "was not moved" not in capsys.readouterr().err


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("staged", [False, True], ids=["changed", "staged"])
def test_a_changed_file_that_the_new_tip_changes_too_is_left_alone(
    staged: bool, kind: str, tmp_path: Path
) -> None:
    """Lens l-tests-r1: for a person who has autostash on as well, whose merge would write
    conflict markers into another session's file."""
    fixture = placed(kind, tmp_path)
    here = paths.space_for(fixture.root).root / OTHERS / "evidence/a.md"
    commit_placement(fixture, {here: "published\n"})
    push_from(second_clone(fixture, tmp_path), fixture, {f"../{OTHERS}/evidence/a.md": "theirs\n"})
    wt = _worktree(fixture)
    git(wt, "config", "merge.autoStash", "true")
    here.write_text("mine\n")
    if staged:
        git(wt, "add", str(here))

    def state() -> list[str]:
        asked = (("status", "--porcelain"), ("diff", "--cached"), ("rev-parse", "HEAD"))
        return [here.read_text(), *(git(wt, *a) for a in asked), git(wt, "stash", "list")]

    before = state()
    assert commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert state() == before and before[-1] == ""


def test_a_repository_of_the_same_directory_name_is_not_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens l-tests-r2: both keep their placement worktree at one path below HOME."""
    fixtures = []
    for name in ("first", "second"):
        (tmp_path / name).mkdir()
        fixtures.append(placed(paths.QUIET, tmp_path / name))
    first, second = fixtures
    assert first.root.name == second.root.name
    paths.space_for(first.root)
    tips = [f.tip() for f in fixtures]
    monkeypatch.chdir(second.root)
    result = CliRunner().invoke(
        app, ["epic", "create", "demo"], env={**os.environ, "FR_REPO_ROOT": str(second.root)}
    )
    assert result.exit_code == 2, result.output
    assert "worktree of another repository" in " ".join(result.output.split())
    assert [f.tip() for f in fixtures] == tips


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("why", ["lock", "signature"])
def test_a_move_that_changed_nothing_gives_no_advice_about_a_file(
    why: str, kind: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Lens l-errors-r7: git stops before it looks at the files, and the one that differs is
    another session's, whose only copy a person would undo."""
    fixture = placed(kind, tmp_path)
    here = paths.space_for(fixture.root).root / OTHERS / "evidence/a.md"
    commit_placement(fixture, {here: "published\n"})
    push_from(second_clone(fixture, tmp_path), fixture, {f"../{OTHERS}/evidence/a.md": "theirs\n"})
    here.write_text("mine\n")
    wt = _worktree(fixture)
    lock = Path(git(wt, "rev-parse", "--absolute-git-dir").strip()) / "index.lock"
    if why == "lock":
        lock.write_text("")
    else:
        git(wt, "config", "merge.verifySignatures", "true")
    sha = commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    said = capsys.readouterr().err
    assert sha is not None and f"landed as {sha[:12]}" in said and "was not moved" in said
    assert ("index.lock" if why == "lock" else "signature") in said, "git's words"
    assert "put" not in said and "a.md" not in said and "no git runs in" not in said
    assert "sk the sessions" in said
    assert here.read_text() == "mine\n"


@pytest.mark.parametrize("kind", KINDS)
def test_a_private_checkout_that_cannot_be_made_is_not_named_by_its_path(
    kind: str, tmp_path: Path
) -> None:
    """Lens l-errors-r8: git fails while it writes the files, and the directory is gone."""
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)
    wt = _worktree(fixture)
    push_from(second_clone(fixture, tmp_path), fixture, {"notes/x.broken": "x\n"})
    git(wt, "fetch", "-q", "origin")
    common = git(wt, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    (Path(common) / "info").mkdir(exist_ok=True)
    (Path(common) / "info/attributes").write_text("*.broken filter=broken\n")
    git(wt, "config", "filter.broken.smudge", "false")
    git(wt, "config", "filter.broken.required", "true")
    with pytest.raises(EpicRootRefused, match="worktree add") as caught:
        commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert SCRATCH_PREFIX not in str(caught.value) and "x.broken" in str(caught.value)


# --- nothing after the push fails the write (lens l-errors-r10) ----------------------------------


LATIN = os.fsdecode(b"caf\xe9.txt")
"""A name that is not UTF-8. No macOS file system takes it, but the index does."""


def _stage(wt: Path, name: str) -> None:
    blob = git(wt, "rev-parse", "HEAD^{tree}").strip()  # any object: nothing reads it
    git(wt, "update-index", "--add", "--cacheinfo", f"160000,{blob},{name}")


@pytest.mark.parametrize("state", ["staged", "changed", "untracked"])
@pytest.mark.parametrize("kind", KINDS)
def test_a_name_that_is_not_utf8_there_does_not_fail_the_write(
    kind: str, state: str, tmp_path: Path
) -> None:
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)
    wt = _worktree(fixture)
    name = fixture.rel(f"theirs/{LATIN}")
    if state == "staged":
        _stage(wt, name)
    else:
        try:
            (wt / name).parent.mkdir(parents=True)
            (wt / name).write_text("theirs\n")
        except OSError:
            pytest.skip("this file system takes no such name")
        if state == "changed":
            git(wt, "add", "--", name)
            git(wt, "commit", "-q", "-m", "theirs")
            git(wt, "push", "-q", "origin", f"HEAD:refs/heads/{fixture.branch}")
            (wt / name).write_text("changed\n")
    sha = commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert sha == fixture.tip() == git(wt, "rev-parse", "HEAD").strip()


@pytest.mark.parametrize("kind", KINDS)
def test_a_name_that_is_not_utf8_in_the_same_epic_refuses_in_words_that_can_be_printed(
    kind: str, tmp_path: Path
) -> None:
    fixture = placed(kind, tmp_path)
    paths.space_for(fixture.root)
    before = fixture.tip()
    _stage(_worktree(fixture), fixture.rel(f"notes/{LATIN}"))
    with pytest.raises(EpicRootRefused) as caught:
        commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert r"caf\xe9.txt" in str(caught.value).encode().decode()
    assert fixture.tip() == before


def test_words_of_the_remote_that_are_not_utf8_do_not_fail_the_write(tmp_path: Path) -> None:
    fixture = placed(paths.QUIET, tmp_path)
    paths.space_for(fixture.root)
    url = Path(git(_worktree(fixture), "remote", "get-url", "origin").strip())
    hook = url / "hooks/post-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nprintf 'caf\\351\\n' >&2\n")
    hook.chmod(0o755)
    sha = commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert sha == fixture.tip()


@pytest.mark.parametrize("step", ["its own ref", "the shared worktree", "the cleanup"])
def test_a_step_that_fails_after_the_push_is_said_and_the_write_counts(
    step: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import fr.git
    from fr.git_policy import boundaries

    fixture = placed(paths.QUIET, tmp_path)
    paths.space_for(fixture.root)

    def fails(*_args: object, **_kwargs: object) -> Any:
        raise OSError(errno.EIO, "the disk is broken")

    if step == "its own ref":
        answer = fr.git.git_answer

        def slow(root: Path, *args: str, **kwargs: Any) -> subprocess.CompletedProcess[str]:
            if args[0] == "update-ref":
                raise fr.git.GitUnavailableError("the disk is broken")
            return answer(root, *args, **kwargs)

        monkeypatch.setattr(fr.git, "git_answer", slow)
    elif step == "the shared worktree":
        monkeypatch.setattr(boundaries, "marker", fails)
    else:
        monkeypatch.setattr(scratch, "_remove", fails)
    sha = commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    said = capsys.readouterr().err
    assert sha is not None and sha == fixture.tip()
    assert f"landed as {sha[:12]}" in said and "the disk is broken" in said
    assert "nothing was written" not in said
