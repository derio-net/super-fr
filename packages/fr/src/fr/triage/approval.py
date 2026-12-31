"""The approval gate (spec 2026-10-11-merge-train-safety §A, R1-R2, R4).

`approval_verdict` is pure: the batch's events, the PR's number, live head, labels and
patch-id in, one `ApprovalVerdict` out. The walk, the board and every merge path read it,
so a PR is approved the same way everywhere. `settle_approvals` is the one place an
approval is recorded or voided; it reaches the forge only through the `GhClient` passed
in, the judgements file only through the writer passed in, and git only through the
`patch_id_of` reader passed in: this module runs no git.

The verdict rule (spec 2026-11-19-wave-merge-queue R12, §E): approval is pinned to
content. With no `approved-fr` label the PR is `Unlabelled`; with the label and no live
approval it is `First`. A live approval is `Approved` while the PR's live patch-id equals
one fr recorded since it (`approved_patch_ids`: the approval's own, and each of fr's own
updates' after it), at a head that follows the approved one only by moves that cannot change
the diff (`Checkout.clean_succession`: the approved head is an ancestor and every commit
between is an empty non-merge commit or a merge whose tree is the automatic merge of its
parents, so a conflict-free merge of `main` and an empty commit keep it; l-security-r1).
`git patch-id` drops hunk line numbers, so it alone would pass a push that moves an
otherwise identical hunk; the succession check is what refuses that.
Otherwise, and for an approval recorded before schema 13 (no patch-id), it is `Approved`
only while fr's own recorded updates lead
from the approved head to the live one (`reaches`): the approved head itself, or an update
the retired merge train recorded. Nothing writes an `update` event any more (the queue never
touches a PR branch, R22): `reaches` and the pinned ids of `UpdateEvent` stay only so that a
`judgements.yaml` written before that still judges its open PRs as it did. Anything else is `Void`:
a push fr did not make that changes the PR's own diff, whitespace and binary edits
included, a moved hunk, a hand-edited merge resolution, a rewrite of the branch. A live
patch-id or succession that git cannot read is `Held`, never `Void` (l-errors-r4): the
label stays, nothing is recorded, and the entry waits for a pass that can read.

The label's lifecycle (spec 2026-11-27-queue-followups R1-R3). A label removed while an
approval is live ends it: fr records the end (`voided_at` the live head) and writes nothing
to the forge. A label on a batch PR with no live approval, whose live head the forge reads
conflicting and a `conflict` event names (a conflict the queue cannot resolve), is
`Waiting`: nothing is recorded until a pass reads either condition false, which records it
at that head (`First`). Every label fr removes is explained by one marked PR comment per
voided head, or, when the change fragment changed, per voided approval (`void_comment`).

Whose label counts (specs 2026-11-29-release-app-hardening-2 R1-R3 and
2026-12/batch-only-operator-approves R2-R5). `judge_label` is the one verdict the settle
functions, the driver's snapshot and the pages take. In a repo with no `approvers:` list, the
adder of the label is asked only before a NEW approval is recorded: it must hold write
permission; a recorded one stays under the patch-id rules above. In a repo with the list, every
pass asks, in this order:

- `preapproved-fr` counts (an approver added it last) and a live record exists: the record decides,
  whoever added `approved-fr`, but a listed login's label at the live diff comes before a void;
- a listed login, at the live diff: it counts, by the record or as a first approval;
- a listed login, at another diff than the live one a record approves: the record is ended;
- any other login: a live record is ended;
- what cannot be read, or a labelled head that cannot be told: not approved this pass, and the
  record stays. A `preapproved-fr` that cannot be read ends no record either.

A failed read is not "not approved": whether the label counts is then unknown, the verdict carries
it (`Unlabelled.unread`), and every reader asks `unread_why`. Nothing is ended, voided or landed on
it, a train that holds the PR stays as it is, and the next pass reads again.

An ended record keeps the label, writes nothing to the forge and says why. A marker counts only
from an author who holds write permission.

Where a first approval is recorded (spec 2026-12-07-gates-and-queue R33, #1815): at the head the
approver labelled, the newest pushed before the label event (`fr.triage.labelled_head`), not at
the live head the approver may never have seen. A head that moved after the label stands only
as a clean succession by patch-id; an order the forge's push record cannot tell, or a move that
changed the diff, records nothing and reads `unapproved`.

`judge_approval` is the reading of the content under it: it reads the live patch-id
only for a labelled PR, and reads it once more against a refetched default branch before
a mismatch voids (a merge base newer than the clone's copy of the default branch moves
the id; the re-read tells that from a real change).

The change fragment (spec 2026-12-batch-release-fragment-pin R6 to R12). Under quiet a PR's
fragment is on `fr`, outside its diff, so an approval also records the fragment's digest
(`fr.triage.approved_fragment`), which the patch-id reader carries as its `fragments` (None
under `repo`, where the fragment is in the diff). A digest that differs from the recorded one
voids the approval as a changed diff does (`Void.by`, recorded as `voided_by: fragment`); one
that cannot be read holds it. A first label is recorded only while the fragment is the one that
stood when the label was added, and an approval recorded with no digest is judged by the one
that stood when it was recorded: pinned to it when unchanged, voided when changed, held when
that cannot be told. In a repo with an `approvers:` list both rules hold: a listed login's label
added again after the fragment changed approves the new one, as it does a new diff; any other
login's never does.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal, Protocol

from fr.labels import APPROVED_FR, OPS_PRE_PASSED, PRE_PASS_LABELS
from fr.triage.approved_fragment import Head, PassFragments, head_of
from fr.triage.approved_fragment import Unread as FragmentUnread
from fr.triage.label_trust import (
    Trust,
    Trusted,
    TrustReader,
    Uncounted,
    Unread,
    Untrusted,
    approval_adder,
    author_trusted,
    label_added_at,
    label_trusted,
    preapproval,
)
from fr.triage.labelled_head import Labelled, Refused, first_head
from fr.triage.logins import comment_login
from fr.triage.model import (
    ApprovalEvent,
    Batch,
    BatchEvent,
    ConflictEvent,
    QueueApprovalEvent,
    QueueEntryRef,
    QueueReleaseEvent,
    UpdateEvent,
    VoidCause,
)
from fr.verification.lifecycle import RELEASE_RE, Lifecycle, Source, unbound_pre
from fr.verification.lifecycle import release_marker as lifecycle_release_marker

if TYPE_CHECKING:
    from fr.triage.wave_queue import RefusedBuild


@dataclass(frozen=True)
class Approved:
    """The label is on, and fr's own updates lead from *approved_head* to the head. *pin* is
    the fragment digest to record on an approval that holds none yet (R10)."""

    approved_head: str
    pin: str | None = None


@dataclass(frozen=True)
class Unlabelled:
    """The label is absent: a recorded approval does not outlive its label. *why* is set
    when the label is on but does not count (its adder may not approve, or could not be read:
    release-app-hardening-2 R1, lens l-errors-r2b), so the board can say so. *kept*: in a repo
    with an `approvers:` list, where fr leaves such a label on, so no push or removal of it is
    what ended the approval. *unread*: the failed read behind it (`unread_why`)."""

    why: str = ""
    kept: bool = False
    unread: Unread | None = None


@dataclass(frozen=True)
class First:
    """The label is on and no approval is live: *head* is the one to record."""

    head: str


@dataclass(frozen=True)
class Void:
    """The label is on, but the head moved away from *approved_head* by a push fr did
    not make, or, *by* `fragment`, the PR's change fragment changed (R7)."""

    approved_head: str
    by: VoidCause | None = None


