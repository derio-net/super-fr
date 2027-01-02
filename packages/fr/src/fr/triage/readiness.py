"""A batch PR's merge readiness, as one pure verdict (spec 2026-11-24-batch-merge-readiness
R1-R6).

`batch_readiness(batch, qs)` is the one place a batch PR's readiness is decided. The wave
merge queue admits a batch entry by its `admits` (`fr.triage.wave_queue._ready`), the
driver's member classification reports by it (`fr.triage.batch_drive._member_reports`) and
the Batches page shows its verdict, so given the same `QueueSnapshot` none of them can
contradict another (R4).

`admits` is the queue's admission rule (wave-merge-queue R3: `pr-open`, eligible, a valid
approval, its own head green, on the default branch, no pre-merge gate) AND delivered (R1,
R2). Delivered means the run cursor read at the PR's live head, folded over every cursor
naming its branch (`fr.triage.cursor.fold_positions`), records `deliver` done; every other
read is a reason it is not (`delivered`).

The verdict is exactly one of R5's, decided in this order, first match wins (`_decide`; the
pair tests of `tests/unit/test_triage_readiness.py` pin each adjacent pair):

1. `queue-held`: Not ready: queue held: <reason>
2. `approved-not-delivered` / `not-delivered`: Approved, not delivered / Not ready: not
   delivered: <R1 reason>
3. `ci-red` / `ci-running`: Not ready: CI red: <failing checks> / Not ready: CI running
4. `gate-held`: Not ready: held by a pre-merge gate
5. `other-base`: Not ready: based on <branch>, not <default>
6. `approval-voided`: Approval voided by a push at <sha> (or a change of its change fragment
   at <sha>): re-label once Ready for approval
7. `conflicting`: Not ready: conflicting: <paths> (approved or not: a PR whose own head
   conflicts is no entry, spec 2026-12-09-gates-and-queue R29)
8. `approval-unread`: Not ready: whether its `approved-fr` label counts was not read (the driver
   reads it again) / `ready-for-approval`: Ready for approval (no valid approval)
9. `queue-unproven`: Approved, held: its evidence relies on the merge queue, and <reason>
   (spec 2026-12-batch-queue-delivery-evidence R7: the pass did not prove the forge enforces
   the queue's proof). An admission condition, not a `Delivered` state: an unapproved or red
   batch reads as it would without it.
10. `merges-next` / `queued-behind`: Approved, merges next / Approved, queued behind <entry>
   (`in_queue_order`, from the plan's own entry order); `not-queued` when the plan did not
   place it: ejected at its live head (it re-enters once the head moves), or not placed
   this pass

A conflicting PR is not admitted (gates-and-queue R29); behind or clean changes nothing. A
batch with no open PR reads `not-open`, outside R5's list, and is never admitted.

Pure: no git, no forge, no clock read (the time is `QueueSnapshot.now`).
"""

from __future__ import annotations

import shlex
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from fr.labels import APPROVED_FR, OPS_PRE_PASSED, awaiting_ops_pre, pre_merge_held
from fr.triage.approval import (
    ApprovalVerdict,
    Approved,
    First,
    Held,
    Unlabelled,
    Void,
    Waiting,
    ended_by_label,
    is_approved,
    unread_why,
    voided_by_fragment,
)
from fr.triage.batch import QueueEntry
from fr.triage.batch_drive import (
    Pass,
    Snapshot,
    queue_snapshot,
)
from fr.triage.batch_drive_types import LivePr
from fr.triage.handback_rules import takes_message
from fr.triage.mergeability import conflicting
from fr.triage.model import (
    PLANLESS_HELD,
    ApprovalEvent,
    Batch,
    ConflictEvent,
    CursorPosition,
    CursorRead,
    QueueEjectEvent,
)
from fr.triage.wave_queue import (
    OtherEntry,
    QueueSnapshot,
    base_refusal,
    current_record,
    entry_key,
    live_halt,
    old_pre,
    queue_held_reason,
    queue_unproven,
    retry_command,
    state_kind,
    unheld,
)

