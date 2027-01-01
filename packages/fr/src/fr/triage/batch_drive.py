"""The wave driver's pass, as a pure function (wave-driver spec §B, §C).

`drive_pass(snapshot)` returns the ordered actions one pass of `fr triage batch
drive` takes: merge what is ready, close out what merged, merge an attributed
archive PR, dispatch what may start, report what is blocked or failing, and say
when a finished wave leaves duplicate candidates (`dedupe`).
The command layer (`fr.commands.triage_batch_cmd`) builds the `Snapshot` from
the facts, the forge client, the checkout and the runner, and executes the
actions; this module only decides.

It imports nothing from `fr_dispatch`, runs no git, starts no process and
reads no clock: the time is `Snapshot.now`, so the ten-minute fallback is
testable. `tests/unit/test_triage_batch_drive.py` pins that.

Its leaves live beside it and are re-exported here by name (spec
2026-11-27-triage-leaves-split): the value types in `batch_drive_types`, the wave's
hand-back decisions in
`handback_rules`.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Callable, Container, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any

from fr.artifacts.emitted import emitted_in
from fr.artifacts.layout import repo_rel
from fr.artifacts.paths import KIND_DIRS
from fr.checkstate import bucket_verdict
from fr.labels import gate_held
from fr.queue_enforcement import Enforcement
from fr.triage.approval import ApprovalVerdict
from fr.triage.batch import (
    BatchStage,
    ForeignPr,
    Obligations,
    QueueEntry,
    batch_item_id,
    batch_pr,
    dispatch_start,
    recorded_branch,
)
from fr.triage.batch_drive_types import (  # noqa: F401 - re-exported, triage-leaves-split R1
    CONFLICTING,
    EXPORT_PREFIX,
    Action,
    ActionKind,
    Admitted,
    ChecksVerdict,
    LivePr,
    LooseLedger,
    _wrong_base,
)
from fr.triage.batch_drive_types import (
    GatedRow as GatedRow,
)
from fr.triage.batch_drive_types import (
    GateLedger as GateLedger,
)
from fr.triage.claims import Claim, held_line, held_members
from fr.triage.handback_plan import owed_actions, red_actions, red_session
from fr.triage.handback_rules import (  # noqa: F401 - re-exported, wave-queue-gaps §E
    ARCHIVE_HANDBACKS_PER_CLOSEOUT,
    HANDBACKS_PER_DISPATCH,
    RED_HANDBACKS_PER_DISPATCH,
    ArchiveConflictKind,
    ConflictDecision,
    ConflictKind,
    RedDecisionKind,
    _held_archive_conflict,
    archive_conflict_decision,
    archive_conflict_item_id,
    conflict_at,
    conflict_decision,
    conflict_item_id,
    fresh_conflicts,
    fresh_sessions,
    handbacks_since,
    held_archive_conflict,
    held_conflict,
    red_decision,
    spends_handback,
)
from fr.triage.mergeability import conflicting
from fr.triage.model import (
    Batch,
    CloseoutEvent,
    CloseoutHoldEvent,
    CollectedCloseout,
    CursorPosition,
    CursorRead,
    DispatchEvent,
    Facts,
    QueueRecord,
)
from fr.triage.pr_gates import gate_actions
from fr.triage.prerequisites import StartProof, pass_gate

if TYPE_CHECKING:  # `fr.triage.readiness` imports this module; both read at run time lazily
    from fr.triage.wave_queue import (
        BuildConflict,
        GatedMerged,
        QueueConfig,
        QueuePlan,
        QueueSnapshot,
        RefusedBuild,
        SlotCheck,
    )

DEFAULT_WORKSPACE_PREFIX = "drive"
CLOSEOUT_FALLBACK = timedelta(minutes=10)
"""How long after a merge the close-out starts when no release commit followed it
(a PR with no change fragment releases nothing)."""
STALE_CLOSEOUT = timedelta(minutes=15)
"""How long a recorded close-out may go with no live tab and no archive PR before the
driver says so (gh#1025): long enough to cover the record-then-start window of gh#883
and a runner's own lag in reporting a tab it just opened."""

DEFAULT_MAX_INFLIGHT = 4

AWAITING_LIVE_HOLD = "its members await a live walk: no work to dispatch"
"""The `held` detail of a planned batch whose open members all carry `fr:awaiting-live`
(spec 2026-10-06-verification-strategies §F, R18): the one rule the board reads too."""

IN_FLIGHT: frozenset[BatchStage] = frozenset({"dispatched", "pr-open"})
LANDED: frozenset[BatchStage] = frozenset({"merged", "partial"})
ARCHIVE_PREFIXES = ("chore/archive-", "chore/closeout-")
HOUSEKEEPING_PREFIX = "chore/ops-"  # + the plan's slug: the DevOps stage's ops branch (stage 8)
"""The head of a DevOps stage's housekeeping PR (fr-ops stage 8). It is no queue entry
(gates-and-queue R29): the queue's entries are a batch's PR and one the operator added."""
RUNS_DIR = KIND_DIRS["run"]
JOURNAL_DIRS = (f"{KIND_DIRS['journal']}/", f"{KIND_DIRS['journal-archived']}/")
ARCHIVE_DIRS = (
    KIND_DIRS["plan"],
    KIND_DIRS["spec"],
    KIND_DIRS["journal"],
    KIND_DIRS["run"],
    KIND_DIRS["usage"],
)
RUN_ARTIFACT_DIRS = tuple(f"{d}/" for d in ARCHIVE_DIRS)
"""Where a run's live artifacts sit until its close-out archives them under
`docs/fr/implemented/` (`fr archive --branch`)."""

ARCHIVE_WAIT = "archive PR"
"""How an archive PR's waiting line starts (merge-truth R9): `views.needs_you` reads a warn
that starts so as a status line, never a `failing-ci` Need."""

ARCHIVED_BY_UNKNOWN_PR = 0
"""`CloseoutEvent.archived` for a close-out found archived on the default branch with
no PR to name: every reader only asks whether `archived` is set (gh#900)."""


def is_gated(batch: Batch, snap: Snapshot) -> bool:
    """R13: *batch* landed and its merged PR holds an unpassed post-merge gate. The one
    predicate the driver's step 2 and the board's views read; labels never read are no
    evidence, so such a batch is not gated."""
    ledger = snap.ledgers.get(batch.id)
    typed = snap.closeout_lifecycle.get(batch.id, "") != ""  # §D: owed, or unread (None)
    return (
        snap.stages.get(batch.id) in LANDED
        and ledger is not None
        and (gate_held(ledger.labels) or typed)
    )


def fact_ledgers(
    batches: Iterable[Batch], facts: Facts, stages: Mapping[str, str]
) -> dict[str, GateLedger]:
    """Each landed batch's merged PR as the facts read it (its `gate_labels` only: rows need
    the default branch). A PR with none read (facts before 12) has no ledger."""
    out: dict[str, GateLedger] = {}
    for b in batches:
        if stages.get(b.id) not in LANDED:
            continue
        pr = batch_pr(b, facts)
        if pr and pr.state == "MERGED" and (labels := pr.gate_labels()) is not None:
            out[b.id] = GateLedger(pr=pr.number, labels=frozenset(labels))
    return out


def fact_ledger_unknown(
    batches: Iterable[Batch], facts: Facts, stages: Mapping[str, str]
) -> frozenset[str]:
    """The landed batches with no close-out event whose merged PR's labels, or whether its
    pass labels count, collect could not read: from facts 12 on, None is a failed read.
    Unknown is not ungated: step 2 holds their close-out. A file below 12 never read them,
    and is upgraded by the next collect."""
    if facts.schema_ < 12:
        return frozenset()
    out: set[str] = set()
    for b in batches:
        if stages.get(b.id) not in LANDED or closeout_event(b) is not None:
            continue
        pr = batch_pr(b, facts)
        if pr is not None and pr.state == "MERGED" and pr.gate_labels() is None:
            out.add(b.id)
    return frozenset(out)


def awaiting_unlabelled(facts: Facts) -> frozenset[str]:
    """The open issues (`owner/repo#n`) in *facts* not labelled `fr:awaiting-live`: the
    only ones a gated batch's first pass labels (R13). An issue outside the facts is not
    known open, so it is never labelled."""
    from fr.labels import FR_AWAITING_LIVE

    refused = facts.release_refusals()
    return frozenset(
        f"{i.repo}#{i.number}"
        for i in facts.issues
        if i.state == "open" and i.repo not in refused and FR_AWAITING_LIVE.name not in i.labels
    )


@dataclass(frozen=True)
class Snapshot:
    """Everything one pass decides from. Built fresh each pass, never stored."""

    batches: tuple[Batch, ...]  # every batch of the state file
    stages: Mapping[str, BatchStage]
    queue: tuple[QueueEntry, ...]  # pr-open batches with their collected PR
    live: Mapping[str, LivePr]  # batch id -> its PR as read now
    repos: Mapping[str, str]  # batch id -> OWNER/REPO
    now: datetime
    max_inflight: int = DEFAULT_MAX_INFLIGHT  # the outstanding limit (batch-worker-capacity R1)
    max_workers: int | None = None  # the worker limit; None: the outstanding limit's number
    workers: Mapping[str, str] | None = None  # active workers -> why (`drive_limits`); None: unread
    failed_starts: Mapping[str, datetime] = field(default_factory=dict)  # batch -> last failed
    merged_at: Mapping[str, datetime] = field(default_factory=dict)
    released: frozenset[str] = frozenset()  # merged batches whose release commit landed
    # merged batch id -> its PR's labels, None unread (gates-and-queue R29e: `after` waits
    # for `ops-post`); a batch absent here is judged as carrying no gate
    dep_labels: Mapping[str, tuple[str, ...] | None] = field(default_factory=dict)
    # spec 2026-12-batch-workflow-solo §D: what a landed batch's typed obligations still owe
    # for an `after` on it ("" none, or `Unread`) and for its close-out ("" none, None unread)
    dep_lifecycle: Mapping[str, Obligations] = field(default_factory=dict)
    closeout_lifecycle: Mapping[str, str | None] = field(default_factory=dict)
    # 2026-12-batch-prerequisite-ancestry R1-R6: batch id -> its landings' proof, read (by the
    # driver; False: the board's offline view) only for one whose prerequisites are satisfied
    proofs: Mapping[str, StartProof] = field(default_factory=dict)
    proofs_read: bool = False
    archives: Mapping[str, tuple[LivePr, ...]] = field(default_factory=dict)  # repo -> PRs
    existing: frozenset[str] = frozenset()  # runner item ids live now
    # What was reported already: a head sha whose CI failed, or a `ForeignPr.key`.
    warned: frozenset[str] = frozenset()
    # The batches this drive acts on (None: all). Dependency resolution reads every batch: a
    # dependency outside it is still merged or not (review rg-3). *drive* is the selection
    # before the batches of unread repos were left out: the outstanding limit counts it.
    selected: frozenset[str] | None = None
    drive: frozenset[str] | None = None
    # Landed batches whose merge added run artifacts that are all archived now: closed
    # out already, by hand or by an earlier driver (`is_archived`). A batch merged
    # before the driver existed carries no close-out event, so without this every one
    # of them read as owed (debug 2026-10-03: 50 on this repo).
    archived: frozenset[str] = frozenset()
    # Landed batches with no close-out event whose close-out PR, on the head no other
    # batch can produce (`housekeeping_branch` with no run), is open or merged: a
    # close-out started by hand (gh#912).
    adopted: Mapping[str, LivePr] = field(default_factory=dict)
    # batch id -> the open PRs on its branch that are not its own (gh#936).
    foreign: Mapping[str, tuple[ForeignPr, ...]] = field(default_factory=dict)
    # Close finished batches' sessions (off under `--keep-sessions` and without `--yes`),
    # and the batch and close-out item ids of batches that a closing runner holds live.
    close_sessions: bool = False
    sessions: frozenset[str] = frozenset()
    # Triage-dedupe R10. The waves that were unfinished on this process's previous pass
    # (None on its first), the candidate-group count, and the scope-qualified check
    # command: the count and the command arrive here so this module imports no dedupe.
    unfinished_waves: frozenset[str] | None = None  # wave keys, as `finished`
    duplicate_groups: int = 0
    dedupe_command: str = ""
    # `finished_waves(batches, stages)`, computed once.
    finished: frozenset[str] = frozenset()
    # This scope's id (`fr-triage/<scope-id>` is its state branch).
    scope_id: str = ""
    # repo -> its default branch: the only base an archive PR
    # (gh#1004) may have; "" or absent when the clone could not say, which matches none
    default_branch: Mapping[str, str] = field(default_factory=dict)
    # Landed batches with no close-out event whose evidence (archived? released?) the
    # clone could not give: plan mode only, where a failed read is reported rather
    # than fatal. Unknown is not "not archived", so no close-out is planned (gh#991).
    unverified: frozenset[str] = frozenset()
    # The batches whose open members all await their live walk (`batch_awaits_live`):
    # a planned one is held, never dispatched (spec §F, R18).
    awaiting: frozenset[str] = frozenset()
    # batch id -> the members intake rejects, as one reason (triage-intake R6): from
    # `fr.triage.intake.rejected_members`, filled alike by the driver and the board. Such a
    # batch is blocked for the operator, never dispatched and never merely waiting.
    rejected: Mapping[str, str] = field(default_factory=dict)
    # batch id -> why the driver adapter does not dispatch it (another runner named
    # explicitly, cloud-triage §E, p4-r1): a hold, so it takes no in-flight slot. Still
    # pending: the driver whose runner it names may yet dispatch it.
    refused: Mapping[str, str] = field(default_factory=dict)
    # The batches with a recorded close-out whose item `existing` was read for (gh#1025):
    # only for these is "not in `existing`" evidence that no tab holds it. Plan mode
    # reads no runner, so it probes none and never calls a close-out stale.
    closeout_probed: frozenset[str] = frozenset()
    # Triage-claims §3.F. `me`: this scope's id; `held`: issue key -> the other scope's
    # winning claim (R4, R6), from facts; the three `*_owed` lists are (key, batch id)
    # pairs, from `claim_sync.plan_sync`: this module decides order, never what is owed.
    me: str = ""
    held: Mapping[str, Claim] = field(default_factory=dict)
    claims_owed: tuple[tuple[str, str], ...] = ()
    refresh_owed: tuple[tuple[str, str], ...] = ()
    releases_owed: tuple[tuple[str, str], ...] = ()
    # Closed issues to settle (post-merge truth R1, R2): (key, batch id), the batch "" when
    # no batch of this scope holds the key. Written after the releases.
    settles_owed: tuple[tuple[str, str], ...] = ()
    # Sessions the runner reports idle with no PR, past `idle_session_minutes` (driver-sessions
    # §D, R7): built by the command from live statuses, never by `views.drive_snapshot`
    # (whose warns all read as a failing CI). `scope_args` are the drive's own, for the
    # paste-ready focus command.
    idle: tuple[IdleSession, ...] = ()
    scope_args: tuple[str, ...] = ()
    # batch id -> its PR's approval verdict (merge-train-safety §A "The walk"): from the
    # live labels in the driver, from facts on the board and `drive --plan`. A batch
    # with no verdict here is never approved. `operator_approvals`: an entry's, by repo and key.
    approvals: Mapping[str, ApprovalVerdict] = field(default_factory=dict)
    operator_approvals: Mapping[str, Mapping[str, ApprovalVerdict]] = field(default_factory=dict)
    # Each repo's default branch sha now, for the queue's foreign-move check (R14).
    bases: Mapping[str, str] = field(default_factory=dict)
    # Why this pass dispatches nothing at all (spec 2026-10-12-quota-pacing R7: "quota below
    # floor"); None dispatches as usual. Each dispatch it stops is a `held` action counted
    # pending, never `Summary.held`: the budget recovers, so the drive is not stalled.
    dispatch_held: str | None = None
    # The gate ledger (exit-gates R13, R14): batch id -> its merged PR's labels and gated
    # rows, from facts (the labels) and the default branch (the rows, driver only); and
    # the issues (`owner/repo#n`) that are open in facts without `fr:awaiting-live`.
    ledgers: Mapping[str, GateLedger] = field(default_factory=dict)
    # Merged gated PRs no open batch delivered (2026-11-28-tester-gate-auto-pass R1)
    loose_ledgers: tuple[LooseLedger, ...] = ()
    awaiting_unlabelled: frozenset[str] = frozenset()
    # Landed batches whose merged PR's labels could not be read (p4-r1): never closed out
    # until the ledger is known.
    ledger_unknown: frozenset[str] = frozenset()
    # The repos whose `post_merge` this driver runs (p4-r2): a landed batch of one gets a
    # `post-merge` action at merge, gated or not, before any close-out of it.
    post_merge_repos: frozenset[str] = frozenset()
    # Where each repo keeps fr's artifacts (`repo` | `quiet` | `stealth`, or `unread: <why>`,
    # which is no `repo`: p8-r4), as the driver read it; a repo with no entry is `repo`. Under
    # quiet or stealth the merge queue holds batch PRs only and owes no collected close-out.
    placements: Mapping[str, str] = field(default_factory=dict)
    # False for the board's offline snapshot, which reads no clone: it judges no placement
    # (gates-and-queue R30 refuses only from a pass that read them, the driver's).
    placements_read: bool = True
    # gates-and-queue R36a, R36b: repo -> its merged PRs still holding a post-merge gate, why
    # that read is unavailable (`fr.triage.gated_merged`), its environments as read
    # (`fr.triage.final_envs`; None: it lists none) and why they were not read (p8-r4)
    gated_merged: Mapping[str, tuple[GatedMerged, ...]] = field(default_factory=dict)
    gated_unread: Mapping[str, str] = field(default_factory=dict)
    final_envs: Mapping[str, Mapping[str, bool] | None] = field(default_factory=dict)
    envs_unread: Mapping[str, str] = field(default_factory=dict)
    # Collected close-outs (exit-gates R15, §D): the start markers from the judgements, read
    # only. No repo the engine serves starts one any more (gates-and-queue R30, p5-r5).
    closeouts: tuple[CollectedCloseout, ...] = ()
    # The wave merge queue (spec 2026-11-19-wave-merge-queue §A): repo -> its `queue:`
    # config for every repo the queue drives (all of them: the one merge path, R22), the
    # queue records,
    # each repo's hold, each combination's checks by sha, the conflicts the executor met
    # building an entry, each open wave's close-out (repo -> landed; absent: none), each
    # batch's last head change and its session's status. `bases` gives `main` now. The
    # board and `drive --plan` read none of these, so they leave them empty.
    wave_queues: Mapping[str, QueueConfig] = field(default_factory=dict)
    queue_records: tuple[QueueRecord, ...] = ()
    queue_enforcement: Mapping[str, Enforcement] = field(default_factory=dict)  # R7 per repo
    enforcement_since: Mapping[str, datetime] = field(default_factory=dict)  # `unread` since
    queue_slots: Mapping[str, SlotCheck] = field(default_factory=dict)
    # Each queue repo's default branch name: an entry based on any other is refused.
    queue_defaults: Mapping[str, str] = field(default_factory=dict)
    queue_conflicts: Mapping[str, BuildConflict] = field(default_factory=dict)
    queue_trials: Mapping[tuple[str, str, str], tuple[str, ...]] = field(default_factory=dict)
    queue_closeouts: Mapping[str, bool] = field(default_factory=dict)
    # wave-queue-gaps R12-R15 (`operator_entries.operator_reads`): repo -> the admitted
    # operator entries, the pending ones (key -> add time), the refused ones (key -> why) and
    # the removed keys
    queue_operator: Mapping[str, tuple[tuple[LivePr, datetime | None], ...]] = field(
        default_factory=dict
    )
    queue_pending: Mapping[str, Mapping[str, datetime]] = field(default_factory=dict)
    queue_refused: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    queue_removed: Mapping[str, frozenset[str]] = field(default_factory=dict)
    # repo -> when its queue's last build was refused, from the driver's memory
    refused_builds: Mapping[str, RefusedBuild] = field(default_factory=dict)
    # repo -> why its test policy could not be read, which holds its hand-backs
    policy_unread: Mapping[str, str] = field(default_factory=dict)
    # R29c: the batches whose `gate:ops-pre-passed` (or old `fr-queue:release`) is settled at
    # the patch-id they have now
    queue_released: frozenset[str] = frozenset()
    # wave-queue-gaps §A: repo -> its merge method, and repo -> entry -> its hand-back's
    # lineage: whether its `onto` still leads, the dead combinations its head carries
    queue_methods: Mapping[str, str] = field(default_factory=dict)
    queue_leads: Mapping[str, Mapping[str, bool | None]] = field(default_factory=dict)
    queue_carries: Mapping[str, Mapping[str, tuple[str, ...] | None]] = field(default_factory=dict)
    # repo -> open head of a non-batch PR -> what it carries (an `OtherEntry`'s, by its head)
    queue_head_carries: Mapping[str, Mapping[str, tuple[str, ...] | None]] = field(
        default_factory=dict
    )
    head_changed: Mapping[str, datetime] = field(default_factory=dict)
    session_status: Mapping[str, str] = field(default_factory=dict)
    # batch id -> (head read at, cursor position, read status) from facts (readiness R1)
    cursors: Mapping[str, tuple[str, CursorPosition | None, CursorRead | None]] = field(
        default_factory=dict
    )
    cursor_details: Mapping[str, str] = field(default_factory=dict)  # an unread read's cause

    # quiet/stealth batches whose held close-out's inputs on fr changed since its hold (R9)
    closeout_retry: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Summary:
    """The pass's closing line, projected past its own actions."""

    in_flight: int
    merged: int
    pending: int
    closing: int
    blocked: int = 0
    queued: int = 0  # ready entries waiting on a later queue than the open one
    held: int = 0  # batches another scope's claim holds: waiting on that scope, not the operator
    # Landed batches a post-merge gate holds (R13): waiting on a person's walk or pass, so,
    # like a batch awaiting its live walk, never work that keeps a drive alive.
    gated: int = 0

    @property
    def idle(self) -> bool:
        """Nothing pending, in flight or closing: nothing the driver can still move."""
        return self.in_flight == 0 and self.pending == 0 and self.closing == 0

    @property
    def done(self) -> bool:
        """Idle and nothing blocked or held: every driven batch is finished."""
        return self.idle and self.blocked == 0 and self.held == 0

    @property
    def waiting_on_operator(self) -> bool:
        """Idle, but a blocked batch remains: only the operator can move it (R7)."""
        return self.idle and self.blocked > 0

    @property
    def stalled(self) -> bool:
        """Idle, with only blocked batches (the operator's) and held ones (another
        scope's, R6) left: nothing this driver can move."""
        return self.idle and (self.blocked > 0 or self.held > 0)


def settle(summary: Summary, *, unlanded: int = 0, held: int = 0, queued: int = 0) -> Summary:
    """The pass's summary once its actions ran: *unlanded* planned merges did not
    land (held, updated, refused), so they are still in flight and not closing, and
    *held* planned dispatches did not start, so they are still pending (review rg-1)."""
    return replace(
        summary,
        in_flight=summary.in_flight + unlanded - held,
        merged=summary.merged - unlanded,
        closing=summary.closing - unlanded,
        pending=summary.pending + held,
        queued=summary.queued + queued,
    )


@dataclass(frozen=True)
class Pass:
    actions: tuple[Action, ...]
    summary: Summary
    # The pr-open batches with no valid `approved-fr` approval: held, never a queue entry
    # (merge-train-safety §A); the board reads them for its "label it approved" lane.
    awaiting: frozenset[str] = frozenset()
    # The pr-open batches ready for the queue: open, green, approved and held by no gate. The
    # board says "merge ready" for them, with no queue plan of its own to read.
    ready: frozenset[str] = frozenset()
    # The non-batch PRs this pass admitted to a repo's queue (R32), by `entry_key`, with the
    # PR as read: the command's executor builds them like any entry.
    admitted: Mapping[str, Admitted] = field(default_factory=dict)
    # (batch id, the scope ids holding its members): the batches waiting on another scope
    held_by: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # One plan per repo the wave merge queue drives (spec 2026-11-19-wave-merge-queue §A):
    # its report actions are in `actions`, the rest are the queue executor's.
    queues: tuple[QueuePlan, ...] = ()
    # Both limits' sets when this pass planned its dispatches (before them), with why each
    # batch counts: the executor counts from these, never from the stages (`drive_limits`).
    outstanding: Mapping[str, str] = field(default_factory=dict)
    workers: Mapping[str, str] = field(default_factory=dict)
    # The batches `summary.in_flight` counts, the dispatches this pass orders included
    in_flight: frozenset[str] = frozenset()


# ------------------------------------------------------- idle sessions (R7, R8)


@dataclass(frozen=True)
class IdleSession:
    """A session that sat idle (or done) past the threshold with nothing to show for it."""

    item: str
    batch: str
    closeout: bool
    since: datetime  # the dispatch, or the close-out event, it was started at
    minutes_since: int  # whole minutes from `since` to now: NOT how long it has been idle
    status: str = "idle"


def owed_since(
    batch: Batch, *, closeout: bool, stage: BatchStage, archives: Sequence[LivePr]
) -> datetime | None:
    """When the session that owes work now was started, None when it owes none. A batch session
    is owed a PR only while the batch is `dispatched` (no PR yet; a cancelled, proposed or
    PR-carrying batch owes it nothing), and a close-out session only once the batch has landed
    and the close-out is not finished (`is_finished`: its archive PR merged, or recorded). An
    archive PR in *archives*, open or merged, attributed to the close-out is its product."""
    if not closeout:
        dispatch = dispatch_start(batch)  # a move's dispatch keeps the batch's age (R11)
        return dispatch.at if dispatch is not None and stage == "dispatched" else None
    event = closeout_event(batch)
    if event is None or stage not in LANDED or is_finished(batch, stage, archives):
        return None
    made = event.archived is not None or any(attributed(p, batch, event) for p in archives)
    return None if made else event.at


def idle_session(
    batch: Batch,
    *,
    repo: str,
    closeout: bool,
    status: str | None,
    stage: BatchStage,
    archives: Sequence[LivePr],
    now: datetime,
    threshold: int,
) -> IdleSession | None:
    """The one definition of an idle session (driver-sessions R7): the runner reports the
    item `idle` or `done`, it is owed work (`owed_since`), and its last dispatch (the
    close-out: its event) is at least *threshold* minutes old.
    Pure and stateless, so the driver and the board read the same rule."""
    since = owed_since(batch, closeout=closeout, stage=stage, archives=archives)
    if status not in ("idle", "done") or since is None:
        return None
    age = now - since
    if age < timedelta(minutes=threshold):  # "at least the threshold" is idle
        return None
    event = closeout_event(batch) if closeout else None
    item = event_item_id(repo, batch.id, event) if event else batch_item_id(repo, batch.id)
    return IdleSession(item, batch.id, closeout, since, int(age.total_seconds() // 60), status)


def _idle_actions(snap: Snapshot, chosen: Sequence[Batch]) -> list[Action]:
    """One warn per idle session, once per driver process (its head is in `warned`)."""
    out: list[Action] = []
    ids = {b.id for b in chosen}
    for idle in snap.idle:
        key = f"idle-session\0{idle.item}\0{idle.since.isoformat()}"
        if idle.batch not in ids or key in snap.warned:
            continue
        what = "archive PR" if idle.closeout else "PR"
        cmd = shlex.join(
            ["fr", "triage", "batch", "focus", idle.batch,
             *(["--closeout"] if idle.closeout else []), *snap.scope_args]
        )  # fmt: skip
        out.append(
            Action("warn", idle.batch,
                   f"{idle.item} is {idle.status}, "
                   f"{'close-out started' if idle.closeout else 'dispatched'} "
                   f"{idle.minutes_since} min ago, with no {what}; focus it: {cmd}", head=key)
        )  # fmt: skip
    return out


# ------------------------------------------------------------------ checks (R4)


def checks_verdict(
    required: Sequence[Mapping[str, Any]], all_checks: Mapping[str, int], *, ci_none: bool
) -> tuple[ChecksVerdict, tuple[str, ...]]:
    """R4: the required checks when the branch has any, else all checks; a repo
    whose services say `ci none` is green on non-draft alone.

    *required* is `GhClient.pr_required_checks`; *all_checks* is the collected
    `PullRequest.checks` counts (`pass`, `fail`, `pending`). `SKIPPED` and
    `NEUTRAL` read as passed, a cancelled check as pending (`fr.checkstate`, spec
    2026-11-24-ci-economy R3). No check reported at all is `pending`, never green: a
    head the driver just pushed, or a PR just readied, has no check registered yet
    (review rg-4); only a `ci none` repo merges without one.
    """
    if ci_none:
        return "green", ()
    if required:
        verdicts = [(bucket_verdict(c.get("bucket")), str(c.get("name"))) for c in required]
        failing = tuple(sorted(name for v, name in verdicts if v == "fail"))
        if failing:
            return "failing", failing
        pending = tuple(sorted(name for v, name in verdicts if v == "pending"))
        return ("pending", pending) if pending else ("green", ())
    if all_checks.get("fail", 0):
        return "failing", (f"{all_checks['fail']} failing check(s)",)
    if all_checks.get("pending", 0):
        return "pending", (f"{all_checks['pending']} pending check(s)",)
    if not all_checks.get("pass", 0):
        return "pending", ("no check reported yet",)
    return "green", ()


def _stale_closeout(batch: Batch, event: CloseoutEvent, snap: Snapshot) -> Action | None:
    """A close-out recorded but, it seems, never started (gh#1025): the event is older
    than `STALE_CLOSEOUT`, the runner holds no tab for it and no archive PR names it.
    A driver killed between the record (gh#883) and the tab leaves exactly this, and
    the batch would read `closing` forever. Said once; the operator decides."""
    if snap.now - event.at < STALE_CLOSEOUT:
        return None
    item = event_item_id(snap.repos.get(batch.id, ""), batch.id, event)
    if item in snap.existing:
        return None
    key = f"stale-closeout\0{batch.id}\0{event.at.isoformat()}"
    if key in snap.warned:
        return None
    since = event.at.strftime("%Y-%m-%dT%H:%M")
    pickup = f"--run {event.run}" if event.run else f"--branch {recorded_branch(batch)}"
    return Action(
        "warn", batch.id,
        f"close-out {item} was recorded at {since}Z but no runner holds it and no archive "
        f"PR names it; run it by hand: `fr pickup {pickup}`",
        head=key,
    )  # fmt: skip


def closeout_due(
    *, released: bool, merged_at: datetime | None, now: datetime, queued: bool = False
) -> bool:
    """§B step 2: the release commit that follows the merge is on the base branch,
    or ten minutes passed since the merge with none. An unknown merge time is not
    yet due (review rg-9): the caller supplies when it first saw the merge.

    *queued* (a `queue_land` of its repo names the batch) is due at once: the queue landed
    it and ran the repo's `post_merge`, and a release follows on the queue's own terms
    (a train's, or the workflow's), so waiting for one only costs the fallback. The same
    value gates the repo's `post_merge`, which the queue's landing normally ran already."""
    if released or queued:
        return True
    return merged_at is not None and now - merged_at >= CLOSEOUT_FALLBACK


# ---------------------------------------------------------- close-out (§C)


def closeout_item_id(repo: str, batch_id: str) -> str:
    """`<OWNER>/<REPO>/run/closeout-<batch-id>`: unit `run`, one per batch.

    Spelled here like `batch_item_id`: `fr.triage` never imports `fr_dispatch`.
    """
    return f"{repo}/run/closeout-{batch_id}"


COLLECTED_PREFIX = "chore/closeout-"
_COLLECTED = re.compile(r"^chore/closeout-(\d{4}-\d{2}-\d{2})-(\d+)$")


def collected_name(branch: str) -> str | None:
    """`closeout-<YYYY-MM-DD>-<n>` for a collected close-out's branch, the name of its
    work item; None for any other head (a per-batch close-out's)."""
    return branch.removeprefix("chore/") if _COLLECTED.fullmatch(branch) else None


def collected_item_id(repo: str, name: str) -> str:
    """`<OWNER>/<REPO>/run/closeout-<date>-<n>`: unit `run`, one per collected close-out."""
    return f"{repo}/run/{name}"


def event_item_id(repo: str, batch_id: str, event: CloseoutEvent) -> str:
    """The work item a batch's close-out event started: the collected close-out's when its
    `archive` is a collected branch (R15), else the batch's own."""
    name = collected_name(event.archive or "")
    return collected_item_id(repo, name) if name else closeout_item_id(repo, batch_id)


def marker_of(branch: str, closeouts: Iterable[CollectedCloseout]) -> CollectedCloseout | None:
    """The start marker of the collected close-out on *branch*, if one was recorded."""
    return next((c for c in closeouts if c.branch == branch), None)


def closeout_of(batch: Batch, closeouts: Iterable[CollectedCloseout]) -> CloseoutEvent | None:
    """The batch's close-out, as owed-ness reads it: its latest `closeout` event, unless
    that event names a collected close-out whose PR was closed unmerged (R15, p6-r5):
    then the batch is owed a close-out again. An event recorded as `archived` is final
    whatever its branch's PR became, so it is never adopted twice (super-fr#2383 R1)."""
    event = closeout_event(batch)
    if event is None or event.archived is not None or collected_name(event.archive or "") is None:
        return event
    marker = marker_of(event.archive or "", closeouts)
    return None if marker is not None and marker.closed and not marker.merged else event


def _collected_marker_of(
    batch: Batch, closeouts: Iterable[CollectedCloseout]
) -> CollectedCloseout | None:
    """The start marker of the collected close-out *batch*'s close-out event names."""
    event = closeout_event(batch)
    if event is None or collected_name(event.archive or "") is None:
        return None
    return marker_of(event.archive or "", closeouts)


def closeout_hold(batch: Batch) -> CloseoutHoldEvent | None:
    """The batch's `closeout_hold` since its last dispatch with no close-out after it: the
    driver's in-process close-out tries it again only once the feature's inputs changed; a
    refusal, on each pass that reads the repo (`batch_closeout.quiet_closeout`)."""
    for event in reversed(batch.events):
        if isinstance(event, (DispatchEvent, CloseoutEvent)):
            return None
        if isinstance(event, CloseoutHoldEvent):
            return event
    return None


def collected_under_way(repo: str, closeouts: Iterable[CollectedCloseout]) -> bool:
    """R15: a collected close-out of *repo* was started (its marker) and has not ended
    (merged, or closed with no archive): the next one, and a placement move, wait for it."""
    return any(c.repo == repo and not c.merged and not c.closed for c in closeouts)


def wave_group(prefix: str, wave: int | None) -> str:
    """The runner group (a herdr workspace) a wave's sessions open in."""
    if not prefix.strip():
        raise ValueError("the workspace prefix must not be blank")
    return f"{prefix}-wave-{wave}" if wave is not None else f"{prefix}-no-wave"


def find_run(cursors: Iterable[object], branch: str) -> tuple[str, str | None] | None:
    """The run id (and plan slug, if one was emitted) of the cursor whose `branch` is
    *branch*, from the parsed `docs/fr/runs/*.yaml` documents; None when no
    cursor names it (a debug batch, or a run that left none)."""
    for doc in cursors:
        if not isinstance(doc, Mapping) or doc.get("branch") != branch:
            continue
        run = doc.get("run")
        if not isinstance(run, str) or not run:
            continue
        plans = emitted_in(doc, "plan")
        return run, PurePosixPath(plans[-1]).name if plans else None
    return None


def housekeeping_branch(branch: str, run: str | None, plan: str | None) -> str:
    """The branch the close-out pushes its archive PR from — the naming of
    `fr.run.closeout` (`chore/archive-<plan>`, `chore/closeout-<run>`,
    `chore/closeout-<branch with / as ->`)."""
    if run is not None:
        return f"chore/archive-{plan}" if plan else f"chore/closeout-{run}"
    return f"chore/closeout-{branch.replace('/', '-')}"


def attributed(pr: LivePr, batch: Batch, event: CloseoutEvent) -> bool:
    """Whether archive PR *pr* belongs to *batch*'s close-out (§B step 3).

    Its head alone attributes it only when the head is `chore/closeout-<batch branch
    with / as ->`, a name no other batch can produce. Any other `chore/archive-*` or
    `chore/closeout-*` head (`chore/archive-<plan>`, `chore/closeout-<run-id>`) must
    also change the batch's run file or its plan journal (review rg-12). Neither
    attributes a PR that is not `trusted`: a fork or a foreign author can choose
    both the head name and the files (gh#936). A trusted PR on the event's own collected
    `archive` head (`chore/closeout-<date>-<n>`, a name only that close-out produces) is
    the batch's: its one PR names every member, a batch with no run included (§D)."""
    if not pr.trusted:
        return False
    if collected_name(event.archive or "") is not None and pr.head_ref == event.archive:
        return True  # a collected close-out's shared head names every member (§D)
    branch = recorded_branch(batch)
    if pr.head_ref == f"chore/closeout-{branch.replace('/', '-')}":
        return True
    if not pr.head_ref.startswith(ARCHIVE_PREFIXES):
        return False
    archive = event.archive or ""
    plan = archive.removeprefix("chore/archive-") if archive.startswith("chore/archive-") else ""
    for f in pr.files:
        if event.run and (f == repo_rel("run", event.run) or f.endswith(f"/{event.run}.yaml")):
            return True
        if plan and f.startswith(JOURNAL_DIRS) and PurePosixPath(f).stem == plan:
            return True
    return False


def is_archived(added: Iterable[str], live: Callable[[str], bool]) -> bool:
    """Whether a merged batch's close-out has already happened: its merge commit
    *added* at least one run artifact (`RUN_ARTIFACT_DIRS`), and none of those is
    *live* on the default branch any more. No added artifact is no evidence, so
    the close-out stays owed."""
    mine = [p for p in added if p.startswith(RUN_ARTIFACT_DIRS)]
    return bool(mine) and not any(live(p) for p in mine)


def default_selection(batches: Iterable[Batch]) -> frozenset[str]:
    """The batch ids a drive acts on when none is named: every batch with a wave, else
    all. The one rule `fr triage batch drive` and the board's hints both read."""
    every = list(batches)
    waved = [b for b in every if b.wave is not None]
    return frozenset(b.id for b in (waved or every))


def closeout_event(batch: Batch) -> CloseoutEvent | None:
    """The batch's close-out event, if it has one."""
    for e in reversed(batch.events):
        if isinstance(e, CloseoutEvent):
            return e
    return None


def finished_waves(batches: Iterable[Batch], stages: Mapping[str, str]) -> frozenset[str]:
    """The wave keys (`str(batch.wave)`) whose every batch is terminal: derived stage
    `cancelled`, `abandoned`, `obsolete` or `left-scope`, or a close-out event whose
    `archived` is set. *stages* maps batch id to its derived stage. A batch with no wave never
    makes one, and a wave with a batch that is not terminal (a merged one still owed its
    archive, say) is not finished. The board, the history page and the driver all read this
    one predicate."""
    wave_ok: dict[str, bool] = {}
    for b in batches:
        if b.wave is None:
            continue
        event = closeout_event(b)
        terminal = stages.get(b.id) in {"cancelled", "abandoned", "obsolete", "left-scope"} or (
            event is not None and event.archived is not None
        )
        key = str(b.wave)
        wave_ok[key] = wave_ok.get(key, True) and terminal
    return frozenset(k for k, ok in wave_ok.items() if ok)


def is_finished(batch: Batch, stage: BatchStage, archives: Sequence[LivePr]) -> bool:
    """Whether *batch* is finished: landed, with a close-out event whose `archived`
    is set (the driver merged its archive PR), or an attributed archive PR in
    `archives` that is MERGED. One reading for the archive step and the close step."""
    event = closeout_event(batch)
    if event is None or stage not in LANDED:
        return False
    if event.archived is not None:
        return True
    return any(p.state == "MERGED" and attributed(p, batch, event) for p in archives)


def unfinished_waves(snap: Snapshot) -> frozenset[str]:
    """The wave keys (`str(batch.wave)`) of the state file that `snap.finished` does not
    hold: what the next pass compares against (triage-dedupe R10). `finished` is
    `finished_waves`, the one predicate the board, the history page and the driver read."""
    return frozenset(str(b.wave) for b in snap.batches if b.wave is not None) - snap.finished


# ------------------------------------------------------------------ the pass


def _dispatch_key(batch: Batch) -> tuple[int, int, int, int, str]:
    """Wave, then merge order (an explicit `order`), then id; unset sorts last."""
    wave, order = batch.wave, batch.order
    return (wave is None, wave or 0, order is None, order or 0, batch.id)


def start_order(batches: Iterable[Batch], snap: Snapshot) -> list[Batch]:
    """*batches* in the order the driver tries to start them: `_dispatch_key`, with a batch
    whose start failed behind every one that has not, oldest failure first (p1-r12)."""
    failed = snap.failed_starts
    return sorted(batches, key=lambda b: (b.id in failed, failed.get(b.id, snap.now),
                                          _dispatch_key(b)))  # fmt: skip


def _probe_action(bid: str, pr: LivePr) -> Action:
    return Action("conflict-probe", bid, f"PR #{pr.number} reads conflicting at {pr.head[:12]}",
                  pr=pr.number, head=pr.head)  # fmt: skip


def _member_reports(
    entries: Sequence[QueueEntry], snap: Snapshot, repo: str
) -> tuple[list[Action], list[str], list[str]]:
    """A repo's pr-open batches before the queue takes them (R22), by `batch_readiness` over
    the queue's own snapshot (R4): failing is a red `warn` wherever it sits; unapproved is
    *awaiting* (an unapproved draft is no member); approved but held (`readiness.held_why`) is
    *awaiting* and `held`. Only what the queue admits is ready."""
    from fr.triage.readiness import batch_readiness, delivered, gated, held_why

    qs = queue_snapshot(snap, repo)
    actions: list[Action] = []
    awaiting: list[str] = []
    ready: list[str] = []
    for entry in entries:
        bid = entry.batch.id
        pr = snap.live.get(bid)
        if pr is None or pr.state != "OPEN":
            continue
        if pr.checks == "failing":  # wherever it sits: reported now, not when it leads
            session = red_session(entry.batch, pr, snap.session_status)
            actions.extend(
                red_actions(bid, pr, delivered(entry.batch, pr, qs), snap.warned, session)
            )
            continue
        r = batch_readiness(entry.batch, qs)
        if r.admits:
            ready.append(bid)
        elif not r.approved:
            awaiting.extend(() if pr.draft else (bid,))
        elif r.kind == "queue-unproven" or not r.delivered.ok or gated(bid, pr, qs):
            awaiting.append(bid)
            actions.append(Action("held", bid, held_why(r, bid, pr, qs), pr=pr.number))
    return actions, awaiting, ready


def _conflict_probes(
    entries: Sequence[QueueEntry], snap: Snapshot, slotted: frozenset[str]
) -> list[Action]:
    """batch-train-truth R17, on the queue: every open batch PR the forge reads as
    conflicting, draft or ready, approved or not, is trial-merged early (`conflict-probe`)
    unless the queue holds it as an entry (*slotted*): the queue's own rebuild and eject
    own those."""
    out: list[Action] = []
    for entry in entries:
        bid = entry.batch.id
        pr = snap.live.get(bid)
        if pr is None or pr.state != "OPEN" or bid in slotted:
            continue
        if conflicting(pr.mergeable, pr.merge_state):
            out.append(_probe_action(bid, pr))
    return out


def _claim_actions(snap: Snapshot, refused: Container[str]) -> list[Action]:
    """The claim writes of a pass, ahead of every other action (§3.F): claims, then
    refreshes, then releases, then the settles of closed issues. A batch outside the
    selection is left alone; one the snapshot does not know (a dropped member's old
    batch) is still released."""
    known = {b.id for b in snap.batches}

    def mine(bid: str) -> bool:
        return snap.selected is None or bid in snap.selected or bid not in known

    out: list[Action] = []
    for kind, owed, why in (
        ("claim", snap.claims_owed, "owed"),
        ("refresh", snap.refresh_owed, "heartbeat due"),
        ("release", snap.releases_owed, "no longer owed"),
        ("settle", snap.settles_owed, "closed"),
    ):
        out.extend(
            Action(kind, bid, why, key=key)  # type: ignore[arg-type]
            for key, bid in owed
            if mine(bid) and snap.repos.get(bid, key.partition("#")[0]) not in refused
        )
    return out


def _gate_actions(batch: Batch, snap: Snapshot, labelled: set[str]) -> list[Action]:
    """R13, R14 for one gated batch: `pr_gates.gate_actions` over its ledger."""
    return gate_actions(batch.id, "", snap.ledgers[batch.id], snap.awaiting_unlabelled, labelled)


def _wave_of(batch: Batch) -> int | None:
    """The wave *batch* was planned in: an old `deferred` or `requeued` event moves it no more
    (gates-and-queue R28)."""
    return batch.wave


def queue_snapshot(
    snap: Snapshot,
    repo: str,
    held: Iterable[str] = (),
    admitted: Iterable[Admitted] = (),
) -> QueueSnapshot:
    """*repo*'s slice of the pass's snapshot, for `fr.triage.wave_queue.plan_queue`: every
    batch of it, as entries only the selected ones that no other scope's claim holds
    (*held*), and the operator entries whose approval was recorded (*admitted*,
    gates-and-queue R29), none of them one a queue already landed."""
    from fr.triage.wave_queue import OtherEntry, QueueConfig, QueueSnapshot, landed_keys

    batches = tuple(b for b in snap.batches if snap.repos.get(b.id) == repo)
    skip = set(held)
    eligible = frozenset(
        b.id for b in batches
        if (snap.selected is None or b.id in snap.selected) and b.id not in skip
    )  # fmt: skip
    records = tuple(r for r in snap.queue_records if r.repo == repo)
    landed = landed_keys(records)
    mine = [a for a in admitted if a.repo == repo and a.key not in landed]
    return QueueSnapshot(
        repo=repo, scope=snap.scope_id or snap.me, now=snap.now, cursors=snap.cursors,
        config=snap.wave_queues.get(repo) or QueueConfig(ci=None),
        batches=batches, stages=snap.stages,
        live={**snap.live, **{a.key: a.pr for a in mine}},
        approvals={**snap.approvals, **snap.operator_approvals.get(repo, {})},
        records=records, cursor_details=snap.cursor_details,
        base=snap.bases.get(repo, ""),
        slots=snap.queue_slots, default=snap.queue_defaults.get(repo, ""),
        conflicts=snap.queue_conflicts, trials=snap.queue_trials, eligible=eligible,
        sessions=snap.session_status, head_changed=snap.head_changed,
        others=tuple(OtherEntry(a.key, a.pr.number, a.at) for a in mine),
        warned=snap.warned, scope_args=snap.scope_args, released=snap.queue_released,
        method=snap.queue_methods.get(repo, ""), leads=snap.queue_leads.get(repo, {}),
        carries=_carries(snap, repo, mine), pending_operator=snap.queue_pending.get(repo, {}),
        removed=snap.queue_removed.get(repo, frozenset()),
        refused_operator=snap.queue_refused.get(repo, {}),
        gated_merged=snap.gated_merged.get(repo, ()), gated_unread=snap.gated_unread.get(repo, ""),
        final_envs=snap.final_envs.get(repo), envs_unread=snap.envs_unread.get(repo, ""),
        refused_build=snap.refused_builds.get(repo),
        enforcement=snap.queue_enforcement.get(repo, Enforcement()),
        enforcement_since=snap.enforcement_since.get(repo),
    )  # fmt: skip


def _carries(
    snap: Snapshot, repo: str, admitted: Sequence[Admitted]
) -> dict[str, tuple[str, ...] | None]:
    """*repo*'s carries by entry key: its batches', and each admitted non-batch entry's by
    the head it is built at (wave-queue-gaps R4, R6; review p1-r4). In a repo whose heads
    were read, a head the read missed is None, held as unread (R5, l-errors-r3); a repo not
    read (R1's mode off) knows nothing of them, as before R4."""
    if repo not in snap.queue_head_carries:
        return dict(snap.queue_carries.get(repo, {}))
    heads = snap.queue_head_carries[repo]
    return {**snap.queue_carries.get(repo, {}),
            **{a.key: heads.get(a.pr.head) for a in admitted}}  # fmt: skip


def _queue_plans(
    snap: Snapshot,
    held: Iterable[str],
    admitted: Sequence[Admitted],
    refused: Mapping[str, str],
) -> list[QueuePlan]:
    """One wave-queue plan per repo the queue drives, in repo order."""
    if not snap.wave_queues:
        return []
    from fr.triage.wave_queue import plan_queue

    return [plan_queue(queue_snapshot(snap, repo, held, admitted))
            for repo in sorted(snap.wave_queues) if repo not in refused]  # fmt: skip


def drive_pass(snap: Snapshot) -> Pass:
    """One pass: report foreign PRs, plan the queue and the close-outs, archive, dispatch,
    close sessions, then report duplicate candidates of newly finished waves — in that
    order. A landing the queue makes frees its slots on a LATER pass (the executor runs
    after the plan), never the pass that made it."""
    from fr.triage.placement_gate import blocked_dependencies, placement_needs, refused_repos
    from fr.triage.wave_queue import queue_landed_by_repo

    # R30/D27: a repo whose placement or release mode prevents work is refused once, here,
    # and everything below leaves its claims, batches, ledgers, sessions and queue alone.
    refused = refused_repos(snap)
    actions = _claim_actions(snap, refused)
    stages = dict(snap.stages)
    chosen = tuple(b for b in snap.batches if snap.selected is None or b.id in snap.selected)

    # -1. A batch with a member another scope holds is left alone this pass (R6): one
    # `held` action, and no merge, update, close-out, archive or dispatch below.
    held_ids: set[str] = set()
    held_by: list[tuple[str, tuple[str, ...]]] = []
    for batch in snap.batches:
        members = held_members(batch.ids, snap.held)
        if not members:
            continue
        held_ids.add(batch.id)
        if batch in chosen and stages.get(batch.id) not in (
            "cancelled",
            "abandoned",
            "obsolete",
            "left-scope",
        ):
            held_by.append((batch.id, tuple(sorted({c.signer for _, c in members}))))
            detail = "; ".join(held_line(k, c, snap.now) for k, c in members)
            actions.append(Action("held", batch.id, detail))

    # -1a. R30/D27: a repo whose placement or release mode prevents work is one Need;
    # its batches are left alone and its queue is not planned.
    held_ids |= {b.id for b in snap.batches if snap.repos.get(b.id) in refused}
    placed = placement_needs(snap, refused, chosen)
    dependencies = blocked_dependencies(snap, refused, chosen)
    held_ids.update(a.batch for a in dependencies)
    placed.extend(dependencies)
    actions.extend(placed)

    # 0. Report a PR on a batch branch that is not the batch's, once (gh#936). It
    # never reaches the queue, so it is never merged.
    for batch in chosen:
        for found in snap.foreign.get(batch.id, ()):
            if found.key not in snap.warned:
                actions.append(
                    Action("foreign", batch.id,
                           f"PR #{found.pr.number} on {found.pr.head_ref} is not this batch's: "
                           f"{found.reason}; it is never merged", pr=found.pr.number,
                           head=found.key)
                )  # fmt: skip

    # 1. Report the pr-open batches the queue will not take yet (failing, unapproved, held
    # by a gate), in the stable dispatch order. The merge itself is the queue's, below,
    # once step 3 has said which non-batch PRs its trust rules admit (R22, R32).
    by_repo: dict[str, list[QueueEntry]] = {}
    for entry in sorted(snap.queue, key=lambda e: _dispatch_key(e.batch)):
        bid = entry.batch.id
        if (snap.selected is not None and bid not in snap.selected) or bid in held_ids:
            continue
        by_repo.setdefault(snap.repos.get(bid, ""), []).append(entry)
    awaiting: list[str] = []
    ready_members: list[str] = []
    for repo in sorted(by_repo):
        reports, waits, ok = _member_reports(by_repo[repo], snap, repo)
        actions.extend(reports)
        awaiting.extend(waits)
        ready_members.extend(ok)
    admitted: list[Admitted] = []

    # 2. Close out. Recording a close-out that has already finished starts nothing and
    # writes nothing to the forge, so it reads every landed batch, selected or not
    # (gh#990); starting one, or recording one under way, follows the selection.
    closing = gated = closeouts_held = 0
    labelled: set[str] = set()  # issues an awaiting-live action already names this pass
    queued = queue_landed_by_repo(snap.queue_records)
    for batch in snap.batches:
        if stages.get(batch.id) not in LANDED or batch.id in held_ids:
            continue
        if closeout_of(batch, snap.closeouts) is not None:
            continue
        driven_now = snap.selected is None or batch.id in snap.selected
        if batch.id in snap.unverified:
            closing += driven_now
            continue
        # A close-out the driver did not start is recorded once, as an event: every
        # later pass, the board and `batch list` read it (gh#899, gh#900, gh#912).
        if batch.id in snap.archived:
            actions.append(Action("adopt", batch.id, "archived on the default branch already",
                                  archived=ARCHIVED_BY_UNKNOWN_PR))  # fmt: skip
            continue
        hand = snap.adopted.get(batch.id)
        if hand is not None and hand.state == "MERGED":
            actions.append(Action("adopt", batch.id, f"close-out PR #{hand.number} merged",
                                  pr=hand.number, archived=hand.number))  # fmt: skip
            continue
        if not driven_now:
            continue
        due = closeout_due(
            released=batch.id in snap.released,
            merged_at=snap.merged_at.get(batch.id),
            now=snap.now,
            queued=batch.id in queued.get(snap.repos.get(batch.id, ""), frozenset()),
        )
        owed = not any(e.kind == "post_merge" for e in batch.events)
        item = closeout_item_id(snap.repos.get(batch.id, ""), batch.id)
        if (
            due
            and hand is None
            and owed
            and item not in snap.existing  # a live close-out tab ran it before it started
            and snap.repos.get(batch.id) in snap.post_merge_repos
        ):
            # p4-r2: at merge (once its release commit landed, or the fallback), gated or
            # not, and always ahead of the batch's close-out, which never runs it itself.
            actions.append(Action("post-merge", batch.id, "run the repo's post_merge"))
        if batch.id in snap.ledger_unknown:  # p4-r1: unknown is not ungated
            closing += 1
            actions.append(Action("ledger-unread", batch.id, "its merged PR's labels were not "
                                  "read, so whether a gate holds it is unknown; no close-out "
                                  "until they are"))  # fmt: skip
            continue
        if is_gated(batch, snap):  # R13: held by a post-merge gate, never closed out
            gated += 1
            actions.extend(_gate_actions(batch, snap, labelled))
            continue
        # R8, R9: one in-process write to the placement branch. The engine serves only a repo
        # off the product branch (gates-and-queue R30): a `repo` one's batches are held above,
        # so the collected close-out session it once started is gone (review p5-r5).
        from fr.triage.batch_closeout import quiet_closeout

        plan, held = quiet_closeout(batch, snap, due)
        actions, closing = actions + plan, closing + 1 - held
        closeouts_held += held
    for loose in snap.loose_ledgers:  # 2026-11-28-tester-gate-auto-pass R1, R3: no batch owns it
        if loose.repo not in refused:
            actions.extend(
                gate_actions("", loose.repo, loose.ledger, snap.awaiting_unlabelled, labelled)
            )

    # 3. Archive.
    archives_blocked = 0
    for batch in chosen:
        event = closeout_event(batch)
        if event is None or stages.get(batch.id) not in LANDED or batch.id in held_ids:
            continue
        if collected_name(event.archive or "") is not None:
            continue  # an old collected close-out: no repo the engine serves has one (R30)
        archives = snap.archives.get(snap.repos.get(batch.id, ""), ())
        mine = [p for p in archives if attributed(p, batch, event)]
        if is_finished(batch, stages[batch.id], archives):
            landed = next((p for p in mine if p.state == "MERGED"), None)
            if event.archived is None and landed is not None:
                # Merged, but not by this driver: recorded once, so `batch list` and
                # every later pass read it from the event (gh#882).
                actions.append(Action("adopt", batch.id, f"archive PR #{landed.number} merged",
                                      pr=landed.number, archived=landed.number))  # fmt: skip
            continue
        if not mine and batch.id in snap.closeout_probed:
            stale = _stale_closeout(batch, event, snap)
            if stale is not None:
                actions.append(stale)
        # A draft is ready too (merge-truth R11): the archive marks it ready, then merges.
        # One the forge reports conflicting is never merged: it is handed back (R12).
        open_ = [p for p in mine if p.state == "OPEN"]
        conflicting = [p for p in open_ if p.mergeable == CONFLICTING]
        ready = [p for p in open_ if p.checks == "green" and p not in conflicting]
        default = snap.default_branch.get(snap.repos.get(batch.id, ""), "")
        good = next((p for p in ready if default and not _wrong_base(p, default)), None)
        if good is None and ready and default:
            # Merged only into the default branch, as the export (gh#1004, p4-r15): only
            # the operator can retarget it, so the batch is blocked, and named every pass
            # as a blocked dispatch is. An unknown default proves nothing: it waits.
            archives_blocked += 1
            wrong = ready[0]
            actions.append(
                Action("blocked", batch.id, f"archive PR #{wrong.number} ({wrong.head_ref}) "
                       f"{_wrong_base(wrong, default)}; it is never merged", pr=wrong.number)
            )  # fmt: skip
            continue
        spent = [p for p in conflicting if _held_archive_conflict(batch, p.head)]
        if good is None and spent:
            # Its hand-backs are spent (R12): only the operator can resolve it, so the
            # batch is blocked, and named every pass as a blocked dispatch is.
            archives_blocked += 1
            p = spent[0]
            actions.append(
                Action("blocked", batch.id, f"{ARCHIVE_WAIT} #{p.number} ({p.head_ref}) "
                       "conflicts and its hand-backs are spent; resolve it", pr=p.number)
            )  # fmt: skip
            continue
        closing += 1  # gates-and-queue R29: an archive PR is no queue entry; it is not merged
        for p in conflicting:
            actions.append(
                Action("archive-conflict", batch.id, f"{ARCHIVE_WAIT} #{p.number} "
                       f"({p.head_ref}) conflicts with the default branch", pr=p.number,
                       head=p.head, branch=p.head_ref)
            )  # fmt: skip
        # merge-truth R9: every other attributed open one is named with what it waits on,
        # every pass (no head, so never deduplicated). A status line, never a Need.
        for p in open_:
            if p not in conflicting and p.checks != "green":
                actions.append(
                    Action("warn", batch.id, f"{ARCHIVE_WAIT} #{p.number}: checks {p.checks}",
                           pr=p.number)
                )  # fmt: skip

    # 3a. Report idle sessions (driver-sessions R7). A warn never moves the summary.
    actions.extend(_idle_actions(snap, chosen))

    # 3b. (The per-wave state export is gone: a scope's state is its branch, R16.)

    # 3c. The one non-batch entry (gates-and-queue R29): a PR `fr triage queue add` put in,
    # its `approved-fr` recorded on the queue's events (wave-queue-gaps R12).
    for repo in sorted(snap.queue_operator.keys() - refused.keys()):
        admitted.extend(Admitted(repo, pr, at=at) for pr, at in snap.queue_operator[repo])

    # 3d. The wave merge queue: every merge the driver makes is an entry of it (R22, R32).
    from fr.triage.queue_reports import queue_reports

    queues = _queue_plans(snap, held_ids, admitted, refused)
    for qplan in queues:
        actions.extend(queue_reports(qplan))
    slotted = frozenset(k for q in queues for k in q.entries)
    for repo in sorted(by_repo):
        # R36a: a waiting PR's conflict is shown on its line, never handed back while it waits
        actions.extend(
            _conflict_probes(by_repo[repo], snap, slotted | {k for q in queues for k in q.waiting})
        )

    # 4. Dispatch, while both limits have room (batch-worker-capacity R1-R3, R8): the
    # outstanding one counts the drive's selection, the worker one every active worker.
    from fr.triage import drive_limits
    from fr.triage.wave_queue import operator_work

    waiting = {k for q in queues for k in q.waiting}
    waiting.update(bid for bid, repo in snap.repos.items() if repo in refused)
    outstanding = drive_limits.outstanding(snap, stages, waiting)
    workers = drive_limits.workers_of(snap, stages)
    before = (dict(outstanding), dict(workers))
    driven = {b.id for b in chosen}
    # A refused repo is operator work, not a reason to poll forever.
    in_flight = {b for b in driven
                 if stages.get(b) in IN_FLIGHT and snap.repos.get(b) not in refused}  # fmt: skip
    queue_needs = sum(a.kind == "queue-need" for q in queues for a in q.actions)
    pending, blocked = 0, archives_blocked + closeouts_held + queue_needs + len(placed)
    requests = {r: v for r, v in snap.queue_pending.items() if r not in refused}
    pending += operator_work(requests, queues)
    owing = [a for a in owed_actions(snap) if (a.repo or snap.repos.get(a.batch)) not in refused]
    actions.extend(owing)
    pending += len(owing)
    # belt and braces: a ci-rerun's batch is already in flight or closing, which keeps the pass
    # from done and stalled; counting the re-run too keeps that true if either ever changes
    pending += sum(a.kind == "ci-rerun" for a in actions)
    for batch in start_order(chosen, snap):
        if stages.get(batch.id) != "proposed" or batch.id in held_ids:
            continue
        if batch.id in snap.awaiting:
            # No work, so not pending either: it never keeps a drive alive.
            actions.append(Action("held", batch.id, AWAITING_LIVE_HOLD))
            continue
        if batch.id in snap.rejected:
            # Before the dependency and cap checks, so it is never reported as waiting.
            blocked += 1
            actions.append(Action("blocked", batch.id, snap.rejected[batch.id]))
            continue
        if (gate := pass_gate(batch, snap)) is not None:  # R1-R6: held before the cap counts it
            kind, why = gate
            blocked, pending = blocked + (kind == "blocked"), pending + (kind != "blocked")
            if kind != "waiting":
                actions.append(Action(kind, batch.id, why))
            continue
        if batch.id in snap.refused:
            pending += 1
            actions.append(Action("held", batch.id, snap.refused[batch.id]))
            continue
        limit = drive_limits.hold(outstanding, workers, max_inflight=snap.max_inflight,
                                  max_workers=snap.max_workers or snap.max_inflight)  # fmt: skip
        if limit is not None:  # pending: a worker outside the selection still holds it (gh#913)
            pending += 1
            actions.append(Action("held", batch.id, limit))
            continue
        if snap.dispatch_held is not None:
            pending += 1
            actions.append(Action("held", batch.id, snap.dispatch_held))
            continue
        outstanding[batch.id] = workers[batch.id] = drive_limits.JUST_STARTED
        in_flight.add(batch.id)
        actions.append(
            Action("dispatch", batch.id, f"wave {batch.wave if batch.wave is not None else '-'}")
        )

    # 5. Close the sessions of finished batches. Never work remaining (R10): the
    # summary does not see it.
    if snap.close_sessions:
        by_id = {b.id: b for b in snap.batches}

        def finished(bid: str) -> bool:
            b = by_id.get(bid)
            repo = snap.repos.get(bid, "")
            return b is not None and is_finished(
                b, stages.get(bid, "proposed"), snap.archives.get(repo, ())
            )

        collected_done: set[str] = set()  # gh#1494: each collected session closes once
        for batch in chosen:
            repo = snap.repos.get(batch.id, "")
            if repo in refused or not finished(batch.id):
                continue
            items = [batch_item_id(repo, batch.id), closeout_item_id(repo, batch.id)]
            items += [item for item, _ in fresh_sessions(repo, batch)]
            # gh#1494: the collected close-out's session, once its PR merged and every
            # batch it planned or carried is finished (a held one keeps it open).
            carrier = _collected_marker_of(batch, snap.closeouts)
            carried = {*carrier.planned, *carrier.members} if carrier is not None else set()
            if (carrier is not None and carrier.merged and carrier.item not in collected_done
                    and all(finished(b) for b in carried)):  # fmt: skip
                collected_done.add(carrier.item)
                items.append(carrier.item)
            live = tuple(i for i in items if i in snap.sessions)
            if live:
                actions.append(Action("close", batch.id, f"sessions {', '.join(live)}", items=live))

    # 6. Report duplicate candidates once per wave observed going unfinished -> finished
    # (R10). Never inferred from a planned action: an archive merge may still fail.
    if snap.duplicate_groups > 0:
        n = snap.duplicate_groups
        groups = f"{n} duplicate candidate {'group' if n == 1 else 'groups'}"
        for wave in sorted(snap.finished & (snap.unfinished_waves or frozenset()), key=int):
            actions.append(
                Action("dedupe", "", f"{groups} after wave {wave} finished; run "
                       f"`{snap.dedupe_command}` to judge them")
            )  # fmt: skip

    merged = sum(1 for b in driven if stages.get(b) in LANDED)
    return Pass(
        actions=tuple(actions),
        summary=Summary(
            in_flight=len(in_flight),
            merged=merged,
            pending=pending,
            closing=closing,
            blocked=blocked,
            queued=sum(len(q.waiting) for q in queues),
            held=len(held_by),
            gated=gated,
        ),
        outstanding=before[0],
        workers=before[1],
        in_flight=frozenset(in_flight),
        awaiting=frozenset(awaiting),
        ready=frozenset(ready_members),
        admitted={a.key: a for a in admitted},
        held_by=tuple(held_by),
        queues=tuple(queues),
    )


# --------------------------------------------------------------- lines (R13)


def action_line(action: Action, outcome: str | None = None) -> str:
    """The one line an action prints, in plan mode (*outcome* None) and when acted:
    the same words in `--once` and loop mode."""
    if action.kind == "dedupe":  # names no batch
        return f"dedupe: {outcome or action.detail}"
    if action.kind in ("claim", "refresh", "release", "settle"):
        where = f" ({action.batch})" if action.batch else ""
        return f"{action.kind} {action.key}{where}: {outcome or action.detail}"
    if action.wave is not None:
        return f"{action.kind} wave {action.wave} {action.batch}: {outcome or action.detail}"
    if not action.batch and action.repo:  # a merged PR outside every batch
        return f"{action.kind} {action.repo}: {outcome or action.detail}"
    return f"{action.kind} {action.batch}: {outcome or action.detail}"


def summary_line(summary: Summary, breakdown: str = "") -> str:
    """The counts, the in-flight one with *breakdown*, what its sessions do (wait-alerts R3)."""
    flight = f"in flight {summary.in_flight}" + (f" ({breakdown})" if breakdown else "")
    line = (
        f"{flight}, merged {summary.merged}, pending {summary.pending}, closing {summary.closing}"
    )
    if summary.queued:
        line += f", queued {summary.queued}"
    if summary.blocked:
        line += f", blocked {summary.blocked}"
    line += f", held {summary.held}" if summary.held else ""
    return line + (f", gated {summary.gated}" if summary.gated else "")
