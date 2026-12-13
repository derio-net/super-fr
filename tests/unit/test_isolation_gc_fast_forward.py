"""gc keeps the workspace of a branch that did no work of its own (gh#2018).

A branch fast-forwarded to main holds only main's commits, yet `base_sha` made them look
like its own landed work, so a sweep removed a working session's workspace. The repos here
are real git repos with a bare origin; no forge and no docker runs.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.paths import below
from fr.isolation import preserve
from fr.isolation.gc import GcSweeper
from fr.isolation.landing import tip_made_on_branch
from fr.isolation.reap import GcAction
from fr.isolation.types import load_state

from tests.unit.test_isolation import _commit_in_worktree, _gc_env_origin, _land_on_origin_main
from tests.unit.test_isolation_preserve import _write_run

BRANCH = "feat/x"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=cwd, check=True, capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip


def _run(argv: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True)


def _only(actions: list[GcAction], branch: str = BRANCH) -> GcAction:
    (action,) = [a for a in actions if a.branch == branch]
    return action


# --- a branch that only moved along main ------------------------------------------------


@pytest.mark.parametrize(
    "move",
    [
        ("merge", "-q", "--ff-only"),
        ("reset", "-q", "--hard"),
        ("rebase", "-q"),
        ("cherry-pick", "--ff"),
    ],
    ids=["merge-ff", "reset", "rebase", "cherry-pick-ff"],
)
def test_gc_keeps_an_empty_branch_moved_to_the_new_main(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, move: tuple[str, ...]
) -> None:
    repo, _origin, _runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = up(BRANCH)
    _land_on_origin_main(repo, "other.txt", "another PR\n")
    _git(wt, *move, "origin/main")
    state = load_state(repo, BRANCH)
    assert state is not None and state.base_sha != _git(wt, "rev-parse", "HEAD")

    action = _only(target.gc())

    assert (action.verdict, action.action) == ("no-pr", "warned")
    assert wt.is_dir()


def test_gc_keeps_a_branch_moved_to_main_after_its_own_work_landed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The session took the newer main to go on working: in doubt, the workspace stays."""
    repo, _origin, _runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = up(BRANCH)
    _commit_in_worktree(wt, "mine.txt")
    _git(repo, "merge", "-q", "--no-ff", "-m", "land", BRANCH)
    _land_on_origin_main(repo, "other.txt", "another PR\n")
    _git(wt, "merge", "-q", "--ff-only", "origin/main")

    assert _only(target.gc()).action == "warned"
    assert wt.is_dir()


# --- a branch whose work landed is still reaped ------------------------------------------


