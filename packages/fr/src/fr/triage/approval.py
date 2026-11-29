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
voided head (`void_comment`).

Who added the label (spec 2026-11-29-release-app-hardening-2 R1-R3): a NEW approval, release
or post-merge lift is recorded only when the account that most recently added its label holds
write permission (`fr.triage.label_trust`), and a marker counts only from such an author. An
untrusted or unread label records nothing that pass and says why; a recorded one stays under
the patch-id rules above and is never read for its adder again.

`judge_approval` is the one reading every call site makes: it reads the live patch-id
only for a labelled PR, and reads it once more against a refetched default branch before
a mismatch voids (a merge base newer than the clone's copy of the default branch moves
the id; the re-read tells that from a real change).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from fr.labels import APPROVED_FR, QUEUE_POSTMERGE_DONE, QUEUE_RELEASE, READY_FR
from fr.triage.label_trust import (
    Trust,
    Trusted,
    TrustReader,
    Unread,
    Untrusted,
    author_trusted,
    label_trusted,
)
from fr.triage.model import (
    ApprovalEvent,
    Batch,
    BatchEvent,
    ConflictEvent,
    Facts,
    PullRequest,
    QueueApprovalEvent,
    QueueEntryRef,
    QueuePostmergeDoneEvent,
    QueueReleaseEvent,
    UpdateEvent,
)


@dataclass(frozen=True)
class Approved:
    """The label is on, and fr's own updates lead from *approved_head* to the head."""

    approved_head: str


@dataclass(frozen=True)
class Unlabelled:
    """The label is absent: a recorded approval does not outlive its label. *why* is set
    when the label is on but does not count (its adder holds less than write, or could not
    be read: release-app-hardening-2 R1, lens l-errors-r2b), so the board can say so."""

    why: str = ""


@dataclass(frozen=True)
class First:
    """The label is on and no approval is live: *head* is the one to record."""

    head: str


@dataclass(frozen=True)
class Void:
    """The label is on, but the head moved away from *approved_head* by a push fr did
    not make."""

    approved_head: str


@dataclass(frozen=True)
class Held:
    """The label is on and an approval is live, but git could not say whether the head is
    still the approved diff (*why*), and `reaches` does not prove it: neither approved nor
    voided this pass (l-errors-r4)."""

    approved_head: str
    why: str


@dataclass(frozen=True)
class Waiting:
    """The label is on and no approval is live, but *head* has a conflict the queue cannot
    resolve (R2): nothing is recorded, and the PR is no queue member, until a head without
    one. A non-batch entry never waits."""

    head: str
    why: str


ApprovalVerdict = Approved | Unlabelled | First | Void | Held | Waiting

WAITS_WHY = "waits for a conflict-free head"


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


