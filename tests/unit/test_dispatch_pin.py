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
    merge_proposals(work, forge)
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
    merge_proposals(work, forge)
    assert tick(_old_plan(_discover(gh)), gh, runner).synced == 1


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d["state"]["steps"]["P1.T1.S1"].update(note="plan-edit note"),
        lambda d: d["state"]["steps"]["P1.T1.S1"].update(
            state="x", ticked_at="2026-12-19T10:00:00Z", note="done"
        ),
        lambda d: d["state"]["completion"].update(at="2026-12-19", note="plan-edit note"),
    ],
    ids=["step-note", "step-state", "completion"],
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


# --- review round 2 (orchestrator review of 24c72ff) -------------------------------------


def _authorized_and_dispatched_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path, FakeGhClient, object, FakeRunner]:
    """A pinned plan the bridge discovered and dispatched once; its issue is ready again."""
    from fr_dispatch import tick

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    plan = _old_plan(_discover(gh))
    runner = _runner()
    assert tick(plan, gh, runner).synced == 1
    gh.issues["example/work", 1].labels.discard("fr:synced")
    return work, author, gh, plan, runner


@pytest.mark.parametrize(
    "malformed",
    [
        lambda t: t.replace("fr_dispatch_pin: 1\n", "fr_dispatch_pin: true\n"),
        lambda t: t.replace("fr_dispatch_pin: 1\n", "fr_dispatch_pin: 1.0\n"),
        lambda t: t.replace("runner: cncd\n", "runner: other\nrunner: cncd\n"),
        lambda t: t.replace("phases:\n- 1\n", "phases:\n- true\n"),
    ],
    ids=["version-true", "version-float", "duplicate-key", "phase-bool"],
)
def test_a_malformed_pin_stops_the_next_tick(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, malformed
) -> None:
    """Review A: a pin that only a lenient loader reads is no authority."""
    from fr.placement.dispatch_pin import pin_path
    from fr_dispatch import tick

    work, author, gh, plan, runner = _authorized_and_dispatched_once(tmp_path, monkeypatch)
    pin = pin_for(work, PLAN)
    text = malformed(pin.text())
    assert text != pin.text()
    on_config(work, author, {pin_path(pin.feature, pin.plan): text})
    mutations = gh.attempted_mutations
    result = tick(plan, gh, runner)
    assert result.errors and "dispatch pin" in result.failures[0], result
    assert len(runner.dispatched) == 1 and gh.attempted_mutations == mutations


def test_a_progress_note_never_reaches_a_runner_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review A's positive control and B.2: progress written between discovery and tick
    dispatches, and every runner-facing payload holds the pinned bytes, not the note."""
    from fr_cncd.runner import build_ingest_payload
    from fr_dispatch import tick
    from fr_dispatch.item_graph import phase_payload

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    plan = _old_plan(_discover(gh))
    pinned_files = dict(plan.pinned.files)
    _edit_phase(author, lambda d: d["state"]["steps"]["P1.T1.S1"].update(note="progress only"))
    publish_inputs(work, author)
    runner = _runner()
    assert tick(plan, gh, runner).synced == 1
    (item,) = runner.dispatched
    sent, phase, issue = phase_payload(item)
    assert issue == 1
    assert phase.state.steps["P1.T1.S1"].note is None
    assert "progress only" not in sent.phase_texts[1]
    assert sent.snapshot is not None and dict(sent.snapshot.files) == pinned_files
    assert all("progress only" not in text for text in (sent.prose or "",))
    body = build_ingest_payload(item)
    assert body["files"] == pinned_files
    assert "progress only" not in str(body)


def test_retained_pinned_items_stay_reachable_across_progress_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review B.3: the pinned commit is immutable, so progress keeps a retained item
    reachable; a change of its execution inputs still refuses it."""
    from fr.workflow.shapes import FR_GOAL_PHASE_DISPATCH
    from fr_dispatch import build_items
    from fr_dispatch.reachability import check_reachable

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    items = build_items(FR_GOAL_PHASE_DISPATCH, _old_plan(_discover(gh)))
    _edit_phase(author, lambda d: d["state"]["steps"]["P1.T1.S1"].update(state="x"))
    publish_inputs(work, author)
    assert check_reachable(items, work) is None
    (author / FIRST / "spec.md").write_text("# Another spec\n")
    publish_inputs(work, author)
    refusal = check_reachable(items, work)
    assert refusal and f"{FIRST}/spec.md" in refusal


# --- B.1: tracking routing is bound to the pin ----------------------------------------


def _relink(author: Path, url: str, *, done: bool = False) -> None:
    def edit(doc: dict) -> None:
        doc["phase"]["tracking_issue"] = url
        if done:
            doc["state"]["completion"].update(at="2026-12-19", note="done")

    _edit_phase(author, edit)


