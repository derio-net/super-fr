"""The wave merge queue executor's decisions that read no git (spec
2026-11-19-wave-merge-queue R7, R20, R33, R35; Test Plan 12, 14, 25).

The `queue:` config block, the refusals of a repo that cannot run the queue, each
combination's checks under the required-checks rule, and when landings pause.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.triage.model import Batch, QueueBuiltEvent, QueueRecord, TriageConfig, parse_triage_config
from fr.triage.queue_exec import (
    gate_checks_of,
    landing_refusal,
    pause_landings,
    post_merge_owed,
    queue_config,
    queue_refusal,
    slot_check,
)
from fr.triage.wave_queue import QueueAction, QueueConfig, QueuePlan

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
REPO = "example-org/demo"


def _check(name: str, status: str = "completed", conclusion: str = "success") -> dict[str, Any]:
    return {"name": name, "workflow": "ci", "status": status, "conclusion": conclusion}


# ------------------------------------------------------------------ config


def test_the_queue_block_takes_the_specs_defaults() -> None:
    config, ignored = parse_triage_config({"queue": {"ci": "push"}})
    assert ignored == () and config.queue is not None
    assert queue_config(config.queue) == QueueConfig(
        ci="push", depth=2, land="push", check_wait_minutes=60, release="none",
        release_program=(), release_owed_hours=24, stall_hours=4, release_stated=False,
    )  # fmt: skip
    assert TriageConfig().queue is None  # no block: the repo is not driven by the queue


def test_the_queue_block_reads_every_key() -> None:
    block = {"ci": "none", "depth": 3, "land": "merge", "check_wait_minutes": 5,
             "release": "train", "release_program": ["python3", "scripts/release_program.py"],
             "release_owed_hours": 2, "stall_hours": 1}  # fmt: skip
    config, _ = parse_triage_config({"queue": block})
    assert config.queue is not None
    want = {**block, "release_program": ("python3", "scripts/release_program.py")}
    assert queue_config(config.queue) == QueueConfig(**want)  # type: ignore[arg-type]


@pytest.mark.parametrize("bad", [{"depth": 0}, {"land": "rebase"}, {"ci": "pull"}, {"x": 1}])
def test_a_bad_queue_block_is_refused(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        parse_triage_config({"queue": {"ci": "push", **bad}})


# ------------------------------------------------------------------ refusals (R7, R20)


def test_a_missing_queue_ci_refuses_the_queue_naming_the_line_to_add() -> None:
    config, _ = parse_triage_config({"queue": {"depth": 2}})
    assert config.queue is not None
    why = queue_refusal(config.queue, ci_none=False)
    assert why is not None and "queue.ci" in why and "ci: push" in why
    assert "fr-queue/**" in why


def test_queue_ci_none_is_refused_where_services_report_ci() -> None:
    config, _ = parse_triage_config({"queue": {"ci": "none"}})
    assert config.queue is not None
    why = queue_refusal(config.queue, ci_none=False)
    assert why is not None and "ci none" in why
    assert queue_refusal(config.queue, ci_none=True) is None


def test_retired_workflow_config_parses_but_holds_the_queue() -> None:
    config, _ = parse_triage_config({"queue": {"ci": "push", "release": "workflow"}})
    assert config.queue is not None
    why = queue_refusal(config.queue, ci_none=False)
    assert why is not None
    assert "queue.release: workflow" in why and "release: train" in why and "release: none" in why


def test_queue_ci_push_is_accepted() -> None:
    config, _ = parse_triage_config({"queue": {"ci": "push"}})
    assert config.queue is not None and queue_refusal(config.queue, ci_none=False) is None


def test_land_merge_with_a_version_block_is_refused_naming_both() -> None:
    """p3-r2: under `land: merge` the forge merges each PR's own head, which never carries
    the reserved version slot the tested combination does (R4, R6), so `main`'s tree could
    never equal it (R11): the pair is refused up front, naming both settings."""
    config, _ = parse_triage_config({"queue": {"ci": "push", "land": "merge"}})
    assert config.queue is not None
    why = queue_refusal(config.queue, ci_none=False, versioned=True)
    assert why is not None and "queue.land: merge" in why and "version:" in why
    assert "queue.land: push" in why  # what to do instead
    assert queue_refusal(config.queue, ci_none=False, versioned=False) is None
    push, _ = parse_triage_config({"queue": {"ci": "push"}})
    assert push.queue is not None
    assert queue_refusal(push.queue, ci_none=False, versioned=True) is None


# ------------------------------------------------------------------ slot checks (R7)


def test_a_combinations_verdict_reads_the_required_checks_only() -> None:
    checks = [_check("test"), _check("lint", conclusion="failure")]
    verdict, needs = slot_check(checks, ["test"], built_at=NOW, now=NOW, wait_minutes=60)
    assert verdict.verdict == "green" and needs == ()
    verdict, _ = slot_check(checks, ["test", "lint"], built_at=NOW, now=NOW, wait_minutes=60)
    assert verdict.verdict == "failing" and verdict.failing == ("lint",)
    running = [_check("test", status="in_progress", conclusion="")]
    assert slot_check(running, ["test"], built_at=NOW, now=NOW, wait_minutes=60)[0].verdict == (
        "pending"
    )


def test_with_no_required_names_every_check_counts_and_none_is_pending() -> None:
    assert slot_check([], [], built_at=NOW, now=NOW, wait_minutes=60)[0].verdict == "pending"
    failing = [_check("x", conclusion="failure")]
    assert slot_check(failing, [], built_at=NOW, now=NOW, wait_minutes=60)[0].verdict == "failing"
    assert slot_check([_check("x")], [], built_at=NOW, now=NOW, wait_minutes=60)[0].verdict == (
        "green"
    )


def test_a_required_check_that_never_reported_is_a_need_after_the_wait() -> None:
    early = slot_check([_check("test")], ["test", "acceptance"], built_at=NOW, now=NOW,
                       wait_minutes=60)  # fmt: skip
    assert early[0].verdict == "pending" and early[1] == ()
    late = slot_check([_check("test")], ["test", "acceptance"], built_at=NOW,
                      now=NOW + timedelta(minutes=61), wait_minutes=60)  # fmt: skip
    assert late[0].verdict == "pending"
    assert late[1] == ("acceptance",)


def test_gate_checks_of_reads_the_ci_yaml_names() -> None:
    assert gate_checks_of("gate_checks: [ci-ok, docs]\n") == ["ci-ok", "docs"]
    assert gate_checks_of(None) is None
    assert gate_checks_of("tests: ci\n") is None


# ------------------------------------------------------------------ post_merge (R33)


def _batch(bid: str, *events: dict[str, Any]) -> Batch:
    return Batch.model_validate({
        "id": bid, "title": bid, "ids": [f"demo#{len(bid)}"], "wave": 1,
        "events": [{"kind": "dispatch", "at": "2026-11-20T09:00:00Z", "runner": "fake",
                    "handle": "h", "branch": f"feat/batch-{bid}"}, *events],
    })  # fmt: skip


def _record(*events: dict[str, Any]) -> QueueRecord:
    return QueueRecord.model_validate(
        {"repo": REPO, "scope": "s", "base": "m" * 40, "events": list(events)}
    )


LAND = {"kind": "queue_land", "at": "2026-11-20T11:00:00Z", "main": "t" * 40,
        "entries": [{"batch": "a"}, {"batch": "b"}]}  # fmt: skip


def test_post_merge_is_owed_for_the_last_landing_until_every_batch_recorded_it() -> None:
    record = _record({"kind": "queue_open", "at": "2026-11-20T10:00:00Z"}, LAND)
    done = {"kind": "post_merge", "at": "2026-11-20T11:05:00Z"}
    assert post_merge_owed(record, [_batch("a"), _batch("b")]) == ("a", "b")
    assert post_merge_owed(record, [_batch("a", done), _batch("b", done)]) == ()
    stale = {"kind": "post_merge", "at": "2026-11-20T10:30:00Z"}  # before this landing
    assert post_merge_owed(record, [_batch("a", stale), _batch("b", done)]) == ("a",)
    assert post_merge_owed(_record({"kind": "queue_open", "at": "2026-11-20T10:00:00Z"}),
                           []) == ()  # fmt: skip


def test_pausing_strips_the_landing_and_says_why_with_a_need() -> None:
    plan = QueuePlan(REPO, (
        QueueAction("queue-land", REPO, "land a", entries=("a",), sha="t"),
        QueueAction("queue-build", REPO, "build c", entries=("c",), slots=(1,)),
    ))  # fmt: skip
    paused = pause_landings(plan, "post_merge failed: boom")
    assert [a.kind for a in paused.actions] == ["queue-build", "queue-need"]
    assert "post_merge failed: boom" in paused.actions[-1].detail
    assert pause_landings(plan, None) is plan


@pytest.mark.parametrize(
    ("conclusion", "state"),
    [("cancelled", "pending"), ("CANCELLED", "pending"), ("stale", "fail"),
     ("timed_out", "fail"), ("success", "pass"), ("skipped", "pass")],
)  # fmt: skip
def test_a_combinations_check_state_reads_cancelled_as_pending(conclusion: str, state: str) -> None:
    """Spec 2026-11-24-ci-economy R3."""
    from fr.triage.queue_exec import _state

    assert _state(_check("test", conclusion=conclusion)) == state


def test_a_cancelled_required_check_is_pending_and_late_after_the_wait() -> None:
    """Spec 2026-11-24-ci-economy R4: a cancelled required check no newer run replaces is
    reported like one that never reported."""
    checks = [_check("test"), _check("acceptance", conclusion="cancelled")]
    early = slot_check(checks, ["test", "acceptance"], built_at=NOW,
                       now=NOW + timedelta(minutes=59), wait_minutes=60)  # fmt: skip
    assert early[0].verdict == "pending" and early[1] == ()
    late = slot_check(checks, ["test", "acceptance"], built_at=NOW,
                      now=NOW + timedelta(minutes=60), wait_minutes=60)  # fmt: skip
    assert late[0].verdict == "pending" and late[1] == ("acceptance",)


def test_a_cancelled_check_replaced_by_a_newer_run_reads_as_the_newer_run() -> None:
    """R4: only a cancelled run that no newer run replaces stays pending."""
    checks = [_check("test", conclusion="cancelled"), _check("test")]
    for required in (["test"], []):
        verdict, late = slot_check(checks, required, built_at=NOW,
                                   now=NOW + timedelta(minutes=61), wait_minutes=60)  # fmt: skip
        assert verdict.verdict == "green" and late == ()
    failed = [_check("test", conclusion="cancelled"), _check("test", conclusion="failure")]
    assert slot_check(failed, ["test"], built_at=NOW, now=NOW, wait_minutes=60)[0].failing == (
        "test",
    )


def test_a_same_named_check_of_another_workflow_replaces_no_cancel() -> None:
    """Review p1-r4: `commit_checks` keeps the latest run per (workflow, name), so a
    cancelled run is replaced only by a run of its own workflow."""
    other = {"name": "test", "workflow": "other", "status": "completed", "conclusion": "success"}
    checks = [_check("test", conclusion="cancelled"), other]
    verdict, late = slot_check(checks, ["test"], built_at=NOW,
                               now=NOW + timedelta(minutes=61), wait_minutes=60)  # fmt: skip
    assert verdict.verdict == "pending" and late == ("test",)


def test_with_no_required_checks_a_cancelled_check_is_late_after_the_wait() -> None:
    checks = [_check("x"), _check("y", conclusion="cancelled")]
    early = slot_check(checks, [], built_at=NOW, now=NOW, wait_minutes=60)
    assert early[0].verdict == "pending" and early[1] == ()
    late = slot_check(checks, [], built_at=NOW, now=NOW + timedelta(minutes=61), wait_minutes=60)
    assert late[0].verdict == "pending" and late[1] == ("y",)


def test_the_need_for_a_cancelled_check_says_it_was_cancelled() -> None:
    """R4: a cancelled check is reported late, worded as cancelled rather than as a
    workflow that does not run on the queue's pushes."""
    from fr.triage.queue_exec import read_slots

    built = {"kind": "queue_built", "at": "2026-11-20T10:00:00Z", "slot": 1,
             "sha": "c" * 40, "entry": {"batch": "a"}, "head": "h" * 40, "patch_id": "p",
             "base": "m" * 40}  # fmt: skip
    record = _record({"kind": "queue_open", "at": "2026-11-20T09:00:00Z"}, built)

    class Forge:
        def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
            return [_check("test", conclusion="cancelled")]

        def required_check_names(self, repo: str, base: str) -> list[str]:
            return []

    out, needs, _ = read_slots(Forge(), REPO, record, ["test", "docs"], now=NOW, wait_minutes=60)
    assert out["c" * 40].verdict == "pending"
    assert len(needs) == 2
    cancelled = next(n for n in needs if "test" in n)
    assert "cancelled" in cancelled and "fr-queue/**" not in cancelled
    missing = next(n for n in needs if "docs" in n)
    assert "did not report" in missing and "fr-queue/**" in missing