def judge_approval(
    events: Sequence[BatchEvent],
    pr: int,
    head: str,
    labels: Sequence[str] | None,
    patch_id_of: PatchIdOf | None,
    *,
    waits: bool = False,
) -> tuple[ApprovalVerdict, str | None]:
    """The verdict for PR *pr* at *head*, and the live patch-id it read (None when unread):
    read only for a labelled PR, and read again against a refetched default branch before
    a patch-id mismatch voids (p1-r3: a stale `origin/<default>` moves the merge base).
    *waits* is `approval_verdict`'s (R2)."""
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
    return verdict, patch_id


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
    head with a real conflict waits (R2), said once per head per *said* (default: a fresh
    set, so once per call; the driver passes one it keeps across passes); a void's label
    removal is explained on the PR (R3) and its PR number added to *removed*: an ended
    approval is no label fr removed, so it is never in it.

    A `First` label is recorded only when *trust* (default: a reader over *client*) reads
    its adder as holding write permission (release-app-hardening-2 R1, R3); otherwise the
    verdict is `Unlabelled` this pass and the reason is said once per head per *said*."""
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
        verdict, patch_id = judge_approval(
            batch.events, number, head, view.get("labels"), patch_id_of,
            waits=view_waits(batch.events, view),
        )  # fmt: skip
        if isinstance(verdict, Waiting):
            if (repo, number, head) not in said:
                said.add((repo, number, head))
                say(f"approval of PR #{number} at {head[:12]} not recorded: {verdict.why}")
        elif isinstance(verdict, Approved) and _unpinned(batch.events, number, patch_id):
            # p1-r8: an approval recorded with no patch-id gains the one its head reads now,
            # so R12 applies from here on rather than `reaches` for the approval's life.
            assert patch_id is not None
            if dry_run:
                say(f"would pin approval of PR #{number} at {head[:12]} to its patch-id")
            else:
                writer(
                    batch.id,
                    ApprovalEvent(kind="approval", at=now, pr=number, head=head, patch_id=patch_id),
                )
                say(f"approval of PR #{number} at {head[:12]} pinned to its patch-id")
                verdict = Approved(head)
        elif (
            isinstance(verdict, First)
            and (why := untrusted_label(trust, number, APPROVED_FR.name)) is not None
        ):
            if (repo, number, f"trust:{head}") not in said:
                said.add((repo, number, f"trust:{head}"))
                say(f"approval of PR #{number} at {head[:12]} not recorded: {why}")
            verdict = Unlabelled()
        elif isinstance(verdict, First):
            if dry_run:
                say(f"would record approval of PR #{number} at {head[:12]}")
            else:
                writer(
                    batch.id,
                    ApprovalEvent(kind="approval", at=now, pr=number, head=head, patch_id=patch_id),
                )
                say(f"approval of PR #{number} recorded at {head[:12]}")
                verdict = Approved(head)
        elif isinstance(verdict, Held):
            say(f"warning: approval of PR #{number} at {verdict.approved_head[:12]} held this "
                f"pass, label kept: {verdict.why}")  # fmt: skip
        elif isinstance(verdict, Void):
            was = verdict.approved_head
            if dry_run:
                why = void_reason(batch.events, number, head, patch_id)
                say(f"would void approval of PR #{number} at {was[:12]}: {why}")
            elif (off := _labels_off(client, repo)) is not None:
                # R9: the label stays, so no void is recorded and nothing is approved
                say(f"approval of PR #{number} at {was[:12]} not voided: {off}")
            else:
                client.edit_issue_labels(
                    repo, number, add=frozenset(), remove=frozenset({APPROVED_FR.name})
                )
                why = void_reason(batch.events, number, head, patch_id)
                recorded = _live_approval(batch.events, number)
                writer(
                    batch.id,
                    ApprovalEvent(
                        kind="approval", at=now, pr=number, head=was, voided_at=head,
                        patch_id=recorded.patch_id if recorded is not None else None,
                    ),
                )  # fmt: skip
                say(f"approval of PR #{number} at {was[:12]} voided: {why}")
                if removed is not None:
                    removed.add(number)
                void_comment(client, repo, number, head, why, say)
                verdict = Unlabelled()
        out[batch.id] = verdict
    return out


def _ended(events: Sequence[BatchEvent], pr: int, view: Mapping[str, Any]) -> ApprovalEvent | None:
    """PR *pr*'s live approval when its labels were read and `approved-fr` is not among
    them (R1); None otherwise, and always for unread labels."""
    labels = view.get("labels")
    if labels is None or APPROVED_FR.name in labels:
        return None
    return _live_approval(events, pr)


def _end(
    write: Callable[[ApprovalEvent], None], number: int, live: ApprovalEvent, head: str,
    say: Callable[[str], None], *, now: datetime, dry_run: bool,
) -> Unlabelled:  # fmt: skip
    """End *live*, PR #*number*'s approval, at the live *head* (R1): one void-shaped event,
    no forge write, no comment."""
    if dry_run:
        say(f"would end approval of PR #{number} at {live.head[:12]}: label removed")
        return Unlabelled()
    write(ApprovalEvent(kind="approval", at=now, pr=number, head=live.head, voided_at=head,
                        patch_id=live.patch_id))  # fmt: skip
    say(f"approval of PR #{number} at {live.head[:12]} ended: label removed")
    return Unlabelled()


def ended_by_label(events: Sequence[BatchEvent], pr: int) -> bool:
    """Whether PR *pr*'s last approval event is an end of it by a removed label (R1): voided
    at the approved head itself. The end stores the live head as `voided_at`, so it reads
    as ended only when the head had not moved; a label removed after a push reads as that
    push's void, which is also true. A push-void always moved the head."""
    last = None
    for event in events:
        if isinstance(event, ApprovalEvent) and event.pr == pr:
            last = event
    return last is not None and last.voided_at == last.head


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
) -> tuple[ApprovalVerdict, datetime | None]:
    """`settle_approvals` for a non-batch queue entry (R32: a DevOps housekeeping PR, whose
    `approved-fr` is recorded as a queue `approval` event instead of a batch's): the verdict
    for the open PR in *view* after settling, and when its live approval was recorded (None
    when it holds none). *events* are the queue's `approval` events of this entry, in order;
    the same rule judges them (R12: pinned to the patch-id; a push that changes the diff
    voids it, label removed first), and nothing is written under *dry_run*. A first label is
    recorded only from a write-permission adder, as in `settle_approvals`."""
    number = entry.pr
    assert number is not None
    as_batch: list[BatchEvent] = [
        ApprovalEvent(kind="approval", at=e.at, pr=number, head=e.head, voided_at=e.voided_at,
                      patch_id=e.patch_id)
        for e in events
        if e.entry.pr == number and e.entry.kind == entry.kind
    ]  # fmt: skip
    head = str(view.get("head_oid") or "")
    if (ended := _ended(as_batch, number, view)) is not None:

        def end(ev: ApprovalEvent) -> None:
            record(QueueApprovalEvent(kind="approval", at=ev.at, entry=entry, head=ev.head,
                                      voided_at=ev.voided_at, patch_id=ev.patch_id))  # fmt: skip

        return _end(end, number, ended, head, say, now=now, dry_run=dry_run), None
    verdict, patch_id = judge_approval(as_batch, number, head, view.get("labels"), patch_id_of)
    if isinstance(verdict, First):
        trust = TrustReader(client, repo) if trust is None else trust
        if (why := untrusted_label(trust, number, APPROVED_FR.name)) is not None:
            say(f"approval of {entry.kind} PR #{number} at {head[:12]} not recorded: {why}")
            return Unlabelled(), None
        if dry_run:
            say(f"would record approval of PR #{number} at {head[:12]}")
            return verdict, None
        record(QueueApprovalEvent(kind="approval", at=now, entry=entry, head=head,
                                  patch_id=patch_id))  # fmt: skip
        say(f"approval of {entry.kind} PR #{number} recorded at {head[:12]}")
        return Approved(head), now
    if isinstance(verdict, Held):
        say(f"warning: approval of PR #{number} at {verdict.approved_head[:12]} held this "
            f"pass, label kept: {verdict.why}")  # fmt: skip
    if isinstance(verdict, Void):
        was = verdict.approved_head
        why = void_reason(as_batch, number, head, patch_id)
        if dry_run:
            say(f"would void approval of PR #{number} at {was[:12]}: {why}")
        elif (off := _labels_off(client, repo)) is not None:
            say(f"approval of PR #{number} at {was[:12]} not voided: {off}")  # R9
        else:
            client.edit_issue_labels(
                repo, number, add=frozenset(), remove=frozenset({APPROVED_FR.name})
            )
            recorded = _live_approval(as_batch, number)
            record(QueueApprovalEvent(
                kind="approval", at=now, entry=entry, head=was, voided_at=head,
                patch_id=recorded.patch_id if recorded is not None else None))  # fmt: skip
            say(f"approval of {entry.kind} PR #{number} at {was[:12]} voided: {why}")
            void_comment(client, repo, number, head, why, say)
            verdict = Unlabelled()
    live = _live_approval(as_batch, number) if is_approved(verdict) else None
    return verdict, live.at if live is not None else None


