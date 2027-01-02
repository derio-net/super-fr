"""The board's pure model (spec 2026-10-05-triage-batch-board §C).

No `fr_dispatch` import: `BoardStatus` is fr's own copy of
`fr_dispatch.protocols.SessionStatus`, the way `batch_item_id` is a copy of
`run_item_id`, and `tests/unit/test_import_direction.py` pins the two equal.

`build_board` is a function of the facts, the judgements, the session statuses and the
driver's live answers (`BoardReads`) it is handed: no clock, no I/O. The hint (R6) asks the
driver itself what it would do (`drive_pass` over `drive_snapshot`) and falls back per column.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Literal

from fr.labels import held_gates, malformed_holds
from fr.triage.approval import unread_why
from fr.triage.batch import (
    BatchStage,
    DependencyState,
    allowed_authors,
    batch_item_id,
    batch_pr,
    batch_repo,
    closeout_state,
    dependency_state,
    dependency_state_at,
    derive_batch_stage,
    distrust,
    last_dispatch,
    last_moved,
)
from fr.triage.batch_drive import (
    ARCHIVE_PREFIXES,
    ARCHIVE_WAIT,
    AWAITING_LIVE_HOLD,
    IdleSession,
    Pass,
    Snapshot,
    attributed,
    checks_verdict,
    closeout_event,
    closeout_item_id,
    default_selection,
    drive_pass,
    finished_waves,
    idle_session,
    owed_since,
)
from fr.triage.batch_drive_types import CONFLICTING, Action, LivePr
from fr.triage.claims import expired, from_issue_claim, held_line, held_map
from fr.triage.components import stamp_text
from fr.triage.drive_limits import Record, held_phrase
from fr.triage.epics import EpicRelationships, UnmetNeed
from fr.triage.handback_rules import conflict_at, held_archive_conflict
from fr.triage.lanes import (
    LaneVerdict,
    gated_pr_lane,
    lane_of,
    live_stops,
    ops_pre_holds,
    uncounted_gates,
    unlisted_gated_prs,
)
from fr.triage.merge_stops import MergeStop, archive_stop_key, live_stop
from fr.triage.mergeability import CONFLICT_HANDED_BACK_HINT, CONFLICT_HINT, conflicting
from fr.triage.model import (
    Batch,
    CancelEvent,
    CloseoutEvent,
    ConflictEvent,
    DispatchEvent,
    Facts,
    Judgements,
    Launch,
    PullRequest,
    QueueBuiltEvent,
    QueueRecord,
    RedHandbackEvent,
)
from fr.triage.prerequisites import landing_hold, pass_gate
from fr.triage.readiness import Readiness, snapshot_readiness
from fr.triage.stage import Stage
from fr.triage.views import (
    Need,
    batch_stages,
    drive_snapshot,
    driver_owns_rerun,
    drivers_rerun,
    needs_by_batch,
    page_now,
    queue_unconfigured,
)
from fr.triage.waits import Wait, wait_of
from fr.triage.wave_queue import (
    QueueView,
    _ejected_head,
    entry_key,
    latest_record,
    queue_line,
    replay,
)
from fr.triage.wave_report import WaveReport, wave_report, without

if TYPE_CHECKING:
    from fr.triage.approval import ApprovalVerdict
    from fr.triage.board_reads import BoardReads
    from fr.triage.gated_merged import GatedInputs

BoardStatus = Literal["working", "blocked", "idle", "done", "unknown", "absent"]
"""One session's live state as the board shows it; `absent` when the runner holds none."""

Column = Literal[
    "proposed",
    "waiting",
    "running",
    "needs-developer",
    "pr-open",
    "needs-reviewer",
    "needs-tester",
    "needs-devops",
    "closing-out",
    "partial",
    "obsolete",
    "done",
]

COLUMN_TITLES: Mapping[Column, str] = {
    "proposed": "Proposed",
    "waiting": "Waiting",
    "running": "Running",
    # The four Needs-you lanes (exit-gates R17): decided from the run cursor and the gate
    # labels (`lanes.lane_of`), never from session status.
    "needs-developer": "Needs you · Developer",
    "pr-open": "PR open",
    "needs-reviewer": "Needs you · Reviewer",
    "needs-tester": "Needs you · Tester",
    "needs-devops": "Needs you · DevOps",
    "closing-out": "Closing out",
    # A merged batch with a member still open, owed its close-out (gh#985): the driver
    # still acts on it, so it is not Done until that close-out is archived.
    "partial": "Partial",
    # A never-dispatched batch with nothing left to do (2026-11-22-triage-hardening R8):
    # the operator retires it with `batch cancel`.
    "obsolete": "Obsolete",
    "done": "Done",
}
"""The columns, left to right (R2): the one ordered table every other read derives from."""

COLUMNS: tuple[Column, ...] = tuple(COLUMN_TITLES)
NEEDS_YOU_COLUMNS: tuple[Column, ...] = (
    "needs-developer", "needs-reviewer", "needs-tester", "needs-devops",
)  # fmt: skip
"""The four Needs-you lanes: the columns that show an owner (2026-11-27-board-session-state R4)."""

_COLUMN_OF_STAGE: Mapping[BatchStage, Column] = {
    "dispatched": "running",
    "pr-open": "pr-open",
    "cancelled": "done",
    "abandoned": "done",
    # The batch's repo left the scope's facts (2026-11-27-closeout-state R6): finished.
    "left-scope": "done",
}
PILL_STAGES: frozenset[BatchStage] = frozenset({"cancelled", "abandoned", "partial", "left-scope"})
# The pill's words where they differ from the stage name; the one place pill text lives.
_PILL_TEXT: Mapping[BatchStage, str] = {"left-scope": "repo left this scope"}
_DEAD: frozenset[DependencyState] = frozenset({"unsatisfiable", "unknown"})

# R6: what the driver's action means for a card, by action kind.
HINT_CI_FAILING = "CI failing"

_ACTION_PHRASES: Mapping[str, str] = {
    "dispatch": "dispatch next",
    "warn": HINT_CI_FAILING,
    "held": "held",
    "adopt": "close-out found; the drive records it",
    "foreign": "foreign PR on its branch",
    "close": "finished; session to close",
    "dedupe": "duplicate candidates to judge",  # names no batch; never a card hint
    # Claim bookkeeping (triage-claims §3.F): what the drive writes before it acts.
    "claim": "claims owed; the drive writes them",
    "refresh": "claims due a refresh",
    "release": "claims to release",
    "settle": "closed issues to settle",
    "archive-conflict": "archive PR conflicts; handed to its close-out",
    "conflict-probe": "conflicting; the drive trial-merges it",  # only a live read plans one
    # The gate ledger (exit-gates R13, R14): a gated batch's first pass and its pass.
    "awaiting-live": "gated: its issues to label fr:awaiting-live",
    "gate-pass": "gate's rows walked; the drive passes it",
    "gate-held": "gate held: its walker or `fr gate pass` settles it",
    "ledger-unread": "gate labels unread; close-out waits",
    "post-merge": "post_merge due",
    "closeout-held": "close-out held: retry it by name",
    "closeout-fr": "close-out due: one write to the placement branch",
    "eject-handback": "eject hand-back owed to its session",
    "ci-rerun": "re-run CI",
}
HintKind = Literal["need", "session", "lane", "waits", "status"]
"""What a card's hint is, given where it is worded and never read from its words (spec
2027-01-batch-wave-operations R19): a `need` or a remedy, which asks a step of the operator; a
blocked `session`; a `lane`'s reason; what it `waits` for; or a `status`, which is no action."""

