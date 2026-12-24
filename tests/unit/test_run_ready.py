"""Every live run's next ticket, where it can start and why not (spec
2026-12-batch-ready-tickets R1-R6, R9), read from the base clone."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.isolation.types import state_path
from fr.run.ready import listing
from fr.run.ready.judge import (
    AHEAD,
    BEHIND,
    NO_WORKSPACE,
    STEALTH,
    UNPUBLISHED,
    UNUSABLE,
)
from fr.run.ready.model import Answer, Listing, Row
from fr.run.ready.refresh import Refreshed

from tests.unit.settings_repo import feature_id_of, git
from tests.unit.shipped_env import defaults_root
from tests.unit.test_solo_publication import stealth_home, workspace
from tests.unit.test_solo_tickets import SHAPE

__all__ = ["stealth_home"]

AGENT_ONLY = """workflow: solo
schema: 2
unit: run
steps:
  - {id: edit, kind: agent, station: editor, skill: [read, correct]}
"""
GATE = SHAPE.replace(
    "  - {id: edit, kind: agent, station: editor, skill: [read, correct]}\n", ""
).replace("run: echo ok", "gate: operator, run: echo ok")
PREP = """workflow: solo
schema: 2
unit: run
steps:
  - {id: prep, kind: cli, station: engine, run: echo ok}
  - {id: edit, kind: agent, station: editor, skill: [read, correct]}
