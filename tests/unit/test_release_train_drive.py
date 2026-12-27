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
from fr.cli import app
from fr.commands import triage_batch_cmd
from fr.triage import (
    pacing_state,
    queue_exec,
    queue_release_exec,
    wave_driver_queue,
    wave_driver_snapshot,
)
from fr.triage.model import (
    QueueLandEvent,
    QueueReleaseTrainEvent,
    QueueSlotRelease,
    Scope,
    load_judgements,
)
from fr.triage.pacing import QUEUE_TRIES
from fr.triage.probe import checks_probes, issues_probe, queue_marks
from fr.triage.queue_exec import LandResult
from fr.triage.scope_config import scope_id
from fr.triage.wave_driver_queue import RELEASE_TRIES
from fr.triage.wave_queue import SlotCheck
from typer.testing import CliRunner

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
from tests.unit.test_triage_quota_passes import LOW, PROBES, Rig, _settled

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


# ---------------- a queue change or a train's result wakes the driver (batch-driver-fixes R12-R15)

BLOCKED = (
    "      - {kind: release_blocked, at: '2026-10-02T11:00:00Z', version: 9.6.0, checks: [test]}\n"
)
RETRY = "      - {kind: release_retry, at: '2026-10-02T11:10:00Z', by: op}\n"
HALTED = (
    "      - {kind: queue_halt, at: '2026-10-02T11:00:00Z', state: held, detail: refused, "
    "land: push, refused: true}\n"
)
ENDED = "      - {kind: train_end, at: '2026-10-02T11:00:00Z', detail: done}\n"
DONE = {"in_flight": 0, "merged": 1, "pending": 0, "closing": 0}


def _rested(tmp_path: Path, rig: Rig) -> None:
    """pacing.json as a drive that had nothing left to do ended a minute ago, with every probe
    and every queue change on disk now read."""
    _settled(tmp_path, rig)
    state = pacing_state.load(tmp_path)[0]
    marks = queue_marks(
        load_judgements(tmp_path / "judgements.yaml"), scope_id(Scope(kind="repo", target=REPO))
    )
    pacing_state.save(tmp_path, replace(state, summary=DONE, queue_marks=marks))


def _queue_verb(tmp_path: Path, *args: str) -> None:
    argv = ["triage", "queue", *args, "--repo", REPO, "--dir", str(tmp_path)]
    result = CliRunner().invoke(app, argv)
    assert result.exit_code == 0, result.output


def _write_add(tmp_path: Path) -> None:
    """What `queue add --pr 7` writes, without the forge it asks who the operator is."""
    path = tmp_path / "judgements.yaml"
    own = scope_id(Scope(kind="repo", target=REPO))
    path.write_text(
        path.read_text()
        + f"queue_requests:\n  - {{kind: queue_add, at: '2026-10-02T11:10:00Z', repo: {REPO}, "
        f"scope: {own}, pr: 7, by: op}}\n"
    )


def test_a_restarted_drive_retries_the_release_the_operator_just_retried(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any
) -> None:
    """super-fr#2194 as reported: the last full pass is under 15 minutes old and nothing on the
    forge moved, and the drive exited 0 with the release unmade."""
    _closed_out(tmp_path, world, queues=TRAIN + BLOCKED)
    rig = Rig(monkeypatch, world, Meter())
    _rested(tmp_path, rig)
    rig.drive(tmp_path)
    assert rig.collects == [], "nothing to do, and nothing changed: quiet"
    _queue_verb(tmp_path, "release", REPO, "--retry", "--yes")
    code, out = rig.drive(tmp_path)
    assert rig.collects == [None], out
    assert _events(tmp_path)[-1] == "release_train" and "pending 1" in out, out
    assert rig.naps, "the drive goes on: it did not end with the release open"


@pytest.mark.parametrize("change", ["retry", "add", "version"])
def test_a_queue_verb_acts_on_the_next_pass(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any, change: str
) -> None:
    release.builds = [None]
    _closed_out(tmp_path, world, queues=TRAIN + (HALTED if change == "retry" else ENDED))
    rig = Rig(monkeypatch, world, Meter())
    _rested(tmp_path, rig)
    rig.drive(tmp_path)
    assert rig.collects == []
    if change == "add":
        _write_add(tmp_path)
    elif change == "retry":
        _queue_verb(tmp_path, "retry", REPO, "--yes")
    else:
        _queue_verb(tmp_path, "release", REPO, "--version", "9.7.0", "--yes")
    _, out = rig.drive(tmp_path)
    assert rig.collects[:1] == [None], out