RELEASE_MARKER_PREFIX = "<!-- fr-queue:release"
_RELEASE_MARKER = re.compile(
    r"<!-- fr-queue:release head=(?P<head>[0-9a-f]+) patch-id=(?P<patch>[0-9a-f]*) -->"
)
VOID_MARKER_PREFIX = "<!-- fr-queue:approval-voided"
_VOID_MARKER = re.compile(r"<!-- fr-queue:approval-voided head=(?P<head>\S+) -->")
POSTMERGE_MARKER_PREFIX = "<!-- fr-queue:postmerge-done"
_POSTMERGE_MARKER = re.compile(r"<!-- fr-queue:postmerge-done head=(?P<head>[0-9a-f]*) -->")


def release_marker(head: str, patch_id: str) -> str:
    """The comment the DevOps stage's stage 2 writes on the PR it releases (R26): the head
    and patch-id it verified, which the driver records the release at (never a live head)."""
    return f"{RELEASE_MARKER_PREFIX} head={head} patch-id={patch_id} -->"


def postmerge_marker(head: str) -> str:
    """The comment stage 4 writes on the merged PR (R26, l-security-r2): the label
    `fr-queue:postmerge-done` alone lifts nothing, the driver records the barrier lifted only
    with this marker from a trusted author beside it."""
    return f"{POSTMERGE_MARKER_PREFIX} head={head} -->"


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
        verdict = writer(str(c.get("author") or ""))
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
    client: Any, repo: str, number: int, head: str, why: str, say: Callable[[str], None]
) -> None:
    """Say on PR #*number* why fr removed its `approved-fr` at *head* (R3): one comment per
    voided head, opening with its marker. A trusted marker for *head* already on the PR
    posts nothing; a repo whose comments are off, or a policy fr cannot read, posts nothing
    and says why; any failure is a warning and never undoes the void."""
    try:
        off = _comments_off(client, repo)
        if off is not None:
            say(f"approval of PR #{number} voided without a comment: {off}")
            return
        found = _trusted_markers(
            client.list_issue_comments(repo, number), _VOID_MARKER, _any_author
        )
        if any(m["head"] == head for m in found):
            return
        client.comment_pr(repo, number, (
            f"{VOID_MARKER_PREFIX} head={head} -->\n**Merge queue:** approval voided: {why}. "
            f"Review the new head and label it {APPROVED_FR.name} again."))  # fmt: skip
    except Exception as exc:  # R3: a comment never fails the void
        say(f"warning: could not say on PR #{number} why its approval was voided: {exc}")


