"""The wave merge queue's planner, as a pure function (spec 2026-11-19-wave-merge-queue §A,
§B, §C, §M).

`plan_queue(snapshot)` returns what one driver pass does with one repo's queue: open it
for a wave, build combinations into its slots, land the longest green prefix, rebuild on a
foreign move of `main`, eject a red or conflicting entry, drain a finished wave, and the
Needs the operator owns. The command layer builds the `QueueSnapshot` from the judgements,
the forge and the clone, and executes the actions; this module only decides.

Like `fr.triage.batch_drive`, it runs no git, reaches no forge and reads no clock: the time
is `QueueSnapshot.now`. `tests/unit/test_wave_queue_planner.py` pins that.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Literal

from fr.labels import pre_merge_held
from fr.triage.approval import ApprovalVerdict
from fr.triage.batch import BatchStage, same_file
from fr.triage.batch_drive_types import LivePr
from fr.triage.handback_rules import (
    HANDBACKS_PER_DISPATCH,
    RED_HANDBACKS_PER_DISPATCH,
    conflict_decision,
    handbacks_since,
    held_conflict,
    red_decision,
    spends_handback,
)
from fr.triage.model import (
    ApprovalEvent,
    Batch,
    ConflictEvent,
    CursorPosition,
    CursorRead,
    DeferredEvent,
    QueueBuiltEvent,
    QueueClearedEvent,
    QueueDrainEvent,
    QueueEjectEvent,
    QueueEntryKind,
    QueueEntryRef,
    QueueHaltEvent,
    QueueLandEvent,
    QueueOpenEvent,
    QueuePostmergeDoneEvent,
    QueueRecord,
    QueueReleaseEvent,
    QueueRetryEvent,
    QueueSlotLostEvent,
    RedHandbackEvent,
    RequeuedEvent,
)
from fr.triage.path_match import Expected, shared_paths
from fr.triage.queue_handback import (
    aimed,
    brief_mode,
    hold_lineage,
    lineage_actions,
    merge_clause,
    reissue_actions,
    trial_actions,
    trial_ejects,
    unread_files_warns,
)
from fr.triage.regen import is_generated

if TYPE_CHECKING:
    from fr.triage.readiness import Readiness

QueuePhase = Literal["open", "releasing", "idle"]
HoldState = Literal["open", "drained", "cleared"]
QueueActionKind = Literal[
    "queue-open",
    "queue-hold",
    "queue-build",
    "queue-land",
    "queue-eject",
    "queue-rebuild",
    "queue-post-merge",
    "queue-drain",
    "queue-cleared",
    "queue-held",
    "queue-need",
    "queue-warn",
    "queue-reissue",  # wave-queue-gaps R2: a hand-back re-issued on the new stack target
    "queue-carry",  # R4: a head carrying a dead combination, held and briefed
    "queue-trial",  # queue-overlap-authority R5: merge a waiting head onto the stack target
]
REPORT_KINDS: frozenset[str] = frozenset({"queue-held", "queue-need", "queue-warn"})
"""The actions that only say something: the driver runs them before the executor exists
(phase 2 of the plan wires the planner in report-only mode)."""

TERMINAL_STAGES: frozenset[str] = frozenset(
    {"merged", "partial", "cancelled", "abandoned", "obsolete", "left-scope"}
)
"""A batch at one of these, or deferred out of its wave, never holds its wave open (R2;
`obsolete`, a never-dispatched batch whose members all closed: 2026-11-22-triage-hardening R8;
`left-scope`, whose repo left the scope: 2026-11-27-closeout-state R5)."""


@dataclass(frozen=True)
class QueueConfig:
    """`.fr/triage.yaml`'s `queue:` block, with the spec's defaults (§ Config)."""

    ci: Literal["push", "none"] | None = "push"
    depth: int = 2
    land: Literal["push", "merge"] = "push"
    check_wait_minutes: int = 60
    release: Literal["workflow", "none"] = "workflow"
    release_workflow: str | None = None
    release_wait_hours: int = 6
    release_stated: bool = True  # False: `queue.release` was left out (R5), read as `workflow`
    stall_hours: int = 4
    # R8e: the merge-ref witness runs only when the repo says its PR CI tests the merge commit.
    trust_merge_ref: bool = False
    # queue-overlap-authority R3: the repo's `generated:` globs and `version.files`, which no
    # two entries "share" when the planner orders by the files their PRs change
    generated: tuple[str, ...] = ()
    versioned: tuple[str, ...] = ()


HOLD_REF = "refs/heads/fr-hold/queue"
"""The one hold per repo, across every scope that contains it (R17, R31)."""
HOLD_REFRESH_AFTER = timedelta(hours=1)
"""An `open` hold is refreshed once its last refresh is this old, not on every pass: each push
to `fr-hold/**` starts a release run, so a refresh per pass would run one a minute. A tenth
of R18's 24 hours, so a driver that skips a few passes never lets it expire."""
HOLD_EXPIRES_AFTER = timedelta(hours=24)
"""R18: an `open` hold older than this holds no release, and R27 re-arms it."""
CLEAR_COMMAND = "git push origin --delete fr-hold/queue"
"""What clears a hold by hand (R19): the ref is deleted, and a deletion starts no release run."""
HOLD_HALT = "hold write refused"
"""A `queue_halt` whose detail starts so is the hold's: a hold write the remote still refused
(R17). It stops landing until a hold write succeeds, not until `queue.land` or the default
branch changes."""

_VIOLATIONS = re.compile(
    r"rule violations found for \S+(.*?)(?:!\s*\[remote rejected\]|$)", re.I | re.S
)
_ONE_PENDING = re.compile(r"required status checks? .+ (?:is|are) expected\.?", re.I | re.S)


def is_check_pending(detail: str) -> bool:
    """Whether *detail* is a GH013 refusal whose every violation is a check the branch requires
    that has not reported on the pushed commit yet (gh#1905): a cause that clears by itself
    once that check is green, so it is a wait the driver retries, never a halt. A refusal that
    also names any other rule (a pull request required, say) is not: that rule never clears
    by itself (review d-r1)."""
    found = _VIOLATIONS.search(detail)
    if found is None:
        return False
    body = re.sub(r"\bremote:", " ", found.group(1))
    body = re.sub(r"Review all repository rules at \S+", " ", body)
    body = re.sub(r"\bTo \S+\s*$", "", body.strip())
    bullets = [b.strip() for b in re.split(r"(?:^|\s)-\s+", body) if b.strip(" .")]
    return bool(bullets) and all(_ONE_PENDING.fullmatch(b) for b in bullets)


@dataclass(frozen=True)
class Hold:
    """The repo's `refs/heads/fr-hold/queue` commit, as read (R17): its state, the scope and
    wave it names, its parent, and when it was opened and last refreshed. *sha* is the hold
    commit itself, the sha every write of the hold is leased on."""

    state: HoldState
    scope: str
    wave: int | None
    parent: str
    opened: datetime | None = None
    refreshed: datetime | None = None
    sha: str = ""


_HOLD_RE = re.compile(
    r"^fr-hold: (open|drained|cleared) scope (\S+) wave (\d+|-) opened (\S+) refreshed (\S+)\s*$"
)


def _stamp(at: datetime) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def hold_message(
    state: HoldState, scope: str, wave: int | None, opened: datetime, refreshed: datetime
) -> str:
    """The commit message of a hold (R17)."""
    w = "-" if wave is None else str(wave)
    return (
        f"fr-hold: {state} scope {scope} wave {w} opened {_stamp(opened)} "
        f"refreshed {_stamp(refreshed)}"
    )


def parse_hold(message: str) -> Hold | None:
    """The hold *message* (a commit's, first line read) names, with no parent or sha;
    None when it is not a hold message (R17)."""
    first = message.strip().splitlines()[0] if message.strip() else ""
    m = _HOLD_RE.match(first)
    if m is None:
        return None
    state, scope, wave, opened, refreshed = m.groups()
    try:
        at = datetime.fromisoformat(opened.replace("Z", "+00:00"))
        seen = datetime.fromisoformat(refreshed.replace("Z", "+00:00"))
    except ValueError:
        return None
    if at.tzinfo is None or seen.tzinfo is None:
        return None
    return Hold(state=state, scope=scope,  # type: ignore[arg-type]
                wave=None if wave == "-" else int(wave), parent="", opened=at,
                refreshed=seen)  # fmt: skip


@dataclass(frozen=True)
class SlotCheck:
    """A combination's checks, read on its own sha under the required-checks rule (R7)."""

    verdict: Literal["green", "pending", "failing"]
    failing: tuple[str, ...] = ()


@dataclass(frozen=True)
class BuildConflict:
    """A conflict the executor met building an entry at *head* (R6): the paths it could not
    resolve, and why when it is not a merge conflict (*reason*: a `rebase` that would drop
    what the branch's merge commits carry, p3-r9). The planner ejects the entry through
    `conflict_decision`."""

    head: str
    paths: tuple[str, ...]
    reason: str = ""
    onto: str = ""  # the commit it was being built on (wave-queue-gaps §A)


