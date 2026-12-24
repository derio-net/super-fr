"""The listing where hosts, branches and remotes disagree (spec 2026-12-batch-ready-tickets
R3-R6, R8, R9): what is behind, stacked, copied, landed, unreadable or not answering."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts import paths
from fr.artifacts.layout import repo_rel
from fr.git import GitUnavailableError
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.types import state_path
from fr.placement.quiet import worktree_path
from fr.run.model import dump_run_state, parse_run_state
from fr.run.ready.judge import (
    AHEAD,
    BEHIND,
    DIVERGED,
    NO_PRODUCT,
    NO_WORKSPACE,
    STEALTH,
    UNPUBLISHED,
    UNUSABLE,
)
from fr.run.ready.model import Answer, Listing, Unreadable
from fr.run.ready.refresh import refresh
from fr.settings import SettingsError

from tests.unit.settings_repo import feature_id_of, git, make_repo, plant
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch
from tests.unit.test_run_cli import _invoke, _repo, _walk_grouped_with_plan, _write_shape
from tests.unit.test_run_ready import (
    AGENT_ONLY,
    CLI_ONLY,
    Forge,
    _env,
    _gone,
    _list,
    _quiet,
    _row,
)
from tests.unit.test_solo_publication import stealth_home, workspace
from tests.unit.test_solo_tickets import SHAPE
from tests.unit.test_ticket_source import GROUPED

__all__ = ["stealth_home"]


def _elsewhere(tmp_path: Path, bare: str, branch: str, change: Callable[[Path], None]) -> None:
    """Another host commits *change* on *branch* of the repository *bare* and pushes it."""
    clone = tmp_path / f"elsewhere-{len(list(tmp_path.glob('elsewhere-*')))}"
    git(tmp_path, "clone", "-q", "-b", branch, str(tmp_path / bare), str(clone))
    change(clone)
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "--allow-empty", "-m", "elsewhere")
    git(clone, "push", "-q", "origin", f"HEAD:{branch}")


def _cursor(change: Callable[[str], str]) -> Callable[[Path], None]:
    def edit(clone: Path) -> None:
        (path,) = clone.rglob("run.yaml")
        path.write_text(change(path.read_text()))

    return edit


def _paused(text: str) -> str:
    return dump_run_state(parse_run_state(text).model_copy(update={"paused": True}))


def _note(clone: Path) -> None:
    (next(clone.rglob("feature.yaml")).parent / "notes.md").write_text("elsewhere\n")


def _plant_zed(clone: Path) -> None:
    plant(clone, "zed", "feat/zed")


def _merge(work: Path, branch: str) -> None:
    git(work, "fetch", "-q", "origin")
    git(work, "merge", "-q", "--no-ff", "-m", f"Merge {branch}", f"origin/{branch}")
    git(work, "push", "-q", "origin", "main")
    git(work, "fetch", "-q", "origin")


# --- which side is newer ---------------------------------------------------------------------


def test_a_stealth_host_behind_its_code_or_its_tracking_branch_does_not_start(
    tmp_path: Path, monkeypatch
) -> None:
    wt, _ = workspace(tmp_path, "stealth", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    git(wt, "push", "-q", "origin", "HEAD:feat/book")
    assert _row(_list(work, got=refresh(work)), feature_id_of("book")).here.ready
    _elsewhere(tmp_path, "origin.git", "feat/book", lambda _: None)
    code = _row(_list(work, got=refresh(work)), feature_id_of("book"))
    assert code.here == Answer(False, BEHIND) and code.elsewhere == Answer(False, STEALTH)
    git(wt, "fetch", "-q", "origin")
    git(wt, "merge", "-q", "--ff-only", "origin/feat/book")
    assert _row(_list(work), feature_id_of("book")).here.ready
    _elsewhere(tmp_path, "track.git", "main", _cursor(
        lambda text: dump_run_state(parse_run_state(text).model_copy(update={"paused": True}))
    ))  # fmt: skip
    state = _row(_list(work, got=refresh(work)), feature_id_of("book"))
    assert state.here == Answer(False, BEHIND) and state.withheld == ("paused", "solo staffing")


def test_both_sides_moved_starts_nowhere(tmp_path: Path, monkeypatch) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    _elsewhere(tmp_path, "origin.git", "fr", _note)
    git(work, "fetch", "-q", "origin")
    (next(worktree_path(work).rglob("feature.yaml")).parent / "mine.md").write_text("here\n")
    row = _row(_list(work), rid)
    assert row.here == row.elsewhere == Answer(False, DIVERGED)


def test_an_unpublished_run_whose_published_feature_moved_does_not_start_here(
    tmp_path: Path, monkeypatch
) -> None:
    """As `fr run start` leaves it: the claim is pushed, the cursor's commit is not."""
    work, _, _, rid = _quiet(tmp_path, monkeypatch)
    assert _row(_list(work), rid).here.ready
    _elsewhere(tmp_path, "origin.git", "fr", _note)
    git(work, "fetch", "-q", "origin")
    row = _row(_list(work), rid)
    assert row.here == Answer(False, DIVERGED) and row.elsewhere == Answer(False, UNPUBLISHED)
    assert row.unit["step"] == "edit"