@dataclass(frozen=True)
class Held:
    """The label is on and an approval is live, but git could not say whether the head is
    still the approved diff (*why*), and `reaches` does not prove it: neither approved nor
    voided this pass (l-errors-r4). *lasting*, *since* and *cause* are `Unread`'s."""

    approved_head: str
    why: str
    lasting: bool = False
    since: datetime | None = None
    cause: str = ""


@dataclass(frozen=True)
class Waiting:
    """The label is on and no approval is live, but *head* has a conflict the queue cannot
    resolve (R2): nothing is recorded, and the PR is no queue member, until a head without
    one. A non-batch entry never waits."""

    head: str
    why: str


ApprovalVerdict = Approved | Unlabelled | First | Void | Held | Waiting

WAITS_WHY = "waits for a conflict-free head"
NOT_READ = f"the {APPROVED_FR.name} label: not counted: who added it was not read here"
"""Why a label counts for nothing where nobody read who added it: a gap is no approval."""
UNREAD_HERE = Unlabelled(NOT_READ, kept=True, unread=Unread("who added it was not read here"))
"""The verdict of such a label in a repo with an `approvers:` list."""


def not_read(verdict: ApprovalVerdict) -> ApprovalVerdict:
    """*verdict*, from the facts alone, in a repo with an `approvers:` list: a label counts there
    only once its adder was read, a recorded approval's included."""
    return verdict if isinstance(verdict, Unlabelled) else UNREAD_HERE


def unread_why(verdict: ApprovalVerdict | None) -> str:
    """What to say of *verdict* when whether its label counts is unknown, because a read of it
    failed or was not made, "" when it was read. Only in a repo with an `approvers:` list, where
    every pass reads it: elsewhere a recorded approval needs no read."""
    if not isinstance(verdict, Unlabelled) or not verdict.kept or verdict.unread is None:
        return ""
    then = ("no later pass can tell it" if verdict.unread.lasting
            else "the next pass reads it again")  # fmt: skip
    return (f"whether its {APPROVED_FR.name} label counts was not read, and {then} "
            f"({verdict.unread.why})")  # fmt: skip


def undecided(verdict: ApprovalVerdict | None) -> Unread | None:
    """The cause behind `undecided_why`, None when *verdict* says one or the other."""
    if isinstance(verdict, Held):
        return Unread(verdict.why, verdict.lasting, since=verdict.since, cause=verdict.cause)
    return verdict.unread if isinstance(verdict, Unlabelled) and verdict.kept else None


def dated(verdict: ApprovalVerdict, since: datetime) -> ApprovalVerdict:
    """*verdict*, whose cause (`undecided`) the driver first saw at *since*."""
    if isinstance(verdict, Held):
        return replace(verdict, since=since)
    assert isinstance(verdict, Unlabelled) and verdict.unread is not None
    return replace(verdict, unread=replace(verdict.unread, since=since))


@dataclass(frozen=True)
class Told:
    """The driver's last *verdict* on an entry, and the PR's *head* and *labels* in the facts it
    was given on: it says nothing of another head, or of other labels."""

    verdict: ApprovalVerdict
    head: str
    labels: frozenset[str]


class DriverVerdicts(dict[tuple[str, str], Told]):
    """What the driver's own pages show of its memory: (repo, entry key) -> what it decided, in
    *refused_builds* repo -> the build its queue is refused, in *enforcement_since* repo -> when
    it first could not read whether the forge enforces the queue (since it last could), in
    *landings* (repo, PR) -> a merged prerequisite's answer it keeps, and in *obligations*
    prerequisite id -> what its typed obligations owe as the last pass read them
    (2026-12-batch-prerequisite-ancestry), so its pages read neither again; in *policy_unread*
    repo -> why its test policy could not be read at the last try, which holds its hand-backs."""

    def __init__(self) -> None:
        super().__init__()
        self.refused_builds: dict[str, RefusedBuild] = {}
        self.enforcement_since: dict[str, datetime] = {}
        self.landings: dict[tuple[str, int], Mapping[str, Any]] = {}
        self.obligations: dict[str, str] = {}
        self.policy_unread: dict[str, str] = {}


def undecided_why(verdict: ApprovalVerdict | None) -> str:
    """Why *verdict* says neither that the PR is approved nor that it is not: `unread_why`, or
    what holds its record (a diff or a change fragment that could not be read); "" when it says
    one. The queue leaves the train of such a PR as it is."""
    return verdict.why if isinstance(verdict, Held) else unread_why(verdict)


def approval_verdict(
    events: Sequence[BatchEvent],
    pr: int,
    head: str,
    labels: Sequence[str] | None,
    *,
    patch_id: str | None = None,
    clean_since: Callable[[str], bool | None] | None = None,
    waits: bool = False,
) -> ApprovalVerdict:
    """Whether PR #*pr* at *head*, whose live patch-id is *patch_id* (None when unread),
    carries a valid approval: the rule in this module's docstring. *clean_since* answers,
    for an approved head, whether the live head follows it by diff-neutral moves only
    (None when git cannot say); without it a patch-id match stands alone. *waits* (R2,
    `conflict_waits`) turns a first label into `Waiting`; a live approval ignores it."""
    if labels is None or APPROVED_FR.name not in labels:
        return Unlabelled()
    live = _live_index(events, pr)
    if live is None:
        return Waiting(head, WAITS_WHY) if waits else First(head)
    approved = events[live]
    assert isinstance(approved, ApprovalEvent)
    if reaches(events[live + 1 :], pr, approved.head, head):
        return Approved(approved.head)
    if patch_id is not None and patch_id in _pinned_ids(events[live:], pr):
        clean = True if clean_since is None else clean_since(approved.head)
        if clean:
            return Approved(approved.head)
        if clean is None:
            return Held(approved.head, f"could not read how {head[:12]} follows the approved head")
    return Void(approved.head)


def conflict_waits(
    events: Sequence[BatchEvent], head: str, mergeable: str | None, merge_state: str | None
) -> bool:
    """R2: whether a first label at *head* waits: the forge reads the head conflicting and a
    `conflict` event (the probe's: a conflict the queue cannot resolve) names it."""
    from fr.triage.mergeability import conflicting

    return conflicting(mergeable, merge_state) and any(
        isinstance(e, ConflictEvent) and e.head == head for e in events
    )


def view_waits(events: Sequence[BatchEvent], view: Mapping[str, Any]) -> bool:
    """`conflict_waits` for a live `pr_view`."""
    head = str(view.get("head_oid") or "")
    return conflict_waits(events, head, view.get("mergeable"), view.get("merge_state"))


def approved_patch_ids(events: Sequence[BatchEvent], pr: int) -> frozenset[str]:
    """The patch-ids PR *pr*'s live approval holds at (R12): the one it recorded and each
    one fr's own updates recorded after it. Empty with no live approval, or none known."""
    live = _live_index(events, pr)
    return frozenset() if live is None else _pinned_ids(events[live:], pr)


def _live_index(events: Sequence[BatchEvent], pr: int) -> int | None:
    live: int | None = None
    for i, event in enumerate(events):
        if isinstance(event, ApprovalEvent) and event.pr == pr:
            live = None if event.voided_at is not None else i
    return live