@dataclass(frozen=True)
class OtherEntry:
    """A queue entry that is no batch (R32): a collected close-out, a legacy archive PR or a
    DevOps housekeeping PR. The command admits it under its own
    trust rule (`review_reasons`, `attributed` and `archive_allowed`,
    or `approved-fr` recorded on the queue's events) and lists it here only then; its PR is
    in `QueueSnapshot.live` under *key* (`entry_key`: `<kind>#<pr>`), at the head the rule
    judged. *wave* is the wave whose queue it joins (None: between waves, R2); *at* is when
    it was admitted, which orders it among the entries (R3); *batch* is the batch it is
    about (a close-out's first member), for the Needs."""

    key: str
    kind: QueueEntryKind
    pr: int
    wave: int | None = None
    at: datetime | None = None
    batch: str = ""


@dataclass(frozen=True)
class QueueSnapshot:
    """Everything one repo's queue decides from. Built fresh each pass, never stored."""

    repo: str
    scope: str  # this driver's scope id
    config: QueueConfig
    now: datetime
    batches: tuple[Batch, ...]  # every batch of this repo: the wave choice reads them all
    stages: Mapping[str, BatchStage]
    live: Mapping[str, LivePr]  # batch id -> its PR as read now
    approvals: Mapping[str, ApprovalVerdict] = field(default_factory=dict)
    records: tuple[QueueRecord, ...] = ()  # this repo's queue records, oldest first
    hold: Hold | None = None
    hold_read: bool = False  # the hold ref was read: None then means absent, not unread
    releases: tuple[str, ...] = ()  # `v1.2.3 at abc123` cut on the default branch since the
    # open queue's base: what R27 names when it re-arms a hold
    base: str = ""  # the default branch's sha now; "" when unread
    slots: Mapping[str, SlotCheck] = field(default_factory=dict)  # combination sha -> checks
    conflicts: Mapping[str, BuildConflict] = field(default_factory=dict)  # entry key ->
    # queue-overlap-authority R5, R6: (batch, head, target sha) -> the paths a trial merge of
    # that head onto that target left conflicted (() clean), from earlier passes
    trials: Mapping[tuple[str, str, str], tuple[str, ...]] = field(default_factory=dict)
    # The batches that may be entries (the drive's selection, minus those another scope's
    # claim holds); None: every batch.
    eligible: frozenset[str] | None = None
    sessions: Mapping[str, str] = field(default_factory=dict)  # batch id -> session status
    head_changed: Mapping[str, datetime] = field(default_factory=dict)  # batch id -> when
    # The open wave's close-out: None, it has none; False, not landed yet; True, landed.
    closeout_landed: bool | None = None
    others: tuple[OtherEntry, ...] = ()  # the non-batch entries admitted this pass (R32)
    # The candidates a trust rule refused (batch-merge-readiness R8): never entries, only
    # verdicts. `refused` is key -> the rule's reason; `refused_entries` says what each is.
    refused: Mapping[str, str] = field(default_factory=dict)
    refused_entries: tuple[OtherEntry, ...] = ()
    warned: frozenset[str] = frozenset()  # report keys said already
    # R26: the entries whose `fr-queue:release` label is settled to a `queue_release` at the
    # patch-id they have now. A `gate:ops-pre` entry is ready only then.
    released: frozenset[str] = frozenset()
    runs: Mapping[str, str] = field(default_factory=dict)  # entry key -> its run id, for the Need
    scope_args: tuple[str, ...] = ()  # the drive's own scope arguments, for pasted commands
    default: str = ""  # the repo's default branch; "": unread, no entry is base-checked
    # batch id -> (the head the run cursor was read at, its folded position, the read status),
    # from facts (2026-11-24-batch-merge-readiness R1): a batch absent here is not delivered.
    cursors: Mapping[str, tuple[str, CursorPosition | None, CursorRead | None]] = field(
        default_factory=dict
    )
    # batch id -> why its `unread` cursor read failed (l-errors-r2), from facts
    cursor_details: Mapping[str, str] = field(default_factory=dict)
    # wave-queue-gaps §A: the merge method ("": unread, R1's mode is then `main`); per entry
    # whether its hand-back's `onto` still leads to `main`, and the dead combinations its
    # head carries (None for each: git could not read it, R5)
    method: str = ""
    leads: Mapping[str, bool | None] = field(default_factory=dict)
    carries: Mapping[str, tuple[str, ...] | None] = field(default_factory=dict)
    # wave-queue-gaps R12, R15: each operator entry added, open and not removed, with its add
    # time (a wave's drain waits on it), and the operator entries removed since (ejected)
    pending_operator: Mapping[str, datetime] = field(default_factory=dict)
    removed: frozenset[str] = frozenset()
    # l-errors-r2: the pending operator entries their trust rule refuses, with why
    refused_operator: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class QueueAction:
    """One thing the queue does. *entries* are entry keys (`entry_key`) in queue order."""

    kind: QueueActionKind
    repo: str
    detail: str
    wave: int | None = None
    entries: tuple[str, ...] = ()
    slots: tuple[int, ...] = ()
    # build: the commit the first entry is built on; rebuild: the new `main`
    base: str = ""
    sha: str = ""  # land: the tested tip `main` moves to; eject (red): the combination
    # build: the one entry rebuilt as a fresh commit with the same tree as its red
    # combination (R13); the entries behind it are ordinary builds. "": none
    fresh_entry: str = ""
    head: str = ""  # eject: the head the entry leaves at, recorded on `queue_eject` (R6, R13)
    reason: str = ""  # eject: conflict | red
    checks: tuple[str, ...] = ()  # eject (red): the failing check names
    paths: tuple[str, ...] = ()  # eject (conflict): the paths
    decision: str = ""  # eject: `red_decision`'s or `conflict_decision`'s kind
    batch: str = ""  # need, eject: the batch it is about
    key: str = ""  # warn: the report key, said once
    scope: str = ""  # held: the scope holding the hold
    carried: tuple[str, ...] = ()  # carry: the dead combinations the head reaches (R4)


@dataclass(frozen=True)
class QueuePlan:
    repo: str
    phase: QueuePhase
    wave: int | None  # the open queue's wave, or the wave this pass opens
    actions: tuple[QueueAction, ...]
    entries: tuple[str, ...] = ()  # the queue's entries in order, after this plan
    waiting: tuple[str, ...] = ()  # ready entries that wait on a later queue
    view: QueueView | None = None  # the queue as R25 reads it, set by `plan_queue`
    # batch id -> its readiness verdict (2026-11-24-batch-merge-readiness R4, R5), for every
    # batch of the repo with an open PR, placed in this plan's entry order; set by `plan_queue`
    readiness: Mapping[str, Readiness] = field(default_factory=dict)


# ------------------------------------------------------------------ reading


def effective_wave(batch: Batch) -> int | None:
    """The wave *batch* queues in: the one its latest `requeued` event names (None: between
    waves), else its own (R29)."""
    for event in reversed(batch.events):
        if isinstance(event, RequeuedEvent):
            return event.wave
        if isinstance(event, DeferredEvent):
            break
    return batch.wave


def is_deferred(batch: Batch) -> bool:
    """*batch* was deferred out of its wave and not requeued since (R29)."""
    for event in reversed(batch.events):
        if isinstance(event, RequeuedEvent):
            return False
        if isinstance(event, DeferredEvent):
            return True
    return False


def is_terminal(batch: Batch, stage: str | None) -> bool:
    """Landed, cancelled, abandoned, obsolete, left-scope or deferred: it holds no wave open
    (R2, R30)."""
    return stage in TERMINAL_STAGES or is_deferred(batch)


def queue_phase(records: Sequence[QueueRecord], hold: Hold | None) -> QueuePhase:
    """§B: `open` from `queue_open` to `queue_drain`; `releasing` while the hold reads
    `drained`; `idle` once it is `cleared` or gone. *records* and *hold* are this scope's."""
    if hold is not None and hold.state == "drained":
        return "releasing"
    current = records[-1] if records else None
    if current is not None:
        opened = any(isinstance(e, QueueOpenEvent) for e in current.events)
        drained = any(isinstance(e, QueueDrainEvent) for e in current.events)
        if opened and not drained:
            return "open"
    return "idle"


def wave_queue_opened(records: Sequence[QueueRecord], repo: str, wave: int) -> bool:
    """*repo*'s queue for *wave* has opened: some record of it, in any scope, holds a
    `queue_open`, drained since or not (R29: `requeue --wave N` is refused once it has)."""
    return any(
        r.repo == repo and r.wave == wave and any(isinstance(e, QueueOpenEvent) for e in r.events)
        for r in records
    )


def next_queue_wave(records: Sequence[QueueRecord], repo: str, waves: Iterable[int]) -> int | None:
    """What `requeue` without --wave means (R29): the lowest of *waves* (the waves *repo*'s
    batches name) whose queue has not opened yet; None, the between-waves queue, when every
    one has."""
    return next((w for w in sorted(set(waves)) if not wave_queue_opened(records, repo, w)), None)


def halted_queue(record: QueueRecord | None) -> QueueHaltEvent | None:
    """The `queue_halt` *record*'s queue was last stopped by and the operator has not retried
    (`queue_retry`, R28): what `fr triage batch queue-retry` lifts."""
    if record is None:
        return None
    return _last_halt(record, hold=False) or _last_halt(record, hold=True)


