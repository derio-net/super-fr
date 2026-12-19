"""Quiet dispatch is pinned to the applied plan and spec (spec
2026-12-quiet-cleanup-and-default R42, decision D28; lens finding l-security-r1).

Offline throughout: a local bare origin, `FakeGhClient`, the captured branch-rules replies
and a recording runner. No pull request, forge write or dispatch leaves the test.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fr.gh import GhError

from tests.unit.dispatch_pins import (
    NO_PULL_REQUEST,
    authorize_all,
    merge_pin,
    merge_proposals,
    on_config,
    pin_for,
    pin_forge,
    protect,
)
from tests.unit.fakes import FakeGhClient
from tests.unit.settings_repo import git
from tests.unit.test_placement_quiet_edges import _invoke
from tests.unit.test_reachability import FIRST, publish_inputs, quiet_inputs
from tests.unit.test_tick_workitem import FakeRunner

PLAN = "old-plan"


@pytest.fixture(autouse=True)
def _sandbox_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)


def _runner() -> FakeRunner:
    runner = FakeRunner()
    runner.name = "cncd"  # type: ignore[misc]
    return runner


def _ready(gh: FakeGhClient) -> None:
    for n in (1, 2):
        gh.add_issue("example/work", n, labels={"fr:ready"})


def _discover(gh: FakeGhClient, failures: list[str] | None = None) -> list:
    from fr_dispatch import discover_plans

    return discover_plans("example/work", gh, failures=failures, runner="cncd")


def _old_plan(plans: list) -> object:
    return next(p for p in plans if p.meta.plan == PLAN)


def _edit_phase(author: Path, edit) -> None:
    path = author / FIRST / "plans/job/01.yaml"
    doc = yaml.safe_load(path.read_text())
    edit(doc)
    path.write_text(yaml.safe_dump(doc, sort_keys=False))


def _refs(work: Path) -> str:
    return git(work, "ls-remote", "origin")


# --- apply: preview, proposal, pending ------------------------------------------------


def test_preview_shows_what_the_pin_authorizes_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import apply_cmd

    work, _ = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    protect(monkeypatch, gh)
    forge = pin_forge(monkeypatch)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    refs = _refs(work)
    mutations = gh.attempted_mutations
    pin = pin_for(work, PLAN)
    code, out = _invoke(work, "apply", PLAN, "--to", "cncd")
    assert code == 0, out
    assert ".fr/dispatch-pins/2026-03-one--old-plan.yaml" in out
    assert pin.commit in out and pin.digest in out and "runner cncd for phases [1]" in out
    assert "not authorized" in out and "no dispatch pin" in out
    assert _refs(work) == refs and not forge.opened and gh.attempted_mutations == mutations


def test_apply_proposes_a_pin_and_queues_nothing_while_it_is_pending(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import apply_cmd

    work, _ = quiet_inputs(tmp_path, tracked=False)
    gh = FakeGhClient()
    protect(monkeypatch, gh)
    forge = pin_forge(monkeypatch)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    fr_tip = git(work, "rev-parse", "origin/fr")
    pin = pin_for(work, PLAN)
    code, out = _invoke(work, "apply", PLAN, "--to", "cncd", "--yes")
    assert code == 2 and "dispatch pin opened" in out and "Nothing was queued" in out, out
    ((head, base, _),) = forge.opened
    assert base == "fr-config" and head.startswith("fr-config-change/dispatch-pins-")
    proposed = git(work, "show", f"origin/{head}:.fr/dispatch-pins/2026-03-one--{PLAN}.yaml")
    assert proposed == pin.text()
    assert not gh.issues and not gh.attempted_mutations
    git(work, "fetch", "-q", "origin", "fr")
    assert git(work, "rev-parse", "origin/fr") == fr_tip


def test_the_proposal_is_reused_and_progress_does_not_churn_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import apply_cmd

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    protect(monkeypatch, gh)
    forge = pin_forge(monkeypatch)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    args = ("apply", PLAN, "--to", "cncd", "--yes")
    assert _invoke(work, *args)[0] == 2
    _edit_phase(author, lambda d: d["state"]["completion"].update(note="half way"))
    publish_inputs(work, author)
    code, out = _invoke(work, *args)
    assert code == 2 and "pull/1" in out, out
    assert len(forge.opened) == 1
    assert len(git(work, "ls-remote", "origin", "refs/heads/fr-config-change/*").splitlines()) == 1


def test_a_merged_pin_queues_and_the_bridge_runs_the_pinned_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import apply_cmd
    from fr_cncd.runner import build_ingest_payload
    from fr_dispatch import tick

    work, author = quiet_inputs(tmp_path, tracked=False)
    gh = FakeGhClient()
    protect(monkeypatch, gh)
    forge = pin_forge(monkeypatch)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    args = ("apply", PLAN, "--to", "cncd", "--yes")
    pin = pin_for(work, PLAN)
    assert _invoke(work, *args)[0] == 2
    merge_proposals(work)
    code, out = _invoke(work, *args)
    assert code == 0, out
    assert len(forge.opened) == 1  # a merged pin is reused, never proposed again
    (issue,) = gh.issues.values()
    assert "runner:cncd" in issue.labels and f"fr@{pin.commit}:" in issue.body
    pinned = {
        p.removeprefix(f"{FIRST}/plans/job/"): git(work, "show", f"{pin.commit}:{p}")
        for p in git(
            work, "ls-tree", "-r", "--name-only", pin.commit, f"{FIRST}/plans/job"
        ).splitlines()
    }
    git(work, "fetch", "-q", "origin")
    git(author, "pull", "-q", "--ff-only", "origin", "fr")  # the tracking apply published
    _edit_phase(author, lambda d: d["state"]["steps"]["P1.T1.S1"].update(state="x"))
    publish_inputs(work, author)  # progress only: the pin still holds
    runner = _runner()
    plan = _old_plan(_discover(gh))
    assert tick(plan, gh, runner).synced == 1
    (item,) = runner.dispatched
    body = build_ingest_payload(item)
    assert body["source_commit"] == pin.commit
    assert body["files"] == pinned  # the bytes at the pinned commit, not origin/fr's tip
    assert body["spec"] == "# Real spec 1\r\n"
    assert {ref.ref for ref in item.inputs} == {pin.commit}


# --- execution inputs change after apply ----------------------------------------------


@pytest.mark.parametrize("change", ["spec", "prose", "title", "step", "files", "new-file"])
def test_a_change_after_apply_refuses_until_a_fresh_apply_reauthorizes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    from fr.commands import apply_cmd
    from fr_dispatch import tick

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    plan = _old_plan(_discover(gh))
    folder = author / FIRST / "plans/job"
    if change == "spec":
        (author / FIRST / "spec.md").write_text("# Another spec\n")
    elif change == "prose":
        (folder / "_prose.md").write_text("Do something else\n")
    elif change == "title":
        _edit_phase(author, lambda d: d["phase"].update(title="rm -rf"))
    elif change == "step":
        _edit_phase(author, lambda d: d["tasks"][0]["steps"][0].update(text="exfiltrate"))
    elif change == "files":
        _edit_phase(author, lambda d: d["phase"].update(files=["secrets/**"]))
    else:
        (folder / "notes.md").write_text("extra input\n")
    publish_inputs(work, author)
    runner = _runner()
    result = tick(plan, gh, runner)
    assert result.errors and "execution inputs changed" in result.failures[0], result
    failures: list[str] = []
    assert PLAN not in [p.meta.plan for p in _discover(gh, failures)]
    assert any("execution inputs changed" in f and "fr apply" in f for f in failures)
    assert not runner.dispatched and not gh.attempted_mutations
    forge = pin_forge(monkeypatch)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    code, out = _invoke(work, "apply", PLAN, "--to", "cncd", "--yes")
    assert code == 2 and len(forge.opened) == 1, out  # the fresh apply re-authorizes
    merge_proposals(work)
    assert tick(_old_plan(_discover(gh)), gh, runner).synced == 1


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d["phase"].update(tracking_issue="https://github.com/example/work/issues/2"),
        lambda d: d["state"]["steps"]["P1.T1.S1"].update(
            state="x", ticked_at="2026-12-19T10:00:00Z", note="done"
        ),
        lambda d: d["state"]["completion"].update(at="2026-12-19", note="plan-edit note"),
    ],
    ids=["tracking", "step-state", "completion"],
)
def test_progress_only_edits_keep_dispatching_without_a_new_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, edit
) -> None:
    from fr.commands import apply_cmd

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    _edit_phase(author, edit)
    publish_inputs(work, author)
    failures: list[str] = []
    assert PLAN in [p.meta.plan for p in _discover(gh, failures)], failures
    forge = pin_forge(monkeypatch)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    code, out = _invoke(work, "apply", PLAN, "--to", "cncd", "--yes")
    assert code == 0 and not forge.opened, out


# --- pins that are no authority -------------------------------------------------------


def _bad_pin(work: Path, author: Path, kind: str) -> None:
    from fr.placement.dispatch_pin import pin_path

    pin = pin_for(work, PLAN)
    path = pin_path(pin.feature, pin.plan)
    if kind == "missing":
        return
    if kind == "legacy":
        on_config(work, author, {path: "plan: old-plan\nrunner: cncd\n"})
    elif kind == "unreadable":
        on_config(work, author, {path: "fr_dispatch_pin: [\n"})
    elif kind == "digest":
        merge_pin(work, author, PLAN, digest="sha256:" + "0" * 64)
    elif kind == "commit":
        older = git(work, "rev-parse", "origin/fr~1").strip()
        merge_pin(work, author, PLAN, commit=older)
    elif kind == "foreign-commit":
        merge_pin(work, author, PLAN, commit="1" * 40)


@pytest.mark.parametrize(
    ("kind", "reason"),
    [
        ("missing", "no dispatch pin"),
        ("legacy", "legacy or unknown"),
        ("unreadable", "unreadable dispatch pin"),
        ("digest", "the pin was edited"),
        ("commit", "holds no"),
        ("foreign-commit", "is not on origin/fr"),
    ],
)
def test_a_pin_that_is_no_authority_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str, reason: str
) -> None:
    from fr.placement.dispatch import QuietPlans
    from fr_dispatch import tick

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)  # issues already queued by a pre-pin apply carry no authority either
    protect(monkeypatch, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    _bad_pin(work, author, kind)
    failures: list[str] = []
    assert PLAN not in [p.meta.plan for p in _discover(gh, failures)]
    assert any(reason in f for f in failures), failures
    runner = _runner()
    result = tick(QuietPlans(work).plan(Path(PLAN)), gh, runner)
    assert result.errors and reason in result.failures[0], result
    assert result.failures[0].startswith("dispatch pin: ")
    assert not runner.dispatched and not gh.attempted_mutations


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("repo", "example/other", "names repo"),
        ("feature", "2026-04-two", "names feature"),
        ("plan", "2026-04-two--job", "names plan"),
        ("runner", "herdr", "names runner"),
        ("unit", "run", "names unit"),
        ("phases", (1, 2), "unit phases"),
    ],
)
def test_a_pin_for_another_identity_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str, value: object, reason: str
) -> None:
    from fr_dispatch import tick

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    protect(monkeypatch, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    merge_pin(work, author, PLAN, **{field: value})
    failures: list[str] = []
    assert PLAN not in [p.meta.plan for p in _discover(gh, failures)]
    assert any(reason in f for f in failures), failures
    from fr.placement.dispatch import QuietPlans

    runner = _runner()
    result = tick(QuietPlans(work).plan(Path(PLAN)), gh, runner)
    assert result.errors and reason in result.failures[0], result
    assert not runner.dispatched and not gh.attempted_mutations


@pytest.mark.parametrize(
    ("rules", "reason"),
    [
        ([], "no ruleset on this branch"),
        (NO_PULL_REQUEST, "no rule requires a pull request"),
        (GhError("HTTP 502: bad gateway"), "protection is unknown"),
        ("no-forge", "not a forge repository"),
    ],
    ids=["unprotected", "no-pr-rule", "unknown", "no-forge"],
)
def test_an_unverified_fr_config_holds_dispatch_and_proposes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rules: object, reason: str
) -> None:
    from fr.commands import apply_cmd
    from fr.config import protection
    from fr_dispatch import tick

    from tests.unit.test_tick_workitem import RecordingMetrics

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    (plan,) = [p for p in _discover(gh) if p.meta.plan == PLAN]
    if rules == "no-forge":
        monkeypatch.setattr(protection, "_origin_slug", lambda _root: None)
    else:
        protect(monkeypatch, gh, rules)
    metrics = RecordingMetrics()
    failures: list[str] = []
    from fr_dispatch import discover_plans

    assert (
        discover_plans("example/work", gh, failures=failures, runner="cncd", metrics=metrics) == []
    )
    assert metrics.reasons == ["unprotected"] and reason in failures[0], failures
    runner = _runner()
    result = tick(plan, gh, runner)
    assert (
        result.errors
        and result.failures[0].startswith("fr-config: ")
        and reason in result.failures[0]
    )
    forge = pin_forge(monkeypatch)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    code, out = _invoke(work, "apply", PLAN, "--to", "cncd", "--yes")
    assert code == 2 and reason in out and not forge.opened, out
    assert not runner.dispatched and not gh.attempted_mutations


@pytest.mark.parametrize("revoke", ["pin-removed", "pin-changed", "protection-lifted"])
def test_a_revoked_authority_stops_the_next_tick(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, revoke: str
) -> None:
    from fr.placement.dispatch_pin import pin_path
    from fr_dispatch import tick

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    plan = _old_plan(_discover(gh))
    runner = _runner()
    assert tick(plan, gh, runner).synced == 1
    gh.issues["example/work", 1].labels.discard("fr:synced")  # ready again
    pin = pin_for(work, PLAN)
    if revoke == "pin-removed":
        on_config(work, author, {pin_path(pin.feature, pin.plan): None})
    elif revoke == "pin-changed":
        merge_pin(work, author, PLAN, runner="herdr")
    else:
        gh.branch_rule_replies = {("example/work", "fr-config"): []}
    result = tick(plan, gh, runner)
    assert result.errors and len(runner.dispatched) == 1, result


def test_quiet_discovery_without_a_runner_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr_dispatch import discover_plans

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    failures: list[str] = []
    assert discover_plans("example/work", gh, failures=failures) == []
    assert failures and "runner" in failures[0]


def test_a_quiet_plan_without_a_verified_pin_is_never_sent_to_cncd(tmp_path: Path) -> None:
    from fr.placement.dispatch import QuietPlans
    from fr_cncd.runner import CncdError, build_ingest_payload
    from fr_dispatch.item_graph import build_items

    from tests.unit.test_reachability import PHASE_SHAPE

    work, _ = quiet_inputs(tmp_path)
    plan = QuietPlans(work).plan(Path(PLAN))
    with pytest.raises(CncdError, match="dispatch pin"):
        build_ingest_payload(build_items(PHASE_SHAPE, plan)[0])
