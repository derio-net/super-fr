"""A confirmed CI timeout in the merge queue: its retries, its hold and what they say (spec
2026-12-batch-ci-reliability R11-R19, super-fr#2354).

A slot whose CI is a confirmed timeout (`fr.triage.ci_timeout`) is re-run on the same commit,
its failed jobs only, at most `RETRIES` times per pull-request head (per version and base for a
release-only train). Each retry is a `queue_timeout` event written before the forge is asked,
and its first request the forge answered another (`asked`), written once it answered; the count
survives a restart, a rebuild and a move of `main`. When the retries are spent, or a re-run fr
asked for does not show within `queue.check_wait_minutes` of that first request, the entry (or
the release) is set aside as an *infrastructure hold*: no rebuild, no hand-back, no release
fault. A crash between the record and the request, or between the request and its `asked`,
only repeats a request (the forge answers `already running`); it never skips one. The
operator's `fr triage queue retry` lifts every hold and count; a new head lifts its own, and a
move of `main` a release's.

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
"""A run and its attempt: what recognises a retry already recorded (R12)."""

Step = Literal["retry", "ask", "ask-again", "hold"]
"""What a timed-out slot gets: a retry recorded and asked for, the first request for one
recorded, a further request for one asked, or the hold."""

_ALREADY_RUNNING = "already running"
"""What the forge says to a re-run of a run that is re-running: it counts as started."""

_REFUSED: tuple[type[Exception], ...] = (*_FORGE_FAILURES, UnsupportedForgeOperation, OSError)
"""What asking the forge for a re-run can fail with."""


@dataclass(frozen=True)
class Hold:
    """An infrastructure hold: its event, and the runs of CI that timed out for its head
    (`ci_runs`)."""

    event: QueueTimeoutEvent
    attempts: int


def ci_runs(retries: int, cause: str) -> int:
    """The runs of CI that timed out for a head held for *cause* after *retries* recorded
    since the last operator retry, across rebuilds and moves of `main` (p3-r9): each retry's
    and the one that caused the hold when they are `spent`; when a re-run was `unstarted`,
    the last retry never ran, so the runs that did are the retries' count."""
    return retries if cause == "unstarted" else retries + 1


