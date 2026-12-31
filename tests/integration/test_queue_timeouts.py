"""Confirmed CI timeouts in the merge queue, over real git and a fake forge, pass by pass (spec
2026-12-batch-ci-reliability R11-R13, R16, R18).

The forge's checks are the shapes of queue run 52734142137 (`tests/fixtures/ci_timeout/`):
each combination's run answers a scripted outcome per attempt (`timeout` as captured, `green`,
`running`), and `rerun_failed_jobs` starts its next attempt. The snapshot's slots are read by
`read_slots` with `fr.triage.ci_timeout.judge`, as the driver reads them.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from fr.gh import GhError
from fr.triage.ci_timeout import judge
from fr.triage.model import (
    QueueBuiltEvent,
    QueueLandEvent,
    QueueReleaseTrainEvent,
    QueueTimeoutEvent,
    QueueTrainEndEvent,
    QueueWaitEvent,
)
from fr.triage.queue_exec import QueuePorts, pause_landings, read_slots
from fr.triage.queue_trust import Proof
from fr.triage.wave_queue import Combo, QueueConfig, QueueSnapshot, replay

from tests.integration.queue_git import REPO, FakeForge, World, git, identity, world
from tests.integration.test_queue_resume import _REL, Driver, KilledError

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "ci_timeout" / "run-52734142137.json"
GATES = ["ci-ok"]
CAPTURED = json.loads(FIXTURE.read_text())["attempts"][0]


class TimeoutForge(FakeForge):
    """Each combination's `ci.yml` push run, attempt by attempt, from *script*."""

    def __init__(self, w: World, worker: Path) -> None:
        super().__init__(w, worker)
        self.script: list[str] = ["timeout"]
        self.attempt: dict[str, int] = {}
        self.reruns: list[tuple[str, int]] = []
        self.refuse: str | None = None  # what the forge answers to a re-run
        self.unseen = False  # the forge accepts a re-run and never shows it
        self.before_rerun: Callable[[int], None] = lambda run: None

    def run_of(self, sha: str) -> int:
        return int(sha[:7], 16) + 1

    def outcome(self, sha: str) -> str:
        n = self.attempt.setdefault(sha, 1)
        return self.script[min(n, len(self.script)) - 1]

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        n, outcome = self.attempt.setdefault(sha, 1), self.outcome(sha)
        out = []
        for i, c in enumerate(CAPTURED["checks"]):
            c = {**c, "run_id": self.run_of(sha), "run_attempt": n, "check_run_id": n * 1000 + i}
            if outcome == "green" and c["conclusion"] in ("cancelled", "failure"):
                c["conclusion"] = "success"
            elif outcome == "green" and c["name"] in ("split-check", "coverage"):
                c["conclusion"] = "success"
            elif outcome == "running" and c["conclusion"] in ("cancelled", "failure", "skipped"):
                c.update(status="in_progress", conclusion="")
            c["run_status"] = "in_progress" if outcome == "running" else "completed"
            out.append(c)
        return out

    def check_annotations(self, repo: str, check_run_id: int) -> list[dict[str, Any]]:
        captured = CAPTURED["checks"][check_run_id % 1000]["check_run_id"]
        return list(CAPTURED["annotations"].get(str(captured), []))

    def rerun_failed_jobs(self, repo: str, run_id: int) -> None:
        self.before_rerun(run_id)
        sha = next(s for s in self.attempt if self.run_of(s) == run_id)
        self.reruns.append((sha, self.attempt[sha]))
        if self.refuse is not None:
            raise GhError(self.refuse)
        if not self.unseen:
            self.attempt[sha] += 1

    def required_check_names(self, repo: str, base: str) -> list[str]:
        return list(GATES)


class TimeoutDriver(Driver):
    """`Driver` with its slots read as the wave driver reads them."""

    prove: Callable[[Combo], Proof | None] | None = None
    yes = True  # the driver writes what its reads owe only under --yes

    def snapshot(self) -> QueueSnapshot:
        snap = super().snapshot()
        if not self.records:
            return snap
        f = self.f
        assert isinstance(f, TimeoutForge)
        waits: list[QueueWaitEvent] = []
        slots, _, _ = read_slots(
            f, REPO, self.records[-1], GATES, now=self.clock,
            wait_minutes=self.config.check_wait_minutes, prove=self.prove,
            timeout=lambda tip, checks: judge(checks, GATES, partial(f.check_annotations, REPO)),
            waits=waits,
        )  # fmt: skip
        for event in waits if self.yes else ():
            self.record(event)
        return replace(snap, slots=slots)


