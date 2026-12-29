"""Two epic writers at once, and a remote that moves under one (spec
2026-12-batch-epic-write-isolation R1, R6). Local writers are real processes; the other host is a
second clone. Another session's unpublished work is in the shared worktree throughout."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.artifacts import paths
from fr.cli import app
from fr.epic import root as epic_root
from fr.epic.model import EpicError
from fr.file_lock import FileLockUnconfirmed
from fr.journal.model import JournalEntry, appended_journal_text, parse_journal
from fr.triage import gitseam
from typer.testing import CliRunner

from tests.unit.epic_helpers import EPIC, decision
from tests.unit.epic_root_repos import (
    EPIC_REL,
    JOURNAL_REL,
    Placed,
    catch_up,
    placed,
    push_from,
    second_clone,
    shared_work,
)
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home

__all__ = ["stealth_home"]

KINDS = [paths.QUIET, paths.STEALTH]


def _seeded(kind: str, tmp_path: Path) -> tuple[Placed, Path]:
    """A fixture whose remote holds the epic `demo`, and another host's clone of it."""
    fixture = placed(kind, tmp_path)
    other = second_clone(fixture, tmp_path)
    journal = ""
    for entry in (decision("d1"), decision("d2")):
        journal = appended_journal_text(journal, "demo", entry)
    push_from(other, fixture, {EPIC_REL: EPIC, JOURNAL_REL: journal})
    catch_up(fixture)
    return fixture, other


def _add(fixture: Placed, eid: str) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, "-m", "fr", "journal", "add", "--scope", "epic", "--slug", "demo",
         "--kind", "discovery", "--id", eid, "--title", eid, "--body", f"body of {eid}"],
        cwd=fixture.root,
        env={**os.environ, "FR_REPO_ROOT": str(fixture.root)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )  # fmt: skip


def _ids(fixture: Placed) -> list[str]:
    return [e.id for e in parse_journal(fixture.show(fixture.rel(JOURNAL_REL)))]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("ids", [("a1", "a2"), ("same", "same")])
def test_two_local_writers_take_turns(ids: tuple[str, str], kind: str, tmp_path: Path) -> None:
    fixture, _ = _seeded(kind, tmp_path)
    work = shared_work(fixture)
    before = work.state()
    writers = [_add(fixture, eid) for eid in ids]
    said = [w.communicate(timeout=240)[0] for w in writers]
    codes = sorted(w.returncode for w in writers)
    if ids[0] == ids[1]:
        assert codes == [0, 2], said
        assert any("already exists" in text for text in said)
    else:
        assert codes == [0, 0], said
    assert sorted(_ids(fixture)) == sorted({"d1", "d2", *ids})
    after = work.state()
    assert after == before
    assert not any(epic_root.SCRATCH_PREFIX in text for text in said)


def _entry(eid: str) -> JournalEntry:
    return JournalEntry(
        kind="discovery", scope="epic", id=eid, created="2026-12-01T00:00:00+00:00",
        title=eid, body="b",
    )  # fmt: skip


def _append(fixture: Placed, eid: str, races: list[str], other: Path) -> None:
    """Append *eid* through the one writer; each of *races* is an entry that the other host
    pushes between a build and its push."""

    def build(root: Path) -> list[Path]:
        journal = root / JOURNAL_REL
        text = journal.read_text()
        journal.write_text(appended_journal_text(text, "demo", _entry(eid)))
        if races:
            theirs = appended_journal_text(text, "demo", _entry(races.pop(0)))
            push_from(other, fixture, {JOURNAL_REL: theirs})
        return [journal]

    epic_root.commit_epic(fixture.root, build, f"add {eid}", retry=True)


@pytest.mark.parametrize("kind", KINDS)
def test_a_remote_that_moves_once_is_built_on_again(kind: str, tmp_path: Path) -> None:
    fixture, other = _seeded(kind, tmp_path)
    work = shared_work(fixture)
    before = work.state()
    _append(fixture, "mine", ["theirs"], other)
    assert _ids(fixture) == ["d1", "d2", "theirs", "mine"]
    assert work.state() == before


@pytest.mark.parametrize("kind", KINDS)
def test_a_remote_that_moves_three_times_refuses(kind: str, tmp_path: Path) -> None:
    fixture, other = _seeded(kind, tmp_path)
    work = shared_work(fixture)
    before = work.state()
    with pytest.raises(epic_root.EpicRootRefused, match="3 attempts"):
        _append(fixture, "mine", ["t1", "t2", "t3"], other)
    assert _ids(fixture) == ["d1", "d2", "t1", "t2", "t3"]
    assert work.state() == before


