"""Quiet's edges, from the phase-3 review (spec 2026-11-04-repo-feature-settings R23):
a workspace older than quiet is sticky `repo` (p3-r5), `run start --no-fetch` (p3-r7), a
local `fr` unrelated to origin's is never adopted (p3-r9), and `apply --to` reads only the
switch (p3-r10).

Origins are LOCAL bare repos; an unreachable origin is a path that does not exist.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fr.artifacts.feature_kind import FeatureFile, parse_feature, render_feature
from fr.artifacts.paths import space_for
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.types import IsolationError, carried_state, load_state, save_state
from fr.placement.quiet import ensure_worktree
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit.dispatch_pins import authorize_all, merge_proposals, pin_forge
from tests.unit.settings_repo import feature_id_of, feature_path, git, make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch


@pytest.fixture(autouse=True)
def _sandbox_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Some commands read the cwd, not FR_REPO_ROOT: never let one reach this checkout."""
    monkeypatch.chdir(tmp_path)


def _invoke(cwd: Path, *argv: str) -> tuple[int, str]:
    env = {**os.environ, "FR_REPO_ROOT": str(cwd), "FR_ISOLATION_TARGET": "worktree"}
    back = Path.cwd()
    os.chdir(cwd)
    try:
        result = CliRunner().invoke(app, list(argv), env=env)
    finally:
        os.chdir(back)
    return result.exit_code, " ".join(result.output.split())


# --- p3-r5: a marker or state with no `placement` key is `repo` -------------------------