NEEDS_YOU = "needs you: session blocked"
NEEDS_YOU_ARCHIVE_HELD = "needs you: archive conflict, hand-backs spent"  # merge-truth R12
NEEDS_YOU_MERGE_STOPPED = "needs you: merge stopped"  # gh#987, followed by the reason
# R6's per-column fallbacks.
HINT_QUEUED = "queued"
HINT_NOT_DRIVEN = "not driven"
HINT_RUNNING = "session running, no PR yet"
HINT_DRAFT = "PR draft"
HINT_CI_PENDING = "CI pending"
HINT_REVIEW = "awaiting review"
HINT_ARCHIVE_PENDING = "archive PR pending"
HINT_CLOSEOUT_NOT_RECORDED = "close-out not recorded"
HINT_FINISHED = "finished"
HINT_OBSOLETE = "obsolete: every member closed, retire it with batch cancel"
# A ready PR of a repo whose `.fr/triage.yaml` has no `queue.ci`: the queue holds it.
HINT_QUEUE_UNCONFIGURED = "queue held: add `queue: {ci: push}` to .fr/triage.yaml"


def _idle_hint(idle: IdleSession, collected_at: str) -> str:
    """The card's line for an idle session (driver-sessions R8): since when it was started
    (the runner does not say how long it has been idle), and what is missing. "No PR" is as
    of the last collect, so a PR opened since reads missing until the next one (sr-9): the
    line says when."""
    when_ = stamp_text(collected_at)
    if idle.closeout:
        return f"idle, close-out started {idle.minutes_since} min ago, no archive PR as of {when_}"
    return f"idle, dispatched {idle.minutes_since} min ago, no PR as of {when_}"


def _archive_prs(batch_repo_: str, facts: Facts, ci_none: Collection[str] = ()) -> list[LivePr]:
    """The collected archive PRs of *batch_repo_*, unlinked and linked to an issue
    (merge-truth R10), as the driver's attribution reads them: trusted by the rule
    `attributed()` applies (gh#936), checks by the facts' verdict, green on a repo in
    *ci_none* as the driver judges it."""
    allowed = allowed_authors(batch_repo_, facts)
    out: dict[int, LivePr] = {}
    for p in facts.collected_prs(batch_repo_):
        if not p.head_ref.startswith(ARCHIVE_PREFIXES):
            continue
        if p.number in out:
            continue
        verdict, failing = checks_verdict([], p.checks or {}, ci_none=batch_repo_ in ci_none)
        out[p.number] = LivePr(
            number=p.number, state=p.state, draft=p.is_draft, head=p.head_oid,
            checks=verdict, failing=failing, head_ref=p.head_ref, files=tuple(p.files),
            trusted=distrust(p.author, p.cross_repo, allowed) is None,
            mergeable=p.mergeable or "", url=p.url,
        )  # fmt: skip
    return list(out.values())


def _open_archive(batch: Batch, archives: Sequence[LivePr]) -> LivePr | None:
    """The batch's attributed open archive PR while it closes out (merge-truth R10)."""
    event = closeout_event(batch)
    if event is None or event.archived is not None:
        return None
    return next((p for p in archives if p.state == "OPEN" and attributed(p, batch, event)), None)


def _archive_wait(batch: Batch, archives: Sequence[LivePr]) -> str | None:
    """The card's line for a close-out with an attributed open archive PR (merge-truth
    R10): the PR and what it waits on. None when it has none."""
    p = _open_archive(batch, archives)
    if p is None:
        return None
    if p.mergeable == CONFLICTING:
        wait = "conflicts with the default branch"
    elif p.checks == "green":
        wait = "ready to merge"
    else:
        wait = f"checks {p.checks}"
    return f"{ARCHIVE_WAIT} #{p.number}: {wait}"


def _held_archive(batch: Batch, archives: Sequence[LivePr]) -> str | None:
    """A held archive conflict (merge-truth R12) still at the open archive PR's head:
    the card's needs-you line, else None."""
    held, p = held_archive_conflict(batch), _open_archive(batch, archives)
    if held is None or p is None or p.number != held.pr or p.head != held.head:
        return None
    return f"{NEEDS_YOU_ARCHIVE_HELD} (archive PR #{held.pr})"


# ---------------------------------------------------------------- the model


@dataclass(frozen=True)
class Member:
    key: str
    title: str
    url: str | None
    stage: Stage | Literal["unknown"]


@dataclass(frozen=True)
class PrView:
    number: int
    url: str
    state: str
    draft: bool
    checks: dict[str, int] | None
    mergeable: str | None
    review: str | None
    merged_at: str | None = None


@dataclass(frozen=True)
class QueueEntry:
    """A batch PR's entry in its repo's merge queue (spec 2027-01-batch-wave-operations R9):
    its state (`wave_queue.states`), whether the queue ejected it at the PR's head (the
    replay's, never read from the state's words), and the combination that holds it (slot,
    base, tip) with the time of the entry's last `QueueBuiltEvent`."""

    state: str
    ejected: bool = False
    slot: int | None = None
    base: str = ""
    tip: str = ""
    built_at: datetime | None = None


@dataclass(frozen=True)
class Gates:
    """The post-merge gates that hold a landed batch's own PR, whatever its close-out state
    (spec 2027-01-batch-wave-operations R13): `gated_pr_lane`'s verdict, the instances held by
    the counted labels, and those whose pass label was not counted."""

    lane: LaneVerdict
    held: tuple[str, ...]
    uncounted: tuple[str, ...]


@dataclass(frozen=True)
class Dep:
    batch_id: str
    state: DependencyState


@dataclass(frozen=True)
class Setting:
    """A launch value and whether it came from the repo's default, not the batch."""

    value: str | None
    is_default: bool = False


@dataclass(frozen=True)
class EventRow:
    kind: str
    at: datetime
    detail: str


@dataclass(frozen=True)
class ClaimExpiry:
    """When this scope's earliest claim for a batch expires (R13), and whether it has."""

    at: datetime
    expired: bool


