"""The planner and the executor over real git and a fake forge, pass by pass (spec
2026-11-19-wave-merge-queue R4, R9, R10, R24, R33, R35; Test Plan 1, 16, 25).

A small driver loop stands in for `fr triage batch drive`: it builds a `QueueSnapshot`
from the in-memory records and the fake forge, resumes, plans, gates and executes. A
driver killed after `queue_built` and again after the landing push resumes from the
events and the remote, and never lands twice; `post_merge` runs once per landing.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.triage.approval import First
from fr.triage.batch_drive import LivePr
from fr.triage.gitseam import Checkout, PushRefusedError
from fr.triage.model import (
    Batch,
    CursorPosition,
    PostMergeEvent,
    QueueBuiltEvent,
    QueueHaltEvent,
    QueueLandEvent,
    QueueRecord,
    QueueRetryEvent,
    QueueSlotLostEvent,
)
from fr.triage.queue_exec import EntryInput, QueueExecutor, QueuePorts, slot_ref
from fr.triage.queue_facts import durable_conflicts, durable_trials, late_pushes
from fr.triage.queue_trial import trial_port
from fr.triage.wave_queue import QueueConfig, QueueSnapshot, SlotCheck, plan_queue, replay

from tests.integration.queue_git import REPO, SCOPE, FakeForge, World, forge, git, world

DELIVERED = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)


class KilledError(Exception):
    """The driver died here."""


class Driver:
    def __init__(
        self, w: World, f: FakeForge, *, config: QueueConfig, fresh: bool = False,
        checkout: Checkout | None = None,
    ) -> None:  # fmt: skip
        self.w, self.f, self.config = w, f, config
        # gates-and-queue R34: a driver that runs one process per pass builds its executor
        # afresh each pass from the stored records alone
        self.fresh = fresh
        self._checkout = checkout  # None: the world's clone, as it is when the ports are built
        self.files: dict[int, tuple[str, ...]] = {}  # the files each PR changes, as read
        self.green: Callable[[str], bool] | None = None  # combination sha -> its CI is green
        self.lease: Callable[[], None] | None = None  # the drive lease read again (R34a)
        self.records: list[QueueRecord] = []
        self.batches = {f"b{n}": _batch(f"b{n}", n) for n in w.prs}
        self.post_merges: list[tuple[str, ...]] = []
        self.post_merge_fails: str | None = None
        self.kill_on: Callable[[Any], bool] = lambda e: False
        self.clock = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
        self.executor = QueueExecutor(self.ports())

    def now(self) -> datetime:
        self.clock += timedelta(seconds=1)
        return self.clock

    def ports(self) -> QueuePorts:
        return QueuePorts(
            checkout=self._checkout or self.w.checkout, client=self.f, repo=REPO, scope=SCOPE,
            default="main", method="merge", version=None, config=self.config,
            scratch=self.w.scratch, record=self.record, entry_of=self.entry_of, pr_of=self.pr_of,
            post_merge=self.post_merge, now=self.now, sleep=lambda _s: None,
            trial=trial_port(self._checkout or self.w.checkout, None), lease=self.lease,
        )  # fmt: skip

    def record(self, event: Any, *, base: str = "") -> None:
        """As `fr.triage.queue_record.queue_writer`: with no current record (gates-and-queue
        R28: no `queue_open`), an event given a base starts one there."""
        if not self.records and base:
            self.records.append(QueueRecord(repo=REPO, scope=SCOPE, base=base))
        last = self.records[-1]
        self.records[-1] = last.model_copy(update={"events": [*last.events, event]})
        if self.kill_on(event):
            raise KilledError(event.kind)

    def entry_of(self, key: str) -> EntryInput | None:
        return self.w.entry(int(key[1:]))

    def pr_of(self, key: str) -> tuple[int, str] | None:
        n = int(key[1:])
        return n, self.w.prs[n]

    def post_merge(self, keys: tuple[str, ...]) -> str | None:
        self.post_merges.append(keys)
        if self.post_merge_fails is not None:
            return self.post_merge_fails
        for k in keys:
            b = self.batches[k]
            event = PostMergeEvent(kind="post_merge", at=self.now())
            self.batches[k] = b.model_copy(update={"events": [*b.events, event]})
        return None

    def snapshot(self) -> QueueSnapshot:
        live = {k: _live(self.f.pr_view(REPO, int(k[1:])), int(k[1:]), self.files)
                for k in self.batches}  # fmt: skip
        slots = {}
        if self.green is not None and self.records:
            slots = {c.sha: SlotCheck("green" if self.green(c.sha) else "pending")
                     for c in replay(self.records[-1]).combos.values()}  # fmt: skip
        stages = {k: "merged" if pr.state == "MERGED" else "pr-open" for k, pr in live.items()}
        return QueueSnapshot(
            repo=REPO, scope=SCOPE, config=self.config, now=self.clock,
            batches=tuple(self.batches.values()), stages=stages,  # type: ignore[arg-type]
            live=live, approvals={k: First(pr.head) for k, pr in live.items()},
            records=tuple(self.records), base=self.w.main(), slots=slots, method="merge",
            conflicts=durable_conflicts(self.records), trials=durable_trials(self.records),
            # every PR's run delivered (batch-merge-readiness R1): the queue is under test
            cursors={k: (pr.head, DELIVERED, "read") for k, pr in live.items()},
        )  # fmt: skip

    def one_pass(self) -> list[str]:
        if self.fresh:
            self.executor = QueueExecutor(self.ports())
        record = self.records[-1] if self.records else None
        lines = self.executor.resume(record, self.records)
        record = self.records[-1] if self.records else None
        plan = plan_queue(self.snapshot())
        plan = self.executor.gate(plan, record, self.batches.values())
        self.last_plan = plan
        return lines + self.executor.execute(plan, record, self.records)

    def events(self, kind: type) -> list[Any]:
        return [e for r in self.records for e in r.events if isinstance(e, kind)]


def _batch(bid: str, n: int) -> Batch:
    return Batch.model_validate({
        "id": bid, "title": bid, "ids": [f"demo#{n}"], "wave": 1,
        "events": [{"kind": "dispatch", "at": "2026-11-20T09:00:00Z", "runner": "fake",
                    "handle": "h", "branch": f"feat/pr-{n}"}],
    })  # fmt: skip


def _live(view: dict[str, Any], n: int, files: dict[int, tuple[str, ...]] | None = None) -> LivePr:
    return LivePr(number=n, state=view["state"], draft=False, head=view["head_oid"],
                  head_ref=view["head_ref"], files=(files or {}).get(n, ()),
                  labels=tuple(view.get("labels") or ()))  # fmt: skip  # read: R36a waits on None


def _driver(tmp_path: Path, config: QueueConfig | None = None) -> Driver:
    w = world(tmp_path)
    w.pr(1, {"b.txt": "bravo\n"})
    w.pr(2, {"c.txt": "charlie\n"})
    w.fetch()
    return Driver(w, forge(w, tmp_path), config=config or QueueConfig(ci="none"))


def test_a_queue_builds_lands_once_and_runs_post_merge_once(tmp_path: Path) -> None:
    d = _driver(tmp_path)
    for _ in range(5):
        d.one_pass()
    lands = d.events(QueueLandEvent)
    assert len(lands) == 1 and [e.batch for e in lands[0].entries] == ["b1", "b2"]
    assert d.w.main() == lands[0].main
    built = d.events(QueueBuiltEvent)
    assert d.w.main() == built[-1].sha  # exactly the tested commit (R9)
    assert d.post_merges == [("b1", "b2")]  # once per landing (R33)
    assert not any(e.kind in ("queue_open", "queue_drain") for e in d.records[-1].events)  # R28
    assert d.w.remote(slot_ref(SCOPE, 1)) and d.w.remote(slot_ref(SCOPE, 2))


def test_a_driver_killed_after_queue_built_resumes_and_lands_once(tmp_path: Path) -> None:
    d = _driver(tmp_path)
    d.kill_on = lambda e: isinstance(e, QueueBuiltEvent)
    with pytest.raises(KilledError):
        d.one_pass()  # slot-1 recorded, never pushed
    d.kill_on = lambda e: False
    recorded = d.events(QueueBuiltEvent)[0].sha
    lines = d.executor.resume(d.records[-1])
    assert any("re-pushed" in line for line in lines)
    assert set(late_pushes(d.records[-1])) == {d.w.remote(slot_ref(SCOPE, 1))}
    assert d.w.remote(slot_ref(SCOPE, 1)) == recorded
    for _ in range(5):
        d.one_pass()
    landed = [e.batch for land in d.events(QueueLandEvent) for e in land.entries]
    assert sorted(landed) == ["b1", "b2"] and len(set(landed)) == 2  # each landed once
    assert [f.pr_view(REPO, n)["state"] for f in [d.f] for n in (1, 2)] == ["MERGED"] * 2


def test_a_driver_killed_after_the_land_push_records_it_and_never_lands_again(
    tmp_path: Path,
) -> None:
    d = _driver(tmp_path)
    d.one_pass()  # build both
    d.kill_on = lambda e: isinstance(e, QueueLandEvent)
    with pytest.raises(KilledError):
        d.one_pass()  # pushed, then died before anything else
    d.records[-1] = d.records[-1].model_copy(
        update={"events": [e for e in d.records[-1].events if not isinstance(e, QueueLandEvent)]}
    )  # the record never reached the file
    d.kill_on = lambda e: False
    main = d.w.main()
    lines = d.one_pass()
    assert any("recorded, not pushed again" in line for line in lines)
    for _ in range(3):
        d.one_pass()
    assert d.w.main() == main and len(d.events(QueueLandEvent)) == 1
    assert d.post_merges == [("b1", "b2")]


def test_a_failed_post_merge_pauses_landings_with_a_need(tmp_path: Path) -> None:
    d = _driver(tmp_path, QueueConfig(ci="none", depth=1))
    d.post_merge_fails = "make install: exit 2"
    for _ in range(3):
        d.one_pass()  # build b1, land b1 (post_merge fails)
    assert len(d.events(QueueLandEvent)) == 1
    record = d.records[-1]
    plan = d.executor.gate(plan_queue(d.snapshot()), record, d.batches.values())
    assert not any(a.kind == "queue-land" for a in plan.actions)
    assert any(a.kind == "queue-need" and "make install" in a.detail for a in plan.actions)
    d.post_merge_fails = None
    for _ in range(4):
        d.one_pass()
    assert len(d.events(QueueLandEvent)) == 2


def test_a_landed_pr_the_forge_still_shows_open_pauses_the_queue(tmp_path: Path) -> None:
    d = _driver(tmp_path, QueueConfig(ci="none", depth=1))
    d.f.sticky.add(1)
    lines: list[str] = []
    for _ in range(3):
        lines += d.one_pass()
    assert any("#1 not yet marked merged" in line for line in lines)
    for _ in range(3):
        lines += d.one_pass()  # b2 is built and green, but nothing lands behind #1
    assert len(d.events(QueueLandEvent)) == 1
    plan = d.executor.gate(plan_queue(d.snapshot()), d.records[-1], d.batches.values())
    assert any(a.kind == "queue-need" and "did not mark #1 merged" in a.detail
               for a in plan.actions)  # fmt: skip
    d.f.sticky.clear()
    for _ in range(3):
        d.one_pass()
    assert len(d.events(QueueLandEvent)) == 2


# ------------------------------------------------ a halted queue stays halted (p3-r1)


def _pushed_to_slot(d: Driver, slot: int, files: dict[str, str]) -> str:
    """Another writer's push to slot *slot*: a commit on main writing *files*."""
    seed = d.w.seed
    git(seed, "fetch", "--quiet", "origin")
    git(seed, "checkout", "--quiet", "-B", "intruder", "origin/main")
    for path, text in files.items():
        (seed / path).write_text(text)
    git(seed, "add", "--all")
    git(seed, "commit", "--quiet", "-m", "not the queue's")
    git(seed, "push", "--quiet", "--force", "origin", f"intruder:{slot_ref(SCOPE, slot)}")
    git(seed, "checkout", "--quiet", "--detach")
    return d.w.remote(slot_ref(SCOPE, slot))