def _driver(tmp_path: Path, *, fresh: bool = False, prs: int = 1) -> TimeoutDriver:
    w = world(tmp_path)
    for n in range(1, prs + 1):
        w.pr(n, {f"f{n}.txt": f"{n}\n"})
    w.fetch()
    worker = tmp_path / "worker"
    git(tmp_path, "clone", "--quiet", str(w.origin), str(worker))
    identity(worker)
    config = QueueConfig(ci="push", depth=2, check_wait_minutes=30)
    return TimeoutDriver(w, TimeoutForge(w, worker), config=config, fresh=fresh)


def _passes(d: TimeoutDriver, n: int, minutes: int = 1) -> list[list[str]]:
    out = []
    for _ in range(n):
        d.clock += timedelta(minutes=minutes)
        out.append(d.one_pass())
    return out


def _timeouts(d: Driver) -> list[QueueTimeoutEvent]:
    """The retries and holds recorded (each retry's ask is `_asks`)."""
    return [e for e in d.events(QueueTimeoutEvent) if not e.asked]


def _asks(d: Driver) -> list[QueueTimeoutEvent]:
    return [e for e in d.events(QueueTimeoutEvent) if e.asked]


def test_the_retry_is_recorded_before_the_forge_is_asked(tmp_path: Path) -> None:
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    seen: list[int] = []
    f.before_rerun = lambda run: seen.append(len(_timeouts(d)))
    _passes(d, 3)
    assert [a for _, a in f.reruns] == [1, 2]
    assert seen == [1, 2]  # each retry's event stood when the forge was asked for it


def test_a_driver_stopped_between_the_two_asks_again_without_a_second_event(
    tmp_path: Path,
) -> None:
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    d.kill_on = lambda e: isinstance(e, QueueTimeoutEvent) and not e.asked
    _passes(d, 1)  # builds
    with pytest.raises(KilledError):
        _passes(d, 1)
    assert len(_timeouts(d)) == 1 and f.reruns == [] and _asks(d) == []
    d.kill_on = lambda e: False
    lines = _passes(d, 1)[0]
    assert len(_timeouts(d)) == 1 and len(f.reruns) == 1 and len(_asks(d)) == 1
    assert any("queue-timeout-retry" in ln and "asking for it now" in ln and ln.endswith("re-ran")
               for ln in lines), lines  # fmt: skip


def test_a_driver_stopped_longer_than_the_wait_asks_before_it_can_hold(tmp_path: Path) -> None:
    """p3-r2: stopped between the record and the request, the driver stays down past
    `check_wait_minutes` (30 here). The next pass asks; the wait runs from that request, and
    only a re-run that then does not show is held, as never started."""
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    d.kill_on = lambda e: isinstance(e, QueueTimeoutEvent) and not e.asked
    _passes(d, 1)
    with pytest.raises(KilledError):
        _passes(d, 1)
    d.kill_on = lambda e: False
    f.unseen = True  # the forge takes the request and never shows the re-run
    _passes(d, 1, minutes=45)
    assert len(f.reruns) == 1 and len(_asks(d)) == 1
    assert [e.held for e in _timeouts(d)] == [False]
    _passes(d, 2, minutes=10)  # 20 min since the request: asked again, not held
    assert [e.held for e in _timeouts(d)] == [False] and len(f.reruns) == 3
    _passes(d, 1, minutes=10)
    hold = _timeouts(d)[-1]
    assert (hold.held, hold.cause, hold.refused) == (True, "unstarted", "")


