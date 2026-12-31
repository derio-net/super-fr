"""`Pacer`'s bookkeeping around a pass (spec 2026-10-12-quota-pacing R9, R11): what
`after_collect` stores once facts.json is written, and what `record_summary` stores
once the pass has planned."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml
from fr.triage import pacing_state
from fr.triage.model import Facts, Judgements, Unviewed
from fr.triage.pacing import Pacer
from fr.triage.pacing_state import PacingState
from fr.triage.probe import PassPlan

NOW = datetime(2026, 10, 12, 12, 0, tzinfo=UTC)
A, B = "example-org/alpha", "example-org/beta"
SUMMARY = {"in_flight": 1, "merged": 0, "pending": 0, "closing": 0}


def _pacer(tmp_path: Path, state: PacingState) -> Pacer:
    pacing_state.save(tmp_path, state)
    return Pacer(
        tmp_path,
        floor=0.2,
        interval_s=120,
        api="graphql",
        forge=lambda: None,  # type: ignore[arg-type,return-value]
        now=lambda: NOW,
        warn=lambda _: None,
    )


def _facts(**kw: object) -> Facts:
    return Facts(
        schema=3,
        scope="example-org",
        kind="org",
        collected_at=NOW.isoformat(),
        repos=[A, B],
        issues=[],
        **kw,  # type: ignore[arg-type]
    )


def _plan(**kw: object) -> PassPlan:
    defaults: dict[str, object] = {
        "kind": "partial",
        "only": frozenset({A, B}),
        "carried": frozenset(),
        "digest": "d-now",
        "pending": {A: {"pa": "A2"}, B: {"pb": "B2"}},
    }
    return PassPlan(**{**defaults, **kw})  # type: ignore[arg-type]


def test_a_rate_limited_unviewed_key_fails_its_repo(tmp_path: Path) -> None:
    """p2-r2: the repo of a key the rate limit left unviewed keeps no ETag, so the next
    pass reads it again instead of trusting a 304 over facts it never finished."""
    pacer = _pacer(tmp_path, PacingState(etags={A: {"pa": "A1"}, B: {"pb": "B1"}}))
    facts = _facts(unviewed=[Unviewed(key="beta#99", reason="API rate limit exceeded")])
    pacer.after_collect(_plan(), facts, frozenset())
    etags = pacing_state.load(tmp_path)[0].etags
    assert etags == {A: {"pa": "A2"}}


def test_an_unviewed_key_for_another_reason_keeps_its_repo_s_etags(tmp_path: Path) -> None:
    pacer = _pacer(tmp_path, PacingState())
    facts = _facts(unviewed=[Unviewed(key="beta#99", reason="HTTP 404: Not Found")])
    pacer.after_collect(_plan(), facts, frozenset())
    assert pacing_state.load(tmp_path)[0].etags == {A: {"pa": "A2"}, B: {"pb": "B2"}}


def test_the_collect_s_own_carried_set_decides_which_etags_move(tmp_path: Path) -> None:
    """p2-r5: the repos the collect actually carried keep their ETags, whatever the plan
    expected to carry."""
    pacer = _pacer(tmp_path, PacingState(etags={B: {"pb": "B1"}}))
    pacer.after_collect(_plan(only=frozenset({A}), carried=frozenset({B})), _facts(), frozenset())
    assert pacing_state.load(tmp_path)[0].etags == {A: {"pa": "A2"}, B: {"pb": "B2"}}


def test_a_written_facts_json_is_no_planned_pass(tmp_path: Path) -> None:
    """p2-r1: once facts.json is written the last planned pass's summary no longer
    describes the forge, and the pass may still fail before it plans: the record is
    dropped, so the next pass cannot be quiet on the strength of it."""
    pacer = _pacer(
        tmp_path,
        PacingState(full_at=NOW - timedelta(minutes=1), judgements_digest="d", summary=SUMMARY),
    )
    pacer.after_collect(_plan(digest="d"), _facts(), frozenset())
    state = pacing_state.load(tmp_path)[0]
    assert state.summary is None and state.judgements_digest is None


def test_the_planned_pass_records_its_summary_digest_and_quota_hold(tmp_path: Path) -> None:
    pacer = _pacer(tmp_path, PacingState())
    pacer.record_summary(SUMMARY, digest="d-now", held=True, marks={}, unread=set())
    state = pacing_state.load(tmp_path)[0]
    assert (state.summary, state.judgements_digest, state.held_for_quota) == (
        SUMMARY,
        "d-now",
        True,
    )
    pacer.record_summary(SUMMARY, digest="d-now", held=False, marks={}, unread=set())
    assert pacing_state.load(tmp_path)[0].held_for_quota is False


def test_the_planned_pass_stamps_planned_at(tmp_path: Path) -> None:
    """R7 of spec 2026-11-27-queue-followups: the next pass's deadlines count from here."""
    pacer = _pacer(tmp_path, PacingState())
    pacer.record_summary(SUMMARY, digest="d-now", held=False, marks={}, unread=set())
    assert pacing_state.load(tmp_path)[0].planned_at == NOW