DeliveredState = Literal["delivered", "at-step", "no-cursor", "unread", "no-clone", "stale-head"]
VerdictKind = Literal[
    "queue-held",
    "approved-not-delivered",
    "not-delivered",
    "ci-red",
    "ci-running",
    "gate-held",
    "other-base",
    "approval-voided",
    "conflicting",
    "approval-unread",
    "ready-for-approval",
    "queue-unproven",
    "merges-next",
    "queued-behind",
    "not-queued",
    "not-open",
]
_LINES: dict[VerdictKind, str] = {
    "queue-held": "Not ready: queue held: {r}",
    "approved-not-delivered": "Approved, not delivered",
    "not-delivered": "Not ready: not delivered: {r}",
    "ci-red": "Not ready: CI red: {r}",
    "ci-running": "Not ready: CI running",
    "gate-held": "Not ready: held by a pre-merge gate",
    "other-base": "Not ready: {r}",
    "approval-voided": "Approval voided by {r}: re-label once Ready for approval",
    "conflicting": "Not ready: conflicting: {r}",
    "approval-unread": "Not ready: {r}",
    "ready-for-approval": "Ready for approval",
    "queue-unproven": "Approved, held: its evidence relies on the merge queue, and {r}",
    "merges-next": "Approved, merges next",
    "queued-behind": "Approved, queued behind {r}",
    "not-queued": "Approved, {r}",
    "not-open": "Not ready: no open PR",
}

NO_CURSOR_ACTION = "merge it by hand after review, or deliver it through a run"
"""R12: the next action of a batch PR whose head carries no run cursor naming its branch."""

UNREAD_ACTION = "none: the driver reads the label again"

Mover = Literal["session", "driver", "operator"]


@dataclass(frozen=True)
class Delivered:
    """R1: whether the batch PR's run delivered at its live head, and the reason when not."""

    state: DeliveredState
    reason: str = ""
    cause: str = ""  # an `unread` read's cause, from facts (l-errors-r2); "" when unknown

    @property
    def ok(self) -> bool:
        return self.state == "delivered"


@dataclass(frozen=True)
class ReadinessFacts:
    """R6: what the verdict came from, one line each, and the next action's *link* (a URL) or
    *command* (the pane focus command a session-owned verdict names; never a link)."""

    delivered: str
    ci: str
    merge: str
    approval: str
    whose_move: str
    next_action: str
    link: str
    command: str = ""


@dataclass(frozen=True)
class Readiness:
    """One batch PR's verdict (R5): its *kind*, the line the page leads with (*verdict*),
    the *reason* inside it, the R6 *facts*, R1's *delivered*, whether its approval is valid
    (*approved*) and whether the queue *admits* it."""

    kind: VerdictKind
    verdict: str
    reason: str
    facts: ReadinessFacts
    admits: bool
    delivered: Delivered
    approved: bool = False
    entry: OtherEntry | None = None  # R8: the non-batch queue entry this verdict is about
    uncounted: str = ""  # why the label on it does not count, in a repo with `approvers:`
    unread: str = ""  # that whether it counts was not read, and why (`approval.unread_why`)
    # whose move it is, the value `whose_move` words (spec 2027-01-batch-wave-operations R10)
    mover: Mover = field(kw_only=True)


def _short(sha: str) -> str:
    return sha[:12] if sha else "an unread head"


def delivered(batch: Batch, pr: LivePr, qs: QueueSnapshot) -> Delivered:
    """R1 from `qs.cursors`: the cursor's read status, the head it was read at and its
    folded position, compared with the PR's live head."""
    read = qs.cursors.get(batch.id)
    if read is None or read[2] is None:
        return Delivered("unread", "the run cursor was not read")
    head, position, status = read
    if status == "no-clone":
        return Delivered("no-clone", f"no clone of {qs.repo} to read the run cursor from")
    if status != "read":
        why = qs.cursor_details.get(batch.id, "")
        tail = f": {why}" if why else ""
        return Delivered("unread", f"the run cursor at {_short(head)} could not be read{tail}", why)
    if head != pr.head:
        why = f"the run cursor was read at {_short(head)}, the PR is at {_short(pr.head)}"
        return Delivered("stale-head", why)
    if position is None:
        return Delivered("no-cursor", f"no run cursor names {pr.head_ref or 'its branch'}")
    if position.kind != "deliver-done":
        return Delivered("at-step", f"run {position.run} is at {position.step}")
    return Delivered("delivered")