def read_release_marker(
    comments: Sequence[dict[str, Any]], writer: Writer, ignored: Ignored | None = None
) -> tuple[str, str] | None:
    """The `(head, patch_id)` of the last `fr-queue:release` marker comment written by a
    repo owner, member or collaborator who holds write permission (*writer*), at the start
    of its body, or None."""
    found = _trusted_markers(comments, _RELEASE_MARKER, writer, ignored, QUEUE_RELEASE.name)
    return (found[-1]["head"], found[-1]["patch"]) if found else None


def has_postmerge_marker(
    comments: Sequence[dict[str, Any]], writer: Writer, ignored: Ignored | None = None
) -> bool:
    """Whether a trusted comment, by a write-permission author (*writer*), carries stage
    4's `fr-queue:postmerge-done` marker."""
    return bool(
        _trusted_markers(comments, _POSTMERGE_MARKER, writer, ignored, QUEUE_POSTMERGE_DONE.name)
    )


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
) -> bool:
    """Settle the DevOps stage's `fr-queue:release` label on the open PR in *view* into a
    `queue_release` (R26, as `approved-fr` is settled): whether the entry (whose PR is
    *number*) is released now. *events* are this entry's `queue_release` events, in order;
    *marker* is `(head, patch_id)` of the stage's marker comment (`read_release_marker`).

    A label with no live event (none, or the last one voided) is a new release only at what
    stage 2 verified: the marker's patch-id must equal the live one (an unreadable live
    patch-id falls back to the marker's head being the live head), and it is recorded at
    that patch-id. A label with no marker, or a marker for another diff, is no release: the
    stage must run again. A label whose live event pinned another patch-id is stale: the
    PR's diff moved after the release, so the label is removed (R9: only while labels are
    on) and a void is recorded (`voided`), and the stage must run again. An unreadable
    patch-id keeps a recorded release only at the head it was recorded at. A new release is
    recorded only when *trust* (default: a reader over *client*) reads the label's adder as
    holding write permission (release-app-hardening-2 R1). Nothing is written under
    *dry_run*."""
    if QUEUE_RELEASE.name not in {str(n) for n in view.get("labels") or ()}:
        return False
    head = str(view.get("head_oid") or "")
    patch_id = patch_id_of(number, head) if patch_id_of is not None else None
    last = events[-1] if events else None
    live = last if last is not None and not last.voided else None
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
            say(f"would void the release of {entry_key(entry)}: its diff changed after it")
        elif (off := _labels_off(client, repo)) is not None:
            say(f"release of {entry_key(entry)} not voided: {off}")
            return False
        else:
            client.edit_issue_labels(
                repo, number, add=frozenset(), remove=frozenset({QUEUE_RELEASE.name})
            )
            record(QueueReleaseEvent(kind="queue_release", at=now, entry=entry, head=head,
                                     patch_id=live.patch_id, voided=True))  # fmt: skip
            say(f"release of {entry_key(entry)} voided: its diff changed after the DevOps "
                f"stage released it; run `fr ops gate` again")  # fmt: skip
        return False
    if marker is None:
        say(f"{entry_key(entry)} carries {QUEUE_RELEASE.name} but no release marker from the "
            "DevOps stage: not released; run `fr ops gate` for its run")  # fmt: skip
        return False
    m_head, m_patch = marker
    if patch_id is None:
        verified = head == m_head
    else:
        verified = patch_id == m_patch
        if not verified and patch_id_of is not None:
            verified = patch_id_of(number, head, fresh=True) == m_patch
    if not verified:
        say(f"{entry_key(entry)} was pushed to after the DevOps stage verified it at "
            f"{m_head[:12]}: not released; run `fr ops gate` again")  # fmt: skip
        return False
    trust = TrustReader(client, repo) if trust is None else trust
    if (why := untrusted_label(trust, number, QUEUE_RELEASE.name)) is not None:
        say(f"release of {entry_key(entry)} not recorded: {why}")
        return False
    if dry_run:
        say(f"would record the release of {entry_key(entry)} at {head[:12]}")
        return True
    record(QueueReleaseEvent(kind="queue_release", at=now, entry=entry, head=head,
                             patch_id=m_patch))  # fmt: skip
    say(f"release of {entry_key(entry)} recorded at {head[:12]}")
    return True