@dataclass(frozen=True)
class HeldIssue:
    """An open issue of the scope that another scope's claim holds (R13)."""

    key: str
    title: str
    url: str | None
    holder: str
    batch: str
    expires: datetime
    expired: bool
    line: str  # `claims.held_line`: the same words the drive and the batch verbs use


_TERMINAL_STAGES: frozenset[BatchStage] = frozenset(
    {"merged", "cancelled", "abandoned", "left-scope"}
)


@dataclass(frozen=True)
class Card:
    batch: Batch
    column: Column
    stage: BatchStage
    pill: str | None
    blocked: bool
    hint: str
    needs_you: bool
    status: BoardStatus | None
    closeout_status: BoardStatus | None
    show_jump: bool
    show_closeout_jump: bool
    hand_closeout: bool
    members: tuple[Member, ...]
    pr: PrView | None
    wave: int | None
    after: tuple[Dep, ...]
    branch: str | None
    reserved_version: str | None
    runner: str | None
    skill: str
    rationale: str
    harness: Setting
    model: Setting
    events: tuple[EventRow, ...]
    claim_expiry: ClaimExpiry | None = None
    # batch-merge-readiness R4-R8: the batch PR's verdict, and the verdicts of the
    # close-out, archive and export PRs about it, from the one plan the board builds
    readiness: Readiness | None = None
    others: tuple[Readiness, ...] = ()
    overlaps: tuple[str, ...] = ()  # plan file overlap sentences (spec 2026-11-25)
    # Who the card waits for (spec 2026-11-27-board-session-state R1): derived after the column
    wait: Wait | None = None
    repo: str | None = None  # the batch's repo: the lane owners a card names are its repo's
    epic_warnings: tuple[UnmetNeed, ...] = ()
    # What Flow reads and the board already computes (spec 2027-01-batch-wave-operations):
    # the lane's verdict, the post-merge gates that hold its PR, whether the run delivered and
    # its step (the position collect stored for the open PR), its queue entry, a repo with no
    # CI, the PR's live merge stop and the board's `awaiting`; whether `gate:ops-pre` holds the
    # open PR (`lanes.ops_pre_holds`) and each malformed hold on the PR with the gate it names;
    # Overview's rows that name it (`views.needs_by_batch`), whether the drive selects it,
    # whether its front session idles on background work, whether a close-out session still
    # owes its archive PR (`batch_drive.owed_since`), and whether a session was handed the
    # open PR's head back
    lane: LaneVerdict | None = None
    ops_pre: bool = False
    bad_holds: tuple[tuple[str, str], ...] = ()
    gates: Gates | None = None
    dispatched: bool = False
    delivered: bool = False
    step: str | None = None
    queue: QueueEntry | None = None
    no_ci: bool = False
    merge_stop: bool = False
    awaiting: bool = False
    needs: tuple[Need, ...] = ()
    driven: bool = True
    background: bool = False
    closing: bool = False
    handed_back: bool = False
    hint_kind: HintKind = "status"
    # What the board itself needs the operator for with no lane (a stopped or held archive, an
    # idle session, the queue's hold, an obsolete batch), in its own words whatever hint won;
    # "" for nothing (spec 2027-01-batch-wave-operations R10)
    own_need: str = ""

    @property
    def front(self) -> Literal["batch", "closeout"]:
        """Whose session the card's pill and Jump speak for (spec 2026-10-12 R6): the
        close-out's once one is live, the batch's otherwise."""
        if self.closeout_status in (None, "absent", "unknown"):
            return "batch"
        return "closeout"

    @property
    def terminal(self) -> bool:
        """Merged (archived or not), cancelled or abandoned, or a close-out that archived
        (R18): the engine's own stage and close-out state, never the column the card sits
        in, so a merged batch still owed its close-out is terminal. An `obsolete` batch is
        not: it waits for the operator's `batch cancel` (2026-11-22-triage-hardening R9), so
        the cutoff never hides it, though `finished_waves` lets the next wave start."""
        return self.stage in _TERMINAL_STAGES or closeout_state(self.batch) == "archived"

    @property
    def active_at(self) -> datetime | None:
        """When the batch's latest event happened; None when it has none."""
        return max((e.at for e in self.events), default=None)


def cutoff_hidden_waves(
    cards: Iterable[Card], rendered_at: datetime, days: int = 30
) -> frozenset[str]:
    """The waves the Batches page's cutoff hides (R18): every batch of the wave is terminal
    and none had an event on or after *days* before *rendered_at*. A wave with any other
    batch shows, and a card with no wave is never part of one. The render marks each card of
    these waves with `data-cutoff-hidden`; the page's script only applies the marker."""
    since = rendered_at - timedelta(days=days)
    quiet: dict[str, bool] = {}
    for card in cards:
        if card.wave is None:
            continue
        key = str(card.wave)
        active = card.active_at
        settled = card.terminal and (active is None or active < since)
        quiet[key] = quiet.get(key, True) and settled
    return frozenset(k for k, ok in quiet.items() if ok)


@dataclass(frozen=True)
class GatedCard:
    """A merged PR still holding a post-merge gate that no batch card speaks for
    (gate-backfill R13): it sits in the Tester or DevOps lane beside the batch cards."""

    repo: str
    number: int
    title: str
    url: str
    reason: str
    batch: str | None = None  # the batch whose PR it is (a closed-out one), if any
    # The gates held by its counted labels, those whose pass label was not counted, and each
    # malformed hold (label, gate): the copy names them without the reason's command.
    held: tuple[str, ...] = ()
    uncounted: tuple[str, ...] = ()
    bad_holds: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class ColumnView:
    key: Column
    title: str
    cards: tuple[Card, ...]
    gated: tuple[GatedCard, ...] = ()
    # A Needs-you column: each of the scope's repos -> the logins that own the lane (R4);
    # empty for every other column
    owners: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class Board:
    scope: str
    collected_at: str
    columns: tuple[ColumnView, ...]
    held: tuple[HeldIssue, ...] = ()
    # R25, R28: each queue repo's line, and the report of every wave its queue ran
    queue_lines: tuple[str, ...] = ()
    wave_reports: tuple[WaveReport, ...] = ()
    others: tuple[Readiness, ...] = ()  # the operator's entries, about no batch (R29)
    # the wave keys (`str(wave)`) every batch of which is terminal (history-page-ux R1)
    finished: frozenset[str] = frozenset()
    # each queue repo's view beside its line, for the counts (2027-01-batch-wave-operations R14)
    queue_views: tuple[QueueView, ...] = ()

    def column(self, key: Column) -> ColumnView:
        return next(c for c in self.columns if c.key == key)

    def card(self, batch_id: str) -> Card:
        return next(card for col in self.columns for card in col.cards if card.batch.id == batch_id)

    @property
    def batch_count(self) -> int:
        return sum(len(c.cards) for c in self.columns)

    @property
    def gated_count(self) -> int:
        return sum(len(c.gated) for c in self.columns)