@dataclass
class Count:
    """One head's (or one release's) timeouts: the retries recorded (p3-r7: each a retry,
    however many runs it re-ran), each run and attempt they covered with when it was recorded
    (what recognises an attempt already recorded), and the first request for each (whose time
    the wait runs from) with the forge's latest answer to a request for it (its refusal, ""
    when it accepted; l-errors-r2)."""

    retries: int = 0
    seen: dict[Attempt, datetime] = field(default_factory=dict)
    asked: dict[Attempt, tuple[datetime, str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Timeouts:
    """What the record says of timeouts: the `Count` per (entry key, head) and per (version,
    base), and the holds (an entry's by its key, at the head its event names; a release's by
    version and base)."""

    retries: Mapping[tuple[str, str], Count] = field(default_factory=dict)
    held: Mapping[str, Hold] = field(default_factory=dict)
    releases: Mapping[tuple[str, str], Count] = field(default_factory=dict)
    held_releases: Mapping[tuple[str, str], Hold] = field(default_factory=dict)


class TimeoutFold:
    """`replay`'s fold of `queue_timeout` and `queue_retry` (R11, R12, R15, R19)."""

    def __init__(self) -> None:
        self.retries: dict[tuple[str, str], Count] = {}
        self.held: dict[str, Hold] = {}
        self.releases: dict[tuple[str, str], Count] = {}
        self.held_releases: dict[tuple[str, str], Hold] = {}

    def timeout(self, event: QueueTimeoutEvent, key: str | None) -> None:
        """One `queue_timeout`: *key* is its entry's (None for a release)."""
        if key is not None:
            mine = self.retries.setdefault((key, event.head or ""), Count())
        else:
            where = (event.version or "", event.base or "")
            mine = self.releases.setdefault(where, Count())
        runs = sorted({(r.run, r.attempt) for r in event.runs})
        if event.held:
            hold = Hold(event, ci_runs(mine.retries, event.cause or "spent"))
            if key is not None:
                self.held[key] = hold
            else:
                self.held_releases[where] = hold
        elif event.asked:  # the first request's time, the latest answer (l-errors-r2)
            for run in runs:
                mine.asked[run] = (mine.asked.get(run, (event.at, ""))[0], event.refused)
        elif any(run not in mine.seen for run in runs):  # an attempt recorded again counts once
            mine.retries += 1
            for run in runs:
                mine.seen.setdefault(run, event.at)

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


def _counted(rep: Replay, combo: Combo) -> Count:
    if not combo.chain:  # a release-only train: per version and base (R19)
        version = combo.released.version if combo.released else ""
        return rep.timeouts.releases.get((version, combo.base), Count())
    return rep.timeouts.retries.get((combo.chain[-1], combo.heads[-1]), Count())


def step(rep: Replay, combo: Combo, t: Timeout, qs: QueueSnapshot) -> Step:
    """What a timed-out *combo* gets (spec §C): a retry already recorded for its runs is asked
    for until a request was answered (p3-r2: however long ago it was recorded), then asked
    again until `check_wait_minutes` after that first request, then held; any other timeout is
    retried while fewer than `RETRIES` retries are counted for its head, else held."""
    c = _counted(rep, combo)
    if all(a in c.seen for a in t.attempts):
        asked = [c.asked.get(a) for a in t.attempts]
        if any(x is None for x in asked):
            return "ask"
        first = min(x[0] for x in asked if x is not None)
        waited = qs.now - first >= timedelta(minutes=qs.config.check_wait_minutes)
        return "hold" if waited else "ask-again"
    return "retry" if c.retries < RETRIES else "hold"


def _refusal(rep: Replay, combo: Combo, t: Timeout) -> str:
    """What the forge last answered a request for *t*'s re-run ("": it accepted it)."""
    asked = _counted(rep, combo).asked
    return next((asked[a][1] for a in t.attempts if a in asked and asked[a][1]), "")


def _jobs(t: Timeout) -> str:
    return safe_reason(", ".join(t.jobs), 300)


def _runs(t: Timeout) -> str:
    return ", ".join(f"run {r.run} attempt {r.attempt}" for r in t.runs)


def _also(excused: Sequence[str]) -> str:
    """The failed checks a timeout excused, as a hold names them ("" for none), cleaned."""
    return f"; also failed: {safe_reason(', '.join(excused), 300)}" if excused else ""


def retry_action(qs: QueueSnapshot, rep: Replay, combo: Combo, t: Timeout) -> QueueAction:
    """The re-run of *combo*'s failed jobs on the same commit (R11): `retry` records it first,
    `ask` asks again for one recorded (R12)."""
    from fr.triage.wave_queue import QueueAction

    how = step(rep, combo, t, qs)
    n = _counted(rep, combo).retries + (how == "retry")
    said = {"ask": f"retry {n} of {RETRIES}, recorded, asking for it now",
            "ask-again": "asked again, not shown yet"}.get(
                how, f"retry {n} of {RETRIES}")  # fmt: skip
    return QueueAction(
        "queue-timeout-retry", qs.repo,
        f"re-run the failed jobs of {_runs(t)} at {combo.tip[:12]}: {_jobs(t)} exceeded the "
        f"job time limit ({said})", entries=combo.chain[-1:], sha=combo.tip,
        head=combo.heads[-1] if combo.heads else "", base=combo.base,
        version=combo.released.version if combo.released and not combo.chain else "",
        runs=tuple(r.run for r in t.runs), reason=how, timeout=t,
        refused=_refusal(rep, combo, t) if how == "ask-again" else "")  # fmt: skip


def hold_action(qs: QueueSnapshot, rep: Replay, combo: Combo, t: Timeout) -> QueueAction:
    """The infrastructure hold of *combo*'s entry, or of its release (R13, R19), with why
    (p3-r5): its retries are spent, or the re-run it asked for did not start in time."""
    recorded = all(a in _counted(rep, combo).seen for a in t.attempts)
    cause = "unstarted" if recorded else "spent"
    attempts = ci_runs(_counted(rep, combo).retries, cause)
    refused = _refusal(rep, combo, t) if recorded else ""
    what = combo.chain[-1] if combo.chain else (
        f"release {combo.released.version if combo.released else ''}")  # fmt: skip
    why = ("" if cause == "spent" else
           f"; its re-run did not start ({refused or 'the forge never showed it'})")  # fmt: skip
    return replace(
        retry_action(qs, rep, combo, t), kind="queue-timeout-hold", reason="hold",
        attempts=attempts, cause=cause, refused=refused,
        detail=f"hold {what}: {_runs(t)} at {combo.tip[:12]} timed out ({_jobs(t)}) in "
        f"{attempts} attempt{'s' if attempts != 1 else ''}{why}{_also(t.excused)}",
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


@dataclass(frozen=True)
class HoldText:
    """What a hold's state says (R14): the runs with their jobs, the runs of CI the candidate
    had, why it is held (`spent` or `unstarted`, with the forge's refusal), whether it is a
    release's (a release has no head: a move of `main` lifts it, p3-r5) and the failed checks
    the timeout excused as gates (l-security-r2)."""

    runs: Sequence[tuple[int, Sequence[str]]]
    attempts: int
    cause: str
    refused: str
    release: bool
    excused: Sequence[str] = ()


def hold_text(h: HoldText, retry: str) -> str:
    """The state of what is on an infrastructure hold (R14): the runs, the jobs, the attempts,
    why, the failed checks it excused beside the timed-out jobs (a late ordinary job reads as a
    gate: l-security-r2) and the next action; *retry* is the command that lifts it. The job
    and check names and the refusal are the forge's, cleaned."""
    named = ", ".join(f"run {run}" for run, _ in h.runs)
    jobs = safe_reason(", ".join(j for _, js in h.runs for j in js), 300)
    many = "s" if h.attempts != 1 else ""
    other = "or once main moves" if h.release else "or push a new head"
    said = f"{HOLD_STATE}: {named} timed out ({jobs}) in {h.attempts} attempt{many}"
    also = _also(h.excused)
    if h.cause == "unstarted":
        why = safe_reason(h.refused, 300) if h.refused else "the forge never showed it"
        first = "read the logs of what also failed, then " if also else ""
        return (f"{said}, and its re-run did not start ({why}){also}; next: {first}fix what "
                f"stops the re-run, then `{retry} --yes`, {other}")  # fmt: skip
    logs = "those jobs' logs and the logs of what also failed" if also else "those jobs' logs"
    return f"{said}{also}; next: read {logs}, then `{retry} --yes`, {other}"


def hold_state(hold: Hold, retry: str) -> str:
    """*hold*'s state (`hold_text`), from its event."""
    e = hold.event
    return hold_text(HoldText([(r.run, r.jobs) for r in e.runs], hold.attempts, e.cause or "",
                              e.refused, e.entry is None, e.excused), retry)  # fmt: skip


def action_state(action: QueueAction, retry: str) -> str:
    """The state a `queue-timeout-hold` *action* leaves its entry in, this pass."""
    t = action.timeout
    runs = [(r.run, r.jobs) for r in t.runs] if t is not None else []
    return hold_text(HoldText(runs, action.attempts, action.cause, action.refused,
                              not action.entries, t.excused if t is not None else ()),
                     retry)  # fmt: skip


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
    why = "and its re-run did not start" if hold.event.cause == "unstarted" else "each time"
    return (
        f"set aside at {head[:12]}: its CI timed out in {hold.attempts} attempt"
        f"{'s' if hold.attempts != 1 else ''} {why}; it re-enters after `fr triage queue "
        "retry` or once its head moves"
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
            f"queue at {pr.head[:12]}: {hold_state(hold, retry)}.{_hangs(hold)} It keeps its "
            "approval; the others go on without it", entries=(key,)))  # fmt: skip
    for (version, base), hold in sorted(rep.timeouts.held_releases.items()):
        if base != (qs.base or rep.base):
            continue
        out.append(QueueAction(
            "queue-need", qs.repo, f"{qs.repo}'s release {version} is set aside on "
            f"{base[:12]}: {hold_state(hold, retry)}.{_hangs(hold)} No release-only train "
            "forms on this main until then; PR trains go on", version=version))  # fmt: skip
    return out


def _hangs(hold: Hold) -> str:
    """The warning a hold of spent retries owes: a hanging change times out the same way."""
    return f" {_HANGS}" if hold.event.cause == "spent" else ""


def release_on_hold(rep: Replay) -> bool:
    """R19: a release-only train is held on the base the queue stands on."""
    return any(base == rep.base for _, base in rep.timeouts.held_releases)


# ------------------------------------------------------------------ executing


def event_of(
    action: QueueAction, record: QueueRecord | None, at: datetime, *, asked: bool = False,
    refused: str = "",
) -> QueueTimeoutEvent:  # fmt: skip
    """The `queue_timeout` a timeout *action* records: its hold, its retry, or (*asked*) the
    first request for that retry the forge answered, with its *refused* answer."""
    from fr.triage.queue_exec import ref_of

    t = action.timeout
    assert t is not None
    held = action.kind == "queue-timeout-hold"
    cause: Literal["spent", "unstarted"] | None = None
    if held:
        cause = "unstarted" if action.cause == "unstarted" else "spent"
    entry = ref_of(action.entries[0], record) if action.entries else None
    return QueueTimeoutEvent(
        kind="queue_timeout", at=at, sha=action.sha, entry=entry,
        head=action.head if entry is not None else None,
        base=None if entry is not None else action.base,
        version=None if entry is not None else action.version,
        runs=[QueueTimeoutRun(run=r.run, attempt=r.attempt, jobs=list(r.jobs)) for r in t.runs],
        held=held, asked=asked, cause=cause, refused=refused if asked else (
            action.refused if cause == "unstarted" else ""), excused=list(t.excused),
    )  # fmt: skip


def act(ports: Any, action: QueueAction, record: QueueRecord | None) -> tuple[str, bool]:
    """Run a timeout *action* (R11-R13): a hold is recorded. A `retry` is recorded, then the
    forge is asked, then that it answered (`asked`, with its refusal); an `ask` (a recorded
    retry never asked for) skips the first write, an `ask-again` writes its answer only when it
    differs from the last one recorded (*action*'s `refused`; l-errors-r2), so a hold quotes
    the latest. Returns what it came to, and whether it moved anything: an ask-again the forge
    refused as before is said only."""
    if action.kind == "queue-timeout-hold":
        ports.record(event_of(action, record, ports.now()))
        lifts = "a move of main" if not action.entries else "a new head"
        return f"held: set aside until `fr triage queue retry` or {lifts}", True
    if action.reason == "retry":
        ports.record(event_of(action, record, ports.now()))
    refused = ""
    for run in action.runs:
        try:
            ports.client.rerun_failed_jobs(ports.repo, run)
        except _REFUSED as exc:
            if _ALREADY_RUNNING in str(exc).lower():
                continue  # a re-run is going, as if this ask had started it
            refused = safe_reason(exc, 300)
            break
    first = action.reason in ("retry", "ask")  # the wait for the re-run runs from here (p3-r2)
    changed = first or refused != action.refused
    if changed:
        ports.record(event_of(action, record, ports.now(), asked=True, refused=refused))
    return (f"not re-run: {refused}" if refused else "re-ran"), changed or not refused
