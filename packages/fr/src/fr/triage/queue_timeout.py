"""A confirmed CI timeout in the merge queue: its retries, its hold and what they say (spec
2026-12-batch-ci-reliability R11-R19, super-fr#2354).

A slot whose CI is a confirmed timeout (`fr.triage.ci_timeout`) is re-run on the same commit,
its failed jobs only, at most `RETRIES` times per pull-request head (per version and base for a
release-only train). Each retry is a `queue_timeout` event written before the forge is asked;
the count survives a restart, a rebuild and a move of `main`. When the retries are spent, or a
recorded retry never shows within `queue.check_wait_minutes`, the entry (or the release) is set
aside as an *infrastructure hold*: no rebuild, no hand-back, no release fault. The operator's
`fr triage queue retry` lifts every hold and count; a new head lifts its own.

`TimeoutFold` is what `fr.triage.wave_queue.replay` folds the events into; the planner's
pieces below read it and a slot's `SlotCheck.timeout`. `act` is the executor's. Pure but for
`act`, which writes through the queue writer and asks the forge.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal

from fr.ci_request import _FORGE_FAILURES
from fr.ghclient import UnsupportedForgeOperation
from fr.reason_text import safe_reason
from fr.triage.model import QueueTimeoutEvent, QueueTimeoutRun

if TYPE_CHECKING:  # `fr.triage.wave_queue` imports this module: read at run time lazily
    from fr.triage.ci_timeout import Timeout
    from fr.triage.model import QueueRecord
    from fr.triage.wave_queue import Combo, QueueAction, QueueSnapshot, Replay, SlotCheck

RETRIES = 2
"""Re-runs of a timed-out candidate per pull-request head: three runs in all (R11)."""

Attempt = tuple[int, int]
"""A run and its attempt: what one retry is counted by (R12)."""

_ALREADY_RUNNING = "already running"
"""What the forge says to a re-run of a run that is re-running: it counts as started."""

_REFUSED: tuple[type[Exception], ...] = (*_FORGE_FAILURES, UnsupportedForgeOperation, OSError)
"""What asking the forge for a re-run can fail with."""


@dataclass(frozen=True)
class Hold:
    """An infrastructure hold: its event, and how many runs it counts (the retries recorded
    for its head, and the held run)."""

    event: QueueTimeoutEvent
    attempts: int


@dataclass(frozen=True)
class Timeouts:
    """What the record says of timeouts: per (entry key, head) and per (version, base) each
    retried run and attempt with when it was first recorded, and the holds (an entry's by its
    key, at the head its event names; a release's by version and base)."""

    retries: Mapping[tuple[str, str], Mapping[Attempt, datetime]] = field(default_factory=dict)
    held: Mapping[str, Hold] = field(default_factory=dict)
    releases: Mapping[tuple[str, str], Mapping[Attempt, datetime]] = field(default_factory=dict)
    held_releases: Mapping[tuple[str, str], Hold] = field(default_factory=dict)


class TimeoutFold:
    """`replay`'s fold of `queue_timeout` and `queue_retry` (R11, R12, R15, R19)."""

    def __init__(self) -> None:
        self.retries: dict[tuple[str, str], dict[Attempt, datetime]] = {}
        self.held: dict[str, Hold] = {}
        self.releases: dict[tuple[str, str], dict[Attempt, datetime]] = {}
        self.held_releases: dict[tuple[str, str], Hold] = {}

    def timeout(self, event: QueueTimeoutEvent, key: str | None) -> None:
        """One `queue_timeout`: *key* is its entry's (None for a release)."""
        if key is not None:
            mine = self.retries.setdefault((key, event.head or ""), {})
        else:
            where = (event.version or "", event.base or "")
            mine = self.releases.setdefault(where, {})
        runs = {(r.run, r.attempt) for r in event.runs}
        if not event.held:
            for run in sorted(runs):
                mine.setdefault(run, event.at)
        elif key is not None:
            self.held[key] = Hold(event, len(mine.keys() | runs))
        else:
            self.held_releases[where] = Hold(event, len(mine.keys() | runs))

    def built(self, key: str, head: str) -> None:
        """*key* built at *head*: a hold at another head no longer stands."""
        hold = self.held.get(key)
        if hold is not None and hold.event.head != head:
            del self.held[key]

    def retry(self) -> None:
        """The operator's `queue_retry`: every count and hold is lifted (R15)."""
        self.retries, self.held, self.releases, self.held_releases = {}, {}, {}, {}

    def done(self) -> Timeouts:
        return Timeouts(self.retries, self.held, self.releases, self.held_releases)


# ------------------------------------------------------------------ planning


def _counted(rep: Replay, combo: Combo) -> Mapping[Attempt, datetime]:
    if not combo.chain:  # a release-only train: per version and base (R19)
        version = combo.released.version if combo.released else ""
        return rep.timeouts.releases.get((version, combo.base), {})
    return rep.timeouts.retries.get((combo.chain[-1], combo.heads[-1]), {})


def step(rep: Replay, combo: Combo, t: Timeout, qs: QueueSnapshot) -> Literal["ask", "retry",
                                                                               "hold"]:  # fmt: skip
    """What a timed-out *combo* gets (spec §C): its runs recorded already, asked again until
    `check_wait_minutes` after the first record, then held; else a retry while fewer than
    `RETRIES` are counted for its head; else the hold."""
    counted = _counted(rep, combo)
    asked = [counted.get(a) for a in t.attempts]
    if asked and all(at is not None for at in asked):
        first = min(at for at in asked if at is not None)
        waited = qs.now - first >= timedelta(minutes=qs.config.check_wait_minutes)
        return "hold" if waited else "ask"
    return "retry" if len(counted) < RETRIES else "hold"


def _jobs(t: Timeout) -> str:
    return safe_reason(", ".join(t.jobs), 300)


def _runs(t: Timeout) -> str:
    return ", ".join(f"run {r.run} attempt {r.attempt}" for r in t.runs)


def retry_action(qs: QueueSnapshot, rep: Replay, combo: Combo, t: Timeout) -> QueueAction:
    """The re-run of *combo*'s failed jobs on the same commit (R11): `retry` records it first,
    `ask` asks again for one recorded (R12)."""
    from fr.triage.wave_queue import QueueAction

    how = step(rep, combo, t, qs)
    n = len(_counted(rep, combo)) + (how == "retry")
    said = "asked again, not shown yet" if how == "ask" else f"retry {n} of {RETRIES}"
    return QueueAction(
        "queue-timeout-retry", qs.repo,
        f"re-run the failed jobs of {_runs(t)} at {combo.tip[:12]}: {_jobs(t)} exceeded the "
        f"job time limit ({said})", entries=combo.chain[-1:], sha=combo.tip,
        head=combo.heads[-1] if combo.heads else "", base=combo.base,
        version=combo.released.version if combo.released and not combo.chain else "",
        runs=tuple(r.run for r in t.runs), reason=how, timeout=t)  # fmt: skip


def hold_action(qs: QueueSnapshot, rep: Replay, combo: Combo, t: Timeout) -> QueueAction:
    """The infrastructure hold of *combo*'s entry, or of its release (R13, R19)."""
    attempts = len(_counted(rep, combo).keys() | set(t.attempts))
    what = combo.chain[-1] if combo.chain else (
        f"release {combo.released.version if combo.released else ''}")  # fmt: skip
    return replace(
        retry_action(qs, rep, combo, t), kind="queue-timeout-hold", reason="hold",
        attempts=attempts, detail=f"hold {what}: {_runs(t)} at {combo.tip[:12]} timed out "
        f"({_jobs(t)}) in {attempts} attempt{'s' if attempts != 1 else ''}",
    )  # fmt: skip


def timeout_asks(
    qs: QueueSnapshot, rep: Replay, slots: Sequence[tuple[Combo, SlotCheck]]
) -> list[QueueAction]:
    """The front-most timed-out slot's retry or ask (spec §C 1-3): front first, past green and
    pending slots; a real failure ahead keeps today's recovery, and a slot behind the first
    timed-out one waits, since its combination holds the same entries. A spent one is held by
    the decision of the train (`hold_action`), once every slot ahead is green."""
    for combo, check in slots:
        if check.verdict != "failing":
            continue
        t = check.timeout
        if t is None or t.kind != "timed-out" or step(rep, combo, t, qs) == "hold":
            return []
        return [retry_action(qs, rep, combo, t)]
    return []


def timed_out(check: SlotCheck) -> Timeout | None:
    """*check*'s confirmed timeout, None for any other verdict."""
    t = check.timeout
    return t if check.verdict == "failing" and t is not None and t.kind == "timed-out" else None


def unread_need(qs: QueueSnapshot, sha: str, check: SlotCheck) -> list[QueueAction]:
    """R17: a slot whose timeout evidence could not be read waits; after `check_wait_minutes`
    of failed reads it is one Need."""
    from fr.triage.wave_queue import QueueAction

    t = check.timeout
    if check.verdict != "pending" or t is None or t.kind != "unread" or t.since is None:
        return []
    wait = qs.config.check_wait_minutes
    if qs.now - t.since < timedelta(minutes=wait):
        return []
    return [QueueAction(
        "queue-need", qs.repo, f"{qs.repo}: whether combination {sha[:12]} timed out could not "
        f"be read for {wait} min ({t.why}); it waits: nothing is retried, held, handed back or "
        "landed on it until the forge answers", sha=sha)]  # fmt: skip


HOLD_STATE = "infrastructure hold"
"""The queue state (`fr.triage.wave_queue.STATE_KINDS`) of an entry set aside here."""


def hold_text(runs: Sequence[tuple[int, Sequence[str]]], attempts: int, retry: str) -> str:
    """The state of what is on an infrastructure hold (R14): the runs, the jobs, the attempts
    and the next action; *retry* is the command that lifts it. The job names are the forge's,
    cleaned."""
    named = ", ".join(f"run {run}" for run, _ in runs)
    jobs = safe_reason(", ".join(j for _, js in runs for j in js), 300)
    many = "s" if attempts != 1 else ""
    return (f"{HOLD_STATE}: {named} timed out ({jobs}) in {attempts} attempt{many}; next: read "
            f"those jobs' logs, then `{retry} --yes`, or push a new head")  # fmt: skip


def hold_state(hold: Hold, retry: str) -> str:
    """*hold*'s state (`hold_text`), from its event."""
    return hold_text([(r.run, r.jobs) for r in hold.event.runs], hold.attempts, retry)


def action_state(action: QueueAction, retry: str) -> str:
    """The state a `queue-timeout-hold` *action* leaves its entry in, this pass."""
    t = action.timeout
    runs = [(r.run, r.jobs) for r in t.runs] if t is not None else []
    return hold_text(runs, action.attempts, retry)


def release_hold_line(rep: Replay, base: str, retry: str) -> str:
    """The release held on *base* (R19), as the queue line shows it; "" for none."""
    for (version, on), hold in sorted(rep.timeouts.held_releases.items()):
        if on == base:
            return f"release {version} {hold_state(hold, retry)}"
    return ""


def hold_reason(rep: Replay, key: str, head: str) -> str | None:
    """Why *key* is out of the queue at *head* when it is on a hold there (a readiness
    verdict's `not-queued` reason), else None."""
    hold = rep.timeouts.held.get(key)
    if hold is None or hold.event.head != head:
        return None
    return (
        f"set aside at {head[:12]}: its CI timed out in {hold.attempts} attempts; it "
        "re-enters after `fr triage queue retry` or once its head moves"
    )


_HANGS = ("A change that makes tests hang looks the same: read the named jobs' logs before "
          "retrying.")  # fmt: skip


def hold_needs(qs: QueueSnapshot, rep: Replay, retry: str) -> list[QueueAction]:
    """One Need per standing hold (R13, R14), from the record alone: an entry's while its PR is
    open at the held head, a release's while `main` is the base it was held on."""
    from fr.triage.wave_queue import QueueAction

    out: list[QueueAction] = []
    for key, hold in sorted(rep.timeouts.held.items()):
        pr = qs.live.get(key)
        if pr is None or pr.state != "OPEN" or pr.head != hold.event.head:
            continue
        out.append(QueueAction(
            "queue-need", qs.repo, f"{key} (PR #{pr.number}) is set aside in {qs.repo}'s merge "
            f"queue at {pr.head[:12]}: {hold_state(hold, retry)}. {_HANGS} It keeps its "
            "approval; the others go on without it", entries=(key,)))  # fmt: skip
    for (version, base), hold in sorted(rep.timeouts.held_releases.items()):
        if base != (qs.base or rep.base):
            continue
        out.append(QueueAction(
            "queue-need", qs.repo, f"{qs.repo}'s release {version} is set aside on "
            f"{base[:12]}: {hold_state(hold, retry)}. {_HANGS} No release-only train forms "
            "on this main until then; PR trains go on", version=version))  # fmt: skip
    return out


def release_on_hold(rep: Replay) -> bool:
    """R19: a release-only train is held on the base the queue stands on."""
    return any(base == rep.base for _, base in rep.timeouts.held_releases)


# ------------------------------------------------------------------ executing


def event_of(action: QueueAction, record: QueueRecord | None, at: datetime) -> QueueTimeoutEvent:
    """The `queue_timeout` a timeout *action* records."""
    from fr.triage.queue_exec import ref_of

    t = action.timeout
    assert t is not None
    entry = ref_of(action.entries[0], record) if action.entries else None
    return QueueTimeoutEvent(
        kind="queue_timeout", at=at, sha=action.sha, entry=entry,
        head=action.head if entry is not None else None,
        base=None if entry is not None else action.base,
        version=None if entry is not None else action.version,
        runs=[QueueTimeoutRun(run=r.run, attempt=r.attempt, jobs=list(r.jobs)) for r in t.runs],
        held=action.kind == "queue-timeout-hold",
    )  # fmt: skip


def act(ports: Any, action: QueueAction, record: QueueRecord | None) -> tuple[str, bool]:
    """Run a timeout *action* (R11-R13): a hold is recorded; a `retry` is recorded before the
    forge is asked, an `ask` only asked. Returns what it came to, and whether it moved
    anything: a refused ask is recorded already and held after the wait, so it is said only."""
    if action.kind == "queue-timeout-hold":
        ports.record(event_of(action, record, ports.now()))
        return "held: set aside until `fr triage queue retry` or a new head", True
    if action.reason == "retry":
        ports.record(event_of(action, record, ports.now()))
    for run in action.runs:
        try:
            ports.client.rerun_failed_jobs(ports.repo, run)
        except _REFUSED as exc:
            if _ALREADY_RUNNING in str(exc).lower():
                continue  # a re-run is going, as if this ask had started it
            return f"not re-run: {safe_reason(exc, 300)}", action.reason == "retry"
    return "re-ran", True