def _pinned_ids(since: Sequence[BatchEvent], pr: int) -> frozenset[str]:
    """The ids recorded by *since*'s first event (the live approval) and the updates after."""
    ids = {
        e.patch_id
        for e in since
        if isinstance(e, ApprovalEvent | UpdateEvent) and e.pr == pr and e.patch_id is not None
    }
    return frozenset(ids)


def void_reason(events: Sequence[BatchEvent], pr: int, head: str, patch_id: str | None) -> str:
    """What voids PR *pr*'s live approval at *head*, as said: its diff changed (a recorded
    patch-id and the live one known, and different), or its head moved by a push fr did
    not make (judged by `reaches`)."""
    if patch_id is not None and approved_patch_ids(events, pr):
        return f"its diff changed at {head[:12]}"
    return f"head moved to {head[:12]}"


def reaches(events: Sequence[BatchEvent], pr: int, start: str, head: str) -> bool:
    """Whether fr's own recorded updates of PR *pr*, in order, lead from *start* to
    *head* (*start* itself included): a move fr made, never one a push made."""
    reached = start
    if reached == head:
        return True
    for event in events:
        if isinstance(event, UpdateEvent) and event.pr == pr and event.head_before == reached:
            reached = event.head_after
            if reached == head:
                return True
    return False


def is_approved(verdict: ApprovalVerdict) -> bool:
    """`Approved` or `First`: a queue member once it is green (§A "The walk"; R3)."""
    return isinstance(verdict, Approved | First)


EventWriter = Callable[[str, BatchEvent], None]
"""Appends one event to batch *id* through the one judgements writer."""


class PatchIdOf(Protocol):
    """The patch-id of PR *pr* at *head* (`Checkout.patch_id` against the default branch), or
    None when it cannot be read: the command layer's reader, so this module runs no git.
    *fresh* fetches the default branch first (at most once per reader), for the re-read
    `judge_approval` makes before a mismatch voids."""

    def __call__(self, pr: int, head: str, *, fresh: bool = False) -> str | None: ...


@dataclass(frozen=True)
class PrFragment:
    """One PR's change fragment as a pass reads it: the patch-id reader's `fragments`, the PR and
    its head."""

    reader: PassFragments
    pr: int
    head: Head | FragmentUnread

    def now(self) -> str | FragmentUnread:
        return self.reader.now(self.pr, self.head)

    def at(self, when: str | datetime | None) -> str | FragmentUnread:
        return self.reader.at(self.pr, self.head, when)


def pr_fragment(
    patch_id_of: PatchIdOf | None, pr: int, view: Mapping[str, Any], repo: str
) -> PrFragment | None:
    """The fragment reads of PR *pr*, in *view*, None when *patch_id_of* carries no
    `fragments` (under `repo`: the fragment is in the diff, R12)."""
    reader = getattr(patch_id_of, "fragments", None)
    return None if reader is None else PrFragment(reader, pr, head_of(view, repo))


FRAGMENT_RELABEL = f"remove the {APPROVED_FR.name} label and add it again"
FRAGMENT_CHANGED = "its change fragment changed"


def _fragment_judged(
    events: Sequence[BatchEvent], pr: int, verdict: Approved, fragment: PrFragment
) -> ApprovalVerdict:
    """*verdict* with the change fragment judged too (R7, R9, R10)."""
    live = live_approval(events, pr)
    assert live is not None  # an Approved verdict has one
    now = fragment.now()
    if isinstance(now, FragmentUnread):
        return Held(verdict.approved_head, f"its change fragment cannot be read: {now.why}",
                    lasting=now.lasting, cause=now.cause)  # fmt: skip
    if live.fragment is None:  # recorded before the digest: judged by the one that stood then
        then = fragment.at(live.at)
        if isinstance(then, FragmentUnread):
            return Held(verdict.approved_head, "whether its change fragment changed since the "
                        f"approval cannot be told ({then.why}); {FRAGMENT_RELABEL}",
                        lasting=then.lasting, cause=then.cause)  # fmt: skip
        return replace(verdict, pin=now) if then == now else Void(verdict.approved_head, "fragment")
    if live.fragment != now:
        return Void(verdict.approved_head, "fragment")
    return verdict


def judge_approval(
    events: Sequence[BatchEvent],
    pr: int,
    head: str,
    labels: Sequence[str] | None,
    patch_id_of: PatchIdOf | None,
    *,
    waits: bool = False,
    fragment: PrFragment | None = None,
) -> tuple[ApprovalVerdict, str | None]:
    """The verdict for PR *pr* at *head*, and the live patch-id it read (None when unread):
    read only for a labelled PR, and read again against a refetched default branch before
    a patch-id mismatch voids (p1-r3: a stale `origin/<default>` moves the merge base).
    *waits* is `approval_verdict`'s (R2). With *fragment*, an approval the diff keeps is
    judged by its change fragment too (`_fragment_judged`)."""
    if patch_id_of is None or labels is None or APPROVED_FR.name not in labels:
        return approval_verdict(events, pr, head, labels, waits=waits), None
    since = getattr(patch_id_of, "clean_since", None)

    def verdict_of(patch_id: str | None) -> ApprovalVerdict:
        def clean(approved: str) -> bool | None:
            return None if since is None else since(pr, approved, head)

        verdict = approval_verdict(
            events, pr, head, labels, patch_id=patch_id,
            clean_since=None if since is None else clean, waits=waits,
        )  # fmt: skip
        if isinstance(verdict, Void) and patch_id is None:
            # l-errors-r4: an unreadable patch-id is no change; never void on it
            return Held(verdict.approved_head, f"could not read the patch-id of {head[:12]}")
        return verdict

    patch_id = patch_id_of(pr, head)
    verdict = verdict_of(patch_id)
    if isinstance(verdict, Void) and patch_id is not None and approved_patch_ids(events, pr):
        patch_id = patch_id_of(pr, head, fresh=True)
        verdict = verdict_of(patch_id)
    if fragment is not None and isinstance(verdict, Approved):
        verdict = _fragment_judged(events, pr, verdict, fragment)
    return verdict, patch_id


@dataclass(frozen=True)
class Judged:
    """`judge_label`'s answer: the *verdict* and the live *patch_id* it read. A `First` carries
    the head to record it *at*. A label that does not count carries its *cause*, and *ends* when
    it contradicts the live record, which is then ended; *reason* is the label's own refusal, which
    alone tells one cause from another when it is said."""

    verdict: ApprovalVerdict
    patch_id: str | None
    at: Labelled | None = None
    digest: str | None = None
    """A `First`'s change-fragment digest, recorded with it (None under `repo`)."""
    cause: Literal["", "trust", "labelled", "unread"] = ""
    ends: bool = False
    reason: str = ""