def test_a_product_branch_that_was_never_pushed_is_no_newer_state(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, _, rid = _quiet(tmp_path, monkeypatch)
    git(worktree_path(work), "push", "-q", "origin", "HEAD:fr")
    git(work, "fetch", "-q", "origin")
    row = _row(_list(work), rid)
    assert row.here.ready and row.elsewhere == Answer(False, NO_PRODUCT)


def test_unpushed_commits_of_a_workspace_that_is_gone_are_newer_state(
    tmp_path: Path, monkeypatch
) -> None:
    work, wt, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(wt, "commit", "-q", "--allow-empty", "-m", "feat(book): not pushed")
    git(work, "worktree", "remove", "--force", str(wt))
    row = _row(_list(work), rid)
    assert not row.here.ready and row.elsewhere == Answer(False, AHEAD)


def test_unpushed_commits_of_a_branch_with_no_workspace_or_record_are_newer_state(
    tmp_path: Path, monkeypatch
) -> None:
    work, wt, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(work, "worktree", "remove", "--force", str(wt))
    state_path(work, "feat/book").unlink()
    git(work, "fetch", "-q", "origin")
    assert _row(_list(work), rid).elsewhere.ready
    tree = git(work, "rev-parse", "origin/feat/book^{tree}").strip()
    ahead = git(work, "commit-tree", tree, "-p", "origin/feat/book", "-m", "feat: not pushed")
    git(work, "update-ref", "refs/heads/feat/book", ahead.strip())
    row = _row(_list(work), rid)
    assert row.here == Answer(False, NO_WORKSPACE) and row.elsewhere == Answer(False, AHEAD)


def test_the_row_of_a_host_behind_is_the_published_state_throughout(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    _elsewhere(tmp_path, "origin.git", "fr", _cursor(
        lambda text: dump_run_state(parse_run_state(text).model_copy(update={"paused": True}))
    ))  # fmt: skip
    git(work, "fetch", "-q", "origin")
    row = _row(_list(work), rid)
    assert row.withheld == ("paused", "solo staffing")
    assert row.elsewhere.reason == "it is paused until it is continued: paused"


@pytest.mark.parametrize("placement", ["quiet", "repo"])
def test_a_run_whose_branch_the_origin_dropped_cannot_start_elsewhere(
    tmp_path: Path, monkeypatch, placement: str
) -> None:
    wt, run = workspace(tmp_path, placement, shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    rid = "book" if placement == "repo" else feature_id_of("book")
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    _gone(work, wt)
    git(tmp_path / "origin.git", "branch", "-q", "-D", "feat/book")
    row = _row(_list(work, got=refresh(work)), rid)
    assert row.elsewhere == Answer(False, NO_PRODUCT) and not row.here.ready


def test_a_newer_cursor_of_a_host_with_no_workspace_is_newer_state(
    tmp_path: Path, monkeypatch
) -> None:
    work, wt, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    _gone(work, wt)
    assert _row(_list(work), rid).elsewhere.ready
    _cursor(_paused)(worktree_path(work))
    assert _row(_list(work), rid).elsewhere == Answer(False, AHEAD)


def test_under_repo_a_workspace_behind_the_origins_branch_does_not_start(
    tmp_path: Path, monkeypatch
) -> None:
    wt, run = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    assert run("push").exit_code == 0
    _elsewhere(tmp_path, "origin.git", "feat/book", lambda _: None)
    code = _row(_list(work, got=refresh(work)), "book")
    assert code.here == Answer(False, BEHIND) and code.elsewhere.ready
    paused = _paused((wt / repo_rel("run", "book")).read_text())
    _commit_cursor(tmp_path, "feat/book", "book", paused)
    state = _row(_list(work, got=refresh(work)), "book")
    assert state.here == Answer(False, BEHIND) and state.withheld == ("paused", "solo staffing")


def test_another_features_push_leaves_a_runs_answers_alone(tmp_path: Path, monkeypatch) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    _elsewhere(tmp_path, "origin.git", "fr", _plant_zed)
    row = _row(_list(work, got=refresh(work)), rid)
    assert row.here.ready and row.elsewhere.ready


# --- whose run it is -------------------------------------------------------------------------


def test_a_workspace_stacked_on_a_branch_does_not_claim_its_run(
    tmp_path: Path, monkeypatch
) -> None:
    wt, run = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    stacked = HostWorktreeTarget(work).up(profile=None, branch="feat/zed", base="origin/feat/book")
    assert (Path(stacked.worktree) / repo_rel("run", "book")).is_file()
    both = _row(_list(work), "book")
    assert both.here.ready and both.elsewhere.ready
    _gone(work, wt)
    alone = _list(work)
    row = _row(alone, "book")
    assert row.here == Answer(False, NO_WORKSPACE) and row.elsewhere.ready
    assert not alone.unreadable


def _commit_cursor(tmp_path: Path, branch: str, run: str, text: str) -> None:
    def write(clone: Path) -> None:
        path = clone / repo_rel("run", run)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    _elsewhere(tmp_path, "origin.git", branch, write)


def test_an_unreadable_cursor_hides_no_other_and_one_the_default_holds_is_not_named(
    tmp_path: Path, monkeypatch
) -> None:
    wt, run = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    _commit_cursor(tmp_path, "main", "newer", "schema_version: 99\nrun: newer\nbranch: gone\n")
    git(wt, "fetch", "-q", "origin")
    git(wt, "merge", "-q", "--no-edit", "origin/main")
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    found = _list(work)
    assert _row(found, "book").here.ready and not found.unreadable
    (wt / repo_rel("run", "mine")).write_text("schema_version: 99\nrun: mine\nbranch: feat/book\n")
    named = _list(work)
    assert [u.run for u in named.unreadable] == ["mine"]
    assert "newer fr" in named.unreadable[0].reason and _row(named, "book").here.ready


@pytest.mark.parametrize("pushed", [True, False])
def test_under_repo_a_run_below_the_old_root_is_named(
    tmp_path: Path, monkeypatch, pushed: bool
) -> None:
    wt, _ = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    git(wt, "add", "-A")
    git(wt, "commit", "-q", "--allow-empty", "-m", "the run")
    git(wt, "mv", paths.ARTIFACT_ROOT, paths.OLD_ARTIFACT_ROOT)
    git(wt, "commit", "-qm", "as an older fr has it")
    if pushed:
        git(wt, "push", "-q", "origin", "HEAD:feat/book")
        _gone(work, wt)
    found = _list(work)
    assert not found.rows
    named = ["book"] if pushed else ["workspace feat/book", "book"]
    assert [u.run for u in found.unreadable] == named
    assert all("fr migrate artifacts --yes" in u.reason for u in found.unreadable)


def test_under_repo_an_uncommitted_fr_file_here_is_newer_state(tmp_path: Path, monkeypatch) -> None:
    wt, run = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    assert run("push").exit_code == 0
    assert _row(_list(tmp_path / "work"), "book").elsewhere.ready
    journal = wt / repo_rel("journal-specs", "x")
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.write_text("# Journal: x\n")
    assert _row(_list(tmp_path / "work"), "book").elsewhere == Answer(False, AHEAD)


def test_under_repo_a_run_renamed_here_and_not_pushed_is_its_workspaces(
    tmp_path: Path, monkeypatch
) -> None:
    wt, _ = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    git(wt, "add", "-A")
    git(wt, "commit", "-q", "--allow-empty", "-m", "the run")
    git(wt, "mv", paths.ARTIFACT_ROOT, paths.OLD_ARTIFACT_ROOT)
    git(wt, "commit", "-qm", "as an older fr has it")
    git(wt, "push", "-q", "origin", "HEAD:feat/book")
    git(wt, "mv", paths.OLD_ARTIFACT_ROOT, paths.ARTIFACT_ROOT)
    git(wt, "commit", "-qm", "migrated")
    found = _list(tmp_path / "work")
    row = _row(found, "book")
    assert not found.unreadable and row.here.ready and not row.elsewhere.ready


def test_two_live_runs_of_one_id_are_both_named_and_one_landing_frees_the_other(
    tmp_path: Path, monkeypatch
) -> None:
    wt, run = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    assert run("push").exit_code == 0
    cursor = (wt / repo_rel("run", "book")).read_text()
    git(work, "push", "-q", "origin", "main:refs/heads/feat/aaa")
    _commit_cursor(tmp_path, "feat/aaa", "book", cursor.replace("feat/book", "feat/aaa"))
    git(work, "fetch", "-q", "origin")
    clash = _list(work)
    assert not clash.rows and [u.run for u in clash.unreadable] == ["book", "book"]
    assert "feat/aaa" in clash.unreadable[0].reason and "feat/book" in clash.unreadable[0].reason
    _merge(work, "feat/book")
    left = _list(work)
    assert not left.unreadable and _row(left, "book").unit["branch"] == "feat/aaa"
    assert _row(left, "book").here == Answer(False, NO_WORKSPACE)


# --- landed, unclaimed, undecided ------------------------------------------------------------


def test_another_hosts_run_on_a_shared_tracking_branch_is_not_listed(
    tmp_path: Path, monkeypatch
) -> None:
    import shutil

    from fr.placement import stealth

    wt, _ = workspace(tmp_path, "stealth", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work, rid = tmp_path / "work", feature_id_of("book")
    marked = stealth.marker_tracking(wt)
    assert marked is not None
    text = next(stealth.worktree_path(wt, marked[0]).rglob("run.yaml")).read_text()

    def another(clone: Path) -> None:
        own = next(clone.rglob("feature.yaml")).parent
        zed = Path(shutil.copytree(own, own.parent / "zed"))
        claim = (zed / "feature.yaml").read_text()
        (zed / "feature.yaml").write_text(claim.replace("feat/book", "feat/zed"))
        (zed / "run.yaml").write_text(
            text.replace("feat/book", "feat/zed").replace(rid, feature_id_of("zed"))
        )

    _elsewhere(tmp_path, "track.git", "main", another)
    found = _list(work, got=refresh(work))
    assert [r.run for r in found.rows] == [rid] and not found.unreadable


def test_the_cursor_of_a_merged_feature_is_never_read(tmp_path: Path, monkeypatch) -> None:
    from fr.run.ready import host, published

    work, wt, run, rid = _quiet(tmp_path, monkeypatch)
    git(wt, "commit", "-q", "--allow-empty", "-m", "feat(book): code")
    assert run("push").exit_code == 0
    read: list[str] = []
    real = host.cursor

    def cursor(run_id: str, *a: Any) -> Any:
        read.append(run_id)
        return real(run_id, *a)

    monkeypatch.setattr(host, "cursor", cursor)
    monkeypatch.setattr(published, "cursor", cursor)
    _list(work)
    assert set(read) == {rid}
    _merge(work, "feat/book")
    read.clear()
    _list(work)
    _gone(work, wt)  # then only the `fr` checkout and the pushed branch hold it
    _list(work)
    assert not read
    _elsewhere(tmp_path, "origin.git", "fr", _cursor(lambda _: "steps: [\n"))
    git(work, "fetch", "-q", "origin")
    assert _list(work) == Listing((), (), ())
    next(worktree_path(work).rglob("run.yaml")).write_text("steps: [\n")
    assert _list(work) == Listing((), (), ())


def test_a_run_no_source_decides_keeps_its_station_and_what_withholds_it(
    tmp_path: Path, monkeypatch
) -> None:
    work, wt, _, rid = _quiet(tmp_path, monkeypatch, AGENT_ONLY)
    _gone(work, wt)
    row = _row(_list(work), rid)
    assert row.unit["station"] == "editor" and row.withheld == ("solo staffing",)


def test_a_finished_run_whose_code_was_never_pushed_is_delivered(
    tmp_path: Path, monkeypatch
) -> None:
    work, wt, run, rid = _quiet(tmp_path, monkeypatch, CLI_ONLY)
    assert run("run", "advance", "$run").exit_code == 0
    git(worktree_path(work), "push", "-q", "origin", "HEAD:fr")
    git(work, "fetch", "-q", "origin")
    _gone(work, wt)
    found = _list(work)
    assert not found.rows and [r.run for r in found.delivered] == [rid]


def test_a_stealth_run_whose_pushed_feature_has_no_claim_yet_is_kept(
    tmp_path: Path, monkeypatch
) -> None:
    workspace(tmp_path, "stealth", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"

    def unclaim(clone: Path) -> None:
        own = next(clone.rglob("feature.yaml"))
        own.write_text("fr_schema: 1\n")
        next(clone.rglob("run.yaml")).unlink()

    _elsewhere(tmp_path, "track.git", "main", unclaim)
    found = _list(work, got=refresh(work))
    row = _row(found, feature_id_of("book"))
    assert row.here == Answer(False, BEHIND) and row.elsewhere == Answer(False, STEALTH)
    assert row.unit["step"] == "edit" and not found.unreadable


# --- what this host cannot read is judged as published ----------------------------------------


@pytest.mark.parametrize(
    ("placement", "how"),
    [("quiet", "detached"), ("quiet", "switched"), ("quiet", "no checkout"),
     ("repo", "detached"), ("repo", "switched")],
)  # fmt: skip
def test_a_workspace_that_is_not_at_its_run_leaves_the_published_answer(
    tmp_path: Path, monkeypatch, placement: str, how: str
) -> None:
    wt, run = workspace(tmp_path, placement, shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    rid = "book" if placement == "repo" else feature_id_of("book")
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    if how == "detached":
        git(wt, "checkout", "-q", "--detach")
        git(wt, "commit", "-q", "--allow-empty", "-m", "halfway a rebase")
        said = "it has no branch checked out"
    elif how == "switched":
        git(wt, "checkout", "-q", "-b", "feat/other", "origin/main")
        said = "it has feat/other checked out"
    else:
        git(work, "worktree", "remove", "--force", str(worktree_path(work)))
        said = "this host has no checkout of its placement branch"
    found = _list(work)
    row = _row(found, rid)
    assert row.here == Answer(False, f"{UNUSABLE}: {said}") and row.elsewhere.ready
    assert found.unreadable == (Unreadable("workspace feat/book", said),)


@pytest.mark.parametrize("base", ["origin/main", "feat/book"])
def test_under_repo_an_unpublished_run_whose_workspace_moved_away_is_listed(
    tmp_path: Path, monkeypatch, base: str
) -> None:
    """Its cursor is read from the branch its record names, not from a copy in the workspace."""
    wt, _ = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    git(wt, "add", "-A")
    git(wt, "commit", "-q", "--allow-empty", "-m", "the run")
    git(wt, "checkout", "-q", "-b", "feat/other", base)
    if base == "feat/book":
        path = wt / repo_rel("run", "book")
        state = parse_run_state(path.read_text()).model_copy(update={"paused": True})
        path.write_text(dump_run_state(state))
    said = "it has feat/other checked out"
    found = _list(work)
    row = _row(found, "book")
    assert row.here == Answer(False, f"{UNUSABLE}: {said}")
    assert row.elsewhere == Answer(False, UNPUBLISHED)
    assert row.unit["step"] == "edit" and row.withheld == ("solo staffing",)
    assert found.unreadable == (Unreadable("workspace feat/book", said),)


@pytest.mark.parametrize("placement", ["repo", "quiet", "stealth"])
def test_a_workspace_of_no_run_that_has_another_branch_is_named(
    tmp_path: Path, monkeypatch, placement: str
) -> None:
    wt, _ = workspace(tmp_path, placement, shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    git(wt, "checkout", "-q", "-b", "feat/other", "origin/main")
    git(work, "branch", "-q", "-D", "feat/book")  # its branch is gone as well
    assert "workspace feat/book" in [u.run for u in _list(work).unreadable]


def _linked_run(work: Path, wt: Path) -> None:
    """The run directory of feat/a in this host's `fr` checkout is a link."""
    (directory,) = [p.parent for p in worktree_path(work).rglob("run.yaml") if p.parent.name == "a"]
    kept = directory.rename(wt.parent / "kept")
    directory.symlink_to(kept)


def test_a_workspace_whose_runs_cannot_be_listed_hides_no_other(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    wt = _another(tmp_path, work, "a")
    git(work, "fetch", "-q", "origin")
    _linked_run(work, wt)
    found = _list(work)
    assert _row(found, rid).here.ready
    assert [u.run for u in found.unreadable] == ["workspace feat/a"]
    assert "is a link" in found.unreadable[0].reason
    assert str(tmp_path) not in found.unreadable[0].reason
    here = _row(found, feature_id_of("a")).here
    assert not here.ready and "is a link" in str(here.reason)


def test_under_repo_a_workspace_whose_runs_cannot_be_listed_hides_no_other(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.run.ready import published

    wt, run = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    assert run("push").exit_code == 0
    other = Path(HostWorktreeTarget(work).up(profile=None, branch="feat/a").worktree)
    started = ["run", "start", "solo", "--branch", "feat/a", "--run-id", "a"]
    assert _invoke(other, tmp_path / "shipped", started).exit_code == 0
    assert _invoke(other, tmp_path / "shipped", ["push"]).exit_code == 0
    git(work, "fetch", "-q", "origin")
    real = published.held_here

    def held(layout: Any, kind: str) -> Any:
        if layout.root == other:
            raise PermissionError(13, "Permission denied", str(other))
        return real(layout, kind)

    monkeypatch.setattr(published, "held_here", held)
    found = _list(work)
    assert _row(found, "book").here.ready and _row(found, "a").elsewhere.ready
    assert [u.run for u in found.unreadable] == ["workspace feat/a"]


def test_a_workflow_only_this_host_cannot_resolve_leaves_the_published_answer(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.run import tickets

    work, wt, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    real = tickets.projected

    def projected(source: Any, run_id: str) -> Any:
        if source.root == wt:
            raise SettingsError("no such workflow here")
        return real(source, run_id)

    monkeypatch.setattr(tickets, "projected", projected)
    found = _list(work)
    assert _row(found, rid).here == Answer(False, "no such workflow here")
    assert _row(found, rid).elsewhere.ready
    assert found.unreadable == (Unreadable("workspace feat/book", f"{rid}: no such workflow here"),)


def test_a_checkout_that_cannot_be_compared_promises_nothing_elsewhere(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.run.ready.model import Space

    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")

    def parted(*_a: Any) -> None:
        raise SettingsError("they share no history")

    monkeypatch.setattr(Space, "parted", parted)
    found = _list(work)
    assert _row(found, rid).here == _row(found, rid).elsewhere
    assert _row(found, rid).here == Answer(False, "they share no history")
    assert [u.run for u in found.unreadable] == ["workspace feat/book"]


# --- what cannot be read ---------------------------------------------------------------------


def test_a_cursor_with_a_date_no_calendar_has_is_one_unreadable_run(
    tmp_path: Path, monkeypatch
) -> None:
    wt, run = workspace(tmp_path, "repo", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    _commit_cursor(tmp_path, "main", "old", "run: old\nbranch: gone\nat: 2026-13-45\n")
    git(work, "fetch", "-q", "origin")
    (wt / repo_rel("run", "odd")).write_text("run: odd\nbranch: feat/book\nat: 2026-02-31\n")
    found = _list(work)
    assert _row(found, "book").here.ready and [u.run for u in found.unreadable] == ["odd"]


@pytest.mark.parametrize("text", [b"\xff\xfe", b"{}"])
def test_a_record_of_any_bytes_is_only_named(tmp_path: Path, monkeypatch, text: bytes) -> None:
    work, _, _, rid = _quiet(tmp_path, monkeypatch)
    state_path(work, "feat/other").write_bytes(text)
    found = _list(work, got=refresh(work))
    assert _row(found, rid).here.ready
    assert [u.run for u in found.unreadable] == ["workspace record feat__other.json"]


@pytest.mark.parametrize("gone", ["workspace", "clone"])
def test_a_stealth_workspace_or_clone_that_is_gone_is_no_silent_remote(
    tmp_path: Path, monkeypatch, gone: str
) -> None:
    """Nothing was asked of the tracking repo, so nothing says that it did not answer."""
    import shutil

    from fr.placement import stealth

    wt, _ = workspace(tmp_path, "stealth", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    marked = stealth.marker_tracking(wt)
    assert marked is not None
    shutil.rmtree(wt if gone == "workspace" else stealth.worktree_path(wt, marked[0]))
    got = refresh(work)
    assert not got.unfetched
    found = _list(work, got=got)
    assert [u.run for u in found.unreadable] == ["workspace feat/book"] and not found.transient


def test_a_missing_or_changed_input_names_the_run_and_moved_code_does_not(
    tmp_path: Path, monkeypatch
) -> None:
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "grouped", GROUPED.replace("station: developer", "station: reviewer"))
    _walk_grouped_with_plan(root, shipped)
    _env(monkeypatch, tmp_path)
    assert _row(_list(root), "r1").here.ready
    assert _invoke(root, shipped, ["run", "advance", "r1"]).exit_code == 0
    (root / "code.txt").write_text("moved\n")
    git(root, "add", "code.txt")
    git(root, "commit", "-qm", "code")
    row = _row(_list(root), "r1")
    assert row.here.reason is not None and row.here.reason.endswith("changed product code")
    plan = next((root / repo_rel("plan", "x")).parent.glob("*/_meta.yaml"))
    phase = next(p for p in plan.parent.iterdir() if p.name.startswith("01"))
    text = phase.read_text()
    phase.write_text(text + "\n")
    changed = _list(root)
    assert not changed.rows and "moved: plan" in changed.unreadable[0].reason
    phase.write_text(text)
    plan.unlink()
    missing = _list(root)
    assert not missing.rows and [u.run for u in missing.unreadable] == ["r1"]
    assert "plan" in missing.unreadable[0].reason and not missing.transient


def test_a_forge_that_cannot_be_asked_is_not_a_repo_without_one(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.placement import merged
    from fr.run.ready import listing

    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    assert _row(listing(work), rid).here.ready  # a local origin names no forge
    monkeypatch.setattr(merged, "forge_for", lambda _: (None, "not read (no login for the forge)"))
    found = listing(work)
    assert not found.rows and found.transient
    assert found.unreadable[0].run == rid and "no login for the forge" in found.unreadable[0].reason


def test_a_checkout_another_user_owns_is_not_a_repo_without_a_forge(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.run.ready import listing

    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(work, "remote", "set-url", "origin", "https://forge.example/acme/widgets.git")
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    found = listing(work)
    assert not found.rows and found.transient and found.unreadable[0].run == rid
    assert "forge" in found.unreadable[0].reason


def test_a_git_that_did_not_finish_is_named_beside_an_unusable_workspace(
    tmp_path: Path, monkeypatch
) -> None:
    """Else `RunSource` keeps a read that only a slow git made empty."""
    judge = import_module("fr.run.ready.judge")
    work, wt, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    _elsewhere(tmp_path, "origin.git", "feat/book", lambda _: None)
    git(wt, "checkout", "-q", "-b", "feat/other", "origin/main")
    got = refresh(work)
    real = judge.git_answer

    def hang(root: Path, *args: str, **kw: Any) -> Any:
        if args[0] == "rev-list":
            raise GitUnavailableError("`git rev-list` did not finish within 30s")
        return real(root, *args, **kw)

    with monkeypatch.context() as patch:
        patch.setattr(judge, "git_answer", hang)
        found = _list(work, got=got)
    assert found.transient and "did not finish" in str(_row(found, rid).elsewhere.reason)
    assert not _list(work, got=got).transient


def test_a_published_state_a_slow_git_hid_is_not_kept(tmp_path: Path, monkeypatch) -> None:
    judge = import_module("fr.run.ready.judge")
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")

    def broken(*_a: Any) -> None:
        raise SettingsError("no such workflow here")

    def hang(*_a: Any, **_k: Any) -> None:
        raise GitUnavailableError("`git ls-tree` did not finish within 30s")

    monkeypatch.setattr(judge, "_projected", broken)
    assert not _list(work).transient
    monkeypatch.setattr(judge, "_published", hang)
    found = _list(work)
    assert [u.run for u in found.unreadable] == [rid] and found.transient


def test_a_tracking_repo_that_does_not_answer_names_its_workspace(
    tmp_path: Path, monkeypatch
) -> None:
    workspace(tmp_path, "stealth", shape=SHAPE)
    _env(monkeypatch, tmp_path)
    work = tmp_path / "work"
    (tmp_path / "track.git").rename(tmp_path / "away.git")
    found = _list(work, got=refresh(work))
    assert not found.rows and found.transient
    assert [u.run for u in found.unreadable] == ["workspace feat/book"]
    assert "did not answer" in found.unreadable[0].reason


def test_a_workspace_of_another_placement_is_named(tmp_path: Path, monkeypatch) -> None:
    work = make_repo(tmp_path)
    HostWorktreeTarget(work).up(profile=None, branch="feat/book")
    push_quiet_switch(work, QUIET)
    git(work, "fetch", "-q", "origin")
    (named,) = _list(work).unreadable
    assert named.run == "workspace feat/book" and "migrate-branch" in named.reason


def test_a_reason_holds_no_path_of_this_host(tmp_path: Path, monkeypatch) -> None:
    from fr.run.ready.model import Reader
    from fr.run.ready.refresh import Refreshed

    work, _, _, rid = _quiet(tmp_path, monkeypatch)
    cursor = next(worktree_path(work).rglob("run.yaml"))
    cursor.write_text(cursor.read_text().replace("workflow: solo@2", "workflow: gone@2"))
    (named,) = _list(work).unreadable
    assert named.run == rid and "gone" in named.reason
    reader = Reader(work, work, "quiet", Refreshed(), Forge())
    config = worktree_path(work).parent / "fr-config/.fr/workflows/gone.yaml"
    said = reader.reason(
        f"{config} and /opt/tools/gone.yaml; run `git update-ref -d refs/remotes/origin/a/b`, "
        "https://forge.example/o/r"
    )
    assert said == (
        "<checkout>/fr-config/.fr/workflows/gone.yaml and <path>/gone.yaml; "
        "run `git update-ref -d refs/remotes/origin/a/b`, https://forge.example/o/r"
    )
    for text in (named.reason, said):
        assert str(tmp_path) not in text and "/opt" not in text


# --- the fetch -------------------------------------------------------------------------------


def test_the_run_of_a_blocked_branch_is_named_too(tmp_path: Path, monkeypatch) -> None:
    from fr.run.ready.refresh import Refreshed

    work, _, _, rid = _quiet(tmp_path, monkeypatch)
    found = _list(work, got=Refreshed(blocked={"feat/book": "cannot be fetched beside feat"}))
    assert [u.run for u in found.unreadable] == ["branch feat/book", rid] and not found.rows


def test_a_stale_ref_blocks_only_the_branch_it_stands_in_the_way_of(tmp_path: Path) -> None:
    work = make_repo(tmp_path)
    origin = tmp_path / "origin.git"
    git(origin, "branch", "-q", "topic", "main")
    git(work, "fetch", "-q", "origin")
    git(origin, "branch", "-q", "-D", "topic")
    git(origin, "branch", "-q", "topic/x", "main")
    git(origin, "branch", "-q", "other", "main")
    got = refresh(work)
    assert got.branches == {"main", "other", "topic/x"} and set(got.blocked) == {"topic/x"}
    assert git(work, "rev-parse", "origin/other") == git(work, "rev-parse", "origin/main")
    (named,) = _list(work, got=got).unreadable
    remedy = "git update-ref -d refs/remotes/origin/topic"
    assert named.run == "branch topic/x" and f"`{remedy}`" in named.reason
    assert not named.transient
    git(work, *remedy.split()[1:])
    assert not refresh(work).blocked and git(work, "rev-parse", "origin/topic/x")


@pytest.mark.parametrize(
    ("stale", "remedy"),
    [
        (
            "topic;echo${IFS}owned",
            "git update-ref -d 'refs/remotes/origin/topic;echo${IFS}owned'",
        ),
        ("to\u202epic", None),  # printed without its mark, it would name another ref
    ],
)
def test_the_remedy_for_a_stale_ref_does_what_it_says_and_no_more(
    tmp_path: Path, stale: str, remedy: str | None
) -> None:
    work, origin = make_repo(tmp_path), tmp_path / "origin.git"
    git(origin, "branch", "-q", stale, "main")
    git(work, "fetch", "-q", "origin")
    git(origin, "branch", "-q", "-D", stale)
    git(origin, "branch", "-q", f"{stale}/x", "main")
    (reason,) = refresh(work).blocked.values()
    assert "whose ref is left here" in reason
    assert (f"`{remedy}`" in reason) if remedy else ("update-ref" not in reason)


def test_a_ref_git_cannot_store_is_named_with_gits_own_reason(tmp_path: Path) -> None:
    work, origin = make_repo(tmp_path), tmp_path / "origin.git"
    tree = git(origin, "rev-parse", "main^{tree}").strip()
    git(origin, "update-ref", "refs/heads/main",
        git(origin, "commit-tree", tree, "-p", "main", "-m", "moved").strip())  # fmt: skip
    lock = work / ".git" / "refs" / "remotes" / "origin" / "main.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.touch()
    got = refresh(work)
    assert "main.lock" in got.blocked["main"]
    with pytest.raises(SettingsError, match="--no-fetch"):
        _list(work, got=got)
    lock.unlink()
    assert not refresh(work).blocked


def test_a_rewritten_branch_is_fetched(tmp_path: Path) -> None:
    work, origin = make_repo(tmp_path), tmp_path / "origin.git"
    git(origin, "branch", "-q", "topic", "main")
    refresh(work)
    tree = git(origin, "rev-parse", "main^{tree}").strip()
    unrelated = git(origin, "commit-tree", tree, "-m", "rewritten").strip()
    git(origin, "update-ref", "refs/heads/topic", unrelated)
    assert not refresh(work).blocked
    assert git(work, "rev-parse", "origin/topic").strip() == unrelated


def test_a_fetch_that_never_ends_is_a_failed_fetch(tmp_path: Path, monkeypatch) -> None:
    from fr.run.ready import refresh as module

    work = make_repo(tmp_path)
    git(tmp_path / "origin.git", "branch", "-q", "new", "main")
    real = module.git_answer

    def slow(root: Path, *args: str, **kw: Any) -> Any:
        if args[0] == "fetch":
            assert kw["timeout"] > 60
            raise GitUnavailableError("`git fetch` did not finish")
        return real(root, *args, **kw)

    monkeypatch.setattr(module, "git_answer", slow)
    with pytest.raises(module.FetchError, match="did not finish"):
        refresh(work)


def _with_submodule(tmp_path: Path, bare: str, branch: str, checkout: Path) -> tuple[Path, Path]:
    """*branch* of *bare* has a submodule, checked out in *checkout*. Another host then commits
    in it, moves the branch to that commit and pushes neither the submodule nor its commit.
    Returns the submodule here, and the other host's."""
    lib = tmp_path / "lib.git"
    (tmp_path / "seed").mkdir()
    make_repo(tmp_path / "seed")
    (tmp_path / "seed" / "origin.git").rename(lib)
    allow = ("-c", "protocol.file.allow=always")
    clone = tmp_path / "submodule-host"
    git(tmp_path, "clone", "-q", "-b", branch, str(tmp_path / bare), str(clone))
    git(clone, *allow, "submodule", "--quiet", "add", str(lib), "lib")
    git(clone, "commit", "-qm", "a submodule")
    git(clone, "push", "-q", "origin", f"HEAD:{branch}")
    git(checkout, "fetch", "-q", "origin")
    git(checkout, "merge", "-q", "--ff-only", f"origin/{branch}")
    git(checkout, *allow, "submodule", "--quiet", "update", "--init")
    git(clone / "lib", "commit", "-q", "--allow-empty", "-m", "elsewhere")
    git(clone, "commit", "-qam", "moved")
    git(clone, "push", "-q", "--no-recurse-submodules", "origin", f"HEAD:{branch}")
    return checkout / "lib", clone / "lib"


@pytest.mark.parametrize("which", ["origin", "tracking"])
def test_the_fetch_never_enters_a_submodule(tmp_path: Path, monkeypatch, which: str) -> None:
    from fr.placement import stealth

    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    if which == "origin":
        work = make_repo(tmp_path)
        here, there = _with_submodule(tmp_path, "origin.git", "main", work)
    else:
        wt, _ = workspace(tmp_path, "stealth", shape=SHAPE)
        work = tmp_path / "work"
        marked = stealth.marker_tracking(wt)
        assert marked is not None
        clone = stealth.worktree_path(wt, marked[0])
        git(clone, "push", "-q", "origin", "HEAD:main")
        here, there = _with_submodule(tmp_path, "track.git", "main", clone)
    before = git(here, "for-each-ref")
    assert not refresh(work).unfetched  # the submodule's commit is on no remote
    git(there, "push", "-q", "origin", "HEAD:refs/heads/main")
    git(tmp_path / "submodule-host", "commit", "-q", "--allow-empty", "-m", "again")
    git(tmp_path / "submodule-host", "push", "-q", "--no-recurse-submodules", "origin", "HEAD:main")
    assert not refresh(work).unfetched
    assert git(here, "for-each-ref") == before


# --- what a listing costs --------------------------------------------------------------------

PER_RUN = 13
"""The git processes one more live run with a workspace adds: its checkout's default ref, its
decision's own reads, and what this host has not published of it."""


def _processes(monkeypatch: pytest.MonkeyPatch, work: Path) -> tuple[int, Listing]:
    from fr import git_cache
    from fr.artifacts import clean_index
    from fr.placement import merged, refhistory

    for module in (refhistory, clean_index):
        module.clear()
    merged._VIEWS.clear()
    calls: list[Any] = []
    real = subprocess.run

    def run(argv: Any, *a: Any, **k: Any) -> Any:
        if isinstance(argv, list) and argv[:1] == ["git"]:
            calls.append(argv)
        return real(argv, *a, **k)

    with monkeypatch.context() as patch, git_cache.scope():
        patch.setattr(subprocess, "run", run)
        found = _list(work)
    return len(calls), found


def _another(tmp_path: Path, work: Path, name: str) -> Path:
    wt = Path(HostWorktreeTarget(work).up(profile=None, branch=f"feat/{name}").worktree)
    for argv in (["run", "start", "solo", "--branch", f"feat/{name}"], ["push"]):
        done = _invoke(wt, tmp_path / "shipped", argv)
        assert done.exit_code == 0, done.output
    return wt


def test_two_published_runs_are_each_decided_over_their_own_feature(
    tmp_path: Path, monkeypatch
) -> None:
    work, wt, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    zed = _another(tmp_path, work, "zed")
    heads = {}
    for tree, name in ((wt, "book"), (zed, "zed")):
        git(tree, "commit", "-q", "--allow-empty", "-m", f"feat({name}): code")
        assert _invoke(tree, tmp_path / "shipped", ["push"]).exit_code == 0
        heads[feature_id_of(name)] = git(tree, "rev-parse", "HEAD").strip()
        _gone(work, tree, f"feat/{name}")
    found = _list(work, got=refresh(work))
    assert not found.unreadable and rid in heads
    assert {row.run: row.unit["product_head"] for row in found.rows} == heads
    assert all(row.elsewhere.ready for row in found.rows)


@pytest.mark.parametrize(
    ("script", "why", "later"),
    [("exec sleep 20", "timed out", True), ("echo broken >&2; exit 1", "broken", False)],
)
def test_a_copy_git_does_not_list_is_named_and_a_slow_git_is_asked_again(
    tmp_path: Path, monkeypatch, script: str, why: str, later: bool
) -> None:
    from fr import git as fr_git
    from fr.artifacts import view

    work, wt, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    got = refresh(work)
    _gone(work, wt)
    git_here = tmp_path / "git-here"
    git_here.write_text(f"#!/bin/sh\n{script}\n")
    git_here.chmod(0o700)
    real = view._git_upto

    def upto(*args: Any) -> bytes | None:
        with monkeypatch.context() as patch:
            patch.setattr(fr_git, "git_argv", lambda *_: [str(git_here)])
            patch.setattr(fr_git, "GIT_TIMEOUT_SECONDS", 0.5)
            return real(*args)

    monkeypatch.setattr(view, "_git_upto", upto)
    found = _list(work, got=got)
    assert not found.rows and found.transient is later
    (named,) = found.unreadable
    assert named.run == rid and why in named.reason


def test_the_git_processes_follow_the_live_runs_never_the_merged_ones(
    tmp_path: Path, monkeypatch
) -> None:
    work, _, run, _ = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    git(work, "fetch", "-q", "origin")
    one, found = _processes(monkeypatch, work)
    assert len(found.rows) == 1
    for name in ("m1", "m2", "m3"):
        wt = _another(tmp_path, work, name)
        git(wt, "commit", "-q", "--allow-empty", "-m", f"feat({name}): code")
        assert _invoke(wt, tmp_path / "shipped", ["push"]).exit_code == 0
        _merge(work, f"feat/{name}")
        _gone(work, wt, f"feat/{name}")
    after, found = _processes(monkeypatch, work)
    assert len(found.rows) == 1 and after <= one
    for name in ("a", "b"):
        _another(tmp_path, work, name)
    git(work, "fetch", "-q", "origin")
    three, found = _processes(monkeypatch, work)
    assert len(found.rows) == 3 and three - after <= 2 * PER_RUN


def test_a_record_no_fr_can_read_is_named_beside_the_others(tmp_path: Path, monkeypatch) -> None:
    work, _, run, rid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    state_path(work, "feat/other").write_text("{}")
    found = _list(work)
    assert _row(found, rid).here.ready
    assert found.unreadable == (
        Unreadable(
            "workspace record feat__other.json",
            "a workspace record this fr cannot read (written by a newer fr?)",
        ),
    )