def test_a_retry_the_program_answers_with_nothing_owed_is_read_once(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any
) -> None:
    release.builds = [None]
    _closed_out(tmp_path, world, queues=TRAIN + BLOCKED + RETRY)
    rig = Rig(monkeypatch, world, Meter())
    _rested(tmp_path, rig)
    state = pacing_state.load(tmp_path)[0]
    pacing_state.save(tmp_path, replace(state, queue_marks={}))  # an older fr's file
    code, out = rig.drive(tmp_path)
    assert (code, rig.collects) == (0, [None]) and "no release is owed" in out, out
    rig.collects.clear()
    _, out = rig.drive(tmp_path)
    assert None not in rig.collects, out
    rig.forge.probe_calls.clear()
    rig.collects.clear()
    _, out = rig.drive(tmp_path)
    assert rig.collects == [] and "quiet:" in out, out
    assert [p for p, _ in rig.forge.probe_calls] == [issues_probe(REPO)], "today's probes"


@pytest.mark.parametrize("how", ["collect", "fetch"])
def test_a_retry_that_cannot_be_read_keeps_the_drive_until_it_is_the_operators(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any, how: str,
    checkout: DriveCheckout,
) -> None:  # fmt: skip
    """R13: the change is spent only by a pass that read the repo."""
    from fr.triage.gitseam import GitError
    from fr.triage.model import Skipped

    _closed_out(tmp_path, world, queues=TRAIN + BLOCKED)
    rig = Rig(monkeypatch, world, Meter())
    _rested(tmp_path, rig)
    before = pacing_state.load(tmp_path)[0].queue_marks
    _queue_verb(tmp_path, "release", REPO, "--retry", "--yes")
    rig.stop_after = 20
    if how == "collect":
        rig.reshape = lambda facts: facts.model_copy(
            update={"skipped": [Skipped(repo=REPO, reason="502")]}
        )
    else:

        def failing() -> None:
            raise GitError("the remote hung up")

        monkeypatch.setattr(checkout, "fetch", failing)
    code, out = rig.drive(tmp_path)
    assert (code, out.count("in flight 0, ")) == (3, RELEASE_TRIES), out
    assert f"the release of {REPO}" in " ".join(out.split())
    assert pacing_state.load(tmp_path)[0].queue_marks == before, "still owed"


@pytest.mark.parametrize("why", ["no clone", "held"])
def test_a_repo_whose_queue_cannot_run_spends_its_change(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any, why: str
) -> None:
    """R13: it was read; the lasting reason would have it read on every pass for ever."""
    from fr.commands import triage_batch_cmd
    from fr.triage.wave_driver import WaveDriver

    _closed_out(tmp_path, world, queues=TRAIN + HALTED)
    if why == "no clone":
        monkeypatch.setattr(triage_batch_cmd, "default_clone", lambda *a, **k: None)
    else:
        monkeypatch.setattr(WaveDriver, "_landing_hold", lambda self, facts, repo: "git.push: ask")
    rig = Rig(monkeypatch, world, Meter())
    _rested(tmp_path, rig)
    rested = pacing_state.load(tmp_path)[0]
    pacing_state.save(tmp_path, replace(rested, queue_marks={}))
    _, out = rig.drive(tmp_path)
    assert rig.collects == [None], out
    assert pacing_state.load(tmp_path)[0].queue_marks == rested.queue_marks


def test_after_a_pass_that_writes_queue_events_one_more_reads_and_the_next_is_quiet(
    tmp_path: Path, world: World, runner: Any, release: Release, monkeypatch: Any
) -> None:
    """The driver's own events move the mark too; that settles after one read."""
    release.checks = [GREEN]
    _closed_out(tmp_path, world, queues=TRAIN + OPEN)
    rig = _rig(monkeypatch, world, tmp_path, passes=1)
    release.builds = [None]

    def one_pass() -> tuple[int, list[str], str]:
        """The reads of the repo, the queue events written, and the output."""
        before = len(load_judgements(tmp_path / "judgements.yaml").queues[0].events)
        rig.collects.clear()
        _, out = rig.drive(tmp_path)
        after = load_judgements(tmp_path / "judgements.yaml").queues[0].events
        return rig.collects.count(None), [e.kind for e in after[before:]], out

    got = [one_pass() for _ in range(5)]
    assert [wrote for _, wrote, _ in got] == [
        ["queue_land", "train_end"],  # it lands the release
        ["queue_merged"],  # the read-back of the landing
        [], [], [],
    ], got  # fmt: skip
    assert [reads for reads, _, _ in got] == [1, 1, 1, 0, 0], got
    assert "quiet:" in got[-1][2]