def _admission(batch: Batch, pr: LivePr, qs: QueueSnapshot, approved: bool) -> bool:
    """Wave-merge-queue R3 for a batch entry, before delivered. A repo the driver holds
    (`QueueConfig.hold`, triage-board-fixes R3) admits nothing."""
    if qs.stages.get(batch.id) != "pr-open" or qs.config.hold:
        return False
    if qs.eligible is not None and batch.id not in qs.eligible:
        return False
    return approved and not gated(batch.id, pr, qs) and not base_refusal(pr, qs) \
        and pr.checks == "green" and not conflicting(pr.mergeable, pr.merge_state) \
        and not queue_unproven(qs, batch.id, pr)  # fmt: skip


GATED_WHY = "gate:ops-pre is not passed (`fr ops gate --run <id> --gate ops-pre`)"
"""The reason a gated entry is not admitted (R29c), as the readiness verdict carries it."""


def gated_why(key: str, pr: LivePr, qs: QueueSnapshot) -> str:
    """`GATED_WHY`, plus why the plan holds it when no label does (review t8-a1), or the plan
    read that failed when only that doubt makes an old `gate:devops` hold (l-errors-r7)."""
    labels = [n for n in pr.labels or () if str(n) != OPS_PRE_PASSED.name]
    head, position, read = qs.cursors.get(key, ("", None, None))
    if pre_merge_held(labels, old_pre=False):
        return GATED_WHY
    labelled = bool(pre_merge_held(labels, old_pre=True))
    if read != "read" or head != pr.head or position is None:
        why = "its run cursor was not read at the PR's head"
    elif position.pre_ops_unread in PLANLESS_HELD:
        return position.pre_ops_unread  # `fr ops gate` cannot pass it (gh#2174)
    elif position.pre_ops_unread:
        if labelled:
            return f"{GATED_WHY}; an old gate label holds it because {position.pre_ops_unread}"
        why = f"its run's plan could not be read: {position.pre_ops_unread}"
    else:
        why = "its run's plan has a pre-merge op"
    return GATED_WHY if labelled else f"{GATED_WHY}; {why}, label or not"


def held_why(r: Readiness, key: str, pr: LivePr, qs: QueueSnapshot) -> str:
    """What the pass's `held` action says of approved batch *key* that the queue does not
    admit while it is not delivered, gated, or `queue-unproven`: for the last, the verdict
    and the next move (queue-delivery-evidence R7), which `fr triage batch merge` repeats."""
    if r.kind == "queue-unproven":
        return f"{r.verdict}; next: {r.facts.next_action}"
    if not r.delivered.ok:
        return f"approved, not delivered: {r.delivered.reason}"
    doubt = gated_why(key, pr, qs)  # gh#2174: a review lifts a planless hold, not `fr ops gate`
    return doubt if doubt in PLANLESS_HELD else awaiting_ops_pre(pr.number)


def plan_holds(key: str, pr: LivePr, qs: QueueSnapshot) -> bool:
    """R29a (review t8-a1): a batch whose run's plan, read at the PR's live head, has an op of
    `phase: pre-merge` waits for ops-pre whatever its labels say, since a label is removable by
    anyone who can triage; a cursor or plan this pass could not read holds it too (fail
    closed, `old_pre`). An operator entry has no run, so its label is its whole hold (R29)."""
    if any(o.key == key for o in qs.others):
        return False
    return old_pre(qs, key, pr)


def gated(key: str, pr: LivePr, qs: QueueSnapshot) -> bool:
    """R29c: a gate:ops-pre entry waits for the pass of the pre-merge unit, as the driver
    settled it (`qs.released`: a write-access adder, the unit's marker, the same diff). A
    `gate:ops-pre-passed` label on the PR is never the pass by itself, so the hold is read
    without it. The driver holds an approved PR for DevOps by this test itself, whatever its
    verdict (CI, the queue). The plan's own pre-merge op holds it with no label (t8-a1)."""
    labels = [n for n in pr.labels or () if str(n) != OPS_PRE_PASSED.name]
    held = pre_merge_held(labels, old_pre=old_pre(qs, key, pr))  # R29b: by the plan
    return (bool(held) or plan_holds(key, pr, qs)) and key not in qs.released


def _voided_sha(batch: Batch, pr: LivePr, verdict: ApprovalVerdict | None) -> str | None:
    """R3: the push that voided the approval, None when none did. Before settlement
    (`Void`) the live head; after it, the last approval event's `voided_at` (never
    `approval.voided_at()`, which returns the approved head). A `Held` verdict (the label
    is on, its patch-id unreadable) is no void: an older event's push does not speak for it,
    and neither does a `Waiting` one or an approval its removed label ended (queue-followups
    R1, R2), nor one a label that does not count ended while it stays on."""
    if isinstance(verdict, Void):
        return pr.head
    if isinstance(verdict, Unlabelled) and verdict.kept:
        return None
    if isinstance(verdict, Held | Waiting) or (verdict is not None and is_approved(verdict)):
        return None
    if ended_by_label(batch.events, pr.number):
        return None
    last = [e for e in batch.events if isinstance(e, ApprovalEvent) and e.pr == pr.number]
    return last[-1].voided_at if last else None


