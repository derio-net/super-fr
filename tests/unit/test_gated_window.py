"""The waiting list's merged PRs are those merged since the last final release (review t8-b1,
gates-and-queue R36a): the window `fr release status` counts, so a gate that holds no final
no longer parks the queue. A window that cannot be read fails closed, with its reason."""

from __future__ import annotations

from pathlib import Path

from fr.triage.wave_queue import GatedMerged, QueueConfig, plan_queue, states

from tests.unit.test_triage_collect import GATED_REPO, GATED_SCOPE, NOW, _gated_forge

TOKEN = "s3cr3t-t0ken"


def _facts(*prs: tuple[int, str | None, list[str]]) -> object:
    from fr.triage.collect import collect_facts
    from fr.triage.model import PullRequest

    facts = collect_facts(_gated_forge(), GATED_SCOPE, now=NOW)
    gated = [
        PullRequest(
            repo=GATED_REPO,
            number=n,
            title="t",
            state="MERGED",
            is_draft=False,
            merged_at=at,
            head_ref=f"feat/{n}",
            url=f"https://example.invalid/{n}",
            labels=labels,
            cross_repo=False,
        )  # fmt: skip
        for n, at, labels in prs
    ]
    return facts.model_copy(update={"gated_prs": gated})


def test_a_gate_merged_before_the_last_final_holds_no_wave() -> None:
    """The live case: #1915 merged before the last final still holds gate:tester; it is
    outside the window, so it parks no later wave. One merged after it, or with no merge
    date, still counts (fail closed)."""
    from fr.triage.gated_merged import gated_reads

    facts = _facts(
        (1915, "2026-12-03T10:00:00Z", ["gate:tester"]),
        (2001, "2026-12-12T10:00:00Z", ["gate:tester"]),
        (2002, None, ["gate:tester"]),
    )
    since = {GATED_REPO: "2026-12-10T00:00:00+00:00"}
    found, unread = gated_reads(facts, [], since=since)  # type: ignore[arg-type]
    assert unread == {}
    assert [m.pr for m in found[GATED_REPO]] == [2001, 2002]
    # no final yet: every merged PR counts, as `fr release status` reads it
    found, _ = gated_reads(facts, [], since={GATED_REPO: None})  # type: ignore[arg-type]
    assert [m.pr for m in found[GATED_REPO]] == [1915, 2001, 2002]


def test_an_unreadable_window_holds_every_gated_pr_with_its_reason() -> None:
    from fr.triage.gated_merged import gated_reads

    facts = _facts((1915, "2026-12-03T10:00:00Z", ["gate:tester"]))
    why = f"\x1b[31mfatal: https://user:{TOKEN}@git.example.invalid/o/r.git"
    found, unread = gated_reads(facts, [], since={}, since_unread={GATED_REPO: why})  # type: ignore[arg-type]
    assert GATED_REPO in unread and "last final release" in unread[GATED_REPO]
    assert TOKEN not in unread[GATED_REPO] and "\x1b" not in unread[GATED_REPO]
    # a repo the caller has no window for counts every merged PR (the board's other repos)
    found, unread = gated_reads(facts, [], since={})  # type: ignore[arg-type]
    assert unread == {} and [m.pr for m in found[GATED_REPO]] == [1915]


def test_the_stale_gate_of_a_finished_wave_does_not_park_a_later_gated_pr() -> None:
    """t8's probe, flipped: with #1915 outside the window, the wave-31 gated batch joins."""
    from fr.triage.gated_merged import gated_reads

    from tests.unit.test_wave_queue_planner import _approved, _batch, _live, _qs

    facts = _facts((1915, "2026-12-03T10:00:00Z", ["gate:tester"]))
    found, unread = gated_reads(facts, [], since={GATED_REPO: "2026-12-10T00:00:00+00:00"})  # type: ignore[arg-type]
    batches = [_batch("g31", 1, wave=31, events=[_approved(100, 10)])]
    live = {"g31": _live(100, "head-g31", labels=("gate:tester",))}
    qs = _qs(
        batches, {"g31": "pr-open"}, live=live, config=QueueConfig(depth=2),
        gated_merged=found.get(GATED_REPO, ()), gated_unread=unread.get(GATED_REPO, ""),
    )  # fmt: skip
    assert plan_queue(qs).waiting == ()
    assert not states(qs)["g31"].startswith("waiting")
    held = (GatedMerged(pr=1915, wave=30, gates=("tester",)),)
    assert plan_queue(_qs(batches, {"g31": "pr-open"}, live=live, config=QueueConfig(depth=2),
                          gated_merged=held)).waiting == ("g31",)  # fmt: skip


