"""The board's decision views, as pure functions of the facts (wave-driver R18, R19, R16).

**Needs you now** and **Next up** are computed from the SAME inputs the driver reads, so
the two cannot disagree about what is waiting: this module builds a driver `Snapshot`
from `facts.json` alone (`drive_snapshot`) and runs `batch_drive.drive_pass` over it.
What the driver would do (`dispatch`, `warn`, `foreign`, `blocked`) is read off its actions, never
re-derived; only what the driver cannot see offline (a draft PR that is green, a stale
dispatch, a `post_merge` that never succeeded, an unplaced issue) is computed here, and
every one of those reads the facts and the driver's own `checks_verdict`.

There is no clock: "now" is `facts.collected_at`, so a board is a function of its inputs.
Three of the driver's answers need a live read the facts do not hold (an `approved-fr`
label's adder, a cancelled-only red PR, a repo whose git settings ask): the caller reads
them (`fr.triage.board_reads.read_board`) and passes them as *reads*; with none given these
views answer from the facts alone, as before (spec 2026-12-batch-triage-board-fixes R4).

R18 also names "a batch waiting on an operator answer". No such signal exists in the
facts or in the driver's snapshot (the run cursor that would show an operator gate is
not collected), so no row of that kind is produced — it is not invented
(journal decision `p4-operator-answer-not-derivable`).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from fr.labels import APPROVED_FR
from fr.triage.approval import (
    UNREAD_HERE,
    ApprovalVerdict,
    Unlabelled,
    Void,
    Waiting,
    approval_verdict,
    conflict_waits,
    ended_by_label,
    entry_approvals,
    is_approved,
    live_approval,
    not_read,
    unread_why,
    voided_at,
    voided_by_fragment,
)
from fr.triage.batch import (
    QueueEntry,
    batch_item_id,
    batch_pr,
    batch_repo,
    derive_batch_stage,
    foreign_batch_prs,
    is_open,
    last_dispatch,
    merged_labels,
    pr_open_queue,
)
from fr.triage.batch_drive import (
    ARCHIVE_WAIT,
    AWAITING_LIVE_HOLD,
    CLOSEOUT_FALLBACK,
    DEFAULT_MAX_INFLIGHT,
    LANDED,
    Snapshot,
    checks_verdict,
    closeout_event,
    closeout_item_id,
    default_selection,
    drive_pass,
    fact_ledger_unknown,
    fact_ledgers,
    start_order,
)
from fr.triage.batch_drive import _dispatch_key as dispatch_key
from fr.triage.batch_drive import (
    finished_waves as finished_waves,
)
from fr.triage.batch_drive_types import Action, LivePr, RerunVerdict
from fr.triage.check import batch_awaits_live, classify, stale_dispatches
from fr.triage.components import plural
from fr.triage.drive_limits import Record
from fr.triage.driver_record import DriverRecord, stopped, stopped_line
from fr.triage.errors import TriageError
from fr.triage.handback_plan import CI_WAIT, run_owns_red
from fr.triage.handback_rules import (
    OWN_HEAD_GRACE,
    conflict_at,
    held_archive_conflict,
    held_conflict,
    owed_handback,
    own_head_overdue,
)
from fr.triage.intake import rejected_by_batch
from fr.triage.lanes import gated_pr_lane, lane_of, live_stops, unlisted_gated_prs
from fr.triage.merge_stops import MergeStop
from fr.triage.mergeability import conflicting
from fr.triage.model import (
    PLANLESS_HELD,
    Batch,
    Facts,
    Judgement,
    Judgements,
    PullRequest,
    QueueEntryRef,
    RedHandbackEvent,
    Severity,
)
from fr.triage.prerequisites import pass_gate
from fr.triage.queue_exec import queue_config
from fr.triage.queue_reports import QUEUE_REPORT_KEY
from fr.triage.readiness import (
    NO_CURSOR_ACTION,
    cursor_remedy,
    fact_cursor_details,
    fact_cursors,
    snapshot_readiness,
)
from fr.triage.scope_config import scope_id
from fr.triage.sets import is_set_apart
from fr.triage.timestamps import parse_aware

CX_RANK = {"XS": 0, "S": 1, "S-M": 2, "M": 3, "L": 4, "-": 5}

UNWAVED = "none"
"""The key of the pane that holds batches with no `wave`."""

WAVE_COUNTS = (
    ("merged", ("merged",)),
    ("merged with issues still open", ("partial",)),
    ("in flight", ("dispatched", "pr-open")),
    ("waiting", ("proposed",)),
    ("ended without merging", ("cancelled", "abandoned", "obsolete", "left-scope")),
)
"""What a wave's summary counts (spec 2026-12-batch-triage-shell R13), on Overview and on
Operations (spec 2027-01-batch-wave-operations R6): each derived batch stage in exactly one
group, so the counts add up to the wave's batches."""


def collected(facts: Facts) -> datetime:
    """The board's "now": when the facts were collected. Never a clock."""
    parsed = parse_aware(facts.collected_at)
    if parsed is None:
        raise ValueError(f"facts.collected_at is not an aware timestamp: {facts.collected_at!r}")
    return parsed


def page_now(facts: Facts, rendered_at: datetime | None) -> datetime:
    """A page's "now" for the decision views: the collect time, or, when the facts carry one
    fr cannot read (a page shows it as written, spec 2026-12-batch-triage-shell R5), the
    render's own moment. Without either it raises as `collected` does; the driver's own
    paths call `collected` and stay strict."""
    parsed = parse_aware(facts.collected_at)
    if parsed is not None:
        return parsed
    if rendered_at is None:
        return collected(facts)
    return rendered_at


# ------------------------------------------------------------- the driver's view


QUEUE_CONFIG_NEED = (
    "{repo} has open batch PRs and no `queue:` block in .fr/triage.yaml, so the driver merges "
    "none of them: add `queue: {{ci: push}}` (and run the CI workflows that report required "
    "checks on pushes to `fr-queue/**`), or `queue: {{ci: none}}` in a repo with no CI"
)