def _ready_at(batch: Batch, pr: LivePr) -> datetime | None:
    """When *batch*'s PR became ready, as the records tell it: its latest approval."""
    for event in reversed(batch.events):
        if isinstance(event, ApprovalEvent) and event.pr == pr.number:
            return event.at
    return None


def base_refusal(pr: LivePr, qs: QueueSnapshot) -> str:
    """Why *pr* is no entry of this queue for its base branch, "" when it is one. The queue
    lands only onto the default branch; an unread default admits anything, and a PR whose
    base was not read (an archive or close-out PR: the executor reads it) is not judged
    here."""
    if not qs.default or not pr.base or pr.base == qs.default:
        return ""
    return f"is based on {pr.base}, not {qs.default}"


def _ready(batch: Batch, qs: QueueSnapshot) -> bool:
    """R3 and batch-merge-readiness R2: open, a valid approval, its own head's checks green,
    no pre-merge gate, and its run delivered. Decided by `fr.triage.readiness` alone."""
    from fr.triage.readiness import batch_readiness

    return batch_readiness(batch, qs).admits


def held_by_other(qs: QueueSnapshot) -> Hold | None:
    """R31: the repo's hold when another scope holds it, `open` or `drained`."""
    hold = qs.hold
    return None if hold is None or hold.state == "cleared" or hold.scope == qs.scope else hold


def queue_held_reason(qs: QueueSnapshot) -> str:
    """Why *qs*'s queue lands nothing now, "" when it may (batch-merge-readiness R5): another
    scope holds its hold (R31), this scope's open queue is halted (R11, R28), or the repo's
    `.fr/triage.yaml` names no `queue.ci`, so the driver plans no queue for it (R7, R22)."""
    if qs.config.ci is None:
        return "queue not configured: no `queue.ci` in .fr/triage.yaml, so nothing merges"
    hold = held_by_other(qs)
    if hold is not None:
        return f"held by scope {hold.scope} (hold {hold.state})"
    mine = [r for r in qs.records if r.scope == qs.scope]
    halt = live_halt(mine[-1], qs) if mine and queue_phase(mine, qs.hold) == "open" else None
    return f"{halt.state}: {halt.detail}" if halt is not None else ""


def barrier_keys(records: Sequence[QueueRecord]) -> frozenset[str]:
    """R26: every entry the DevOps stage released to the queue whose release is live (its
    last `queue_release` in any record of the scope is not a void): a gate:ops-pre entry,
    which lands as the last entry of its push."""
    last: dict[str, QueueReleaseEvent] = {}
    for r in records:
        for e in r.events:
            if isinstance(e, QueueReleaseEvent):
                last[entry_key(e.entry)] = e
    return frozenset(k for k, e in last.items() if not e.voided)


def postmerge_done_keys(records: Sequence[QueueRecord]) -> frozenset[str]:
    """R26: the released entries whose post-merge ops the DevOps stage completed."""
    return frozenset(
        entry_key(e.entry)
        for r in records
        for e in r.events
        if isinstance(e, QueuePostmergeDoneEvent)
    )


def barrier_open(records: Sequence[QueueRecord]) -> tuple[str, ...]:
    """R26: the released entries the queue landed whose post-merge ops are not done: nothing
    lands behind them, and the wave does not drain, until each is."""
    done = postmerge_done_keys(records)
    landed = landed_keys(records)
    return tuple(sorted(k for k in barrier_keys(records) if k in landed and k not in done))


@dataclass(frozen=True)
class _Cand:
    """A ready entry as the queue orders it: a batch or an `OtherEntry`, by key."""

    key: str
    wave: int | None
    at: datetime | None
    order: int | None = None
    last: bool = False  # R15: a wave's close-out is its queue's last entry
    operator: bool = False  # wave-queue-gaps R14: any queue's, and it may open one between waves


def _other_ready(o: OtherEntry, qs: QueueSnapshot) -> bool:
    """R3, R32: its trust rule admitted it (it is listed), its PR is open and its own
    head's checks are green. Decided by `fr.triage.readiness.other_readiness` alone."""
    from fr.triage.readiness import other_readiness

    return other_readiness(o.key, qs).admits


def _unfinished_waves(qs: QueueSnapshot) -> frozenset[int]:
    return frozenset(
        w for b in qs.batches if not is_terminal(b, qs.stages.get(b.id))
        if (w := effective_wave(b)) is not None
    )  # fmt: skip


def _cands(qs: QueueSnapshot, open_wave: int | None = None) -> list[_Cand]:
    """Every ready entry, batch or other, with the wave it queues in. An other entry of a
    wave that is neither unfinished nor *open_wave* (the open queue's) queues between
    waves: its own wave is done, and a late close-out waits for the next idle moment."""
    out = [
        _Cand(b.id, effective_wave(b), _ready_at(b, qs.live[b.id]), b.order)
        for b in qs.batches if _ready(b, qs)
    ]  # fmt: skip
    live_waves = _unfinished_waves(qs)
    for o in qs.others:
        if not _other_ready(o, qs):
            continue
        if o.kind == "operator":  # wave-queue-gaps R14: the open queue's, whatever its wave
            out.append(_Cand(o.key, open_wave, o.at, operator=True))
            continue
        wave = o.wave if o.wave is not None and (o.wave in live_waves or o.wave == open_wave) \
            else None  # fmt: skip
        out.append(_Cand(o.key, wave, o.at, last=o.kind == "closeout"))
    return out


def _by_readiness(
    cands: Sequence[_Cand],
    since: Mapping[str, datetime] | None = None,
    behind: frozenset[str] = frozenset(),
) -> list[_Cand]:
    """*cands* in the order they became ready (R3): the latest approval, or a later
    ejection (*since*) it re-entered after; unknown last, then by wave order. Those
    *behind* (queue-overlap-authority R3: sharing a file with an entry ahead) come after the
    rest, the close-out last of all."""

    def key(c: _Cand) -> tuple[bool, bool, bool, datetime | str, int, int, str]:
        at = c.at
        floor = (since or {}).get(c.key)
        if floor is not None and (at is None or floor > at):
            at = floor
        return (c.last, c.key in behind, at is None, at or "", c.order is None, c.order or 0,
                c.key)  # fmt: skip

    return sorted(cands, key=key)


# ------------------------------------------------------------------ planning


def _held(qs: QueueSnapshot) -> QueuePlan | None:
    """R31: another scope holds the repo's hold, `open` or `drained`."""
    hold = held_by_other(qs)
    if hold is None:
        return None
    wave = "-" if hold.wave is None else str(hold.wave)
    why = (
        f"{qs.repo}'s merge queue is held by scope {hold.scope} (wave {wave}, hold "
        f"{hold.state}): this scope opens and lands nothing there until it is cleared"
    )
    action = QueueAction("queue-held", qs.repo, why, wave=hold.wave, scope=hold.scope)
    return QueuePlan(qs.repo, "idle", None, (action,))


def _drain_event(record: QueueRecord) -> QueueDrainEvent | None:
    return next((e for e in record.events if isinstance(e, QueueDrainEvent)), None)


def _after_drain(qs: QueueSnapshot, mine: Sequence[QueueRecord]) -> tuple[QueueAction, ...]:
    """What a queue this scope drained still owes its hold (R17, R19, R24): the `drained`
    push a driver killed after recording the drain never made (our `open` hold is still
    there), or the `queue_cleared` event once the release cleared the hold. Said with the
    hold read; nothing while it was not."""
    last = mine[-1] if mine else None
    drain = _drain_event(last) if last is not None else None
    if last is None or drain is None or not (qs.hold_read or qs.hold is not None):
        return ()
    hold = qs.hold
    if hold is not None and hold.state == "open" and hold.scope == qs.scope:
        which = "between waves" if last.wave is None else f"wave {last.wave}"
        push = QueueAction("queue-drain", qs.repo, f"push {qs.repo}'s drained hold for {which}: "
                           "the drain was recorded and the hold never written", wave=last.wave,
                           sha=drain.main or last.base)  # fmt: skip
        halt = hold_halt(last, qs)
        if halt is None:
            return (push,)
        return (push, QueueAction("queue-need", qs.repo, _hold_halt_need(qs, halt),
                                  wave=last.wave))  # fmt: skip
    if (hold is None or hold.state == "cleared") and not any(
        isinstance(e, QueueClearedEvent) for e in last.events
    ):
        return (QueueAction("queue-cleared", qs.repo, f"{qs.repo}'s hold was cleared: record it",
                            wave=last.wave),)  # fmt: skip
    return ()


def _plan_idle(qs: QueueSnapshot) -> QueuePlan:
    mine = tuple(r for r in qs.records if r.scope == qs.scope)
    owed = _after_drain(qs, mine)
    plan = _plan_idle_open(qs)
    if not owed:
        return plan
    return replace(plan, actions=(*owed, *plan.actions))


