# ruff: noqa: F811 - pytest fixtures imported from the sibling test modules
"""A release-only train keeps the looping drive alive until it lands or ends (#2181).

The paced loop runs for real with the real queue executor; the release program, the slot's
CI and the landing push are scripted. Every batch is closed out, so the release is the only
work there is, and the forge answers "unchanged" to every probe.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fr.triage import pacing_state, queue_exec, queue_release_exec, wave_driver_queue
from fr.triage.model import (
    QueueLandEvent,
    QueueReleaseTrainEvent,
    QueueSlotRelease,
    Scope,
    load_judgements,
)
from fr.triage.queue_exec import LandResult
from fr.triage.scope_config import scope_id
from fr.triage.wave_driver_queue import RELEASE_TRIES
from fr.triage.wave_queue import SlotCheck

from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    NOW,
    REPO,
    DriveCheckout,
    World,
    _batch,
    _dispatch_event,
    _sandbox,
    _state,
    checkout_fixture,
    runner_fixture,
    world_fixture,
)
from tests.unit.test_triage_quota_loop import Meter
from tests.unit.test_triage_quota_passes import LOW, Rig, _settled

OWN = "<own scope>"  # the sandboxed host's scope id, which `_closed_out` puts in
MAIN = "origin/main@fetched"  # what the fake clone reads as the default branch's tip
PENDING, GREEN, RED = SlotCheck("pending"), SlotCheck("green"), SlotCheck("failing", ("test",))
ARCHIVED = (
    "      - {kind: closeout, at: 2026-10-02T11:59:00Z, runner: fake, handle: h, "
    "run: r1, archive: chore/archive-p1, archived: 7}\n"
)


class Release:
    """The scripted release: what each build answers (`owed`, None, or an error to raise),
    each CI read of the slot, and each landing's outcome; the last of each repeats."""

    def __init__(self) -> None:
        self.builds: list[Any] = ["owed"]
        self.checks: list[SlotCheck] = [PENDING]
        self.landings: list[str] = ["landed"]
        self.made = 0
        self.tagged = ""
        self.needs: list[str] = []

    @staticmethod
    def _next(script: list[Any]) -> Any:
        return script.pop(0) if len(script) > 1 else script[0]

    def build(self, checkout: Any, base: str, **kw: Any) -> QueueSlotRelease | None:
        answer = self._next(self.builds)
        if isinstance(answer, Exception):
            raise answer
        if answer is None:
            return None
        self.made += 1
        release = QueueSlotRelease(sha=f"{self.made:040x}", kind="final", version="9.6.0")
        kw["record"](QueueReleaseTrainEvent(kind="release_train", at=kw["now"](), base=base,
                                            slot=1, release=release))  # fmt: skip
        return release

    def read(self, client: Any, checkout: Any, repo: str, record: Any, *a: Any, **kw: Any) -> Any:
        from fr.triage.wave_queue import replay

        train = replay(record).release_train
        return ({train.tip: self._next(self.checks)} if train else {}), self.needs, []

    def land(self, checkout: Any, **kw: Any) -> LandResult:
        outcome = self._next(self.landings)
        if outcome != "landed":
            return LandResult(outcome, detail="the check is not reported yet")
        kw["record"](QueueLandEvent(kind="queue_land", at=kw["now"](), main=kw["release"],
                                    entries=[]))  # fmt: skip
        self.tagged = "release 9.6.0 waits for its tag"
        return LandResult("landed", main=kw["release"])


@pytest.fixture
def release(monkeypatch: pytest.MonkeyPatch, checkout: DriveCheckout) -> Release:
    script = Release()
    monkeypatch.setattr(wave_driver_queue, "QueueExecutor", queue_exec.QueueExecutor)
    monkeypatch.setattr(queue_exec.QueueExecutor, "resume", lambda self, *a: [])
    monkeypatch.setattr(queue_exec.QueueExecutor, "_release_changed", lambda self, a, r: "")
    monkeypatch.setattr(wave_driver_queue, "required_names", lambda *a: ("test",))
    monkeypatch.setattr(wave_driver_queue, "read_proven_slots", script.read)
    monkeypatch.setattr(queue_release_exec, "waits_for_tag", lambda c, b: script.tagged)
    monkeypatch.setattr(queue_release_exec, "build_release_train", script.build)
    monkeypatch.setattr(queue_release_exec, "land_release", script.land)
    return script