def driver_owns_rerun(pr: LivePr | None) -> bool:
    """Whether the driver re-runs *pr*'s cancelled-only CI, or waits on that re-run (R2)."""
    return pr is not None and pr.rerun is not None and pr.rerun.kind in ("rerun", "wait")


def drivers_rerun(action: Action) -> bool:
    """Whether *action* is the driver's re-run of a cancelled-only red PR, or its wait while
    that re-run goes (batch-driver-resilience R12, R13): no Need of the operator's, and the
    card says so instead of asking for an approval (triage-board-fixes R2)."""
    return action.kind == "ci-rerun" or (action.kind == "warn" and action.head.startswith(CI_WAIT))


def queue_unconfigured(snap: Snapshot, facts: Facts) -> dict[str, tuple[str, str]]:
    """Each repo with a `pr-open` batch whose `.fr/triage.yaml` names no `queue.ci`: the
    driver's queue refuses it and merges nothing (wave-merge-queue R7, R22), so the board
    says so from the facts alone. Repo -> (its first such batch, the one line to act on)."""
    out: dict[str, tuple[str, str]] = {}
    for b in snap.batches:
        repo = snap.repos.get(b.id)
        if repo is None or repo in out or snap.stages.get(b.id) != "pr-open":
            continue
        block = facts.config_for(repo).queue
        if (block is None or block.ci is None) and not facts.release_refusal(repo):
            out[repo] = (b.id, QUEUE_CONFIG_NEED.format(repo=repo))
    return out


def facts_scope_args(facts: Facts) -> tuple[str, ...]:
    """The options a pasted command carries to read this scope, as the driver's own do: `--repo`
    for a one-repo scope, `--org` for an owner's. A group has no option of its own."""
    if facts.kind == "org":
        return ("--org", facts.scope)
    if facts.kind == "repo" and len(facts.repos) == 1:
        return ("--repo", facts.repos[0])
    return ()


if TYPE_CHECKING:
    from fr.triage.activity import WaitRow
    from fr.triage.board_reads import BoardReads
    from fr.triage.gated_merged import GatedInputs
    from fr.triage.roadmap import Initiative, Member

BOARD_ENVS_UNREAD = "this view reads the environments only of the clone it runs in"
BOARD_SINCE_UNREAD = "this view reads it only from the clone it runs in"
"""Why the board has no environments for a repo (p8-r4): the driver reads each repo's."""


def drive_snapshot(
    facts: Facts,
    judgements: Judgements,
    *,
    limits: Record | None = None,
    ci_none: Collection[str] = (),
    scope_args: Sequence[str] | None = None,
    sessions: Mapping[str, str] | None = None,
    final_envs: Mapping[str, Mapping[str, bool] | None] | None = None,
    gated: GatedInputs | None = None,
    reads: BoardReads | None = None,
    now: datetime | None = None,
) -> Snapshot:
    """The snapshot the driver would decide from, built from the facts and the caller's
    *reads*: each open batch PR as the facts show it, every stage derived, the
    release commit unknown (so a close-out falls back to the ten-minute rule). A PR of
    a repo in *ci_none* (its default branch declares `ci none`, known only from a
    clone) is green on its checks as the driver judges it (R4, p1-r2). *sessions* are the
    batch sessions' statuses by batch id where the caller read them (none by default).
    *final_envs* are the environments the caller read from a clone with the driver's own
    reader (`fr.triage.final_envs`, `board_final_envs`): a repo it holds no answer for is
    unread here, and its waiting lines say so (gates-and-queue R36b, p8-r4). *gated* is the
    waiting list's window and typed reader, read as the driver reads them (`board_gated`,
    review t8 leftovers B1, A2): a repo it has no window for holds every gated PR, and says
    so. *reads* are the driver's live answers the caller read (`board_reads.read_board`):
    a first label counts only where its adder may approve (in a repo with an `approvers:` list
    every label does, a recorded approval's and an operator entry's too), a red PR carries
    its re-run verdict, and a held repo's queue holds (triage-board-fixes R1-R3). *limits* is
    the last driver's record on this host (`drive_limits.Record`): the plan takes its limits,
    its workers and its selection; with none, the defaults and no workers read
    (batch-worker-capacity R11). *now* is the moment it decides at; None is the collect time
    (`collected`), as the driver uses."""
    batches = judgements.batches
    repos = {b.id: r for b in batches if (r := batch_repo(b, facts)) is not None}
    stages = {b.id: derive_batch_stage(b, facts) for b in batches}
    queue = tuple(pr_open_queue(batches, facts, judgements.issues))
    live: dict[str, LivePr] = {}
    for entry in queue:
        live[entry.batch.id] = _live_of(
            entry.pr,  # the queue holds `batch_pr`s only (gh#936)
            ci_none=repos.get(entry.batch.id) in ci_none,
            rerun=reads.reruns.get(entry.batch.id) if reads is not None else None,
        )
    merged_at: dict[str, datetime] = {}
    for b in batches:
        if stages[b.id] in LANDED and closeout_event(b) is None:
            pr = batch_pr(b, facts)
            when = parse_aware(pr.merged_at if pr else None)
            if when is not None:
                merged_at[b.id] = when
    # The wave merge queue plans offline too, from the judgements' own queue records and the
    # config the facts carry (R25, R28): no hold, base or check is read, so what it says is
    # what the events say, and the board shows the queue's line and its Needs.
    requested = {e.repo for e in judgements.queue_requests}  # p5-r2: a request's repo too
    queue_cfg = {
        r: queue_config(block, facts.config_for(r)) for r in sorted(set(repos.values()) | requested)
        if (block := facts.config_for(r).queue) is not None
        and (block.ci is not None or facts.release_refusal(r))
    }  # fmt: skip
    if reads is not None:  # R3: a repo the driver holds admits nothing
        queue_cfg = {r: reads.held(r, cfg) for r, cfg in queue_cfg.items()}
    try:
        driven_by = scope_id(facts.scope)
    except TriageError:
        driven_by = ""
    from fr.triage.operator_entries import offline_operator

    pending, removed = offline_operator(facts, judgements, queue_cfg, driven_by)
    entry_verdicts = _entry_verdicts(facts, pending, reads)
    from fr.triage.gated_merged import GatedInputs, gated_reads

    read = gated or GatedInputs()
    since_unread = {
        **{r: BOARD_SINCE_UNREAD for r in facts.repos if r not in read.since},
        **read.since_unread,
    }  # t8 leftover B1: no window is never "every merged PR" here, as no read is in the driver
    gated_lists = gated_reads(
        facts,
        batches,
        since=read.since,
        since_unread=since_unread,
        typed=read.typed,
    )  # R36a: the board reads the waiting list like the driver
    return Snapshot(
        batches=tuple(batches),
        stages=stages,
        queue=queue,
        live=live,
        repos=repos,
        wave_queues=queue_cfg,
        queue_records=tuple(judgements.queues),
        scope_args=tuple(
            scope_args
            if scope_args is not None
            else reads.scope_args
            if reads is not None and reads.scope_args
            else facts_scope_args(facts)
        ),  # fmt: skip: the page's own options first (p2-r15)
        scope_id=driven_by,
        now=collected(facts) if now is None else now,
        max_inflight=limits.max_inflight if limits is not None else DEFAULT_MAX_INFLIGHT,
        max_workers=limits.max_workers if limits is not None else None,
        workers=dict(limits.workers) if limits is not None else None,
        drive=(None if limits is None else frozenset(limits.named or default_selection(batches))),
        failed_starts=dict(limits.failed) if limits is not None else {},
        merged_at=merged_at,
        dep_labels=merged_labels(batches, stages, facts),
        dep_lifecycle=dict(reads.lifecycle) if reads is not None else {},  # p2-r22
        gated_merged=gated_lists[0],
        gated_unread=gated_lists[1],
        final_envs=dict(final_envs or {}),
        envs_unread={r: BOARD_ENVS_UNREAD for r in facts.repos if r not in (final_envs or {})},
        foreign={b.id: found for b in batches if (found := tuple(foreign_batch_prs(b, facts)))},
        awaiting=frozenset(b.id for b in batches if batch_awaits_live(b, facts)),
        rejected=rejected_by_batch(batches, facts),
        approvals={
            k: reads.counted(k, v, listed=_listed(facts, repos.get(k)))
            if reads is not None
            else not_read(v)
            if _listed(facts, repos.get(k))
            else v
            for k, v in fact_approvals(queue).items()
        },  # fmt: skip
        operator_approvals=entry_verdicts,
        queue_operator=_admitted_entries(facts, judgements, entry_verdicts, driven_by, ci_none),
        cursors=fact_cursors(queue),
        cursor_details=fact_cursor_details(queue),
        queue_enforcement=dict(reads.enforcement) if reads is not None else {},  # R7: else unread
        ledgers=fact_ledgers(batches, facts, stages),  # labels only: no clone (R13)
        ledger_unknown=fact_ledger_unknown(batches, facts, stages),
        post_merge_repos=frozenset(
            r for r in set(repos.values()) if facts.config_for(r).post_merge
        ),
        closeouts=tuple(judgements.closeouts),  # the driver's and the board's one source
        session_status=dict(sessions or {}),
        placements_read=False,  # no clone here: the driver's pass judges placement (R30)
        queue_pending=pending,
        queue_removed=removed,
        refused_builds=reads.refused_builds if reads is not None else {},
        policy_unread=reads.policy_unread if reads is not None else {},
        proofs=reads.proofs if reads is not None else {},  # none read: "not checked here"
        enforcement_since=reads.enforcement_since if reads is not None else {},
    )