def test_a_land_merge_tree_mismatch_stops_the_queue_until_the_operator_acts(
    tmp_path: Path,
) -> None:
    d = _driver(tmp_path, QueueConfig(ci="none", land="merge"))
    d.f.main_after_merge = "drift.txt"
    lines: list[str] = []
    for _ in range(3):
        lines += d.one_pass()  # build both, land: the tree check fails
    assert any("stopped" in line and "tree" in line for line in lines)
    (halt,) = d.events(QueueHaltEvent)
    assert halt.state == "stopped" and halt.land == "merge" and halt.main == d.w.main()
    merges, lands = len(d.f.merges), len(d.events(QueueLandEvent))
    for _ in range(3):
        d.one_pass()
    assert len(d.f.merges) == merges and len(d.events(QueueLandEvent)) == lands
    assert len(d.events(QueueBuiltEvent)) == 2  # nothing is built either
    (need,) = d.last_plan.actions
    assert need.kind == "queue-need" and "stopped" in need.detail and "tree" in need.detail


def test_a_push_the_protection_refuses_holds_the_queue_with_a_need(tmp_path: Path) -> None:
    d = _driver(tmp_path)
    hook = d.w.origin / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 0\n")  # the slots push fine
    hook.chmod(0o755)
    d.one_pass()  # build
    hook.write_text('#!/bin/sh\necho "error: GH013: Repository rule violations found" >&2\n'
                    'echo x >> "$GIT_DIR/refused"\nexit 1\n')  # fmt: skip
    main = d.w.main()
    d.one_pass()  # land: refused
    (halt,) = d.events(QueueHaltEvent)
    assert halt.state == "held" and "GH013" in halt.detail and "queue.land: merge" in halt.detail
    tries = (d.w.origin / "refused").read_text().count("x")
    for _ in range(2):
        d.one_pass()
    assert (d.w.origin / "refused").read_text().count("x") == tries  # no push tried again
    assert d.w.main() == main and d.events(QueueLandEvent) == []
    (need,) = d.last_plan.actions
    assert need.kind == "queue-need" and "GH013" in need.detail and "held" in need.detail
    hook.write_text("#!/bin/sh\nexit 0\n")  # the forge's own merges are not refused
    d.config = QueueConfig(ci="none", land="merge")  # the operator acts
    d.executor.ports = d.ports()
    for _ in range(3):
        d.one_pass()
    assert len(d.events(QueueLandEvent)) == 1  # lands through the forge now