def test_a_crash_after_the_request_repeats_it_and_never_skips_it(tmp_path: Path) -> None:
    """p3-r2: stopped after the forge was asked and before its answer was recorded, the next
    pass asks again: the forge answers `already running`, which counts as started."""
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    d.kill_on = lambda e: isinstance(e, QueueTimeoutEvent) and e.asked
    _passes(d, 1)
    with pytest.raises(KilledError):
        _passes(d, 1)
    assert len(f.reruns) == 1
    d.records[-1] = d.records[-1].model_copy(update={"events": d.records[-1].events[:-1]})
    f.attempt = dict.fromkeys(f.attempt, 1)  # the re-run is still to show
    f.refuse, d.kill_on = "HTTP 403: This workflow is already running", lambda e: False
    lines = _passes(d, 1, minutes=45)[0]
    assert len(f.reruns) == 2 and len(_asks(d)) == 1 and _asks(d)[0].refused == ""
    assert any(ln.endswith("re-ran") for ln in lines), lines


def test_already_running_counts_as_started(tmp_path: Path) -> None:
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    f.refuse = "HTTP 403: This workflow is already running"
    lines = [ln for p in _passes(d, 2) for ln in p]
    assert any("queue-timeout-retry" in ln and ln.endswith("re-ran") for ln in lines), lines


@pytest.mark.parametrize("how", ["refused", "unseen"])
def test_a_refused_or_unseen_rerun_becomes_a_hold_after_the_wait(tmp_path: Path, how: str) -> None:
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    if how == "refused":
        f.refuse = "HTTP 403: Resource not accessible by integration"
    else:
        f.unseen = True
    base = d.w.main()
    _passes(d, 4, minutes=5)
    assert [e.held for e in _timeouts(d)] == [False]  # asked again, never counted again
    _passes(d, 4, minutes=10)
    assert [e.held for e in _timeouts(d)] == [False, True]
    assert d.w.main() == base and not d.events(QueueLandEvent)
    assert not [e for r in d.records for e in r.events if e.kind == "queue_eject"]
    hold = _timeouts(d)[-1]
    assert hold.cause == "unstarted"  # p3-r5: the hold says why
    if how == "refused":
        assert "Resource not accessible by integration" in hold.refused


class ReleaseDriver(TimeoutDriver):
    """`TimeoutDriver` under `queue.release: train`: with no PR ready, a release-only train."""

    def ports(self) -> QueuePorts:
        from fr.triage.queue_exec import ReleaseRun
        from fr.triage.queue_release import ReleaseInputs

        def inputs(entries: Any) -> ReleaseInputs:
            return ReleaseInputs(tags={}, last_final=None, since=None, merged=[], fr_sha=None,
                                 slot_prs={})  # fmt: skip

        run = ReleaseRun(program=(sys.executable, "scripts/rel.py"), inputs=inputs)
        return replace(super().ports(), release=run)


def _release_driver(tmp_path: Path, *, paused: bool = False) -> ReleaseDriver:
    w = world(tmp_path)
    w.move_main({"scripts/rel.py": _REL})
    w.fetch()
    worker = tmp_path / "worker"
    git(tmp_path, "clone", "--quiet", str(w.origin), str(worker))
    identity(worker)
    config = QueueConfig(ci="push", depth=2, check_wait_minutes=30, release="train",
                         release_program=("python3", "scripts/rel.py"))  # fmt: skip
    d = ReleaseDriver(w, TimeoutForge(w, worker), config=config)
    if paused:  # an earlier landing's post_merge keeps failing: landings and train ends wait
        d.executor.gate = lambda plan, record, batches: pause_landings(  # type: ignore[method-assign]
            plan, "post_merge failed"
        )
    return d


def test_a_release_only_train_is_retried_held_and_ended_by_the_executor(tmp_path: Path) -> None:
    d = _release_driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    f.script = ["timeout"]
    base = d.w.main()
    _passes(d, 4)
    assert [(e.version, e.held, e.cause) for e in _timeouts(d)] == [
        ("1.0.1", False, None), ("1.0.1", False, None), ("1.0.1", True, "spent")]  # fmt: skip
    ends = d.events(QueueTrainEndEvent)
    assert len(ends) == 1 and ends[0].release_fault == ""
    _passes(d, 3)  # R19: no release-only train forms again on the same main
    assert len(d.events(QueueReleaseTrainEvent)) == 1 and d.w.main() == base
    assert replay(d.records[-1]).faults == 0