def _voided_by(batch: Batch, pr: LivePr, verdict: ApprovalVerdict | None) -> str:
    """What voided the approval, as the board says it: a push, or a change of its change
    fragment on `fr` (spec 2026-12-batch-release-fragment-pin R7), which moves no head."""
    fragment = (
        verdict.by == "fragment" if isinstance(verdict, Void)
        else voided_by_fragment(batch.events, pr.number)
    )  # fmt: skip
    return "a change of its change fragment" if fragment else "a push"


def _conflict_paths(
    key: str, events: Sequence[object], pr: LivePr, qs: QueueSnapshot
) -> tuple[str, ...]:
    """The paths a conflict at the PR's live head names: the executor's, else the probe's
    (a batch's `conflict` *events*)."""
    met = qs.conflicts.get(key)
    if met is not None and met.head == pr.head:
        return met.paths
    for event in reversed(events):
        if isinstance(event, ConflictEvent) and event.head == pr.head:
            return tuple(event.paths)
    return ()


def _ci_fact(pr: LivePr) -> str:
    at = f"at {_short(pr.head)}"
    if pr.checks == "failing":
        return f"red: {', '.join(pr.failing) or 'checks failing'} {at}"
    return f"{'green' if pr.checks == 'green' else 'running'} {at}"


def _merge_fact(batch: Batch, pr: LivePr, qs: QueueSnapshot) -> str:
    if conflicting(pr.mergeable, pr.merge_state):
        paths = _conflict_paths(batch.id, batch.events, pr, qs)
        return f"conflicting: {', '.join(paths)}" if paths else "conflicting"
    if pr.merge_state == "BEHIND":
        return "behind"
    return "clean" if pr.mergeable == "MERGEABLE" else "unknown"


def _approval_fact(
    verdict: ApprovalVerdict | None, voided: str | None, ended: bool, by: str = "a push"
) -> str:
    if isinstance(verdict, Approved):
        return f"recorded at {_short(verdict.approved_head)}"
    if isinstance(verdict, First):
        return f"recorded at {_short(verdict.head)}"
    if isinstance(verdict, Held):
        return f"held unreadable: {verdict.why}"
    if isinstance(verdict, Waiting):
        return f"approved, {verdict.why}"
    if unread := unread_why(verdict):
        return unread
    if isinstance(verdict, Unlabelled) and verdict.why:
        return f"label not counted: {verdict.why}"
    if ended:
        return "ended: label removed"
    if voided is not None:
        return f"voided by {by} at {_short(voided)}"
    return "none"


def _mover(kind: VerdictKind, d: Delivered) -> Mover:
    """Whose move a verdict is. Not delivered: the session's while its run works; the
    driver's for a head it reads again next pass (another head, or a read never asked); the
    operator's for no cursor (R12), no clone, and a read that failed with a known cause: the
    driver re-reads it every pass, and it already failed (l-errors-r3, `cursor_remedy`). A
    head no run cursor names is the operator's whatever else holds: no run's session works on
    it, and its next action is to merge it by hand or deliver it (R12, `_next`)."""
    if d.state == "no-cursor":
        return "operator"
    if kind in ("approved-not-delivered", "not-delivered"):
        if d.state == "at-step":
            return "session"
        known = d.state == "unread" and d.cause
        return "driver" if d.state in ("unread", "stale-head") and not known else "operator"
    if kind in ("ci-red", "conflicting"):
        return "session"
    drivers = ("ci-running", "approval-unread", "merges-next", "queued-behind")
    return "driver" if kind in drivers else "operator"


def _whose_move(mover: Mover, batch: Batch, qs: QueueSnapshot) -> str:
    if mover != "session":
        return "the driver" if mover == "driver" else "the operator"
    status = qs.sessions.get(batch.id)
    if takes_message(status):
        since = qs.head_changed.get(batch.id)
        if since is None:
            return "the session, idle"
        return f"the session, idle for {int((qs.now - since).total_seconds() // 60)} minutes"
    if status == "absent":
        return f"the operator (the session is {status})"
    return "the session, working"