# ------------------------------------------------ resume reads the forge (R24; p3-r3)


def test_a_land_push_killed_then_main_moved_foreign_is_recorded_and_never_repushed(
    tmp_path: Path,
) -> None:
    d = _driver(tmp_path)
    d.one_pass()  # build both
    d.kill_on = lambda e: isinstance(e, QueueLandEvent)
    with pytest.raises(KilledError):
        d.one_pass()
    d.records[-1] = d.records[-1].model_copy(
        update={"events": [e for e in d.records[-1].events if not isinstance(e, QueueLandEvent)]}
    )  # the record never reached the file
    d.kill_on = lambda e: False
    tip = d.w.main()
    foreign = d.w.move_main({"f.txt": "foreign\n"})  # someone merged on top meanwhile
    lines = d.one_pass()
    assert any("recorded, not pushed again" in line and "moved on" in line for line in lines)
    (land,) = d.events(QueueLandEvent)
    assert land.main == tip and [e.batch for e in land.entries] == ["b1", "b2"]
    for _ in range(3):
        d.one_pass()
    assert len(d.events(QueueLandEvent)) == 1 and d.w.main() == foreign


def _kill_after_merge(d: Driver, number: int) -> None:
    real = d.f.pr_merge

    def merge(repo: str, n: int, **kw: Any) -> None:
        real(repo, n, **kw)
        if n == number:
            raise KilledError(f"after merging #{n}")

    d.f.pr_merge = merge  # type: ignore[method-assign]