def _plan_idle_open(qs: QueueSnapshot) -> QueuePlan:
    """§B: the lowest wave with a non-terminal batch opens once its first entry is ready;
    until then nothing opens and no hold is written, so a wave still being developed never
    holds the repo's releases (plan decision p2-queue-opens-on-first-ready). With no waved
    batch unfinished, a one-entry queue for the oldest ready between-waves entry (a batch
    with no wave, or any other entry of R32). A ready operator entry opens such a queue
    even while a wave is unfinished, unless the lowest one has a ready entry: that wave
    opens, and the operator entry joins it (wave-queue-gaps R14)."""
    unfinished = sorted(_unfinished_waves(qs))
    ready = _by_readiness(_cands(qs))
    # An entry a between-waves queue ejected is ejected, not waiting, until its head moves:
    # it opens none again meanwhile, or a drain, a release and a re-open would loop on the
    # same conflict (p2-r6).
    ready = [c for c in ready if c.wave is not None or not _ejected_before(c.key, qs)]
    wave: int | None = unfinished[0] if unfinished else None
    entries: tuple[str, ...] = ()
    if unfinished and any(c.wave == wave for c in ready):
        why = f"open {qs.repo}'s merge queue for wave {wave}"
    else:
        # wave-queue-gaps R14: an operator entry opens a queue between waves at once, even
        # while a wave is unfinished; any other loose entry only once every wave is done
        loose = [c for c in ready if c.wave is None and (c.operator or not unfinished)]
        if not loose:
            return QueuePlan(qs.repo, "idle", None, (), waiting=tuple(c.key for c in ready))
        wave, entries = None, (loose[0].key,)
        why = f"open {qs.repo}'s merge queue between waves for {loose[0].key}"
    if qs.hold is not None and qs.hold.state != "cleared":
        # Our own `open` hold with no open record: the hold's writer settles it (R27).
        return QueuePlan(qs.repo, "idle", None, ())
    waiting = tuple(
        c.key for c in ready
        if c.key not in entries and (wave is None or c.wave != wave)
    )  # fmt: skip
    action = QueueAction("queue-open", qs.repo, why, wave=wave, entries=entries)
    return QueuePlan(qs.repo, "idle", wave, (action,), entries=entries, waiting=waiting)


def _ejected_before(key: str, qs: QueueSnapshot) -> bool:
    """*key*'s latest ejection in this scope's between-waves queues was at its live head."""
    by_id = {b.id: b for b in qs.batches}
    for record in reversed([r for r in qs.records if r.scope == qs.scope and r.wave is None]):
        rep = replay(record)
        if key in rep.landed:
            return False
        if (head := _ejected_head(key, rep, by_id)) is not None:
            return head == _head(key, qs)
    return False


def entry_key(ref: QueueEntryRef) -> str:
    """The planner's name for an entry: its batch id, or `<kind>#<pr>` for any other PR."""
    return ref.batch if ref.batch is not None else f"{ref.kind}#{ref.pr}"


@dataclass(frozen=True)
class Combo:
    """One slot's combination as the records rebuild it: built on *parent* (the queue's
    base, or the combination ahead), holding *chain* (entry keys, front first) at *heads*
    over *base*."""

    slot: int
    sha: str
    parent: str
    chain: tuple[str, ...]
    heads: tuple[str, ...]
    base: str


@dataclass(frozen=True)
class Replay:
    """A queue record read in order: its base now, each slot's combination, the entries in
    the order they joined, what landed, what was ejected (at which head: "" for a conflict
    whose event names none, which `_ejected_head` reads from the batch) and how often each
    (parent, entry, head) was built (R13's one rebuild)."""

    base: str
    combos: Mapping[int, Combo]
    order: tuple[str, ...]
    landed: frozenset[str]
    ejected: Mapping[str, str]
    ejected_at: Mapping[str, datetime]
    builds: Mapping[tuple[str, str, str], int]


def replay(record: QueueRecord) -> Replay:
    """*record*'s events folded into the queue's state, from the events alone (R24)."""
    base = record.base
    combos: dict[int, Combo] = {}
    order: list[str] = []
    landed: set[str] = set()
    ejected: dict[str, str] = {}
    ejected_at: dict[str, datetime] = {}
    heads: dict[str, str] = {}
    builds: dict[tuple[str, str, str], int] = {}
    for event in record.events:
        if isinstance(event, QueueBuiltEvent):
            key = entry_key(event.entry)
            parent = event.parent or event.base
            ahead = next((c for c in combos.values() if c.sha == parent), None)
            chain, at = ((*ahead.chain, key), (*ahead.heads, event.head)) if ahead else (
                (key,), (event.head,))  # fmt: skip
            combos[event.slot] = Combo(event.slot, event.sha, parent, chain, at,
                                       ahead.base if ahead else event.base)  # fmt: skip
            base = event.base
            heads[key] = event.head
            builds[(parent, key, event.head)] = builds.get((parent, key, event.head), 0) + 1
            ejected.pop(key, None)
            if key not in order:
                order.append(key)
        elif isinstance(event, QueueLandEvent):
            done = tuple(entry_key(e) for e in event.entries)
            shifted: dict[int, Combo] = {}
            for slot, c in combos.items():
                if c.chain[: len(done)] == done and len(c.chain) > len(done):
                    n = len(done)
                    # Its parent stays: equal to the new `main` only when the landing pushed
                    # the tested commit itself (R9), else it is rebuilt on what landed.
                    shifted[slot] = Combo(slot, c.sha, c.parent, c.chain[n:], c.heads[n:],
                                          event.main)  # fmt: skip
            combos = shifted
            base = event.main
            landed.update(done)
            order = [k for k in order if k not in done]
        elif isinstance(event, QueueEjectEvent):
            key = entry_key(event.entry)
            if event.reason == "operator":  # taken out, not judged: it may join again at once
                order = [k for k in order if k != key]
                continue
            # A conflict met at build has no `queue_built` at its head: the last build's head
            # is an older one, so only the event's own head is trusted for it.
            last = "" if event.reason == "conflict" else heads.get(key, "")
            ejected[key] = event.head or last
            ejected_at[key] = event.at
            order = [k for k in order if k != key]
        elif isinstance(event, QueueSlotLostEvent):
            # The combination never reached its slot (R4): no CI runs on it, so it is
            # built again, never tested or landed as if it stood.
            if (lost := combos.get(event.slot)) is not None and lost.sha == event.sha:
                del combos[event.slot]
    return Replay(base, combos, tuple(order), frozenset(landed), ejected, ejected_at, builds)


def slot_leases(records: Sequence[QueueRecord]) -> dict[int, str | None]:
    """The sha each slot branch holds as the queue last recorded it, across *records*
    (this scope's for the repo, oldest first): its last `queue_built`, or what a lost lease
    found there (`queue_slot_lost`). A slot push is leased on it (R4), never on what the
    remote reads at build time, so another writer's push fails the lease."""
    out: dict[int, str | None] = {}
    for record in records:
        for event in record.events:
            if isinstance(event, QueueBuiltEvent):
                out[event.slot] = event.sha
            elif isinstance(event, QueueSlotLostEvent):
                out[event.slot] = event.found
    return out


def queue_landed(records: Sequence[QueueRecord]) -> frozenset[str]:
    """Every batch a queue of *records* landed (R12): its PR is merged, so its approval is
    never read again, even while the forge still reads it open (R35)."""
    return frozenset(
        ref.batch
        for record in records
        for event in record.events
        if isinstance(event, QueueLandEvent)
        for ref in event.entries
        if ref.batch is not None
    )


def landed_keys(records: Sequence[QueueRecord]) -> frozenset[str]:
    """Every entry key (`entry_key`: a batch id, or `<kind>#<pr>`) a queue of *records*
    landed: a non-batch PR it landed is merged, whatever the forge still reads (R32, R35)."""
    return frozenset(
        entry_key(ref)
        for record in records
        for event in record.events
        if isinstance(event, QueueLandEvent)
        for ref in event.entries
    )


def is_hold_halt(event: QueueHaltEvent) -> bool:
    return event.detail.startswith(HOLD_HALT)


def _last_halt(record: QueueRecord, *, hold: bool) -> QueueHaltEvent | None:
    """The last `queue_halt` of *record* of the hold-write kind (*hold*) or the other, unless
    the operator's `queue_retry` came after it (R28): a retry lifts every halt before it. A
    halt an older fr wrote for a required check still expected (`is_check_pending`) stops
    nothing: its cause clears by itself, so the landing is tried again (gh#1905)."""
    for event in reversed(record.events):
        if isinstance(event, QueueRetryEvent):
            return None
        if isinstance(event, QueueHaltEvent) and is_hold_halt(event) is hold:
            if not hold and is_check_pending(event.detail):
                continue
            return event
    return None


def retry_command(qs: QueueSnapshot) -> str:
    """What the operator pastes to make a halted queue try again (R28)."""
    return f"fr triage batch queue-retry {qs.repo}" + "".join(f" {a}" for a in qs.scope_args)


def hold_halt_live(record: QueueRecord, hold: Hold | None) -> QueueHaltEvent | None:
    """The last hold-write halt of *record*, while no hold write has succeeded after it (the
    hold reads a `refreshed` at or after the halt: the hold's stamps have whole seconds)."""
    halt = _last_halt(record, hold=True)
    if halt is None:
        return None
    if hold is not None and hold.refreshed is not None:
        if hold.refreshed >= halt.at.replace(microsecond=0):
            return None
    return halt


def hold_halt(record: QueueRecord, qs: QueueSnapshot) -> QueueHaltEvent | None:
    """The hold-write halt that still stops *record*'s queue (R17); an unread hold keeps it."""
    return hold_halt_live(record, qs.hold)