def test_the_need_for_a_slot_the_forge_never_received_names_the_push() -> None:
    """Its push was refused, so no workflow could run: the wait must not blame one."""
    from fr.gh import GhError
    from fr.triage.queue_exec import read_slots

    class Forge:
        def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
            raise GhError(f"gh: No commit found for SHA: {sha} (HTTP 422)")

        def required_check_names(self, repo: str, base: str) -> list[str]:
            return []

    built = {"kind": "queue_built", "at": "2026-11-20T10:00:00Z", "slot": 1,
             "sha": "c" * 40, "entry": {"batch": "a"}, "head": "h" * 40, "patch_id": "p",
             "base": "m" * 40}  # fmt: skip
    record = _record({"kind": "queue_open", "at": "2026-11-20T09:00:00Z"}, built)
    at = datetime(2026, 11, 20, 10, tzinfo=UTC)
    for required in (["test"], []):
        for waited, said in ((59, 0), (60, 1)):
            now = at + timedelta(minutes=waited)
            out, needs, _ = read_slots(Forge(), REPO, record, required, now=now, wait_minutes=60)
            assert out["c" * 40].verdict == "pending" and len(needs) == said
            assert all("slot 1" in n and "push did not go through" in n for n in needs)
            assert not any("workflow" in n for n in needs)


def test_a_slot_pushed_late_waits_for_its_checks_from_that_push() -> None:
    """No CI could run before it, so the build's own hour blames no workflow."""
    from fr.triage.queue_exec import read_slots
    from fr.triage.queue_facts import PUSHED

    pushed = {"kind": "queue_wait", "at": "2026-11-20T11:01:00Z", "sha": PUSHED + "c" * 40}
    record = _record(_OPEN, {**_BUILT, "at": "2026-11-20T10:00:00Z"}, pushed)
    at = datetime(2026, 11, 20, 11, 1, tzinfo=UTC)
    for waited, said in ((1, 0), (60, 1)):
        now = at + timedelta(minutes=waited)
        _, needs, _ = read_slots(_ChecksOf([]), REPO, record, ["test"], now=now, wait_minutes=60)
        assert len(needs) == said, needs


# ------------------------------------------------------------------ landing method (R2)


@pytest.mark.parametrize("method", ["squash", "rebase"])
def test_a_push_landing_refuses_a_method_github_closes_unmerged(method: str) -> None:
    text = landing_refusal(
        "push", method, source="the forge's default", allowed={"merge", "squash", "rebase"}
    )
    assert text is not None
    assert method in text and "the forge's default" in text and "unmerged" in text
    assert "merge_method: merge" in text and "queue.land: merge" in text


def test_a_squash_only_repo_is_told_to_allow_merge_commits() -> None:
    text = landing_refusal("push", "squash", source="the one allowed method", allowed={"squash"})
    assert text is not None
    assert "merge commits" in text and "queue.land: merge" in text
    assert "merge_method: merge" not in text


@pytest.mark.parametrize(
    ("land", "method"), [("push", "merge"), ("merge", "squash"), ("merge", "rebase")]
)
def test_every_other_landing_and_method_is_allowed(land: str, method: str) -> None:
    assert landing_refusal(land, method, source="--method", allowed={"merge", "squash"}) is None


# ----------------------------------------------- the owed hand-back before an eject (R8)


def _eject_ports(calls: list[str], *, owe: bool = True, hand_back: bool = True) -> Any:
    from fr.triage.queue_exec import QueuePorts

    def record(event: Any, **_: Any) -> None:
        calls.append(event.kind)

    def owed(action: QueueAction) -> None:
        calls.append(f"owe:{action.reason}")

    def back(action: QueueAction) -> str:
        calls.append("hand_back")
        return "handed back"

    return QueuePorts(
        checkout=None, client=None, repo=REPO, scope="s", default="main", method="squash",  # type: ignore[arg-type]
        version=None, config=QueueConfig(), scratch=None,  # type: ignore[arg-type]
        record=record, entry_of=lambda key: None, pr_of=lambda key: None,
        hand_back=back if hand_back else None, owe=owed if owe else None,
        now=lambda: NOW,
    )  # fmt: skip


def _eject_action(reason: str, decision: str = "handback") -> QueueAction:
    return QueueAction(
        kind="queue-eject", repo=REPO, detail="eject b: x", entries=("b",), head="a" * 40,
        reason=reason, decision=decision, batch="b",
    )  # fmt: skip


def _eject(ports: Any, action: QueueAction) -> str:
    from fr.triage.queue_exec import QueueExecutor

    return QueueExecutor(ports)._eject(action, QueueRecord(repo=REPO, scope="s", base="b0"))


@pytest.mark.parametrize("reason", ["conflict", "red"])
def test_a_conflict_or_red_eject_owes_the_handback_before_it_records_the_eject(
    reason: str,
) -> None:
    calls: list[str] = []
    _eject(_eject_ports(calls), _eject_action(reason))
    assert calls == [f"owe:{reason}", "queue_eject", "hand_back"]


@pytest.mark.parametrize(
    "reason,decision,owe",
    [
        ("red", "skip", True),  # the decision is skip: nothing is owed
        ("conflict", "skip", True),
        ("operator", "handback", True),  # an operator eject sends nothing
        ("red", "handback", False),  # no owe port
    ],
)
def test_an_eject_that_owes_nothing_calls_no_owe(reason: str, decision: str, owe: bool) -> None:
    calls: list[str] = []
    _eject(_eject_ports(calls, owe=owe), _eject_action(reason, decision))
    assert not [c for c in calls if c.startswith("owe:")]
    assert "queue_eject" in calls


def test_an_owe_that_raises_stops_the_eject_before_anything_is_recorded_or_sent() -> None:
    """l-tests-r5: the owed event is the eject's first write. When it cannot be written the
    error reaches the caller (the pass fails and the next one plans the eject again): no
    `queue_eject` is recorded and no hand-back is sent, so the eject is never half-done."""
    calls: list[str] = []
    ports = _eject_ports(calls)

    def refused(action: QueueAction) -> None:
        calls.append("owe")
        raise OSError("judgements.yaml is read-only")

    ports = replace(ports, owe=refused)
    with pytest.raises(OSError, match="read-only"):
        _eject(ports, _eject_action("red"))
    assert calls == ["owe"]


# ------------------------------------------ the landing read-back settles (queue-followups-2 R4)


class _ViewForge:
    """A forge whose `pr_view` answers each PR from a script of states, one per read."""

    def __init__(self, script: dict[int, list[str]]) -> None:
        self.script = {n: list(s) for n, s in script.items()}
        self.reads: list[int] = []

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        self.reads.append(number)
        states = self.script[number]
        return {"state": states.pop(0) if len(states) > 1 else states[0]}


def test_a_landing_rereads_a_pr_the_forge_marks_merged_late() -> None:
    from fr.triage.queue_exec import settled_read_back

    forge = _ViewForge({7: ["OPEN", "MERGED"]})
    slept: list[float] = []
    unmerged, unread = settled_read_back(forge, REPO, [7], sleep=slept.append)
    assert unmerged == () and unread == {}
    assert slept == [2.0] and forge.reads == [7, 7]


def test_a_pr_still_unmerged_after_three_reads_is_not_yet_marked_merged() -> None:
    from fr.triage.queue_exec import settled_read_back

    forge = _ViewForge({7: ["OPEN"], 8: ["MERGED"]})
    slept: list[float] = []
    unmerged, unread = settled_read_back(forge, REPO, [7, 8], sleep=slept.append)
    assert unmerged == (7,) and unread == {}
    assert slept == [2.0, 2.0] and forge.reads == [7, 8, 7, 7]