TIP = "c" * 40
BUILT = (
    f"      - {{kind: queue_built, at: '2026-10-02T11:00:00Z', slot: 1, sha: {TIP}, "
    f"entry: {{batch: b1}}, head: sha-101, patch_id: p, base: {MAIN}, parent: {MAIN}}}\n"
)
PR_TRAIN = (  # built twice: a slot red once is only tested again (R53)
    f"{TRAIN}      - {{kind: train_open, at: '2026-10-02T11:00:00Z', base: {MAIN}, "
    f"members: [{{batch: b1}}]}}\n{BUILT}{BUILT}"
)


def _open_pr_train(tmp_path: Path, world: World, queue: str = PR_TRAIN) -> None:
    """Batch b1 with a green, approved PR, in the open train *queue* holds."""
    world.issues[1] = "open"
    world.pr(101, "feat/batch-b1", [1])
    world.config = {"queue": {"ci": "push", "land": "push"}}
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")))
    path = tmp_path / "judgements.yaml"
    own = scope_id(Scope(kind="repo", target=REPO))
    path.write_text(path.read_text().replace("schema: 3\n", "schema: 17\n", 1)
                    + queue.replace(OWN, own))  # fmt: skip


@pytest.mark.parametrize("low", [False, True])
@pytest.mark.parametrize(
    ("conclusion", "planned"), [("success", "queue-land"), ("failure", "queue-eject")]
)
def test_the_first_pass_after_a_trains_result_lands_it_or_hands_it_back(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: Any, monkeypatch: Any,
    conclusion: str, planned: str, low: bool,
) -> None:  # fmt: skip
    """R14, R15: a slot's CI touches neither the issue list nor the PR's head."""
    _open_pr_train(tmp_path, world)
    checks: list[dict[str, Any]] = [{"name": "test", "status": "in_progress", "conclusion": None}]
    monkeypatch.setattr(world, "commit_checks", lambda repo, sha: checks if sha == TIP else [])
    monkeypatch.setattr(wave_driver_queue, "required_names", lambda *a: ("test",))
    rig = Rig(monkeypatch, world, Meter(LOW) if low else Meter())
    _rested(tmp_path, rig)
    tips = checks_probes(REPO, TIP)
    rig.forge.probe_etags |= dict.fromkeys(tips, "E-ci")
    state = pacing_state.load(tmp_path)[0]
    etags, summary = {REPO: dict(rig.forge.probe_etags)}, {**DONE, "pending": 1}
    pacing_state.save(tmp_path, replace(state, etags=etags, summary=summary))

    _, out = rig.drive(tmp_path)
    assert rig.collects == [] and "quiet:" in out, out
    assert [p for p, _ in rig.forge.probe_calls] == [*PROBES, *tips]

    checks[0] |= {"status": "completed", "conclusion": conclusion}
    rig.forge.probe_etags[tips[0]] = "E-done"
    world.queue_plans.clear()
    _, out = rig.drive(tmp_path)
    assert rig.collects == [None], out
    assert planned in {a.kind for a in world.queue_plans}, (out, world.queue_plans)


AGAIN = [
    "transient", "lease", "wait", "not built", "not pushed", "paused", "not authorized",
    "not authorized, no record", "default branch unread", "rules unread",
    "read-back", "proof unread", "trust rules unread",
    "entry unread", "approval unread", "label unread", "gates unread",
    "cursor unread", "plan unread", "ci none unread",
]  # fmt: skip