def test_the_driver_reads_each_repos_window_from_its_clone(tmp_path: Path) -> None:
    from fr.triage import wave_driver_reads
    from fr.triage.gitseam import GitError

    class Ok:
        def _fetched_reader(self, repo: str) -> object:
            return object()

    class Bad:
        def _fetched_reader(self, repo: str) -> object:
            raise GitError(f"fatal: https://user:{TOKEN}@git.example.invalid/o/r.git")

    import fr.triage.release_facts as rf

    original = rf.final_since
    try:
        rf.final_since = lambda checkout: "2026-12-10T00:00:00+00:00"  # type: ignore[assignment]
        since, unread = wave_driver_reads.ReadsMixin._final_since(Ok(), {"o/r"})  # type: ignore[arg-type]
        assert since == {"o/r": "2026-12-10T00:00:00+00:00"} and unread == {}
    finally:
        rf.final_since = original
    since, unread = wave_driver_reads.ReadsMixin._final_since(Bad(), {"o/r"})  # type: ignore[arg-type]
    assert since == {} and TOKEN not in unread["o/r"]


# -- the board reads the same window and the same vouch as the driver (t8 leftovers B1, A2) --

WINDOW = "2026-12-10T00:00:00+00:00"


def _board_world(merged_labels: list[str], merged_at: str = "2026-10-02T11:00:00Z") -> object:
    """Batch m (wave 1) merged on *merged_at* with *merged_labels*; batch a (wave 2) open,
    approved, delivered and holding `gate:tester`."""
    from tests.unit.triage_board_fixtures import (
        DELIVERED,
        dispatch,
        facts,
        issue,
        j,
        judgements,
        pr,
    )
    from tests.unit.triage_board_fixtures import batch as mk_batch

    merged = pr(10, "feat/batch-m", state="MERGED", merged_at=merged_at, labels=merged_labels)
    open_ = pr(11, "feat/batch-a", labels=["approved-fr", "gate:tester"], **DELIVERED)
    held = bool(release_holds_of(merged_labels))
    f = facts([issue(1, prs=[merged]), issue(2, prs=[open_])], schema=13,
              config={"example-org/widgets": {"queue": {"ci": "push"}}},
              gated_prs=[merged] if held else [],
              passed_prs=[] if held else [merged])  # fmt: skip
    jd = judgements(
        {"widgets#1": j(1), "widgets#2": j(1)},
        [mk_batch("m", [1], wave=1, events=[dispatch("m")]),
         mk_batch("a", [2], wave=2, events=[dispatch("a")])],
    )  # fmt: skip
    return f, jd


def release_holds_of(labels: list[str]) -> tuple[str, ...]:
    from fr.labels import release_holds

    return tuple(release_holds(labels))


def _waiting(snap: object) -> dict[str, str]:
    from fr.triage.batch_drive import queue_snapshot
    from fr.triage.wave_queue import waiting

    from tests.unit.triage_board_fixtures import REPO

    return waiting(queue_snapshot(snap, REPO))  # type: ignore[arg-type]


def _driver_view(f: object, jd: object, board: object, inputs: object) -> object:
    """The driver's snapshot of the same world: the board's, with the waiting list read by
    `gated_reads` from the driver's own reads (the window and the vouch, `inputs`)."""
    from dataclasses import replace

    from fr.triage.gated_merged import gated_reads

    found, unread = gated_reads(
        f, jd.batches, since=inputs.since, since_unread=inputs.since_unread,  # type: ignore[attr-defined]
        vouch=inputs.vouch,  # type: ignore[attr-defined]
    )  # fmt: skip
    return replace(board, gated_merged=found, gated_unread=unread)  # type: ignore[type-var]


