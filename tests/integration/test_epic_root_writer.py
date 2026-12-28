"""`fr.epic.root.commit_epic`, the one writer of the epic root (specs 2026-12-09-epics-off-repo
R3 and 2026-12-batch-epic-write-isolation R1-R3, R5-R7, R11).

Real quiet and stealth fixtures: the placement branch lives in a LOCAL bare repo, a second
writer is a second clone of it, and an unwritable remote is a pre-receive hook that
declines. git is never mocked.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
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
    assert commit_epic(fixture.root, _writer("one\n"), "chore(epic): a note", retry=True)
    assert git(wt, "rev-parse", "HEAD") == head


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
def test_no_path_of_an_os_error_names_the_private_checkout(kind: str, tmp_path: Path) -> None:
    """Review p1-r6: a failed rename prints two."""
    fixture = placed(kind, tmp_path)

    def build(epic_root: Path) -> list[Path]:
        os.replace(epic_root / "no.md", epic_root / "yes.md")
        return []

    with pytest.raises(FileNotFoundError) as caught:
        commit_epic(fixture.root, build, "chore(epic): a note", retry=True)
    assert str(caught.value).endswith("'epics/no.md' -> 'epics/yes.md'")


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