def _live_of(
    pr: PullRequest, *, ci_none: bool, rerun: RerunVerdict | None = None
) -> LivePr:  # fmt: skip
    """*pr*, whose author the caller trusts, as the facts show it."""
    verdict, failing = checks_verdict([], pr.checks or {}, ci_none=ci_none)
    return LivePr(
        number=pr.number,
        state=pr.state,
        draft=pr.is_draft,
        head=pr.head_oid,
        checks=verdict,
        failing=failing,
        head_ref=pr.head_ref,
        trusted=True,
        labels=tuple(pr.labels) if pr.labels is not None else None,
        url=pr.url,
        mergeable=pr.mergeable or "",  # batch-merge-readiness R4, R6: the merge fact
        merge_state=pr.merge_state or "",
        files=tuple(pr.files),  # queue-overlap-authority §B: the driver's order
        rerun=rerun,
    )


def _listed(facts: Facts, repo: str | None) -> bool:
    """Whether *repo* lists who approves a merge (`approvers:`)."""
    return repo is not None and facts.config_for(repo).approvers is not None


def _entry_verdicts(
    facts: Facts, pending: Mapping[str, Mapping[str, datetime]], reads: BoardReads | None
) -> dict[str, dict[str, ApprovalVerdict]]:
    """The approval of every *pending* operator entry whose PR carries the label: as read, else
    not counted in a repo with an `approvers:` list. Any other repo's entries show as `unapproved`
    on a page that is not the driver's, as nothing was read for them."""
    out: dict[str, dict[str, ApprovalVerdict]] = {}
    for repo, keys in pending.items():
        read = reads.operators.get(repo, {}) if reads is not None else {}
        for key in keys:
            pr = facts.find_pr(repo, int(key.partition("#")[2]))
            if key in read:
                out.setdefault(repo, {})[key] = read[key]
            elif (_listed(facts, repo) and pr is not None
                  and APPROVED_FR.name in (pr.labels or ())):  # fmt: skip
                out.setdefault(repo, {})[key] = UNREAD_HERE
    return out


def _admitted_entries(
    facts: Facts,
    judgements: Judgements,
    verdicts: Mapping[str, Mapping[str, ApprovalVerdict]],
    sid: str,
    ci_none: Collection[str],
) -> dict[str, tuple[tuple[LivePr, datetime | None], ...]]:
    """`Snapshot.queue_operator` from the *verdicts* a page read: each approved entry's PR and
    when its approval was recorded, as `operator_entries.operator_reads` hands the driver."""
    from fr.triage.operator_entries import OPERATOR_KIND, queue_approvals

    out: dict[str, tuple[tuple[LivePr, datetime | None], ...]] = {}
    for repo, found in verdicts.items():
        mine: list[tuple[LivePr, datetime | None]] = []
        for key, verdict in found.items():
            pr = facts.find_pr(repo, int(key.partition("#")[2]))
            if pr is None or not is_approved(verdict):
                continue
            entry = QueueEntryRef(pr=pr.number, kind=OPERATOR_KIND)
            events = entry_approvals(entry, queue_approvals(judgements, repo, sid))
            recorded = live_approval(events, pr.number)
            mine.append((_live_of(pr, ci_none=repo in ci_none), recorded.at if recorded else None))
        if mine:
            out[repo] = tuple(mine)
    return out