@pytest.mark.parametrize("how", ["--ff-only", "--no-ff"])
def test_gc_still_reaps_work_main_took(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    repo, _origin, _runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = up(BRANCH)
    _commit_in_worktree(wt, "mine.txt")
    _git(repo, "merge", "-q", how, BRANCH)
    _land_on_origin_main(repo, "other.txt", "another PR\n")

    action = _only(target.gc())

    assert (action.verdict, action.action) == ("merged-by-content", "reaped")
    assert not wt.exists()


def test_gc_still_reaps_rebased_work_main_took(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, _origin, _runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = up(BRANCH)
    _commit_in_worktree(wt, "mine.txt")
    _land_on_origin_main(repo, "other.txt", "another PR\n")
    _git(wt, "-c", "user.name=t", "rebase", "-q", "origin/main")
    _git(repo, "merge", "-q", "--ff-only", BRANCH)
    _git(repo, "push", "-q", "origin", "main")

    assert _only(target.gc()).action == "reaped"


def test_without_a_reflog_nothing_says_the_tip_is_the_branchs_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _repo, _origin, _runner, _target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = up(BRANCH)
    _commit_in_worktree(wt, "mine.txt")
    assert tip_made_on_branch(_run, wt, BRANCH)

    _git(wt, "reflog", "expire", "--expire=all", BRANCH)

    assert not tip_made_on_branch(_run, wt, BRANCH)


# --- a feature root on the placement branch ------------------------------------------------


def _quiet(monkeypatch: pytest.MonkeyPatch, root: Path) -> Path:
    space = paths.ArtifactSpace(paths.QUIET, root, "feat__x")
    monkeypatch.setattr(paths, "space_for", lambda wt, create=True: space)
    feature = root / "features" / "feat__x"
    feature.mkdir(parents=True)
    return feature


@pytest.mark.parametrize("state", [None, "pending", "done"])
def test_gc_keeps_a_feature_root_no_finished_run_covers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str | None
) -> None:
    repo, _origin, _runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = up(BRANCH)
    _commit_in_worktree(wt, "mine.txt")
    _land_on_origin_main(repo, "mine.txt", "payload\n")
    feature = _quiet(monkeypatch, tmp_path / "fr")
    (feature / "spec.md").write_text("# a design in progress\n")
    if state is not None:
        _write_run(feature, states={"deliver": state}, cursor="deliver")

    action = _only(target.gc(dry_run=True))

    assert action.verdict == "merged-by-content"
    assert action.action == ("would-reap" if state == "done" else "skipped")
    assert (str(feature) in action.detail) is (state != "done")


def test_a_finished_run_releases_only_the_designs_it_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """d-r4: a follow-up designed on the same branch after its first run finished."""
    feature = _quiet(monkeypatch, tmp_path / "fr")
    specs = below(feature, "spec")
    journals = below(feature, "journal") / "specs"
    specs.mkdir(parents=True)
    journals.mkdir(parents=True)
    run = _write_run(feature, states={"deliver": "done"}, cursor="deliver")
    run.write_text(run.read_text() + "emitted_spec: docs/fr/specs/2026-01-01-one-design.md\n")
    (specs / "2026-01-01-one-design.md").write_text("# one\n")
    (journals / "2026-01-01-one.md").write_text("# one\n")
    assert preserve.gc_root_hold(tmp_path, BRANCH) is None

    (journals / "2026-02-02-two.md").write_text("# two\n")

    hold = preserve.gc_root_hold(tmp_path, BRANCH)
    assert hold is not None and "2026-02-02-two.md" in hold and "one" not in hold


def test_an_empty_feature_root_holds_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _quiet(monkeypatch, tmp_path / "fr")
    assert preserve.gc_root_hold(tmp_path, BRANCH) is None


def test_a_root_gc_cannot_resolve_keeps_the_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def lost(wt: Path, create: bool = True) -> None:
        raise OSError("no marker")

    monkeypatch.setattr(paths, "space_for", lost)
    assert preserve.gc_root_hold(tmp_path, BRANCH) == "feature root unknown (no marker)"


# --- the sweep says what it does as it does it ----------------------------------------------


def test_a_removal_is_reported_before_the_teardown_and_after(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, _origin, _runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = up(BRANCH)
    _commit_in_worktree(wt, "mine.txt")
    _land_on_origin_main(repo, "mine.txt", "payload\n")
    said: list[tuple[str, bool]] = []

    actions = target.gc(report=lambda a: said.append((a.action, wt.exists())))

    assert said[:2] == [("reaping", True), ("reaped", False)]
    assert [a.action for a in actions if a.branch == BRANCH] == ["reaped"]


def test_a_refused_removal_is_never_reported_as_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """d-r3: a merged workspace with unsaved work is skipped on every sweep, not `reaping`."""
    _repo, _origin, runner, target, up = _gc_env_origin(
        tmp_path, monkeypatch, pr_by_branch={BRANCH: '{"state": "MERGED", "url": "u"}'}
    )
    wt = up(BRANCH)
    (wt / "unsaved.txt").write_text("mine\n")
    said: list[str] = []

    target.gc(report=lambda a: said.append(a.action))

    assert "skipped" in said and "reaping" not in said and wt.is_dir()


def test_a_workspace_fr_cannot_read_does_not_end_the_sweep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real sweep died on one repo's pre-9.2 configuration path (`TransitionError`), so
    it logged no decision and never reached the workspaces after it."""
    from fr.config.transition import TransitionError

    _repo, _origin, _runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    bad, good = up("feat/a-bad"), up("feat/b-good")
    real = type(target)._pr_from

    def pr_from(self, cwd, branch):  # type: ignore[no-untyped-def]
        if branch == "feat/a-bad":
            raise TransitionError("an old configuration path")
        return real(self, cwd, branch)

    monkeypatch.setattr(type(target), "_pr_from", pr_from)

    actions = GcSweeper(target).gc()

    refused = _only(actions, "feat/a-bad")
    assert (refused.verdict, refused.action) == ("unverifiable", "skipped")
    assert "old configuration path" in refused.detail
    assert _only(actions, "feat/b-good").verdict == "no-pr"
    assert bad.is_dir() and good.is_dir()
