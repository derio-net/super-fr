"""An epic is read as last fetched while the shared worktree of the placement branch is behind
or holds unpublished work (spec 2026-12-batch-epic-write-isolation R8, R9). Real quiet and
stealth fixtures; git is never mocked."""

from __future__ import annotations

import errno
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from fr.acceptance.logical import resolve_logical_at
from fr.artifacts import paths
from fr.artifacts.layout import layout_for
from fr.cli import app
from fr.journal.model import appended_journal_text
from fr.placement import published_epics
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit.epic_helpers import EPIC, decision
from tests.unit.epic_root_repos import (
    EPIC_REL,
    JOURNAL_REL,
    OTHERS,
    Placed,
    catch_up,
    fetch_placement,
    placed,
    placement_worktree,
    push_from,
    second_clone,
    shared_work,
    unpublished_commit,
)
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home

__all__ = ["stealth_home"]

KINDS = [paths.QUIET, paths.STEALTH]
SPEC = "---\nfr_schema: 2\nepic: demo#S1\n---\n# Pending\n\n## Implementation Plans\n"


def _fr(fixture: Placed, monkeypatch: pytest.MonkeyPatch, *argv: str):
    monkeypatch.chdir(fixture.root)
    env = {**os.environ, "FR_REPO_ROOT": str(fixture.root)}
    return CliRunner().invoke(app, list(argv), env=env)


def _journal(slug: str, *ids: str) -> str:
    text = ""
    for eid in ids:
        text = appended_journal_text(text, slug, decision(eid))
    return text


def _behind(kind: str, tmp_path: Path) -> tuple[Placed, Path]:
    """The shared worktree holds the epic `demo` and another session's unpublished spec; the
    fetched branch holds a newer `demo`, with decision D3, and a new epic `side`."""
    fixture = placed(kind, tmp_path)
    other = second_clone(fixture, tmp_path)
    push_from(other, fixture, {EPIC_REL: EPIC, JOURNAL_REL: _journal("demo", "d1", "d2")})
    catch_up(fixture)
    shared_work(fixture)
    here = paths.space_for(fixture.root).root / OTHERS
    unpublished_commit(fixture, {here / "spec.md": SPEC}, "a spec nobody published")
    git(other, "pull", "-q", "--ff-only", "origin", fixture.branch)
    newer = EPIC.replace("| D2 | Two. | d2 |", "| D2 | Two. | d2 |\n| D3 | Three. | d3 |")
    push_from(
        other, fixture,
        {EPIC_REL: newer, JOURNAL_REL: _journal("demo", "d1", "d2", "d3"),
         "side/epic.md": EPIC.replace("Demo epic", "Side"),
         "side/journal.md": _journal("side", "d1", "d2")},
    )  # fmt: skip
    fetch_placement(fixture)
    return fixture, other