def live_halt(record: QueueRecord, qs: QueueSnapshot) -> QueueHaltEvent | None:
    """The halt that still stops *record*'s queue (R11, R22, R34): its last `queue_halt`,
    while `queue.land` is the one it was written under and the default branch has not
    moved from where it stood (an unread base keeps it). None when there is none, or the
    operator has acted on it. A hold-write halt (`hold_halt`) is lifted by a hold write
    instead, and is the one that shows when no other halt does."""
    halt = _last_halt(record, hold=False)
    if (
        halt is not None
        and halt.land == qs.config.land
        and not (halt.main and qs.base and qs.base != halt.main)
    ):
        return halt
    return hold_halt(record, qs)


def _halted(record: QueueRecord, qs: QueueSnapshot, halt: QueueHaltEvent) -> QueuePlan:
    """A halted queue builds and lands nothing; the operator owns it (R28)."""
    if is_hold_halt(halt):
        detail = _hold_halt_need(qs, halt)
    else:
        detail = (
            f"{qs.repo}'s merge queue is {halt.state} and lands nothing: {halt.detail}. It "
            "goes on once you change `queue.land` in .fr/triage.yaml or move the default "
            f"branch (a fix by hand), or once you fix the cause and run `{retry_command(qs)}"
            " --yes`; every combination is then rebuilt"
        )
    rep = replay(record)
    need = QueueAction("queue-need", qs.repo, detail, wave=record.wave)
    return QueuePlan(qs.repo, "open", record.wave, (need,), rep.order)


def _hold_halt_need(qs: QueueSnapshot, halt: QueueHaltEvent) -> str:
    return (
        f"{qs.repo}'s merge queue lands nothing: {halt.detail}. The driver tries the hold "
        "write again each pass and the queue goes on once one succeeds; if the remote will "
        "never accept it, fix the push permission or the branch rule for `fr-hold/**`, then "
        f"`{retry_command(qs)} --yes` makes the driver try at once"
    )


def _verdict(combo: Combo, qs: QueueSnapshot) -> SlotCheck:
    if qs.config.ci == "none":
        return SlotCheck("green")  # R20: built without a conflict is green
    return qs.slots.get(combo.sha, SlotCheck("pending"))


def _valid(
    entries: Sequence[str], base: str, combos: Mapping[int, Combo], qs: QueueSnapshot
) -> list[Combo]:
    """The combinations that still stand, front first: the one holding *entries*[:i+1] on
    *base*, at each entry's live head, built on the one before it. The first gap ends it."""
    out: list[Combo] = []
    for i in range(min(len(entries), qs.config.depth)):
        want = tuple(entries[: i + 1])
        parent = out[-1].sha if out else base
        found = next(
            (c for c in combos.values()
             if c.chain == want and c.base == base and c.parent == parent
             and c.heads[-1] == _head(want[-1], qs)),
            None,
        )  # fmt: skip
        if found is None:
            break
        out.append(found)
    return out


def _head(key: str, qs: QueueSnapshot) -> str:
    pr = qs.live.get(key)
    return pr.head if pr is not None else ""


def _ejected_head(key: str, rep: Replay, by_id: Mapping[str, Batch]) -> str | None:
    """The head *key* was ejected at (None: not ejected): the replay's, else its batch's
    latest `conflict` event for a conflict ejection that named none ("" when unknown)."""
    if key not in rep.ejected:
        return None
    if rep.ejected[key] or (batch := by_id.get(key)) is None:
        return rep.ejected[key]
    met = next((e for e in reversed(batch.events) if isinstance(e, ConflictEvent)), None)
    return met.head if met is not None else ""


def _entries(record: QueueRecord, rep: Replay, qs: QueueSnapshot) -> tuple[list[str], list[str]]:
    """The queue's entries in order (R3: the order they became ready), and the ready
    entries that wait on a later queue. An ejected entry re-enters once its head moves;
    until then it is ejected, neither an entry nor waiting (R25)."""
    by_id = {b.id: b for b in qs.batches}
    ready = _cands(qs, record.wave)
    mine = [c for c in ready if c.wave == record.wave]
    if record.wave is None:  # one entry between waves: the one built, else the oldest
        if rep.landed:
            mine = []
        else:
            names = {c.key for c in mine}
            built = [k for k in rep.order if k in names]
            mine = [c for c in mine if c.key == built[0]] if built else _by_readiness(mine)[:1]
    keep = {c.key for c in mine}
    queued = [k for k in rep.order if k in keep]
    out = {c.key for c in ready if c.wave == record.wave
           and _ejected_head(c.key, rep, by_id) == _head(c.key, qs)}  # fmt: skip
    unbuilt = [c for c in mine if c.key not in queued]
    behind = _behind(queued, [c.key for c in _by_readiness(unbuilt, rep.ejected_at)
                              if c.key not in rep.landed and c.key not in out], qs)  # fmt: skip
    fresh = [
        c.key for c in _by_readiness(unbuilt, rep.ejected_at, behind)
        if c.key not in rep.landed and c.key not in out
    ]  # fmt: skip
    entries = [*queued, *fresh]
    waiting = [c.key for c in _by_readiness(ready) if c.key not in entries
               and c.key not in rep.landed and c.key not in out]  # fmt: skip
    return entries, waiting


def entry_files(key: str, qs: QueueSnapshot) -> Expected | None:
    """The files *key*'s PR changes, without the repo's generated and version files
    (queue-overlap-authority R3); None when unread (no PR read, or a PR listing none)."""
    pr = qs.live.get(key)
    if pr is None or not pr.files:
        return None
    gen, versioned = qs.config.generated, qs.config.versioned
    return Expected(frozenset(p for p in pr.files if not is_generated(p, gen)
                              and not any(same_file(p, v) for v in versioned)), "pr")  # fmt: skip


def _behind(queued: Sequence[str], fresh: Sequence[str], qs: QueueSnapshot) -> frozenset[str]:
    """R3: the *fresh* entries (in readiness order) sharing a file with one ahead: a
    *queued* (built) entry, or an earlier fresh one not itself behind. Unread overlaps
    nothing."""
    ahead = [e for k in queued if (e := entry_files(k, qs)) is not None]
    out: set[str] = set()
    for key in fresh:
        mine = entry_files(key, qs)
        if mine is None:
            continue
        if any(shared_paths(mine, other) for other in ahead):
            out.add(key)
        else:
            ahead.append(mine)
    return frozenset(out)


def old_pre(qs: QueueSnapshot, key: str, pr: LivePr) -> bool:
    """Whether an old `gate:devops` on *pr* holds its merge (spec 2026-12-09-gates-and-queue
    R29b, p1-r4): the verdict of the cursor read at *pr*'s live head (`pre_ops`), True when
    none was read there, fail closed."""
    head, position, read = qs.cursors.get(key, ("", None, None))
    return position is None or read != "read" or head != pr.head or position.pre_ops


def _is_barrier(key: str, qs: QueueSnapshot) -> bool:
    pr = qs.live.get(key)
    return (
        key in qs.released
        and pr is not None
        and bool(pre_merge_held(pr.labels, old_pre=old_pre(qs, key, pr)))
    )


def _free(combos: Sequence[Combo], depth: int, n: int) -> tuple[int, ...]:
    """*n* slots no standing combination holds, lowest first (R4: reused, never more)."""
    taken = {c.slot for c in combos}
    return tuple(s for s in range(1, depth + 1) if s not in taken)[:n]