# ------------------------------------------------------------------ columns


def column_of(
    batch: Batch,
    facts: Facts,
    batches: Sequence[Batch],
    *,
    stop: MergeStop | None = None,
    approval: ApprovalVerdict | None = None,
    driver_reruns: bool = False,
) -> Column:
    """R2's table, from `derive_batch_stage`, `dependency_state` and `closeout_state`; a
    batch `lane_of` places is in that Needs-you lane instead (exit-gates R17). *stop* is
    the batch's live merge stop, *approval* its judged approval (`lane_of`)."""
    stage = derive_batch_stage(batch, facts)
    if stage == "obsolete":
        return "obsolete"
    if stage == "left-scope":
        return "done"
    if not batch.events:
        waiting = any(
            dependency_state(batch, d, batches, facts) != "satisfied" for d in batch.after
        )
        return "waiting" if waiting else "proposed"
    if (lane := lane_of(batch, facts, stop, approval, driver_reruns)) is not None:
        return lane.lane
    if stage in _COLUMN_OF_STAGE:
        return _COLUMN_OF_STAGE[stage]
    if closeout_state(batch) == "archived":
        return "done"
    return "partial" if stage == "partial" else "closing-out"


def jumpable(status: str | None, stage: BatchStage) -> bool:
    """Whether a card offers a Jump command: it has a session, and its batch is not
    `left-scope` (no runner of the scope reaches a departed repo's session)."""
    return status is not None and status != "absent" and stage != "left-scope"


def pill_of(batch: Batch, facts: Facts) -> str | None:
    """`cancelled`, `abandoned`, `partial` or `repo left this scope`: the words a Done card
    carries; else None."""
    stage = derive_batch_stage(batch, facts)
    return _PILL_TEXT.get(stage, stage) if stage in PILL_STAGES else None


# -------------------------------------------------------------------- hints


def _default_plan(
    facts: Facts,
    judgements: Judgements,
    ci_none: Collection[str] = (),
    scope_args: Sequence[str] | None = None,
    final_envs: Mapping[str, Mapping[str, bool] | None] | None = None,
    gated: GatedInputs | None = None,
    reads: BoardReads | None = None,
    limits: Record | None = None,
    now: datetime | None = None,
) -> tuple[Snapshot, Pass]:
    """The snapshot and the pass the drive would make on these facts and the driver's live
    answers (*reads*), selecting what it selects by default, with the limits and workers of
    the last driver on this host (*limits*), else the defaults (R6): built once per board,
    deciding at *now* (`drive_snapshot`)."""
    snapshot = drive_snapshot(
        facts,
        judgements,
        ci_none=ci_none,
        scope_args=scope_args,
        final_envs=final_envs,
        gated=gated,
        reads=reads,
        limits=limits,
        now=now,
    )
    chosen = replace(snapshot, selected=default_selection(judgements.batches))
    return chosen, drive_pass(chosen)


def _others_of(plan: Pass) -> dict[str, tuple[Readiness, ...]]:
    """The plan's verdicts for its operator entries (gates-and-queue R29), under "": an
    operator's PR is about no batch."""
    grouped: dict[str, list[Readiness]] = {}
    for q in plan.queues:
        for r in q.readiness.values():
            if r.entry is not None:
                grouped.setdefault("", []).append(r)
    return {k: tuple(v) for k, v in grouped.items()}


def _first_actions(plan: Pass) -> dict[str, Action]:
    first: dict[str, Action] = {}
    for action in plan.actions:
        first.setdefault(action.batch, action)
    return first


def _in_merge_queue(plan: Pass) -> frozenset[str]:
    """The batches the wave merge queue holds as entries or ready entries (R25)."""
    return frozenset(k for q in plan.queues for k in (*q.entries, *q.waiting))


def _queue_held(verdict: Readiness | None) -> bool:
    return verdict is not None and verdict.kind == "queue-held"


def _only_held(plan: Pass) -> frozenset[str]:
    """The PRs that only their repo's hold stops, by their queue state (triage-board-fixes R3)."""
    views = [q.view for q in plan.queues if q.view is not None and q.view.hold]
    return frozenset(k for v in views for k, state in v.entries if state == f"waiting: {v.hold}")


def _awaiting(snapshot: Snapshot, plan: Pass) -> frozenset[str]:
    return frozenset(
        b for b in plan.awaiting if (pr := snapshot.live.get(b)) and pr.checks == "green"
        and not unread_why(snapshot.approvals.get(b))  # the driver's to read again
    )  # fmt: skip


def first_actions(facts: Facts, judgements: Judgements) -> dict[str, Action]:
    """The first action the driver would take per batch on these facts (R6)."""
    return _first_actions(_default_plan(facts, judgements)[1])


def awaiting_approval(
    facts: Facts, judgements: Judgements, ci_none: Collection[str] = ()
) -> frozenset[str]:
    """The green members the driver holds for the operator's `approved-fr` label
    (`Pass.awaiting`, merge-train-safety R5); a pending one still reads `CI pending`."""
    return _awaiting(*_default_plan(facts, judgements, ci_none))


def action_phrase(action: Action) -> str:
    """One line for what the driver would do with the batch."""
    if action.kind == "blocked":
        return f"blocked: {action.detail}"
    if action.kind == "held" and action.detail == AWAITING_LIVE_HOLD:
        return "held: its members await a live walk"
    if action.kind == "held" and "requires a merge queue" in action.detail:
        return f"held: {action.detail}"
    if action.kind == "held" and landing_hold(action.detail):  # prerequisite-ancestry R12
        return f"held: {action.detail}"
    if action.kind == "held" and (by_limit := held_phrase(action.detail)) is not None:
        return by_limit  # names the limit (batch-worker-capacity R11)
    if action.kind == "warn" and action.detail.startswith(ARCHIVE_WAIT):
        return action.detail  # an archive PR's waiting line, never "CI failing" (R9)
    if action.kind == "warn" and drivers_rerun(action):
        return "CI re-run under way: the driver waits for it"  # triage-board-fixes R2
    return _ACTION_PHRASES[action.kind]


def _red_cover(batch: Batch, action: Action) -> str | None:
    """What the last hand-back at a red PR's head delivered (`session`, or `none` when nobody
    could take it); None when none covers it."""
    if action.kind != "warn" or not action.red:
        return None
    covering = [
        e for e in batch.events
        if isinstance(e, RedHandbackEvent) and (e.pr, e.head) == (action.pr, action.head)
    ]  # fmt: skip
    return covering[-1].delivered if covering else None


def _red_phrase(batch: Batch, action: Action) -> str:
    """The card's line for a red PR (merge-train-safety R11): still in progress while a
    delivered hand-back covers its head, a need when none could take it; "" otherwise."""
    cover = _red_cover(batch, action)
    if cover is None:
        return ""
    return (
        "red: handed back to its session"
        if cover == "session"
        else "needs you: red PR, no session can take it"
    )