"""
CLI_ONLY = SHAPE.replace(
    "  - {id: edit, kind: agent, station: editor, skill: [read, correct]}\n", ""
)


class Forge:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    def merged_prs(self, branch: str, *, strict: bool = False) -> list:
        if self.fail:
            raise RuntimeError("HTTP 502")
        return []


def _env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    shipped = defaults_root(tmp_path / "shipped", "workflows")
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(shipped))


def _quiet(tmp_path: Path, monkeypatch, shape: str = SHAPE):
    wt, run = workspace(tmp_path, "quiet", shape=shape)
    _env(monkeypatch, tmp_path)
    return tmp_path / "work", wt, run, feature_id_of("book")


def _list(root: Path, forge: Forge | None = None, got: Refreshed | None = None) -> Listing:
    return listing(root, forge or Forge(), got)


def _row(found: Listing, run: str) -> Row:
    (row,) = [r for r in found.rows if r.run == run]
    return row


def _gone(work: Path, wt: Path, branch: str = "feat/book") -> None:
    """The workspace is no longer on this host."""
    git(work, "worktree", "remove", "--force", str(wt))
    state_path(work, branch).unlink()


def test_a_run_with_a_workspace_here_starts_here(tmp_path: Path, monkeypatch) -> None:
    work, wt, run, rid = _quiet(tmp_path, monkeypatch)
    row = _row(_list(work), rid)
    assert row.here == Answer(True) and row.unit["step"] == "edit"
    assert row.elsewhere == Answer(False, UNPUBLISHED)
    assert row.withheld == ("solo staffing",) and not row.offered
    assert run("push").exit_code == 0
    pushed = _row(_list(work), rid)
    assert pushed.here.ready and pushed.elsewhere == Answer(True)
    assert _list(wt) == _list(work)


def test_a_published_run_without_a_workspace_starts_elsewhere(tmp_path: Path, monkeypatch) -> None:
    work, wt, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    _gone(work, wt)
    row = _row(_list(work), rid)
    assert row.here == Answer(False, NO_WORKSPACE) and row.elsewhere.ready


def test_a_run_neither_pushed_nor_here_is_still_listed(tmp_path: Path, monkeypatch) -> None:
    work, wt, _, rid = _quiet(tmp_path, monkeypatch)
    _gone(work, wt)
    row = _row(_list(work), rid)
    assert not row.here.ready and not row.elsewhere.ready
    assert row.here.reason == f"not published, {NO_WORKSPACE}" and row.unit["step"] == "edit"


def test_a_waiting_unit_starts_nowhere_and_says_on_what(tmp_path: Path, monkeypatch) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch, GATE)
    assert run("run", "advance", "$run").exit_code == 0
    assert run("push").exit_code == 0
    gate = _row(_list(work), rid)
    assert gate.here.reason == gate.elsewhere.reason == "it waits for an operator's answer: publish"


def test_a_held_unit_waits_for_its_return(tmp_path: Path, monkeypatch) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("run", "advance", "$run").exit_code == 0
    assert run("push").exit_code == 0
    row = _row(_list(work), rid)
    assert (
        row.here.reason == row.elsewhere.reason == "a session holds it until it returns: step/edit"
    )


def test_a_cli_unit_after_its_prerequisite_starts_here(tmp_path: Path, monkeypatch) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch, PREP)
    assert run("run", "advance", "$run").exit_code == 0
    row = _row(_list(work), rid)
    assert row.unit["step"] == "edit" and row.here.reason.startswith("a session holds it")


def test_newer_published_state_is_shown_and_this_host_is_behind(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.placement.quiet import worktree_path

    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    author = tmp_path / "author"
    git(tmp_path, "clone", "-q", "-b", "fr", str(tmp_path / "origin.git"), str(author))
    own = next(author.rglob("feature.yaml")).parent
    (own / "notes.md").write_text("published from another clone\n")
    git(author, "add", "-A")
    git(author, "commit", "-qm", "elsewhere")
    git(author, "push", "-q", "origin", "fr")
    git(work, "fetch", "-q", "origin")
    behind = _row(_list(work), rid)
    assert behind.here == Answer(False, BEHIND) and behind.elsewhere.ready
    assert behind.unit["placement_commit"] == git(work, "rev-parse", "origin/fr").strip()
    local = worktree_path(work)
    git(local, "pull", "-q", "--ff-only", "origin", "fr")
    (next(local.rglob("notes.md"))).write_text("and changed here\n")
    ahead = _row(_list(work), rid)
    assert ahead.here.ready and ahead.elsewhere == Answer(False, AHEAD)


def test_a_delivered_run_is_named_apart_and_a_merged_one_not_at_all(
    tmp_path: Path, monkeypatch
) -> None:
    work, wt, run, rid = _quiet(tmp_path, monkeypatch, CLI_ONLY)
    assert run("run", "advance", "$run").exit_code == 0
    assert run("push").exit_code == 0
    found = _list(work)
    assert not found.rows and [r.run for r in found.delivered] == [rid]
    git(wt, "commit", "-q", "--allow-empty", "-m", "feat(book): code")
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    git(work, "merge", "-q", "--no-ff", "-m", "Merge feat/book", "origin/feat/book")
    git(work, "push", "-q", "origin", "main")
    git(work, "fetch", "-q", "origin")
    assert _list(work) == Listing((), (), ())


def test_a_stealth_run_starts_only_here(tmp_path: Path, monkeypatch) -> None:
    wt, run = workspace(tmp_path, "stealth", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    row = _row(_list(tmp_path / "work"), feature_id_of("book"))
    assert row.placement == "stealth" and row.here.ready
    assert row.elsewhere == Answer(False, STEALTH)
    assert _list(wt) == _list(tmp_path / "work")


def test_withheld_reasons_are_all_named_and_each_run_is_a_row(tmp_path: Path, monkeypatch) -> None:
    from tests.unit.test_run_cli import _write_shape
    from tests.unit.test_solo_stops import CLI

    _, run = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    shipped = tmp_path / "shipped"
    _write_shape(
        shipped, "old", "workflow: old\nschema: 1\nunit: run\nsteps:\n  - {id: edit, kind: agent}\n"
    )
    _write_shape(shipped, "cli", CLI.replace("workflow: solo", "workflow: cli"))
    assert run("run", "start", "old", "--branch", "feat/book", "--run-id", "old").exit_code == 0
    started = ["run", "start", "cli", "--branch", "feat/book", "--run-id", "cli"]
    assert run(*started, "--stop-after", "edit/one").exit_code == 0
    assert run("run", "advance", "cli").exit_code == 0
    found = _list(tmp_path / "work")
    assert {r.run: r.withheld for r in found.rows} == {
        "book": ("solo staffing",),
        "cli": ("paused", "solo staffing"),
        "old": ("schema-1 workflow", "solo staffing"),
    }
    assert _row(found, "cli").here.reason.startswith("it is paused")


def test_unreadable_runs_are_named_and_the_others_kept(tmp_path: Path, monkeypatch) -> None:
    from fr.placement.quiet import worktree_path

    work, wt, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    cursor = next(worktree_path(work).rglob("run.yaml"))
    text = cursor.read_text()
    cursor.write_text(text.replace("schema_version: ", "schema_version: 9", 1))
    found = _list(work)
    assert [u.run for u in found.unreadable] == ["workspace feat/book"]
    assert f"{rid}: " in found.unreadable[0].reason and "newer fr" in found.unreadable[0].reason
    row = _row(found, rid)  # as published: this host's copy differs, so no other may start it
    assert "newer fr" in row.here.reason and row.elsewhere == Answer(False, AHEAD)
    cursor.write_text("steps: [\n")
    assert [u.run for u in _list(work).unreadable] == ["workspace feat/book"]
    cursor.write_text(text.replace("workflow: solo@2", "workflow: gone@2"))
    unknown = _list(work)
    assert "gone" in unknown.unreadable[0].reason and "gone" in _row(unknown, rid).here.reason
    assert _row(unknown, rid).unit["workflow"] == "solo@2"
    cursor.write_text(text)
    failed = _list(work, Forge(fail=True))
    assert [u.run for u in failed.unreadable] == [rid] and failed.unreadable[0].transient
    assert failed.transient and not _list(work).transient
    record = state_path(work, "feat/book")
    good = record.read_text()
    record.write_text(good.replace('"branch"', '"branch": 7, "was"', 1))
    named = _list(work)
    assert [u.run for u in named.unreadable] == ["workspace record feat__book.json"]
    record.write_text(good)
    git(work, "worktree", "remove", "--force", str(wt))
    gone = _list(work)
    assert [u.reason for u in gone.unreadable] == ["its directory is gone"]
    assert _row(gone, rid).here == Answer(False, f"{UNUSABLE}: its directory is gone")
    assert _row(gone, rid).elsewhere.ready


def test_an_unreadable_placement_branch_refuses_the_whole_listing(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.settings import SettingsError

    work, *_ = _quiet(tmp_path, monkeypatch)
    git(work, "update-ref", "-d", "refs/remotes/origin/fr")
    with pytest.raises(SettingsError):
        _list(work)


def test_under_repo_a_copy_of_a_cursor_on_another_branch_is_ignored(
    tmp_path: Path, monkeypatch
) -> None:
    wt, run = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    git(work, "push", "-q", "origin", "origin/feat/book:refs/heads/feat/copy")
    git(work, "fetch", "-q", "origin")
    found = _list(work)
    assert [r.run for r in found.rows] == ["book"] and not found.unreadable
    assert found.rows[0].here.ready and found.rows[0].elsewhere.ready


def test_a_workspace_acting_for_a_gate_stage_is_no_runs(tmp_path: Path, monkeypatch) -> None:
    import json

    work, _, _, rid = _quiet(tmp_path, monkeypatch)
    record = state_path(work, "feat/book")
    record.write_text(json.dumps({**json.loads(record.read_text()), "acts_for": "feat/other"}))
    assert _row(_list(work), rid).here.reason == f"not published, {NO_WORKSPACE}"


def test_under_repo_a_misnamed_or_orphaned_cursor_is_named(tmp_path: Path, monkeypatch) -> None:
    from fr.artifacts.layout import repo_rel

    wt, run = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    git(work, "push", "-q", "origin", "origin/feat/book:refs/heads/feat/copy")
    git(work, "push", "-q", "origin", "--delete", "feat/book")
    _gone(work, wt)
    git(work, "fetch", "-q", "--prune", "origin")
    (orphan,) = _list(work).unreadable
    assert orphan.run == "book" and "feat/book, which does not exist" in orphan.reason
    copy = tmp_path / "copy"
    git(tmp_path, "clone", "-q", "-b", "feat/copy", str(tmp_path / "origin.git"), str(copy))
    cursor = copy / repo_rel("run", "book")
    cursor.write_text(cursor.read_text().replace("run: book", "run: other"))
    git(copy, "commit", "-qam", "misnamed")
    git(copy, "push", "-q", "origin", "HEAD:feat/book")
    git(work, "fetch", "-q", "origin")
    named = {u.run: u.reason for u in _list(work).unreadable}
    assert "its cursor names the run 'other'" in named["book"]