def test_the_land_line_says_not_yet_marked_merged_never_the_forge_did_not_mark() -> None:
    from types import SimpleNamespace

    from fr.triage import queue_exec
    from fr.triage.queue_exec import LandResult, QueueExecutor, QueuePorts

    forge = _ViewForge({7: ["OPEN"]})
    slept: list[float] = []
    landing = SimpleNamespace(pr=7, key="b", ref=SimpleNamespace(batch="b"))
    ports = QueuePorts(
        checkout=None, client=forge, repo=REPO, scope="s", default="main", method="squash",  # type: ignore[arg-type]
        version=None, config=QueueConfig(land="merge"), scratch=None,  # type: ignore[arg-type]
        record=lambda e, **k: None, entry_of=lambda key: None, pr_of=lambda key: None,
        now=lambda: NOW, sleep=slept.append,
    )  # fmt: skip
    ex = QueueExecutor(ports)
    orig = (queue_exec.landings_from, queue_exec.land_merge)
    queue_exec.landings_from = lambda *a, **k: [landing]  # type: ignore[assignment]
    queue_exec.land_merge = lambda *a, **k: LandResult("landed", main="m" * 40)  # type: ignore[assignment]
    try:
        _, said = ex._land(
            QueueAction(kind="queue-land", repo=REPO, detail="", sha="s" * 40),
            QueueRecord(repo=REPO, scope="s", base="b0"),
        )
    finally:
        queue_exec.landings_from, queue_exec.land_merge = orig  # type: ignore[assignment]
    assert "#7 not yet marked merged (read again on a later pass)" in said
    assert "the forge did not mark" not in said
    assert slept == [2.0, 2.0]


class _FlakyForge(_ViewForge):
    """`_ViewForge`, except a script state `ERROR` raises a forge error on that read."""

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        from fr.gh import GhError

        view = super().pr_view(repo, number)
        if view["state"] == "ERROR":
            raise GhError("HTTP 502", returncode=1)
        return view


def test_a_pr_unreadable_on_the_first_read_is_unread_and_never_read_again() -> None:
    """l-tests-r2: an unreadable PR is no unmerged one: it is not re-read, and the others
    settle as usual."""
    from fr.triage.queue_exec import settled_read_back

    forge = _FlakyForge({7: ["ERROR"], 8: ["OPEN", "MERGED"]})
    slept: list[float] = []
    unmerged, unread = settled_read_back(forge, REPO, [7, 8], sleep=slept.append)
    assert unmerged == () and unread == {7: "HTTP 502"}
    assert forge.reads == [7, 8, 8] and slept == [2.0]


def test_a_pr_open_then_unreadable_on_a_later_read_is_unread_not_unmerged() -> None:
    from fr.triage.queue_exec import settled_read_back

    forge = _FlakyForge({7: ["OPEN", "ERROR"]})
    slept: list[float] = []
    unmerged, unread = settled_read_back(forge, REPO, [7], sleep=slept.append)
    assert unmerged == () and unread == {7: "HTTP 502"}
    assert forge.reads == [7, 7] and slept == [2.0]


def test_the_land_line_says_could_not_read_an_unreadable_pr() -> None:
    from types import SimpleNamespace

    from fr.triage import queue_exec
    from fr.triage.queue_exec import LandResult, QueueExecutor, QueuePorts

    forge = _FlakyForge({7: ["OPEN", "ERROR"], 8: ["ERROR"]})
    landings = [SimpleNamespace(pr=n, key=f"b{n}", ref=SimpleNamespace(batch=f"b{n}"))
                for n in (7, 8)]  # fmt: skip
    ports = QueuePorts(
        checkout=None, client=forge, repo=REPO, scope="s", default="main", method="squash",  # type: ignore[arg-type]
        version=None, config=QueueConfig(land="merge"), scratch=None,  # type: ignore[arg-type]
        record=lambda e, **k: None, entry_of=lambda key: None, pr_of=lambda key: None,
        now=lambda: NOW, sleep=lambda s: None,
    )  # fmt: skip
    ex = QueueExecutor(ports)
    orig = (queue_exec.landings_from, queue_exec.land_merge)
    queue_exec.landings_from = lambda *a, **k: landings  # type: ignore[assignment]
    queue_exec.land_merge = lambda *a, **k: LandResult("landed", main="m" * 40)  # type: ignore[assignment]
    try:
        _, said = ex._land(
            QueueAction(kind="queue-land", repo=REPO, detail="", sha="s" * 40),
            QueueRecord(repo=REPO, scope="s", base="b0"),
        )
    finally:
        queue_exec.landings_from, queue_exec.land_merge = orig  # type: ignore[assignment]
    assert "; could not read #7, #8 (read again on a later pass)" in said
    assert "not yet marked merged" not in said and "did not mark" not in said


# ------------------------------------------------------------------ merge-ref witness (R9)


_BUILT = {"kind": "queue_built", "at": "2026-11-20T10:00:00Z", "slot": 1, "sha": "c" * 40,
          "entry": {"batch": "a"}, "head": "h" * 40, "patch_id": "p",
          "base": "m" * 40}  # fmt: skip
_OPEN = {"kind": "queue_open", "at": "2026-11-20T09:00:00Z"}
_TRUSTED = {"kind": "queue_trusted", "at": "2026-11-20T10:30:00Z", "slot": 1, "sha": "c" * 40,
            "tree": "t" * 40, "source": "s" * 40, "head": "h" * 40, "base": "m" * 40,
            "since": "2026-11-20T09:00:00Z", "checks": ["test"]}  # fmt: skip


class _ChecksOf:
    def __init__(self, checks: list[dict[str, Any]]) -> None:
        self.checks = checks

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        return self.checks

    def required_check_names(self, repo: str, base: str) -> list[str]:
        return []


def _proof() -> Any:
    from fr.triage.queue_trust import Proof

    return Proof(source="s" * 40, tree="t" * 40, since=NOW, checks=("test",))


def test_read_slots_reads_a_proven_pending_combination_green_and_returns_the_proof() -> None:
    from fr.triage.queue_exec import read_slots

    record = _record(_OPEN, _BUILT)
    asked: list[str] = []

    def prove(combo: Any) -> Any:
        asked.append(combo.sha)
        return _proof()

    forge = _ChecksOf([_check("test", status="in_progress", conclusion="")])
    out, _needs, proofs = read_slots(forge, REPO, record, ["test"], now=NOW, wait_minutes=60,
                                     prove=prove)  # fmt: skip
    assert out["c" * 40].verdict == "green"
    assert proofs == {"c" * 40: _proof()} and asked == ["c" * 40]


def test_read_slots_without_prove_keeps_a_pending_combination_pending() -> None:
    from fr.triage.queue_exec import read_slots

    forge = _ChecksOf([_check("test", status="in_progress", conclusion="")])
    out, _needs, proofs = read_slots(forge, REPO, _record(_OPEN, _BUILT), ["test"], now=NOW,
                                     wait_minutes=60)  # fmt: skip
    assert out["c" * 40].verdict == "pending" and proofs == {}


@pytest.mark.parametrize("conclusion", ["success", "failure"])
def test_a_combination_whose_own_checks_settled_is_never_proven(conclusion: str) -> None:
    from fr.triage.queue_exec import read_slots

    def prove(combo: Any) -> Any:
        raise AssertionError("a settled combination is not proven")

    forge = _ChecksOf([_check("test", conclusion=conclusion)])
    out, _needs, proofs = read_slots(forge, REPO, _record(_OPEN, _BUILT), ["test"], now=NOW,
                                     wait_minutes=60, prove=prove)  # fmt: skip
    assert out["c" * 40].verdict == ("green" if conclusion == "success" else "failing")
    assert proofs == {}


def test_a_planted_queue_trusted_event_whose_proof_fails_leaves_the_slot_pending() -> None:
    """l-security-r2: the state branch is unprotected and `state import` writes it, so a
    `queue_trusted` event alone never makes a slot green: the slot is proven again every
    pass, and a proof that fails leaves it pending."""
    from fr.triage.queue_exec import read_slots

    record = _record(_OPEN, _BUILT, _TRUSTED)
    forge = _ChecksOf([_check("test", status="in_progress", conclusion="")])
    out, _needs, proofs = read_slots(forge, REPO, record, ["test"], now=NOW, wait_minutes=60,
                                     prove=lambda combo: None)  # fmt: skip
    assert out["c" * 40].verdict == "pending" and proofs == {}
    # with no prove callback at all (plan mode, or the witness off)
    out, _needs, _ = read_slots(forge, REPO, record, ["test"], now=NOW, wait_minutes=60)
    assert out["c" * 40].verdict == "pending"


def test_a_recorded_combination_proven_again_is_green_with_no_second_event() -> None:
    """The event is an audit record, written once: a slot it already records that proves
    again this pass reads green and returns no new proof to record."""
    from fr.triage.queue_exec import read_slots

    asked: list[str] = []

    def prove(combo: Any) -> Any:
        asked.append(combo.sha)
        return _proof()

    record = _record(_OPEN, _BUILT, _TRUSTED)
    forge = _ChecksOf([_check("test", status="in_progress", conclusion="")])
    out, _needs, proofs = read_slots(forge, REPO, record, ["test"], now=NOW, wait_minutes=60,
                                     prove=prove)  # fmt: skip
    assert out["c" * 40].verdict == "green" and proofs == {} and asked == ["c" * 40]


def test_a_trusted_combination_whose_own_checks_fail_is_failing() -> None:
    from fr.triage.queue_exec import read_slots

    record = _record(_OPEN, _BUILT, _TRUSTED)
    forge = _ChecksOf([_check("test", conclusion="failure")])
    out, _needs, _ = read_slots(forge, REPO, record, ["test"], now=NOW, wait_minutes=60,
                                prove=lambda combo: _proof())  # fmt: skip
    assert out["c" * 40].verdict == "failing"


def test_a_trusted_event_for_another_combination_proves_nothing() -> None:
    from fr.triage.queue_exec import read_slots

    record = _record(_OPEN, _BUILT, {**_TRUSTED, "sha": "x" * 40})
    forge = _ChecksOf([_check("test", status="in_progress", conclusion="")])
    out, _needs, _ = read_slots(forge, REPO, record, ["test"], now=NOW, wait_minutes=60)
    assert out["c" * 40].verdict == "pending"


def test_a_failed_proof_read_leaves_the_slot_pending() -> None:
    from fr.triage.queue_exec import read_slots

    forge = _ChecksOf([_check("test", status="in_progress", conclusion="")])
    out, _needs, proofs = read_slots(forge, REPO, _record(_OPEN, _BUILT), ["test"], now=NOW,
                                     wait_minutes=60, prove=lambda combo: None)  # fmt: skip
    assert out["c" * 40].verdict == "pending" and proofs == {}