def test_the_board_and_the_driver_agree_on_an_old_held_gate() -> None:
    """B1: #10 merged before the last final still holds gate:tester. The driver leaves it out
    of the window and admits a; the board, given the same window, admits a too."""
    from fr.triage.gated_merged import GatedInputs
    from fr.triage.views import drive_snapshot

    from tests.unit.triage_board_fixtures import REPO

    f, jd = _board_world(["gate:tester"])  # type: ignore[misc]
    inputs = GatedInputs(since={REPO: WINDOW}, since_unread={})
    board = drive_snapshot(f, jd, gated=inputs)
    assert "a" not in _waiting(board)
    assert _waiting(_driver_view(f, jd, board, inputs)) == _waiting(board)
    # merged after the last final, the same gate holds a on both
    f2, _ = _board_world(["gate:tester"], merged_at="2026-12-12T10:00:00Z")  # type: ignore[misc]
    board = drive_snapshot(f2, jd, gated=inputs)
    assert _waiting(board)["a"].startswith("waiting: gates of wave 1")
    assert _waiting(_driver_view(f2, jd, board, inputs)) == _waiting(board)


def test_a_board_whose_window_read_failed_says_so_on_the_waiting_line() -> None:
    from fr.triage.gated_merged import GatedInputs
    from fr.triage.views import drive_snapshot

    from tests.unit.triage_board_fixtures import REPO

    f, jd = _board_world(["gate:tester"])  # type: ignore[misc]
    why = f"\x1b[31mfatal: https://user:{TOKEN}@git.example.invalid/o/r.git"
    line = _waiting(drive_snapshot(f, jd, gated=GatedInputs(since={}, since_unread={REPO: why})))[
        "a"
    ]
    assert "last final release could not be read" in line
    assert TOKEN not in line and "\x1b" not in line
    # a board that read no window at all says so, and holds (fail closed)
    line = _waiting(drive_snapshot(f, jd))["a"]
    assert "last final release could not be read" in line and "clone it runs in" in line


def _vouched(*passes: str) -> tuple[list[tuple[str, int]], object]:
    calls: list[tuple[str, int]] = []

    def vouch(repo: str, number: int, labels: object) -> tuple[str, ...]:
        calls.append((repo, number))
        return passes

    return calls, vouch


def test_an_unvouched_pass_on_an_earlier_wave_keeps_the_later_gated_pr_waiting() -> None:
    """A2 in the waiting list: #10's gate:tester-passed counts only when a write-access,
    non-bot account added it; the driver and the board read the vouch the same way."""
    from fr.triage.gated_merged import GatedInputs
    from fr.triage.views import drive_snapshot

    from tests.unit.triage_board_fixtures import REPO

    labels = ["gate:tester", "gate:tester-passed"]
    f, jd = _board_world(labels, merged_at="2026-12-12T10:00:00Z")  # type: ignore[misc]
    calls, unvouched = _vouched()
    inputs = GatedInputs(since={REPO: WINDOW}, since_unread={}, vouch=unvouched)  # type: ignore[arg-type]
    board = drive_snapshot(f, jd, gated=inputs)
    assert _waiting(board)["a"].startswith("waiting: gates of wave 1 (#10)")
    assert _waiting(_driver_view(f, jd, board, inputs)) == _waiting(board)
    assert calls and set(calls) == {(REPO, 10)}
    _, vouched = _vouched("gate:tester-passed")
    inputs = GatedInputs(since={REPO: WINDOW}, since_unread={}, vouch=vouched)  # type: ignore[arg-type]
    board = drive_snapshot(f, jd, gated=inputs)
    assert "a" not in _waiting(board)
    assert _waiting(_driver_view(f, jd, board, inputs)) == _waiting(board)