def _plan_open(record: QueueRecord, qs: QueueSnapshot) -> QueuePlan:
    rep = replay(record)
    entries, waiting = _entries(record, rep, qs)
    depth = qs.config.depth
    actions: list[QueueAction] = []
    wave = record.wave
    held = hold_lineage(qs, entries)  # wave-queue-gaps R4, R5: never built, nor rebuilt
    actions += unread_files_warns(qs, entries, wave)  # review l-errors-r3: said once
    if qs.base and qs.base != rep.base:  # R14: a move of `main` the queue did not make
        key = f"queue-base\0{qs.repo}\0{qs.base}"
        if key not in qs.warned:
            actions.append(QueueAction(
                "queue-warn", qs.repo, f"{qs.repo}'s default branch moved to {qs.base[:12]} "
                f"outside the queue (from {rep.base[:12]}): every combination is rebuilt on "
                "it; no PR branch moves", wave=wave, key=key))  # fmt: skip
        window = tuple(entries[:depth])
        if window:
            actions.append(QueueAction(
                "queue-rebuild", qs.repo, f"rebuild {', '.join(window)} on {qs.base[:12]}",
                wave=wave, entries=window, slots=tuple(range(1, len(window) + 1)),
                base=qs.base))  # fmt: skip
            moved = replace(rep, base=qs.base, combos={})  # nothing stands on the moved base
            actions += lineage_actions(qs, moved, held, aimed(qs, moved, ()), wave)
            return _tail(record, rep, qs, actions, entries, waiting)
        # Nothing to rebuild: the queue's base is the moved `main`, and it drains or stalls
        # there like any other pass (an empty window must not hold the hold open forever).
        rep = replace(rep, base=qs.base)
    actions += _removed_ejects(rep, qs, wave)
    by_id = {b.id: b for b in qs.batches}
    earlier: list[tuple[str, Sequence[str]]] = []
    ejects = len(actions)
    for key in list(entries):  # R6: a conflict met at build, at the head it still has
        met = qs.conflicts.get(key)
        if met is None or met.head != _head(key, qs):
            continue
        batch = by_id.get(key)
        decided = (conflict_decision(batch.events, met.head, met.paths, earlier,
                                     qs.leads.get(key)).kind
                   if batch is not None else "")  # fmt: skip
        earlier.append((key, met.paths))
        entries.remove(key)
        said = met.reason or f"it conflicts in {', '.join(met.paths)}"
        actions.append(QueueAction(
            "queue-eject", qs.repo, f"eject {key}: {said}",
            wave=wave, entries=(key,), reason="conflict", paths=met.paths, decision=decided,
            batch=key if batch is not None else "", head=met.head))  # fmt: skip
    valid = _valid(entries, rep.base, rep.combos, qs)
    target = aimed(qs, rep, valid)  # R1: computed after this pass's ejections
    # queue-overlap-authority R6, R7: outside the window, so `valid` and `target` stand
    actions += trial_ejects(qs, entries, target, wave, earlier, len(valid))
    actions[ejects:] = [replace(a, base=target[0], slots=target[1]) for a in actions[ejects:]]
    actions += [*lineage_actions(qs, rep, held, target, wave),
                *reissue_actions(qs, rep, target, wave)]  # fmt: skip
    green = 0
    while green < len(valid) and _verdict(valid[green], qs).verdict == "green":
        green += 1
    base, standing = rep.base, valid
    mine = [r for r in qs.records if r.scope == qs.scope]
    waiting_on = barrier_open(mine)
    if waiting_on:  # R26: nothing lands behind a landed barrier until its post-merge ops are done
        green = 0
    else:  # a released gate:ops-pre entry is the last entry of its push
        stop = next((i for i in range(green) if _is_barrier(entries[i], qs)), None)
        green = green if stop is None else stop + 1
    if green:
        tip = valid[green - 1]
        done = tuple(entries[:green])
        actions.append(QueueAction("queue-land", qs.repo, f"land {', '.join(done)} at "
                                   f"{tip.sha[:12]}", wave=wave, entries=done,
                                   sha=tip.sha))  # fmt: skip
        entries, base, standing = entries[green:], tip.sha, valid[green:]
    fresh, first = "", None
    if standing and _verdict(standing[0], qs).verdict == "failing":  # R13: every one ahead green
        red = standing[0]
        key, check = red.chain[-1], _verdict(red, qs)
        if rep.builds.get((red.parent, key, red.heads[-1]), 0) < 2:
            fresh, first = key, red.slot  # once more, as a fresh commit with the same tree
        else:
            batch, pr = by_id.get(key), qs.live.get(key)
            told: str = (
                red_decision(batch.events, pr.number, pr.head, check.failing,
                             qs.sessions.get(key, "unknown"))
                if batch is not None and pr is not None else ""
            )  # fmt: skip
            entries.remove(key)
            actions.append(QueueAction(
                "queue-eject", qs.repo, f"eject {key}: combination {red.sha[:12]} failed "
                f"twice ({', '.join(check.failing) or 'checks failing'})", wave=wave,
                entries=(key,), reason="red", sha=red.sha, checks=check.failing,
                decision=told, batch=key if batch is not None else "",
                head=red.heads[-1]))  # fmt: skip
        standing = []
    todo = tuple(entries[len(standing) : depth])
    if todo:
        on = standing[-1].sha if standing else base
        slots = _free(standing, depth, depth)
        if first is not None:
            slots = (first, *(s for s in slots if s != first))
        actions.append(QueueAction(
            "queue-build", qs.repo, f"build {', '.join(todo)} on {on[:12]}"
            + (f" ({fresh} rebuilt fresh, same tree)" if fresh else ""), wave=wave,
            entries=todo, slots=slots[: len(todo)], base=on, fresh_entry=fresh))  # fmt: skip
    actions += trial_actions(qs, entries, target, wave, actions)
    return _tail(record, rep, qs, actions, entries, waiting)


def _removed_ejects(rep: Replay, qs: QueueSnapshot, wave: int | None) -> list[QueueAction]:
    """wave-queue-gaps R12: an operator entry taken out with `fr triage queue remove` while it
    is in the queue leaves it, with reason `operator` (no verdict on its head: re-added, it
    joins again at the same head)."""
    out = []
    for key in rep.order:
        if key not in qs.removed:
            continue
        head = next((c.heads[c.chain.index(key)] for c in rep.combos.values() if key in c.chain),
                    "")  # fmt: skip
        out.append(QueueAction("queue-eject", qs.repo, f"eject {key}: the operator removed it "
                               "(`fr triage queue remove`)", wave=wave, entries=(key,),
                               reason="operator", head=head))  # fmt: skip
    return out


def _operator_pending(qs: QueueSnapshot) -> dict[str, datetime]:
    """wave-queue-gaps R15: the pending operator entries (added, not removed, open), less any a
    queue record of the repo landed, with their add time."""
    landed = landed_keys(qs.records)
    return {k: at for k, at in qs.pending_operator.items() if k not in landed}


def operator_needs(qs: QueueSnapshot) -> tuple[QueueAction, ...]:
    """wave-queue-gaps R15, as amended by l-errors-r2: every pending operator entry is a Need
    naming `queue remove`, whatever the queue's state: at once when its trust rule refuses it,
    else once it has been pending for `stall_hours` since the later of its add and the queue's
    last landing. A Need is blocked, so a drive whose only work is such an entry can end."""
    mine = [r for r in qs.records if r.scope == qs.scope]
    last = mine[-1] if mine else None
    lands = [e.at for e in last.events if isinstance(e, QueueLandEvent)] if last else []
    holding = (last is not None and last.wave is not None and _drain_event(last) is None
               and queue_phase(mine, qs.hold) == "open")  # fmt: skip
    drain = f", holding wave {last.wave}'s drain" if holding and last is not None else ""
    args = "".join(f" {a}" for a in qs.scope_args)
    out = []
    for key, added_at in sorted(_operator_pending(qs).items()):
        n = key.rpartition("#")[2]
        remove = f"`fr triage queue remove --pr {n}{args}`"
        wave = last.wave if holding and last is not None else None
        if (why := qs.refused_operator.get(key)) is not None:
            out.append(QueueAction(
                "queue-need", qs.repo, f"{key} was added to {qs.repo}'s merge queue but is "
                f"not admitted ({why}){drain}: take it out with {remove}", wave=wave,
                entries=(key,)))  # fmt: skip
            continue
        if qs.now - max([added_at, *lands]) < timedelta(hours=qs.config.stall_hours):
            continue
        out.append(QueueAction(
            "queue-need", qs.repo, f"{key} was added to {qs.repo}'s merge queue and has not "
            f"landed for {qs.config.stall_hours} h{drain}: land it (a valid approved-fr, green "
            f"checks), or take it out with {remove}", wave=wave, entries=(key,)))  # fmt: skip
    return tuple(out)


def operator_work(pending: Mapping[str, Mapping[str, datetime]], plans: Sequence[QueuePlan]) -> int:
    """How many operator entries are the driver's work this pass (review p2-r2, R14, R15):
    every pending one (added, not removed, open, not landed) but those whose stall Need
    *plans* report, which count as the operator's (a `queue-need` is blocked). So a drive
    whose batches have all finished keeps running while an added PR has yet to land: a
    wave queue it holds open still drains, and a between-waves queue still lands."""
    stalled = {(q.repo, k) for q in plans for a in q.actions if a.kind == "queue-need"
               for k in a.entries}  # fmt: skip
    return sum((repo, k) not in stalled for repo, keys in pending.items() for k in keys)


def _tail(
    record: QueueRecord,
    rep: Replay,
    qs: QueueSnapshot,
    actions: list[QueueAction],
    entries: Sequence[str],
    waiting: Sequence[str],
) -> QueuePlan:
    """Every open pass ends here, a foreign move's included: drain the finished wave, else
    propose the batch that stalls it (§B, R30)."""
    landing = any(a.kind == "queue-land" for a in actions)
    waiting_on = barrier_open([r for r in qs.records if r.scope == qs.scope])
    drained = None if entries or landing or waiting_on else _drained(record, rep, qs)
    if drained is not None and record.wave is not None and _operator_pending(qs):
        pass  # wave-queue-gaps R15: the drain waits on an operator entry (its Need: plan_queue)
    elif drained is not None:
        actions.append(drained)
    elif (need := _stall_need(record, qs, entries)) is not None:
        actions.append(need)
    elif (need := _closeout_need(record, qs, entries)) is not None:
        actions.append(need)
    actions.extend(_barrier_needs(record, qs, waiting_on))
    actions.extend(_ejected_other_needs(record, rep, qs))
    return QueuePlan(qs.repo, "open", record.wave, tuple(actions), tuple(entries),
                     tuple(waiting))  # fmt: skip


def _barrier_needs(
    record: QueueRecord, qs: QueueSnapshot, waiting_on: Sequence[str]
) -> list[QueueAction]:
    """R26: a landed barrier's post-merge ops are the operator's: the stage resumes at stage 3
    once the PR reads merged, and its stage 4 lifts the barrier."""
    out: list[QueueAction] = []
    for key in waiting_on:
        run = qs.runs.get(key)
        command = f"fr ops gate --run {run}" if run else "fr ops gate --run <run-id>"
        out.append(QueueAction(
            "queue-need", qs.repo, f"{key} landed as a DevOps barrier in {qs.repo}'s merge "
            f"queue: nothing lands behind it until its post-merge ops are done; run `{command}` "
            "(it resumes at stage 3)", wave=record.wave, batch=key if key in {b.id for b in
            qs.batches} else ""))  # fmt: skip
    return out