def _must_try_again(
    tmp_path: Path, world: World, checkout: DriveCheckout, monkeypatch: Any, why: str
) -> list[str]:
    """Batch b1 in a train whose build, slot push or landing never goes through, for *why*,
    over the real executor. Returns the tries as they are made."""
    from fr.config import protection
    from fr.gh import GhError
    from fr.triage.errors import TriageError
    from fr.triage.gitseam import GitError
    from fr.triage.model import CursorPosition
    from fr.triage.wave_driver import WaveDriver
    from fr.triage.wave_driver_reach import DefaultBranchUnknown
    from fr.triage.wave_queue import QueueAction

    queue = {"not built": PR_TRAIN.replace(BUILT, ""), "not authorized, no record": "",
             "read-back": TRAIN + ENDED, "gates unread": TRAIN + ENDED}  # fmt: skip
    _open_pr_train(tmp_path, world, queue.get(why, PR_TRAIN))
    tries: list[str] = []
    real = queue_exec.QueueExecutor

    def land(*a: Any, **kw: Any) -> LandResult:
        tries.append(why)
        return LandResult(why, detail="try again")  # type: ignore[arg-type]

    def fails(*a: Any, **kw: Any) -> Any:
        tries.append(why)
        raise GitError("the remote hung up")

    def refused(self: Any) -> None:
        tries.append(why)
        raise TriageError("the grant could not be read")

    def ci_unread(checkout: Any) -> bool:
        tries.append(why)
        raise TriageError("could not resolve host")

    def paused(self: Any, plan: Any, record: Any, batches: Any) -> Any:
        tries.append(why)
        return queue_exec.pause_landings(plan, "#100 was not read; read again next pass")

    def unread(self: Any, plan: Any, record: Any, batches: Any) -> Any:
        tries.append(why)
        assert not plan.actions, "nothing else is planned"
        need = QueueAction("queue-need", REPO, "#100 was not read; read again next pass")
        return replace(plan, actions=(need,))

    def no_branch(self: Any, facts: Any, repo: str) -> Any:
        tries.append(why)
        raise DefaultBranchUnknown(repo, "origin/HEAD is unset")

    monkeypatch.setattr(wave_driver_queue, "QueueExecutor", real)
    if why == "not pushed":  # recorded as built, never on the remote: `resume` pushes it
        monkeypatch.setattr(real, "main_now", lambda self: MAIN)
        for name, stub in {"remote_sha": lambda ref: None, "has_commit": lambda sha: True,
                           "push_leased": fails}.items():  # fmt: skip
            monkeypatch.setattr(checkout, name, stub, raising=False)
    else:
        monkeypatch.setattr(real, "resume", lambda self, *a: [])
    gates = {"paused": paused, "read-back": unread}
    monkeypatch.setattr(real, "gate", gates.get(why, lambda self, plan, *a: plan))
    if why == "read-back":
        world.pr(101, "feat/batch-b1", [1], draft=True, labels=[])  # not ready: no work planned
    if why == "rules unread":
        monkeypatch.setattr(protection, "refusal_at", lambda *a: tries.append(why) or "HTTP 502")
    if why == "label unread":
        monkeypatch.setattr(world, "repo_permission", fails)
    if why in ("cursor unread", "plan unread"):
        at = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=True,
                            pre_ops_unread="a read failed (OSError)")  # fmt: skip
        got = (None, "unread") if why == "cursor unread" else (at, "read")
        monkeypatch.setattr(wave_driver_snapshot, "fact_cursors", lambda queue: {
            e.batch.id: (tries.append(why) or e.pr.head_oid, *got) for e in queue
        })  # fmt: skip
    if why == "ci none unread":
        world.config["queue"]["ci"] = "none"
        monkeypatch.setattr(triage_batch_cmd, "ci_none_at", ci_unread)
    if why == "gates unread":  # a gated PR's word on the wave could not be read
        monkeypatch.setattr(wave_driver_snapshot, "gated_reads", lambda *a, **kw: (
            tries.append(why) or {}, {REPO: "HTTP 502"}))  # fmt: skip
        world.pr(101, "feat/batch-b1", [1], labels=["approved-fr", "gate:tester"])
    if why != "approval unread":
        checkout.patch_ids = {"sha-101": "p101"}
    if why == "default branch unread":
        monkeypatch.setattr(WaveDriver, "_base_rules", no_branch)
    monkeypatch.setattr(real, "_trees_unproven", lambda self, a, r: "")
    monkeypatch.setattr(real, "_release_changed", lambda self, a, r: "")
    if why.startswith("not authorized"):
        monkeypatch.setattr(real, "_authorize", refused)
    monkeypatch.setattr(queue_exec, "landings_from", lambda *a: ["b1"])
    monkeypatch.setattr(queue_exec, "land_push", land)
    monkeypatch.setattr(queue_exec, "build", fails)
    monkeypatch.setattr(wave_driver_queue, "required_names", lambda *a: ("test",))
    real_read = wave_driver_queue.read_proven_slots

    def absent(repo: str, sha: str) -> Any:
        raise GhError(f"gh: No commit found for SHA: {sha} (HTTP 422)")

    def read(*a: Any, report: Any, **kw: Any) -> Any:
        if why == "not pushed":  # the forge never saw the slot's commit
            monkeypatch.setattr(world, "commit_checks", absent)
            return real_read(*a, report=report, **kw)
        if why == "proof unread":
            tries.append(why)
            report("merge-ref", "the merge-ref witness could not read what it needs (HTTP 502)")
        if why == "approval unread":  # the fake clone has no patch-id for the approved head
            tries.append(why)
        if why == "entry unread":
            assert kw["pr_of"]("operator#7") is None  # what the witness asks first
        return {TIP: PENDING if "unread" in why else GREEN}, [], []

    def allowed(client: Any, repo: str, default: str, land: str, report: Any, unread: Any) -> bool:
        tries.append(why)
        unread("merge-ref-rules", "main's required checks could not be read (HTTP 502)")
        return False

    def view(repo: str, number: int) -> Any:
        if number == 7:
            tries.append(why)
            raise GhError("HTTP 502")
        return pr_view(repo, number)

    pr_view = world.pr_view
    monkeypatch.setattr(world, "pr_view", view)
    monkeypatch.setattr(wave_driver_queue, "read_proven_slots", read)
    if why == "trust rules unread":
        world.config["queue"]["trust_merge_ref"] = True
        monkeypatch.setattr(wave_driver_queue, "merge_ref_trust_allowed", allowed)
    return tries