def _action_hint(batch: Batch, action: Action, snapshot: Snapshot | None) -> tuple[str, HintKind]:
    """The card's line for what the driver would do, and its kind: a need when it is blocked on
    the operator, a red PR nobody can take and a landing only the operator's step proves
    included."""
    proof = snapshot.proofs.get(batch.id) if snapshot is not None else None
    yours = proof is not None and proof.hold is not None and proof.hold.yours
    unproven = action.kind == "held" and landing_hold(action.detail) and yours
    need = action.kind == "blocked" or unproven or _red_cover(batch, action) == "none"
    return _red_phrase(batch, action) or action_phrase(action), "need" if need else "status"


def dependency_hint(pending: Sequence[str]) -> str:
    """A waiting card's line for the dependencies it waits on (R6's fallback)."""
    return "waits on " + ", ".join(pending)


def lane_hint(lane: LaneVerdict) -> str:
    """A lane card's line: the column's own reason (p5-r5)."""
    return f"needs you: {lane.reason}"


_FALLBACK_KIND: Mapping[Column, HintKind] = {"waiting": "waits", "obsolete": "need"}
"""The kind of a column's `fallback_hint`; any other column's is a status."""


def fallback_hint(
    batch: Batch, column: Column, facts: Facts, batches: Sequence[Batch], *, selected: bool
) -> str:
    """R6's per-column fallback, for a card the driver has nothing to do for."""
    if column == "proposed":
        return HINT_QUEUED if selected else HINT_NOT_DRIVEN
    if column == "waiting":
        pending = [
            d for d in batch.after if dependency_state(batch, d, batches, facts) != "satisfied"
        ]
        return dependency_hint(pending)
    if column == "running":
        return HINT_RUNNING
    if column == "pr-open":
        pr = batch_pr(batch, facts)
        if pr is not None and pr.is_draft:
            return HINT_DRAFT
        if pr is not None and (pr.checks or {}).get("pending", 0) > 0:
            return HINT_CI_PENDING
        return HINT_REVIEW
    if column in ("closing-out", "partial"):
        return HINT_ARCHIVE_PENDING if closeout_event(batch) else HINT_CLOSEOUT_NOT_RECORDED
    if column == "obsolete":
        return HINT_OBSOLETE
    return pill_of(batch, facts) or HINT_FINISHED


# -------------------------------------------------------------------- cards


def _conflicting(batch: Batch, facts: Facts) -> bool:
    pr = batch_pr(batch, facts)
    return pr is not None and conflicting(pr.mergeable, pr.merge_state)


def _members(batch: Batch, facts: Facts) -> tuple[Member, ...]:
    found = {i.key: i for i in facts.issues}
    out = []
    for key in batch.ids:
        issue = found.get(key)
        if issue is not None:
            out.append(Member(key, issue.title, issue.url, issue.stage))
        else:
            out.append(Member(key, key, None, "unknown"))  # no forge URL is guessed
    return tuple(out)


def _setting(own: str | None, default: str | None) -> Setting:
    if own:
        return Setting(own)
    return Setting(default, True) if default else Setting(None)


def _event_row(event: object) -> EventRow:
    if isinstance(event, DispatchEvent):
        parts = [f"runner {event.runner}", f"branch {event.branch}"]
        if event.reserved_version:
            parts.append(f"version {event.reserved_version}")
        return EventRow("dispatch", event.at, " · ".join(parts))
    if isinstance(event, CancelEvent):
        return EventRow("cancel", event.at, event.reason)
    if isinstance(event, CloseoutEvent):
        detail = f"runner {event.runner}"
        if event.archived is not None:
            detail += " · archived"
        return EventRow("closeout", event.at, detail)
    return EventRow(getattr(event, "kind", "event"), event.at, "")  # type: ignore[attr-defined]


def _idle_of(
    batch: Batch,
    facts: Facts,
    repo: str | None,
    status: BoardStatus | None,
    closeout_status: BoardStatus | None,
    now: datetime | None,
    archives: Sequence[LivePr],
) -> IdleSession | None:
    """The batch's idle session by `idle_session`, the driver's own rule, judged at *now*
    (the wall clock: session status is live). None without a clock or a repo."""
    if now is None or repo is None:
        return None
    threshold = facts.config_for(repo).idle_session_minutes
    stage = derive_batch_stage(batch, facts)
    return idle_session(
        batch, repo=repo, closeout=False, status=status, stage=stage,
        archives=archives, now=now, threshold=threshold,
    ) or idle_session(
        batch, repo=repo, closeout=True, status=closeout_status, stage=stage,
        archives=archives, now=now, threshold=threshold,
    )  # fmt: skip


def _handed_back(batch: Batch, head: str) -> bool:
    """Whether the last hand-back since the batch's last dispatch gave *head* to a session."""
    for event in reversed(batch.events):
        if isinstance(event, DispatchEvent):
            return False
        if isinstance(event, RedHandbackEvent | ConflictEvent):
            return event.head == head and event.delivered in ("session", "fresh")
    return False