def fact_approvals(queue: Iterable[QueueEntry]) -> dict[str, ApprovalVerdict]:
    """Each queued batch's approval verdict from the collected labels and its events
    (merge-train-safety §A "The walk"), from no forge read: a first label counts here; the
    board counts it only as the driver would (`BoardReads.counted`, triage-board-fixes R1). A
    PR whose labels were never read (facts before schema 9) is unlabelled. A first label on
    a head with a real conflict waits (queue-followups R2)."""
    return {
        e.batch.id: approval_verdict(
            e.batch.events,
            e.pr.number,
            e.pr.head_oid,
            e.pr.labels,
            waits=conflict_waits(e.batch.events, e.pr.head_oid, e.pr.mergeable, e.pr.merge_state),
        )  # fmt: skip
        for e in queue
    }


# ------------------------------------------------------------------ needs you now


HANDBACK_OWED_AFTER = timedelta(minutes=30)
OWN_HEAD_GRACE_MINUTES = int(OWN_HEAD_GRACE.total_seconds() // 60)
"""How long an eject hand-back may stay owed before it is a Need (batch-driver-truth R10a)."""


@dataclass(frozen=True)
class Need:
    # approve-pr | failing-ci | foreign-pr | blocked-batch | post-merge | stale-dispatch
    # | needs-developer | needs-reviewer | needs-tester | needs-devops (the board's lanes)
    # | ledger-unread (a landed batch whose gate labels could not be read)
    # | gated-unread (a repo whose gate-labelled merged PRs could not be listed)
    # | closeout-held (a landed batch whose in-process close-out is held, R8, R9)
    # | unplaced | merge-conflict | session-blocked | red-pr
    # | archive-conflict | driver-stopped (a looping driver stopped on a refusal, R8)
    # | queue-unconfigured (a repo with open batch PRs and no `queue.ci`: nothing merges)
    # | handback-owed (an eject hand-back the queue owes its session for over 30 minutes)
    # | queue-need (the wave merge queue's own: a halt, a hold, a stall, a barrier, R28)
    # | cursor-unread (a batch PR's run cursor: no clone, or a read failed with a cause)
    # | operator-wait (a session waits for the operator's answer, wait-alerts R8)
    kind: str
    ref: str  # the batch id, `<owner/repo>#<n>` (a gated PR), or issue key the row names
    text: str
    href: str | None  # an https URL, or `#batch-<id>` on the page itself


NEED_LABELS = {
    "operator-wait": "Waits for your answer",
    "queue-need": "Merge queue needs you",
    "approve-pr": "Label a green PR approved-fr",
    "cursor-unread": "Run cursor unreadable",
    "queue-unconfigured": "Repo has no merge queue config",
    "red-pr": "Red PR its session cannot fix",
    "failing-ci": "Failing CI",
    "handback-owed": "Hand-back owed",
    "foreign-pr": "Foreign PR on a batch branch",
    "blocked-batch": "Blocked batch",
    "post-merge": "post_merge not done",
    "stale-dispatch": "Stale dispatch",
    "unplaced": "Unplaced issue",
    "merge-conflict": "Merge conflict",
    "archive-conflict": "Archive PR conflict",
    "driver-stopped": "Driver stopped",
    "session-blocked": "Session blocked",
    "ledger-unread": "Gate labels unread",
    "gated-unread": "Gate labels unread",
    "closeout-held": "Close-out held: Test Plan outcome owed",
    "needs-developer": "Needs you · Developer",
    "needs-reviewer": "Needs you · Reviewer",
    "needs-tester": "Needs you · Tester",
    "needs-devops": "Needs you · DevOps",
}


def gated_unread_needs(facts: Facts) -> list[Need]:
    """One `gated-unread` Need per repo whose gate-labelled merged PRs could not be read
    (gate-backfill R13); a backend that cannot list PRs by label at all (glab, tea) is a
    permanent absence, so it folds into ONE Need per backend naming the repos it covers.
    The board's notes print these same texts, so an unread repo never looks like an empty lane."""
    out: list[Need] = []
    unsupported: dict[str, list[str]] = {}
    for u in facts.gated_unread:
        if (backend := u.unsupported_backend) is not None:
            unsupported.setdefault(backend, []).append(u.repo)  # permanent: one Need a backend
        else:
            out.append(Need("gated-unread", u.repo, u.describe(), None))
    for backend, repos in unsupported.items():
        out.append(
            Need("gated-unread", backend,
                 f"gate-labelled PRs not read: this forge ({backend}) cannot list PRs by label "
                 f"({plural(len(repos), 'repo')}: {', '.join(sorted(repos))})", None)
        )  # fmt: skip
    return out


def _wait_text(wait: WaitRow, note: str) -> str:
    """The row of *wait*, with what its session's *note* says after the kind: no window shows
    it, and how to reach it (visible-workers R11). A note that does not start with this
    wait's own kind is of a later state and adds nothing."""
    beyond = note.removeprefix(f"{wait.reason}; ")
    return f"{wait.text}; {beyond}" if beyond != note else wait.text


def needs_you(
    facts: Facts,
    judgements: Judgements,
    session_notes: Mapping[str, str] | None = None,
    *,
    ci_none: Collection[str] = (),
    stops: Mapping[str, MergeStop] | None = None,
    driver: DriverRecord | None = None,
    last_pass: datetime | None = None,
    sessions: Mapping[str, str] | None = None,
    final_envs: Mapping[str, Mapping[str, bool] | None] | None = None,
    gated: GatedInputs | None = None,
    reads: BoardReads | None = None,
    waits: Sequence[WaitRow] = (),
    now: datetime | None = None,
) -> list[Need]:
    """Everything waiting on the operator, from the facts the driver reads. *waits* are the
    open waits for an answer of the activity record (`activity.wait_rows`, wait-alerts R8):
    one `operator-wait` row each, after a stopped driver's, and no `session-blocked` row for
    the same session, whose note's part after the kind it carries (`_wait_text`). *session_notes*
    are blocked sessions' own notes by item id, from a runner that gives them
    (`SessionNotes`, cloud-triage R15); each is one row, and without them nothing is.
    *stops* are the driver's recorded merge stops (`merge_stops.load_stops`): a
    conflicting export PR's, keyed `export:<repo>`, is a row (merge-truth R12). *driver*
    is the scope's `driver.yaml` and *last_pass* the lease's: a refusal newer than the last
    pass is a stopped driver, the first row (batch-train-truth R8). *sessions* are the batch
    sessions' statuses by batch id, where the caller read them: an owed hand-back's row says
    its session's (l-errors-r2). *gated* is the waiting list's window and vouch reader, and
    *reads* the driver's live answers (`drive_snapshot`): a red PR the driver re-runs, or
    waits on while its re-run goes, is no Need of the operator's (triage-board-fixes R2)."""
    snap = drive_snapshot(
        facts,
        judgements,
        ci_none=ci_none,
        sessions=sessions,
        final_envs=final_envs,
        gated=gated,
        reads=reads,
        now=now,
    )
    plan = drive_pass(snap)
    by_id = {b.id: b for b in judgements.batches}
    foreign = {
        (found.pr.repo, found.pr.number): found for found_all in snap.foreign.values()
        for found in found_all
    }  # fmt: skip
    out: list[Need] = []
    if (refusal := stopped(driver, last_pass)) is not None:
        out.append(Need("driver-stopped", refusal.cause, stopped_line(refusal), None))
    noted = session_notes or {}
    out.extend(
        Need("operator-wait", w.batch, _wait_text(w, noted.get(w.item, "")), f"#batch-{w.batch}")
        for w in waits
    )
    waiting = {w.item for w in waits}

    # The approval gate (merge-train-safety §A, R5): a green batch PR, draft or not,
    # merges only once the operator labels it; a voided label is asked for again.
    for entry in snap.queue:
        pr = entry.pr
        if pr.state != "OPEN" or (pr.repo, pr.number) in foreign:
            continue  # a foreign PR is never one to approve (gh#936)
        delivered = snapshot_readiness(snap, entry.batch).delivered
        if remedy := cursor_remedy(delivered, pr.repo):  # l-errors-r3: the operator's, approved
            out.append(Need("cursor-unread", entry.batch.id, f"PR #{pr.number}: {remedy}", pr.url))
            continue  # or not: no clone, or a read that failed with a known cause
        live = snap.live.get(entry.batch.id)  # its checks as the driver judges them (R4)
        verdict = live.checks if live is not None else "pending"
        approval = snap.approvals.get(entry.batch.id)
        if verdict != "green" or (approval is not None and is_approved(approval)):
            continue
        if isinstance(approval, Waiting) or unread_why(approval):
            continue  # R2: its conflict Need speaks for it; or its label is the driver's to read
        if conflict_at(entry.batch, live.head if live is not None else pr.head_oid) is not None:
            continue  # R18: conflicting at its head: handed back, or the merge-conflict need
        if pr.cursor is not None and pr.cursor.pre_ops_unread in PLANLESS_HELD:
            continue  # gh#2174: no review read this head; its lane says how to renew it
        if not delivered.ok:  # readiness R3, R4: never ask for an approval deliver would void
            if delivered.state == "no-cursor":  # R12: the operator's, by hand or through a run
                why = f"PR #{pr.number}: {delivered.reason}: {NO_CURSOR_ACTION}"
                out.append(Need("approve-pr", entry.batch.id, why, pr.url))
            continue
        was = (
            approval.approved_head
            if isinstance(approval, Void)
            else voided_at(entry.batch.events, pr.number)
        )
        text = (
            # the label is on already; the reason ends with the remedy when there is one
            f"PR #{pr.number} is green, but its label does not count: {approval.why}"
            if isinstance(approval, Unlabelled) and approval.why
            else f"PR #{pr.number}: approval ended (label removed): label it {APPROVED_FR.name} "
            "to merge"
            if was is not None and ended_by_label(entry.batch.events, pr.number)
            else f"PR #{pr.number}: its change fragment changed since you approved it at "
            f"{was[:12]}: review it and re-label to merge"
            if was is not None
            and (
                approval.by == "fragment"
                if isinstance(approval, Void)
                else voided_by_fragment(entry.batch.events, pr.number)
            )  # fmt: skip
            else f"PR #{pr.number} changed since you approved it at {was[:12]}: re-label to merge"
            if was is not None
            else f"PR #{pr.number} is green: label it {APPROVED_FR.name} to merge"
        )
        out.append(Need("approve-pr", entry.batch.id, text, pr.url))

    for held_repo, (first, why) in sorted(queue_unconfigured(snap, facts).items()):
        out.append(Need("queue-unconfigured", held_repo, why, f"#batch-{first}"))

    for action in plan.actions:
        if action.kind == "warn":
            if action.detail.startswith(ARCHIVE_WAIT):
                continue  # an archive PR's waiting line (merge-truth R9), never a Need
            if action.batch not in by_id:
                continue  # the merge queue's own warning, of its repo: nothing to do yet
            if run_owns_red(action.head) or drivers_rerun(action):
                continue  # batch-driver-truth R5, triage-board-fixes R2: the run's, the driver's
            failing_pr = batch_pr(by_id[action.batch], facts)
            url = failing_pr.url if failing_pr else None
            # R11: a red hand-back delivered at this head means its session has it in hand,
            # so no `failing-ci` need; one nobody could take is a `red-pr` need instead.
            covering = [
                e for e in by_id[action.batch].events
                if action.red and isinstance(e, RedHandbackEvent)
                and (e.pr, e.head) == (action.pr, action.head)
            ]  # fmt: skip
            if covering and covering[-1].delivered == "session":
                continue
            if covering:
                out.append(
                    Need("red-pr", action.batch,
                         f"PR #{action.pr} is red at {action.head[:12]} "
                         f"({', '.join(action.checks) or 'checks failing'}) and no session "
                         "can take it", url)
                )  # fmt: skip
                continue
            out.append(Need("failing-ci", action.batch, action.detail, url))
    for action in plan.actions:
        if action.kind == "foreign":
            found_pr = next(
                f.pr for f in snap.foreign.get(action.batch, ()) if f.pr.number == action.pr
            )
            out.append(Need("foreign-pr", action.batch, action.detail, found_pr.url))
    for action in plan.actions:
        if action.kind == "closeout-held":
            out.append(Need("closeout-held", action.batch, f"batch {action.batch}: "
                            f"{action.detail}", f"#batch-{action.batch}"))  # fmt: skip
    for action in plan.actions:
        if action.kind in ("blocked", "held") and action.key == QUEUE_REPORT_KEY:
            # R28: the merge queue's own Needs, each with the command to paste in its text
            href = f"#batch-{action.batch}" if action.batch in by_id else None
            out.append(Need("queue-need", action.batch, action.detail, href))
        elif action.kind == "blocked":
            out.append(
                Need("blocked-batch", action.batch, f"{action.batch} {action.detail}",
                     f"#batch-{action.batch}")
            )  # fmt: skip

    for b in judgements.batches:
        repo = snap.repos.get(b.id)
        # Only a batch with a `wave` is one the driver handles by default; an older
        # batch merged by hand would otherwise carry this row forever.
        if (
            b.wave is None
            or snap.stages.get(b.id) not in LANDED
            or repo is None
            or closeout_event(b) is not None
            or any(e.kind == "post_merge" for e in b.events)
            or not facts.config_for(repo).post_merge
        ):
            continue
        merged = snap.merged_at.get(b.id)
        if merged is None or snap.now - merged < CLOSEOUT_FALLBACK:
            continue
        out.append(
            Need("post-merge", b.id,
                 f"batch {b.id} merged {merged.isoformat()} and its post_merge has not "
                 "succeeded (it failed, or no driver is running)", f"#batch-{b.id}")
        )  # fmt: skip

    for b in judgements.batches:
        held = held_conflict(b)
        if held is None or not is_open(b, facts):
            continue
        out.append(
            Need("merge-conflict", b.id,
                 f"batch {b.id} conflicts at {held.head} in {', '.join(held.paths)}, and its "
                 "hand-backs are spent: resolve it, or dispatch or cancel the batch",
                 f"#batch-{b.id}")
        )  # fmt: skip

    said = {(n.ref, n.kind) for n in out}
    for b in judgements.batches:  # gates-and-queue R32, p5-r4: its own head, past the grace
        live_pr = snap.live.get(b.id)
        if live_pr is None or live_pr.state != "OPEN":
            continue
        late = own_head_overdue(b.events, live_pr.head, snap.now)
        kind = "red-pr" if isinstance(late, RedHandbackEvent) else "merge-conflict"
        if late is None or (b.id, kind) in said:
            continue
        what = (f"is red at {live_pr.head[:12]} ({', '.join(late.checks) or 'checks failing'})"
                if isinstance(late, RedHandbackEvent)
                else f"conflicts at {live_pr.head[:12]} in {', '.join(late.paths)}")  # fmt: skip
        out.append(Need(kind, b.id, f"PR #{live_pr.number} {what}: handed back to its session "
                        f"{late.at.isoformat()}, and the head has not moved in "
                        f"{OWN_HEAD_GRACE_MINUTES} minutes", f"#batch-{b.id}"))  # fmt: skip

    for b in judgements.batches:  # batch-driver-truth R10a: an eject hand-back owed too long
        live_pr = snap.live.get(b.id)
        owed = owed_handback(b, live_pr.head) if live_pr and live_pr.state == "OPEN" else None
        if owed is not None and snap.now - owed.at > HANDBACK_OWED_AFTER:
            status = snap.session_status.get(b.id)  # what is in the way, when known
            unread = snap.policy_unread.get(snap.repos.get(b.id, ""))  # it, not the session
            why = (f"; held, its repo's test policy cannot be read: {unread}" if unread
                   else f"; its session is {status}" if status else "")  # fmt: skip
            out.append(
                Need("handback-owed", b.id,
                     f"hand-back owed since {owed.at.isoformat()}: PR #{owed.pr} at "
                     f"{owed.head[:12]} ({owed.reason}){why}", f"#batch-{b.id}")
            )  # fmt: skip

    out.extend(archive_conflict_needs(facts, judgements, snap.repos, stops or {}))

    # The four Needs-you lanes (exit-gates R17): one Need per card the board puts in one,
    # from the same `lane_of`, so "Needs you now" and the columns agree.
    held_stops = live_stops(judgements.batches, facts, stops or {})
    has_row = {n.ref for n in out if n.kind in ("approve-pr", "failing-ci", "red-pr")}  # p5-r3
    for b in judgements.batches:
        if b.id in snap.ledger_unknown:  # p5-r2: not a lane; the close-out waits on it
            out.append(
                Need("ledger-unread", b.id,
                     f"batch {b.id}: its merged PR's gate labels could not be read, so the "
                     "close-out waits; the next collect retries", f"#batch-{b.id}")
            )  # fmt: skip
        placed = lane_of(
            b, facts, held_stops.get(b.id), approval=snap.approvals.get(b.id),
            driver_reruns=driver_owns_rerun(snap.live.get(b.id)),
        )  # fmt: skip
        if placed is None or (placed.lane == "needs-reviewer" and b.id in has_row):
            continue
        lane_pr = batch_pr(b, facts)
        text = f"batch {b.id}: {placed.reason}"
        if lane_pr is not None and conflicting(lane_pr.mergeable, lane_pr.merge_state):
            text += f" (PR #{lane_pr.number} is also conflicting)"
        out.append(Need(placed.lane, b.id, text, f"#batch-{b.id}"))

    for g in unlisted_gated_prs(judgements.batches, facts, held_stops):
        placed = gated_pr_lane(g)
        if placed is not None:
            out.append(
                Need(placed.lane, f"{g.repo}#{g.number}", f"{g.repo} PR #{g.number}: "
                     f"{placed.reason}", g.url)
            )  # fmt: skip
    out.extend(gated_unread_needs(facts))

    for s in stale_dispatches(facts):
        out.append(
            Need("stale-dispatch", s.key,
                 f"{s.key} was dispatched {s.days} days before the last collect and has no PR",
                 s.url)
        )  # fmt: skip
    for i in classify(facts, judgements).unplaced:
        out.append(Need("unplaced", i.key, f"{i.key} {i.title}: in no batch, feature or parked",
                        i.url))  # fmt: skip
    for b in judgements.batches:
        repo = snap.repos.get(b.id)
        if repo is None or not session_notes:
            continue
        for item, what in (
            (batch_item_id(repo, b.id), "session"),
            (closeout_item_id(repo, b.id), "close-out session"),
        ):
            if item not in waiting and (note := session_notes.get(item)):
                out.append(
                    Need("session-blocked", b.id, f"batch {b.id}'s {what} is blocked: {note}",
                         f"#batch-{b.id}")
                )  # fmt: skip
    return out


def needs_by_batch(
    needs: Iterable[Need], batches: Iterable[Batch], facts: Facts
) -> dict[str, tuple[Need, ...]]:
    """Each batch's rows of *needs*, by batch id, in their order: those that name its id, its PR
    (`owner/repo#n`) or one of its issue keys. A batch no row names is left out. Overview's
    "needs you" counts and Operations read this one match (spec 2026-12-batch-triage-shell
    R13; spec 2027-01-batch-wave-operations R10)."""
    rows = list(needs)
    out: dict[str, tuple[Need, ...]] = {}
    for b in batches:
        names = {b.id.lower(), *(k.lower() for k in b.ids)}
        if (pr := batch_pr(b, facts)) is not None:
            names.add(f"{pr.repo}#{pr.number}".lower())
        if mine := tuple(n for n in rows if n.ref.lower() in names):
            out[b.id] = mine
    return out


def archive_conflict_needs(
    facts: Facts,
    judgements: Judgements,
    repos: Mapping[str, str],
    stops: Mapping[str, MergeStop],
) -> list[Need]:
    """merge-truth R12: an archive PR whose hand-backs are spent (a held `archive_conflict`
    event whose head is still the PR's, as far as the facts show it).
    Never a `failing-ci` or `merge-conflict` row."""
    out: list[Need] = []
    known = {(p.repo, p.number): p for p in facts.collected_prs()}
    for b in judgements.batches:
        held = held_archive_conflict(b)
        repo = repos.get(b.id)
        if held is None or repo is None:
            continue
        found = known.get((repo, held.pr))
        if found is not None and (found.state != "OPEN" or found.head_oid != held.head):
            continue  # merged, closed, or a new head: no longer this conflict
        out.append(
            Need("archive-conflict", b.id,
                 f"batch {b.id}'s archive PR #{held.pr} conflicts at {held.head[:12]}, and its "
                 "hand-backs are spent: merge the default branch into it",
                 found.url if found is not None else f"#batch-{b.id}")
        )  # fmt: skip
    return out


# ---------------------------------------------------------------------- next up


@dataclass(frozen=True)
class NextRow:
    kind: str  # batch | feature
    ref: str  # the batch id or the feature title
    title: str
    tier: int | None
    size: str
    deps: tuple[str, ...]
    reason: str
    waiting: bool = False  # a batch the driver would NOT start this pass
    severity: Severity | None = None  # the most severe member's (R11)
    wave: str | None = None  # a batch's wave key (`str(batch.wave)`); None for none (R12)
    anchor: str | None = None  # a feature's card on Roadmap, by a name no chart file gave (R4, R17)


def size_of(keys: Sequence[str], issues: Mapping[str, Judgement]) -> str:
    """The largest size among the judged members; `-` when none carries one."""
    sizes = [issues[k].cx for k in keys if k in issues and issues[k].cx != "-"]
    return max(sizes, key=CX_RANK.__getitem__, default="-")


SEVERITY_RANK: dict[str, int] = {"low": 1, "med": 2, "high": 3}


def max_severity(keys: Sequence[str], issues: Mapping[str, Judgement]) -> Severity | None:
    """The most severe member severity (`high > med > low`); None when none carries one."""
    found = [s for k in keys if k in issues and (s := issues[k].severity) is not None]
    return max(found, key=SEVERITY_RANK.__getitem__, default=None)


def batch_tier(keys: Sequence[str], issues: Mapping[str, Judgement]) -> int | None:
    """The lowest tier among the judged members; None when none carries a judgement."""
    tiers = [issues[k].tier for k in keys if k in issues]
    return min(tiers) if tiers else None


def next_up(
    facts: Facts,
    judgements: Judgements,
    *,
    roadmap: Sequence[Initiative] | None = None,
    limits: Record | None = None,
    now: datetime | None = None,
    reads: BoardReads | None = None,
) -> list[NextRow]:
    """What would start next, in the driver's order: the batches its plan dispatches,
    then the proposed batches it would hold (and why, in the plan's own words), then the
    ranked initiatives of *roadmap* (`roadmap.initiatives`; None builds them with no chart
    read) that are not parked and still have an open issue to start, each with its card's
    address (roadmap-priority R10, R17). An epic is offered for its native children alone, and
    not at all while its state is unknown or its child list was not read in full.
    *limits* and *now* as `drive_snapshot`'s.
    *reads* carry the landings' proofs (prerequisite-ancestry R12): without them a batch with
    prerequisites reads as not checked, never next."""
    snap = drive_snapshot(facts, judgements, limits=limits, now=now, reads=reads)
    plan = drive_pass(snap)
    by_id = {b.id: b for b in judgements.batches}
    issues = judgements.issues
    started = [a.batch for a in plan.actions if a.kind == "dispatch"]
    rows: list[NextRow] = []

    def row(b: Batch, reason: str, waiting: bool) -> NextRow:
        return NextRow(
            "batch",
            b.id,
            b.title,
            batch_tier(b.ids, issues),
            size_of(b.ids, issues),
            tuple(b.after),
            reason,
            waiting,
            max_severity(b.ids, issues),
            str(b.wave) if b.wave is not None else None,
        )

    for bid in started:
        b = by_id[bid]
        reason = f"merge order {b.order}" if b.order is not None else "the driver starts it next"
        rows.append(row(b, reason, False))

    # The driver's own hold is the one rule (spec §F, R18): a batch that awaits a live
    # walk is no work, so it is neither started nor waiting.
    skipped = {
        a.batch
        for a in plan.actions
        if a.kind == "blocked" or (a.kind == "held" and a.detail == AWAITING_LIVE_HOLD)
    }
    # The driver's own reason (batch-worker-capacity R11): its hold, never a second count.
    held = {a.batch: a.detail for a in plan.actions if a.kind == "held"}
    refused = facts.release_refusals()
    for b in start_order(judgements.batches, snap):
        if snap.repos.get(b.id) in refused:
            continue  # the single per-repo Need covers all of its proposed batches
        if snap.stages.get(b.id) != "proposed" or b.id in started or b.id in skipped:
            continue
        if (gate := pass_gate(b, snap)) is not None:  # the driver's own rule and proof
            reason = gate[1]
        else:
            reason = held.get(b.id, "not started this pass")
        rows.append(row(b, reason, True))

    if roadmap is None:
        from fr.triage.roadmap import initiatives

        roadmap = initiatives(facts, judgements, {})
    held_issues = {(i.repo.lower(), i.number): i for i in facts.issues}

    def startable(m: Member) -> bool:
        """An open member the facts hold that no intake or owed work sets apart; the forge's
        child list can reopen an issue the facts carry closed."""
        found = held_issues.get((m.issue.repo.lower(), m.issue.number)) if m.issue else None
        if m.state != "open" or found is None:
            return False
        return not is_set_apart(found.model_copy(update={"state": "open"}), facts)

    parents = facts.native_parents()
    for ini in roadmap:
        if not ini.entries or ini.parking is not None:
            continue
        members = ini.members
        if ini.issue is not None:
            if not ini.listed_in_full or ini.epic_state == "unknown":
                continue
            children = parents[str(ini.issue)].children
            members = tuple(m for m in members if str(m.issue) in children)
        if not any(map(startable, members)):
            continue
        keys = [m.key for m in members]
        entry = ini.entries[0]
        why = (f": {entry.why}" if entry.why else "") + (
            f" (start: {entry.start})" if entry.start else ""
        )
        rows.append(
            NextRow(
                "feature",
                ini.title,
                ini.title,
                batch_tier(keys, issues),
                size_of(keys, issues),
                (),
                f"feature rank {entry.rank}{why}",
                False,
                max_severity(keys, issues),
                anchor=ini.alias or ini.anchor,
            )  # fmt: skip
        )
    return rows


# ------------------------------------------------------------------------ waves


def waves(judgements: Judgements) -> dict[str, list[Batch]]:
    """Batches grouped by wave in wave order; the batches with no wave come last under
    `UNWAVED`. Within a wave: merge order, then id."""
    grouped: dict[str, list[Batch]] = {}
    for b in sorted(judgements.batches, key=dispatch_key):
        grouped.setdefault(str(b.wave) if b.wave is not None else UNWAVED, []).append(b)
    return grouped


def split_unfinished_waves(
    judgements: Judgements, stages: Mapping[str, str]
) -> tuple[dict[str, list[Batch]], dict[str, list[Batch]]]:
    """Overview's two wave sections (spec 2026-12-batch-triage-shell R13, R14): the active
    waves, each unfinished numbered wave with at least one dispatched batch, and the other
    unfinished waves, plus the batches with no wave (`UNWAVED`, always last). Both are
    ordered highest wave number first; a finished wave (`finished_waves` over *stages*, the
    derived stage of each batch by id) is in neither."""
    done = finished_waves(judgements.batches, stages)
    active: dict[str, list[Batch]] = {}
    other: dict[str, list[Batch]] = {}
    grouped = waves(judgements)
    unwaved = grouped.pop(UNWAVED, None)
    for key in sorted(grouped, key=int, reverse=True):
        if key in done:
            continue
        batches = grouped[key]
        into = active if any(last_dispatch(b) is not None for b in batches) else other
        into[key] = batches
    if unwaved:
        other[UNWAVED] = unwaved
    return active, other


def batch_stages(facts: Facts, judgements: Judgements) -> dict[str, str]:
    """Every batch's derived stage, by batch id: the *stages* `finished_waves` and
    `split_unfinished_waves` take."""
    return {b.id: derive_batch_stage(b, facts) for b in judgements.batches}


def unfinished_waves(facts: Facts, judgements: Judgements) -> set[str]:
    """The wave keys that still show on the board: every wave minus the finished ones."""
    done = finished_waves(judgements.batches, batch_stages(facts, judgements))
    return {str(b.wave) for b in judgements.batches if b.wave is not None} - done


def cancelled_waves(batches: Iterable[Batch], stages: Mapping[str, str]) -> frozenset[str]:
    """The finished waves that delivered nothing: every batch in them `cancelled` or
    `abandoned` (gh#1000). `finished_waves` counts them finished, rightly, since nothing
    in them will merge; the pages name them so they never pass for delivered work."""
    batches = list(batches)
    delivered = {
        str(b.wave)
        for b in batches
        if b.wave is not None and stages.get(b.id) not in {"cancelled", "abandoned", "obsolete"}
    }
    return finished_waves(batches, stages) - delivered


def kind_counts(facts: Facts, judgements: Judgements) -> dict[str, int]:
    """Open issues by `kind`; a judged issue with no `kind`, and an unjudged one, are
    `unkinded`."""
    counts = {"defect": 0, "feature": 0, "parked": 0, "unkinded": 0}
    for i in facts.issues:
        if i.state != "open":
            continue
        j = judgements.issues.get(i.key)
        counts[j.kind if j is not None and j.kind is not None else "unkinded"] += 1
    return counts