def judge_label(
    events: Sequence[BatchEvent],
    pr: int,
    head: str,
    labels: Sequence[str] | None,
    patch_id_of: PatchIdOf | None,
    trust: TrustReader,
    *,
    waits: bool = False,
    fragment: PrFragment | None = None,
) -> Judged:
    """Whether PR *pr*'s label approves it at *head*: `judge_approval`'s verdict, less a label
    whose last adder may not approve or that names another diff or change *fragment* (the table
    in this module's docstring). *trust* carries the repo's `approvers:` list."""
    verdict, patch_id = judge_approval(
        events, pr, head, labels, patch_id_of, waits=waits, fragment=fragment
    )
    listed = trust.approvers is not None
    if isinstance(verdict, Unlabelled) or not (listed or isinstance(verdict, First)):
        return Judged(verdict, patch_id)
    live = live_approval(events, pr) is not None
    leave = preapproval(trust, pr, labels) if listed and live else None

    def refuse(
        why: str, *, ends: bool = False, unread: Unread | None = None, labelled: bool = False
    ) -> Judged:
        reason = why
        if isinstance(leave, Uncounted) and leave.unread is not None:
            why, unread = f"{why} ({leave.why})", unread or leave.unread
        cause: Literal["trust", "labelled", "unread"] = (
            "labelled" if labelled else "unread" if listed and unread is not None else "trust"
        )
        ends = ends and live and unread is None
        if ends and isinstance(leave, Uncounted) and not labelled:
            why = f"{why} ({leave.why})"
        return Judged(Unlabelled(why, listed, unread), patch_id, cause=cause, ends=ends,
                      reason=reason)  # fmt: skip

    if isinstance(leave, Trusted):  # the record decides, but an approver may have labelled again
        by = approval_adder(trust, pr, APPROVED_FR.name) if isinstance(verdict, Void) else None
        if isinstance(by, Uncounted) and by.unread is not None:
            return refuse(by.why, unread=by.unread)
        if isinstance(by, Trusted):
            again = first_record(trust, pr, head, patch_id, patch_id_of, fragment)
            if not isinstance(again, Refused):
                return Judged(First(head), patch_id, *again)
            if again.unread is not None:
                return refuse(again.why, unread=again.unread, labelled=True)
        return Judged(verdict, patch_id)

    adder = approval_adder(trust, pr, APPROVED_FR.name)
    if isinstance(adder, Uncounted):
        return refuse(adder.why, ends=True, unread=adder.unread)
    # an approval that holds is held by its record: when its label was added is not asked again
    asked = None if isinstance(verdict, Approved) else fragment
    first = first_record(trust, pr, head, patch_id, patch_id_of, asked)
    if isinstance(first, Refused):
        at = first
        if at.moved and isinstance(verdict, Void):
            return Judged(verdict, patch_id)
        return refuse(at.why, labelled=True, ends=at.moved and isinstance(verdict, Approved),
                      unread=at.unread)  # fmt: skip
    if isinstance(verdict, Void) or (isinstance(verdict, Held) and patch_id is not None):
        verdict = First(head)  # the label was added again at this diff, after the record
    return Judged(verdict, patch_id, *first)


def _uncounted(
    judged: Judged, name: str, live: ApprovalEvent | None, number: int, head: str,
    write: Callable[[ApprovalEvent], None], say: Callable[[str], None],
    said: set[tuple[str, int, str]] | None, repo: str, *, now: datetime, dry_run: bool,
) -> ApprovalVerdict:  # fmt: skip
    """Settle a label that does not count: end the live record it contradicts, else say why it
    records nothing or does not count, once per head and cause (every time without *said*)."""
    assert isinstance(judged.verdict, Unlabelled)
    unread = judged.verdict.unread
    reason = judged.reason if unread is None else unread.cause or judged.reason
    key = (repo, number, f"{judged.cause}:{head}\0{reason}")
    if judged.ends and live is not None:
        _end(write, number, live, head, say, now=now, dry_run=dry_run, why=judged.verdict.why)
    elif said is None or key not in said:
        what = "not recorded" if live is None else "not counted this pass"
        say(f"approval of {name} #{number} at {head[:12]} {what}: {judged.verdict.why}")
    if said is not None:
        said.add(key)
    return judged.verdict if judged.verdict.kept or judged.cause != "trust" else Unlabelled()


def settle_approvals(
    client: Any,
    writer: EventWriter,
    repo: str,
    batches: Sequence[tuple[Batch, int]],
    say: Callable[[str], None],
    *,
    now: datetime,
    dry_run: bool = False,
    patch_id_of: PatchIdOf | None = None,
    landed: Collection[str] = frozenset(),
    removed: set[int] | None = None,
    said: set[tuple[str, int, str]] | None = None,
    trust: TrustReader | None = None,
) -> dict[str, ApprovalVerdict]:
    """Record a `First` approval at the PR's live head, whatever its checks; void a
    `Void` one (remove the label, then record the void, so a failure between the two
    never leaves a label fr would re-approve at the moved head). Each open PR of
    *batches* (batch, PR number) is read live once. Returns the verdict after
    settling: a recorded `First` is `Approved`, a voided one `Unlabelled`. *dry_run*
    says what it would do and changes nothing (§A "Recording and voiding"). *patch_id_of*
    reads the live head's patch-id, which a `First` approval records and the verdict
    compares (wave-merge-queue R12); without it, approvals are judged by `reaches`.
    A batch in *landed* (the merge queue landed it) is skipped: its PR is merged, and its
    approval is never read again, even while the forge still reads it open (R12, R35).

    A live approval whose label is gone is ended (queue-followups R1); a first label on a
    head with a real conflict waits (R2), said once per head and cause per *said* (default: a fresh
    set, so once per call; the driver passes one it keeps across passes); a void's label
    removal is explained on the PR (R3) and its PR number added to *removed*: an ended
    approval is no label fr removed, so it is never in it.

    Whether a label counts is `judge_label`'s, by *trust* (default: a reader over *client* for
    a repo with no `approvers:` list; a repo with one needs its own). A label that does not
    count is `Unlabelled` this pass and each reason is said once per head per *said*."""
    out: dict[str, ApprovalVerdict] = {}
    said = set() if said is None else said
    trust = TrustReader(client, repo) if trust is None else trust
    for batch, number in batches:
        if batch.id in landed:
            continue
        view = client.pr_view(repo, number)
        if view.get("state") != "OPEN":
            continue
        head = str(view.get("head_oid") or "")
        if (live := _ended(batch.events, number, view)) is not None:

            def end(ev: ApprovalEvent, bid: str = batch.id) -> None:
                writer(bid, ev)

            out[batch.id] = _end(end, number, live, head, say, now=now, dry_run=dry_run)
            continue
        fragment = pr_fragment(patch_id_of, number, view, repo)
        judged = judge_label(
            batch.events, number, head, view.get("labels"), patch_id_of, trust,
            waits=view_waits(batch.events, view), fragment=fragment,
        )  # fmt: skip
        verdict, patch_id = judged.verdict, judged.patch_id

        def write(ev: ApprovalEvent, bid: str = batch.id) -> None:
            writer(bid, ev)

        if judged.cause:
            verdict = _uncounted(
                judged, "PR", live_approval(batch.events, number), number, head, write, say,
                said, repo, now=now, dry_run=dry_run,
            )  # fmt: skip
        elif isinstance(verdict, Waiting):
            if (repo, number, f"{head}\0{verdict.why}") not in said:
                said.add((repo, number, f"{head}\0{verdict.why}"))
                say(f"approval of PR #{number} at {head[:12]} not recorded: {verdict.why}")
        elif isinstance(verdict, Approved) and (
            _unpinned(batch.events, number, patch_id) or verdict.pin is not None
        ):
            # p1-r8: an approval recorded with no patch-id gains the one its head reads now,
            # so R12 applies from here on rather than `reaches` for the approval's life; R10:
            # one with no fragment digest gains the one that stood when it was recorded.
            pin = _pin(batch.events, number, head, patch_id, verdict, now)
            what = "its patch-id" if pin.patch_id != verdict_patch(batch.events, number) else (
                "its change fragment")  # fmt: skip
            if dry_run:
                say(f"would pin approval of PR #{number} at {pin.head[:12]} to {what}")
            else:
                writer(batch.id, pin)
                say(f"approval of PR #{number} at {pin.head[:12]} pinned to {what}")
                verdict = Approved(pin.head)
        elif isinstance(verdict, First):
            at = judged.at
            assert at is not None  # a first label that counts names its head
            if dry_run:
                say(f"would record approval of PR #{number} at {at.head[:12]}")
            else:
                writer(
                    batch.id,
                    ApprovalEvent(kind="approval", at=now, pr=number, head=at.head,
                                  patch_id=at.patch_id, fragment=judged.digest),
                )  # fmt: skip
                say(f"approval of PR #{number} recorded at {at.head[:12]}")
                verdict = Approved(at.head)
        elif isinstance(verdict, Held):
            say(f"warning: approval of PR #{number} at {verdict.approved_head[:12]} held this "
                f"pass, label kept: {verdict.why}")  # fmt: skip
        elif isinstance(verdict, Void):
            if _void(client, repo, batch.events, number, head, patch_id, verdict, fragment,
                     write, say, now=now, dry_run=dry_run, name=f"PR #{number}"):  # fmt: skip
                if removed is not None:
                    removed.add(number)
                verdict = Unlabelled()
        out[batch.id] = verdict
    return out