@pytest.mark.parametrize(
    ("target", "copied_marker"),
    [("example/other", False), ("example/work", False), ("example/work", True)],
    ids=["cross-repo", "same-repo", "same-repo-copied-marker"],
)
def test_a_relinked_tracker_holds_the_plan_before_any_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str, copied_marker: bool
) -> None:
    from fr.render import dispatch_marker
    from fr_dispatch import tick

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    plan = _old_plan(_discover(gh))
    marker = dispatch_marker(plan, 1) if copied_marker else ""
    gh.add_issue(target, 9, labels={"fr:ready", "runner:cncd"}, body=f"x\n{marker}\n")
    _relink(author, f"https://github.com/{target}/issues/9")
    publish_inputs(work, author)
    failures: list[str] = []
    assert PLAN not in [p.meta.plan for p in _discover(gh, failures)]
    assert any("tracker" in f and "fr apply" in f for f in failures), failures
    mutations = gh.attempted_mutations
    runner = _runner()
    result = tick(plan, gh, runner)
    assert result.errors and "tracker" in result.failures[0], result
    assert not runner.dispatched and gh.attempted_mutations == mutations


def _two_phase_plan(work: Path, author: Path) -> None:
    folder = author / FIRST / "plans/job"
    second = yaml.safe_load((folder / "01.yaml").read_text().replace("P1.", "P2."))
    second["phase"].update(
        number=2, depends_on=[1], tracking_issue="https://github.com/example/work/issues/3"
    )
    (folder / "02.yaml").write_text(yaml.safe_dump(second))
    publish_inputs(work, author)


@pytest.mark.parametrize("relinked", [False, True], ids=["completed", "relinked"])
def test_a_relinked_predecessor_never_releases_its_dependant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, relinked: bool
) -> None:
    from fr_dispatch import tick

    work, author = quiet_inputs(tmp_path)
    _two_phase_plan(work, author)
    gh = FakeGhClient()
    gh.add_issue("example/work", 1, labels={"fr:in-progress"})
    gh.add_issue("example/work", 2, labels={"fr:ready"})
    gh.add_issue("example/work", 3, labels={"fr:blocked", "runner:cncd"})
    gh.add_issue("example/other", 7, state="CLOSED")
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    plan = _old_plan(_discover(gh))
    if relinked:  # the real predecessor still has an open PR; a closed decoy stands in
        gh.issues["example/work", 1].linked_prs.append(
            {"url": "https://github.com/example/work/pull/42", "state": "OPEN", "merged": False}
        )
        _relink(author, "https://github.com/example/other/issues/7", done=True)
    else:
        gh.issues["example/work", 1].state = "CLOSED"
        _edit_phase(author, lambda d: d["state"]["completion"].update(at="2026-12-19", note="done"))
    publish_inputs(work, author)
    runner = _runner()
    mutations = gh.attempted_mutations
    result = tick(plan, gh, runner)
    if relinked:
        assert result.errors and "tracker" in result.failures[0], result
        assert not runner.dispatched and gh.attempted_mutations == mutations
    else:
        assert result.synced == 1, result
        (item,) = runner.dispatched
        assert item.id.endswith("/phase/2") and item.payload["depends_on"] == (
            "example/work/2026-03-one/old-plan/phase/1",
        )


@pytest.mark.parametrize(
    ("repo", "login", "marked", "reason"),
    [
        ("example/work", "mallory", True, "authored by"),
        ("example/work", "operator", False, "marker"),
        ("example/other", "operator", True, "not in example/work"),
    ],
    ids=["foreign-author", "unmarked", "other-repo"],
)
def test_a_first_assignment_fr_cannot_prove_holds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    repo: str,
    login: str,
    marked: bool,
    reason: str,
) -> None:
    """A phase untracked at approval takes only a tracker fr created under the pin."""
    from fr.placement.dispatch import QuietPlans
    from fr.render import dispatch_marker
    from fr_dispatch import tick

    work, author = quiet_inputs(tmp_path, tracked=False)
    gh = FakeGhClient()
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    plan = QuietPlans(work).plan(Path(PLAN))
    marker = dispatch_marker(plan, 1) if marked else ""
    gh.add_issue(repo, 5, labels={"fr:ready", "runner:cncd"}, body=f"x\n{marker}\n")
    gh.issue_authors[repo, 5] = login
    _relink(author, f"https://github.com/{repo}/issues/5")
    publish_inputs(work, author)
    failures: list[str] = []
    assert PLAN not in [p.meta.plan for p in _discover(gh, failures)]
    assert any(reason in f for f in failures), failures
    runner = _runner()
    result = tick(QuietPlans(work).plan(Path(PLAN)), gh, runner)
    assert result.errors and reason in result.failures[0], result
    assert not runner.dispatched