QUEUE_MERGES = "none: the queue merges it"


def _moved(r: Readiness, mover: Mover, batch: Batch | None, qs: QueueSnapshot | None,
           action: str, link: str, command: str = "") -> Readiness:  # fmt: skip
    """*r* with whose move it is, the words that say so and the next action, always set
    together (spec 2027-01-batch-wave-operations R10, R17): a verdict whose kind or mover
    changes keeps nothing of the old one's. An absent session's move is the operator's."""
    words = f"the {mover}"
    if mover == "session" and batch is not None and qs is not None:
        words = _whose_move(mover, batch, qs)
        mover = "operator" if qs.sessions.get(batch.id) == "absent" else mover
    facts = replace(r.facts, whose_move=words, next_action=action, link=link, command=command)
    return replace(r, mover=mover, facts=facts)


def _next(kind: VerdictKind, d: Delivered, mover: Mover, batch: Batch, pr: LivePr,
          qs: QueueSnapshot) -> tuple[str, str, str]:  # fmt: skip
    """R6's next action, its link (the PR or its checks tab) and its command (the pane focus)."""
    if d.state == "no-cursor":
        return NO_CURSOR_ACTION, pr.url, ""
    if (remedy := cursor_remedy(d, qs.repo)) and kind in (
        "approved-not-delivered",
        "not-delivered",
    ):
        return remedy, pr.url, ""
    if kind in ("ci-red", "ci-running"):
        what = "fix the failing checks" if kind == "ci-red" else "wait for CI"
        return what, f"{pr.url}/checks" if pr.url else "", ""
    if mover == "session":
        focus = shlex.join(["fr", "triage", "batch", "focus", batch.id, *qs.scope_args])
        return "let the session finish, or focus it", pr.url, focus
    actions: dict[str, str] = {
        "approval-voided": "re-label `approved-fr` once the PR reads Ready for approval",
        "approval-unread": UNREAD_ACTION,
        "ready-for-approval": "review the PR and label it `approved-fr`",
        "merges-next": QUEUE_MERGES,
        "queued-behind": QUEUE_MERGES,
        "gate-held": "pass the DevOps stage",
        "queue-unproven": (
            UNREAD_ENFORCEMENT_ACTION if qs.enforcement.state == "unread"
            else LAPSED_ACTION
        ),
    }  # fmt: skip
    return actions.get(kind, "look at the PR"), pr.url, ""


LAPSED_ACTION = (
    "restore what the reason names, or have the session deliver again on the current base: "
    "reopen `deliver` (`fr run adopt <plan> --supersede --pr <url> --yes`, or for a debug run "
    "`fr run reshape <run-id> --reopen-debug --yes`, which reopens the declaration and the "
    "review too, so review again first), fetch the base, and give it a full-suite log "
    "(`tests: ci` counts only from a newer pull-request run that also reports the new base)"
)
"""R7: what the operator does about evidence that relies on a queue the forge stopped
enforcing. The run is delivered, so its session reopens `deliver` first."""

UNREAD_ENFORCEMENT_ACTION = "none: the driver reads it again"


def cursor_remedy(d: Delivered, repo: str) -> str:
    """What the operator does about a run cursor the driver cannot read (l-errors-r3), ""
    when it is not theirs (`_mover`): clone the repo, or fix the read's known cause. The
    card's next action and the Needs-you row both say it."""
    if d.state == "no-clone":
        return f"clone {repo} on the driver host"
    if d.state == "unread" and d.cause:
        return f"fix what stops the run cursor being read: {d.cause}"
    return ""


def _decide(batch: Batch, pr: LivePr, qs: QueueSnapshot, d: Delivered,
            approved: bool, voided: str | None,
            unread: str, by: str) -> tuple[VerdictKind, str]:  # fmt: skip
    """R5, in `R5_ORDER`: the first verdict that applies, and its reason."""
    held = queue_held_reason(qs)
    if held:
        return "queue-held", held
    if not d.ok:
        return ("approved-not-delivered", d.reason) if approved else ("not-delivered", d.reason)
    if pr.checks == "failing":
        return "ci-red", ", ".join(pr.failing) or "checks failing"
    if pr.checks != "green":
        return "ci-running", ""
    if gated(batch.id, pr, qs):
        return "gate-held", gated_why(batch.id, pr, qs)
    refused = base_refusal(pr, qs)
    if refused:
        return "other-base", refused.removeprefix("is ")
    if voided is not None:
        return "approval-voided", f"{by} at {_short(voided)}"
    if conflicting(pr.mergeable, pr.merge_state):  # gates-and-queue R29: approved or not
        paths = _conflict_paths(batch.id, batch.events, pr, qs)
        return "conflicting", ", ".join(paths) or "paths unknown"
    if unread:
        return "approval-unread", unread
    if approved and (held := queue_unproven(qs, batch.id, pr)):
        return "queue-unproven", held
    return ("merges-next", "") if approved else ("ready-for-approval", "")