def test_a_land_merge_killed_after_its_first_merge_records_it_and_lands_the_rest(
    tmp_path: Path,
) -> None:
    d = _driver(tmp_path, QueueConfig(ci="none", land="merge"))
    d.one_pass()  # build both
    _kill_after_merge(d, 1)
    with pytest.raises(KilledError):
        d.one_pass()  # #1 merged through the forge, then the driver died
    d.f.pr_merge = FakeForge.pr_merge.__get__(d.f)  # type: ignore[method-assign]
    assert d.events(QueueLandEvent) == []
    lines = d.one_pass()
    assert any("b1 had merged through the forge" in line for line in lines)
    first = d.events(QueueLandEvent)[0]
    assert [e.batch for e in first.entries] == ["b1"] and d.events(QueueHaltEvent) == []
    for _ in range(4):
        d.one_pass()
    assert [n for n, _, _ in d.f.merges] == [1, 2]  # each merged once
    assert [[e.batch for e in x.entries] for x in d.events(QueueLandEvent)] == [["b1"], ["b2"]]


def test_a_land_merge_killed_after_every_merge_records_the_whole_landing(tmp_path: Path) -> None:
    d = _driver(tmp_path, QueueConfig(ci="none", land="merge"))
    d.one_pass()  # build both (R28: no open pass)
    _kill_after_merge(d, 2)
    with pytest.raises(KilledError):
        d.one_pass()
    d.f.pr_merge = FakeForge.pr_merge.__get__(d.f)  # type: ignore[method-assign]
    d.one_pass()
    (land,) = d.events(QueueLandEvent)
    assert [e.batch for e in land.entries] == ["b1", "b2"] and land.main == d.w.main()
    for _ in range(3):
        d.one_pass()
    assert [n for n, _, _ in d.f.merges] == [1, 2] and len(d.events(QueueLandEvent)) == 1