def _closed_out(tmp_path: Path, world: World, *, queues: str = "") -> None:
    world.config = {"queue": {"ci": "push", "land": "push", "release": "train",
                              "release_program": ["python3", "scripts/rel.py"]}}  # fmt: skip
    world.issues[1] = "closed"
    world.pr(101, "feat/batch-b1", [1], state="MERGED", merged_at=NOW.isoformat())
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1") + ARCHIVED))
    own = scope_id(Scope(kind="repo", target=REPO))
    path = tmp_path / "judgements.yaml"
    path.write_text(
        path.read_text().replace("schema: 3\n", "schema: 17\n", 1) + queues.replace(OWN, own)
    )


def _rig(monkeypatch: Any, world: World, tmp_path: Path, *, passes: int, meter: Any = None) -> Rig:
    """A drive whose first pass reads everything; it is interrupted after *passes*."""
    rig = Rig(monkeypatch, world, meter or Meter())
    _settled(tmp_path, rig)
    (tmp_path / pacing_state.PACING_FILE).unlink()
    rig.stop_after = passes
    return rig


def _events(tmp_path: Path) -> list[str]:
    """The queue events, less the read-back of a landing (`queue_merged`), which is no step."""
    queues = load_judgements(tmp_path / "judgements.yaml").queues
    return [e.kind for q in queues for e in q.events if e.kind != "queue_merged"]


def test_the_drive_builds_waits_for_and_lands_an_owed_release_then_ends(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any
) -> None:
    """#2181 as seen: the pass that built the slot said `pending 0` and the drive ended with
    CI still running. The repo itself never changes, so each pass must read it anyway."""
    _closed_out(tmp_path, world)
    release.checks = [PENDING, PENDING, GREEN]
    rig = _rig(monkeypatch, world, tmp_path, passes=8)
    code, out = rig.drive(tmp_path)
    assert code == 0, out
    assert _events(tmp_path) == ["release_train", "queue_land", "train_end"], out
    # built, two passes in CI, landed; the pass after the landing finds nothing owed
    assert len(rig.naps) == 4, out
    assert release.made == 1


def test_a_drive_that_owes_no_release_ends_at_once(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any
) -> None:
    _closed_out(tmp_path, world)
    release.builds = [None]
    rig = _rig(monkeypatch, world, tmp_path, passes=3)
    code, out = rig.drive(tmp_path)
    assert (code, rig.naps) == (0, []), out
    assert "no release is owed" in out


def test_an_owed_release_that_was_not_built_is_tried_again(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any
) -> None:
    from fr.triage.gitseam import GitError

    _closed_out(tmp_path, world)
    release.builds = [GitError("the remote hung up"), GitError("the remote hung up"), "owed"]
    release.checks = [GREEN]
    rig = _rig(monkeypatch, world, tmp_path, passes=8)
    code, out = rig.drive(tmp_path)
    assert code == 0, out
    assert out.count("not built: the remote hung up") == 2
    assert _events(tmp_path) == ["release_train", "queue_land", "train_end"], out


def test_a_landing_that_waits_keeps_the_drive_until_it_lands(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any
) -> None:
    _closed_out(tmp_path, world)
    release.checks, release.landings = [GREEN], ["wait", "transient", "landed"]
    rig = _rig(monkeypatch, world, tmp_path, passes=8)
    code, out = rig.drive(tmp_path)
    assert code == 0, out
    assert _events(tmp_path)[-2:] == ["queue_land", "train_end"], out