def batch_readiness(batch: Batch, qs: QueueSnapshot) -> Readiness:
    """*batch*'s verdict, facts and admission over *qs* (R1-R6)."""
    pr = qs.live.get(batch.id)
    verdict = qs.approvals.get(batch.id)
    if pr is None or pr.state != "OPEN":
        facts = ReadinessFacts("unknown", "unknown", "unknown", "none", "the driver", "", "")
        return Readiness("not-open", _LINES["not-open"], "", facts, False,
                         Delivered("unread", "no open PR"), mover="driver")  # fmt: skip
    d = delivered(batch, pr, qs)
    approved = verdict is not None and is_approved(verdict)
    voided = _voided_sha(batch, pr, verdict)
    unread, by = unread_why(verdict), _voided_by(batch, pr, verdict)
    kind, reason = _decide(batch, pr, qs, d, approved, voided, unread, by)
    mover = _mover(kind, d)
    if kind == "queue-unproven" and qs.enforcement.state == "unread":
        mover = "driver"  # it reads the forge again next pass
    rerun = pr.rerun.kind if kind == "ci-red" and pr.rerun is not None else "red"
    if rerun != "red":
        mover = "driver"  # the driver re-runs a cancelled-only gate (triage-board-fixes R2)
    action, link, command = _next(kind, d, mover, batch, pr, qs)
    if rerun != "red":
        action = ("none: the driver re-runs CI" if rerun == "rerun"
                  else "none: the driver awaits its CI re-run")  # fmt: skip
    if kind == "ready-for-approval" and isinstance(verdict, Unlabelled) and verdict.why:
        action = f"the label does not count: {verdict.why}"  # which ends with any remedy
    if reason in PLANLESS_HELD:
        action = reason  # not the DevOps stage's to pass (gh#2174)
    facts = ReadinessFacts(
        delivered="yes" if d.ok else d.reason,
        ci=_ci_fact(pr),
        merge=_merge_fact(batch, pr, qs),
        approval=_approval_fact(
            verdict, voided, voided is None and ended_by_label(batch.events, pr.number), by
        ),
        whose_move="",
        next_action="",
        link="",
    )
    admits = d.ok and _admission(batch, pr, qs, approved)
    kept = isinstance(verdict, Unlabelled) and verdict.kept and not unread
    uncounted = verdict.why if kept and isinstance(verdict, Unlabelled) else ""
    made = Readiness(kind, _LINES[kind].format(r=reason), reason, facts, admits, d, approved,
                     uncounted=uncounted, unread=unread, mover=mover)  # fmt: skip
    return _moved(made, mover, batch, qs, action, link, command)


def snapshot_readiness(snap: Snapshot, batch: Batch) -> Readiness:
    """*batch*'s verdict over a pass's `Snapshot`, through the slice its repo's queue reads
    (`queue_snapshot`): the board asks it before it asks for a label (R4)."""
    return batch_readiness(batch, queue_snapshot(snap, snap.repos.get(batch.id, "")))


def fact_cursors(
    queue: Iterable[QueueEntry],
) -> dict[str, tuple[str, CursorPosition | None, CursorRead | None]]:
    """Each queued batch's run cursor as collect read it (R1): the head it was read at, its
    folded position and the read status. The driver and the board both build
    `Snapshot.cursors` with it, so the verdict reads one input path."""
    return {e.batch.id: (e.pr.head_oid, e.pr.cursor, e.pr.cursor_read) for e in queue}


def fact_cursor_details(queue: Iterable[QueueEntry]) -> dict[str, str]:
    """Each queued batch's `unread` cursor read's cause as collect stored it (l-errors-r2):
    `Snapshot.cursor_details`, beside `fact_cursors`."""
    return {e.batch.id: e.pr.cursor_detail for e in queue if e.pr.cursor_detail}