def test_a_failed_vouch_read_keeps_the_gated_pr_waiting_with_a_safe_reason() -> None:
    from fr.triage.gated_merged import GatedInputs
    from fr.triage.views import drive_snapshot

    from tests.unit.triage_board_fixtures import REPO

    def broken(repo: str, number: int, labels: object) -> tuple[str, ...]:
        raise RuntimeError(f"\x1b[31mHTTP 502 https://user:{TOKEN}@api.example.invalid/x")

    f, jd = _board_world(["gate:tester", "gate:tester-passed"], merged_at="2026-12-12T10:00:00Z")  # type: ignore[misc]
    inputs = GatedInputs(since={REPO: WINDOW}, since_unread={}, vouch=broken)
    line = _waiting(drive_snapshot(f, jd, gated=inputs))["a"]
    assert "could not be read" in line and "#10" in line
    assert TOKEN not in line and "\x1b" not in line


def test_the_vouch_is_read_only_inside_the_window_and_only_for_a_pass() -> None:
    """Bounded forge reads: a PR merged before the last final, or one with no pass label,
    is never asked about."""
    from fr.triage.gated_merged import gated_reads

    facts = _facts(
        (1915, "2026-12-03T10:00:00Z", ["gate:tester", "gate:tester-passed"]),
        (2001, "2026-12-12T10:00:00Z", ["gate:tester"]),
        (2002, "2026-12-12T11:00:00Z", ["gate:tester", "gate:ops-post", "gate:tester-passed"]),
    )
    calls, vouch = _vouched()
    found, unread = gated_reads(facts, [], since={GATED_REPO: WINDOW}, vouch=vouch)  # type: ignore[arg-type]
    assert calls == [(GATED_REPO, 2002)] and unread == {}
    # unvouched, #2002's tester pass is no pass: both gates hold
    assert set({m.pr: m.gates for m in found[GATED_REPO]}[2002]) == {"tester", "ops-post"}


def test_collect_lists_a_merged_pr_whose_gates_only_a_label_passed(tmp_path: Path) -> None:
    """The waiting list needs the PRs whose every gate a pass label settles: an unvouched
    pass holds again. They are kept apart (`passed_prs`), so no gated card shows them."""
    from fr.triage.collect import collect_facts

    from tests.unit.test_triage_collect import _gated_pr

    forge = _gated_forge(
        gated={
            GATED_REPO: [
                _gated_pr(1, ["gate:tester"]),
                _gated_pr(3, ["gate:tester", "gate:tester-passed"]),
            ]
        }  # fmt: skip
    )
    facts = collect_facts(forge, GATED_SCOPE, now=NOW)
    assert [p.number for p in facts.gated_prs] == [1]
    assert [p.number for p in facts.passed_prs] == [3]
    assert {p.number for p in facts.collected_prs(GATED_REPO)} >= {1, 3}


def test_the_driver_vouches_through_the_one_reader(monkeypatch: object) -> None:
    from fr.triage import ops_pre_pass, wave_driver_reads

    seen: list[tuple[object, str, int]] = []

    def fake(client: object, repo: str, number: int, labels: object) -> tuple[str, ...]:
        seen.append((client, repo, number))
        return ("gate:tester-passed",)

    monkeypatch.setattr(ops_pre_pass, "vouched_passes", fake)  # type: ignore[attr-defined]

    class Driver:
        def client(self, facts: object, repo: str) -> str:
            return f"client:{repo}"

    vouch = wave_driver_reads.ReadsMixin._gate_vouch(Driver(), object())  # type: ignore[arg-type]
    assert vouch("o/r", 7, ["gate:tester-passed"]) == ("gate:tester-passed",)
    assert seen == [("client:o/r", "o/r", 7)]