def _void(
    client: Any, repo: str, events: Sequence[BatchEvent], number: int, head: str,
    patch_id: str | None, verdict: Void, fragment: PrFragment | None,
    write: Callable[[ApprovalEvent], None], say: Callable[[str], None], *, now: datetime,
    dry_run: bool, name: str,
) -> bool:  # fmt: skip
    """Void PR #*number*'s live approval in *events*: remove the label, then *write* the void
    (the batch's store or the queue's, which the caller names), say why (as *name*'s) and
    explain it on the PR (R3, R7). False when nothing was voided: a dry run, or a repo whose
    labels fr may not write (R9: the label stays, so nothing is recorded or approved)."""
    was = verdict.approved_head
    why = void_why(events, number, head, patch_id, verdict)
    if dry_run:
        say(f"would void approval of PR #{number} at {was[:12]}: {why}")
        return False
    if (off := _labels_off(client, repo)) is not None:
        say(f"approval of PR #{number} at {was[:12]} not voided: {off}")
        return False
    client.edit_issue_labels(repo, number, add=frozenset(), remove=frozenset({APPROVED_FR.name}))
    recorded = live_approval(events, number)
    write(ApprovalEvent(
        kind="approval", at=now, pr=number, head=was, voided_at=head,
        patch_id=recorded.patch_id if recorded is not None else None,
        fragment=recorded.fragment if recorded is not None else None, voided_by=verdict.by,
    ))  # fmt: skip
    say(f"approval of {name} at {was[:12]} voided: {why}")
    void_comment(client, repo, number, head, why, say, void_mark(verdict, fragment, recorded))
    return True


def verdict_patch(events: Sequence[BatchEvent], pr: int) -> str | None:
    """The patch-id PR *pr*'s live approval holds, None when it holds none."""
    live = live_approval(events, pr)
    return live.patch_id if live is not None else None


def _pin(
    events: Sequence[BatchEvent], pr: int, head: str, patch_id: str | None, verdict: Approved,
    now: datetime,
) -> ApprovalEvent:  # fmt: skip
    """The live approval of PR *pr* with what it lacks: the patch-id its *head* reads now
    (p1-r8), the fragment digest *verdict* pins (R10), or both."""
    live = live_approval(events, pr)
    assert live is not None  # an Approved verdict has one
    patched = _unpinned(events, pr, patch_id)
    return ApprovalEvent(
        kind="approval", at=now, pr=pr, head=head if patched else live.head,
        patch_id=patch_id if patched else live.patch_id,
        fragment=verdict.pin if verdict.pin is not None else live.fragment,
    )  # fmt: skip


def void_why(
    events: Sequence[BatchEvent], pr: int, head: str, patch_id: str | None, verdict: Void
) -> str:
    """What voids PR *pr*'s live approval, as said: its change fragment, else `void_reason`."""
    if verdict.by == "fragment":
        return FRAGMENT_CHANGED
    return void_reason(events, pr, head, patch_id)


def void_mark(
    verdict: Void, fragment: PrFragment | None, voided: ApprovalEvent | None
) -> tuple[str, str] | None:
    """What a fragment void's comment marker holds beside the head: the new digest, and the time
    of the *voided* approval, which no other approval of the PR has. So each such void is said,
    and the same one tried again is not (R7). None for a void by the diff."""
    if verdict.by != "fragment" or fragment is None or voided is None:
        return None
    return str(fragment.now()), voided.at.isoformat()


def first_record(
    trust: TrustReader, number: int, head: str, patch_id: str | None,
    patch_id_of: PatchIdOf | None, fragment: PrFragment | None,
) -> tuple[Labelled, str | None] | Refused:  # fmt: skip
    """Where PR #*number*'s first approval is recorded (`labelled_first`) and the fragment
    digest it records (`first_fragment`), or why it is not."""
    at = labelled_first(trust, number, head, patch_id, patch_id_of)
    if isinstance(at, Refused):
        return at
    digest = first_fragment(trust, number, fragment)
    return digest if isinstance(digest, Refused) else (at, digest)


def first_fragment(
    trust: TrustReader, number: int, fragment: PrFragment | None
) -> str | None | Refused:
    """The digest a first approval of PR #*number* records (R8): the fragment that stood when
    the label was added, by the push log, while it is still the one now. None with no
    *fragment* (under `repo`); `Refused` when it changed since or that cannot be told."""
    if fragment is None:
        return None
    now = fragment.now()
    if isinstance(now, FragmentUnread):
        return Refused(why := f"its change fragment cannot be read: {now.why}",
                       unread=Unread(why, lasting=now.lasting, cause=now.cause))  # fmt: skip
    events = trust.events(number)
    added = None if isinstance(events, Unread) else label_added_at(events, APPROVED_FR.name)
    then = (
        fragment.at(added) if added is not None
        else FragmentUnread(events.why, events.cause) if isinstance(events, Unread)
        else FragmentUnread("no label event")
    )  # fmt: skip
    if isinstance(then, FragmentUnread):
        why = ("whether its change fragment changed after the label was added cannot be told "
               f"({then.why}); {FRAGMENT_RELABEL}")  # fmt: skip
        return Refused(why, unread=Unread(why, lasting=then.lasting, cause=then.cause))
    if then != now:
        return Refused("its change fragment changed after the label was added; "
                       f"{FRAGMENT_RELABEL}", moved=True)  # fmt: skip
    return now


def labelled_first(
    trust: TrustReader, number: int, head: str, patch_id: str | None,
    patch_id_of: PatchIdOf | None,
) -> Labelled | Refused:  # fmt: skip
    """Where PR #*number*'s first approval is recorded (R33): the head the approver
    labelled, or the reason the order of label and pushes cannot be told."""
    events = trust.events(number)
    changes = trust.changes(number)
    if isinstance(events, Unread):
        return Refused(events.why, unread=events)
    if isinstance(changes, Unread):
        return Refused(changes.why, unread=changes)
    return first_head(events, changes, APPROVED_FR.name, head, patch_id, patch_id_of, number)