def _closeout_need(
    record: QueueRecord, qs: QueueSnapshot, entries: Sequence[str]
) -> QueueAction | None:
    """R15, R30: every batch of the open wave is terminal and nothing is left to land, but the
    wave's close-out has not landed, and the queue has done nothing for `stall_hours`: its
    drain waits on a session or a PR only the operator can move, so the driver says so. Never a
    write."""
    wave = record.wave
    if wave is None or entries or qs.closeout_landed is not False or not record.events:
        return None
    mine = [b for b in qs.batches if effective_wave(b) == wave]
    if not all(is_terminal(b, qs.stages.get(b.id)) for b in mine):
        return None
    last = max(e.at for e in record.events)
    if qs.now - last < timedelta(hours=qs.config.stall_hours):
        return None
    return QueueAction(
        "queue-need", qs.repo, f"{qs.repo}'s queue for wave {wave} has landed every batch and "
        f"waits on the wave's close-out, which has not landed for {qs.config.stall_hours} h: "
        "see its collected close-out PR and session under Needs you now, or "
        "`fr triage batch closeout --yes` for a batch it held; the hold stays open until it "
        "lands", wave=wave)  # fmt: skip


def _ejected_other_needs(record: QueueRecord, rep: Replay, qs: QueueSnapshot) -> list[QueueAction]:
    """R32: a non-batch entry ejected at the head it still has has no session to hand it
    back to, so it is a Need until its head moves or it is closed."""
    out: list[QueueAction] = []
    target = aimed(qs, rep, tuple(rep.combos.values()))
    for o in qs.others:
        head = rep.ejected.get(o.key)
        pr = qs.live.get(o.key)
        if head is None or pr is None or pr.state != "OPEN" or head != pr.head:
            continue
        merge = (f"; to fix a conflict, {merge_clause(qs, target)}"
                 if brief_mode(qs.config, qs.method) == "slot" else "")  # R6  # fmt: skip
        out.append(QueueAction(
            "queue-need", qs.repo, f"{o.kind} PR #{o.pr} was ejected from {qs.repo}'s merge "
            f"queue at {head[:12]} (it conflicts or its combination failed): the queue holds "
            f"it out until its head moves; fix it on its branch, or close it{merge}",
            wave=record.wave, batch=o.batch))  # fmt: skip
    return out


def _drained(record: QueueRecord, rep: Replay, qs: QueueSnapshot) -> QueueAction | None:
    """§B: a wave drains once every batch of it is terminal (deferral included) and its
    close-out, if it has one, has landed; a between-waves queue once its one entry landed,
    or once nothing is left to land: every entry it named left (terminal, or no longer an
    open PR) or was ejected at the head it still has. Like a drain by deferral (R29) it
    drains at the base, so the hold reaches a release that clears it (p2-r6)."""
    wave = record.wave
    if wave is None:
        by_id = {b.id: b for b in qs.batches}
        named = {*rep.order, *rep.ejected}

        others = {o.key for o in qs.others}

        def gone(key: str) -> bool:
            batch = by_id.get(key)
            if batch is None:  # another entry (R32): gone once it is no open PR it admits
                pr = qs.live.get(key)
                if key not in others or pr is None or pr.state != "OPEN":
                    return True
                return _ejected_head(key, rep, by_id) == _head(key, qs)
            if is_terminal(batch, qs.stages.get(key)):
                return True
            if qs.stages.get(key) != "pr-open" or key not in qs.live:
                return True
            return _ejected_head(key, rep, by_id) == _head(key, qs)

        done = bool(rep.landed) or all(gone(k) for k in named)
    else:
        done = qs.closeout_landed is not False and all(
            is_terminal(b, qs.stages.get(b.id)) for b in qs.batches if effective_wave(b) == wave
        )
    if not done:
        return None
    which = "between waves" if wave is None else f"wave {wave}"
    return QueueAction("queue-drain", qs.repo, f"{qs.repo}'s queue for {which} is done: "
                       f"drain it at {rep.base[:12]}", wave=wave, sha=rep.base)  # fmt: skip


def _budget_spent(batch: Batch) -> bool:
    """Its conflict or red hand-backs since its dispatch are spent (R22, R10)."""
    red = handbacks_since(
        batch.events, lambda e: isinstance(e, RedHandbackEvent) and e.delivered == "session"
    )
    conflicts = handbacks_since(batch.events, spends_handback)
    return (red >= RED_HANDBACKS_PER_DISPATCH or conflicts >= HANDBACKS_PER_DISPATCH
            or held_conflict(batch) is not None)  # fmt: skip


def _stall_need(
    record: QueueRecord, qs: QueueSnapshot, entries: Sequence[str]
) -> QueueAction | None:
    """R30: every other batch of the open wave is terminal, and the one left, which is not
    in the queue (*entries*: those move by building and landing), has spent its hand-back
    budget or made no progress (no new head, no event) for `stall_hours`. The driver
    proposes; the operator defers or requeues. Never a write."""
    wave = record.wave
    if wave is None:
        return None
    left = [b for b in qs.batches
            if effective_wave(b) == wave and not is_terminal(b, qs.stages.get(b.id))]  # fmt: skip
    if len(left) != 1 or left[0].id in entries:
        return None
    batch = left[0]
    stall = timedelta(hours=qs.config.stall_hours)
    mine = [e.at for e in record.events
            if (ref := getattr(e, "entry", None)) is not None and entry_key(ref) == batch.id
            or isinstance(e, QueueLandEvent) and batch.id in map(entry_key, e.entries)]  # fmt: skip
    last = max([e.at for e in batch.events] + mine, default=None)
    head = qs.head_changed.get(batch.id)
    if _budget_spent(batch):
        why = "its hand-back budget is spent"
    elif last is not None and qs.now - last >= stall and (head is None or qs.now - head >= stall):
        why = f"it has made no progress for {qs.config.stall_hours} h"
    else:
        return None
    args = "".join(f" {a}" for a in qs.scope_args)
    detail = (
        f"{batch.id} is the last batch holding wave {wave}'s drain and {why}: take it out of "
        f"the wave with `fr triage batch defer {batch.id}{args}`, or move it to a later "
        f"queue with `fr triage batch requeue {batch.id}{args}`"
    )
    return QueueAction("queue-need", qs.repo, detail, wave=wave, batch=batch.id)


def waits_on_queue(batch: Batch, stage: str | None, *, open_wave: int | None) -> bool:
    """R36: *batch*'s PR is delivered (`pr-open`) and waits on a later queue than the open
    one (wave *open_wave*): it takes no in-flight slot, so the open wave's undispatched
    batches are never starved by later waves' finished work."""
    return stage == "pr-open" and effective_wave(batch) != open_wave


def _base_needs(qs: QueueSnapshot) -> tuple[QueueAction, ...]:
    """A Need for each open entry PR the queue refuses for its base: it is never merged
    and nothing else would say so."""
    out = []
    for key, pr in sorted(qs.live.items()):
        why = base_refusal(pr, qs) if pr.state == "OPEN" and key not in qs.refused else ""
        if why:
            out.append(QueueAction("queue-need", qs.repo,
                                   f"PR #{pr.number} ({key}) {why}; the queue never merges it",
                                   batch=key))  # fmt: skip
    return tuple(out)


def plan_queue(qs: QueueSnapshot) -> QueuePlan:
    """One pass of one repo's queue (§A)."""
    plan = _plan_queue(qs)
    needs = () if any(a.kind == "queue-held" for a in plan.actions) else _base_needs(qs)
    needs = (*needs, *operator_needs(qs))  # l-errors-r2: whatever the queue's state
    plan = replace(plan, actions=(*plan.actions, *needs)) if needs else plan
    return replace(plan, view=queue_view(plan, qs=qs), readiness=_readiness(plan, qs))


def _readiness(plan: QueuePlan, qs: QueueSnapshot) -> dict[str, Readiness]:
    """batch-merge-readiness R4, R5: every open batch PR's verdict, an approved one placed in
    the plan's own entry order (its entries, then the entries waiting on a later queue)."""
    from fr.triage.readiness import batch_readiness, in_queue_order, other_readiness

    order = (*plan.entries, *(k for k in plan.waiting if k not in plan.entries))
    if plan.phase == "idle" and any(a.kind == "queue-open" for a in plan.actions) \
            and plan.wave is not None and not plan.entries:  # fmt: skip
        # a wave's queue opens first and is built on the next pass: its ready entries are
        # the ones it will take, in the order it will take them
        opening = [c.key for c in _by_readiness(_cands(qs, plan.wave)) if c.wave == plan.wave]
        order = (*opening, *(k for k in order if k not in opening))
    out: dict[str, Readiness] = {
        o.key: in_queue_order(other_readiness(o.key, qs), o.key, order, qs)
        for o in (*qs.others, *qs.refused_entries)
    }
    for b in qs.batches:
        pr = qs.live.get(b.id)
        if pr is not None and pr.state == "OPEN":
            out[b.id] = in_queue_order(batch_readiness(b, qs), b.id, order, qs)
    return out


