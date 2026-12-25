"""gc keeps the workspace of a branch that did no work of its own (gh#2018).

A branch fast-forwarded to main holds only main's commits, yet `base_sha` made them look
like its own landed work, so a sweep removed a working session's workspace. The repos here
are real git repos with a bare origin; no forge and no docker runs.
"""

from __future__ import annotations

import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.isolation import preserve
from fr.isolation.gc import GcSweeper
from fr.isolation.landing import tip_made_on_branch
from fr.isolation.reap import GcAction
from fr.isolation.types import SessionBinding, load_state, save_state

from tests.unit.settings_repo import plant
from tests.unit.test_isolation import _commit_in_worktree, _gc_env_origin, _land_on_origin_main
from tests.unit.test_isolation_preserve import _quiet as _on_quiet
from tests.unit.test_isolation_preserve import _write_quiet_run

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


def _land_then_reopen(repo: Path, target, up, monkeypatch: pytest.MonkeyPatch) -> Path:  # type: ignore[no-untyped-def]
    """Work of an hour ago, landed; then its workspace is torn down and opened again."""
    wt = up(BRANCH)
    with monkeypatch.context() as past:
        past.setenv("GIT_COMMITTER_DATE", _ago(1))
        _commit_in_worktree(wt, "mine.txt")
    _land_on_origin_main(repo, "mine.txt", "payload\n")
    state = load_state(repo, BRANCH)
    assert state is not None
    target.down(state)
    assert not wt.exists()
    return up(BRANCH)


def test_gc_keeps_a_workspace_reopened_after_its_branch_landed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """gh#2022: the landed commit was made before this workspace existed, so it says
    nothing about whether this workspace is finished."""
    repo, _origin, _runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = _land_then_reopen(repo, target, up, monkeypatch)

    action = _only(target.gc())

    assert (action.verdict, action.action) == ("no-pr", "warned")
    assert wt.is_dir()


def test_gc_keeps_a_workspace_reopened_after_its_pr_merged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """gh#2022: a PR that merged before the workspace existed falls to the content check."""
    repo, _origin, runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = _land_then_reopen(repo, target, up, monkeypatch)
    runner.pr_by_branch = {BRANCH: f'{{"state": "MERGED", "mergedAt": "{_ago(0.5)}"}}'}

    assert _only(target.gc()).action == "warned"
    assert wt.is_dir()


def test_gc_keeps_a_workspace_reopened_after_its_worktree_was_removed_outside_fr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """d-r6: no `down` ran, so the first workspace's record is still there."""
    repo, _origin, _runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = up(BRANCH)
    old = load_state(repo, BRANCH)
    assert old is not None
    save_state(old.model_copy(update={"created_at": _ago(2)}))
    with monkeypatch.context() as past:
        past.setenv("GIT_COMMITTER_DATE", _ago(1))
        _commit_in_worktree(wt, "mine.txt")
    _land_on_origin_main(repo, "mine.txt", "payload\n")
    _git(repo, "worktree", "remove", "--force", str(wt))
    assert up(BRANCH) == wt

    assert _only(target.gc()).action == "warned"
    assert wt.is_dir()


@pytest.mark.parametrize("move", ["merge", "empty-commit"])
def test_gc_keeps_a_workspace_that_took_main_in_after_landing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, move: str
) -> None:
    """d-r2: the session goes on from the newer main; nothing since then has landed."""
    repo, _origin, _runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = up(BRANCH)
    _commit_in_worktree(wt, "mine.txt")
    _git(repo, "merge", "-q", "--ff-only", BRANCH)
    _land_on_origin_main(repo, "other.txt", "another PR\n")
    if move == "merge":
        _git(wt, "merge", "-q", "--no-ff", "-m", "take main in", "origin/main")
    else:
        _git(wt, "merge", "-q", "--ff-only", "origin/main")
        _git(wt, "commit", "-q", "--allow-empty", "-m", "start the next step")

    assert _only(target.gc()).action == "warned"
    assert wt.is_dir()


def test_gc_reaps_a_reopened_workspace_once_its_new_work_landed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, _origin, _runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = _land_then_reopen(repo, target, up, monkeypatch)
    _commit_in_worktree(wt, "more.txt")
    _land_on_origin_main(repo, "more.txt", "payload\n")

    assert _only(target.gc()).action == "reaped"


def test_without_a_reflog_nothing_says_the_tip_is_the_branchs_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _repo, _origin, _runner, _target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = up(BRANCH)
    _commit_in_worktree(wt, "mine.txt")
    assert tip_made_on_branch(_run, wt, BRANCH, since=_ago(1))
    assert not tip_made_on_branch(_run, wt, BRANCH, since="t")

    _git(wt, "reflog", "expire", "--expire=all", BRANCH)

    assert not tip_made_on_branch(_run, wt, BRANCH, since=_ago(1))


# --- a feature root on the placement branch ------------------------------------------------


def _quiet(monkeypatch: pytest.MonkeyPatch, root: Path) -> Path:
    _on_quiet(monkeypatch, root)
    return plant(root, "x", BRANCH)