@pytest.mark.parametrize("kind", KINDS)
def test_every_reader_shows_the_fetched_epic(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _behind(kind, tmp_path)
    wt = placement_worktree(fixture)
    before = [git(wt, *a) for a in (("worktree", "list"), ("for-each-ref",), ("status", "-z"))]
    shown = _fr(fixture, monkeypatch, "journal", "render", "--scope", "epic", "--slug", "demo")
    assert shown.exit_code == 0 and "d3" in shown.output, shown.output
    checked = _fr(fixture, monkeypatch, "journal", "check", "--scope", "epic", "--slug", "side")
    assert checked.exit_code == 0, checked.output
    # D3 is backed by an entry of the fetched journal; the shared copy of neither has it
    for slug in ("demo", "side"):
        found = _fr(fixture, monkeypatch, "epic", "check", slug, "--offline")
        assert f"{slug} ok" in found.output, found.output
    every = _fr(fixture, monkeypatch, "epic", "check", "--offline")
    assert "demo, side ok" in every.output, every.output
    status = _fr(fixture, monkeypatch, "epic", "status", "demo", "--offline")
    assert "2026-12-others" in status.output, "a spec that is not published is still read"
    found = resolve_logical_at("epic:demo#D3", fixture.root)
    assert found is not None and "Three." in found.path.read_text()
    if kind == paths.QUIET:  # stealth has no index
        monkeypatch.setattr("fr._hosts.origin_slug", lambda _root: "org/demo")
        monkeypatch.setattr("fr._hosts.origin_hostname", lambda _root: "github.com")
        rendered = _fr(fixture, monkeypatch, "epic", "render", "demo")
        assert rendered.exit_code == 0 and "Three." in rendered.output, rendered.output
    after = [git(wt, *a) for a in (("worktree", "list"), ("for-each-ref",), ("status", "-z"))]
    assert after == before


@pytest.mark.parametrize("kind", KINDS)
def test_an_epic_with_an_unpublished_change_is_read_as_it_is_here(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _behind(kind, tmp_path)
    mine = paths.epic_write_root(fixture.root) / EPIC_REL
    for text in ("Begun here.", "Begun here, and changed again."):
        mine.write_text(EPIC.replace("The brief.", text))
        layout = layout_for(fixture.root, read_only=True)
        assert layout.path("epic", "demo").read_text() == mine.read_text()
        assert layout.path("epic", "side").is_file(), "the other epic is read as published"
    preview = _fr(fixture, monkeypatch, "epic", "close", "demo", "--offline")
    assert preview.exit_code == 2, preview.output
    assert "epic demo has an unpublished change" in preview.output
    assert "epics/demo/epic.md" in preview.output


@pytest.mark.parametrize("kind", KINDS)
def test_the_close_preview_is_judged_beside_unpublished_work(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _behind(kind, tmp_path)
    preview = _fr(fixture, monkeypatch, "epic", "close", "demo", "--offline")
    assert preview.exit_code == 2, preview.output
    assert "S1" in preview.output and "unpublished" not in preview.output


@pytest.mark.parametrize("kind", KINDS)
def test_the_layout_names_a_published_epic_as_the_branch_does(kind: str, tmp_path: Path) -> None:
    fixture, _ = _behind(kind, tmp_path)
    layout = layout_for(fixture.root, read_only=True)
    side = layout.path("epic", "side")
    assert layout.root == paths.space_for(fixture.root).root
    assert not side.is_relative_to(layout.root)
    assert layout.name_of(side) == layout.rel("epic", "side") == "epics/side/epic.md"
    assert layout.id_of(side) == ("epic", "side")
    assert layout.held("epic") == {"demo": layout.path("epic", "demo"), "side": side}
    assert layout.emitted("epics/side/epic.md") == side
    spec = layout.emitted(f"{OTHERS}/spec.md")
    assert layout.name_of(spec) == f"{OTHERS}/spec.md" and spec.read_text() == SPEC


@pytest.mark.parametrize("kind", KINDS)
def test_a_link_among_the_published_epics_is_refused_by_name(kind: str, tmp_path: Path) -> None:
    fixture, other = _behind(kind, tmp_path)
    (other / fixture.rel("linked")).symlink_to(tmp_path)
    git(other, "add", "-A")
    git(other, "commit", "-qm", "a link")
    git(other, "push", "-q", "origin", f"HEAD:{fixture.branch}")
    fetch_placement(fixture)
    layout = layout_for(fixture.root, read_only=True)
    with pytest.raises(SettingsError, match="linked is a link"):
        layout.path("epic", "linked")
    assert [layout.name_of(link) for link in layout.links()] == ["epics/linked"]


@pytest.mark.parametrize("kind", KINDS)
def test_a_worktree_at_the_fetched_commit_costs_no_git_process(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    push_from(second_clone(fixture, tmp_path), fixture, {EPIC_REL: EPIC})
    catch_up(fixture)
    wt = placement_worktree(fixture)
    root = paths.space_for(fixture.root).root
    ref = f"refs/remotes/origin/{fixture.branch}"
    published_epics.clear()  # as in a process of its own, which every command is
    asked: list[Any] = []
    real = subprocess.Popen

    class Recorded(real):  # type: ignore[type-arg, misc, valid-type]
        def __init__(self, args: Any, *rest: Any, **kwargs: Any) -> None:
            asked.append(args)
            super().__init__(args, *rest, **kwargs)

    with monkeypatch.context() as patched:
        patched.setattr(subprocess, "Popen", Recorded)
        assert published_epics.beside(wt, fixture.prefix, ref) is None
    assert asked == []
    assert layout_for(fixture.root, read_only=True).epic_root == root / paths.EPIC_ROOT_DIR


@pytest.mark.parametrize("kind", KINDS)
def test_one_state_is_copied_once_and_the_copy_goes_at_the_exit(kind: str, tmp_path: Path) -> None:
    fixture, _ = _behind(kind, tmp_path)
    first = layout_for(fixture.root, read_only=True).epic_root
    unrelated = paths.space_for(fixture.root).root / OTHERS / "untracked.md"
    unrelated.write_text("more\n")
    assert layout_for(fixture.root, read_only=True).epic_root == first
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    env = {**os.environ, "FR_REPO_ROOT": str(fixture.root), "TMPDIR": str(temporary)}
    done = subprocess.run(
        [sys.executable, "-m", "fr", "epic", "check", "side", "--offline"],
        cwd=fixture.root, env=env, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stdout + done.stderr
    assert not list(temporary.glob("fr-artifacts-*"))


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("leftover", ["docs/x.md", "closed.yaml", "committed"])
def test_a_leftover_of_the_old_layout_does_not_make_the_epics_old(
    leftover: str, kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r3: what else is read there goes through a conversion, the epics do not."""
    fixture, _ = _behind(kind, tmp_path)
    epics = paths.epic_write_root(fixture.root)
    if leftover == "committed":
        unpublished_commit(fixture, {epics / "closed.yaml": "[]\n"}, "old")
    else:
        (epics / leftover).parent.mkdir(exist_ok=True)
        (epics / leftover).write_text("[]\n")
    shown = _fr(fixture, monkeypatch, "journal", "render", "--scope", "epic", "--slug", "demo")
    assert shown.exit_code == 0 and "d3" in shown.output, shown.output
    checked = _fr(fixture, monkeypatch, "epic", "check", "--offline")
    assert "demo, side ok" in checked.output, checked.output
    status = _fr(fixture, monkeypatch, "epic", "status", "demo", "--offline")
    assert "2026-12-others" in status.output, "a spec that is not published is still read"


@pytest.mark.parametrize("kind", KINDS)
def test_a_file_that_cannot_be_copied_is_named_and_no_traceback(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens l-errors-r5. A pipe, for a root user can read a file of any mode."""
    fixture, _ = _behind(kind, tmp_path)
    here = paths.epic_write_root(fixture.root) / "demo"
    (here / "epic.md").write_text(EPIC.replace("The brief.", "Begun here."))
    os.mkfifo(here / "pipe")
    for argv in (
        ("epic", "check", "--offline"),
        ("epic", "status", "demo", "--offline"),
        ("journal", "render", "--scope", "epic", "--slug", "demo"),
    ):
        result = _fr(fixture, monkeypatch, *argv)
        assert not isinstance(result.exception, OSError), (argv, result.exception)
        assert result.exit_code == 2 and "epics/demo/pipe" in result.output, (argv, result.output)
        assert "fr-artifacts-" not in result.output, argv
        assert "remove" not in result.output, "the file may be all there is of a change"


def test_a_file_that_goes_while_it_is_copied_is_left_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _behind(paths.QUIET, tmp_path)
    here = paths.epic_write_root(fixture.root) / "demo"
    (here / "epic.md").write_text(EPIC.replace("The brief.", "Begun here."))
    going = here / "going.md"
    going.write_text("x\n")
    copytree = shutil.copytree

    def another_session_removes_it(src: Path, dst: Path, **kwargs: Any) -> Any:
        def copy(a: str, b: str) -> Any:
            going.unlink(missing_ok=True)
            return shutil.copy2(a, b)

        return copytree(src, dst, copy_function=copy, **kwargs)

    monkeypatch.setattr(shutil, "copytree", another_session_removes_it)
    epic = layout_for(fixture.root, read_only=True).path("epic", "demo")
    assert "Begun here." in epic.read_text() and not epic.with_name("going.md").exists()


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("broken", ["journal.md", "epic.md", "closed.yaml"])
def test_a_broken_epic_is_named_as_on_the_branch(
    broken: str, kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens l-tests-r6: the copy it was read from is gone when the command ends."""
    fixture, other = _behind(kind, tmp_path)
    argv = ("epic", "status", "side", "--offline")
    if broken == "closed.yaml":  # a published one is read from the ref, by another name
        mine = paths.epic_write_root(fixture.root) / "side" / broken
        mine.parent.mkdir()
        mine.write_text("epic: [not a list\n")
        (mine.parent / "epic.md").write_text(EPIC)
    else:
        there = other / fixture.rel(f"side/{broken}")
        if broken == "journal.md":
            argv = ("journal", "check", "--scope", "epic", "--slug", "side")
            there.write_text(there.read_text().replace(" created=", " made=", 1))
        else:
            there.write_bytes(b"\xff\xfe not text")
        git(other, "commit", "-qam", "broken")
        git(other, "push", "-q", "origin", f"HEAD:{fixture.branch}")
        fetch_placement(fixture)
    result = _fr(fixture, monkeypatch, *argv)
    said = " ".join(result.output.split())
    assert result.exit_code == 2, said
    assert f"epics/side/{broken}" in said and "fr-artifacts-" not in said, said


@pytest.mark.parametrize("where", ["this epic's copy", "the published ones"])
def test_a_full_temporary_directory_is_named_and_no_file_of_the_epic(
    where: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens l-errors-r9: nothing is wrong with the source, which may be all there is of it."""
    fixture, _ = _behind(paths.QUIET, tmp_path)
    mine = paths.epic_write_root(fixture.root) / EPIC_REL
    mine.write_text(EPIC.replace("The brief.", "Begun here."))
    copytree, write = shutil.copytree, Path.write_bytes

    def full(_src: Any, dst: Any) -> Any:
        raise OSError(errno.ENOSPC, "No space left on device", str(dst))

    def full_there(path: Path, data: bytes) -> int:
        return full(None, path) if "fr-artifacts-" in str(path) else write(path, data)

    if where == "this epic's copy":
        monkeypatch.setattr(
            shutil, "copytree", lambda a, b, **kw: copytree(a, b, copy_function=full, **kw)
        )
    else:
        monkeypatch.setattr(Path, "write_bytes", full_there)
    result = _fr(fixture, monkeypatch, "epic", "status", "demo", "--offline")
    said = " ".join(result.output.split())
    assert result.exit_code == 2, (said, result.exception)
    assert "No space left on device" in said and "TMPDIR" in said, said
    assert "cannot be read" not in said and "remove" not in said, said