def _ended(events: Sequence[BatchEvent], pr: int, view: Mapping[str, Any]) -> ApprovalEvent | None:
    """PR *pr*'s live approval when its labels were read and `approved-fr` is not among
    them (R1); None otherwise, and always for unread labels."""
    labels = view.get("labels")
    if labels is None or APPROVED_FR.name in labels:
        return None
    return live_approval(events, pr)


def _end(
    write: Callable[[ApprovalEvent], None], number: int, live: ApprovalEvent, head: str,
    say: Callable[[str], None], *, now: datetime, dry_run: bool, why: str = "label removed",
) -> Unlabelled:  # fmt: skip
    """End *live*, PR #*number*'s approval, at the live *head* (R1) because of *why*: one
    void-shaped event, no forge write, no comment."""
    if dry_run:
        say(f"would end approval of PR #{number} at {live.head[:12]}: {why}")
        return Unlabelled()
    write(ApprovalEvent(kind="approval", at=now, pr=number, head=live.head, voided_at=head,
                        patch_id=live.patch_id, fragment=live.fragment))  # fmt: skip
    say(f"approval of PR #{number} at {live.head[:12]} ended: {why}")
    return Unlabelled()


def _last_approval(events: Sequence[BatchEvent], pr: int) -> ApprovalEvent | None:
    last = None
    for event in events:
        if isinstance(event, ApprovalEvent) and event.pr == pr:
            last = event
    return last


def ended_by_label(events: Sequence[BatchEvent], pr: int) -> bool:
    """Whether PR *pr*'s last approval event is an end of it by a removed label (R1): voided
    at the approved head itself, by no change fragment. The end stores the live head as
    `voided_at`, so it reads as ended only when the head had not moved; a label removed after
    a push reads as that push's void, which is also true. A push-void always moved the head;
    a fragment's void did not, and says so (`voided_by`). An approval ended while its label
    stays on has the same shape: a page asks its verdict (`Unlabelled.kept`) first."""
    last = _last_approval(events, pr)
    return last is not None and last.voided_at == last.head and last.voided_by is None


def voided_by_fragment(events: Sequence[BatchEvent], pr: int) -> bool:
    """Whether PR *pr*'s last approval event is a void its change fragment caused (R7)."""
    last = _last_approval(events, pr)
    return last is not None and last.voided_by == "fragment"


def approved_fragment(events: Sequence[BatchEvent], pr: int) -> str | None:
    """The fragment digest PR *pr*'s live approval holds, None when it holds none (R11)."""
    live = live_approval(events, pr)
    return live.fragment if live is not None else None


def entry_approvals(entry: QueueEntryRef, events: Sequence[QueueApprovalEvent]) -> list[BatchEvent]:
    """The queue's `approval` *events* of the non-batch *entry*, as a batch's, so one rule
    judges both."""
    assert entry.pr is not None
    return [
        ApprovalEvent(kind="approval", at=e.at, pr=entry.pr, head=e.head, voided_at=e.voided_at,
                      patch_id=e.patch_id, fragment=e.fragment, voided_by=e.voided_by)
        for e in events
        if e.entry.pr == entry.pr and e.entry.kind == entry.kind
    ]  # fmt: skip


def settle_entry_approval(
    client: Any,
    record: Callable[[QueueApprovalEvent], None],
    repo: str,
    entry: QueueEntryRef,
    events: Sequence[QueueApprovalEvent],
    view: dict[str, Any],
    say: Callable[[str], None],
    *,
    now: datetime,
    dry_run: bool = False,
    patch_id_of: PatchIdOf | None = None,
    trust: TrustReader | None = None,
    said: set[tuple[str, int, str]] | None = None,
) -> tuple[ApprovalVerdict, datetime | None]:
    """`settle_approvals` for a non-batch queue entry (gates-and-queue R29: a PR the operator
    added, whose `approved-fr` is recorded as a queue `approval` event instead of a batch's):
    the verdict for the open PR in *view* after settling, and when its live approval was
    recorded (None when it holds none). *events* are the queue's `approval` events of this
    entry, in order; the same rule judges them (R12: pinned to the patch-id; a push that
    changes the diff voids it, label removed first), and nothing is written under *dry_run*.
    *trust* decides whether a label counts, as in `settle_approvals`; in a repo with an
    `approvers:` list each reason one does not is said once per head per *said*."""
    number = entry.pr
    assert number is not None
    as_batch = entry_approvals(entry, events)
    head = str(view.get("head_oid") or "")

    def write(ev: ApprovalEvent) -> None:
        record(QueueApprovalEvent(kind="approval", at=ev.at, entry=entry, head=ev.head,
                                  voided_at=ev.voided_at, patch_id=ev.patch_id,
                                  fragment=ev.fragment, voided_by=ev.voided_by))  # fmt: skip

    if (ended := _ended(as_batch, number, view)) is not None:
        return _end(write, number, ended, head, say, now=now, dry_run=dry_run), None
    trust = TrustReader(client, repo) if trust is None else trust
    fragment = pr_fragment(patch_id_of, number, view, repo)
    judged = judge_label(as_batch, number, head, view.get("labels"), patch_id_of, trust,
                         fragment=fragment)  # fmt: skip
    verdict, patch_id = judged.verdict, judged.patch_id
    if judged.cause:
        return _uncounted(
            judged, f"{entry.kind} PR", live_approval(as_batch, number), number, head, write, say,
            said if trust.approvers is not None else None, repo, now=now, dry_run=dry_run,
        ), None  # fmt: skip
    if isinstance(verdict, First):
        at = judged.at
        assert at is not None  # a first label that counts names its head
        if dry_run:
            say(f"would record approval of PR #{number} at {at.head[:12]}")
            return verdict, None
        record(QueueApprovalEvent(kind="approval", at=now, entry=entry, head=at.head,
                                  patch_id=at.patch_id, fragment=judged.digest))  # fmt: skip
        say(f"approval of {entry.kind} PR #{number} recorded at {at.head[:12]}")
        return Approved(at.head), now
    if isinstance(verdict, Approved) and verdict.pin is not None:
        pin = _pin(as_batch, number, head, patch_id, verdict, now)  # R10
        if dry_run:
            say(f"would pin approval of PR #{number} at {pin.head[:12]} to its change fragment")
        else:
            write(pin)
            as_batch.append(pin)
            say(f"approval of PR #{number} at {pin.head[:12]} pinned to its change fragment")
    if isinstance(verdict, Held):
        say(f"warning: approval of PR #{number} at {verdict.approved_head[:12]} held this "
            f"pass, label kept: {verdict.why}")  # fmt: skip
    if isinstance(verdict, Void) and _void(
        client, repo, as_batch, number, head, patch_id, verdict, fragment, write, say,
        now=now, dry_run=dry_run, name=f"{entry.kind} PR #{number}",
    ):  # fmt: skip
        verdict = Unlabelled()
    live = live_approval(as_batch, number) if is_approved(verdict) else None
    return verdict, live.at if live is not None else None