# ------------------------------------------------ slot leases (R4; p3-r8)


def test_a_slot_another_writer_moved_is_never_overwritten_by_a_rebuild(tmp_path: Path) -> None:
    d = _driver(tmp_path, QueueConfig(ci="push"))
    d.one_pass()  # build both (pending: no checks)
    theirs = _pushed_to_slot(d, 1, {"x.txt": "theirs\n"})
    d.w.push_to(1, {"b.txt": "bravo, edited\n"})  # b1's head moves: it is built again
    d.w.fetch()
    lines = d.executor.execute(plan_queue(d.snapshot()), d.records[-1], d.records)  # the build
    assert any("slot 1 was moved by another writer" in line for line in lines), lines
    assert d.w.remote(slot_ref(SCOPE, 1)) == theirs  # refused, reported
    (lost,) = d.events(QueueSlotLostEvent)
    assert lost.slot == 1 and lost.found == theirs
    d.executor.resume(d.records[-1], d.records)
    assert d.w.remote(slot_ref(SCOPE, 1)) == theirs  # resume does not overwrite it either
    lines = d.one_pass()  # built again, leased on what the queue recorded it holds
    last = [e for e in d.events(QueueBuiltEvent) if e.slot == 1][-1]
    assert d.w.remote(slot_ref(SCOPE, 1)) == last.sha != theirs, lines
    assert len(d.events(QueueSlotLostEvent)) == 1