@pytest.mark.parametrize("state", [None, "pending", "done"])
def test_gc_keeps_a_feature_root_no_finished_run_covers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str | None
) -> None:
    repo, _origin, _runner, target, up = _gc_env_origin(tmp_path, monkeypatch)
    wt = up(BRANCH)
    _commit_in_worktree(wt, "mine.txt")
    _land_on_origin_main(repo, "mine.txt", "payload\n")
    feature = _quiet(monkeypatch, tmp_path / "fr")
    (feature / "evidence").mkdir()
    (feature / "evidence/notes.md").write_text("a design in progress\n")
    if state is not None:
        _write_quiet_run(tmp_path / "fr", {"deliver": state})

    action = _only(target.gc(dry_run=True))

    assert action.verdict == "merged-by-content"
    assert action.action == ("would-reap" if state == "done" else "skipped")
    assert (str(feature) in action.detail) is (state != "done")


def test_a_finished_run_releases_only_the_design_it_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """d-r4: a follow-up designed on the same branch after its first run finished."""
    feature = _quiet(monkeypatch, tmp_path / "fr")
    (feature / "spec.md").write_text("# one\n")
    (feature / "spec-journal.md").write_text("# one\n")
    run = _write_quiet_run(tmp_path / "fr", {"deliver": "done"}) / "runs/x/run.yaml"

    hold = preserve.gc_root_hold(tmp_path, BRANCH)
    assert hold is not None and "spec.md" in hold and "no finished run names" in hold

    done = run.read_text().replace("state: done", "state: done\n    emitted: {spec: spec.md}")
    run.write_text(done)
    assert preserve.gc_root_hold(tmp_path, BRANCH) is None


def test_a_feature_with_its_claim_alone_holds_nothing(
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


# --- a session still bound to the workspace ------------------------------------------------


def _bound_merged(  # type: ignore[no-untyped-def]
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, hours: float, harness: str = "claude"
):
    """A workspace whose PR merged, bound to session `s1` attached *hours* ago."""
    repo, _origin, _runner, target, up = _gc_env_origin(
        tmp_path, monkeypatch, pr_by_branch={BRANCH: '{"state": "MERGED", "url": "u"}'}
    )
    monkeypatch.setenv("FR_TRANSCRIPT_ROOT", str(tmp_path / "transcripts"))
    wt = up(BRANCH)
    state = load_state(repo, BRANCH)
    assert state is not None
    binding = SessionBinding(session_id="s1", harness=harness, attached_at=_ago(hours))
    save_state(state.model_copy(update={"sessions": [binding]}))
    return repo, target, wt


def _transcript(tmp_path: Path, rel: str, hours: float) -> Path:
    path = tmp_path / "transcripts" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("not read, only dated\n")
    at = (datetime.now(UTC) - timedelta(hours=hours)).timestamp()
    os.utime(path, (at, at))
    return path


def _ago(hours: float) -> str:
    return (datetime.now(UTC) - timedelta(hours=hours)).isoformat()


def test_gc_keeps_a_merged_workspace_a_live_session_is_bound_to(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _repo, target, wt = _bound_merged(tmp_path, monkeypatch, hours=1)

    action = _only(target.gc())

    assert (action.verdict, action.action) == ("merged", "skipped")
    assert "session s1 (claude) is bound to it" in action.detail
    assert wt.is_dir()


@pytest.mark.parametrize(("spoke", "kept"), [(1, True), (60, False), (None, False)])
def test_a_session_bound_long_ago_holds_only_while_it_still_speaks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, spoke: float | None, kept: bool
) -> None:
    """A crashed session goes silent, so it cannot hold its workspace forever."""
    _repo, target, wt = _bound_merged(tmp_path, monkeypatch, hours=72)
    if spoke is not None:
        _transcript(tmp_path, "p/s1.jsonl", spoke)

    assert _only(target.gc()).action == ("skipped" if kept else "reaped")
    assert wt.is_dir() is kept


@pytest.mark.parametrize("harness", ["claude", "claude-code", "unknown"])
def test_a_live_session_is_seen_however_its_transcript_looks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, harness: str
) -> None:
    """d-r8, d-r9: two transcripts of one id, only a subagent's recent, whatever harness
    the binding names."""
    _repo, target, wt = _bound_merged(tmp_path, monkeypatch, hours=72, harness=harness)
    _transcript(tmp_path, "p/s1.jsonl", 60)
    _transcript(tmp_path, "q/s1.jsonl", 60)
    _transcript(tmp_path, "q/s1/subagents/agent-a.jsonl", 1)

    assert _only(target.gc()).action == "skipped" and wt.is_dir()


@pytest.mark.parametrize(("store", "kept"), [("not a database", True), (None, False)])
def test_a_store_fr_cannot_read_keeps_the_workspace_and_an_absent_one_does_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, store: str | None, kept: bool
) -> None:
    _repo, target, _wt = _bound_merged(tmp_path, monkeypatch, hours=72, harness="hermes")
    db = tmp_path / "state.db"
    monkeypatch.setenv("FR_HERMES_DB", str(db))
    if store is not None:
        db.write_text(store * 100)

    assert _only(target.gc()).action == ("skipped" if kept else "reaped")


def test_an_unreadable_attach_time_keeps_the_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, target, _wt = _bound_merged(tmp_path, monkeypatch, hours=72, harness="unknown")
    state = load_state(repo, BRANCH)
    assert state is not None
    binding = state.sessions[0].model_copy(update={"attached_at": "yesterday"})
    save_state(state.model_copy(update={"sessions": [binding]}))

    assert "last seen unknown" in _only(target.gc()).detail


def test_an_explicit_down_ignores_the_binding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, target, wt = _bound_merged(tmp_path, monkeypatch, hours=1)
    state = load_state(repo, BRANCH)
    assert state is not None

    target.down(state)

    assert not wt.exists()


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