def test_a_release_red_twice_is_blocked_and_the_drive_ends_as_the_operators(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any
) -> None:
    _closed_out(tmp_path, world)
    release.checks = [RED]
    rig = _rig(monkeypatch, world, tmp_path, passes=9)
    code, out = rig.drive(tmp_path)
    assert code == 3, out  # stalled: only the operator can move it
    assert release.made == 2 and "is blocked" in out
    assert _events(tmp_path)[-1] == "release_blocked"


TRAIN = f"queues:\n  - repo: {REPO}\n    scope: {OWN}\n    base: {MAIN}\n    events:\n"
OPEN = (
    f"      - {{kind: release_train, at: '2026-10-02T11:00:00Z', base: {MAIN}, slot: 1, "
    f"release: {{sha: {'a' * 40}, kind: final, version: 9.6.0}}}}\n"
)
ASKED = "      - {kind: release_retry, at: '2026-10-02T11:00:00Z', version: 9.6.0, by: op}\n"


@pytest.mark.parametrize("low", [False, True])
@pytest.mark.parametrize("event", [OPEN, ASKED])
def test_a_restarted_drive_reads_a_repo_whose_release_is_open_or_asked(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any, event: str,
    low: bool,
) -> None:  # fmt: skip
    """The last drive ended with a quiet summary on record and the forge says nothing moved:
    the queue's own record is what makes the pass read the repo, below the floor too."""
    _closed_out(tmp_path, world, queues=TRAIN + event)
    rig = Rig(monkeypatch, world, Meter(LOW) if low else Meter())
    _settled(tmp_path, rig)
    state = pacing_state.load(tmp_path)[0]
    done = {"in_flight": 0, "merged": 1, "pending": 0, "closing": 0}
    pacing_state.save(tmp_path, replace(state, summary=done))
    code, out = rig.drive(tmp_path)
    assert rig.naps, out
    assert "pending 1" in out and "quiet:" not in out


@pytest.mark.parametrize("built", [False, True])
@pytest.mark.parametrize("how", ["collect", "fetch", "held"])
def test_a_repo_whose_queue_could_not_run_still_owes_its_release(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any, how: str,
    built: bool, checkout: DriveCheckout,
) -> None:  # fmt: skip
    """Review d-r1: the second pass cannot read the repo (collect skipped it, or its clone's
    fetch failed) or holds its queue; the release, built or not, lands on a later one."""
    from fr.triage.gitseam import GitError
    from fr.triage.model import Skipped
    from fr.triage.wave_driver import WaveDriver

    _closed_out(tmp_path, world)
    if not built:
        release.builds = [GitError("the remote hung up"), "owed"]
    release.checks = [GREEN]
    rig = _rig(monkeypatch, world, tmp_path, passes=8)

    def second() -> bool:
        return len(rig.collects) == 2

    if how == "collect":
        rig.reshape = lambda facts: facts.model_copy(
            update={"skipped": [Skipped(repo=REPO, reason="502")] if second() else []}
        )
    elif how == "fetch":
        fetch = checkout.fetch

        def failing() -> None:
            if second():
                raise GitError("the remote hung up")
            fetch()

        monkeypatch.setattr(checkout, "fetch", failing)
    else:
        real = WaveDriver._landing_hold
        monkeypatch.setattr(WaveDriver, "_landing_hold", lambda self, facts, repo: (
            "HTTP 502" if second() else real(self, facts, repo)))  # fmt: skip
    code, out = rig.drive(tmp_path)
    assert code == 0, out
    assert _events(tmp_path) == ["release_train", "queue_land", "train_end"], out


def test_a_release_that_is_never_built_ends_the_drive_as_the_operators(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any
) -> None:
    """Review d-r2, d-r4: a refusal, a program that cannot start or a placement that has no
    release answers the same each pass; the drive names it and stops, never polling forever."""
    from fr.triage.batch_merge import MergeStopError

    _closed_out(tmp_path, world)
    release.builds = [MergeStopError("the release program refused: a bad fragment")]
    rig = _rig(monkeypatch, world, tmp_path, passes=20)
    code, out = rig.drive(tmp_path)
    # each pass that ran prints its summary once; a failed one, retried, is no try
    assert (code, out.count("in flight 0, ")) == (3, RELEASE_TRIES), out
    assert "a bad fragment" in out and f"the release of {REPO}" in " ".join(out.split())