@pytest.mark.parametrize("why", AGAIN)
def test_queue_work_that_did_not_go_through_is_tried_again_on_the_next_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: Any, monkeypatch: Any, why: str
) -> None:
    """R14a: no event and no check moves after such a try, so the passes after it were quiet,
    and the next try came with the full pass 15 minutes later."""
    tries = _must_try_again(tmp_path, world, checkout, monkeypatch, why)
    rig = _rig(monkeypatch, world, tmp_path, passes=4)
    rig.forge.probe_etags |= dict.fromkeys(checks_probes(REPO, TIP), "E-same")
    _, out = rig.drive(tmp_path)
    assert tries and rig.collects == [None] * 4, (tries, out)
    assert "quiet:" not in out


@pytest.mark.parametrize("moved", [False, True])
def test_queue_work_that_never_goes_through_ends_in_the_full_passes(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: Any, monkeypatch: Any,
    moved: bool,
) -> None:  # fmt: skip
    """R14a: a build that can never succeed is not made on every pass for ever; a change of the
    queue starts the count again."""
    tries = _must_try_again(tmp_path, world, checkout, monkeypatch, "not built")
    world.pr(7, "fix/x", [])
    rig = _rig(monkeypatch, world, tmp_path, passes=QUEUE_TRIES + 4)
    done = [0]

    def reshape(facts: Any) -> Any:
        done[0] += 1
        if moved and done[0] == QUEUE_TRIES - 1:
            _write_add(tmp_path)
        return facts

    rig.reshape = reshape
    _, out = rig.drive(tmp_path)
    assert len(tries) == (QUEUE_TRIES + 4 if moved else QUEUE_TRIES), out
    assert ("quiet:" in out) is not moved