def test_a_fresh_apply_repins_a_changed_assignment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A relink holds until `fr apply --yes` proposes a pin that names it and a reviewer
    merges it; the proposal itself touches no issue."""
    from fr.commands import apply_cmd
    from fr_dispatch import tick

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    gh.add_issue("example/work", 9, labels={"fr:ready", "runner:cncd"})
    _relink(author, "https://github.com/example/work/issues/9")
    publish_inputs(work, author)
    forge = pin_forge(monkeypatch)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    mutations = gh.attempted_mutations
    code, out = _invoke(work, "apply", PLAN, "--to", "cncd", "--yes")
    assert code == 2 and len(forge.opened) == 1, out
    assert gh.attempted_mutations == mutations
    head = forge.opened[0][0]
    proposed = git(work, "show", f"origin/{head}:.fr/dispatch-pins/2026-03-one--{PLAN}.yaml")
    assert "https://github.com/example/work/issues/9" in proposed
    merge_proposals(work, forge)
    runner = _runner()
    result = tick(_old_plan(_discover(gh)), gh, runner)
    assert result.synced == 1, result
    assert runner.dispatched[0].tracking == "https://github.com/example/work/issues/9"


# --- D: the apply lifecycle -----------------------------------------------------------


def _apply_json(work: Path) -> tuple[int, dict]:
    import json
    import os

    from fr.cli import app
    from typer.testing import CliRunner

    env = {**os.environ, "FR_REPO_ROOT": str(work), "FR_ISOLATION_TARGET": "worktree"}
    back = Path.cwd()
    os.chdir(work)
    try:
        result = CliRunner().invoke(
            app, ["apply", "--all", "--to", "cncd", "--yes", "--format", "json"], env=env
        )
    finally:
        os.chdir(back)
    return result.exit_code, json.loads(result.stdout)


@pytest.mark.parametrize("advance", ["merge-other", "unrelated"])
def test_an_open_proposal_is_reused_after_fr_config_moves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, advance: str
) -> None:
    """Review D(i): a pending proposal stays the same pull request when fr-config moves."""
    from fr.commands import apply_cmd

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    protect(monkeypatch, gh)
    forge = pin_forge(monkeypatch)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    code, out = _invoke(work, "apply", "--all", "--to", "cncd", "--yes")
    assert code == 2 and len(forge.opened) == 2, out
    if advance == "merge-other":
        merge_proposals(work, forge, 1)
    else:
        on_config(work, author, {".fr/unrelated.yaml": "x: 1\n"})
    code, out = _invoke(work, "apply", "--all", "--to", "cncd", "--yes")
    assert code == 2 and "non-fast-forward" not in out and "pull/2" in out, out
    assert len(forge.opened) == 2


def test_json_reports_every_plan_pending_failed_or_applied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review D(ii): `--format json --yes` names each plan's state, cause and pull request."""
    from fr.commands import apply_cmd

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    protect(monkeypatch, gh)
    forge = pin_forge(monkeypatch)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    code, doc = _apply_json(work)
    assert code == 2
    states = {p["plan"]: p for p in doc["plans"]}
    assert set(states) == {PLAN, "2026-04-two--job"}
    for entry in states.values():
        assert entry["state"] == "pending" and not entry["applied"]
        assert entry["pr"].startswith("https://example.invalid/pull/") and entry["cause"]
    merge_proposals(work, forge, 1)
    code, doc = _apply_json(work)
    states = {p["plan"]: p for p in doc["plans"]}
    assert code == 2
    assert states[PLAN]["state"] == "applied" and states[PLAN]["applied"]
    assert states["2026-04-two--job"]["state"] == "pending"
    (author / "features/2026-04/two/spec.md").write_text("# changed\n")
    publish_inputs(work, author)
    from fr.settings import SettingsError

    def down(*args: object, **kwargs: object) -> None:
        raise SettingsError("forge down")

    monkeypatch.setattr("fr.placement.dispatch_pin.propose", down)
    code, doc = _apply_json(work)
    states = {p["plan"]: p for p in doc["plans"]}
    assert code == 2 and states["2026-04-two--job"]["state"] == "failed"
    assert "forge down" in states["2026-04-two--job"]["cause"]