RELEASE_MARKER_PREFIX = "<!-- fr:gate-pass ops-pre"
OLD_RELEASE_MARKER_PREFIX = "<!-- fr-queue:release"
_RELEASE_MARKER = RELEASE_RE  # a schema-2 run's marker also names the run and its digest
VOID_MARKER_PREFIX = "<!-- fr-queue:approval-voided"
_VOID_MARKER = re.compile(
    r"<!-- fr-queue:approval-voided head=(?P<head>\S+)"
    r"(?: fragment=\S+ approval=(?P<approval>\S+))? -->"
)


def release_marker(
    head: str, patch_id: str, run: str | None = None, digest: str | None = None
) -> str:
    """The comment the pre-merge unit writes on the PR whose `ops-pre` it passes (R29c): the
    head and patch-id it verified, which the driver records the pass at (never a live head),
    and for a schema-2 run the run and the reviewed obligations it verified them for.
    An old `<!-- fr-queue:release head=… patch-id=… -->` is read as the same marker."""
    return lifecycle_release_marker(head, patch_id, run, digest)


Writer = Callable[[str], Trust]
"""Whether a marker's author (a login) may write: `author_trusted` over a pass's reader."""


def _any_author(login: str) -> Trust:
    """The writer that accepts every author the association rule admits: for a read that
    grants nothing (`void_comment`'s de-duplication)."""
    return Trusted(login)


Ignored = Callable[[str], None]
"""Told, once per ignored marker comment, why it does not count (lens l-errors-r1)."""


def marker_ignored(kind: str, verdict: Trust) -> str:
    """Why a `<kind>` marker comment does not count: its author holds less than write, is a
    bot, or could not be read; with the remedy (the DevOps stage writes its own marker)."""
    if isinstance(verdict, Untrusted):
        held = "is a bot account" if verdict.permission == "bot" else (
            f"holds {verdict.permission} permission"
        )  # fmt: skip
        who = verdict.login or "(a deleted account)"
        return (f"a {kind} marker comment by {who} is not counted: {who} {held}, less than "
                "write; run `fr ops gate` for its run so the stage writes its own")  # fmt: skip
    why = verdict.why if isinstance(verdict, Unread) else "unknown"
    return (f"a {kind} marker comment is not counted: {why}; run `fr ops gate` for its run "
            "so the stage writes its own")  # fmt: skip


def _trusted_markers(
    comments: Sequence[dict[str, Any]], pattern: re.Pattern[str], writer: Writer,
    ignored: Ignored | None = None, kind: str = "",
) -> list[re.Match[str]]:  # fmt: skip
    """The marker of each comment by a repo owner, member or collaborator (the one rule
    `claims.trusted_author` states) whose body STARTS with it, oldest first: a marker quoted
    or buried in prose is no marker (l-security-r3). Its author must also be one *writer*
    reads as holding write permission (release-app-hardening-2 R2), asked only for a
    comment that carries the marker; one it drops for its author is told to *ignored*,
    naming the login and its permission or the failed read (lens l-errors-r1)."""
    from fr.triage.claims import trusted_author

    found = []
    for c in comments:
        if not trusted_author(c, frozenset()):
            continue
        m = pattern.match(str(c.get("body") or "").lstrip())
        if m is None:
            continue
        verdict = writer(comment_login(c))
        if isinstance(verdict, Trusted):
            found.append(m)
        elif ignored is not None:
            ignored(marker_ignored(kind, verdict))
    return found


def marker_writer(trust: TrustReader) -> Writer:
    """The `Writer` a pass's *trust* reader answers."""
    return lambda login: author_trusted(trust, login)


def untrusted_label(trust: TrustReader, number: int, label: str) -> str | None:
    """None when *label*'s adder on PR #*number* holds write permission; else why not."""
    verdict = label_trusted(trust, number, label)
    if isinstance(verdict, Trusted):
        return None
    return f"the {label} label: {verdict.line()}"


def void_comment(
    client: Any, repo: str, number: int, head: str, why: str, say: Callable[[str], None],
    mark: tuple[str, str] | None = None,
) -> None:  # fmt: skip
    """Say on PR #*number* why fr removed its `approved-fr` at *head* (R3): one comment per
    voided head, opening with its marker. A void its change fragment caused (*mark*,
    `void_mark`) asks for a review of the fragment, and is said once for each approval it voids
    (R7). A trusted marker of the same void already on the PR posts nothing; a repo whose
    comments are off, or a policy fr cannot read, posts nothing and says why; any failure is a
    warning and never undoes the void."""
    try:
        off = _comments_off(client, repo)
        if off is not None:
            say(f"approval of PR #{number} voided without a comment: {off}")
            return
        found = _trusted_markers(
            client.list_issue_comments(repo, number), _VOID_MARKER, _any_author
        )
        if any((m["head"], m["approval"]) == (head, mark[1] if mark else None) for m in found):
            return
        marker = f"{VOID_MARKER_PREFIX} head={head}"
        if mark:
            marker += f" fragment={mark[0]} approval={mark[1]}"
        review = "the change fragment on fr" if mark else "the new head"
        client.comment_pr(repo, number, (
            f"{marker} -->\n**Merge queue:** approval voided: {why}. "
            f"Review {review} and label it {APPROVED_FR.name} again."))  # fmt: skip
    except Exception as exc:  # R3: a comment never fails the void
        say(f"warning: could not say on PR #{number} why its approval was voided: {exc}")


def read_release_marker(
    comments: Sequence[dict[str, Any]], writer: Writer, ignored: Ignored | None = None
) -> tuple[str, str] | None:
    """The `(head, patch_id)` of the last `ops-pre` pass marker comment (or an old
    `fr-queue:release` one) written by a repo owner, member or collaborator who holds write
    permission (*writer*), at the start of its body, or None."""
    found = _trusted_markers(comments, _RELEASE_MARKER, writer, ignored, OPS_PRE_PASSED.name)
    return (found[-1]["head"], found[-1]["patch"]) if found else None


def read_lifecycle_markers(
    comments: Sequence[dict[str, Any]], writer: Writer, source: Source | None = None
) -> Lifecycle:
    """`fr.verification.lifecycle.read_lifecycle` over the comments a repo owner, member or
    collaborator wrote who holds write permission (*writer*): the one trust rule every
    marker reader keeps (release-app-hardening-2 R2). *source*: the obligations of the runs
    whose own source this reader can read (`fr.verification.lifecycle.Source`)."""
    from fr.triage.claims import trusted_author
    from fr.verification.lifecycle import read_lifecycle

    def trusted(c: Mapping[str, object]) -> bool:
        return trusted_author(c, frozenset()) and isinstance(writer(comment_login(c)), Trusted)

    return read_lifecycle(comments, trusted, source)


def _pass_label(view: Mapping[str, Any]) -> str | None:
    """The `ops-pre` pass label on the PR in *view*, the new one before an old
    `fr-queue:release`; None when it carries neither."""
    names = {str(n) for n in view.get("labels") or ()}
    return next((n for n in PRE_PASS_LABELS if n in names), None)