@pytest.mark.parametrize("kind", KINDS)
def test_a_stale_save_refuses_and_keeps_the_copy(kind: str, tmp_path: Path) -> None:
    """The newer version is on the remote alone: the shared worktree cannot show it."""
    fixture, other = _seeded(kind, tmp_path)
    shared_work(fixture)
    copy = epic_root.edit(fixture.root, "demo")
    copy.write_text(EPIC.replace("The brief.", "Mine."))
    push_from(other, fixture, {EPIC_REL: EPIC.replace("The brief.", "Theirs.")})
    tip = fixture.tip()
    with pytest.raises(EpicError, match="changed on the tip"):
        epic_root.save(fixture.root, "demo")
    assert fixture.tip() == tip and "Mine." in copy.read_text()


@pytest.mark.parametrize("kind", KINDS)
def test_a_save_lands_when_only_the_shared_worktree_is_behind(kind: str, tmp_path: Path) -> None:
    fixture, other = _seeded(kind, tmp_path)
    work = shared_work(fixture)
    push_from(other, fixture, {EPIC_REL: EPIC.replace("The brief.", "Theirs.")})
    copy = epic_root.edit(fixture.root, "demo")
    copy.write_text(EPIC.replace("The brief.", "Theirs, then mine."))
    before = work.state()["head"]
    assert epic_root.save(fixture.root, "demo") == fixture.tip()
    assert "Theirs, then mine." in fixture.show(fixture.rel(EPIC_REL))
    assert not copy.exists() and work.state()["head"] == before


def test_a_second_writer_that_waited_too_long_says_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(paths.QUIET, tmp_path)
    monkeypatch.setattr(epic_root, "LOCK_WAIT_SECONDS", 0.2)

    def build(root: Path) -> list[Path]:
        with pytest.raises(epic_root.EpicRootRefused, match="another epic write is running"):
            epic_root.commit_epic(fixture.root, lambda _: [], "inner", retry=True)
        return []

    assert epic_root.commit_epic(fixture.root, build, "outer", retry=True) is None


def test_a_fetch_that_loses_the_tracking_ref_is_made_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every session fetches into one ref: git refuses the loser, and nobody else is at fault.
    The other holds the ref until this one has lost it once."""
    fixture, other = _seeded(paths.QUIET, tmp_path)
    h = epic_root.home(fixture.root)
    tip = push_from(other, fixture, {EPIC_REL: EPIC.replace("The brief.", "Theirs.")})
    git_dir = Path(git(h.worktree, "rev-parse", "--path-format=absolute", "--git-common-dir")[:-1])
    lock = git_dir / f"{h.tracking}.lock"
    lock.write_text("")
    lost: list[float] = []

    def released(seconds: float) -> None:
        lost.append(seconds)
        lock.unlink()

    monkeypatch.setattr(epic_root, "time", SimpleNamespace(sleep=released))
    assert epic_root.fetch(h) == tip
    assert len(lost) == 1


def test_a_lock_that_cannot_be_confirmed_is_not_called_another_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens l-errors-r6: nobody else is writing, so there is nothing to wait for."""
    fixture, _ = _seeded(paths.QUIET, tmp_path)
    monkeypatch.setattr(epic_root, "LOCK_WAIT_SECONDS", 0.2)

    def unconfirmed(path: Path) -> None:
        raise FileLockUnconfirmed("cannot confirm the lock: its probe failed (no python)")

    monkeypatch.setattr(epic_root, "exclusive_file_lock", unconfirmed)
    with pytest.raises(epic_root.EpicRootRefused, match="its probe failed") as caught:
        epic_root.commit_epic(fixture.root, lambda _: [], "never", retry=True)
    assert str(caught.value).startswith("cannot lock the epic root")
    assert "another epic write" not in str(caught.value)


@pytest.mark.parametrize("kind", KINDS)
def test_the_journal_commands_build_again_when_the_remote_moved(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens l-tests-r3: another host pushes just before each command's first push."""
    fixture, other = _seeded(kind, tmp_path)
    push, races = gitseam.push_ref_cas, ["one", "two"]
    due: list[str] = []

    def raced(*args: Any, **kwargs: Any) -> bool:
        if due:
            push_from(other, fixture, {f"{due.pop()}/epic.md": "theirs\n"})
        return push(*args, **kwargs)

    monkeypatch.setattr(gitseam, "push_ref_cas", raced)
    monkeypatch.chdir(fixture.root)
    for argv in (
        ("add", "--kind", "finding", "--id", "f1", "--title", "t", "--state", "open",
         "--review-scope", "in"),
        ("resolve", "--id", "f1", "--state", "fixed", "--note", "done"),
    ):  # fmt: skip
        slug = races.pop(0)
        due.append(slug)
        result = CliRunner().invoke(
            app,
            ["journal", argv[0], "--scope", "epic", "--slug", "demo", *argv[1:]],
            env={**os.environ, "FR_REPO_ROOT": str(fixture.root)},
        )
        assert result.exit_code == 0, (argv, result.output)
        assert not due and fixture.rel(f"{slug}/epic.md") in fixture.files()
    ids = _ids(fixture)
    assert ids[:3] == ["d1", "d2", "f1"] and len(ids) == 4