def _card(
    batch: Batch,
    facts: Facts,
    batches: Sequence[Batch],
    statuses: Mapping[str, BoardStatus],
    actions: Mapping[str, Action],
    selected: frozenset[str],
    stops: Mapping[str, MergeStop],
    claim_expiry: ClaimExpiry | None = None,
    now: datetime | None = None,
    notes: Mapping[str, str] | None = None,
    awaiting: frozenset[str] = frozenset(),
    queued: frozenset[str] = frozenset(),
    ready: frozenset[str] = frozenset(),
    queue_held: Mapping[str, tuple[str, str]] | None = None,
    ci_none: Collection[str] = (),
    verdicts: Mapping[str, Readiness] | None = None,
    others: Mapping[str, tuple[Readiness, ...]] | None = None,
    snapshot: Snapshot | None = None,
    background: Collection[str] = frozenset(),
    only_held: Collection[str] = frozenset(),
    entries: Mapping[str, QueueEntry] | None = None,
    held_prs: Mapping[tuple[str, int], PullRequest] | None = None,
    needs: tuple[Need, ...] = (),
) -> Card:
    stop = stops.get(batch.id)
    merge_stop = stop is not None
    approval = snapshot.approvals.get(batch.id) if snapshot is not None else None
    drivers = batch.id in ready or bool(unread_why(approval))  # the queue's next move
    reruns = driver_owns_rerun(snapshot.live.get(batch.id)) if snapshot is not None else False
    lane = lane_of(batch, facts, stop, approval, reruns)
    column = column_of(batch, facts, batches, stop=stop, approval=approval, driver_reruns=reruns)
    # prerequisite-ancestry p2-r8: a gate that waits (typed obligations), with or without a
    # proof; a card its labels put in waiting gives the gate's reason too (l-docs-accuracy-r4)
    asks = snapshot is not None and column in ("proposed", "waiting")
    gate = pass_gate(batch, snapshot) if asks and snapshot is not None else None
    gated = gate[1] if gate is not None and gate[0] == "waiting" else ""  # `next_up`'s (p2-r24)
    if gated:
        column = "waiting"
    stage = derive_batch_stage(batch, facts)
    deps = tuple(Dep(d, dependency_state(batch, d, batches, facts)) for d in batch.after)
    if gated and snapshot is not None:  # p2-r22: judged as the gate judged it, not by labels
        by_id = {b.id: b for b in batches}
        deps = tuple(
            Dep(d, dependency_state_at(
                batch, d, snapshot.stages.get(d), labels=snapshot.dep_labels.get(d, ()),
                lifecycle=snapshot.dep_lifecycle.get(d, ""), moved=last_moved(by_id.get(d)),
            ))
            for d in batch.after
        )  # fmt: skip
    repo = batch_repo(batch, facts)
    dispatch, closeout = last_dispatch(batch), closeout_event(batch)
    status: BoardStatus | None = None
    if dispatch is not None:
        status = statuses.get(batch_item_id(repo, batch.id), "unknown") if repo else "unknown"
    closeout_status: BoardStatus | None = None
    if closeout is not None and closeout.runner != "hand":
        key = closeout_item_id(repo, batch.id) if repo else ""
        closeout_status = statuses.get(key, "unknown")
    # The lane reads the batch PR's own stop; an archive stop (merge-truth R12) also puts
    # the card in front of the person, through its hint, never through a lane.
    stop = stops.get(batch.id) or stops.get(archive_stop_key(batch.id))
    archives = _archive_prs(repo, facts, ci_none) if repo else []
    idle = _idle_of(batch, facts, repo, status, closeout_status, now, archives)
    held_archive = _held_archive(batch, archives)
    more = list((others or {}).get(batch.id, ()))
    first = actions.get(batch.id)
    red = (  # a red PR's line, or the driver's re-run of it (triage-board-fixes R2)
        _action_hint(batch, first, snapshot)
        if first and (first.kind == "warn" or drivers_rerun(first))
        else None
    )
    live_pr = batch_pr(batch, facts)
    conflict = (
        conflict_at(batch, live_pr.head_oid) if live_pr is not None and live_pr.state == "OPEN"
        else None
    )  # fmt: skip
    handed_back = conflict is not None and conflict.delivered != "held"  # R18
    # triage-board-fixes R3: a PR only the driver's hold stops (its repo's git settings ask)
    # waits for the operator; any other PR of that repo waits for what it always waits for
    config = snapshot.wave_queues.get(repo or "") if snapshot is not None else None
    queue_hold = config.hold if config is not None and batch.id in only_held else ""
    first_need = (
        f"{NEEDS_YOU_MERGE_STOPPED}: {stop.reason}" if stop is not None
        else held_archive if held_archive is not None
        else _idle_hint(idle, facts.collected_at) if idle is not None
        else ""
    )  # fmt: skip
    hold_need = f"needs you: queue held: {queue_hold}" if queue_hold else ""
    own_need = first_need or hold_need
    needs_you = (
        "blocked" in (status, closeout_status) or lane is not None or bool(own_need)
    )  # fmt: skip
    kind: HintKind = "status"
    if "blocked" in (status, closeout_status):
        # A runner that says why (`SessionNotes`, cloud-triage R15) adds its words.
        keys = (batch_item_id(repo, batch.id), closeout_item_id(repo, batch.id)) if repo else ()
        said = [n for key in keys if (n := (notes or {}).get(key))]
        hint, kind = f"{NEEDS_YOU}: {'; '.join(said)}" if said else NEEDS_YOU, "session"
    elif lane is not None and not (lane.lane == "needs-reviewer" and red is not None):
        hint, kind = lane_hint(lane), "lane"  # p5-r5: the column's own reason, always
    elif lane is not None:
        hint, kind = red or ("", "status")  # p5-r4: a red delivered PR is not one to approve
    elif first_need:
        hint, kind = first_need, "need"
    elif (wait := _archive_wait(batch, archives)) is not None:
        hint = wait
    elif held := [d for d in batch.after if d in stops]:
        # The pass plans this batch's dispatch on the dependency merging first; a
        # stopped merge never lands, so it waits on it as the driver does ("held").
        hint, kind = "waits on " + ", ".join(f"{d} (merge stopped)" for d in held), "waits"
    elif handed_back and red is None:
        hint = CONFLICT_HANDED_BACK_HINT  # R18: its conflict went to its session; no approval
    elif batch.id in actions:
        hint, kind = _action_hint(batch, actions[batch.id], snapshot)
    elif hold_need:
        hint, kind = hold_need, "need"
    elif (batch.id in queued or batch.id in ready) and _conflicting(batch, facts):
        hint = CONFLICT_HINT  # R19: the queue still plans it; the card never says ready
    elif (repo or "") in (queue_held or {}) and (batch.id in queued or batch.id in ready):
        # the queue holds this repo: never "merge ready"
        hint, kind = HINT_QUEUE_UNCONFIGURED, "need"
    elif batch.id in queued or drivers or batch.id in awaiting:
        hint = ""  # the verdict leads the card and says it (batch-merge-readiness R7)
    elif config is not None and config.hold and _queue_held((verdicts or {}).get(batch.id)):
        hint = ""  # approved, and stopped by more than the hold: the verdict says it
    elif gated:
        hint, kind = gated, "waits"
    else:
        hint = fallback_hint(batch, column, facts, batches, selected=batch.id in selected)
        kind = _FALLBACK_KIND.get(column, "status")
    pr = batch_pr(batch, facts)
    cursor = (
        pr.cursor if pr is not None and pr.state == "OPEN" and pr.cursor_read == "read" else None
    )
    default = facts.config_for(repo or "").defaults.launch if repo else Launch()
    launch = batch.launch
    # The front session decides rows 8, 9 and 12 of the wait (`Card.front`'s own rule)
    on_closeout = closeout_status not in (None, "absent", "unknown")
    front_key = ""
    if repo:
        front_key = (
            closeout_item_id(repo, batch.id) if on_closeout else batch_item_id(repo, batch.id)
        )
    who = wait_of(
        column=column,
        stage=stage,
        lane=lane,
        needs_you=needs_you,
        front_status=closeout_status if on_closeout else status,
        front_background=front_key in background,
        checks=pr.checks if pr is not None and pr.state == "OPEN" else None,
        has_action=batch.id in actions,
        queued=batch.id in queued,
        ready=drivers,
        awaiting=batch.id in awaiting,
        selected=batch.id in selected,
        deps=tuple(d.state for d in deps),
    )
    return Card(
        batch=batch,
        column=column,
        stage=stage,
        pill=pill_of(batch, facts),
        blocked=column == "waiting" and any(d.state in _DEAD for d in deps),
        hint=hint,
        needs_you=needs_you,
        status=status,
        closeout_status=closeout_status,
        show_jump=jumpable(status, stage),
        show_closeout_jump=jumpable(closeout_status, stage),
        hand_closeout=closeout is not None and closeout.runner == "hand",
        members=_members(batch, facts),
        pr=None
        if pr is None
        else PrView(
            pr.number,
            pr.url,
            pr.state,
            pr.is_draft,
            pr.checks,
            pr.mergeable,
            pr.review,
            pr.merged_at,
        ),  # fmt: skip
        wave=batch.wave,
        after=deps,
        branch=dispatch.branch if dispatch else None,
        reserved_version=dispatch.reserved_version if dispatch else None,
        runner=(dispatch.runner if dispatch else None) or launch.runner or default.runner,
        skill=batch.skill,
        rationale=batch.rationale,
        harness=_setting(launch.harness, default.harness),
        model=_setting(launch.model, default.model),
        events=tuple(sorted((_event_row(e) for e in batch.events), key=lambda e: e.at)),
        claim_expiry=claim_expiry,
        readiness=(verdicts or {}).get(batch.id),
        others=tuple(more),
        wait=who,
        repo=repo,
        lane=lane,
        ops_pre=pr is not None and pr.state == "OPEN" and any(ops_pre_holds(pr)),
        bad_holds=tuple(malformed_holds(pr.labels).items()) if pr is not None else (),
        gates=_landed_gates(pr, held_prs or {}),
        dispatched=dispatch is not None,
        delivered=cursor is not None and cursor.kind == "deliver-done",
        step=cursor.step if cursor is not None else None,
        queue=(entries or {}).get(batch.id),
        no_ci=(repo or "") in ci_none,
        merge_stop=merge_stop,
        awaiting=batch.id in awaiting,
        hint_kind=kind,
        own_need=own_need or (HINT_OBSOLETE if stage == "obsolete" else ""),
        needs=needs,
        driven=batch.id in selected,
        background=front_key in background,
        closing=closeout_status is not None
        and owed_since(batch, closeout=True, stage=stage, archives=archives) is not None,
        handed_back=pr is not None and pr.state == "OPEN" and _handed_back(batch, pr.head_oid),
    )