def test_progress_beyond_the_walk_limit_reuses_the_open_proposal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review D(iii): more progress commits than the bounded walk keep the one proposal."""
    from fr.commands import apply_cmd
    from fr.placement import dispatch_pin

    work, author = quiet_inputs(tmp_path)
    gh = FakeGhClient()
    _ready(gh)
    protect(monkeypatch, gh)
    forge = pin_forge(monkeypatch)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    monkeypatch.setattr(dispatch_pin, "_WALK_LIMIT", 2)
    args = ("apply", PLAN, "--to", "cncd", "--yes")
    assert _invoke(work, *args)[0] == 2
    for n in range(4):
        _edit_phase(author, lambda d, n=n: d["state"]["completion"].update(note=f"step {n}"))
        publish_inputs(work, author)
    code, out = _invoke(work, *args)
    assert code == 2 and "pull/1" in out, out
    assert len(forge.opened) == 1


# --- review round 3: a first assignment names the PINNED commit ------------------------


def _canonical_body(work: Path, commit: str) -> str:
    """The issue body `fr apply` renders for phase 1 of the plan pinned at *commit*."""
    from dataclasses import replace

    from fr.placement.dispatch import QuietPlans
    from fr.placement.dispatch_pin import _at
    from fr.render import render_body

    pushed = QuietPlans(work)
    plan = pushed.plan(Path(PLAN))
    assert plan.snapshot is not None
    plan = replace(plan, snapshot=replace(plan.snapshot, product="example/work"))
    pinned = replace(plan, pinned=_at(pushed, plan.snapshot, commit))
    return render_body(pinned.phases[0], pinned)


@pytest.mark.parametrize(
    "body",
    [
        "prior-revision",
        "prior-revision-canonical",
        "lone-marker",
        "plan-line-elsewhere",
    ],
)
def test_a_first_assignment_must_name_the_pinned_commit_in_its_header(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str
) -> None:
    """An issue fr made for an older pin, or one whose header is not the one apply renders
    for the pinned commit, never proves a phase untracked at approval."""
    from fr.placement.dispatch import QuietPlans
    from fr.render import dispatch_marker
    from fr_dispatch import tick

    work, author = quiet_inputs(tmp_path, tracked=False)
    prev = pin_for(work, PLAN)
    old = QuietPlans(work).plan(Path(PLAN))
    old_canonical = _canonical_body(work, prev.commit)
    (author / FIRST / "spec.md").write_text("# Real spec 1, revised\n")
    publish_inputs(work, author)
    gh = FakeGhClient()
    authorize_all(monkeypatch, work, author, gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    current = pin_for(work, PLAN)
    assert current.commit != prev.commit
    marker = dispatch_marker(old, 1)
    text = {
        "prior-revision": f"Old plan fr@{prev.commit}:{prev.directory}\n{marker}\n",
        "prior-revision-canonical": old_canonical,
        "lone-marker": f"x\n{marker}\n",
        "plan-line-elsewhere": (
            f"{marker}\n\n📋 Plan:   fr@{current.commit}:{current.directory}\n"
        ),
    }[body]
    gh.add_issue("example/work", 5, labels={"fr:ready", "runner:cncd"}, body=text)
    _relink(author, "https://github.com/example/work/issues/5")
    publish_inputs(work, author)
    mutations = gh.attempted_mutations
    runner = _runner()
    result = tick(QuietPlans(work).plan(Path(PLAN)), gh, runner)
    assert result.errors and "header" in result.failures[0], result
    assert not runner.dispatched and gh.attempted_mutations == mutations
    failures: list[str] = []
    assert PLAN not in [p.meta.plan for p in _discover(gh, failures)]
    assert any("header" in f for f in failures), failures


def test_an_apply_created_tracker_stays_bound_across_the_next_progress_apply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The legitimate first assignment: apply creates the issue under the merged pin, the
    bridge dispatches it, and a later apply after progress alone keeps it, with no new
    pin and no new issue."""
    from fr.commands import apply_cmd
    from fr_dispatch import tick

    work, author = quiet_inputs(tmp_path, tracked=False)
    gh = FakeGhClient()
    authorize_all(monkeypatch, work, author, gh)
    forge = pin_forge(monkeypatch)
    monkeypatch.setattr(apply_cmd, "_make_gh_client", lambda: gh)
    monkeypatch.setenv("FR_REPOS_DIR", str(tmp_path))
    args = ("apply", PLAN, "--to", "cncd", "--yes")
    code, out = _invoke(work, *args)
    assert code == 0 and len(gh.issues) == 1, out
    git(work, "fetch", "-q", "origin")
    runner = _runner()
    assert tick(_old_plan(_discover(gh)), gh, runner).synced == 1
    git(author, "pull", "-q", "--ff-only", "origin", "fr")
    _edit_phase(author, lambda d: d["state"]["steps"]["P1.T1.S1"].update(note="half way"))
    publish_inputs(work, author)
    from fr.placement.quiet import ensure_worktree

    git(ensure_worktree(work), "merge", "--ff-only", "-q", "origin/fr")
    code, out = _invoke(work, *args)
    assert code == 0, out
    assert not forge.opened and len(gh.issues) == 1
    failures: list[str] = []
    assert PLAN in [p.meta.plan for p in _discover(gh, failures)] or not failures, failures
    assert not [f for f in failures if PLAN in f], failures