def settle_release(
    client: Any,
    record: Callable[[QueueReleaseEvent], None],
    repo: str,
    entry: QueueEntryRef,
    number: int,
    events: Sequence[QueueReleaseEvent],
    view: dict[str, Any],
    say: Callable[[str], None],
    *,
    now: datetime,
    dry_run: bool = False,
    patch_id_of: PatchIdOf | None = None,
    marker: tuple[str, str] | None = None,
    trust: TrustReader | None = None,
    life: Lifecycle | None = None,
) -> bool:
    """Settle the pre-merge unit's `gate:ops-pre-passed` label (or an old `fr-queue:release`)
    on the open PR in *view* into a `queue_release` (R29c, as `approved-fr` is settled):
    whether the entry (whose PR is *number*) has passed `ops-pre` now. *events* are this
    entry's `queue_release` events, in order; *marker* is `(head, patch_id)` of the unit's
    marker comment (`read_release_marker`).

    A label with no live event (none, or the last one voided) is a new release only at what
    stage 2 verified: the marker's patch-id must equal the live one (an unreadable live
    patch-id falls back to the marker's head being the live head), and it is recorded at
    that patch-id. A label with no marker, or a marker for another diff, is no release: the
    stage must run again. A label whose live event pinned another patch-id is stale: the
    PR's diff moved after the release, so the label is removed (R9: only while labels are
    on) and a void is recorded (`voided`), and the unit must run again; so is a label whose
    marker names another diff. An unreadable
    patch-id keeps a recorded release only at the head it was recorded at. A new release is
    recorded only when *trust* (default: a reader over *client*) reads the label's adder as
    holding write permission (release-app-hardening-2 R1). Nothing is written under
    *dry_run*.

    *life* is what the PR's trusted comments publish (`fr.verification.lifecycle`): when a
    schema-2 run published typed obligations owing `ops-pre`, the release must also name
    that run and its current obligations digest (spec 2026-12-batch-workflow-solo §D). A
    declaration changed at the same head (a new digest) voids a recorded release, and no
    earlier release or label stands in for it."""
    label = _pass_label(view)
    if label is None:
        return False
    head = str(view.get("head_oid") or "")
    patch_id = patch_id_of(number, head) if patch_id_of is not None else None
    last = events[-1] if events else None
    live = last if last is not None and not last.voided else None
    if life is not None and (unbound := unbound_pre(life, head, patch_id)):
        why = (f"no ops-pre release names run(s) {', '.join(unbound)} and their reviewed "
               "obligations")  # fmt: skip
        if live is not None and not dry_run and _labels_off(client, repo) is None:
            client.edit_issue_labels(repo, number, add=frozenset(), remove=frozenset({label}))
            record(QueueReleaseEvent(kind="queue_release", at=now, entry=entry, head=head,
                                     patch_id=live.patch_id, voided=True))  # fmt: skip
            say(f"ops-pre pass of {entry_key(entry)} voided: {why}; gate:ops-pre holds it")
        else:
            say(f"{entry_key(entry)} is not released: {why}; run `fr ops gate --gate ops-pre`")
        return False
    if live is not None:
        if patch_id is None:
            return head == live.head  # cannot read the diff: only the recorded head stands
        if live.patch_id == patch_id:
            return True
        # the diff moved since the release: re-read once against a fresh default branch
        patch_id_fresh = patch_id_of(number, head, fresh=True) if patch_id_of else None
        if patch_id_fresh == live.patch_id:
            return True
        if dry_run:
            say(f"would void the ops-pre pass of {entry_key(entry)}: its diff changed after it")
        elif (off := _labels_off(client, repo)) is not None:
            say(f"ops-pre pass of {entry_key(entry)} not voided: {off}")
            return False
        else:
            client.edit_issue_labels(repo, number, add=frozenset(), remove=frozenset({label}))
            record(QueueReleaseEvent(kind="queue_release", at=now, entry=entry, head=head,
                                     patch_id=live.patch_id, voided=True))  # fmt: skip
            say(f"ops-pre pass of {entry_key(entry)} voided: its diff changed after the "
                "pre-merge unit passed it; gate:ops-pre holds it until `fr ops gate --gate "
                "ops-pre` runs again")  # fmt: skip
        return False
    if marker is None:
        say(f"{entry_key(entry)} carries {label} but no marker from the pre-merge unit by a "
            "write-access author: gate:ops-pre still holds it; run `fr ops gate --gate ops-pre` "
            "for its run")  # fmt: skip
        return False
    m_head, m_patch = marker
    if patch_id is None:
        verified = head == m_head
    else:
        verified = patch_id == m_patch
        if not verified and patch_id_of is not None:
            verified = patch_id_of(number, head, fresh=True) == m_patch
    if not verified:
        if dry_run:
            say(f"would remove {label} from {entry_key(entry)}: its diff moved after the "
                f"pre-merge unit verified it at {m_head[:12]}")  # fmt: skip
        elif (off := _labels_off(client, repo)) is None:
            client.edit_issue_labels(repo, number, add=frozenset(), remove=frozenset({label}))
        say(f"{entry_key(entry)} was pushed to after the pre-merge unit verified it at "
            f"{m_head[:12]}: its {label} is void and gate:ops-pre holds it; run `fr ops gate "
            "--gate ops-pre` again")  # fmt: skip
        return False
    trust = TrustReader(client, repo) if trust is None else trust
    if (distrust := untrusted_label(trust, number, label)) is not None:
        say(f"ops-pre pass of {entry_key(entry)} not recorded: {distrust}; gate:ops-pre holds it")
        return False
    if dry_run:
        say(f"would record the release of {entry_key(entry)} at {head[:12]}")
        return True
    record(QueueReleaseEvent(kind="queue_release", at=now, entry=entry, head=head,
                             patch_id=m_patch))  # fmt: skip
    say(f"release of {entry_key(entry)} recorded at {head[:12]}")
    return True


def entry_key(ref: QueueEntryRef) -> str:
    """A queue entry's name: its batch id, or `<kind>#<pr>`."""
    return ref.batch if ref.batch is not None else f"{ref.kind}#{ref.pr}"


def live_approval(events: Sequence[BatchEvent], pr: int) -> ApprovalEvent | None:
    """PR *pr*'s last approval event, when it is live (not voided)."""
    last = None
    for event in events:
        if isinstance(event, ApprovalEvent) and event.pr == pr:
            last = event
    return last if last is not None and last.voided_at is None else None


def _unpinned(events: Sequence[BatchEvent], pr: int, patch_id: str | None) -> bool:
    """Whether PR *pr* has a live approval that no patch-id pins yet, and one was read."""
    return (
        patch_id is not None
        and live_approval(events, pr) is not None
        and not approved_patch_ids(events, pr)
    )


def voided_at(events: Sequence[BatchEvent], pr: int) -> str | None:
    """The approved head of PR *pr*'s last approval when that approval was voided, else
    None: after fr removed a voided label the verdict is `Unlabelled`, and the board
    still asks for a re-label naming that head (§A, R5)."""
    last = None
    for event in events:
        if isinstance(event, ApprovalEvent) and event.pr == pr:
            last = event
    return last.head if last is not None and last.voided_at is not None else None


def _labels_off(client: Any, repo: str) -> str | None:
    """Why fr writes no label on *repo* (R9: its `.fr/settings.yaml` at the default
    branch, through *client*), or why that policy is unknown; None when it may."""
    from fr.settings import SettingsError
    from fr.settings.remote import client_policy

    try:
        return client_policy(client, repo).block("labels")
    except SettingsError as exc:
        return str(exc)


def _comments_off(client: Any, repo: str) -> str | None:
    """Why fr writes no comment on *repo* (R9), or why that policy is unknown; None when it may."""
    from fr.settings import SettingsError
    from fr.settings.remote import client_policy

    try:
        return client_policy(client, repo).block("comments")
    except SettingsError as exc:
        return str(exc)