def test_the_board_reads_its_clones_window_and_vouch_like_the_driver(monkeypatch: object) -> None:
    """`board_gated`: the clone's own repo gets its last final from the driver's reader and
    the vouch from the release's; another repo, or a failed read, holds and says so."""
    from fr.commands import triage_kanban_cmd as kc
    from fr.triage import ops_pre_pass, release_facts
    from fr.triage.gitseam import GitError

    f, _ = _board_world(["gate:tester"])  # type: ignore[misc]

    class Clone:
        path = Path(".")

        def __init__(self, origin: str) -> None:
            self.origin = origin

        def origin_repo(self) -> str:
            return self.origin

    mp = monkeypatch
    mp.setattr(kc.Checkout, "at", staticmethod(lambda _p: Clone("Example-Org/Widgets")))  # type: ignore[attr-defined]
    mp.setattr(release_facts, "final_since", lambda checkout: WINDOW)  # type: ignore[attr-defined]
    mp.setattr(kc, "make_client", lambda url: f"client:{url}")  # type: ignore[attr-defined]
    seen: list[tuple[object, int]] = []
    mp.setattr(ops_pre_pass, "vouched_passes",  # type: ignore[attr-defined]
               lambda client, repo, n, labels: seen.append((client, n)) or ())  # fmt: skip
    got = kc.board_gated(f)  # type: ignore[arg-type]
    assert dict(got.since) == {"example-org/widgets": WINDOW} and dict(got.since_unread) == {}
    assert got.vouch is not None and got.vouch("example-org/widgets", 10, []) == ()
    assert seen == [("client:https://github.com/example-org/widgets", 10)]

    def broken(checkout: object) -> str:
        raise GitError(f"fatal: https://user:{TOKEN}@git.example.invalid/o/r.git")

    mp.setattr(release_facts, "final_since", broken)  # type: ignore[attr-defined]
    got = kc.board_gated(f)  # type: ignore[arg-type]
    assert got.since == {} and "example-org/widgets" in got.since_unread
    mp.setattr(kc.Checkout, "at", staticmethod(lambda _p: Clone("other/repo")))  # type: ignore[attr-defined]
    assert kc.board_gated(f) == kc.GatedInputs()  # type: ignore[arg-type]


def test_a_repo_the_pass_left_unread_is_never_opened_for_its_window_or_environments() -> None:
    """A repo with no clone (or one collect skipped) is unread with that reason; neither read
    opens a clone for it, so none falls back to the current directory's."""
    from fr.triage import wave_driver_reads

    class NoOpen:
        def _fetched_reader(self, repo: str) -> object:
            raise AssertionError(f"opened a clone for {repo}")

        def _placement_of(self, repo: str) -> str:
            raise AssertionError(f"read the placement of {repo}")

    skip = {"o/gone": "drive has no clone of it"}
    since, unread = wave_driver_reads.ReadsMixin._final_since(NoOpen(), {"o/gone"}, skip)  # type: ignore[arg-type]
    assert since == {} and unread == skip
    envs, unread = wave_driver_reads.ReadsMixin._final_envs(NoOpen(), {"o/gone"}, skip)  # type: ignore[arg-type]
    assert envs == {} and unread == skip


# -- a schema-2 run's PR waits on what its delivery published (spec 2026-12-batch-workflow-solo
# §D, R13): typed obligations, read the same way by the board and the driver --


def _typed_world(labels: list[str], *, listed: bool, closed: bool = False) -> object:
    """`_board_world` merged after the window, with #10 in the collected gated/passed lists
    only when *listed* (a label removed by hand takes it off both), and batch m closed out
    when *closed*."""
    from tests.unit.triage_board_fixtures import (
        DELIVERED,
        dispatch,
        facts,
        issue,
        j,
        judgements,
        pr,
    )
    from tests.unit.triage_board_fixtures import batch as mk_batch

    merged = pr(10, "feat/batch-m", state="MERGED", merged_at="2026-12-12T10:00:00Z",
                labels=labels)  # fmt: skip
    open_ = pr(11, "feat/batch-a", labels=["approved-fr", "gate:tester"], **DELIVERED)
    f = facts([issue(1, prs=[merged]), issue(2, prs=[open_])], schema=13,
              config={"example-org/widgets": {"queue": {"ci": "push"}}},
              gated_prs=[merged] if listed else [], passed_prs=[])  # fmt: skip
    m_events = [dispatch("m")]
    if closed:
        m_events.append({"kind": "closeout", "at": "2026-12-12T11:00:00Z", "runner": "fake",
                         "handle": "h", "archived": 12})  # fmt: skip
    jd = judgements(
        {"widgets#1": j(1), "widgets#2": j(1)},
        [mk_batch("m", [1], wave=1, events=m_events),
         mk_batch("a", [2], wave=2, events=[dispatch("a")])],
    )  # fmt: skip
    return f, jd