def test_a_paused_release_only_train_records_its_hold_once(tmp_path: Path) -> None:
    """p3-r3: while landings are paused the train's end waits, and the hold is not recorded
    again on every pass; once the pause lifts, the train ends."""
    d = _release_driver(tmp_path, paused=True)
    f = d.f
    assert isinstance(f, TimeoutForge)
    f.script = ["timeout"]
    _passes(d, 7)
    assert [e.held for e in _timeouts(d)] == [False, False, True]
    assert d.events(QueueTrainEndEvent) == []
    del d.executor.gate  # the pause lifts
    _passes(d, 1)
    assert len(d.events(QueueTrainEndEvent)) == 1
    assert [e.held for e in _timeouts(d)] == [False, False, True]


_SHA = re.compile(r"\b[0-9a-f]{12,40}\b")
_RUN = re.compile(r"\brun \d+")


def test_an_unread_annotation_waits_with_nothing_retried_held_or_landed(tmp_path: Path) -> None:
    """R17: the candidate waits while its evidence cannot be read; the planner's Need comes
    after `check_wait_minutes` (`test_queue_timeouts_plan`)."""
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)

    def broken(repo: str, check_run_id: int) -> list[dict[str, Any]]:
        raise GhError("HTTP 502: Bad Gateway")

    f.check_annotations = broken  # type: ignore[method-assign]
    base = d.w.main()
    _passes(d, 4)
    slots = d.snapshot().slots
    (check,) = slots.values()
    assert check.verdict == "pending" and check.timeout is not None
    assert check.timeout.kind == "unread" and "HTTP 502" in check.timeout.why
    assert (f.reruns, _timeouts(d), d.w.main()) == ([], [], base)


def _broken(f: TimeoutForge, broken: list[bool]) -> None:
    """*f*'s annotation reads fail while `broken[0]` holds."""
    read = f.check_annotations

    def notes(repo: str, check_run_id: int) -> list[dict[str, Any]]:
        if broken[0]:
            raise GhError("HTTP 502: Bad Gateway")
        return read(repo, check_run_id)

    f.check_annotations = notes  # type: ignore[method-assign]


def _needs(d: TimeoutDriver) -> list[str]:
    return [a.detail for a in d.last_plan.actions if a.kind == "queue-need"]


def test_a_new_process_per_pass_asks_once_the_unread_spell_lasted(tmp_path: Path) -> None:
    """R17 on a driver that runs one process per pass (the cloud driver's `drive pass`): when
    the evidence first could not be read is the record's, so the Need comes after
    `check_wait_minutes` (30 here); one failed read alone asks nobody."""
    d = _driver(tmp_path, fresh=True)
    f = d.f
    assert isinstance(f, TimeoutForge)
    _broken(f, [True])
    _passes(d, 2, minutes=10)  # built; the first failed read
    assert _needs(d) == []
    unread = [e for e in d.events(QueueWaitEvent) if e.sha.startswith("timeout-unread:")]
    assert len(unread) == 1
    _passes(d, 2, minutes=10)  # 20 min of failed reads: still nobody
    assert _needs(d) == [] and len(d.events(QueueWaitEvent)) == 1
    _passes(d, 1, minutes=10)  # 30 min
    (need,) = _needs(d)
    assert "could not be read for 30 min" in need and "HTTP 502" in need


def test_a_later_unread_spell_starts_its_own_clock(tmp_path: Path) -> None:
    d = _driver(tmp_path, fresh=True)
    f = d.f
    assert isinstance(f, TimeoutForge)
    broken = [True]
    _broken(f, broken)
    _passes(d, 5, minutes=10)  # built, then 30 min unread: a Need
    assert _needs(d)
    broken[0] = False
    _passes(d, 1, minutes=10)  # read: a timeout, retried; the spell ends
    shas = [e.sha.split(":")[0] for e in d.events(QueueWaitEvent)]
    assert shas == ["timeout-unread", "timeout-read"]
    assert [e.held for e in _timeouts(d)] == [False]
    broken[0] = True
    _passes(d, 2, minutes=10)  # its second attempt timed out, unread again: 10 min, no Need
    assert _needs(d) == []
    _passes(d, 2, minutes=10)  # 30 min of the new spell
    assert _needs(d)


