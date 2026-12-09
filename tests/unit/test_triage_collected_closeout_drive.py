"""The driver's collected close-out (spec 2026-10-14-exit-gates R15, R27, §D).

`drive_pass` step 2 plans at most ONE `closeout` per repo, covering every landed batch
that is not gated, not held and not closed out, and none while a previous collected
close-out (its start marker) is under way. Step 3 plans per marker, never per member:
membership is what the verb recorded, or what the PR body lists after a crash. The pass
is pure: these tests hand-build the `Snapshot`; the executor tests run the drive command
over the in-memory forge.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, OLD_ARTIFACT_ROOT
from fr.triage.batch_drive import (
    attributed,
    batch_item_id,
    closeout_event,
    collected_item_id,
    drive_pass,
)
from fr.triage.ci_rerun import RerunVerdict
from fr.triage.model import CollectedCloseout, load_judgements
from fr.triage.wave_driver import WaveDriver

from tests.unit.test_triage_batch_closeout_cmd import _landed as _world_landed
from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive import NOW, REPO, _dispatched, _kinds, _live, _snap
from tests.unit.test_triage_batch_drive_cmd import (
    DriveCheckout,
    World,
    _drive,
    _lines,
    _queued,
    _sandbox,  # noqa: F401 - the drive tests' autouse sandbox
    checkout_fixture,  # noqa: F401 - registered as `checkout`
    clone_policy_from_forge,
    runner_fixture,  # noqa: F401 - registered as `runner`
    world_fixture,  # noqa: F401 - registered as `world`
)

DAY = NOW.date().isoformat()
FIRST = f"chore/closeout-{DAY}-1"
ITEM = f"{REPO}/run/closeout-{DAY}-1"


def _landed(*bids: str, **kw: Any) -> Any:
    batches = [_dispatched(b, i, events=kw.pop(f"{b}_events", [])) for i, b in enumerate(bids, 1)]
    merged_at = {b: NOW - timedelta(hours=1) for b in bids}
    return _snap(batches, dict.fromkeys(bids, "merged"), merged_at=merged_at, **kw)


def _recorded(archive: str = FIRST, run: str | None = "r", **kw: Any) -> list[dict[str, Any]]:
    return [{"kind": "closeout", "at": "2026-10-02T11:00:00Z", "runner": "fake",
             "handle": f"{REPO}/run/{archive.removeprefix('chore/')}", "run": run,
             "archive": archive, **kw}]  # fmt: skip


def _marker(**kw: Any) -> CollectedCloseout:
    kw.setdefault("at", datetime(2026, 10, 2, 11, 0, tzinfo=UTC))
    kw.setdefault("runner", "fake")
    return CollectedCloseout(repo=REPO, item=ITEM, branch=FIRST, **kw)


def _hold(reason: str = "`fr archive` exited 2: Test Plan step 2 has no outcome") -> dict[str, Any]:
    return {"kind": "closeout_hold", "at": "2026-10-02T11:30:00Z", "item": ITEM, "reason": reason}


# ------------------------------------------------------------- step 2 (R15)


def test_three_landed_batches_in_one_repo_get_one_collected_closeout() -> None:
    plan = drive_pass(_landed("a", "b", "c"))

    (action,) = [a for a in plan.actions if a.kind == "closeout"]
    assert action.items == ("a", "b", "c")
    assert action.key == f"closeout-{DAY}-1"
    assert collected_item_id(REPO, action.key) in action.detail
    assert plan.summary.closing == 3


def test_two_repos_get_one_collected_closeout_each() -> None:
    snap = _landed("a", "b", repos={"a": REPO, "b": "derio-net/other"})
    assert sorted(a.items for a in drive_pass(snap).actions if a.kind == "closeout") == [
        ("a",), ("b",)]  # fmt: skip


def test_none_starts_while_a_previous_collected_closeout_is_under_way() -> None:
    plan = drive_pass(_landed("a", "b", closeouts=(_marker(planned=["a"]),)))
    assert [a for a in plan.actions if a.kind == "closeout"] == []


def test_the_next_collected_closeout_takes_the_next_number_once_the_last_merged() -> None:
    snap = _landed("a", "b", a_events=_recorded(archived=900),
                   closeouts=(_marker(pr=900, merged=True),))  # fmt: skip
    (action,) = [a for a in drive_pass(snap).actions if a.kind == "closeout"]
    assert action.items == ("b",) and action.key == f"closeout-{DAY}-2"


def test_p6_r1_a_live_session_of_the_next_item_is_never_started_twice() -> None:
    snap = _landed("a", existing=frozenset({ITEM}))
    assert [a for a in drive_pass(snap).actions if a.kind == "closeout"] == []


def test_a_gated_batch_never_joins_a_collected_closeout() -> None:
    from fr.triage.batch_drive import GateLedger

    snap = _landed("a", "b", ledgers={"b": GateLedger(pr=7, labels=frozenset({"gate:tester"}))})
    assert [a.items for a in drive_pass(snap).actions if a.kind == "closeout"] == [("a",)]


def test_p6_r3_a_held_batch_is_a_need_never_a_member_and_the_board_agrees(
    tmp_path: Path, world: World
) -> None:
    from fr.triage.views import needs_you

    snap = _landed("a", "b", b_events=[_hold()])
    plan = drive_pass(snap)
    assert [a.items for a in plan.actions if a.kind == "closeout"] == [("a",)]
    (held,) = [a for a in plan.actions if a.kind == "closeout-held"]
    assert "Test Plan step 2" in held.detail and "fr triage batch closeout b --yes" in held.detail

    # the board's facts-only plan reads the same hold from the judgements
    from tests.unit.test_triage_batch_drive_cmd import _batch, _dispatch_event, _state

    hold = ("      - {kind: closeout_hold, at: '2026-10-02T11:30:00Z', item: x, "
            "reason: archive held}\n")  # fmt: skip
    world.issues.update({1: "closed", 2: "closed"})
    for n, bid in ((101, "b1"), (102, "b2")):
        world.pr(n, f"feat/batch-{bid}", [n - 100], state="MERGED",
                 merged_at=(NOW - timedelta(hours=1)).isoformat())  # fmt: skip
    b1 = _batch("b1", 1, events=_dispatch_event("b1"))
    b2 = _batch("b2", 2, events=_dispatch_event("b2") + hold)
    path = _state(tmp_path, world, b1, b2) / "judgements.yaml"
    path.write_text(path.read_text("utf-8").replace("schema: 3\n", "schema: 10\n", 1), "utf-8")
    rows = [n for n in needs_you(world.facts(), load_judgements(path)) if n.kind == "closeout-held"]
    assert [(n.ref, "fr triage batch closeout b2 --yes" in n.text) for n in rows] == [("b2", True)]


# -------------------------------------------------------- attributed (§D)


def test_attributed_accepts_the_shared_head_for_a_trusted_author_even_with_no_run() -> None:
    batch = _dispatched("d", 1, skill="debug", events=_recorded(run=None))
    event = closeout_event(batch)
    assert event is not None
    assert attributed(_live(900, "h900", head_ref=FIRST, trusted=True), batch, event)
    assert not attributed(_live(901, "h", head_ref=FIRST, trusted=False), batch, event)
    other = _live(902, "h", head_ref=f"chore/closeout-{DAY}-2", trusted=True)
    assert not attributed(other, batch, event)


# ------------------------------------------- step 3: one step per marker (§D)


FILES = (
    f"D\t{ARTIFACT_ROOT}/runs/r.yaml",
    f"A\t{ARTIFACT_ROOT}/implemented/runs/r.yaml",
)


def _shared(**kw: Any) -> Any:
    kw.setdefault("mergeable", "MERGEABLE")
    kw.setdefault("files", (f"{ARTIFACT_ROOT}/implemented/plans/p/_meta.yaml",))
    kw.setdefault("trusted", True)
    return _live(900, kw.pop("head", "h900"), head_ref=FIRST, base="main", **kw)


def _anchored(members: tuple[str, ...], **kw: Any) -> CollectedCloseout:
    """The marker as the verb records it after its push (R15's trust anchor)."""
    kw.setdefault("files", list(FILES))
    return _marker(pr=900, head="h900", members=list(members), **kw)


def _under_way(pr: Any, *bids: str, handbacks: list[dict[str, Any]] | None = None,
               **kw: Any) -> Any:  # fmt: skip
    """*bids* closed out onto PR #900; the driver's own reads agree with the record."""
    events = {f"{b}_events": [*_recorded(), *(handbacks or [])] for b in bids}
    reads: dict[str, Any] = {
        "collected_diff": {ITEM: frozenset(FILES)}, "collected_commits": {ITEM: ("h900",)},
        "collected_narrowed": {ITEM: frozenset()}, "collected_body_closes": {ITEM: frozenset()},
    }  # fmt: skip
    for key in list(reads):
        if key in kw:
            reads[key] = kw.pop(key)
    marker = kw.pop("marker", _anchored(bids))
    return _landed(*bids, closeouts=(marker,), collected_prs={ITEM: pr}, **reads, **events,
                   **kw)  # fmt: skip


def _kinds_of(snap: Any) -> list[str]:
    """The pass's action kinds, and `admitted` once for each close-out PR it admits to the
    queue (R32: the PR a close-out would have merged, whose merge is the queue's now)."""
    plan = drive_pass(snap)
    return [k for k, _ in _kinds(plan.actions)] + ["admitted" for _ in plan.admitted]


def test_a_green_mergeable_recorded_pr_is_readied_and_merged_at_the_recorded_head() -> None:
    plan = drive_pass(_under_way(_shared(draft=True), "a", "b", "c"))
    (entry,) = plan.admitted.values()
    assert (entry.kind, entry.pr.number, entry.pr.head, entry.pr.draft, entry.batch) == (
        "closeout", 900, "h900", True, "a")  # fmt: skip
    assert not [a for a in plan.actions if a.kind in ("closeout-handback", "closeout-stuck")]


def test_a_collected_pr_not_yet_known_mergeable_waits() -> None:
    plan = drive_pass(_under_way(_shared(mergeable="UNKNOWN"), "a"))
    assert plan.admitted == {} and not [a for a in plan.actions if a.kind == "closeout-handback"]


# p6b-r1: the forge's file list is a writer's; only the driver's own diff counts


def test_p6b_r1_a_code_change_the_forge_file_list_hides_is_never_auto_merged() -> None:
    """Attack: push a code change onto the recorded file set's branch while the forge's
    `files` still shows only docs (truncated or stale): the driver's own diff sees it."""
    hidden = frozenset({*FILES, "A\tpackages/fr/src/fr/backdoor.py"})
    snap = _under_way(_shared(files=(f"{ARTIFACT_ROOT}/runs/r.yaml",)), "a",
                      collected_diff={ITEM: hidden})  # fmt: skip
    plan = drive_pass(snap)
    assert plan.admitted == {}
    (need,) = [a for a in plan.actions if a.kind == "closeout-needs-review"]
    assert "packages/fr/src/fr/backdoor.py" in need.detail


@pytest.mark.parametrize("path", [
    f"{OLD_ARTIFACT_ROOT}/workflows/fr-goal.yaml", f"{OLD_ARTIFACT_ROOT}/verifications/x.yaml",
    f"{ARTIFACT_ROOT}/plans/p/_meta.yaml", ".github/workflows/ci.yml",
])  # fmt: skip
def test_p6b_r1_only_an_archives_paths_are_ever_auto_merged(path: str) -> None:
    """Attack: the recorded set itself carries a non-archive path (a manifest the driver
    resolves, a live plan modified rather than moved): never merged without approval."""
    files = [*FILES, f"M\t{path}"]
    snap = _under_way(_shared(), "a", marker=_anchored(("a",), files=files),
                      collected_diff={ITEM: frozenset(files)})  # fmt: skip
    assert "admitted" not in _kinds_of(snap) and "closeout-needs-review" in _kinds_of(snap)


def test_p6b_r1_an_unreadable_diff_is_never_auto_merged() -> None:
    snap = _under_way(_shared(), "a", collected_diff={ITEM: None})
    assert "admitted" not in _kinds_of(snap) and "closeout-needs-review" in _kinds_of(snap)


# p6b-r3: membership is the verb's record, never the PR body


def test_p6b_r3_an_unrecorded_pr_is_a_need_never_reconciled_from_its_body() -> None:
    """Attack: open a PR on the marker's branch whose body lists any batches: the driver
    records nothing from it and merges nothing."""
    snap = _landed("a", "b", closeouts=(_marker(pr=900, planned=["a", "b"]),),
                   collected_prs={ITEM: _shared()})  # fmt: skip
    plan = drive_pass(snap)
    (need,) = [a for a in plan.actions if a.kind == "closeout-unrecorded"]
    assert f"--branch {FIRST} --yes" in need.detail
    assert plan.admitted == {} and not [a for a in plan.actions if a.kind == "closeout"]


# p6b-r4: only the head the verb pushed, from the repo itself, alone past the base


@pytest.mark.parametrize(("pr", "reads"), [
    (_shared(head="h999"), {}),  # a commit pushed after the verb's: another head
    (_shared(), {"collected_commits": {ITEM: ("h900", "h0ld")}}),  # an extra commit
    (_shared(trusted=False), {}),  # a fork's PR, or a foreign author's, on the branch name
])  # fmt: skip
def test_p6b_r4_any_head_commit_or_author_but_the_verbs_is_never_auto_merged(
    pr: Any, reads: dict[str, Any]
) -> None:
    snap = _under_way(pr, "a", **reads)
    assert "admitted" not in _kinds_of(snap) and "closeout-needs-review" in _kinds_of(snap)


# wave-merge-queue R16: the verb's migration commit, then the recorded head


MOVED = f"M\t{ARTIFACT_ROOT}/runs/r.yaml"  # modified by the migration, then moved by the archive


def _migrated(changed: Any, commits: tuple[str, ...] = ("h900", "m0")) -> Any:
    return _under_way(_shared(), "a", collected_commits={ITEM: commits},
                      collected_migration={ITEM: changed})  # fmt: skip


def test_r16_a_migration_commit_of_files_the_archive_moves_is_admitted() -> None:
    assert "admitted" in _kinds_of(_migrated(frozenset({MOVED})))


@pytest.mark.parametrize("changed", [
    frozenset({MOVED, "M\tpackages/fr/src/fr/backdoor.py"}),  # a file the archive does not move
    frozenset({f"A\t{ARTIFACT_ROOT}/runs/r.yaml"}),  # it adds rather than modifies
    frozenset({f"D\t{ARTIFACT_ROOT}/runs/r.yaml"}),  # it deletes
    frozenset({f"M\t{ARTIFACT_ROOT}/runs/other.yaml"}),  # a live artifact the archive leaves
    None,  # unreadable
])  # fmt: skip
def test_r16_a_migration_commit_changing_anything_else_needs_review(changed: Any) -> None:
    snap = _migrated(changed)
    assert "admitted" not in _kinds_of(snap) and "closeout-needs-review" in _kinds_of(snap)


def test_r16_the_recorded_head_must_be_the_newest_of_the_two_commits() -> None:
    snap = _migrated(frozenset({MOVED}), commits=("m0", "h900"))
    assert "admitted" not in _kinds_of(snap)


def test_r16_two_commits_with_no_migration_read_are_never_admitted() -> None:
    snap = _under_way(_shared(), "a", collected_commits={ITEM: ("h900", "m0")})
    assert "admitted" not in _kinds_of(snap) and "closeout-needs-review" in _kinds_of(snap)


# p6b-r5: Closes is the recorded set, against today's narrowing, in this repo only


@pytest.mark.parametrize(("body", "narrowed"), [
    ({f"{REPO}#7", f"{REPO}#99"}, frozenset()),  # an issue added to the body
    ({f"{REPO}#7", "derio-net/other#7"}, frozenset()),  # another repo's issue
    ({f"{REPO}#7"}, frozenset({f"{REPO}#7"})),  # narrowed since the record
])  # fmt: skip
def test_p6b_r5_a_body_closing_anything_but_the_recorded_issues_is_never_auto_merged(
    body: set[str], narrowed: frozenset[str]
) -> None:
    snap = _under_way(_shared(), "a", marker=_anchored(("a",), closes=[f"{REPO}#7"]),
                      collected_body_closes={ITEM: frozenset(body)},
                      collected_narrowed={ITEM: narrowed})  # fmt: skip
    assert "admitted" not in _kinds_of(snap) and "closeout-needs-review" in _kinds_of(snap)


def test_p6b_r5_the_recorded_closes_merge() -> None:
    snap = _under_way(_shared(), "a", marker=_anchored(("a",), closes=[f"{REPO}#7"]),
                      collected_body_closes={ITEM: frozenset({f"{REPO}#7"})})  # fmt: skip
    assert "admitted" in _kinds_of(snap)


def test_a_conflicting_collected_pr_is_handed_back_once_to_its_session() -> None:
    plan = drive_pass(_under_way(_shared(mergeable="CONFLICTING"), "a", "b"))
    (back,) = [a for a in plan.actions if a.kind == "closeout-handback"]
    assert (back.key, back.head, back.items, back.checks) == (ITEM, "h900", ("a", "b"),
                                                              ("merge conflict",))  # fmt: skip


def test_a_red_collected_pr_is_handed_back_naming_its_failing_checks() -> None:
    pr = _shared(checks="failing", failing=("lint", "test"))
    (back,) = [a for a in drive_pass(_under_way(pr, "a")).actions if a.kind == "closeout-handback"]
    assert back.checks == ("lint", "test")


def test_a_failing_closeout_pr_with_a_rerun_verdict_is_rerun_not_handed_back() -> None:
    pr = _shared(checks="failing", failing=("ci-ok",), rerun=RerunVerdict("rerun", (5,)))
    plan = drive_pass(_under_way(pr, "a"))
    (again,) = [a for a in plan.actions if a.kind == "ci-rerun"]
    assert (again.runs, again.pr, again.head) == ((5,), 900, "h900")
    assert "closeout-handback" not in _kinds_of(_under_way(pr, "a"))


def test_a_conflicting_closeout_pr_is_handed_back_whatever_the_verdict() -> None:
    pr = _shared(mergeable="CONFLICTING", checks="failing", failing=("ci-ok",),
                 rerun=RerunVerdict("rerun", (5,)))  # fmt: skip
    kinds = _kinds_of(_under_way(pr, "a"))
    assert "closeout-handback" in kinds and "ci-rerun" not in kinds


def _handback(head: str, delivered: str = "session") -> dict[str, Any]:
    return {"kind": "closeout_handback", "at": "2026-10-02T11:30:00Z", "item": ITEM, "pr": 900,
            "head": head, "reason": "merge conflict", "delivered": delivered}  # fmt: skip


def test_a_hand_back_at_this_head_is_never_repeated() -> None:
    snap = _under_way(_shared(mergeable="CONFLICTING"), "a", "b", handbacks=[_handback("h900")])
    kinds = _kinds_of(snap)
    assert "closeout-handback" not in kinds and "closeout-stuck" not in kinds


def test_a_second_failure_at_a_later_head_is_a_stuck_need() -> None:
    """R27: the budget is ONE per close-out item, counted across its members."""
    snap = _landed("a", "b", closeouts=(_anchored(("a", "b")),),
                   collected_prs={ITEM: _shared(mergeable="CONFLICTING", head="h901")},
                   a_events=[*_recorded(), _handback("h900")], b_events=_recorded())  # fmt: skip
    plan = drive_pass(snap)
    (stuck,) = [a for a in plan.actions if a.kind == "closeout-stuck"]
    assert stuck.key == ITEM and stuck.items == ("a", "b")
    assert plan.summary.blocked == 1


def test_a_hand_back_no_session_took_is_a_stuck_need_at_once() -> None:
    snap = _under_way(_shared(mergeable="CONFLICTING"), "a", handbacks=[_handback("h900", "none")])
    assert "closeout-stuck" in _kinds_of(snap)


# p6b-r10: the budget is the item's, members or not; a reopened PR is never merged


def test_p6b_r10_the_hand_back_budget_holds_with_no_member_event() -> None:
    """Attack: a member's events lost (or none recorded) must not reset the budget."""
    marker = _anchored(("a",), handed=["h900"])
    snap = _landed("a", closeouts=(marker,),
                   collected_prs={ITEM: _shared(mergeable="CONFLICTING", head="h901")})  # fmt: skip
    assert "closeout-stuck" in _kinds_of(snap) and "closeout-handback" not in _kinds_of(snap)


def test_p6b_r10_a_closed_then_reopened_pr_is_a_need_and_never_merged() -> None:
    snap = _landed("a", closeouts=(_anchored(("a",), closed=True),),
                   collected_reopened={ITEM: _shared()})  # fmt: skip
    kinds = _kinds_of(snap)
    assert "closeout-reopened" in kinds and "admitted" not in kinds


# p6b-r6: a hand run that died with nothing pushed never wedges the repo


def test_p6b_r6_a_stale_hand_marker_with_no_branch_and_no_pr_is_abandoned() -> None:
    snap = _landed("a", closeouts=(_marker(runner="hand", planned=["a"]),),
                   closeout_probed=frozenset({ITEM}))  # fmt: skip
    assert "closeout-abandoned" in _kinds_of(snap)


def test_p6_r5_a_collected_pr_closed_unmerged_ends_the_closeout_and_its_batches_are_owed() -> None:
    closed = _shared(state="CLOSED")
    plan = drive_pass(_under_way(closed, "a"))
    (ended,) = [a for a in plan.actions if a.kind == "closeout-pr-closed"]
    assert ended.key == ITEM
    # recorded closed: the next pass re-collects a, on the next number
    after = _landed("a", a_events=_recorded(), closeouts=(_marker(pr=900, closed=True),))
    (again,) = [a for a in drive_pass(after).actions if a.kind == "closeout"]
    assert again.items == ("a",) and again.key == f"closeout-{DAY}-2"


def test_the_closeout_hand_back_budget_is_its_own_and_conflict_decisions_is_unchanged() -> None:
    from fr.triage.batch_drive import HANDBACKS_PER_DISPATCH, conflict_decision

    assert HANDBACKS_PER_DISPATCH == 2
    assert conflict_decision([], "h", ["p"], []).kind == "handback"


# ------------------------------------------------------- the event (schema 10)


def test_the_closeout_events_move_the_judgements_schema() -> None:
    from fr.triage.model import JUDGEMENTS_READS, JUDGEMENTS_SCHEMA, Judgements

    assert JUDGEMENTS_SCHEMA == 16 and 10 in JUDGEMENTS_READS
    judged = {"tiers": [{"n": 1, "title": "Now"}], "issues": {"super-fr#1": {"tier": 1}}}
    batch = {"id": "a", "title": "a", "ids": ["super-fr#1"],
             "events": [*_recorded(), _handback("h900"), _hold()]}  # fmt: skip
    got = Judgements.model_validate({"schema": 10, **judged, "batches": [batch]})
    assert [e.kind for e in got.batches[0].events][1:] == ["closeout_handback", "closeout_hold"]
    with pytest.raises(ValueError, match="schema"):
        Judgements.model_validate({"schema": 9, **judged, "batches": [batch]})
    with pytest.raises(ValueError, match="schema 10"):
        Judgements.model_validate({"schema": 9, "closeouts": [_marker().model_dump(mode="json")]})
    older = {**batch, "events": _recorded()}
    assert Judgements.model_validate({"schema": 9, **judged, "batches": [older]}).schema_ == 9


# ------------------------------------------------------ the executor (§E)

CMD_DAY = "2026-10-02"  # the drive tests' NOW
CMD_BRANCH = f"chore/closeout-{CMD_DAY}-1"
CMD_ITEM = f"{REPO}/run/closeout-{CMD_DAY}-1"


def test_p6_r1_the_driver_records_a_start_marker_and_never_a_members_event(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner
) -> None:
    _world_landed(world, tmp_path, "b1", "b2", "b3")
    checkout.released = True

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    (item,) = runner.dispatched
    assert item.id == CMD_ITEM
    assert f"fr triage batch closeout b1 b2 b3 --branch {CMD_BRANCH} --yes" in item.payload["brief"]
    judgements = load_judgements(tmp_path / "judgements.yaml")
    assert [e.kind for b in judgements.batches for e in b.events] == ["dispatch"] * 3
    (marker,) = judgements.closeouts
    assert (marker.item, marker.branch, marker.planned) == (CMD_ITEM, CMD_BRANCH,
                                                            ["b1", "b2", "b3"])  # fmt: skip
    code, out = _drive(tmp_path, "--once", "--yes")  # under way: nothing starts again
    assert len(runner.dispatched) == 1 and _lines(out, "closeout") == []


def _started(world: World, tmp_path: Path, *bids: str, checkout: Any = None,
             **pr: Any) -> Path:  # fmt: skip
    """*bids* landed and closed out by the verb onto PR #900, open on the shared branch,
    with the verb's record (head, members, diff, closes) on the marker."""
    from tests.unit.test_triage_batch_drive_cmd import _batch, _dispatch_event, _state

    rec = (f"      - {{kind: closeout, at: '2026-10-02T11:00:00Z', runner: fake, "
           f"handle: {CMD_ITEM}, archive: {CMD_BRANCH}}}\n")  # fmt: skip
    batches = []
    for i, bid in enumerate(bids, 1):
        world.issues[i] = "closed"
        world.pr(100 + i, f"feat/batch-{bid}", [i], state="MERGED",
                 merged_at=(NOW - timedelta(hours=1)).isoformat())  # fmt: skip
        batches.append(_batch(bid, i, events=_dispatch_event(bid) + rec))
    body = f"<!-- fr:closeout-members {','.join(bids)} -->\nCloses {REPO}#7"
    world.pr(900, CMD_BRANCH, [], **{"mergeable": "MERGEABLE", "body": body,
                                     "files": [f"{ARTIFACT_ROOT}/runs/r.yaml"], **pr})  # fmt: skip
    target = _state(tmp_path, world, *batches)
    path = target / "judgements.yaml"
    files = list(FILES)
    if checkout is not None:  # the driver's own diff: what is really on the head
        checkout.status["sha-900"] = frozenset(pr.pop("diff", files))
    marker = CollectedCloseout(repo=REPO, item=CMD_ITEM, branch=CMD_BRANCH, runner="fake",
                               at=datetime(2026, 10, 2, 11, 0, tzinfo=UTC), pr=900,
                               head="sha-900", members=list(bids), files=files,
                               closes=[f"{REPO}#7"])  # fmt: skip
    import yaml

    block = yaml.safe_dump({"closeouts": [marker.model_dump(mode="json", exclude_defaults=True)]},
                           sort_keys=False)  # fmt: skip
    path.write_text(path.read_text("utf-8").replace("schema: 3\n", "schema: 10\n", 1) + block)
    return target


def test_p6_r8_the_collected_pr_is_a_queue_entry_and_once_landed_unlabels_what_it_closed(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner
) -> None:
    _started(world, tmp_path, "b1", "b2", checkout=checkout, draft=True)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert _queued(world) == ["closeout#900"]  # R32: an entry, between waves; never merged here
    assert "pr_merge 900" not in world.calls and "label 7" not in world.calls
    world.prs[900].update(state="MERGED", merged_at=NOW.isoformat())  # the queue landed it
    code, out = _drive(tmp_path, "--once", "--yes")
    assert "label 7" in world.calls  # fr:awaiting-live off the issue its body Closes
    judgements = load_judgements(tmp_path / "judgements.yaml")
    assert {b.id: closeout_event(b).archived for b in judgements.batches} == {  # type: ignore[union-attr]
        "b1": 900, "b2": 900}  # fmt: skip
    assert judgements.closeouts[0].merged


def test_p3_r2_labels_off_leaves_a_landed_collected_prs_closes_labelled(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """R9: under `forge.labels: off` on the batch repo the merge stands and
    `fr:awaiting-live` is not removed (no label write of an off kind), said once."""
    _started(world, tmp_path, "b1", "b2", checkout=checkout, draft=True)
    world.files[".fr/settings.yaml"] = "forge:\n  labels: 'off'\n"
    clone_policy_from_forge(monkeypatch, world, REPO)

    code, out = _drive(tmp_path, "--once", "--yes")
    world.prs[900].update(state="MERGED", merged_at=NOW.isoformat())  # the queue landed it
    code, out = _drive(tmp_path, "--once", "--yes")

    assert "pr_merge 900" not in world.calls
    assert "label 7" not in world.calls
    assert "fr:awaiting-live left on PR #900's closes: forge.labels: off" in out


def test_p6_r6_a_collected_pr_touching_code_is_never_auto_merged(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner
) -> None:
    _started(
        world, tmp_path, "b1", checkout=checkout, diff=[*FILES, "A\tscripts/x.sh"], labels=[]
    )  # the forge's file list says docs only; no approved-fr (gh#1497 would release it)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert "pr_merge 900" not in world.calls
    (line,) = _lines(out, "closeout-needs-review")
    assert "scripts/x.sh" in line


def test_a_conflicting_collected_pr_is_handed_back_once_and_recorded_on_each_member(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import triage_batch_cmd

    from tests.unit.test_triage_batch_drive_cmd import MessengerRunner

    messenger = MessengerRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: messenger)
    _started(world, tmp_path, "b1", "b2", checkout=checkout, mergeable="CONFLICTING")

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    ((item, text),) = messenger.messages
    assert item == CMD_ITEM and CMD_BRANCH in text and "PR #900" in text
    backs = {
        b.id: [(e.item, e.head) for e in b.events if e.kind == "closeout_handback"]  # type: ignore[union-attr]
        for b in load_judgements(tmp_path / "judgements.yaml").batches
    }
    assert backs == dict.fromkeys(("b1", "b2"), [(CMD_ITEM, "sha-900")])
    _drive(tmp_path, "--once", "--yes")
    assert len(messenger.messages) == 1


def test_p6_r5_a_closed_collected_pr_is_recorded_once_and_its_batches_are_owed(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner
) -> None:
    _started(world, tmp_path, "b1", checkout=checkout, state="CLOSED")
    checkout.released = True

    code, out = _drive(tmp_path, "--once", "--yes")

    assert len(_lines(out, "closeout-pr-closed")) == 1, out
    assert load_judgements(tmp_path / "judgements.yaml").closeouts[0].closed
    code, out = _drive(tmp_path, "--once", "--yes")  # owed again: a fresh close-out
    assert _lines(out, "closeout-pr-closed") == []
    assert [i.id for i in runner.dispatched] == [f"{REPO}/run/closeout-{CMD_DAY}-2"]


def test_a_hand_back_no_session_took_is_a_need_on_the_board(tmp_path: Path, world: World) -> None:
    from fr.triage.views import NEED_LABELS, needs_you

    target = _started(world, tmp_path, "b1", "b2", mergeable="CONFLICTING")
    path = target / "judgements.yaml"
    none = (f"      - {{kind: closeout_handback, at: '2026-10-02T11:30:00Z', item: {CMD_ITEM}, "
            "pr: 900, head: sha-900, reason: merge conflict, delivered: none}\n")  # fmt: skip
    end = f"archive: {CMD_BRANCH}}}\n"
    path.write_text(path.read_text("utf-8").replace(end, end + none))
    needs = [
        n for n in needs_you(world.facts(), load_judgements(path)) if n.kind == "closeout-stuck"
    ]
    assert len(needs) == 1 and "PR #900" in needs[0].text
    assert {"closeout-stuck", "closeout-held", "closeout-pr-closed",
            "closeout-needs-review"} <= NEED_LABELS.keys()  # fmt: skip


def test_p6b_r2_a_collected_pr_with_no_check_results_is_never_green(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner
) -> None:
    """Attack: a head no CI ever reported on (checks never registered, or results only for
    another head) must not read green and merge."""
    _started(world, tmp_path, "b1", checkout=checkout)
    world.checks[900] = []
    world.all_checks[900] = {"pass": 0, "fail": 0, "pending": 0}

    code, out = _drive(tmp_path, "--once", "--yes")

    assert "pr_merge 900" not in world.calls, out


# ------------------------------------- gh#1494: the collected close-out session closes


def _closed_out(*bids: str, finished: tuple[str, ...] | None = None, **kw: Any) -> Any:
    """*bids* collected onto PR #900 on FIRST, merged; the ones in *finished* (default:
    all) archived. Every batch's and the collected item's session is live."""
    done = bids if finished is None else finished
    events = {f"{b}_events": _recorded(**({"archived": 900} if b in done else {})) for b in bids}
    events.update({k: kw.pop(k) for k in list(kw) if k.endswith("_events")})
    marker = _anchored(bids, merged=True, planned=list(bids))
    sessions = frozenset({ITEM, *(batch_item_id(REPO, b) for b in bids)})
    return _landed(*bids, closeouts=(marker,), close_sessions=True, sessions=sessions,
                   **events, **kw)  # fmt: skip


def test_gh1494_the_collected_closeout_session_closes_with_its_last_finished_batch() -> None:
    plan = drive_pass(_closed_out("a", "b"))
    closed = {i for a in plan.actions if a.kind == "close" for i in a.items}
    assert ITEM in closed
    assert sum(ITEM in a.items for a in plan.actions if a.kind == "close") == 1


def test_gh1494_the_collected_session_stays_while_one_of_its_batches_is_unfinished() -> None:
    plan = drive_pass(_closed_out("a", "b", finished=("a",)))
    closed = {i for a in plan.actions if a.kind == "close" for i in a.items}
    assert ITEM not in closed
    assert batch_item_id(REPO, "a") in closed


def test_gh1494_a_collected_session_whose_pr_is_unmerged_stays() -> None:
    snap = _closed_out("a")
    snap = replace(snap, closeouts=(_anchored(("a",), planned=["a"]),))
    plan = drive_pass(snap)
    assert ITEM not in {i for a in plan.actions if a.kind == "close" for i in a.items}


def test_gh1494_a_held_planned_batch_keeps_the_collected_session() -> None:
    """A batch the close-out planned but held (closeout_hold) is the operator's to look
    at through that session: never closed while it is unfinished."""
    snap = _closed_out("a", "b", finished=("a",), b_events=[_hold()])
    snap = replace(snap, closeouts=(_anchored(("a",), merged=True, planned=["a", "b"]),))
    plan = drive_pass(snap)
    assert ITEM not in {i for a in plan.actions if a.kind == "close" for i in a.items}


# ------------- gh#1497: approved-fr admits a closeout-needs-review PR to the queue


def test_gh1497_an_approved_held_closeout_pr_is_admitted_at_its_live_head() -> None:
    from fr.triage.approval import Approved

    snap = _under_way(_shared(head="h999"), "a", "b",
                      collected_approvals={ITEM: Approved("h999")})  # fmt: skip
    plan = drive_pass(snap)
    assert "closeout-needs-review" not in [a.kind for a in plan.actions]
    (entry,) = plan.admitted.values()
    assert (entry.kind, entry.pr.number, entry.pr.head, entry.batch) == (
        "closeout", 900, "h999", "a")  # fmt: skip


@pytest.mark.parametrize("verdict", ["none", "unlabelled", "void", "first"])
def test_gh1497_a_held_closeout_pr_without_a_recorded_approval_stays_held(verdict: str) -> None:
    """`First` too: a label no `--yes` pass recorded never admits a held PR."""
    from fr.triage.approval import First, Unlabelled, Void

    approvals = {"none": {}, "unlabelled": {ITEM: Unlabelled()}, "void": {ITEM: Void("h900")},
                 "first": {ITEM: First("h999")}}  # fmt: skip
    snap = _under_way(_shared(head="h999"), "a", collected_approvals=approvals[verdict])
    kinds = _kinds_of(snap)
    assert "closeout-needs-review" in kinds and "admitted" not in kinds


def test_gh1497_an_approved_closeout_pr_still_waits_for_green_and_mergeable() -> None:
    from fr.triage.approval import Approved

    snap = _under_way(_shared(head="h999", mergeable="UNKNOWN"), "a",
                      collected_approvals={ITEM: Approved("h999")})  # fmt: skip
    kinds = _kinds_of(snap)
    assert "admitted" not in kinds and "closeout-needs-review" not in kinds


def test_gh1497_an_approval_never_admits_a_body_closing_other_issues() -> None:
    from fr.triage.approval import Approved

    snap = _under_way(_shared(head="h999"), "a", marker=_anchored(("a",), closes=[f"{REPO}#7"]),
                      collected_body_closes={ITEM: frozenset({f"{REPO}#7", f"{REPO}#99"})},
                      collected_approvals={ITEM: Approved("h999")})  # fmt: skip
    kinds = _kinds_of(snap)
    assert "closeout-needs-review" in kinds and "admitted" not in kinds


def test_gh1497_an_approval_never_admits_a_closes_set_it_could_not_check() -> None:
    from fr.triage.approval import Approved

    snap = _under_way(_shared(head="h999"), "a", collected_narrowed={ITEM: None},
                      collected_approvals={ITEM: Approved("h999")})  # fmt: skip
    kinds = _kinds_of(snap)
    assert "closeout-needs-review" in kinds and "admitted" not in kinds


def test_gh1497_the_driver_records_the_approval_on_the_queue_and_queues_the_held_pr(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner
) -> None:
    """End to end: the session's push moved the head past the recorded one (gh#1496's
    state); the operator's approved-fr is recorded on the queue's events at the live head
    and the PR becomes a queue entry there; the driver merges nothing itself."""
    from tests.unit.test_triage_batch_drive_cmd import _queued

    target = _started(world, tmp_path, "b1", "b2", checkout=checkout, head_oid="sha-901")
    checkout.status["sha-901"] = frozenset(FILES)
    checkout.patch_ids = {"sha-901": "p1"}

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert "approval of closeout PR #900 recorded at sha-901" in out
    assert _queued(world) == ["closeout#900"] and "pr_merge 900" not in world.calls
    judgements = load_judgements(target / "judgements.yaml")
    events = [e for q in judgements.queues for e in q.events if e.kind == "approval"]
    assert [(e.entry.pr, e.entry.kind, e.head) for e in events] == [(900, "closeout", "sha-901")]


def test_gh1497_a_push_that_changes_the_diff_voids_the_approval_and_the_pr_stays_held(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner
) -> None:
    from tests.unit.test_triage_batch_drive_cmd import _queued

    target = _started(world, tmp_path, "b1", checkout=checkout, head_oid="sha-901",
                      mergeable="UNKNOWN")  # fmt: skip
    checkout.status["sha-901"] = frozenset(FILES)
    checkout.patch_ids = {"sha-901": "p1", "sha-902": "p2"}
    code, out = _drive(tmp_path, "--once", "--yes")  # recorded at sha-901, not yet mergeable
    assert "approval of closeout PR #900 recorded at sha-901" in out
    world.prs[900].update(head_oid="sha-902", mergeable="MERGEABLE")  # a push changing the diff
    checkout.status["sha-902"] = frozenset(FILES)
    world.queue_plans.clear()

    code, out = _drive(tmp_path, "--once", "--yes")

    assert "approval of closeout PR #900 at sha-901 voided" in out
    assert _queued(world) == [] and "pr_merge 900" not in world.calls
    assert _lines(out, "closeout-needs-review")
    assert load_judgements(target / "judgements.yaml").closeouts[0].merged is False


# ------------------ gh#1569: a release-pending migration is a wait, never a hold


def test_gh1569_no_collected_closeout_starts_while_an_artifact_it_does_not_archive_is_stale() -> (
    None
):
    """Owed, never held: retried every pass, and a Need while it waits (nothing may migrate
    it unless someone does), so the drive never polls silently."""
    path = f"{ARTIFACT_ROOT}/runs/r.yaml"
    plan = drive_pass(_landed("a", "b", closeout_waits={REPO: path}))
    assert [a for a in plan.actions if a.kind == "closeout"] == []
    (wait,) = [
        a for a in plan.actions if a.kind == "blocked" and "waits for a migration" in a.detail
    ]
    assert path in wait.detail and "a, b" in wait.detail and "fr migrate artifacts" in wait.detail
    assert plan.summary.blocked >= 1
    again = drive_pass(_landed("a", "b", closeout_waits={REPO: path}))
    assert [a.kind for a in again.actions if "waits for a migration" in a.detail] == ["blocked"]


def test_gh1569_the_closeout_starts_once_nothing_it_leaves_alone_is_stale() -> None:
    plan = drive_pass(_landed("a", "b", closeout_waits={}))
    (start,) = [a for a in plan.actions if a.kind == "closeout"]
    assert start.items == ("a", "b")


def test_gh1569_the_driver_reports_the_wait_and_starts_no_session(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip

    _world_landed(world, tmp_path, "b1")
    checkout.released = True
    stale = f"{ARTIFACT_ROOT}/runs/r.yaml"
    monkeypatch.setattr(WaveDriver, "_closeout_waits",
                        lambda self, due, repos: {REPO: stale})  # fmt: skip

    code, out = _drive(tmp_path, "--once", "--yes")

    assert runner.dispatched == [] and load_judgements(tmp_path / "judgements.yaml").closeouts == []
    assert f"waits for a migration of {stale}" in out
    assert not any(e.kind == "closeout_hold"
                   for b in load_judgements(tmp_path / "judgements.yaml").batches
                   for e in b.events)  # fmt: skip
    monkeypatch.setattr(WaveDriver, "_closeout_waits", lambda self, due, repos: {})
    code, out = _drive(tmp_path, "--once", "--yes")  # the release migrated it
    (item,) = runner.dispatched
    assert item.id == CMD_ITEM


# ---------------- a revived close-out (spec 2026-12-01-restart-fresh-sessions R7-R9)


def test_a_revived_closeout_is_adopted_and_its_repo_starts_no_new_one() -> None:
    revived = _marker(planned=["a"], closed=True)
    snap = _landed(
        "a", closeouts=(revived,), collected_revived={ITEM: replace(_shared(), number=901)}
    )
    kinds = _kinds_of(snap)
    assert "closeout-adopt" in kinds and "closeout" not in kinds
    # the same abandoned marker with no late PR: its batches are owed a fresh close-out
    assert "closeout" in _kinds_of(_landed("a", closeouts=(revived,)))


def test_a_duplicate_closeout_need_is_raised_once() -> None:
    revived = _marker(planned=["a"], closed=True)
    other = _marker(planned=["a"]).model_copy(
        update={"item": f"{REPO}/run/closeout-{DAY}-2", "branch": f"chore/closeout-{DAY}-2"}
    )
    snap = _landed("a", closeouts=(revived, other),
                   collected_revived={ITEM: replace(_shared(), number=901)})  # fmt: skip
    (dup,) = [a for a in drive_pass(snap).actions if a.kind == "closeout-duplicate"]
    said = replace(snap, warned=frozenset({dup.head}))
    assert [a for a in drive_pass(said).actions if a.kind == "closeout-duplicate"] == []


def _revived_on_disk(world: World, tmp_path: Path, checkout: Any, **pr: Any) -> Path:
    """b1 landed; its close-out's marker was ended with no PR (abandoned), and PR #900 is
    open on its branch: the session kept working and pushed later."""
    import yaml

    target = _started(world, tmp_path, "b1", checkout=checkout, **pr)
    path = target / "judgements.yaml"
    text = path.read_text("utf-8")
    marker = CollectedCloseout(repo=REPO, item=CMD_ITEM, branch=CMD_BRANCH, runner="fake",
                               at=datetime(2026, 10, 2, 11, 0, tzinfo=UTC), planned=["b1"],
                               closed=True)  # fmt: skip
    block = yaml.safe_dump({"closeouts": [marker.model_dump(mode="json", exclude_defaults=True)]},
                           sort_keys=False)  # fmt: skip
    path.write_text(text[: text.index("closeouts:")] + block)
    return target


def test_the_driver_reopens_a_revived_marker_and_names_the_verb(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner
) -> None:
    _revived_on_disk(world, tmp_path, checkout)
    checkout.released = True

    code, out = _drive(tmp_path, "--once", "--yes")

    (line,) = _lines(out, "closeout-adopt")
    assert "#900" in line and f"fr triage batch closeout --branch {CMD_BRANCH} --yes" in line
    (marker,) = load_judgements(tmp_path / "judgements.yaml").closeouts
    assert marker.closed is False and marker.pr is None
    assert runner.dispatched == []  # no second close-out for the same batch


def test_the_snapshot_reads_a_revived_marker_only_for_an_open_trusted_pr(
    tmp_path: Path, world: World, checkout: DriveCheckout
) -> None:
    from fr.commands import triage_batch_cmd

    from tests.unit.triage_driver_helpers import make_driver

    state = _revived_on_disk(world, tmp_path, checkout)
    driver = make_driver(triage_batch_cmd._scope(REPO, None), state, named=None,
                         checkouts={REPO.lower(): None}, max_inflight=4, yes=False)  # fmt: skip
    judgements = load_judgements(state / "judgements.yaml")
    snap = driver.snapshot(world.facts(), judgements, NOW)
    assert snap.collected_revived[CMD_ITEM].number == 900
    assert snap.collected_reopened == {}
    # a closed marker that recorded its PR is never revived (it may be reopened instead)
    recorded = judgements.model_copy(
        update={"closeouts": [judgements.closeouts[0].model_copy(update={"pr": 899})]}
    )
    assert driver.snapshot(world.facts(), recorded, NOW).collected_revived == {}
    # an untrusted PR on the branch is never adopted
    world.prs[900]["author"] = "stranger"
    assert driver.snapshot(world.facts(), judgements, NOW).collected_revived == {}


def test_a_revived_marker_with_several_open_prs_names_the_extras_in_the_adopt_text() -> None:
    revived = _marker(planned=["a"], closed=True)
    snap = _landed(
        "a", closeouts=(revived,),
        collected_revived={ITEM: replace(_shared(), number=905)},
        collected_revived_extra={ITEM: (903, 901)},
    )  # fmt: skip
    (adopt,) = [a for a in drive_pass(snap).actions if a.kind == "closeout-adopt"]
    assert f"also open on {revived.branch}: #903, #901; close the extras" in adopt.detail


def test_the_snapshot_keeps_the_newest_revived_pr_and_carries_the_others(
    tmp_path: Path, world: World, checkout: DriveCheckout
) -> None:
    from fr.commands import triage_batch_cmd

    from tests.unit.triage_driver_helpers import make_driver

    state = _revived_on_disk(world, tmp_path, checkout)
    older = dict(world.prs[900])
    world.prs[899] = {**older, "number": 899}
    driver = make_driver(triage_batch_cmd._scope(REPO, None), state, named=None,
                         checkouts={REPO.lower(): None}, max_inflight=4, yes=False)  # fmt: skip
    snap = driver.snapshot(world.facts(), load_judgements(state / "judgements.yaml"), NOW)
    assert snap.collected_revived[CMD_ITEM].number == 900
    assert snap.collected_revived_extra[CMD_ITEM] == (899,)


def test_a_missed_marker_on_closeout_adopt_says_so_and_reopens_nothing(
    tmp_path: Path, world: World, checkout: DriveCheckout
) -> None:
    from fr.triage.batch_drive_types import Action

    state = _revived_on_disk(world, tmp_path, checkout)
    from fr.commands import triage_batch_cmd

    from tests.unit.triage_driver_helpers import make_driver

    driver = make_driver(triage_batch_cmd._scope(REPO, None), state, named=None,
                         checkouts={REPO.lower(): None}, max_inflight=4, yes=True)  # fmt: skip
    action = Action("closeout-adopt", "b1", "reopened: record it", pr=900, key="no/such/item")
    line, did, _ = driver._act(action, world.facts(), 0)
    assert did is False and "reopened:" not in line
    assert "not found" in line and "nothing reopened" in line
    assert load_judgements(state / "judgements.yaml").closeouts[0].closed is True


# ------------------------- quiet and stealth: an in-process close-out (spec 2026-12-03 R8, R9)


class QuietCloseOuts:
    """The two close-out ports of a quiet repo (`close_out_here`, `close_out_inputs_changed`),
    with every call recorded; `fr.closeout`'s own behaviour is tested in test_closeout_quiet.
    The placement is read through the driver's one reader, `_placement_of` (p8-r4)."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.reads: list[str] = []
        self.holds: tuple[str, ...] = ()  # what a close-out is held for now
        self.closed: set[str] = set()
        self.changed: datetime | None = None  # when the feature's files on fr last changed
        self.commands: tuple[str, ...] = ()  # what each hold names to record it
        self.notices: tuple[str, ...] = ()
        self.refuse: str | None = None  # a CloseOutRefused this text
        self.unreadable: str | None = None  # close_out_inputs_changed raises this text

    def close_out_here(self, root: Path, *, feature: str) -> Any:
        from fr.closeout import CloseOut, CloseOutRefused, Hold

        self.calls.append(feature)
        fid = feature.replace("/", "__")
        if self.refuse is not None:
            raise CloseOutRefused(self.refuse)
        if self.holds:
            holds = tuple(Hold(r, self.commands) for r in self.holds)
            return CloseOut("held", fid, feature, "m101", holds=holds, notices=self.notices)
        state = "already" if fid in self.closed else "closed"
        self.closed.add(fid)
        return CloseOut(state, fid, feature, "m101", commit="c" * 40,  # type: ignore[arg-type]
                        notices=self.notices)  # fmt: skip

    def close_out_inputs_changed(self, root: Path, *, feature: str) -> datetime | None:
        from fr.settings import SettingsError

        self.reads.append(feature)
        if self.unreadable is not None:
            raise SettingsError(self.unreadable)
        return self.changed


@pytest.fixture
def quiet_closeouts(monkeypatch: pytest.MonkeyPatch, checkout: DriveCheckout) -> QuietCloseOuts:
    """REPO keeps fr's artifacts on `fr` (quiet): the driver reads its placement from the
    clone, and the close-out record through the view."""
    import fr.closeout
    from fr.commands import triage_batch_cmd

    fake = QuietCloseOuts()
    monkeypatch.setattr(triage_batch_cmd, "close_out_here", fake.close_out_here)
    monkeypatch.setattr(triage_batch_cmd, "close_out_inputs_changed", fake.close_out_inputs_changed)
    monkeypatch.setattr(WaveDriver, "_placement_of", lambda self, repo: "quiet")
    monkeypatch.setattr(
        fr.closeout, "closed_out_at", lambda view, branch: branch.replace("/", "__") in fake.closed
    )
    return fake


def _quiet_merged(world: World, tmp_path: Path, checkout: DriveCheckout) -> None:
    from tests.unit.test_triage_batch_drive_cmd import _merged

    _merged(world, tmp_path)
    world.prs[101]["merge_commit"] = "m101"
    checkout.released = True


def test_quiet_a_landed_batch_is_closed_out_in_process_once(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    _quiet_merged(world, tmp_path, checkout)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert quiet_closeouts.calls == ["feat/batch-b1"]
    (line,) = _lines(out, "closeout-fr")
    assert "closed out feat__batch-b1 on the placement branch" in line, out
    # no session, no collected close-out marker, no branch and no PR on the product
    assert runner.dispatched == [] and not _lines(out, "closeout")
    assert load_judgements(tmp_path / "judgements.yaml").closeouts == []
    assert not [c for c in world.calls if "pr_create" in c or "chore/" in c]
    batch = load_judgements(tmp_path / "judgements.yaml").batches[0]
    event = closeout_event(batch)
    assert event is not None and event.archived == 0 and event.runner == "hand"

    code, out = _drive(tmp_path, "--once", "--yes")  # finished: nothing again
    assert code == 0, out
    assert quiet_closeouts.calls == ["feat/batch-b1"] and not _lines(out, "closeout-fr")


def test_quiet_a_close_out_recorded_on_fr_by_hand_is_adopted(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    _quiet_merged(world, tmp_path, checkout)
    quiet_closeouts.closed.add("feat__batch-b1")  # `fr closeout feature` ran by hand

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert quiet_closeouts.calls == [] and _lines(out, "adopt")
    event = closeout_event(load_judgements(tmp_path / "judgements.yaml").batches[0])
    assert event is not None and event.archived == 0


def test_quiet_a_held_close_out_is_recorded_and_retried_only_when_its_inputs_change(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    from fr.triage.batch_drive import closeout_hold

    _quiet_merged(world, tmp_path, checkout)
    quiet_closeouts.holds = ("a.md: Test Plan step 2 has no recorded outcome: Read the log.",)

    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    (line,) = _lines(out, "closeout-fr")
    assert "held" in line and "step 2" in line
    hold = closeout_hold(load_judgements(tmp_path / "judgements.yaml").batches[0])
    assert hold is not None and hold.item == "feat__batch-b1"
    assert hold.reason == quiet_closeouts.holds[0]

    quiet_closeouts.changed = hold.at - timedelta(minutes=5)  # nothing on fr moved since
    code, out = _drive(tmp_path, "--once", "--yes")  # a Need, no attempt
    assert code == 3, out  # blocked: the Need is the operator's
    assert quiet_closeouts.calls == ["feat/batch-b1"]
    (need,) = _lines(out, "closeout-held")
    assert "step 2" in need and "fr closeout feature --feature feat/batch-b1" in need
    events = load_judgements(tmp_path / "judgements.yaml").batches[0].events
    assert [e.kind for e in events].count("closeout_hold") == 1

    quiet_closeouts.holds = ()  # the outcome was recorded on fr: its inputs moved
    quiet_closeouts.changed = hold.at + timedelta(minutes=5)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert quiet_closeouts.calls == ["feat/batch-b1", "feat/batch-b1"]
    assert "closed out feat__batch-b1" in _lines(out, "closeout-fr")[0]


def test_quiet_a_hold_no_read_can_see_is_a_need_and_never_retried_each_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    """Review p8-r5: a filing that failed inside the lock holds the close-out; no read-only
    probe finds that reason, so a probe that compared reasons retried it every pass with no
    Need. The hold is recorded from `close_out`'s own result and stands while nothing the
    close-out reads changed."""
    _quiet_merged(world, tmp_path, checkout)
    quiet_closeouts.holds = ("could not file q#f1: the forge refused",)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    quiet_closeouts.holds = ()  # the forge is back, but the driver cannot know
    for _ in range(2):
        code, out = _drive(tmp_path, "--once", "--yes")
        assert code == 3, out
        (need,) = _lines(out, "closeout-held")
        assert "could not file q#f1" in need
    assert quiet_closeouts.calls == ["feat/batch-b1"]  # no attempt after the first


def test_an_unreadable_placement_is_read_as_unread_never_repo(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Review p8-r4: the driver's one placement reader maps a clone it cannot read to
    `unread: <why>`, and both of the pass's decisions (`_placements`, `_quiet`) read it."""
    from fr.commands import triage_batch_cmd
    from fr.triage.gitseam import GitError

    _quiet_merged(world, tmp_path, checkout)
    driver = triage_batch_cmd.build_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, batch_ids=None, checkout=None,
        max_inflight=1, yes=True,
    )  # fmt: skip

    import fr.settings

    def bad_settings(root: Path) -> Any:
        raise fr.settings.SettingsError("settings.yaml does not parse")

    monkeypatch.setattr(fr.settings, "load_settings", bad_settings)
    assert driver._placements({"b1": REPO}, ()) == {REPO: "unread: settings.yaml does not parse"}
    assert driver._quiet(REPO)  # the same reading: no archive PR read, no collected wait

    def unreadable(self: Any, repo: str) -> Any:
        raise GitError("fetch failed: the remote hung up")

    monkeypatch.setattr(WaveDriver, "_fetched_reader", unreadable)
    found = driver._placements({"b1": REPO}, ())  # a new pass reads afresh
    assert found == {REPO: "unread clone: fetch failed: the remote hung up"}
    assert driver._quiet(REPO)


def test_quiet_an_unreadable_placement_starts_nothing_and_says_why(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Review p8-r4: no collected close-out, session, branch or PR is started for a repo
    whose placement cannot be read; a Need names the read failure."""
    monkeypatch.setattr(WaveDriver, "_placement_of",
                        lambda self, repo: "unread: settings.yaml does not parse")  # fmt: skip
    _quiet_merged(world, tmp_path, checkout)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 3, out
    assert _lines(out, "closeout-held"), out
    (need,) = _lines(out, "closeout-held")
    assert "settings.yaml does not parse" in need and "placement" in need
    assert runner.dispatched == [] and quiet_closeouts.calls == []
    assert not _lines(out, "closeout") and not _lines(out, "closeout-fr")
    assert load_judgements(tmp_path / "judgements.yaml").closeouts == []
    assert not [c for c in world.calls if "pr_create" in c or "chore/" in c]


def test_quiet_no_archive_pr_and_no_migration_wait_is_read(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: pytest.MonkeyPatch,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    from fr.commands import triage_batch_cmd
    from fr.triage.model import CloseoutEvent

    _quiet_merged(world, tmp_path, checkout)
    driver = triage_batch_cmd.build_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, batch_ids=None, checkout=None,
        max_inflight=1, yes=True,
    )  # fmt: skip
    (batch,) = load_judgements(tmp_path / "judgements.yaml").batches
    event = CloseoutEvent(kind="closeout", at=NOW, runner="fake", handle="h",
                          archive="chore/archive-p")  # fmt: skip
    assert driver._archive_prs(world.facts(), REPO, batch, event) == []
    assert driver._closeout_waits([batch], {batch.id: REPO}) == {}
    assert checkout.trials == 0 and checkout.removed == []


# --- lens review: a refusal, a notice, a hold's command and an unread input are loud ---


def test_quiet_a_refused_close_out_is_a_need_recorded_once_and_tried_each_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    """l-errors-r7: a refusal was a log line each pass and never a Need. It is recorded as a
    hold (once while its reason stands) and shown as a Need; nothing was written, so it is
    tried again each pass."""
    from fr.triage.batch_drive import closeout_hold

    _quiet_merged(world, tmp_path, checkout)
    quiet_closeouts.refuse = "cannot close out feat__batch-b1: the forge cannot be read"
    code, out = _drive(tmp_path, "--once", "--yes")
    hold = closeout_hold(load_judgements(tmp_path / "judgements.yaml").batches[0])
    assert hold is not None and hold.reason.startswith("refused: "), out
    assert "the forge cannot be read" in hold.reason
    code, out = _drive(tmp_path, "--once", "--yes")
    (need,) = _lines(out, "closeout-held")
    assert "refused" in need and "the forge cannot be read" in need
    assert quiet_closeouts.calls == ["feat/batch-b1", "feat/batch-b1"]  # tried each pass
    events = load_judgements(tmp_path / "judgements.yaml").batches[0].events
    assert [e.kind for e in events].count("closeout_hold") == 1  # the same reason: once

    quiet_closeouts.refuse = None
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 0, out
    assert "closed out feat__batch-b1" in _lines(out, "closeout-fr")[0]


def test_quiet_a_holds_command_and_the_close_outs_notices_reach_the_operator(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    """l-errors-r14, r7: the hold kept only its reason, so the Need lacked the exact
    `fr closeout outcome` command; and the close-out's notices were dropped."""
    from fr.triage.batch_drive import closeout_hold

    _quiet_merged(world, tmp_path, checkout)
    command = "fr closeout outcome --run ra --step 2 --ran --evidence '<what you saw>'"
    quiet_closeouts.holds = ("a.md: Test Plan step 2 has no recorded outcome",)
    quiet_closeouts.commands = (command,)
    quiet_closeouts.notices = ("merged.yaml: a notice the close-out raised",)
    code, out = _drive(tmp_path, "--once", "--yes")
    assert "a notice the close-out raised" in out
    hold = closeout_hold(load_judgements(tmp_path / "judgements.yaml").batches[0])
    assert hold is not None and command in hold.reason
    quiet_closeouts.changed = hold.at - timedelta(minutes=5)
    code, out = _drive(tmp_path, "--once", "--yes")
    (need,) = _lines(out, "closeout-held")
    assert command in need


def test_quiet_inputs_that_cannot_be_read_are_reported_not_read_as_unchanged(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts,
) -> None:  # fmt: skip
    """l-errors-r8: a failed read of the close-out's inputs returned "unchanged" unreported,
    so the hold stood forever while its Need promised a retry."""
    _quiet_merged(world, tmp_path, checkout)
    quiet_closeouts.holds = ("a.md: Test Plan step 2 has no recorded outcome",)
    _drive(tmp_path, "--once", "--yes")
    quiet_closeouts.unreadable = "the fr branch cannot be read"
    code, out = _drive(tmp_path, "--once", "--yes")
    assert "the fr branch cannot be read" in out, out
    assert "cannot tell whether" in out


def test_quiet_an_unparseable_close_out_record_is_a_need_not_a_crash(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: FakeRunner,
    quiet_closeouts: QuietCloseOuts, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """l-errors-r6: `closed_out_at` refuses an unparseable merged.yaml; the driver plans the
    close-out, which refuses on the same record, and that refusal is a Need."""
    import fr.closeout
    from fr.closeout import CloseOutRefused

    def broken(view: Any, branch: str) -> bool:
        raise CloseOutRefused(f"cannot tell whether {branch} was closed out: unreadable")

    monkeypatch.setattr(fr.closeout, "closed_out_at", broken)
    _quiet_merged(world, tmp_path, checkout)
    quiet_closeouts.refuse = "cannot tell whether feat__batch-b1 was closed out: unreadable"
    _drive(tmp_path, "--once", "--yes")
    code, out = _drive(tmp_path, "--once", "--yes")
    (need,) = _lines(out, "closeout-held")
    assert "cannot tell whether" in need, out