def _landed_gates(
    pr: PullRequest | None, held: Mapping[tuple[str, int], PullRequest]
) -> Gates | None:
    """The post-merge gates that hold a batch's own merged PR, whatever the batch's stage and
    its close-out state (spec 2027-01-batch-wave-operations R13): `gated_pr_lane` over the PR
    with its counted labels, the collected gate-labelled copy (`Facts.gated_counted`) first,
    else its own, which says too when a pass label was not counted."""
    if pr is None or pr.state != "MERGED":
        return None
    source = held.get((pr.repo.lower(), pr.number))
    if source is None:
        labels = pr.gate_labels()
        source = pr if labels is None else pr.model_copy(update={"labels": labels})
    verdict = gated_pr_lane(source, in_batch=True)
    if verdict is None:
        return None
    return Gates(
        verdict, tuple(sorted(held_gates(source.labels or []))), tuple(uncounted_gates(source))
    )


def _queue_entries(
    plan: Pass, snapshot: Snapshot, judgements: Judgements, batches: Sequence[Batch]
) -> dict[str, QueueEntry]:
    """Each queued PR's `QueueEntry`, from the plan's views and each repo's current record:
    its state, whether the replay ejected it at the PR's live head, and the combination built
    from that head that holds it, with when its entry was last built."""
    by_id = {b.id: b for b in batches}
    out: dict[str, QueueEntry] = {}
    for q in plan.queues:
        if q.view is None:
            continue
        record = latest_record(judgements.queues, snapshot.scope_id or snapshot.me, q.repo)
        rep = replay(record) if record is not None else None
        built = {
            entry_key(e.entry): e.at
            for e in (record.events if record is not None else ())
            if isinstance(e, QueueBuiltEvent)
        }
        for key, state in q.view.entries:
            live = snapshot.live.get(key)
            combo = next(
                (c for c in (rep.combos.values() if rep is not None else ())
                 if key in c.chain and live is not None
                 and c.heads[c.chain.index(key)] == live.head),
                None,
            )  # fmt: skip
            head = _ejected_head(key, rep, by_id) if rep is not None else None
            out[key] = QueueEntry(
                state,
                ejected=bool(head) and live is not None and head == live.head,
                slot=combo.slot if combo else None,
                base=combo.base if combo else "",
                tip=combo.tip if combo else "",
                built_at=built.get(key) if combo else None,
            )
    return out


def _held_issues(facts: Facts, me: str, now: datetime) -> tuple[HeldIssue, ...]:
    titles = {i.key: i for i in facts.issues}
    return tuple(
        HeldIssue(
            key=key,
            title=titles[key].title,
            url=titles[key].url,
            holder=h.signer,
            batch=h.batch,
            expires=h.expires,
            expired=expired(h, now),
            line=held_line(key, h, now),
        )
        for key, h in sorted(held_map(facts, me).items())
    )


def _own_expiries(facts: Facts, me: str, now: datetime) -> dict[str, ClaimExpiry]:
    """The earliest expiry of this scope's claims per batch id."""
    earliest: dict[str, datetime] = {}
    for issue in facts.issues:
        for raw in issue.claims:
            c = from_issue_claim(raw)
            if c.signer == me and (c.batch not in earliest or c.expires < earliest[c.batch]):
                earliest[c.batch] = c.expires
    return {b: ClaimExpiry(at, expired=at <= now) for b, at in earliest.items()}


def _board_stops(
    batches: Sequence[Batch],
    facts: Facts,
    stops: Mapping[str, MergeStop],
    ci_none: Collection[str] = (),
) -> dict[str, MergeStop]:
    """`lanes.live_stops` (the batch PR's stops that still hold), plus each archive stop
    (`archive:<batch>`, merge-truth R12) while the batch's attributed archive PR is open
    at its head."""
    out = live_stops(batches, facts, stops)
    for b in batches:
        key = archive_stop_key(b.id)
        if key in stops and (repo := batch_repo(b, facts)):
            archive = _open_archive(b, _archive_prs(repo, facts, ci_none))
            if archive is not None and (stop := live_stop(stops[key], archive.head)):
                out[key] = stop
    return out


def lane_owners_of(facts: Facts, repo: str, column: Column) -> tuple[str, ...]:
    """The logins *repo*'s `.fr/triage.yaml` names for the Needs-you lane *column*."""
    owners = facts.config_for(repo).lane_owners
    return tuple(getattr(owners, column.removeprefix("needs-")))


