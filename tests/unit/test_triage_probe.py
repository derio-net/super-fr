"""Probes, pass kinds and ETag promotion (spec 2026-10-12-quota-pacing §B, R8, R9, R11, R15).

Pure over a `FakeForge` probe table: a probe sent with the ETag the forge holds answers
304, any other a 200 carrying the current one.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import fr.cli  # noqa: F401 - the command modules load in the CLI's order
import pytest
from fr.triage.errors import ForgeError
from fr.triage.model import Judgements, PullRequest, load_judgements
from fr.triage.pacing_state import PacingState
from fr.triage.probe import (
    FULL_EVERY,
    QUOTA_HOLD,
    checks_probes,
    issues_probe,
    judgements_digest,
    live_repos,
    pass_kind,
    plan_pass,
    probe_set,
    promote,
    queue_marks,
    retries_owed,
    run_probes,
    train_tips,
)
from fr.triage.wave_queue import replay

from tests.unit.test_triage_batch_drive_cmd import (
    REPO,
    World,
    _batch,
    _dispatch_event,
    _state,
)
from tests.unit.triage_fixtures import FakeForge

OTHER = "derio-net/other"
NOW = datetime(2026, 10, 12, 12, 0, tzinfo=UTC)
SUMMARY = {"in_flight": 1, "merged": 0, "pending": 0, "closing": 0}


def _archive_pr(number: int, repo: str = OTHER) -> PullRequest:
    return PullRequest(
        repo=repo,
        number=number,
        title="archive",
        state="OPEN",
        is_draft=False,
        url=f"https://github.com/{repo}/pull/{number}",
        head_ref="chore/archive-b9",
        head_oid=f"sha-{number}",
        author="operator",
        cross_repo=False,
    )


def _world(tmp_path: Path) -> tuple[object, object]:
    """REPO with a pr-open batch (PR #101 at sha-101); OTHER with an open archive PR."""
    world = World()
    world.issues[1] = "open"
    world.pr(101, "feat/batch-b1", [1])
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")))
    facts = world.facts().model_copy(
        update={"repos": [REPO, OTHER, "derio-net/quiet"], "prs": [_archive_pr(300)]}
    )
    return facts, load_judgements(tmp_path / "judgements.yaml")


def test_the_probe_set_is_the_issues_probe_per_repo_plus_live_prs_checks(tmp_path: Path) -> None:
    facts, judgements = _world(tmp_path)
    probes = probe_set(facts.repos, facts, judgements)
    assert issues_probe(REPO) == (
        f"repos/{REPO}/issues?state=all&sort=updated&direction=desc&per_page=1"
    )
    assert checks_probes(REPO, "sha-101") == (
        f"repos/{REPO}/commits/sha-101/check-runs?per_page=100",
        f"repos/{REPO}/commits/sha-101/status",
    )
    assert probes == {
        REPO: (issues_probe(REPO), *checks_probes(REPO, "sha-101")),
        OTHER: (issues_probe(OTHER), *checks_probes(OTHER, "sha-300")),
        "derio-net/quiet": (issues_probe("derio-net/quiet"),),
    }
    assert live_repos(facts, judgements) == {REPO, OTHER}


def test_with_no_facts_the_probe_set_is_the_issues_probes() -> None:
    assert probe_set([REPO], None, None) == {REPO: (issues_probe(REPO),)}


def test_full_probes_are_unconditional_and_others_send_the_stored_etag() -> None:
    forge = FakeForge(issues={}, prs={})
    forge.probe_etags = {"a1": "E1", "b1": "F1"}
    state = PacingState(etags={"A": {"a1": "E1"}, "B": {"b1": "OLD"}})
    probes = {"A": ("a1",), "B": ("b1",)}

    changed, pending = run_probes(forge, probes, state, full=False)
    assert forge.probe_calls == [("a1", "E1"), ("b1", "OLD")]
    assert changed == {"B"}
    assert pending == {"A": {"a1": "E1"}, "B": {"b1": "F1"}}

    forge.probe_calls.clear()
    changed, _ = run_probes(forge, probes, state, full=True)
    assert forge.probe_calls == [("a1", None), ("b1", None)]
    assert changed == {"A", "B"}


def test_a_failed_probe_or_a_missing_etag_is_a_change() -> None:
    forge = FakeForge(issues={}, prs={})
    forge.probe_etags = {"a1": "E1", "a2": "E2"}
    forge.probe_failures = {"a2"}
    state = PacingState(etags={"A": {"a1": "E1", "a2": "E2"}, "B": {}})
    changed, pending = run_probes(forge, {"A": ("a1", "a2"), "B": ("b1",)}, state, full=False)
    assert changed == {"A", "B"}
    assert pending == {"A": {"a1": "E1"}}


def test_a_probe_raising_a_forge_error_is_a_change() -> None:
    class Raising(FakeForge):
        def probe(self, path: str, etag: str | None) -> tuple[bool, str | None]:
            raise ForgeError("unsupported")

    changed, pending = run_probes(
        Raising(issues={}, prs={}),
        {"A": ("a1",)},
        PacingState(etags={"A": {"a1": "E"}}),
        full=False,
    )
    assert changed == {"A"} and pending == {}


def test_promote_keeps_read_repos_drops_failed_and_leaves_the_rest() -> None:
    state = PacingState(etags={"A": {"a": "old"}, "B": {"b": "old"}, "C": {"c": "old"}})
    pending = {"A": {"a": "new"}, "B": {"b": "new"}, "C": {"c": "new"}}
    out = promote(state, pending, read_ok={"A"}, failed={"B"})
    assert out.etags == {"A": {"a": "new"}, "C": {"c": "old"}}


def test_an_interleaved_change_is_never_a_stale_304() -> None:
    """The probe's ETag is stored, never one read after the collect: a change landing
    between the probe and the collect answers 200 on the next pass (R11)."""
    forge = FakeForge(issues={}, prs={})
    forge.probe_etags = {"p": "E1"}
    probes = {"A": ("p",)}
    state = PacingState()
    _, pending = run_probes(forge, probes, state, full=True)
    assert pending == {"A": {"p": "E1"}}
    forge.probe_etags = {"p": "E2"}  # the repo changes before the collect reads it
    state = promote(state, pending, read_ok={"A"}, failed=set())
    changed, pending = run_probes(forge, probes, state, full=False)
    assert forge.probe_calls[-1] == ("p", "E1")
    assert changed == {"A"} and pending == {"A": {"p": "E2"}}


def test_pass_kinds() -> None:
    fresh = PacingState(full_at=NOW - timedelta(minutes=1), judgements_digest="d", summary=SUMMARY)
    assert pass_kind(PacingState(), NOW, set(), "d", below_floor=False) == "full"
    old = PacingState(full_at=NOW - FULL_EVERY, judgements_digest="d", summary=SUMMARY)
    assert pass_kind(old, NOW, set(), "d", below_floor=False) == "full"
    assert pass_kind(fresh, NOW, set(), "d", below_floor=False) == "quiet"
    assert pass_kind(fresh, NOW, set(), "edited", below_floor=False) == "partial"
    assert pass_kind(fresh, NOW, {"A"}, "d", below_floor=False) == "partial"
    assert pass_kind(fresh, NOW, {"A"}, "d", below_floor=True) == "essential"
    assert pass_kind(old, NOW, set(), "d", below_floor=True) == "essential"
    # Nothing to collect below the floor either: a quiet pass is cheaper still.
    assert pass_kind(fresh, NOW, set(), "d", below_floor=True) == "quiet"
    # A pass that never recorded its summary cannot be repeated quietly.
    unsummarised = PacingState(full_at=NOW, judgements_digest="d")
    assert pass_kind(unsummarised, NOW, set(), "d", below_floor=False) == "partial"
    # p2-r3: the last planned pass held its dispatches for the quota; above the floor
    # again, the held dispatches are owed a planned pass, whatever the probes say.
    held = replace(fresh, held_for_quota=True)
    assert pass_kind(held, NOW, set(), "d", below_floor=False) == "partial"
    assert pass_kind(held, NOW, set(), "d", below_floor=True) == "quiet"
    # Below the floor no pass is a full one: the read of every live repo stands for it there,
    # for 15 minutes, and a full one is still due once the quota is back.
    never_full = replace(old, full_at=None, essential_at=NOW - timedelta(minutes=1))
    assert pass_kind(never_full, NOW, set(), "d", below_floor=True) == "quiet"
    assert pass_kind(never_full, NOW, set(), "d", below_floor=False) == "full"
    low = replace(old, essential_at=NOW - timedelta(minutes=1))
    assert pass_kind(low, NOW, set(), "d", below_floor=True) == "quiet"
    assert pass_kind(low, NOW, set(), "d", below_floor=False) == "full"
    assert pass_kind(low, NOW + FULL_EVERY, set(), "d", below_floor=True) == "essential"


def test_plan_pass_narrows_to_changed_and_below_the_floor_to_live_repos() -> None:
    repos = ["A", "B", "C"]
    fresh = PacingState(full_at=NOW, judgements_digest="d", summary=SUMMARY)
    old = PacingState(full_at=NOW - FULL_EVERY, judgements_digest="d", summary=SUMMARY)

    def plan(state: PacingState, changed: set[str], below: bool) -> tuple[object, ...]:
        p = plan_pass(state, NOW, repos=repos, changed=changed, digest="d",
                      below_floor=below, live={"A", "B"}, pending={}, probes=3)  # fmt: skip
        return p.kind, p.only, p.carried, p.dispatch_held

    assert plan(old, set(), False) == ("full", None, frozenset(), None)
    assert plan(fresh, {"B"}, False) == ("partial", frozenset({"B"}), frozenset({"A", "C"}), None)
    assert plan(fresh, set(), False) == ("quiet", frozenset(), frozenset(repos), None)
    assert plan(fresh, {"B", "C"}, True) == (
        "essential",
        frozenset({"B"}),
        frozenset({"A", "C"}),
        QUOTA_HOLD,
    )
    # A forced full pass below the floor reads only the live repos (R7, R11).
    assert plan(old, set(), True) == (
        "essential",
        frozenset({"A", "B"}),
        frozenset({"C"}),
        QUOTA_HOLD,
    )
    assert plan(fresh, {"A", "B", "C"}, False)[1] is None  # every repo: no narrowing


# ------------------------------------- close-outs read every pass (merge-truth R8)

_FRESH = PacingState(full_at=NOW, judgements_digest="d", summary=SUMMARY)


def _plan(
    changed: set[str], below: bool, closing: set[str], state: PacingState = _FRESH
) -> tuple[object, ...]:
    p = plan_pass(state, NOW, repos=["A", "B", "C"], changed=changed, digest="d",
                  below_floor=below, live={"A"}, pending={}, probes=3, always=closing)  # fmt: skip
    return p.kind, p.only, p.carried


def test_plan_pass_adds_closing_to_a_partial_pass() -> None:
    assert _plan({"B"}, False, {"C"}) == ("partial", frozenset({"B", "C"}), frozenset({"A"}))


def test_plan_pass_adds_closing_to_an_essential_pass() -> None:
    kind, only, _ = _plan({"B"}, True, {"C"})
    assert (kind, only) == ("essential", frozenset({"C"}))
    old = replace(_FRESH, full_at=NOW - FULL_EVERY)
    kind, only, _ = _plan(set(), True, {"C"}, old)
    assert (kind, only) == ("essential", frozenset({"A", "C"}))


def test_a_quiet_pass_with_closing_repos_reads_only_them() -> None:
    assert _plan(set(), False, {"B"}) == ("partial", frozenset({"B"}), frozenset({"A", "C"}))
    assert _plan(set(), False, set()) == ("quiet", frozenset(), frozenset({"A", "B", "C"}))


def test_live_repos_includes_closing(tmp_path: Path) -> None:
    """A batch whose close-out started and is not archived keeps its repo live; once
    archived it does not."""
    from fr.triage.probe import closing_repos

    world = World()
    world.issues[1] = "closed"
    world.pr(101, "feat/batch-b1", [1], state="MERGED", merged_at=NOW.isoformat())
    closeout = (
        "      - {kind: closeout, at: 2026-10-02T11:59:00Z, runner: fake, handle: h, "
        "run: r1, archive: chore/archive-p1}\n"
    )
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1") + closeout))
    facts = world.facts()
    judgements = load_judgements(tmp_path / "judgements.yaml")
    assert closing_repos(facts, judgements) == {REPO}
    assert live_repos(facts, judgements) == {REPO}
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")
                                   + closeout.replace("}\n", ", archived: 7}\n")))  # fmt: skip
    judgements = load_judgements(tmp_path / "judgements.yaml")
    assert closing_repos(facts, judgements) == set()
    assert live_repos(facts, judgements) == set()