# ------------------------------------------- merge_ref_prover's reads (review p3-r1, p3-r4)

_PR_HEAD = "h" * 40
_MAIN = "m" * 40


class _ProverForge:
    def __init__(
        self, head: str = _PR_HEAD, created: str = "2026-11-20T09:30:00Z",
        peers: list[dict[str, Any]] | None = None,
    ) -> None:  # fmt: skip
        self.head = head
        self.created = created
        self.peers = [{"number": 7, "isCrossRepository": False}] if peers is None else peers
        self.asked: list[str] = []

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        return [{**_check("test"), "run_id": 3, "run_event": "pull_request", "run_prs": [7],
                 "run_pr_bases": {7: "main"}, "run_created_at": self.created}]  # fmt: skip

    def required_check_names(self, repo: str, base: str) -> list[str]:
        return []

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        return {"head_oid": self.head, "head_ref": "feat/a"}

    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
        self.asked.append(branch)
        return self.peers


class _ProverCheckout:
    def __init__(self, committed: str = "2026-11-20T09:10:00+00:00") -> None:
        self.committed = committed

    def fetch_remote_ref(self, ref: str) -> str | None:
        return "s" * 40 if ref == "refs/pull/7/merge" else None

    def parents(self, sha: str) -> tuple[str, ...]:
        return (_MAIN, _PR_HEAD)

    def tree_of(self, rev: str) -> str:
        return "t" * 40

    def committed_at(self, sha: str) -> str:
        return self.committed


def _prover_proof(
    forge: Any = None, checkout: Any = None, pr_of: Any = lambda key: (7, "feat/a"),
    report: Any = None, default_branch: str = "main",
) -> Any:  # fmt: skip
    from fr.triage.queue_exec import merge_ref_prover
    from fr.triage.wave_queue import replay

    record = _record(_OPEN, _BUILT)
    prove = merge_ref_prover(forge or _ProverForge(), checkout or _ProverCheckout(), REPO,
                             record, ["test"], default_now=_MAIN, default_branch=default_branch,
                             pr_of=pr_of, report=report)  # fmt: skip
    (combo,) = replay(record).combos.values()
    return prove(combo)


def test_the_prover_reads_every_pr_with_the_entry_s_head_branch() -> None:
    forge = _ProverForge()
    assert _prover_proof(forge=forge) is not None
    assert forge.asked == ["feat/a"]


def test_the_prover_refuses_when_another_pr_shares_the_head_branch() -> None:
    """l-security-r1: PR 8 on the same head (another base, closed since) could have
    triggered the run GitHub lists as PR 7's."""
    peers = [{"number": 7, "isCrossRepository": False}, {"number": 8, "isCrossRepository": False}]
    assert _prover_proof(forge=_ProverForge(peers=peers)) is None


def test_a_fork_pr_with_the_same_branch_name_is_no_peer() -> None:
    """A fork PR's run lists no PR, and GitHub never matches it to this repo's head."""
    peers = [{"number": 7, "isCrossRepository": False}, {"number": 9, "isCrossRepository": True}]
    assert _prover_proof(forge=_ProverForge(peers=peers)) is not None


@pytest.mark.parametrize(
    "peers",
    [[], [{"number": "7"}], [{"isCrossRepository": False}]],
    ids=["missing-self", "string-number", "no-number"],
)
def test_the_prover_refuses_an_unreadable_peer_list(peers: list[dict[str, Any]]) -> None:
    assert _prover_proof(forge=_ProverForge(peers=peers)) is None


def test_the_prover_refuses_a_failing_peer_list_read() -> None:
    from fr.ghclient import UnsupportedForgeOperation

    class Broken(_ProverForge):
        def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
            raise UnsupportedForgeOperation("list_prs_by_head", "tea")

    assert _prover_proof(forge=Broken()) is None


def test_the_prover_refuses_a_run_whose_pr_base_is_not_the_default_branch() -> None:
    assert _prover_proof(default_branch="develop") is None


def test_a_failed_prover_read_is_reported_with_its_cause_under_one_key() -> None:
    """l-errors-r4: a read that fails still proves nothing, but its cause is said through
    *report* under a key of the repo and cause, so the driver says it once."""
    from fr.triage.gitseam import GitError

    class Broken(_ProverCheckout):
        def committed_at(self, sha: str) -> str:
            raise GitError("bad object")

    seen: list[tuple[str, str]] = []
    report = lambda key, line: seen.append((key, line))  # noqa: E731
    assert _prover_proof(checkout=Broken(), report=report) is None
    assert _prover_proof(checkout=Broken(), report=report) is None
    assert len(seen) == 2 and seen[0] == seen[1]
    key, line = seen[0]
    assert REPO in key and "bad object" in key
    assert line.startswith(f"{REPO}: ") and "bad object" in line and "merge-ref" in line


def test_the_prover_proves_a_lone_entry_whose_run_postdates_t_and_the_merge_ref() -> None:
    proof = _prover_proof()
    assert proof is not None and proof.source == "s" * 40


def test_the_prover_refuses_a_run_created_before_the_merge_ref_was_recomputed() -> None:
    """The merge ref was rewritten at 09:40 (a base push, a retarget): the 09:30 run, after
    T (09:00), may have checked out the stale merge."""
    assert _prover_proof(checkout=_ProverCheckout("2026-11-20T09:40:00+00:00")) is None


@pytest.mark.parametrize("stamp", ["", "garbage", "2026-11-20T09:10:00"])
def test_the_prover_refuses_an_unreadable_merge_ref_commit_date(stamp: str) -> None:
    assert _prover_proof(checkout=_ProverCheckout(stamp)) is None


def test_the_prover_refuses_a_failing_merge_ref_commit_date_read() -> None:
    from fr.triage.gitseam import GitError

    class Broken(_ProverCheckout):
        def committed_at(self, sha: str) -> str:
            raise GitError("bad object")

    assert _prover_proof(checkout=Broken()) is None


def test_the_prover_proves_nothing_for_an_entry_with_no_pr() -> None:
    assert _prover_proof(pr_of=lambda key: None) is None


def test_the_prover_proves_nothing_when_the_pr_head_moved() -> None:
    assert _prover_proof(forge=_ProverForge(head="9" * 40)) is None


# ------------------------- a slot green by trust owes no late-check Need (review p3-r5)


@pytest.mark.parametrize("how", ["recorded", "proof"])
def test_a_slot_green_by_trust_raises_no_late_check_need(how: str) -> None:
    """Past the wait, `test` never reported and `docs` was cancelled on the combination: a
    slot read green by a proof (recorded before or new) does not wait on its own checks, so
    neither Need is raised for it."""
    from fr.triage.queue_exec import read_slots

    events = (_OPEN, _BUILT, _TRUSTED) if how == "recorded" else (_OPEN, _BUILT)
    forge = _ChecksOf([_check("docs", conclusion="cancelled")])
    out, needs, _ = read_slots(
        forge, REPO, _record(*events), ["test", "docs"],
        now=NOW + timedelta(hours=1), wait_minutes=60,
        prove=lambda combo: _proof(),
    )  # fmt: skip
    assert out["c" * 40].verdict == "green"
    assert needs == []


def test_an_untrusted_late_slot_still_raises_its_needs() -> None:
    from fr.triage.queue_exec import read_slots

    forge = _ChecksOf([_check("docs", conclusion="cancelled")])
    out, needs, _ = read_slots(forge, REPO, _record(_OPEN, _BUILT), ["test", "docs"],
                               now=NOW + timedelta(hours=1), wait_minutes=60,
                               prove=lambda combo: None)  # fmt: skip
    assert out["c" * 40].verdict == "pending" and len(needs) == 2


# ------------------------------------- recording the proofs (R10; review p3-r6 moved it here)


@pytest.mark.parametrize("yes", [True, False])
def test_record_trusted_writes_under_yes_only_and_says_each_line(yes: bool) -> None:
    from fr.triage.model import QueueTrustedEvent
    from fr.triage.queue_exec import record_trusted

    event = QueueTrustedEvent.model_validate(_TRUSTED)
    written: list[tuple[str, Any]] = []
    said: list[str] = []
    record_trusted([(REPO, event), ("example-org/other", event)], yes=yes,
                   writer_of=lambda repo: lambda e: written.append((repo, e)),
                   say=said.append)  # fmt: skip
    expected = [(REPO, event), ("example-org/other", event)] if yes else []
    assert written == expected
    assert len(said) == 2 and all(("recorded queue_trusted" in s) == yes for s in said)
    assert said[0].startswith(f"{REPO}: slot 1")


# -------------------------- merge_ref_prover over a real git merge commit (l-tests-r3)


def _git(cwd: Path, *args: str, date: str = "2026-11-20T09:10:00+00:00") -> str:
    import os
    import subprocess

    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date,
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}  # fmt: skip
    out = subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True,
                         text=True)  # fmt: skip
    return out.stdout.strip()


class _RealForge:
    """Only the forge is faked: PR #7 has head *head* on `feat/a`, alone on that branch,
    and its gate passed on a `pull_request` run of #7 against main at 09:30."""

    def __init__(self, head: str) -> None:
        self.head = head

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        run = {"run_id": 3, "run_event": "pull_request", "run_prs": [7],
               "run_pr_bases": {7: "main"}, "run_created_at": "2026-11-20T09:30:00Z"}  # fmt: skip
        return [{**_check("test"), **run}]

    def required_check_names(self, repo: str, base: str) -> list[str]:
        return []

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        return {"head_oid": self.head, "head_ref": "feat/a"}

    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
        return [{"number": 7, "isCrossRepository": False}]


def _real_repo(tmp_path: Path) -> tuple[Path, str, str, str]:
    """A bare origin and a clone of it: `main` at M, PR #7's head H on `feat/a` (one more
    file), and in the clone the queue's combination C, a merge of (M, H) written by
    commit-tree (its own sha, the merge's tree). Returns (clone, M, H, C)."""
    origin, clone = tmp_path / "origin.git", tmp_path / "clone"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(clone))
    (clone / "a.txt").write_text("alpha\n")
    _git(clone, "add", "a.txt")
    _git(clone, "commit", "-q", "-m", "base")
    main = _git(clone, "rev-parse", "HEAD")
    _git(clone, "push", "-q", "origin", "HEAD:refs/heads/main")
    _git(clone, "checkout", "-q", "-b", "feat/a")
    (clone / "b.txt").write_text("bravo\n")
    _git(clone, "add", "b.txt")
    _git(clone, "commit", "-q", "-m", "feature")
    head = _git(clone, "rev-parse", "HEAD")
    _git(clone, "push", "-q", "origin", "feat/a")
    _git(clone, "checkout", "-q", "main")
    _git(clone, "merge", "-q", "--no-ff", "--no-edit", "feat/a")  # the tree of merge(M, H)
    tree = _git(clone, "rev-parse", "HEAD^{tree}")
    _git(clone, "reset", "-q", "--hard", main)
    combo = _git(clone, "commit-tree", tree, "-p", main, "-p", head, "-m", "queue combination",
                 date="2026-11-20T09:20:00+00:00")  # fmt: skip
    return clone, main, head, combo