def _ejected(key: str, qs: QueueSnapshot | None) -> str | None:
    """Why *key* left the queue at its live head (it waits for the head to move), or is set
    aside there on an infrastructure hold (spec 2026-12-batch-ci-reliability R13), else None."""
    from fr.triage.queue_timeout import hold_reason
    from fr.triage.wave_queue import current_record, replay

    pr = qs.live.get(key) if qs is not None else None
    if qs is None or pr is None:
        return None
    record = current_record(qs)
    if record is not None and (held := hold_reason(replay(record), key, pr.head)) is not None:
        return held
    events = [e for rec in qs.records for e in rec.events if isinstance(e, QueueEjectEvent)]
    last = next((e for e in reversed(events) if entry_key(e.entry) == key), None)
    if last is None or last.head != pr.head:
        return None
    why = f"{last.reason}: {last.detail}" if last.detail else last.reason
    return f"ejected at {_short(pr.head)} ({why}): re-enters once its head moves"


def in_queue_order(
    r: Readiness, key: str, order: Sequence[str], qs: QueueSnapshot | None = None
) -> Readiness:
    """An approved verdict placed in the plan's entry *order* (R5's last pair): merges next
    when *key* leads it, queued behind the entry before it, and `not-queued` when the plan
    did not place it (ejected at its live head, by *qs*'s records, or not placed this pass).
    Each is the driver's move, and its next action is its own kind's."""
    if r.kind not in ("merges-next", "queued-behind"):
        return r
    word = "Admitted" if r.entry is not None else "Approved"
    if key not in order:
        why = _ejected(key, qs) or "not in the queue this pass"
        line = _LINES["not-queued"].format(r=why).replace("Approved", word, 1)
        out = replace(r, kind="not-queued", reason=why, verdict=line)
        return _moved(out, "driver", None, qs, f"none: {why}", r.facts.link)
    at = list(order).index(key)
    kind: VerdictKind = "merges-next" if at == 0 else "queued-behind"
    ahead = "" if at == 0 else order[at - 1]
    line = _LINES[kind].format(r=ahead).replace("Approved", word, 1)
    placed = replace(r, kind=kind, reason=ahead, verdict=line)
    return _moved(placed, "driver", None, qs, QUEUE_MERGES, r.facts.link)


def merge_refusal(names: Sequence[str], plan: Pass) -> str:
    """Why `fr triage batch merge` refuses its named batches after *plan*'s pass, "" when it
    does not: the pass holds them (`awaiting`), and the readiness verdict says why. Only a
    batch with no valid approval is "not approved", with the reason when a label is on it that
    does not count in a repo with an `approvers:` list; an approved one the pass holds names its
    hold (not delivered, R1; awaiting DevOps, fr-ops R14), never the label, and one whose label was
    not read says that."""
    verdicts = {k: r for q in plan.queues for k, r in q.readiness.items()}
    why = {a.batch: a.detail for a in plan.actions if a.kind == "held"}  # approved holds only
    held = [n for n in names if n in plan.awaiting]
    known = {k for k, r in verdicts.items() if r.approved or r.unread}
    unapproved = [n for n in held if n not in why and n not in known]
    if unapproved:
        said = "".join(f"; {n}: {verdicts[n].uncounted}" for n in unapproved
                       if n in verdicts and verdicts[n].uncounted)  # fmt: skip
        return (f"not approved: {', '.join(unapproved)}: fr merges a batch PR only with the "
                f"operator's `{APPROVED_FR.name}` label on it{said}")  # fmt: skip
    lines = [f"{n}: {why.get(n) or verdicts[n].verdict}" for n in held]
    return f"not ready: {'; '.join(lines)}" if lines else ""