def settle_postmerge_done(
    record: Callable[[QueuePostmergeDoneEvent], None],
    entry: QueueEntryRef,
    view: dict[str, Any],
    say: Callable[[str], None],
    *,
    trust: TrustReader,
    number: int,
    now: datetime,
    dry_run: bool = False,
    comments: Sequence[dict[str, Any]] | None = None,
    ignored: Ignored | None = None,
) -> bool:
    """Settle `fr-queue:postmerge-done` on a landed *entry*'s merged PR (*number*) into a
    `queue_postmerge_done` (R26): whether the barrier is lifted. It needs the label AND
    stage 4's marker comment from a trusted author in *comments* (l-security-r2: a label
    anyone with triage rights can add is not the stage's word); None *comments* (unread)
    lifts nothing. A marker dropped for its author is told to *ignored* (default *say*;
    the driver passes one that says it once, lens l-errors-r1). Both the marker's author and
    the label's adder must hold write
    permission, as *trust* reads it (release-app-hardening-2 R1, R2). Recorded once; the
    caller asks only for entries with none."""
    if QUEUE_POSTMERGE_DONE.name not in {str(n) for n in view.get("labels") or ()}:
        return False
    if comments is None or not has_postmerge_marker(
        comments, marker_writer(trust), say if ignored is None else ignored
    ):
        say(f"{entry_key(entry)} carries {QUEUE_POSTMERGE_DONE.name} but no marker comment "
            "from the DevOps stage by a write-permission author: the barrier stays; run "
            "`fr ops gate` for its run")  # fmt: skip
        return False
    if (why := untrusted_label(trust, number, QUEUE_POSTMERGE_DONE.name)) is not None:
        say(f"post-merge ops of {entry_key(entry)} not recorded as done: {why}")
        return False
    if dry_run:
        say(f"would record the post-merge ops of {entry_key(entry)} as done")
        return True
    record(QueuePostmergeDoneEvent(kind="queue_postmerge_done", at=now, entry=entry))
    say(f"post-merge ops of {entry_key(entry)} recorded as done: the barrier lifts")
    return True