def _push_merge_ref(clone: Path, tree: str, *parents: str) -> str:
    """GitHub's `refs/pull/7/merge`: a commit of *tree* on *parents*, written at 09:10."""
    argv = ["commit-tree", tree]
    for p in parents:
        argv += ["-p", p]
    sha = _git(clone, *argv, "-m", "Merge feat/a into main")
    _git(clone, "push", "-q", "--force", "origin", f"{sha}:refs/pull/7/merge")
    return sha


def _prove_real(clone: Path, main: str, head: str, combo: str) -> Any:
    from fr.triage.gitseam import Checkout
    from fr.triage.queue_exec import merge_ref_prover
    from fr.triage.wave_queue import replay

    record = QueueRecord.model_validate({
        "repo": REPO, "scope": "s", "base": main, "events": [
            {"kind": "queue_open", "at": "2026-11-20T09:00:00Z"},
            {"kind": "queue_built", "at": "2026-11-20T09:20:00Z", "slot": 1, "sha": combo,
             "entry": {"batch": "a"}, "head": head, "patch_id": "p", "base": main},
        ],
    })  # fmt: skip
    prove = merge_ref_prover(_RealForge(head), Checkout(clone), REPO, record, ["test"],
                             default_now=main, default_branch="main",
                             pr_of=lambda key: (7, "feat/a"))  # fmt: skip
    (built,) = replay(record).combos.values()
    return prove(built)


def test_the_real_prover_proves_a_merge_ref_with_the_combination_s_parents_and_tree(
    tmp_path: Path,
) -> None:
    clone, main, head, combo = _real_repo(tmp_path)
    tree = _git(clone, "rev-parse", f"{combo}^{{tree}}")
    source = _push_merge_ref(clone, tree, main, head)
    assert source != combo
    proof = _prove_real(clone, main, head, combo)
    assert proof is not None and (proof.source, proof.tree) == (source, tree)


def test_the_real_prover_refuses_a_merge_ref_with_swapped_parents(tmp_path: Path) -> None:
    clone, main, head, combo = _real_repo(tmp_path)
    tree = _git(clone, "rev-parse", f"{combo}^{{tree}}")
    _push_merge_ref(clone, tree, head, main)
    assert _prove_real(clone, main, head, combo) is None


def test_the_real_prover_refuses_a_merge_ref_with_another_tree(tmp_path: Path) -> None:
    clone, main, head, combo = _real_repo(tmp_path)
    other = _git(clone, "rev-parse", f"{main}^{{tree}}")  # main's tree, not the merge's
    _push_merge_ref(clone, other, main, head)
    assert _prove_real(clone, main, head, combo) is None


def test_the_real_prover_proves_nothing_without_a_merge_ref(tmp_path: Path) -> None:
    clone, main, head, combo = _real_repo(tmp_path)
    assert _prove_real(clone, main, head, combo) is None


def test_a_required_check_wait_retries_until_check_wait_minutes_then_halts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """gh#1905 review d-r2: a push refused for a required check still expected is a wait
    until `check_wait_minutes` pass on the same tip; then it is a halt the operator sees,
    whose detail is not itself read as a wait. gates-and-queue R34: when the wait began is
    a `queue_wait` of the record, so an executor built for each pass holds at the same time."""
    from types import SimpleNamespace

    from fr.triage import queue_exec
    from fr.triage.model import QueueHaltEvent, QueueWaitEvent
    from fr.triage.queue_exec import LandResult, QueueExecutor, QueuePorts
    from fr.triage.wave_queue import is_check_pending

    clock = [NOW]
    record = [QueueRecord(repo=REPO, scope="s", base="b0")]

    def write(event: Any, **_: Any) -> None:
        record[0] = record[0].model_copy(update={"events": [*record[0].events, event]})

    ports = QueuePorts(
        checkout=None, client=None, repo=REPO, scope="s", default="main", method="merge",  # type: ignore[arg-type]
        version=None, config=QueueConfig(land="push", check_wait_minutes=30), scratch=None,  # type: ignore[arg-type]
        record=write, entry_of=lambda key: None, pr_of=lambda key: None,
        now=lambda: clock[0], sleep=lambda s: None,
    )  # fmt: skip
    monkeypatch.setattr(queue_exec, "landings_from", lambda *a, **k: [SimpleNamespace()])
    monkeypatch.setattr(QueueExecutor, "_trees_unproven", lambda *a: "")  # proven
    waiting = LandResult("wait", detail="main requires a check that has not reported yet")
    monkeypatch.setattr(queue_exec, "land_push", lambda *a, **k: waiting)
    action = QueueAction(kind="queue-land", repo=REPO, detail="", sha="s" * 40)

    def one_pass() -> str:  # a new executor each pass, fed only the stored record
        ex = QueueExecutor(ports)
        monkeypatch.setattr(ex, "main_now", lambda: "m" * 40)
        (line,) = ex.execute(QueuePlan(REPO, (action,)), record[0])
        return line

    assert "waiting:" in one_pass()
    (wait,) = record[0].events
    assert isinstance(wait, QueueWaitEvent) and (wait.sha, wait.at) == ("s" * 40, NOW)
    clock[0] = NOW + timedelta(minutes=29)
    assert "waiting:" in one_pass() and len(record[0].events) == 1  # the same wait goes on
    clock[0] = NOW + timedelta(minutes=30)
    assert "held:" in one_pass()
    _, halt = record[0].events
    assert isinstance(halt, QueueHaltEvent) and halt.state == "held"
    assert "check_wait_minutes" in halt.detail and not is_check_pending(halt.detail)


# ------------------------------------------------ a build refused again and again (l-errors-r4)