def test_without_yes_no_unread_clock_is_written(tmp_path: Path) -> None:
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    _passes(d, 1)  # built (the executor's writes are no subject here)
    d.yes = False
    _broken(f, [True])
    _passes(d, 3, minutes=10)
    assert d.events(QueueWaitEvent) == []


def _proving(d: TimeoutDriver) -> list[str]:
    """A merge-ref proof of every slot's tree, from its PR's own CI: the shas it was asked."""
    proofs: list[str] = []

    def prove(combo: Combo) -> Proof | None:
        proofs.append(combo.sha)
        return Proof(source="m" * 40, tree="t" * 40, since=d.clock, checks=("ci-ok",))

    d.prove = prove
    return proofs


def test_an_unread_timeout_lands_nothing_by_the_merge_ref_proof(tmp_path: Path) -> None:
    """R17 wins over the proof: while the evidence is unread, no proof is asked for and the
    slot lands nothing, however long it waits."""
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    _broken(f, [True])
    proofs = _proving(d)
    base = d.w.main()
    _passes(d, 6, minutes=10)
    assert proofs == [] and d.w.main() == base and not d.events(QueueLandEvent)


def test_a_confirmed_timeout_lands_by_the_merge_ref_proof_as_today(tmp_path: Path) -> None:
    """R18: the merge-ref proof of the same tree is one of today's proofs, and a confirmed
    timeout keeps it: the slot lands on it, with no retry asked for."""
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    proofs = _proving(d)
    _passes(d, 2)
    (land,) = d.events(QueueLandEvent)
    assert proofs and land.main == d.w.main()
    assert f.reruns == [] and _timeouts(d) == []


def _sequence(tmp_path: Path, *, fresh: bool) -> tuple[list[list[str]], list[str]]:
    tmp_path.mkdir()
    d = _driver(tmp_path, fresh=fresh, prs=2)
    f = d.f
    assert isinstance(f, TimeoutForge)
    f.script = ["timeout", "timeout", "timeout"]
    out = _passes(d, 8)
    mask = lambda ln: _RUN.sub("run <n>", _SHA.sub("<sha>", ln))  # noqa: E731
    return [[mask(ln) for ln in p] for p in out], [e.kind for r in d.records for e in r.events]


def test_an_executor_built_each_pass_writes_the_same_events_as_one_kept_alive(
    tmp_path: Path,
) -> None:
    alive, alive_events = _sequence(tmp_path / "alive", fresh=False)
    fresh, fresh_events = _sequence(tmp_path / "fresh", fresh=True)
    assert fresh_events == alive_events
    assert fresh == alive
    assert alive_events.count("queue_timeout") >= 3, alive


def test_a_green_third_attempt_lands_the_same_commit(tmp_path: Path) -> None:
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    f.script = ["timeout", "timeout", "green"]
    _passes(d, 6)
    (built,) = d.events(QueueBuiltEvent)
    (land,) = d.events(QueueLandEvent)
    assert land.main == built.sha == d.w.main()  # the commit CI tested three times
    assert [(e.runs[0].attempt, e.held) for e in _timeouts(d)] == [(1, False), (2, False)]


def test_a_timeout_alone_never_lands(tmp_path: Path) -> None:
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    f.script = ["timeout"]
    base = d.w.main()
    for lines in _passes(d, 8):
        assert d.w.main() == base, lines
    assert [e.held for e in _timeouts(d)] == [False, False, True]
    assert len(d.events(QueueBuiltEvent)) == 1  # never rebuilt


def test_the_merge_ref_proof_still_lands_a_retried_candidate(tmp_path: Path) -> None:
    """R18: a candidate whose retry is running is pending, and the merge-ref proof of the same
    tree lands it, as it may any pending slot today."""
    d = _driver(tmp_path)
    f = d.f
    assert isinstance(f, TimeoutForge)
    f.script = ["timeout", "running"]
    _passes(d, 2)  # built; timed out: the retry is recorded and asked
    assert [e.runs[0].attempt for e in _timeouts(d)] == [1] and not d.events(QueueLandEvent)
    proofs = _proving(d)
    _passes(d, 2)
    (land,) = d.events(QueueLandEvent)
    assert proofs and land.main == d.w.main()