def held_readiness(key: str, qs: QueueSnapshot, state: str) -> Readiness:
    """The verdict of entry *key* in a repo the board read as held (`QueueConfig.hold`,
    triage-board-fixes R3): the hold only where nothing else stops the PR, else the verdict it
    has without it, so the card names who really moves next. *state* is its queue state: the
    operator moves only when that is the hold itself; a PR the queue ejected waits for its
    session, and one that waits for something else keeps its mover: the operator when the queue
    is halted too, whose next action names the hold, the halt and what lifts it."""
    batch = next((b for b in qs.batches if b.id == key), None)

    def judged(at: QueueSnapshot) -> Readiness:
        return batch_readiness(batch, at) if batch is not None else operator_readiness(key, at)

    free = judged(unheld(qs))
    if not free.admits and free.kind not in ("merges-next", "queued-behind"):
        return free
    held = judged(qs)
    if batch is None or state == f"waiting: {qs.config.hold}":
        return held
    mover, action = free.mover, f"none: {state}"
    if state_kind(state) in ("red", "conflicts"):
        mover, action = "session", f"answer the queue's eject: {state}"
    elif mover == "operator":
        action = f"queue held: {qs.config.hold}; {free.reason}"
        record = current_record(qs)
        if record is not None and live_halt(record, qs) is not None:
            action += f"; once you fix the cause, run `{retry_command(qs)} --yes`"
    return _moved(held, mover, batch, qs, action, held.facts.link)


def operator_readiness(key: str, qs: QueueSnapshot) -> Readiness:
    """The verdict of an operator entry (spec 2026-12-09-gates-and-queue R29): the one rule a
    batch's PR meets too, less delivered, which only a batch's run can be. It is listed (its
    `approved-fr` was recorded at its head), open, its own head green, not conflicting, on the
    default branch and not held by `gate:ops-pre`. A key that is no entry is `not-open`, or, when
    its label does not count (`qs.approvals`), `ready-for-approval` with why, or `approval-unread`
    when that was not read."""
    entry = next((o for o in qs.others if o.key == key), None)
    pr = qs.live.get(key)
    verdict = qs.approvals.get(key)
    kind: VerdictKind
    if entry is None and isinstance(verdict, Unlabelled) and verdict.why:
        unread = unread_why(verdict)
        kind = "approval-unread" if unread else "ready-for-approval"
        facts = ReadinessFacts(
            delivered="not a batch: the operator added it", ci="unknown", merge="unknown",
            approval=_approval_fact(verdict, None, False),
            whose_move="the driver" if unread else "the operator",
            next_action=UNREAD_ACTION if unread else f"the label does not count: {verdict.why}",
            link="",
        )  # fmt: skip
        return Readiness(kind, _LINES[kind].format(r=unread), unread or verdict.why, facts, False,
                         Delivered("delivered", ""), uncounted="" if unread else verdict.why,
                         unread=unread, mover="driver" if unread else "operator")  # fmt: skip
    if entry is None or pr is None or pr.state != "OPEN":
        facts = ReadinessFacts("unknown", "unknown", "unknown", "none", "the driver", "", "")
        return Readiness("not-open", _LINES["not-open"], "", facts, False,
                         Delivered("unread", "no open PR"), entry=entry,
                         mover="driver")  # fmt: skip
    refused = base_refusal(pr, qs)
    if held := queue_held_reason(qs):
        kind, reason = "queue-held", held
    elif pr.checks == "failing":
        kind, reason = "ci-red", ", ".join(pr.failing) or "checks failing"
    elif pr.checks != "green":
        kind, reason = "ci-running", ""
    elif gated(key, pr, qs):
        kind, reason = "gate-held", gated_why(key, pr, qs)
    elif refused:
        kind, reason = "other-base", refused.removeprefix("is ")
    elif conflicting(pr.mergeable, pr.merge_state):
        kind, reason = "conflicting", ", ".join(_conflict_paths(key, (), pr, qs)) or "paths unknown"
    else:
        kind, reason = "merges-next", ""
    mover: Mover = "driver" if kind in ("ci-running", "merges-next", "queue-held") else "operator"
    action = {
        "ci-red": "fix the failing checks",
        "ci-running": "wait for CI",
        "gate-held": "pass the DevOps stage",
        "other-base": "retarget the PR",
        "conflicting": "resolve the conflict on its branch",
    }.get(kind, QUEUE_MERGES)
    link = f"{pr.url}/checks" if pr.url and kind in ("ci-red", "ci-running") else pr.url
    facts = ReadinessFacts(
        delivered="not a batch: the operator added it",
        ci=_ci_fact(pr),
        merge="conflicting" if conflicting(pr.mergeable, pr.merge_state) else "clean",
        approval="recorded",
        whose_move="the driver" if mover == "driver" else "the operator",
        next_action=action,
        link=link,
    )
    line = _LINES[kind].format(r=reason)
    return Readiness(kind, line, reason, facts, kind == "merges-next",
                     Delivered("delivered", ""), approved=True, entry=entry,
                     mover=mover)  # fmt: skip