def test_the_judgements_digest_is_of_the_bytes(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    assert judgements_digest(path) == judgements_digest(tmp_path / "missing.yaml")
    path.write_text("a: 1\n")
    first = judgements_digest(path)
    path.write_text("a: 1 \n")
    assert judgements_digest(path) != first


# ------------------------- close-out deadlines wake a quiet pass (2026-11-27-queue-followups R7)


def _landed(
    tmp_path: Path, *, merged_at: str | None, queued: bool = False
) -> tuple[object, object]:
    """REPO with batch b1 merged at *merged_at* and no close-out event; *queued*: a
    `queue_land` of REPO names it."""
    import yaml
    from fr.triage.model import Scope
    from fr.triage.scope_config import scope_id

    tmp_path.mkdir(parents=True, exist_ok=True)
    world = World()
    world.issues[1] = "closed"
    kw = {"merged_at": merged_at} if merged_at is not None else {}
    world.pr(101, "feat/batch-b1", [1], state="MERGED", **kw)
    path = (
        _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1"))) / "judgements.yaml"
    )
    if queued:
        text = path.read_text("utf-8").replace("schema: 3\n", "schema: 14\n")
        land = {"kind": "queue_land", "at": NOW.isoformat(), "main": "m" * 40,
                "entries": [{"batch": "b1"}]}  # fmt: skip
        queue = {"repo": REPO, "wave": None, "base": "m" * 40, "events": [land],
                 "scope": scope_id(Scope(kind="repo", target=REPO))}  # fmt: skip
        path.write_text(text + yaml.safe_dump({"queues": [queue]}), "utf-8")
    return world.facts(), load_judgements(path)


def test_deadline_repos_reads_a_repo_whose_closeout_fallback_passed(tmp_path: Path) -> None:
    from fr.triage.probe import deadline_repos

    merged = (NOW - timedelta(minutes=10, seconds=30)).isoformat()
    facts, judgements = _landed(tmp_path, merged_at=merged)
    assert deadline_repos(facts, judgements, NOW - timedelta(minutes=1), NOW) == {REPO}
    assert deadline_repos(facts, judgements, NOW - timedelta(seconds=20), NOW) == set()
    assert deadline_repos(facts, judgements, None, NOW) == {REPO}  # unknown: fail open


def test_deadline_repos_fails_open_on_no_merged_at_and_skips_queue_landed(tmp_path: Path) -> None:
    from fr.triage.probe import deadline_repos

    facts, judgements = _landed(tmp_path / "a", merged_at=None)
    assert deadline_repos(facts, judgements, NOW - timedelta(seconds=20), NOW) == {REPO}
    merged = (NOW - timedelta(minutes=10, seconds=30)).isoformat()
    facts, judgements = _landed(tmp_path / "b", merged_at=merged, queued=True)
    assert deadline_repos(facts, judgements, NOW - timedelta(minutes=1), NOW) == set()
    assert deadline_repos(facts, judgements, None, NOW) == set()


def test_a_quiet_pass_with_a_deadline_repo_reads_only_it() -> None:
    p = plan_pass(_FRESH, NOW, repos=["A", "B", "C"], changed=set(), digest="d",
                  below_floor=False, live={"A"}, pending={}, probes=3, always={"B"})  # fmt: skip
    assert (p.kind, p.only) == ("partial", frozenset({"B"}))


# ------------------- a queue change or a train's result wakes a pass (batch-driver-fixes R12-R15)

SID = "s-0a1b2c3d"
AT = "2026-10-12T11:00:00Z"
BUILT = {"kind": "queue_built", "at": AT, "slot": 1, "sha": "c1", "entry": {"batch": "b1"},
         "head": "h1", "patch_id": "p", "base": "m0", "parent": "m0"}  # fmt: skip
BEHIND = {**BUILT, "slot": 2, "sha": "c2", "entry": {"pr": 7, "kind": "operator"}, "head": "h7",
          "parent": "c1", "release": {"sha": "r2", "kind": "rc", "version": "1.0.0"}}  # fmt: skip
TRAIN_OPEN = {"kind": "train_open", "at": AT, "base": "m0",
              "members": [{"batch": "b1"}, {"pr": 7, "kind": "operator"}]}  # fmt: skip
TRAIN_END = {"kind": "train_end", "at": AT, "detail": "done"}
RELEASE = {"sha": "r9", "kind": "final", "version": "1.0.0"}
RELEASE_TRAIN = {"kind": "release_train", "at": AT, "base": "m0", "slot": 1, "release": RELEASE}
RETRY = {"kind": "release_retry", "at": AT, "by": "op"}
BLOCKED = {"kind": "release_blocked", "at": AT, "version": "1.0.0", "checks": ["test"]}
ADD = {"kind": "queue_add", "at": AT, "repo": REPO, "scope": SID, "pr": 7, "by": "op"}


def _judged(*events: dict[str, object], repo: str = REPO, scope: str = SID,
            requests: tuple[dict[str, object], ...] = ()) -> Judgements:  # fmt: skip
    record = {"repo": repo, "scope": scope, "base": "m0", "events": list(events)}
    return Judgements.model_validate(
        {"schema": 18, "queues": [record], "queue_requests": list(requests)}
    )


def test_a_queue_mark_moves_with_any_event_or_request_of_the_repo_in_this_scope() -> None:
    before = queue_marks(_judged(BUILT), SID)
    assert set(before) == {REPO}
    assert queue_marks(_judged(BUILT), SID) == before
    assert queue_marks(_judged(BUILT, RETRY), SID)[REPO] != before[REPO]
    assert queue_marks(_judged(BUILT, requests=(ADD,)), SID)[REPO] != before[REPO]
    # another scope's record and request, and another repo's, move nothing here
    mixed = _judged(BUILT, requests=({**ADD, "scope": "s-other"},))
    mixed.queues.extend(_judged(BUILT, scope="s-other").queues)
    mixed.queues.extend(_judged(RETRY, repo=OTHER).queues)
    assert queue_marks(mixed, SID)[REPO] == before[REPO]
    assert set(queue_marks(mixed, SID)) == {REPO, OTHER}
    assert queue_marks(_judged(BUILT), "s-none") == {}
    assert queue_marks(None, SID) == {}


def test_a_repo_whose_queue_mark_changed_is_read_whatever_the_pass() -> None:
    state = replace(_FRESH, queue_marks={"A": "a1", "B": "b1"})

    def plan(marks: dict[str, str] | None, changed: set[str], below: bool) -> tuple[object, ...]:
        p = plan_pass(state, NOW, repos=["A", "B", "C"], changed=changed, digest="d",
                      below_floor=below, live={"A"}, pending={}, probes=3, marks=marks)  # fmt: skip
        assert (p.dispatch_held is not None) is (p.kind == "essential")
        return p.kind, p.only, dict(p.marks)

    same = {"A": "a1", "B": "b1"}
    moved = {"A": "a1", "B": "b2"}
    assert plan(same, set(), False) == ("quiet", frozenset(), same)
    assert plan(moved, set(), False) == ("partial", frozenset({"B"}), moved)
    assert plan(moved, {"C"}, False) == ("partial", frozenset({"B", "C"}), moved)
    assert plan(moved, set(), True)[:2] == ("essential", frozenset({"B"}))
    assert plan(moved, {"A"}, True)[:2] == ("essential", frozenset({"A", "B"}))
    assert plan({"A": "a1"}, set(), False)[1] == frozenset({"B"})  # its last request went
    assert plan({**same, "gone": "g"}, set(), False)[0] == "quiet"  # out of the scope
    assert plan(None, set(), False)[0] == "quiet"  # the board, which runs no queue


def test_a_trains_tips_are_its_standing_slots_and_their_members_heads() -> None:
    train = (TRAIN_OPEN, BUILT, BEHIND)
    assert train_tips(_judged(*train), SID) == {REPO: ("c1", "h1", "r2", "h7")}
    lost = {"kind": "queue_slot_lost", "at": AT, "slot": 2, "sha": "r2", "found": "x"}
    assert train_tips(_judged(*train, lost), SID) == {REPO: ("c1", "h1")}
    assert train_tips(_judged(TRAIN_OPEN), SID) == {REPO: ()}  # open, nothing built yet
    for none in (_judged(), _judged(*train, TRAIN_END), _judged(RELEASE_TRAIN),
                 _judged(*train, scope="s-other"), None):  # fmt: skip
        assert train_tips(none, SID) == {}


def test_the_probe_set_adds_a_trains_tips_it_does_not_probe_already(tmp_path: Path) -> None:
    facts, judgements = _world(tmp_path)
    today = probe_set(facts.repos, facts, judgements)
    assert probe_set(facts.repos, facts, judgements, {}) == today
    got = probe_set(facts.repos, facts, judgements, {REPO: ("c1", "sha-101", "c2")})
    assert got == {
        **today,
        REPO: (*today[REPO], *checks_probes(REPO, "c1"), *checks_probes(REPO, "c2")),
    }


def test_an_unread_release_retry_is_owed_until_its_change_is_spent() -> None:
    judged = _judged(RETRY)
    spent = queue_marks(judged, SID)
    assert retries_owed(judged, SID, {}) == {REPO}
    assert retries_owed(judged, SID, spent) == set()
    assert retries_owed(judged, "s-other", {}) == set()
    assert retries_owed(_judged(BUILT), SID, {}) == set()


@pytest.mark.parametrize(
    ("events", "retried"),
    [
        ((BLOCKED, RETRY), True),
        ((RETRY, TRAIN_END), True),  # an end says nothing of the retry
        ((RETRY, {**RETRY, "version": "1.0.0"}), False),  # an ask, which `asked` holds
        ((RETRY, RELEASE_TRAIN), False),
        ((RETRY, TRAIN_OPEN), False),
        ((RETRY, BUILT), False),
        ((RETRY, BLOCKED), False),
        ((RETRY, {"kind": "release_refused", "at": AT, "version": "1", "reason": "x"}), False),
        ((RETRY, {**RETRY, "cancel": True}), False),
        ((BLOCKED,), False),
    ],
)
def test_a_replay_knows_a_retry_nothing_has_answered(
    events: tuple[dict[str, object], ...], retried: bool
) -> None:
    assert replay(_judged(*events).queues[0]).retried is retried