def _plan_queue(qs: QueueSnapshot) -> QueuePlan:
    held = _held(qs)
    if held is not None:
        return held
    mine = tuple(r for r in qs.records if r.scope == qs.scope)
    phase = queue_phase(mine, qs.hold)
    if phase == "releasing":
        return _plan_releasing(mine, qs)
    if phase == "idle":
        return _plan_idle(qs)
    halt = live_halt(mine[-1], qs)
    plan = _halted(mine[-1], qs, halt) if halt is not None else _plan_open(mine[-1], qs)
    hold = _hold_actions(mine[-1], qs)
    return replace(plan, actions=(*hold, *plan.actions)) if hold else plan


def _plan_releasing(mine: Sequence[QueueRecord], qs: QueueSnapshot) -> QueuePlan:
    """§G: the hold reads `drained`. Under `release: none` the driver clears it itself
    (R17); otherwise the release does, and one that has not within `release_wait_hours` is
    a Need naming the command that clears it by hand (R19)."""
    hold = qs.hold
    wave = mine[-1].wave if mine else None
    actions: list[QueueAction] = []
    halt = hold_halt(mine[-1], qs) if mine else None
    if halt is not None:
        actions.append(QueueAction("queue-need", qs.repo, _hold_halt_need(qs, halt), wave=wave))
    if hold is not None and qs.config.release == "none":
        actions.append(QueueAction("queue-cleared", qs.repo, f"{qs.repo}'s release is none: "
                                   "clear the drained hold", wave=wave))  # fmt: skip
    elif hold is not None and not qs.config.release_stated:
        actions.append(QueueAction("queue-need", qs.repo, (
            f"{qs.repo}'s hold reads drained and its queue leaves `release:` out of "
            "`.fr/triage.yaml`, so it waits for a release workflow: add `release: none` "
            "for a repo that cuts no releases, or `release: workflow` with a release "
            "workflow that runs on pushes to `fr-hold/**`; to release it now, clear it by "
            f"hand with `{CLEAR_COMMAND}` in the clone"
        ), wave=wave))  # fmt: skip
    elif hold is not None and hold.refreshed is not None:
        waited = qs.now - hold.refreshed
        if waited >= timedelta(hours=qs.config.release_wait_hours):
            actions.append(QueueAction("queue-need", qs.repo, (
                f"{qs.repo}'s hold has read drained since {_stamp(hold.refreshed)} and no "
                f"release has cleared it (release_wait_hours {qs.config.release_wait_hours}): "
                f"run the release, or clear it by hand with `{CLEAR_COMMAND}` in the clone"
            ), wave=wave))  # fmt: skip
    return QueuePlan(qs.repo, "releasing", wave, tuple(actions))


def _hold_actions(record: QueueRecord, qs: QueueSnapshot) -> tuple[QueueAction, ...]:
    """§G, R27: an open queue keeps its hold `open`. A hold that vanished, was cleared by
    the release, or expired is re-armed, and said once as a Need naming any release cut
    from the partly landed wave. A fresh one is refreshed once it is `HOLD_REFRESH_AFTER`
    old. Nothing while the hold was not read."""
    if not (qs.hold_read or qs.hold is not None):
        return ()
    hold = qs.hold
    wave = record.wave
    if hold is not None and hold.state == "open" and hold.refreshed is not None:
        age = qs.now - hold.refreshed
        if age < HOLD_EXPIRES_AFTER:
            if age < HOLD_REFRESH_AFTER:
                return ()
            return (QueueAction("queue-hold", qs.repo, f"refresh {qs.repo}'s hold "
                                f"(refreshed {_stamp(hold.refreshed)})", wave=wave,
                                reason="refresh"),)  # fmt: skip
        why = f"expired (last refreshed {_stamp(hold.refreshed)})"
    elif hold is None:
        why = "gone"
    elif hold.state == "cleared":
        why = "cleared by the release while the queue was open"
    elif hold.state == "open":
        return ()  # no refresh time to judge: left alone
    else:
        return ()  # drained: queue_phase reads that as releasing, never open
    cut = (f"; a release was cut from the partly landed wave: {', '.join(qs.releases)}"
           if qs.releases else "; no release was cut from it")  # fmt: skip
    which = "between waves" if wave is None else f"wave {wave}"
    detail = (f"{qs.repo}'s hold for {which} was {why}: re-armed{cut}; see it with "
              f"`git ls-remote origin {HOLD_REF}`")  # fmt: skip
    return (
        QueueAction("queue-hold", qs.repo, f"re-arm {qs.repo}'s hold ({why})", wave=wave,
                    reason="rearm"),
        QueueAction("queue-need", qs.repo, detail, wave=wave),
    )  # fmt: skip


# ------------------------------------------------------------------ lines


EntryState = Literal["building", "testing", "green", "ejected", "waiting", "barrier"]


@dataclass(frozen=True)
class QueueView:
    """One repo's queue as the operator reads it (R25): the wave, the base, each entry with
    its state, what landed and the hold's state. Built by `queue_view`, rendered by
    `queue_line`; the Batches page, the pass and the PR comment read the same one."""

    repo: str
    phase: QueuePhase
    wave: int | None
    base: str
    entries: tuple[tuple[str, EntryState], ...] = ()
    landed: tuple[str, ...] = ()
    hold: str = "none"
    halted: str = ""  # "": the queue is not halted; else `held` or `stopped`


def _hold_state(
    record: QueueRecord | None, hold: Hold | None, *, read: bool = False, idle: bool = False
) -> str:
    """The hold as the view names it: its own state; when the pass read the ref and it is
    absent, `missing` (R27: the state a re-arm answers) while a queue is open or releasing,
    `none` while idle. Only an unread ref falls back to what the record's events say."""
    if hold is not None:
        return hold.state
    if read:
        return "none" if idle else "missing"
    state = "none"
    for event in record.events if record is not None else ():
        if isinstance(event, QueueOpenEvent):
            state = "open"
        elif isinstance(event, QueueDrainEvent):
            state = "drained"
        elif isinstance(event, QueueClearedEvent):
            state = "cleared"
    return state


def queue_view(
    plan: QueuePlan, record: QueueRecord | None = None, qs: QueueSnapshot | None = None
) -> QueueView:
    """*plan*'s queue read as R25 says. With *qs* (the driver's pass) the entries' checks and
    the live hold are known; without it (the Batches page) the state comes from *record*, the
    repo's queue record, alone: a built combination reads `testing`."""
    if record is None and qs is not None:
        mine = [r for r in qs.records if r.scope == qs.scope]
        record = mine[-1] if mine else None
    rep = replay(record) if record is not None else None
    states: list[tuple[str, EntryState]] = []
    for key in plan.entries:
        state: EntryState = "building"
        if qs is not None and _is_barrier(key, qs):
            state = "barrier"
        elif rep is not None:
            combo = next((c for c in rep.combos.values() if key in c.chain), None)
            if combo is not None:
                check = qs.slots.get(combo.sha) if qs is not None else None
                state = ("green" if check is not None and check.verdict == "green"
                         else "ejected" if check is not None and check.verdict == "failing"
                         else "testing")  # fmt: skip
        states.append((key, state))
    if rep is not None:
        states += [(k, "ejected") for k in rep.ejected if k not in plan.entries
                   and k not in rep.landed]  # fmt: skip
    states += [(k, "waiting") for k in plan.waiting if k not in plan.entries]
    landed: list[str] = []
    for event in record.events if record is not None else ():
        if isinstance(event, QueueLandEvent):
            landed += [entry_key(e) for e in event.entries]
    halt = live_halt(record, qs) if record is not None and qs is not None else None
    read = qs is not None and qs.hold_read
    hold = _hold_state(record, qs.hold if qs is not None else None, read=read,
                       idle=plan.phase == "idle")  # fmt: skip
    base = (rep.base if rep else "") or (qs.base if qs else "")
    return QueueView(
        plan.repo,
        plan.phase,
        plan.wave,
        base,
        tuple(states),
        tuple(landed),
        hold,
        halt.state if halt is not None else "",
    )


def queue_line(
    plan: QueuePlan, record: QueueRecord | None = None, qs: QueueSnapshot | None = None
) -> str:
    """One repo's queue in one line (R25): `queue <repo>: open wave 3 on abc123 · a building,
    b testing, c waiting · landed x · hold open`."""
    view = (
        plan.view if plan.view and record is None and qs is None else queue_view(plan, record, qs)
    )
    wave = "between waves" if view.wave is None else f"wave {view.wave}"
    head = view.phase if view.phase != "open" else f"open {wave}"
    parts = [head + (f" on {view.base[:12]}" if view.base else "")]
    if view.halted:
        parts.append(f"halted ({view.halted})")
    if view.entries:
        parts.append(", ".join(f"{k} {state}" for k, state in view.entries))
    if view.landed:
        parts.append("landed " + ", ".join(view.landed))
    parts.append(f"hold {view.hold}")
    return f"queue {view.repo}: " + " · ".join(parts)


def queue_action_line(action: QueueAction) -> str:
    """The line a queue action prints."""
    return f"{action.kind} {action.repo}: {action.detail}"