def test_a_slot_git_cannot_read_hides_nothing_resume_did_for_another(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lines are what makes the driver read the record again: lost, the slot just pushed
    is judged by its build's age."""
    from fr.triage.gitseam import GitError

    d = _driver(tmp_path)
    d.one_pass()  # both slots built and pushed
    checkout, real = d.executor.ports.checkout, d.executor.ports.checkout.remote_sha

    def remote_sha(ref: str) -> str | None:
        if ref == slot_ref(SCOPE, 2):
            raise GitError("timed out")
        return None if ref == slot_ref(SCOPE, 1) else real(ref)

    monkeypatch.setattr(checkout, "remote_sha", remote_sha)
    monkeypatch.setattr(checkout, "push_leased", lambda *a, **kw: None)
    lines = d.executor.resume(d.records[-1], d.records)
    assert ["re-pushed" in line for line in lines] == [True, False], lines
    assert "slot 2 could not be read: timed out" in lines[1]


def test_resume_never_repushes_over_a_slot_another_writer_moved(tmp_path: Path) -> None:
    d = _driver(tmp_path)
    d.kill_on = lambda e: isinstance(e, QueueBuiltEvent)
    with pytest.raises(KilledError):
        d.one_pass()  # slot-1 recorded, never pushed
    d.kill_on = lambda e: False
    theirs = _pushed_to_slot(d, 1, {"x.txt": "theirs\n"})
    lines = d.executor.resume(d.records[-1], d.records)
    assert any("moved by another writer" in line for line in lines), lines
    assert d.w.remote(slot_ref(SCOPE, 1)) == theirs
    assert [e.found for e in d.events(QueueSlotLostEvent)] == [theirs]
    assert d.executor.resume(d.records[-1], d.records) == []  # said once, never retried


def test_after_the_wave_s_last_landing_an_unmerged_pr_is_read_again_and_its_remedy_shown(
    tmp_path: Path,
) -> None:
    """l-errors-r3: "read again on a later pass" holds after the wave's last landing too. The
    queue drained, so no landing waits on the read-back; the gate still reads the landed PRs
    each pass whatever the phase, shows the forge-side remedy as a Need while one is still
    unmerged, and stops reading once all read merged. (The wave does not drain while its
    batch's PR reads open, so the phase stays `open` with nothing to land.)"""
    d = _driver(tmp_path)
    d.f.sticky.add(1)
    lines: list[str] = []
    for _ in range(5):
        lines += d.one_pass()
    assert any("#1 not yet marked merged (read again on a later pass)" in line for line in lines)
    plan = plan_queue(d.snapshot())
    assert not any(a.kind == "queue-land" for a in plan.actions)  # nothing left to land

    gated = d.executor.gate(plan, d.records[-1], d.batches.values())
    needs = [a.detail for a in gated.actions if a.kind == "queue-need"]
    assert any("did not mark #1 merged" in n and "autodetect" in n for n in needs), needs

    d.f.sticky.clear()
    gated = d.executor.gate(plan, d.records[-1], d.batches.values())
    assert not any(a.kind == "queue-need" for a in gated.actions)

    read: list[int] = []
    real = d.f.pr_view
    d.f.pr_view = lambda repo, n: read.append(n) or real(repo, n)  # type: ignore[method-assign]
    d.executor.gate(plan, d.records[-1], d.batches.values())
    assert read == []  # read merged once: never read again


# ------------------------------------- one process per pass decides as one kept alive (R34)

CHECK_PENDING = (
    "error: GH013: Repository rule violations found for refs/heads/main. remote: - Required "
    'status check "ci-ok" is expected. remote: To origin ! [remote rejected] main (push '
    "declined due to repository rule violations)"
)


class _PendingMain(Checkout):
    """The clone, whose landing push the default branch refuses while *pending* is set: a
    required check that has not reported on the pushed commit yet (gh#1905)."""

    pending = False

    def push_leased(self, refspecs: Any, leases: Any, *, atomic: bool) -> None:  # type: ignore[override]
        if self.pending and any(dst == "refs/heads/main" for _sha, dst in refspecs):
            raise PushRefusedError(CHECK_PENDING)
        return super().push_leased(refspecs, leases, atomic=atomic)


_SHA = __import__("re").compile(r"\b[0-9a-f]{12,40}\b")


def _sequence(tmp_path: Path, *, fresh: bool) -> tuple[list[list[str]], list[str]]:
    """One run over four PRs, depth 2: b2 conflicts with b1 at its build, b4 with b3 in a trial
    merge ahead of its build, the landing waits on a check until `check_wait_minutes` holds the
    queue, the operator retries, and the queue lands. Each pass's lines (shas masked) and every
    event kind the records hold."""
    tmp_path.mkdir()
    w = world(tmp_path)
    w.pr(1, {"a.txt": "one\n"})
    w.pr(2, {"a.txt": "two\n"})
    w.pr(3, {"c.txt": "three\n"})
    w.pr(4, {"c.txt": "four\n"})
    w.fetch()
    checkout = _PendingMain(w.clone)
    config = QueueConfig(ci="push", depth=2, check_wait_minutes=2)
    d = Driver(w, forge(w, tmp_path), config=config, fresh=fresh, checkout=checkout)
    d.files = {1: ("a.txt",), 3: ("c.txt",), 4: ("c.txt",)}  # b2's files unread: built, met
    green_from: dict[str, int] = {}
    passes = [0]

    def green(sha: str) -> bool:  # each combination's CI reports two passes after it stands
        green_from.setdefault(sha, passes[0] + 2)
        return passes[0] >= green_from[sha]

    d.green = green
    checkout.pending = True
    out: list[list[str]] = []
    for n in range(14):
        passes[0] = n
        if n == 10:  # the operator fixed the rule and retries the held queue
            checkout.pending = False
            d.record(QueueRetryEvent(kind="queue_retry", at=d.now(), detail="operator"))
        d.clock += timedelta(minutes=1)
        out.append([_SHA.sub("<sha>", line) for line in d.one_pass()])
    return out, [e.kind for r in d.records for e in r.events]


def test_an_executor_built_each_pass_decides_as_one_kept_alive(tmp_path: Path) -> None:
    alive, alive_events = _sequence(tmp_path / "alive", fresh=False)
    fresh, fresh_events = _sequence(tmp_path / "fresh", fresh=True)

    assert fresh == alive
    assert fresh_events == alive_events
    for kind in ("queue_conflict", "queue_trial", "queue_wait", "queue_halt", "queue_land"):
        assert kind in alive_events, (kind, alive)


# ------------------------------------ a driver stopped after any step converges (R34b)


class _Stopping(Checkout):
    """The clone, which stops the driver (`KilledError`) right after a push *stop_after*
    picks, and counts every push to a slot (each one starts the slot's CI)."""

    stop_after: Callable[[list[tuple[str, str]]], bool] = staticmethod(lambda refspecs: False)

    def __init__(self, path: Path) -> None:
        super().__init__(path)
        self.ci_runs: list[str] = []

    def push_leased(self, refspecs: Any, leases: Any, *, atomic: bool) -> None:  # type: ignore[override]
        super().push_leased(refspecs, leases, atomic=atomic)
        self.ci_runs += [sha for sha, dst in refspecs if "/slot-" in dst]
        if self.stop_after(list(refspecs)):
            raise KilledError("stopped after a push")


STEPS = ("slots pushed", "CI read", "landing pushed", "close-out written")


@pytest.mark.parametrize("step", STEPS)
def test_a_driver_stopped_after_any_step_is_followed_by_one_that_reaches_the_same_end(
    tmp_path: Path, step: str
) -> None:
    """gates-and-queue R34b: the driver is stopped right after *step*, a new executor is
    built from the stored records, and the run ends with every PR landed exactly once, none
    lost, `post_merge` run once, and no combination sent to CI (pushed to its slot) twice."""
    w = world(tmp_path)
    w.pr(1, {"b.txt": "bravo\n"})
    w.pr(2, {"c.txt": "charlie\n"})
    w.fetch()
    checkout = _Stopping(w.clone)
    d = Driver(w, forge(w, tmp_path), config=QueueConfig(ci="push"), fresh=True,
               checkout=checkout)  # fmt: skip
    reads: list[str] = []
    stopped = [False]

    def green(sha: str) -> bool:  # each combination's CI is green from its second read on
        reads.append(sha)
        if step == "CI read" and reads.count(sha) == 2 and not stopped[0]:
            stopped[0] = True
            raise KilledError("stopped after the CI read")
        return reads.count(sha) >= 2

    def stop_after(refspecs: list[tuple[str, str]]) -> bool:
        main = any(dst == "refs/heads/main" for _s, dst in refspecs)
        hit = (step == "slots pushed" and not main) or (step == "landing pushed" and main)
        if hit and not stopped[0]:
            stopped[0] = True
            return True
        return False

    real_post_merge = d.post_merge

    def post_merge(keys: tuple[str, ...]) -> str | None:
        said = real_post_merge(keys)
        if step == "close-out written" and not stopped[0]:
            stopped[0] = True
            raise KilledError("stopped after the close-out")
        return said

    d.green = green
    checkout.stop_after = stop_after  # type: ignore[method-assign]
    d.post_merge = post_merge  # type: ignore[method-assign]
    for _ in range(8):
        try:
            d.one_pass()
        except KilledError:
            pass  # the driver died; the next pass is a new one, from the stored state alone
    assert stopped[0], f"the driver was never stopped after {step}"
    landed = [e.batch for land in d.events(QueueLandEvent) for e in land.entries]
    assert sorted(landed) == ["b1", "b2"] and len(landed) == 2  # each once, none lost
    assert [d.f.pr_view(REPO, n)["state"] for n in (1, 2)] == ["MERGED"] * 2
    assert d.w.main() == d.events(QueueLandEvent)[-1].main
    ran = [k for keys in d.post_merges for k in keys]
    assert sorted(ran) == ["b1", "b2"], d.post_merges  # once per landed PR, after its landing
    assert len(checkout.ci_runs) == len(set(checkout.ci_runs)), checkout.ci_runs


# ---------------- under a train release, a red slot's result survives a stop (t8-b2, R34b)

_REL = """import argparse, json, pathlib, subprocess
p = argparse.ArgumentParser()
p.add_argument("--tree"); p.add_argument("--facts")
a = p.parse_args()
prs = [pr["number"] for pr in json.loads(pathlib.Path(a.facts).read_text())["prs"]]
tree = pathlib.Path(a.tree)
version = "1.0.%d" % (len(prs) + 1)
py = tree / "pyproject.toml"
py.write_text(py.read_text().replace('version = "1.0.0"', 'version = "%s"' % version))
git = ["git", "-c", "user.name=bot", "-c", "user.email=bot@example.invalid",
       "-c", "commit.gpgsign=false"]
subprocess.run([*git, "add", "-A"], cwd=tree, check=True)
subprocess.run([*git, "commit", "-q", "-m", "release: v" + version], cwd=tree, check=True)
sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tree, check=True, capture_output=True,
                     text=True).stdout.strip()
print(json.dumps({"schema": 1, "release": "rc", "version": version, "commit": sha,
                  "message": "release: v" + version}))
"""


class _TrainDriver(Driver):
    """`Driver` whose slots carry a release commit (`queue.release: train`)."""

    def ports(self) -> QueuePorts:
        import sys

        from fr.triage.queue_exec import ReleaseRun
        from fr.triage.queue_release import ReleaseInputs

        def inputs(entries: Any) -> ReleaseInputs:
            slot = {e.pr: {"number": e.pr, "labels": [], "headRefName": e.head_ref}
                    for e in entries}  # fmt: skip
            return ReleaseInputs(tags={}, last_final=None, since=None, merged=[], earlier={},
                                 fr_sha=None, slot_prs=slot)  # fmt: skip

        from dataclasses import replace as _replace

        return _replace(
            super().ports(),
            release=ReleaseRun(program=(sys.executable, "scripts/rel.py"), inputs=inputs),
        )

    def snapshot(self) -> QueueSnapshot:
        snap = super().snapshot()
        if not self.records:
            return snap
        red = getattr(self, "red", set())
        slots = {}
        for c in replay(self.records[-1]).combos.values():
            if c.chain and c.chain[-1] in red:
                slots[c.sha] = SlotCheck("failing", ("test",))
            else:
                slots[c.sha] = snap.slots.get(c.sha, SlotCheck("pending"))
        from dataclasses import replace as _replace

        return _replace(snap, slots=slots)


TRAIN_STEPS = ("landing pushed", "eject recorded")


@pytest.mark.parametrize("step", TRAIN_STEPS)
def test_a_train_release_stopped_after_its_land_ejects_its_red_slot_without_retesting_it(
    tmp_path: Path, step: str
) -> None:
    """t8-b2 (R34b): a train of b1, b2, b3 under `queue.release: train`; b3 is red. The driver
    is stopped right after *step*; the next one, from the stored records alone, lands b1 and
    b2 once, ejects b3 once, and sends no combination to CI twice."""
    from fr.triage.model import QueueEjectEvent

    w = world(tmp_path)
    w.move_main({"scripts/rel.py": _REL})
    w.pr(1, {"b.txt": "bravo\n"})
    w.pr(2, {"c.txt": "charlie\n"})
    w.pr(3, {"d.txt": "delta\n"})
    w.fetch()
    checkout = _Stopping(w.clone)
    config = QueueConfig(ci="push", depth=3, release="train", land="push",
                         release_program=("python3", "scripts/rel.py"))  # fmt: skip
    d = _TrainDriver(w, forge(w, tmp_path), config=config, fresh=True, checkout=checkout)
    d.red = {"b3"}  # type: ignore[attr-defined]
    reads: list[str] = []
    stopped = [False]

    def green(sha: str) -> bool:
        reads.append(sha)
        return reads.count(sha) >= 2

    def stop_after(refspecs: list[tuple[str, str]]) -> bool:
        if step == "landing pushed" and any(dst == "refs/heads/main" for _s, dst in refspecs):
            if not stopped[0]:
                stopped[0] = True
                return True
        return False

    d.kill_on = lambda e: (  # type: ignore[method-assign]
        step == "eject recorded" and isinstance(e, QueueEjectEvent) and not stopped[0]
        and not stopped.__setitem__(0, True)
    )  # fmt: skip
    d.green = green
    checkout.stop_after = stop_after  # type: ignore[method-assign]
    for _ in range(10):
        try:
            d.one_pass()
        except KilledError:
            pass
    assert stopped[0], f"the driver was never stopped after {step}"
    landed = [e.batch for land in d.events(QueueLandEvent) for e in land.entries]
    assert sorted(landed) == ["b1", "b2"], landed
    ejects = [e.entry.batch for e in d.events(QueueEjectEvent)]
    assert ejects == ["b3"], ejects
    built_b3 = [e for e in d.events(QueueBuiltEvent) if e.entry.batch == "b3"]
    assert len(built_b3) == 2, [e.sha for e in built_b3]  # its build and R13's one rebuild
    assert len(checkout.ci_runs) == len(set(checkout.ci_runs)), checkout.ci_runs