def test_a_refused_build_is_dated_by_the_first_since_the_last_that_went_through(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lens l-errors-r9: a passing fault between two others starts no clock again, and the cause
    kept is the last one."""
    from fr.triage import queue_exec
    from fr.triage.batch_merge import MergeStopError
    from fr.triage.queue_exec import QueueExecutor

    clock = [NOW]
    ports = _eject_ports([])
    ports.now = lambda: clock[0]
    ports.entry_of = lambda key: object()
    answer: list[Any] = [None]

    def build(*a: Any, **kw: Any) -> Any:
        if isinstance(answer[0], str):
            raise MergeStopError(answer[0])
        return []

    monkeypatch.setattr(queue_exec, "build", build)
    action = QueueAction("queue-build", REPO, "", entries=("b",), slots=(1,), base="b0")

    def one_pass(hours: int, said: str | None) -> tuple[str, int] | None:
        """The refusal kept after a pass *hours* later: its cause, and the hour it is dated."""
        clock[0], answer[0] = NOW + timedelta(hours=hours), said
        executor = QueueExecutor(ports)
        executor.execute(QueuePlan(REPO, (action,)), None)
        assert executor.build_tried
        kept = ports.refused.get(REPO)
        return kept and (kept.why, (kept.since - NOW) // timedelta(hours=1))

    assert one_pass(0, "not built: the log is cut") == ("the log is cut", 0)
    assert one_pass(3, "HTTP 502") == ("HTTP 502", 0)
    assert one_pass(5, "the log is cut") == ("the log is cut", 0)
    assert one_pass(6, None) is None  # built
    assert one_pass(7, "the log is cut") == ("the log is cut", 7)
    idle = QueueExecutor(ports)
    idle.execute(QueuePlan(REPO, (QueueAction("queue-warn", REPO, ""),)), None)
    assert not idle.build_tried  # the driver then drops it


# ---------------------------------------------- trials (2026-11-29-queue-overlap-authority R5, R8)


def _trial_action(head: str = "h" * 40, base: str = "s" * 40) -> QueueAction:
    return QueueAction(kind="queue-trial", repo=REPO, detail="trial-merge b", entries=("b",),
                       batch="b", head=head, base=base, slots=(1,))  # fmt: skip


def _trial_exec(
    answers: list[Any], calls: list[str], store: list[QueueRecord] | None = None
) -> Any:
    """An executor whose trial port answers *answers* in turn; *store* (default a new one) is
    the queue's one record, which every event is appended to."""
    from fr.triage.queue_exec import QueueExecutor

    def trial(action: QueueAction) -> Any:
        calls.append(f"trial:{action.batch}")
        return answers.pop(0)

    held = store if store is not None else [QueueRecord(repo=REPO, scope="s", base="b0")]
    ports = _eject_ports(calls)
    inner = ports.record

    def record(event: Any, **kw: Any) -> None:
        inner(event, **kw)
        held[0] = held[0].model_copy(update={"events": [*held[0].events, event]})

    ex = QueueExecutor(replace(ports, trial=trial, record=record))
    ex.store = held  # type: ignore[attr-defined]
    return ex


def _plan(*actions: QueueAction) -> QueuePlan:
    return QueuePlan(REPO, actions)


def test_a_trial_is_run_through_the_port_and_its_result_recorded() -> None:
    """R5, R6 and gates-and-queue R34: the result is a `queue_trial` of the record, which the
    next pass's planner reads (`durable_trials`), never a field of the process."""
    from fr.triage.queue_facts import durable_trials

    calls: list[str] = []
    ex = _trial_exec([("x.py",)], calls)
    (line,) = ex.execute(_plan(_trial_action()), ex.store[0])
    assert calls == ["trial:b", "queue_trial"]  # recorded, nothing handed back
    assert durable_trials(ex.store) == {("b", "h" * 40, "s" * 40): ("x.py",)}
    assert "x.py" in line
    clean = _trial_exec([()], [])
    clean.execute(_plan(_trial_action()), None)
    assert durable_trials(clean.store) == {("b", "h" * 40, "s" * 40): ()}


def test_a_trial_runs_once_per_head_and_target_whichever_process_runs_the_pass() -> None:
    calls: list[str] = []
    ex = _trial_exec([("x.py",)], calls)
    ex.execute(_plan(_trial_action()), ex.store[0])
    ex.execute(_plan(_trial_action()), ex.store[0])
    again = _trial_exec([("x.py",)], calls, store=ex.store)  # the next process
    again.execute(_plan(_trial_action()), again.store[0])
    assert calls == ["trial:b", "queue_trial"]


def test_a_failed_trial_stores_nothing_warns_once_per_entry_and_head_and_holds_nothing() -> None:
    """R8, review p2-r4: a failed trial is tried again next pass (a transient failure does
    not disable it for the driver's life), but said only once per (entry, head)."""
    from fr.triage.queue_facts import durable_trials
    from fr.triage.queue_trial import TrialFailed

    calls: list[str] = []
    failed = TrialFailed("git merge: fatal: bad object")
    ex = _trial_exec([failed, failed, ("x.py",)], calls)
    first = ex.execute(_plan(_trial_action()), ex.store[0])
    again = ex.execute(_plan(_trial_action()), ex.store[0])  # the same (head, target): re-run
    assert durable_trials(ex.store) == {} and calls == ["trial:b", "trial:b"]
    assert len(first) == 1 and "could not run" in first[0] and "waits" in first[0]
    assert "git merge: fatal: bad object" in first[0]  # l-errors-r1: the cause is said
    assert again == []
    ok = ex.execute(_plan(_trial_action()), ex.store[0])  # it runs at last: kept, never re-run
    assert durable_trials(ex.store) == {("b", "h" * 40, "s" * 40): ("x.py",)} and len(ok) == 1
    ex.execute(_plan(_trial_action()), ex.store[0])
    assert calls == ["trial:b", "trial:b", "trial:b", "queue_trial"]


def test_a_trial_line_never_counts_as_acting() -> None:
    """Review p2-r3: a pass that only ran trials moved nothing, so its lines are quiet and
    the driver does not report the pass as having acted."""
    ex = _trial_exec([("x.py",)], [])
    (line,) = ex.execute(_plan(_trial_action()), None)
    assert ex.quiet == {line}
    assert "handed back next pass" not in line and "next pass while its head" in line
    ex.execute(_plan(), None)
    assert ex.quiet == set()


def test_with_no_trial_port_nothing_runs_and_nothing_is_recorded() -> None:
    from fr.triage.queue_exec import QueueExecutor

    calls: list[str] = []
    ex = QueueExecutor(_eject_ports(calls))
    assert ex.execute(_plan(_trial_action()), None) == [] and calls == []


# ------------------------------------------------------------------ release in a train (R35a)

_RELEASED = {**_BUILT, "release": {"sha": "r" * 40, "kind": "rc", "version": "1.1.0-rc.1"}}


class _ChecksAt(_ChecksOf):
    def __init__(self, checks: list[dict[str, Any]]) -> None:
        super().__init__(checks)
        self.asked: list[str] = []

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        self.asked.append(sha)
        return self.checks


def test_a_slot_with_a_release_is_tested_at_its_release_commit_and_never_proven() -> None:
    """R35a: CI tests the release commit, and the merge-ref trust proves only a slot that
    carries no release commit."""
    from fr.triage.queue_exec import read_slots

    forge = _ChecksAt([_check("test", status="in_progress", conclusion="")])
    asked: list[str] = []
    out, _needs, proofs = read_slots(
        forge, REPO, _record(_OPEN, _RELEASED), ["test"], now=NOW, wait_minutes=60,
        prove=lambda combo: asked.append(combo.sha) or _proof(),
    )  # fmt: skip
    assert forge.asked == ["r" * 40]
    assert out["c" * 40].verdict == "pending" and proofs == {} and asked == []


def test_a_slot_lease_is_its_release_commit() -> None:
    from fr.triage.wave_queue import replay, slot_leases

    record = _record(_OPEN, _RELEASED)
    assert slot_leases([record]) == {1: "r" * 40}
    (combo,) = replay(record).combos.values()
    assert (combo.sha, combo.tip) == ("c" * 40, "r" * 40)


def test_a_release_on_a_slot_needs_judgements_schema_17() -> None:
    from fr.triage.model import Judgements

    queue = {"repo": REPO, "scope": "s", "base": "m" * 40, "events": [_RELEASED]}
    Judgements.model_validate({"schema": 17, "queues": [queue]})
    with pytest.raises(ValueError, match="release"):
        Judgements.model_validate({"schema": 16, "queues": [queue]})


def test_parse_answer_reads_the_programs_answer_and_refuses_anything_else() -> None:
    from fr.triage.queue_release import ReleaseProgramError, parse_answer

    ok = parse_answer(
        '{"schema": 1, "release": "rc", "version": "1.1.0-rc.1", "message": "release: v1"}'
    )
    assert (ok.kind, ok.version, ok.message) == ("rc", "1.1.0-rc.1", "release: v1")
    none = parse_answer('{"schema": 1, "release": "none", "commit": null}')
    assert (none.kind, none.notes) == ("none", ())  # a program that names no notes
    said = parse_answer('{"schema": 1, "release": "none", "notes": ["left out: #2"]}')
    assert said.notes == ("left out: #2",)
    for bad in ('"left out"', "[1]"):
        with pytest.raises(ReleaseProgramError, match="notes"):
            parse_answer(f'{{"schema": 1, "release": "none", "notes": {bad}}}')
    for bad in ("", "not json", '{"schema": 2}', '{"schema": 1, "error": "no tag"}',
                '{"schema": 1, "release": "final", "version": "1.0.0", "commit": "abc"}',
                '{"schema": 1, "release": "none", "commit": "abc"}',
                '{"schema": 1, "release": "none", "message": "release: v1"}'):  # fmt: skip
        with pytest.raises(ReleaseProgramError):
            parse_answer(bad)


def test_slot_facts_decide_what_waits_for_the_merged_prs_plus_the_slots() -> None:
    from fr.triage.queue_release import ReleaseInputs, slot_facts

    merged = [{"number": 1, "labels": ["gate:tester", "gate:tester-passed"],
               "passesVouched": ["gate:tester-passed"],  # t8-a2: a writer added the pass
               "headRefName": "feat/a", "mergedAt": "2026-11-20T10:00:00Z"}]  # fmt: skip
    slot = {2: {"number": 2, "labels": ["gate:tester"], "headRefName": "feat/b"},
            3: {"number": 3, "labels": None, "headRefName": "feat/c"}}  # fmt: skip
    inputs = ReleaseInputs(tags={"v1.0.0": "t" * 40}, last_final="v1.0.0",
                           since="2026-11-19T00:00:00Z", merged=merged,
                           fr_sha=None, slot_prs=slot)  # fmt: skip
    assert slot_facts(inputs, [], NOW)["waiting"] == []
    unvouched = replace(inputs, merged=[{k: v for k, v in merged[0].items()
                                         if k != "passesVouched"}])  # fmt: skip
    assert slot_facts(unvouched, [], NOW)["waiting"] == [
        {"number": 1, "gates": ["tester"], "final": ["tester"]}
    ]
    waits = slot_facts(inputs, [2], NOW)
    assert waits["waiting"] == [{"number": 2, "gates": ["tester"], "final": ["tester"]}]
    assert [p["number"] for p in waits["prs"]] == [1, 2]
    assert waits["slot"] == [2]  # what the release commit records as landed with it
    assert slot_facts(inputs, [], NOW)["slot"] == []
    unread = slot_facts(inputs, [2, 3], NOW)  # a slot PR whose labels were not read
    assert unread["waiting"] is None and "#3" in unread["unknown"]


# ---------------------------------------- a release at fault (gates-and-queue R53, R53a)


def _recording() -> tuple[Any, list[Any]]:
    from fr.triage.queue_exec import QueueExecutor

    events: list[Any] = []
    ports = replace(_eject_ports([]), record=lambda e, **_: events.append(e))
    return QueueExecutor(ports), events


def test_a_train_end_records_the_release_it_found_at_fault_and_a_block() -> None:
    ex, events = _recording()
    end = QueueAction("queue-train-end", REPO, "the train ends", release_fault="9.6.0",
                      checks=("test",))  # fmt: skip
    block = QueueAction("queue-release-block", REPO, "block", version="9.6.0", checks=("test",))
    ex.execute(_plan(end, block), QueueRecord(repo=REPO, scope="s", base="b0"))
    assert [(e.kind, getattr(e, "release_fault", None)) for e in events] == [
        ("train_end", "9.6.0"), ("release_blocked", None)]  # fmt: skip
    assert events[0].checks == ["test"] and events[1].version == "9.6.0"


def test_a_landing_whose_release_changed_ends_the_train_and_lands_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ex, events = _recording()
    monkeypatch.setattr(type(ex), "_release_changed", lambda self, a, r: "it is now final 9.6.0")
    land = QueueAction("queue-land", REPO, "land a", entries=("a",), sha="s1")
    end = QueueAction("queue-train-end", REPO, "the train ends: landed a")
    lines = ex.execute(_plan(land, end), QueueRecord(repo=REPO, scope="s", base="b0"))
    assert [e.kind for e in events] == ["train_end"]
    assert "the release changed" in events[0].detail and "built again" in lines[0]
    assert len(lines) == 1  # the planned end is not written a second time


def test_a_release_that_cannot_be_read_again_waits_and_keeps_the_train(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review p1-r11: nothing lands and nothing is built again; the wait is recorded once, and
    after `check_wait_minutes` the queue is held with the reason, never silent for good."""
    from fr.triage.queue_exec import QueueExecutor, ReleaseUnreadError

    ex, events = _recording()
    clock = [NOW]
    ports = replace(ex.ports, now=lambda: clock[0])
    proven = [""]
    monkeypatch.setattr(QueueExecutor, "_trees_unproven", lambda *a: proven[0])
    monkeypatch.setattr(QueueExecutor, "main_now", lambda self: "m" * 40)
    monkeypatch.setattr(QueueExecutor, "_land", lambda *a: pytest.fail("must not land"))

    def unread(self: Any, action: Any, record: Any) -> str:
        raise ReleaseUnreadError("PR #7: the push log could not be read (HTTP 502)")

    monkeypatch.setattr(QueueExecutor, "_release_changed", unread)
    land = QueueAction("queue-land", REPO, "land a", entries=("a",), sha="s1")
    end = QueueAction("queue-train-end", REPO, "the train ends: landed a")

    def one_pass() -> str:
        record = QueueRecord(repo=REPO, scope="s", base="b0", events=list(events))
        executor = QueueExecutor(ports)
        (line,) = executor.execute(_plan(land, end), record)
        assert executor.cut_short
        return line

    line = one_pass()
    assert "waiting: " in line and "HTTP 502" in line
    clock[0] = NOW + timedelta(minutes=5)
    proven[0] = "bad object"  # another cause of the same wait: one clock
    assert "waiting: " in one_pass()
    proven[0] = ""
    clock[0] = NOW + timedelta(minutes=10)
    one_pass()
    assert [e.kind for e in events] == ["queue_wait"]
    clock[0] = NOW + timedelta(minutes=ports.config.check_wait_minutes)
    assert "held: " in one_pass()
    assert [e.kind for e in events] == ["queue_wait", "queue_halt"]
    assert "HTTP 502" in events[1].detail


def test_a_retest_build_records_the_release_it_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.triage import queue_exec
    from fr.triage.model import QueueSlotRelease

    ex, events = _recording()
    seen: dict[str, Any] = {}

    def fake_build(*args: Any, **kw: Any) -> list[Any]:
        seen["release"] = kw["release"]
        kw["record"](QueueBuiltEvent.model_validate({
            "kind": "queue_built", "at": NOW, "slot": 2, "sha": "s2b", "entry": {"batch": "b"},
            "head": "head-b", "patch_id": "p", "base": "b0", "parent": "s1"}))  # fmt: skip
        return []

    monkeypatch.setattr(queue_exec, "build", fake_build)
    ex.ports = replace(ex.ports, entry_of=lambda k: object(), release=object())
    rel = QueueSlotRelease(sha="r2", kind="final", version="9.6.0")
    action = QueueAction(
        "queue-build",
        REPO,
        "build b",
        entries=("b",),
        slots=(2,),
        base="s1",
        fresh_entry="b",
        no_release=True,
        retest_of=rel,
        checks=("test",),
    )
    ex._build(action, "b0", QueueRecord(repo=REPO, scope="s", base="b0"))
    assert seen["release"] is None  # tested without its release
    assert events[0].retest_of == rel and events[0].retest_checks == ["test"]


def test_a_planted_release_halts_the_queue_and_lands_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Security review (phase 10): a recorded release that main's program does not make is a
    named halt; nothing is pushed. Its train ends, so a retry never halts on it again."""
    from fr.triage.queue_release_exec import ReleaseTamperedError

    ex, events = _recording()

    def tampered(self: Any, action: Any, record: Any) -> str:
        raise ReleaseTamperedError("another tree")

    monkeypatch.setattr(type(ex), "_release_changed", tampered)
    monkeypatch.setattr(type(ex), "_land", lambda *a: pytest.fail("must not land"))
    land = QueueAction("queue-land", REPO, "land release", sha="rt", reason="release")
    lines = ex.execute(_plan(land), QueueRecord(repo=REPO, scope="s", base="b0"))
    # the train ends first: a driver killed between the two never keeps the planted commit
    assert [e.kind for e in events] == ["train_end", "queue_halt"]
    assert "another tree" in events[1].detail
    assert "held" in lines[0]


def test_a_release_only_landing_without_a_release_program_is_refused() -> None:
    from fr.triage.queue_release_exec import ReleaseTamperedError

    ex, _ = _recording()
    land = QueueAction("queue-land", REPO, "land release", sha="rt", reason="release")
    with pytest.raises(ReleaseTamperedError):
        ex._release_changed(land, QueueRecord(repo=REPO, scope="s", base="b0"))


def test_a_recorded_release_in_a_queue_that_makes_none_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Security review (phase 10, second finding): a combination whose record carries a
    release commit lands only where this queue makes releases and can make it again."""
    from types import SimpleNamespace

    from fr.triage import queue_exec
    from fr.triage.model import QueueSlotRelease
    from fr.triage.queue_release_exec import ReleaseTamperedError

    ex, _ = _recording()
    assert ex.ports.release is None
    combo = SimpleNamespace(sha="s1", released=QueueSlotRelease(sha="r1", kind="final",
                                                                version="9.6.0"))  # fmt: skip
    monkeypatch.setattr(queue_exec, "replay", lambda r: SimpleNamespace(
        combos={1: combo}, release_train=None, base="b0", asked=None))  # fmt: skip
    land = QueueAction("queue-land", REPO, "land 1", entries=("a",), sha="s1")
    with pytest.raises(ReleaseTamperedError, match="makes no release"):
        ex._release_changed(land, QueueRecord(repo=REPO, scope="s", base="b0"))


@pytest.mark.parametrize("how", ["blocked", "retested", "neither"])
def test_a_landing_says_whether_its_train_left_the_release_out(
    monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    """R53 (l-tests-r4): else a train tested again without its release is told one is owed."""
    from types import SimpleNamespace

    from fr.triage import queue_exec, queue_release_exec

    ex, _ = _recording()
    ex.ports = replace(ex.ports, entry_of=lambda key: object(), release=object(),
                       config=QueueConfig(land="push"))  # fmt: skip
    slot = SimpleNamespace(sha="s1", chain=("a",), released=None, retest_of=None)
    again = SimpleNamespace(sha="s2", chain=("a", "b"), released=None,
                            retest_of=object() if how == "retested" else None)  # fmt: skip
    monkeypatch.setattr(queue_exec, "replay", lambda r: SimpleNamespace(
        combos={1: slot, 2: again}, release_train=None, base="b0", asked=None,
        blocked=object() if how == "blocked" else None))  # fmt: skip
    seen: list[bool] = []
    monkeypatch.setattr(queue_release_exec, "release_changed",
                        lambda *a, **kw: seen.append(kw["left_out"]) or "")  # fmt: skip
    land = QueueAction("queue-land", REPO, "land 1", entries=("a",), sha="s1")
    assert ex._release_changed(land, QueueRecord(repo=REPO, scope="s", base="b0")) == ""
    assert seen == [how != "neither"]
    ex.ports = replace(ex.ports, entry_of=lambda key: None)  # its PR cannot be read: it waits
    with pytest.raises(queue_exec.ReleaseUnreadError, match="not readable now"):
        ex._release_changed(land, QueueRecord(repo=REPO, scope="s", base="b0"))


def test_an_asked_release_the_program_refuses_is_recorded_as_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review p10-r1: the refusal is durable, so the ask no longer stands before every train."""
    from fr.triage import queue_release_exec
    from fr.triage.queue_exec import ReleaseAnswerError

    ex, events = _recording()
    ex.ports = replace(ex.ports, release=object())

    def refuse(*a: Any, **k: Any) -> Any:
        raise ReleaseAnswerError("the asked 9.6.0 exists already")

    monkeypatch.setattr(queue_release_exec, "build_release_train", refuse)
    act = QueueAction("queue-release-train", REPO, "release 9.6.0", base="b0", version="9.6.0")
    (line,) = ex.execute(_plan(act), QueueRecord(repo=REPO, scope="s", base="b0"))
    assert [e.kind for e in events] == ["release_refused"]
    assert events[0].version == "9.6.0" and "exists already" in events[0].reason
    assert "refused" in line


@pytest.mark.parametrize("version", ["9.6.0", "9.6.0-rc.1"])
@pytest.mark.parametrize("failed", ["forge", "push log", "program"])
def test_an_asked_release_stands_after_a_failure_that_is_no_refusal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, version: str, failed: str
) -> None:
    """Lens l-errors-r8: a failed read says nothing of the number the operator asked for."""
    from types import SimpleNamespace

    from fr.gh import GhError
    from fr.triage import queue_release_exec
    from fr.triage.queue_exec import MergeStopError, ReleaseRun
    from fr.triage.queue_release import ReleaseProgramError

    error: Exception = {
        "forge": GhError("HTTP 502"),
        "push log": ReleaseProgramError("PR #7: the push log could not be read (HTTP 502)"),
        "program": MergeStopError("not built: the release program failed (exit 137)"),
    }[failed]

    def fails(*a: Any, **kw: Any) -> Any:
        raise error

    if failed == "program":
        monkeypatch.setattr(queue_release_exec, "_program_release", fails)
    ex, events = _recording()
    ex.ports = replace(ex.ports, release=ReleaseRun(program=("./rel",), inputs=fails),
                       checkout=SimpleNamespace(remote_sha=lambda ref: None),
                       scratch=tmp_path)  # fmt: skip
    act = QueueAction("queue-release-train", REPO, f"release {version}", base="b0",
                      version=version)  # fmt: skip
    (line,) = ex.execute(_plan(act), QueueRecord(repo=REPO, scope="s", base="b0"))
    assert events == [] and ex.release_left == "unbuilt"
    said = str(error).removeprefix("not built: ")
    assert "not built: " in line and said in line and said in ex.ports.refused[REPO].why


def test_an_idle_pass_with_a_release_waiting_for_its_tag_runs_no_program(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review p10-r7: no duplicate release-only train while the last release waits for its
    tag; the program is not run."""
    from fr.triage import queue_release_exec

    ex, events = _recording()
    ex.ports = replace(ex.ports, release=object())
    monkeypatch.setattr(queue_release_exec, "waits_for_tag",
                        lambda c, b: "release 9.6.0 at abc waits for its tag")  # fmt: skip
    monkeypatch.setattr(queue_release_exec, "build_release_train",
                        lambda *a, **k: pytest.fail("the program ran"))  # fmt: skip
    act = QueueAction("queue-release-train", REPO, "release what is owed", base="b0")
    ex.execute(_plan(act), QueueRecord(repo=REPO, scope="s", base="b0"))
    assert events == []


@pytest.mark.parametrize(
    ("code", "out", "tail_said"),
    [
        (1, "", True),  # exit 1 and no answer: why it failed is in its stderr
        (1, "Traceback: boom\n", True),
        (0, "not json\n", False),  # exit 0: nothing on stderr to name
        (1, '{"schema": 1, "error": "refused for a reason"}\n', False),  # its own answer
    ],
)
def test_a_release_program_that_answers_no_json_names_its_stderr(
    tmp_path: Path, code: int, out: str, tail_said: bool
) -> None:
    """Lens l-errors-r3: a non-zero exit with no JSON error answer carries the stderr tail."""
    from fr.triage import queue_exec
    from fr.triage.queue_release import ReleaseInputs

    class Checkout:
        def seed_sandbox(self, tree: Path, sha: str, refs: object) -> tuple[list[str], set[str]]:
            return [], set()

        def run_release_program(
            self, argv: object, cwd: Path, timeout: float
        ) -> tuple[int, str, str]:
            return code, out, "ImportError: no module named release_program"

    class Wt:
        def snapshot_export(self, tree: Path, tracked: object, *, own_git: bool) -> dict[str, str]:
            return {}

    inputs = ReleaseInputs(tags={}, last_final=None, since=None, merged=[],
                           fr_sha=None)  # fmt: skip
    run = queue_exec.ReleaseRun(program=("./rel",), inputs=lambda e: inputs)
    with pytest.raises(queue_exec.MergeStopError) as raised:
        queue_exec._release_commit(Checkout(), Wt(), tmp_path, run, inputs, [], "s" * 40,  # type: ignore[arg-type]
                                   set(), datetime(2026, 12, 1, tzinfo=UTC))  # fmt: skip
    assert ("ImportError" in str(raised.value)) is tail_said, raised.value
    # only its own answer ends an ask (l-errors-r8), and none while a gate was not read (r10)
    assert isinstance(raised.value, queue_exec.ReleaseAnswerError) is ("refused for" in out)
    unread = replace(inputs, unknown="the labels of PR #7 were not read")
    with pytest.raises(queue_exec.MergeStopError) as again:
        queue_exec._release_commit(Checkout(), Wt(), tmp_path, run, unread, [], "s" * 40,  # type: ignore[arg-type]
                                   set(), datetime(2026, 12, 1, tzinfo=UTC))  # fmt: skip
    assert not isinstance(again.value, queue_exec.ReleaseAnswerError)
    if "refused for" in out:
        assert "the labels of PR #7 were not read" in str(again.value)


def test_a_refusal_nobody_asked_for_is_no_refused_ask(monkeypatch: pytest.MonkeyPatch) -> None:
    """Lens l-tests-r14: an invalid fragment refuses a release-only train with no number."""
    from fr.triage import queue_release_exec
    from fr.triage.queue_exec import ReleaseAnswerError

    def refuse(*a: Any, **k: Any) -> Any:
        raise ReleaseAnswerError("not built: the release program refused: invalid fragment")

    ex, events = _recording()
    ex.ports = replace(ex.ports, release=object())
    monkeypatch.setattr(queue_release_exec, "waits_for_tag", lambda c, b: "")
    monkeypatch.setattr(queue_release_exec, "build_release_train", refuse)
    act = QueueAction("queue-release-train", REPO, "release what is owed", base="b0")
    ex.execute(_plan(act), QueueRecord(repo=REPO, scope="s", base="b0"))
    assert events == [] and "invalid fragment" in ex.ports.refused[REPO].why


@pytest.mark.parametrize("required", [["test"], []])
def test_a_release_only_train_no_check_reports_on_is_a_need_once_overdue(
    required: list[str],
) -> None:
    """Review d-r11, d-r12: its build time is its `release_train` event's, so it can be
    overdue, and it is one in a repo that names no required check too."""
    from fr.triage.model import QueueReleaseTrainEvent, QueueSlotRelease
    from fr.triage.queue_exec import read_slots

    class Forge:
        def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
            assert sha == "rt"
            return []

    release = QueueSlotRelease(sha="rt", kind="final", version="9.6.0")
    train = QueueReleaseTrainEvent(kind="release_train", at=NOW, base="b0", slot=1,
                                   release=release)  # fmt: skip
    record = QueueRecord(repo=REPO, scope="s", base="b0", events=[train])
    for minutes, said in ((59, 0), (61, 1)):
        out, needs, _ = read_slots(Forge(), REPO, record, required,  # type: ignore[arg-type]
                                   now=NOW + timedelta(minutes=minutes),
                                   wait_minutes=60)  # fmt: skip
        assert out["rt"].verdict == "pending" and len(needs) == said
    assert "report" in needs[0] and " rt within 60 min" in needs[0]


# ------------------------- a combination whose gate failed only on a cancelled job (#1816)


def _cancelled_slot(
    client: Any, rerun: Any, *waits: dict[str, Any]
) -> tuple[Any, list[str]]:  # fmt: skip
    """The slot's check and Needs; built long before NOW, with *waits* recorded since."""
    from fr.triage.queue_exec import read_slots

    built = {"kind": "queue_built", "at": "2026-11-20T10:00:00Z", "slot": 1,
             "sha": "c" * 40, "entry": {"batch": "a"}, "head": "h" * 40, "patch_id": "p",
             "base": "m" * 40}  # fmt: skip
    record = _record({"kind": "queue_open", "at": "2026-11-20T09:00:00Z"}, built, *waits)
    out, needs, _ = read_slots(client, REPO, record, ["ci-ok"], now=NOW,
                               wait_minutes=60, rerun=rerun)  # fmt: skip
    return out["c" * 40], needs


def _ci(name: str, conclusion: str, attempt: int = 1) -> dict[str, Any]:
    return {**_check(name, conclusion=conclusion), "workflow": "CI", "run_id": 7,
            "run_attempt": attempt, "run_event": "push",
            "run_path": ".github/workflows/ci.yml"}  # fmt: skip


def _asking(client: Any) -> Any:
    from fr.triage.ci_rerun import RerunMemo, read_verdict

    return lambda sha: read_verdict(client, REPO, sha, lambda: ["ci-ok"], RerunMemo(), print,
                                    event="push")  # fmt: skip


def _asked(minutes_ago: int) -> dict[str, Any]:
    """The re-run of the slot's CI, first asked for *minutes_ago*."""
    return {"kind": "queue_wait", "at": (NOW - timedelta(minutes=minutes_ago)).isoformat(),
            "sha": "rerun:" + "c" * 40}  # fmt: skip


@pytest.mark.parametrize("waits", [(), (_asked(59),)])
def test_a_cancelled_only_combination_is_pending_with_the_run_to_start_again(
    waits: tuple[dict[str, Any], ...],
) -> None:
    """However long ago it was built (review d-r7: a job may run out of time after hours)."""
    client = _ChecksOf([_ci("ci-ok", "failure"), _ci("test (3)", "cancelled")])
    check, needs = _cancelled_slot(client, _asking(client), *waits)
    assert (check.verdict, check.rerun, needs) == ("pending", (7,), [])


@pytest.mark.parametrize(
    "checks",
    [
        [_ci("ci-ok", "failure", 2), _ci("test (3)", "cancelled", 2)],  # re-ran once already
        [_ci("ci-ok", "failure"), _ci("test (3)", "cancelled"), _ci("lint", "failure")],
        [_ci("ci-ok", "failure"), _ci("test (3)", "success")],
    ],
)
def test_a_combination_that_failed_for_another_reason_is_failing(
    checks: list[dict[str, Any]],
) -> None:
    client = _ChecksOf(checks)
    check, _ = _cancelled_slot(client, _asking(client))
    assert (check.verdict, check.failing, check.rerun) == ("failing", ("ci-ok",), ())


def test_a_rerun_the_forge_keeps_refusing_ends_as_failing_without_any_memory() -> None:
    """Review d-r1: a driver that runs one process per pass forgets the refusal, so the record
    of when it first asked bounds it."""
    client = _ChecksOf([_ci("ci-ok", "failure"), _ci("test (3)", "cancelled")])
    check, _ = _cancelled_slot(client, _asking(client), _asked(60))
    assert (check.verdict, check.rerun) == ("failing", ())


def test_a_rerun_under_way_is_waited_for_however_long_ago_it_was_asked() -> None:
    client = _ChecksOf([_ci("ci-ok", "failure", 2),
                        {**_ci("test (3)", "", 2), "status": "in_progress"}])  # fmt: skip
    check, _ = _cancelled_slot(client, _asking(client), _asked(119))
    assert (check.verdict, check.rerun) == ("pending", ())


def test_the_executor_reruns_through_its_port_and_says_when_nothing_started() -> None:
    ex, events = _recording()
    asked: list[QueueAction] = []
    action = QueueAction("queue-rerun", REPO, "re-run", sha="c" * 40, runs=(7,))
    for started, said in ((True, "re-ran"), (False, "not re-run")):
        ex.ports = replace(ex.ports, rerun=lambda a, s=started: asked.append(a) or s)
        (line,) = ex.execute(_plan(action), QueueRecord(repo=REPO, scope="s", base="b0"))
        assert said in line and (line in ex.quiet) is not started
    assert asked == [action, action]
    assert {(e.kind, e.sha) for e in events} == {("queue_wait", "rerun:" + "c" * 40)}


def test_a_rerun_is_recorded_once_when_the_record_holds_it_already() -> None:
    ex, events = _recording()
    ex.ports = replace(ex.ports, rerun=lambda a: True)
    action = QueueAction("queue-rerun", REPO, "re-run", sha="c" * 40, runs=(7,))
    ex.execute(_plan(action), _record(_asked(5)))
    assert events == []


def test_a_proof_made_after_all_ends_its_wait_and_no_other() -> None:
    """Review d-r9: each wait has a clock of its own."""
    from fr.triage.queue_facts import check_waits

    def wait(sha: str, minute: int) -> dict[str, Any]:
        return {"kind": "queue_wait", "at": f"2026-11-20T10:{minute:02}:00Z", "sha": sha}

    events = [wait("s1", 0), wait("proof:s1", 1), wait("proof:s2", 2), wait("proven:s1", 3)]
    assert set(check_waits([_record(*events)])) == {"s1", "proof:s2"}
    again = check_waits([_record(*events, wait("proof:s1", 4))])
    assert again["proof:s1"].minute == 4


def test_an_unread_timeout_clock_ends_with_its_train_or_its_lost_slot() -> None:
    """l-tests-r5 (spec 2026-12-batch-ci-reliability R17): nothing stands between trains, and
    a lost slot's combination never reached CI, so neither keeps an unread clock; another
    sha's, and every other kind of wait, are kept until then."""
    from fr.triage.queue_facts import check_waits

    def wait(sha: str, minute: int) -> dict[str, Any]:
        return {"kind": "queue_wait", "at": f"2026-11-20T10:{minute:02}:00Z", "sha": sha}

    unread = [wait("timeout-unread:s1", 0), wait("timeout-unread:s2", 1), wait("proof:s3", 2)]
    lost = {"kind": "queue_slot_lost", "at": "2026-11-20T10:03:00Z", "slot": 1, "sha": "s1"}
    assert set(check_waits([_record(*unread, lost)])) == {"timeout-unread:s2", "proof:s3"}
    end = {"kind": "train_end", "at": "2026-11-20T10:03:00Z"}
    assert set(check_waits([_record(*unread, end)])) == {"proof:s3"}
    again = check_waits([_record(*unread, end, wait("timeout-unread:s1", 4))])
    assert again["timeout-unread:s1"].minute == 4