def _typed(owed: dict[int, tuple[str, ...]] | Exception) -> tuple[list[int], object]:
    asked: list[int] = []

    def typed(repo: str, number: int) -> tuple[str, ...]:
        asked.append(number)
        if isinstance(owed, Exception):
            raise owed
        return owed.get(number, ())

    return asked, typed


def _both(f: object, jd: object, inputs: object) -> dict[str, str]:
    """The waiting lines of the board, after asserting the driver's view reads the same."""
    from dataclasses import replace

    from fr.triage.gated_merged import gated_reads
    from fr.triage.views import drive_snapshot

    board = drive_snapshot(f, jd, gated=inputs)  # type: ignore[arg-type]
    found, unread = gated_reads(
        f, jd.batches, since=inputs.since, since_unread=inputs.since_unread,  # type: ignore[attr-defined]
        vouch=inputs.vouch, typed=inputs.typed,  # type: ignore[attr-defined]
    )  # fmt: skip
    assert _waiting(replace(board, gated_merged=found, gated_unread=unread)) == _waiting(board)
    return _waiting(board)


def test_a_removed_label_erases_no_typed_obligation() -> None:
    """Batch m's PR #10 lost its `gate:tester` label by hand, so collect lists it nowhere; its
    run still owes `tester`, so the later gated batch a keeps waiting. Read from labels alone
    (no typed reader), a would be admitted: the reading this replaces."""
    from fr.triage.gated_merged import GatedInputs

    from tests.unit.triage_board_fixtures import REPO

    f, jd = _typed_world([], listed=False)  # type: ignore[misc]
    asked, typed = _typed({10: ("tester",)})
    inputs = GatedInputs(since={REPO: WINDOW}, typed=typed)  # type: ignore[arg-type]
    assert _both(f, jd, inputs)["a"].startswith("waiting: gates of wave 1 (#10)")
    assert set(asked) == {10}
    assert "a" not in _both(f, jd, GatedInputs(since={REPO: WINDOW}))


def test_a_pass_label_with_no_qualified_pass_credits_no_typed_obligation() -> None:
    """#10 carries a vouched `gate:tester-passed`, but no qualified pass for its run, landing
    and obligations: the label credits nothing, and a still waits. Once every run passed,
    nothing holds."""
    from fr.triage.gated_merged import GatedInputs

    from tests.unit.triage_board_fixtures import REPO

    f, jd = _typed_world(["gate:tester-passed"], listed=True)  # type: ignore[misc]
    _, vouched = _vouched("gate:tester-passed")
    _, owes = _typed({10: ("tester",)})
    inputs = GatedInputs(since={REPO: WINDOW}, vouch=vouched, typed=owes)  # type: ignore[arg-type]
    assert _both(f, jd, inputs)["a"].startswith("waiting: gates of wave 1 (#10)")
    _, done = _typed({})
    inputs = GatedInputs(since={REPO: WINDOW}, vouch=vouched, typed=done)  # type: ignore[arg-type]
    assert "a" not in _both(f, jd, inputs)


def test_a_closed_out_batch_is_not_read_and_an_unread_obligation_holds() -> None:
    from fr.triage.gated_merged import GatedInputs

    from tests.unit.triage_board_fixtures import REPO

    f, jd = _typed_world([], listed=False, closed=True)  # type: ignore[misc]
    asked, typed = _typed({10: ("tester",)})
    assert "a" not in _both(f, jd, GatedInputs(since={REPO: WINDOW}, typed=typed))  # type: ignore[arg-type]
    assert asked == []  # its close-out waited for every pass: nothing left to read
    f, jd = _typed_world([], listed=False)  # type: ignore[misc]
    _, broken = _typed(RuntimeError(f"HTTP 502 https://user:{TOKEN}@api.example.invalid/x"))
    line = _both(f, jd, GatedInputs(since={REPO: WINDOW}, typed=broken))["a"]  # type: ignore[arg-type]
    assert "typed obligations of #10 could not be read" in line and TOKEN not in line