def test_a_marker_written_before_quiet_refuses_once_the_switch_appears(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/old")
    marker = state.worktree / ".fr-isolation"
    data = json.loads(marker.read_text())
    del data["placement"]  # as an fr that predates plan 3 wrote it
    marker.write_text(json.dumps(data))
    push_quiet_switch(repo, QUIET)
    with pytest.raises(SettingsError, match="placement: repo.*placement: quiet"):
        space_for(state.worktree)


def test_a_state_written_before_quiet_refuses_at_up_naming_both(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/old")
    save_state(state.model_copy(update={"placement": None}))
    assert load_state(repo, "feat/old").placement is None  # type: ignore[union-attr]
    with pytest.raises(IsolationError, match="placement: repo.*placement: quiet"):
        carried_state(repo, "feat/old", state.worktree, "host", "worktree", placement="quiet")


# --- p3-r7: `fr run start --no-fetch` -------------------------------------------------


def test_run_start_no_fetch_reads_the_last_fetched_switch(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/s")
    git(repo, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    code, out = _invoke(state.worktree, "run", "start", "fr-goal", "--branch", "feat/s")
    assert code == 2, out
    assert "fr run start --no-fetch" in out and "fr isolation up --no-fetch" not in out
    code, out = _invoke(
        state.worktree, "run", "start", "fr-goal", "--branch", "feat/s", "--no-fetch"
    )
    assert code == 0, out
    assert "--no-fetch" in out


# --- p3-r9: a local `fr` unrelated to origin/fr is never adopted ------------------------


def _unrelated_local_fr(repo: Path) -> None:
    back = git(repo, "symbolic-ref", "--short", "HEAD").strip()
    git(repo, "checkout", "-q", "--orphan", "fr")
    git(repo, "rm", "-rfq", ".")
    (repo / "other.md").write_text("not origin's fr\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "unrelated")
    git(repo, "checkout", "-q", back)


def test_an_unrelated_local_fr_branch_is_refused_not_adopted(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    _unrelated_local_fr(repo)
    with pytest.raises(SettingsError, match="neither an ancestor nor a descendant"):
        ensure_worktree(repo)


def test_a_local_fr_behind_origin_is_still_adopted(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    git(repo, "branch", "-q", "fr", "refs/remotes/origin/fr")
    assert (ensure_worktree(repo) / "settings.yaml").is_file()


def test_init_quiet_refuses_a_preexisting_local_fr_branch(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    _unrelated_local_fr(repo)
    code, out = _invoke(repo, "settings", "init", "--quiet")
    assert code == 2, out
    assert "local `fr` branch" in out
    assert git(repo, "ls-remote", "origin", "refs/heads/fr").strip() == ""


# --- p3-r10: `apply --to` reads the switch only ---------------------------------------


def test_apply_refuses_unknown_runner_without_a_worktree(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    git(repo, "checkout", "-q", "-b", "feat/q")  # space_for would create the fr worktree
    code, out = _invoke(repo, "apply", "--all", "--to", "vk")
    assert code == 2, out
    assert "unknown runner" in out
    home = Path(os.environ["HOME"])
    assert not (home / ".cache" / "fr" / "worktrees" / "work" / "fr").exists()


def test_quiet_dispatch_respects_disabled_tracking_before_any_forge_call(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.commands import apply_cmd
    from fr_dispatch import discover_plans

    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_reachability import quiet_inputs

    work, _ = quiet_inputs(tmp_path, policy="forge:\n  labels: off\n")
    gh = FakeGhClient()
    monkeypatch.setenv("FR_REPOS_DIR", str(work.parent))
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    code, out = _invoke(work, "apply", "--all", "--to", "cncd", "--yes")
    assert code == 2 and "labels" in out, out
    failures: list[str] = []
    assert discover_plans("example/work", gh, failures=failures) == []
    assert failures and "labels" in failures[0]
    assert not gh.calls and not gh.attempted_mutations


def test_quiet_apply_id_refuses_unpublished_local_edit_before_queueing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.commands import apply_cmd

    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_reachability import FIRST, quiet_inputs

    work, _ = quiet_inputs(tmp_path)
    local = ensure_worktree(work)
    (local / FIRST / "plans/job/_prose.md").write_text("only here")
    gh = FakeGhClient()
    gh.add_issue("example/work", 1)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    code, out = _invoke(work, "apply", "old-plan", "--to", "cncd", "--yes")
    assert code and "origin/fr" in out and "push" in out, out
    assert not gh.attempted_mutations


def test_the_fakes_ref_probe_is_a_recorded_forge_call() -> None:
    """l-tests-r3: a ref-scoped probe is a forge call like any other."""
    from tests.unit.fakes import FakeGhClient

    gh = FakeGhClient()
    gh.ref_files.add(("example/work", "fr", "d/a.md"))
    assert gh.file_exists("example/work", "d/a.md", ref="fr")
    assert gh.list_dir("example/work", "d", ref="fr") == ["a.md"]
    assert gh.calls == [
        ("file_exists", {"repo": "example/work", "path": "d/a.md", "ref": "fr"}),
        ("list_dir", {"repo": "example/work", "path": "d", "ref": "fr"}),
    ]


@pytest.mark.parametrize("target", ["--all", "old-plan"])
def test_quiet_apply_checks_merge_evidence_before_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    from fr.commands import apply_cmd

    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_reachability import quiet_inputs

    work, _ = quiet_inputs(tmp_path, tracked=False)
    gh = FakeGhClient()
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)

    def offline(repo: str, branch: str) -> None:
        raise RuntimeError("no forge history")

    monkeypatch.setattr(gh, "list_prs_by_head", offline)
    code, out = _invoke(work, "apply", target, "--to", "cncd", "--yes")
    assert code != 0 and "no forge history" in out, out
    assert not gh.attempted_mutations


def test_quiet_apply_excludes_unclosed_merges(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.commands import apply_cmd

    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_reachability import quiet_inputs

    work, _ = quiet_inputs(tmp_path, tracked=False)
    gh = FakeGhClient()
    git(work, "commit", "-qm", "rebase", "--allow-empty")
    git(work, "push", "-q", "origin", "main")
    gh.add_pr(
        "example/work",
        5,
        head_ref="feat/job-1",
        state="MERGED",
        merge_commit=git(work, "rev-parse", "HEAD").strip(),
    )
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    code, out = _invoke(work, "apply", "old-plan", "--to", "cncd", "--yes")
    assert code and "merged" in out and not gh.attempted_mutations, out
    code, out = _invoke(work, "apply", "--all", "--to", "cncd")
    assert not code and "2026-04-two--job" in out and "old-plan" not in out, out


def test_quiet_apply_refuses_unwritable_tracking_before_create(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.commands import apply_cmd
    from fr.placement import quiet

    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_reachability import quiet_inputs

    work, author = quiet_inputs(tmp_path, tracked=False)
    gh = FakeGhClient()
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)

    def unavailable(repo: Path) -> None:
        raise SettingsError("no safe writer")

    monkeypatch.setattr(quiet, "ensure_worktree", unavailable)
    code, out = _invoke(work, "apply", "old-plan", "--to", "cncd", "--yes")
    assert code != 0 and "no safe writer" in out, out
    assert not gh.attempted_mutations


def test_quiet_apply_requires_current_default_before_effect(tmp_path: Path, monkeypatch) -> None:
    from fr.commands import apply_cmd

    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_reachability import SECOND, publish_inputs, quiet_inputs

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    for n in (1, 2):
        gh.add_issue("example/work", n)
    old = git(work, "rev-parse", "origin/main")
    git(author, "switch", "-q", "main")
    git(author, "commit", "-qm", "land", "--allow-empty")
    git(author, "push", "-q", "origin", "main")
    head = git(author, "rev-parse", "HEAD").strip()
    git(author, "switch", "-q", "fr")
    feature = author / SECOND / "feature.yaml"
    feature.write_text(feature.read_text() + f"heads: [{head}]\n")
    publish_inputs(work, author)
    authorize_all(monkeypatch, work, author, gh)
    args = ("apply", "--all", "--to", "cncd")
    _invoke(work, *args)
    assert git(work, "rev-parse", "origin/main") == old and not gh.attempted_mutations
    code, out = _invoke(work, *args, "--yes")
    assert code and "fetch" in out and not gh.attempted_mutations, out
    git(work, "fetch", "-q", "origin")
    code, out = _invoke(work, *args, "--yes")
    assert code == 0, out
    assert "runner:cncd" in gh.issues["example/work", 1].labels
    assert not gh.issues["example/work", 2].labels


def test_quoted_marker_is_not_a_recoverable_creation(tmp_path: Path, monkeypatch) -> None:
    from fr.commands import apply_cmd
    from fr.placement.dispatch import QuietPlans
    from fr.render import dispatch_marker

    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_reachability import quiet_inputs

    work, author = quiet_inputs(tmp_path, tracked=False)
    gh = FakeGhClient()
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    plan = QuietPlans(work).plan(Path("old-plan"))
    gh.add_issue("example/work", 77, body=f"Example:\n```\n{dispatch_marker(plan, 1)}\n```")
    before = git(work, "rev-parse", "origin/fr")
    code, out = _invoke(work, "apply", "old-plan", "--to", "cncd", "--yes")
    assert code and "reuse" in out and not gh.attempted_mutations, out
    assert git(work, "rev-parse", "origin/fr") == before


def test_a_published_undispatch_permits_a_new_queue_entry(tmp_path: Path, monkeypatch) -> None:
    from fr import plan_ops
    from fr.commands import apply_cmd

    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_reachability import FIRST, publish_inputs, quiet_inputs

    work, author = quiet_inputs(tmp_path, tracked=False)
    gh = FakeGhClient()
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    args = ("apply", "old-plan", "--to", "cncd", "--yes")
    code, out = _invoke(work, *args)
    assert code == 0, out
    gh.edit_issue_state("example/work", 1, state="CLOSED", reason="not planned")
    git(author, "pull", "--ff-only", "-q")
    plan_ops.clear_tracking_issue(author / FIRST / "plans/job", 1)
    publish_inputs(work, author)
    git(ensure_worktree(work), "merge", "--ff-only", "-q", "origin/fr")
    # D28 review B.1: a cleared tracker changes the pinned routing, so the next apply
    # proposes a new pin and creates nothing until it merges
    forge = pin_forge(monkeypatch)
    code, out = _invoke(work, *args)
    assert code == 2 and len(forge.opened) == 1 and len(gh.issues) == 1, out
    merge_proposals(work, forge)
    code, out = _invoke(work, *args)
    assert code == 0, out
    assert "/issues/2" in git(work, "show", f"origin/fr:{FIRST}/plans/job/01.yaml")
    assert gh.issues["example/work", 1].state == "CLOSED"


def test_retry_recovers_dependencies_and_queue_labels(tmp_path: Path, monkeypatch) -> None:
    import yaml
    from fr.commands import apply_cmd

    from tests.unit.fakes import FakeGhClient, FakeGhError
    from tests.unit.test_reachability import FIRST, publish_inputs, quiet_inputs

    work, author = quiet_inputs(tmp_path, tracked=False)
    folder = author / FIRST / "plans/job"
    second = yaml.safe_load((folder / "01.yaml").read_text().replace("P1.", "P2."))
    second["phase"].update(number=2, depends_on=[1])
    (folder / "02.yaml").write_text(yaml.safe_dump(second))
    publish_inputs(work, author)
    gh = FakeGhClient()
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    gh._next_issue_number["example/work"] = 42
    create = gh.create_issue

    def lost(*args, **kwargs):
        if "phase:1" in kwargs["labels"]:
            create(*args, **kwargs)
        raise FakeGhError("response lost")

    args = ("apply", "old-plan", "--to", "cncd", "--yes")
    with monkeypatch.context() as patch:
        patch.setattr(gh, "create_issue", lost)
        code, out = _invoke(work, *args)
        assert code and "response lost" in out and "retry" in out, out
    first = gh.issues["example/work", 42]
    first.labels.discard("runner:cncd")
    code, out = _invoke(work, *args)
    assert code == 0, out
    assert "runner:cncd" in first.labels
    assert "- Blocked by #42\n" in gh.issues["example/work", 43].body
    for phase, issue in ((1, 42), (2, 43)):
        assert f"/issues/{issue}" in git(
            work, "show", f"origin/fr:{FIRST}/plans/job/{phase:02d}.yaml"
        )
    assert len(gh.issues) == 2


def test_a_failed_create_names_the_mutations_it_never_tried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r2: after a failed snapshot create, every later mutation is reported as
    not attempted, so the operator knows which changes a retry still owes."""
    import yaml
    from fr.commands import apply_cmd

    from tests.unit.fakes import FakeGhClient, FakeGhError
    from tests.unit.test_reachability import FIRST, publish_inputs, quiet_inputs

    work, author = quiet_inputs(tmp_path, tracked=False)
    folder = author / FIRST / "plans/job"
    second = yaml.safe_load((folder / "01.yaml").read_text().replace("P1.", "P2."))
    second["phase"].update(number=2, depends_on=[1])
    (folder / "02.yaml").write_text(yaml.safe_dump(second))
    publish_inputs(work, author)
    gh = FakeGhClient()
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)

    def refused(*args, **kwargs):
        raise FakeGhError("create refused")

    monkeypatch.setattr(gh, "create_issue", refused)
    code, out = _invoke(work, "apply", "old-plan", "--to", "cncd", "--yes", "--format", "json")
    assert code == 4, out
    doc = json.loads(out)["plans"][0]
    assert [f["mutation"] for f in doc["failures"]] == ["IssueCreate"]
    assert [m["kind"] for m in doc["not_attempted"]] == ["IssueCreate"]
    assert doc["not_attempted"][0]["phase_number"] == 2
    code, out = _invoke(work, "apply", "old-plan", "--to", "cncd", "--yes")
    assert "1 mutation(s) not attempted: create Issue on example/work for phase 2" in out, out


def test_a_capped_tracking_scan_refuses_before_any_create(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r6: a scan at its cap may hide an earlier create; it is never a miss."""
    from fr.commands import apply_cmd
    from fr.placement import dispatch_tracking

    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_reachability import quiet_inputs

    work, author = quiet_inputs(tmp_path, tracked=False)
    gh = FakeGhClient()
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    monkeypatch.setattr(dispatch_tracking, "_SCAN_LIMIT", 2)
    rows = [{"number": n, "body": ""} for n in (1, 2)]
    monkeypatch.setattr(gh, "scan_issue_bodies", lambda repo, limit: rows[:limit])
    before = git(work, "rev-parse", "origin/fr")
    code, out = _invoke(work, "apply", "old-plan", "--to", "cncd", "--yes")
    assert code and "incomplete tracking scan" in out, out
    assert not gh.attempted_mutations and git(work, "rev-parse", "origin/fr") == before


def test_apply_all_names_a_plan_awaiting_adoption(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r1: `--all` says which pushed plan waits for `fr run adopt`."""
    from fr.commands import apply_cmd

    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_reachability import SECOND, publish_inputs, quiet_inputs

    work, author = quiet_inputs(tmp_path)
    (author / SECOND / "feature.yaml").write_text("fr_schema: 1\n")
    publish_inputs(work, author)
    gh = FakeGhClient()
    gh.add_issue("example/work", 1)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    code, out = _invoke(work, "apply", "--all", "--to", "cncd")
    assert code == 0, out
    assert "2026-04-two waits for `fr run adopt`" in out, out
    assert not gh.attempted_mutations


def test_recovery_itself_can_lose_the_push(tmp_path: Path, monkeypatch) -> None:
    from fr.commands import apply_cmd
    from fr.git_policy import push

    from tests.unit.fakes import FakeGhClient, FakeGhError
    from tests.unit.test_reachability import FIRST, quiet_inputs

    work, author = quiet_inputs(tmp_path, tracked=False)
    gh = FakeGhClient()
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    args = ("apply", "old-plan", "--to", "cncd", "--yes")
    create = gh.create_issue

    def lost(*args, **kwargs):
        create(*args, **kwargs)
        raise FakeGhError("lost reply")

    def rejected(*args, **kwargs):
        raise push.PushRefusedError("lost push")

    with monkeypatch.context() as patch:
        patch.setattr(gh, "create_issue", lost)
        code, out = _invoke(work, *args)
        assert code and "lost reply" in out and "retry" in out
    with monkeypatch.context() as patch:
        patch.setattr(push, "_atomic_push", rejected)
        code, out = _invoke(work, *args)
        assert code and "lost push" in out and "retry" in out
    url = "https://github.com/example/work/issues/1"
    assert url in gh.issues["example/work", 1].body
    code, out = _invoke(work, *args)
    assert code == 0, out
    assert url in git(work, "show", f"origin/fr:{FIRST}/plans/job/01.yaml")
    assert len(gh.issues) == 1


def test_quiet_apply_publishes_then_fresh_bridge_dispatches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.commands import apply_cmd
    from fr.git_policy import push
    from fr_dispatch import discover_plans, tick

    from tests.unit.fakes import FakeGhClient
    from tests.unit.test_reachability import FIRST, quiet_inputs
    from tests.unit.test_tick_workitem import FakeRunner

    work, author = quiet_inputs(tmp_path, tracked=False)
    gh = FakeGhClient()
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    git(bridge, "clone", "-q", str(tmp_path / "origin.git"), "work")
    monkeypatch.setenv("FR_REPOS_DIR", str(bridge))
    checkout = bridge / "work"
    before = git(checkout, "worktree", "list")
    runner = FakeRunner()
    runner.name = "cncd"
    with monkeypatch.context() as patch:

        def rejected(*args, **kwargs):
            raise push.PushRefusedError("tracking push refused")

        patch.setattr(push, "_atomic_push", rejected)
        code, out = _invoke(work, "apply", "old-plan", "--to", "cncd", "--yes")
        assert code and "tracking push refused" in out and "retry" in out, out
        assert "no product checkout" not in out
    assert len(gh.issues) == 1
    assert discover_plans("example/work", gh, runner="cncd") == []
    code, out = _invoke(work, "apply", "--all", "--to", "cncd", "--yes")
    assert code == 0, out
    assert "no product checkout" not in out
    assert len(gh.issues) == 2
    assert all("runner:cncd" in issue.labels for issue in gh.issues.values())
    git(checkout, "fetch", "-q", "origin", "fr")
    assert "issues/1" in git(checkout, "show", f"origin/fr:{FIRST}/plans/job/01.yaml")
    plans = discover_plans("example/work", gh, runner="cncd")
    assert [p.meta.plan for p in plans] == ["old-plan", "2026-04-two--job"]
    for plan in plans:
        result = tick(plan, gh, runner)
        assert result.synced == 1 and not result.errors, result
    assert [i.tracking for i in runner.dispatched] == [
        f"https://github.com/example/work/issues/{n}" for n in (1, 2)
    ]
    assert discover_plans("example/work", gh, runner="cncd") == []
    assert git(checkout, "worktree", "list") == before
    assert git(checkout, "status", "--porcelain") == ""
    assert not (checkout / "docs").exists()


# --- p3-r6: a feature root records the branch that owns it -------------------------------


def _feature_file(fr_root: Path) -> FeatureFile:
    return parse_feature(git(fr_root, "show", f"HEAD:{feature_path('q')}/feature.yaml"))


def test_the_first_fr_commit_records_the_owning_branch(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    code, out = _invoke(
        state.worktree, "plan", "create", "--slug", "2026-11-12-q", "--target-repo", "derio-net/q"
    )
    assert code == 0, out
    fr_root = Path(os.environ["HOME"]) / ".cache" / "fr" / "worktrees" / "work" / "fr"
    assert _feature_file(fr_root).branch == "feat/q"


def test_the_first_fr_commit_records_the_base_the_branch_claimed_from(tmp_path: Path) -> None:
    """Review p5-r1: the base, beside the branch in the same file, is the branch's merge base
    with the default ref, so commits already there never count as the feature's."""
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    main = git(repo, "rev-parse", "origin/main").strip()
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    code, out = _invoke(
        state.worktree, "plan", "create", "--slug", "2026-11-12-q", "--target-repo", "derio-net/q"
    )
    assert code == 0, out
    fr_root = Path(os.environ["HOME"]) / ".cache" / "fr" / "worktrees" / "work" / "fr"
    assert _feature_file(fr_root).base == main
    first = git(fr_root, "log", "--format=%H", "--reverse", "origin/fr~1..fr").split()[0]
    names = git(fr_root, "show", "--name-only", "--format=", first).split()
    assert names == [f"{feature_path('q')}/feature.yaml"]


def test_a_directory_another_branch_has_is_never_taken(tmp_path: Path) -> None:
    """gh#1419 across clones: the other branch need not exist here, its `feature.yaml` does."""
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    fr_root = ensure_worktree(state.worktree)
    theirs = fr_root / feature_path("q") / "feature.yaml"
    theirs.parent.mkdir(parents=True)
    theirs.write_text(render_feature(FeatureFile(fr_schema=1, branch="feat__q")))
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "another clone's feature")
    assert space_for(state.worktree).feature == feature_id_of("q-2")