def test_a_build_refused_for_stall_hours_is_a_need_on_the_page_too(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: Any, monkeypatch: Any
) -> None:
    """Lens l-errors-r4: from the driver's memory, as a held approval's."""
    from datetime import timedelta

    from fr.triage.batch_drive import drive_pass
    from fr.triage.board_reads import read_board
    from fr.triage.views import drive_snapshot
    from fr.triage.wave_driver import WaveDriver

    from tests.unit.triage_driver_helpers import make_driver

    _must_try_again(tmp_path, world, checkout, monkeypatch, "not built")
    driver = make_driver(
        Scope(kind="repo", target=REPO), tmp_path, named=None,
        checkouts={REPO.lower(): checkout.path}, max_inflight=4, yes=True,
        scope_args=["--repo", REPO, "--dir", str(tmp_path)],
    )  # fmt: skip

    def needs(hours: int) -> tuple[list[str], list[str]]:
        """What asks for the operator after a pass *hours* later: the pass, and its page."""
        now = NOW + timedelta(hours=hours)
        monkeypatch.setattr(triage_batch_cmd, "_now", lambda: now)
        driver.run_pass()
        assert driver.last_pass is not None
        facts = world.facts()
        judgements = load_judgements(tmp_path / "judgements.yaml")
        reads = read_board(facts, judgements, lambda repo: world, lambda repo: None,
                           told=driver._told)  # fmt: skip
        snap = drive_snapshot(facts, judgements, max_inflight=4, reads=reads)
        page = drive_pass(replace(snap, now=now))
        return tuple(  # type: ignore[return-value]
            [
                a.detail
                for a in plan.actions
                if a.kind == "blocked" and "has gone through for" in a.detail
            ]
            for plan in (driver.last_pass, page)
        )

    assert needs(0) == ([], []) and needs(3) == ([], [])
    ours, page = needs(5)
    assert len(ours) == 1 and "the remote hung up" in ours[0] and page == ours
    # l-errors-r7: a pass that did not read the repo says nothing of its builds; one whose
    # queue is held tried none, so what was refused before it is no refusal of hours
    with monkeypatch.context() as m:
        m.setattr(WaveDriver, "_unread_repos", lambda *a: {REPO})
        m.setattr(WaveDriver, "_landing_hold", lambda self, facts, repo: "git.push: ask")
        needs(6)
    assert REPO in driver._told.refused_builds
    with monkeypatch.context() as m:
        m.setattr(WaveDriver, "_landing_hold", lambda self, facts, repo: "git.push: ask")
        needs(7)
        assert driver._told.refused_builds == {}
        assert needs(12) == ([], [])
    assert needs(13) == ([], []) and REPO in driver._told.refused_builds
    # l-errors-r11, l-tests-r12: a train that waits on a failed read keeps it, an idle queue not
    for waits in (True, False):
        with monkeypatch.context() as m:
            m.setattr(WaveDriver, "_queue_gate", lambda self, q, facts, waits=waits: replace(
                q, actions=(), unread=frozenset({"b9"}), train_waits=waits))  # fmt: skip
            needs(14)
        assert (REPO in driver._told.refused_builds) is waits
    needs(14)
    assert REPO in driver._told.refused_builds
    monkeypatch.setattr(queue_exec, "build", lambda *a, **kw: [])
    needs(14)
    assert driver._told.refused_builds == {}


def test_a_trial_that_nothing_runs_is_no_work_to_try_again(
    tmp_path: Path, world: World, checkout: DriveCheckout, runner: Any, monkeypatch: Any
) -> None:
    """R14a, R15: the cloud driver has no trial port, so the same trial is planned on every pass
    while a train tests; that must not keep a healthy queue from being quiet."""
    from fr.triage.wave_queue import QueueAction

    _must_try_again(tmp_path, world, checkout, monkeypatch, "wait")
    trial = QueueAction("queue-trial", REPO, "try b2", batch="b2", head="h", base="b")
    monkeypatch.setattr(wave_driver_queue, "read_proven_slots", lambda *a, **kw: (
        {TIP: PENDING}, [], []))  # fmt: skip
    drive_pass = triage_batch_cmd.drive_pass

    def planned(snap: Any) -> Any:
        found = drive_pass(snap)
        queues = tuple(replace(q, actions=(*q.actions, trial)) for q in found.queues)
        return replace(found, queues=queues)

    monkeypatch.setattr(triage_batch_cmd, "drive_pass", planned)
    monkeypatch.setattr(wave_driver_queue, "trial_port", lambda *a, **kw: None)
    rig = _rig(monkeypatch, world, tmp_path, passes=5)
    rig.forge.probe_etags |= dict.fromkeys(checks_probes(REPO, TIP), "E-same")
    _, out = rig.drive(tmp_path)
    assert "quiet:" in out and len(rig.collects) < 3, (rig.collects, out)


def test_a_note_of_the_release_program_is_said_once(
    tmp_path: Path, world: World, checkout: DriveCheckout, capsys: pytest.CaptureFixture[str]
) -> None:
    """2026-12-batch-release-fragment-pin R3 (review p1-r31): every slot of every train asks the
    program, and a PR it left out, or that this fr is too old for it, is one line."""
    from fr.triage.model import QueueBlock

    from tests.unit.triage_driver_helpers import make_driver

    driver = make_driver(
        triage_batch_cmd._scope(REPO, None), tmp_path, named=None,
        checkouts={REPO.lower(): checkout.path}, max_inflight=1, yes=False,
    )  # fmt: skip
    block = QueueBlock.model_validate(
        {"ci": "push", "land": "push", "release": "train", "release_program": ["./rel"]}
    )
    for note in ("left out: #2", "left out: #2", "left out: #3"):
        run = driver._release_run(block, world, REPO)
        assert run is not None
        run.say(note)
    out = " ".join(capsys.readouterr().err.split())
    assert out.count("the release program says: left out: #2") == 1
    assert out.count("the release program says: left out: #3") == 1 and REPO in out