def entry_key(ref: QueueEntryRef) -> str:
    """A queue entry's name: its batch id, or `<kind>#<pr>`."""
    return ref.batch if ref.batch is not None else f"{ref.kind}#{ref.pr}"


def _live_approval(events: Sequence[BatchEvent], pr: int) -> ApprovalEvent | None:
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
        and _live_approval(events, pr) is not None
        and not approved_patch_ids(events, pr)
    )


def facts_without_label(facts: Facts, prs: set[tuple[str, int]], name: str) -> Facts:
    """*facts* with label *name* dropped from each PR in *prs* (`(OWNER/REPO, number)`),
    wherever the facts hold it: what the forge says once fr removed a voided approval's
    label, so a view rendered from this pass's facts never shows it (p1-r9)."""

    def drop(pr: PullRequest) -> PullRequest:
        if (pr.repo, pr.number) not in prs or pr.labels is None:
            return pr
        return pr.model_copy(update={"labels": [x for x in pr.labels if x != name]})

    return facts.model_copy(
        update={
            "prs": [drop(p) for p in facts.prs],
            "batch_prs": [drop(p) for p in facts.batch_prs],
            "judged_prs": [drop(p) for p in facts.judged_prs],
            "issues": [
                i.model_copy(update={"prs": [drop(p) for p in i.prs]}) for i in facts.issues
            ],
        }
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


def approval_label_missing(client: Any, repo: str) -> bool:
    """Whether *repo* lacks the `approved-fr` label that fr would create there: a READ
    (gh#1268). `fr triage collect` reports it and writes nothing; the first batch
    dispatch to the repo creates it (R4's other call sites). A repo whose labels are off,
    or a forge that cannot say, is never reported missing."""
    from fr.ghclient import UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS

    soft: tuple[type[Exception], ...] = (UnsupportedForgeOperation, *FORGE_ERRORS)
    if _labels_off(client, repo) is not None:
        return False
    try:
        return not client.label_exists(repo, APPROVED_FR.name)
    except soft:
        return False


def ensure_approval_label(
    client: Any, repo: str, say: Callable[[str], None], *, seen: set[str]
) -> None:
    """Create the operator labels on *repo* when they are missing, saying so: `approved-fr`
    (§A "Label creation", R4) and `ready-fr`, which, with a matching admit marker, admits an
    outside author's issue (spec 2026-11-17-triage-intake R8, 2026-11-22-triage-hardening
    R4). Each is checked and created on its own, so one that cannot be created never hides
    the other. At most one check per repo per *seen* (a pass or
    a command). A forge that cannot check or create labels is a warning per label, never a
    failure. Here fr only creates `ready-fr`; `fr triage admit` is what applies it."""
    if repo in seen:
        return
    seen.add(repo)
    from fr.ghclient import UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS

    soft: tuple[type[Exception], ...] = (UnsupportedForgeOperation, *FORGE_ERRORS)
    off = _labels_off(client, repo)
    for label in (APPROVED_FR, READY_FR):
        if off is not None:
            say(f"label {label.name} not ensured on {repo}: {off}")
            continue
        try:
            if client.label_exists(repo, label.name):
                continue
            client.ensure_labels(repo, [label])
        except soft as exc:
            say(f"warning: cannot ensure label {label.name} on {repo}: {exc}")
            continue
        say(f"created label {label.name} on {repo}")