@pytest.mark.parametrize("event", ["open", "asked"])
def test_a_release_whose_queue_stays_held_ends_the_drive_as_the_operators(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any, event: str
) -> None:
    """Review d-r6: a hold only the operator can clear."""
    from fr.triage.wave_driver import WaveDriver

    _closed_out(tmp_path, world, queues=TRAIN + (OPEN if event == "open" else ASKED))
    monkeypatch.setattr(WaveDriver, "_landing_hold", lambda self, facts, repo: "git.push: ask")
    rig = _rig(monkeypatch, world, tmp_path, passes=20)
    code, out = rig.drive(tmp_path)
    # each pass that ran prints its summary once; a failed one, retried, is no try
    assert (code, out.count("in flight 0, ")) == (3, RELEASE_TRIES), out


def test_a_release_built_after_failures_starts_its_count_again(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any
) -> None:
    from fr.triage.gitseam import GitError

    _closed_out(tmp_path, world)
    hung = [GitError("the remote hung up")] * (RELEASE_TRIES - 1)
    release.builds = [*hung, "owed", *hung, "owed"]
    release.checks = [RED, GREEN]
    rig = _rig(monkeypatch, world, tmp_path, passes=40)
    code, out = rig.drive(tmp_path)
    assert code == 0 and release.made == 2, out
    assert _events(tmp_path)[-2:] == ["queue_land", "train_end"]


def test_a_hold_on_the_first_pass_does_not_end_the_drive_before_it_asks(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any
) -> None:
    """Review d-r9: the held pass never asked whether a release is owed."""
    from fr.triage.wave_driver import WaveDriver

    _closed_out(tmp_path, world)
    release.checks = [GREEN]
    rig = _rig(monkeypatch, world, tmp_path, passes=8)
    real = WaveDriver._landing_hold
    monkeypatch.setattr(WaveDriver, "_landing_hold", lambda self, facts, repo: (
        "HTTP 502" if len(rig.collects) == 1 else real(self, facts, repo)))  # fmt: skip
    code, out = rig.drive(tmp_path)
    assert code == 0, out
    assert _events(tmp_path) == ["release_train", "queue_land", "train_end"], out


@pytest.mark.parametrize("why", ["paused", "check"])
def test_an_open_train_that_cannot_land_ends_the_drive_as_the_operators(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any, why: str
) -> None:
    """Review d-r7: its landing is paused each pass (a `post_merge` that keeps failing), or a
    required check never reports on it."""
    _closed_out(tmp_path, world, queues=TRAIN + OPEN)
    if why == "paused":
        release.checks = [GREEN]
        monkeypatch.setattr(
            queue_exec.QueueExecutor, "gate",
            lambda self, plan, *a: queue_exec.pause_landings(plan, "post_merge failed"),
        )  # fmt: skip
    else:
        release.needs = ["required check test did not report"]
    rig = _rig(monkeypatch, world, tmp_path, passes=20)
    code, out = rig.drive(tmp_path)
    assert (code, out.count("in flight 0, ")) == (3, RELEASE_TRIES), out
    assert _events(tmp_path) == ["release_train"], out


@pytest.mark.parametrize(("scope", "quiet"), [(OWN, False), ("s-00000000", True)])
def test_only_this_scopes_open_train_keeps_a_pass_from_being_quiet(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any, scope: str,
    quiet: bool,
) -> None:  # fmt: skip
    """Review d-r10, d-r13: a shared state repo holds another host's queue records too."""
    _closed_out(tmp_path, world, queues=(TRAIN + OPEN).replace(OWN, scope))
    rig = Rig(monkeypatch, world, Meter())
    _settled(tmp_path, rig)
    rig.drive(tmp_path)
    assert (rig.collects == []) is quiet