def _lane_owners(facts: Facts, column: Column) -> dict[str, tuple[str, ...]]:
    if column not in NEEDS_YOU_COLUMNS:
        return {}
    return {repo: lane_owners_of(facts, repo, column) for repo in facts.collected}


def scope_queues(judgements: Judgements, scope_id: str) -> tuple[QueueRecord, ...]:
    """The queue records of the scope *scope_id* (all of them when it is empty): what the
    Batches page and the History page both build their wave reports from."""
    return tuple(q for q in judgements.queues if not scope_id or q.scope == scope_id)


def build_board(
    facts: Facts,
    judgements: Judgements,
    statuses: Mapping[str, BoardStatus] | None = None,
    *,
    stops: Mapping[str, MergeStop] | None = None,
    me: str | None = None,
    now: datetime | None = None,
    notes: Mapping[str, str] | None = None,
    ci_none: Collection[str] = (),
    scope_args: Sequence[str] | None = None,
    overlaps: Mapping[str, tuple[str, ...]] | None = None,
    background: Collection[str] = frozenset(),
    final_envs: Mapping[str, Mapping[str, bool] | None] | None = None,
    gated: GatedInputs | None = None,
    reads: BoardReads | None = None,
    limits: Record | None = None,
    needs: Sequence[Need] = (),
) -> Board:
    """One card per batch in eleven columns, sorted by wave (none last) then id (R2).
    *stops* are the driver's recorded merge stops (gh#987); one counts only while the
    batch's PR is open at the head it was recorded at. *now* is the wall clock (passed in):
    with it a card whose session sat idle past the repo's `idle_session_minutes` with no PR is
    `needs_you` (R8), and without it the board judges no idleness. *me* is this scope's id:
    with it the board lists the issues other scopes hold and each card's claim expiry
    (triage-claims R13), and *now* marks expired ones. *notes* are blocked sessions'
    notes by item id, from a runner that gives them (cloud-triage R15); a blocked card's
    hint carries its note. *background* are the item ids whose session sits idle while
    background work runs (a `SessionObserver`'s `background`, spec
    2026-11-27-board-session-state R3): it changes a card's wait, never its column or hint.
    *reads* are the driver's live answers
    (`drive_snapshot`): the column, the card and the verdict judge the approval, the red PR
    and the held queue as the driver would (triage-board-fixes R1-R3). *limits* is the last
    driver's record on this host: the plan counts with it (batch-worker-capacity R11). *needs*
    are Overview's rows (`views.needs_you`): each card carries those that name its batch, and
    nothing of the board is decided by them. With no
    *statuses* no session was read: the published copy's board (spec
    2027-01-batch-wave-operations R20)."""
    if me and now is None:
        raise ValueError("build_board needs `now` (the clock is passed in) when given `me`")
    expiries = _own_expiries(facts, me, now) if me and now else {}
    batches = judgements.batches
    snapshot, plan = _default_plan(  # one plan per board (p1-r8)
        facts, judgements, ci_none, scope_args,
        final_envs=final_envs, gated=gated, reads=reads,  # the driver's (p8-r4, t8-b1, R4)
        limits=limits,
        now=page_now(facts, now),  # a collect time it cannot read is shown as written (R5)
    )  # fmt: skip
    actions, awaiting = _first_actions(plan), _awaiting(snapshot, plan)
    queued = _in_merge_queue(plan)
    queue_held = queue_unconfigured(snapshot, facts)
    verdicts = {k: r for q in plan.queues for k, r in q.readiness.items() if r.entry is None}
    for b in batches:  # a repo with no queue block has no queue plan: ask the function itself
        if b.id not in verdicts and (pr := snapshot.live.get(b.id)) and pr.state == "OPEN":
            verdicts[b.id] = snapshot_readiness(snapshot, b)
    others = _others_of(plan)
    only_held = _only_held(plan)
    selected = default_selection(batches)
    live = _board_stops(batches, facts, stops or {}, ci_none)
    entries = _queue_entries(plan, snapshot, judgements, batches)
    held_prs = {(p.repo.lower(), p.number): p for p in facts.gated_counted(unread=True)}
    named = needs_by_batch(needs, batches, facts)
    cards = [
        _card(
            b,
            facts,
            batches,
            statuses or {},
            actions,
            selected,
            live,
            claim_expiry=expiries.get(b.id),
            now=now,
            notes=notes,
            awaiting=awaiting,
            queued=queued,
            ready=plan.ready,
            queue_held=queue_held,
            ci_none=ci_none,
            verdicts=verdicts,
            others=others,
            snapshot=snapshot,
            background=background,
            only_held=only_held,
            entries=entries,
            held_prs=held_prs,
            needs=named.get(b.id, ()),
        )
        for b in batches
    ]
    warnings = EpicRelationships(facts).batch_warnings(batches)
    if overlaps or warnings:
        cards = [
            replace(
                c,
                overlaps=(overlaps or {}).get(c.batch.id, ()),
                epic_warnings=warnings.get(c.batch.id, ()),
            )
            for c in cards
        ]
    cards.sort(key=lambda c: (c.batch.wave is None, c.batch.wave or 0, c.batch.id))
    gated_cards: dict[str, list[GatedCard]] = {}
    pr_of = {(c.pr.url, c.pr.number): c.batch.id for c in cards if c.pr is not None}
    for g in unlisted_gated_prs(batches, facts, live):
        if (placed := gated_pr_lane(g)) is not None:
            gated_cards.setdefault(placed.lane, []).append(
                GatedCard(
                    g.repo,
                    g.number,
                    g.title,
                    g.url,
                    placed.reason,
                    pr_of.get((g.url, g.number)),
                    held=tuple(sorted(held_gates(g.labels or []))),
                    uncounted=tuple(uncounted_gates(g)),
                    bad_holds=tuple(malformed_holds(g.labels).items()),
                )
            )
    columns = tuple(
        ColumnView(
            key,
            COLUMN_TITLES[key],
            tuple(c for c in cards if c.column == key),
            tuple(gated_cards.get(key, ())),
            _lane_owners(facts, key),
        )
        for key in COLUMNS
    )
    held = _held_issues(facts, me, now) if me and now else ()
    mine = scope_queues(judgements, snapshot.scope_id)
    finished = finished_waves(batches, batch_stages(facts, judgements))
    done = {b.id for b in batches if b.wave is not None and str(b.wave) in finished}
    return Board(
        scope=facts.scope, collected_at=facts.collected_at, columns=columns, held=held,
        queue_lines=tuple(queue_line(q) for q in plan.queues),
        wave_reports=without(wave_report(mine, batches), done), others=others.get("", ()),
        finished=finished, queue_views=tuple(q.view for q in plan.queues if q.view is not None),
    )  # fmt: skip