def test_the_board_watch_plans_no_closeout_deadline(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """R7 of spec 2026-11-27-queue-followups, review p1-r1: the board starts no close-out and
    never stamps `planned_at`, so a passed deadline must not make every watch pass partial; a
    drive's plan over the same state still reads the deadline's repo."""
    from fr.triage import probe

    monkeypatch.setattr(probe, "probe_set", lambda *a, **k: {})
    monkeypatch.setattr(probe, "run_probes", lambda *a, **k: (set(), {}))
    monkeypatch.setattr(probe, "live_repos", lambda *a, **k: set())
    monkeypatch.setattr(probe, "closing_repos", lambda *a, **k: set())
    monkeypatch.setattr(probe, "deadline_repos", lambda *a, **k: {A})
    state = PacingState(full_at=NOW - timedelta(minutes=1), summary=dict(SUMMARY),
                        judgements_digest="d")  # fmt: skip
    pacer = _pacer(tmp_path, state)
    kw: dict[str, object] = {"repos": [A, B], "facts": _facts(), "judgements": object(),
                             "digest": "d", "essential": False}  # fmt: skip
    assert pacer.plan(lambda: None, board=True, **kw).kind == "quiet"  # type: ignore[arg-type]
    drive = pacer.plan(lambda: None, **kw)  # type: ignore[arg-type]
    assert (drive.kind, drive.only) == ("partial", frozenset({A}))


def test_a_queue_mark_is_spent_only_by_a_pass_that_read_its_repo(tmp_path: Path) -> None:
    """batch-driver-fixes R13: a repo the pass did not read keeps its old mark, so its change
    is still owed; so does every repo of a pass that failed before it recorded."""
    pacer = _pacer(tmp_path, PacingState(queue_marks={A: "a1", B: "b1", "gone": "g"}))
    pacer.after_collect(_plan(marks={A: "a2", B: "b2"}), _facts(), frozenset())
    assert pacing_state.load(tmp_path)[0].queue_marks == {A: "a1", B: "b1", "gone": "g"}
    pacer.record_summary(SUMMARY, digest="d", held=False, marks={A: "a2", B: "b2"}, unread={B})
    assert pacing_state.load(tmp_path)[0].queue_marks == {A: "a2", B: "b1"}
    pacer.record_summary(SUMMARY, digest="d", held=False, marks={B: "b2"}, unread=set())
    assert pacing_state.load(tmp_path)[0].queue_marks == {B: "b2"}
    pacer.record_summary(SUMMARY, digest="d", held=False, marks={A: "a3"}, unread={A})
    assert pacing_state.load(tmp_path)[0].queue_marks == {}, "never read: still owed"


def test_the_tries_of_a_queues_work_are_counted_until_its_mark_changes(tmp_path: Path) -> None:
    """R14a: a pass that only carried the repo (another one changed) neither tries nor forgets,
    and the count outlives the process, as the cloud driver's every pass is a new one."""
    from fr.triage.pacing import QUEUE_TRIES

    def passes(n: int, *, again: set[str], mark: str = "a", unread: set[str] = frozenset()) -> bool:  # type: ignore[assignment]
        """Whether A is read by the pass after *n* such passes, each in a new process."""
        for _ in range(n):
            pacer = _pacer(tmp_path, pacing_state.load(tmp_path)[0])
            pacer.record_summary(SUMMARY, digest="d", held=False, marks={A: mark}, unread=unread,
                                 again=again)  # fmt: skip
        state = replace(pacing_state.load(tmp_path)[0], full_at=NOW)
        plan = _pacer(tmp_path, state).plan(
            _Probes({}), repos=[A, B], facts=_facts(), judgements=Judgements(), digest="d",
            essential=False, marks={A: mark},
        )  # fmt: skip
        return plan.only is None or A in plan.only

    assert passes(QUEUE_TRIES - 1, again={A})
    assert not passes(1, again={A}), "it waits for the full pass"
    assert not passes(3, again=set(), unread={A}), "carried while B is read"
    assert not passes(1, again={A}), "the full pass's try failed too"
    assert passes(1, again={A}, mark="moved"), "a change of the queue starts again"
    assert not passes(1, again=set(), mark="moved"), "it went through"
    assert passes(1, again={A}, mark="moved")


def test_pacing_json_with_no_marks_or_a_bad_one_keeps_the_rest(tmp_path: Path) -> None:
    import json

    pacing_state.save(tmp_path, PacingState(judgements_digest="d", queue_marks={A: "a1"}))
    path = tmp_path / pacing_state.PACING_FILE
    data = json.loads(path.read_text())
    for marks, kept in (({A: "a1", B: 7}, {A: "a1"}), ("x", {}), (None, {})):
        path.write_text(json.dumps({**data, "queue_marks": marks}))
        state, problem = pacing_state.load(tmp_path)
        assert (state.queue_marks, state.judgements_digest, problem) == (kept, "d", None)
    for again, kept_again in (
        ({A: ["m", 3], B: [None, 1]}, {A: ("m", 3), B: (None, 1)}),
        ({A: ["m", 3], B: ["m"], "C": 7, "D": [1, 1], "E": ["m", True]}, {A: ("m", 3)}),
        (["x"], {}),
        (None, {}),
    ):
        path.write_text(json.dumps({**data, "retrying": again}))
        state, problem = pacing_state.load(tmp_path)
        assert (state.retrying, state.judgements_digest, problem) == (kept_again, "d", None)
    del data["queue_marks"], data["retrying"]  # an older fr's file
    path.write_text(json.dumps(data))
    assert pacing_state.load(tmp_path)[0] == PacingState(judgements_digest="d")


class _Probes:
    def __init__(self, etags: dict[str, str]) -> None:
        self.etags, self.sent = etags, []  # type: ignore[var-annotated]

    def probe(self, path: str, etag: str | None) -> tuple[bool, str | None]:
        self.sent.append(path)
        return etag != self.etags.get(path), self.etags.get(path)


@pytest.mark.parametrize("essential", [False, True])
def test_an_open_trains_repo_is_read_once_a_slots_checks_changed(
    tmp_path: Path, essential: bool
) -> None:
    """R14: below the floor too, for a train that holds only an operator's PR, whose repo has
    no live batch."""
    from fr.triage.probe import checks_probes, issues_probe

    current = {p: "E1" for r in (A, B) for p in (issues_probe(r), *checks_probes(r, "tip"))}
    state = PacingState(
        full_at=NOW - timedelta(minutes=1),
        summary=dict(SUMMARY),
        judgements_digest="d",
        etags={A: dict(current), B: dict(current)},
    )
    pacer = _pacer(tmp_path, state)
    kw: dict[str, object] = {"repos": [A, B], "facts": _facts(), "judgements": Judgements(),
                             "digest": "d", "essential": essential,
                             "tips": {A: ("tip",)}}  # fmt: skip
    forge = _Probes(current)
    assert pacer.plan(forge, **kw).kind == "quiet"  # type: ignore[arg-type]
    assert forge.sent == [issues_probe(A), *checks_probes(A, "tip"), issues_probe(B)]
    forge.etags = {**current, checks_probes(A, "tip")[0]: "E2"}
    assert pacer.plan(forge, **kw).only == frozenset({A})  # type: ignore[arg-type]


def test_the_board_watch_gets_neither_marks_nor_tips(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """R15: the board runs no queue, and shares pacing.json with a drive that stored marks."""
    from fr.commands import triage_cmd
    from fr.triage.model import Scope
    from fr.triage.scope_config import scope_id

    scope = Scope(kind="repo", target=A)
    event = {"kind": "train_open", "at": NOW.isoformat(), "base": "m", "members": [{"batch": "b"}]}
    built = {"kind": "queue_built", "at": NOW.isoformat(), "slot": 1, "sha": "tip",
             "entry": {"batch": "b"}, "head": "h", "patch_id": "p", "base": "m",
             "parent": "m"}  # fmt: skip
    record = {"repo": A, "scope": scope_id(scope), "base": "m", "events": [event, built]}
    (tmp_path / "judgements.yaml").write_text(
        yaml.safe_dump({"schema": 18, "queues": [record]}), "utf-8"
    )
    pacer = _pacer(tmp_path, PacingState(queue_marks={A: "old"}))
    seen: list[dict[str, object]] = []
    monkeypatch.setattr(pacer, "plan", lambda forge, **kw: seen.append(kw))
    for board in (True, False):
        triage_cmd.plan_paced_pass(pacer, scope, tmp_path, None, essential=False, board=board)  # type: ignore[arg-type]
    watch, drive = seen
    assert (watch["marks"], watch["tips"]) == (None, {})
    assert set(drive["marks"]) == {A} and drive["tips"] == {A: ("tip", "h")}  # type: ignore[call-overload]
    state = replace(pacer.state, full_at=NOW, summary=dict(SUMMARY), judgements_digest="d")
    pacer = _pacer(tmp_path, state)
    plan = pacer.plan(_Probes({}), repos=[], facts=_facts(), judgements=Judgements(), digest="d",
                      essential=False, board=True, marks=None)  # fmt: skip
    assert plan.kind == "quiet"


# ------------------------- a prerequisite's hold (2026-12-batch-prerequisite-ancestry p2-r19)

HOLD = "b\0not-landed\0it is not in the clone"


def _read_after(
    tmp_path: Path,
    n: int,
    *,
    holds: dict[str, str],
    again: set[str] = frozenset(),  # type: ignore[assignment]
) -> bool:
    """Whether A is read by the pass after *n* planned passes that each saw *holds* (and left
    *again* queue work), each in a new process."""
    for _ in range(n):
        pacer = _pacer(tmp_path, pacing_state.load(tmp_path)[0])
        pacer.record_summary(SUMMARY, digest="d", held=False, marks={A: "a"}, unread=set(),
                             again=again, holds=holds)  # fmt: skip
    state = replace(pacing_state.load(tmp_path)[0], full_at=NOW)
    plan = _pacer(tmp_path, state).plan(
        _Probes({}), repos=[A, B], facts=_facts(), judgements=Judgements(), digest="d",
        essential=False, marks={A: "a"},
    )  # fmt: skip
    return plan.only is None or A in plan.only


def test_a_hold_is_checked_again_for_ten_passes_and_a_new_one_counts_afresh(
    tmp_path: Path,
) -> None:
    """The next pass checks a hold again, for `QUEUE_TRIES` passes; an old hold's spent count
    is not a new hold's, and a hold whose finding changed is a new one."""
    from fr.triage.pacing import QUEUE_TRIES

    assert _read_after(tmp_path, QUEUE_TRIES, holds={HOLD: A}), "seen, then 9 checks again"
    assert not _read_after(tmp_path, 1, holds={HOLD: A}), "the tenth check was the last"
    newer = "c\0not-landed\0it is not in the clone"
    assert _read_after(tmp_path, 1, holds={HOLD: A, newer: A}), "a new hold beside the old one"
    moved = "b\0not-landed\0origin/main at 1234 lacks it"
    assert _read_after(tmp_path, QUEUE_TRIES, holds={moved: A}), "the finding changed: new"
    assert not _read_after(tmp_path, 1, holds={moved: A})
    assert _read_after(tmp_path, 1, holds={}) is False
    assert _read_after(tmp_path, 1, holds={HOLD: A}), "one that cleared is forgotten"


def test_a_hold_and_the_queues_retries_use_up_neither_count(tmp_path: Path) -> None:
    from fr.triage.pacing import QUEUE_TRIES

    assert not _read_after(tmp_path, QUEUE_TRIES, holds={}, again={A}), "the queue's are spent"
    assert _read_after(tmp_path, 1, holds={HOLD: A}, again={A}), "a hold's checks are its own"
    assert not _read_after(tmp_path, QUEUE_TRIES, holds={HOLD: A}), "the hold's are spent"
    assert _read_after(tmp_path, 1, holds={HOLD: A}, again={A}), "the queue's tries are its own"
