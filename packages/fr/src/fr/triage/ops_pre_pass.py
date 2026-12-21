"""Whether a merged PR's `ops-pre` pass counts for a release (spec 2026-12-09-gates-and-queue
R29c), the one reader the driver's release inputs and `fr release status` share.

The pass counts when the newest add of its label was by a write-access, non-bot account, a
comment by such an author opens with the pass marker, and the marker's head is the merged head
or one the merged head follows by a clean succession (lens l-security-r2: a pass verified at
an earlier head says nothing of a push that changed the diff). Anything else is no pass.

A read that fails is neither: it raises `OpsPreUnreadError` with the error (lens l-errors-r1),
so the caller makes the gate state unknown instead of reporting the PR as held.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from fr.labels import PRE_PASS_LABELS, post_merge_passes
from fr.triage.approval import read_lifecycle_markers, read_release_marker
from fr.triage.errors import TriageError
from fr.triage.label_trust import Trust, Trusted, TrustReader, Unread, author_trusted, label_adder
from fr.verification.lifecycle import Lifecycle, ObligationsUnknownError, unbound_pre

Follows = Callable[[str, str], bool]
"""`follows(verified, merged)`: whether *merged* follows *verified* by a clean succession
(`fr.triage.gitseam.Checkout.landed_succession`: main as it stood before the PR landed);
raises when git cannot say."""


class OpsPreUnreadError(TriageError):
    """A read the verification needs failed: whether the pass counts is unknown. Its text
    is `safe_reason`'s: it reaches facts and the release status (security scan)."""

    def __init__(self, message: object) -> None:
        from fr.reason_text import safe_reason

        super().__init__(safe_reason(message, 300))


def ops_pre_verified(
    client: Any,
    repo: str,
    number: int,
    labels: Sequence[str],
    *,
    merged_head: str,
    follows: Follows,
) -> bool:
    """Whether PR *number*'s `ops-pre` pass counts at *merged_head*. Raises
    `OpsPreUnreadError` when a read fails."""
    label = next((n for n in PRE_PASS_LABELS if n in labels), None)
    if label is None:
        return False
    if not merged_head:
        raise OpsPreUnreadError(f"PR #{number}'s merged head was not read")
    trust = TrustReader(client, repo)
    events = trust.events(number)
    if isinstance(events, Unread):
        raise OpsPreUnreadError(events.why)
    adder = label_adder(events, label)
    if adder is None or not isinstance(_writer(trust)(adder), Trusted):
        return False
    try:
        comments = client.list_issue_comments(repo, number)
    except Exception as exc:  # noqa: BLE001 — any failed read is unknown, with its text
        raise OpsPreUnreadError(f"could not read the comments of PR #{number}: {exc}") from exc
    marker = read_release_marker(comments, _writer(trust))
    if marker is None:
        return False
    # a schema-2 run's pass is bound to the run and its reviewed obligations (spec
    # 2026-12-batch-workflow-solo §D): a release for an older declaration passes nothing
    if unbound_pre(_lifecycle(comments, trust, number), marker[0], marker[1]):
        return False
    verified = marker[0]
    if verified == merged_head:
        return True
    try:
        return follows(verified, merged_head)
    except TriageError as exc:
        raise OpsPreUnreadError(
            f"git could not tell whether PR #{number}'s merged head {merged_head} follows the "
            f"head its ops-pre pass verified ({verified}): {exc}"
        ) from exc


def vouched_passes(client: Any, repo: str, number: int, labels: Sequence[str]) -> tuple[str, ...]:
    """The post-merge pass labels on PR *number* (`fr.labels.post_merge_passes`) whose newest
    add was by a write-access, non-bot account (review t8-a2): a label anyone who can triage
    may add passes nothing. Raises `OpsPreUnreadError` when a read fails (unknown, never
    "held")."""
    passes = post_merge_passes(labels)
    if not passes:
        return ()
    trust = TrustReader(client, repo)
    events = trust.events(number)
    if isinstance(events, Unread):
        raise OpsPreUnreadError(f"PR #{number}'s gate passes could not be verified: {events.why}")
    writer = _writer(trust)
    try:
        return tuple(
            label for label in passes
            if (adder := label_adder(events, label)) is not None
            and isinstance(writer(adder), Trusted)
        )  # fmt: skip
    except OpsPreUnreadError as exc:
        raise OpsPreUnreadError(f"PR #{number}'s gate passes could not be verified: {exc}") from exc


def lifecycle_waits(
    client: Any, repo: str, number: int, merged_head: str, *, follows: Follows | None = None
) -> tuple[str, ...]:
    """The post-merge instances PR *number*'s typed obligations still owe at its landing
    *merged_head* (spec 2026-12-batch-workflow-solo §D): published by a schema-2 run, with
    no qualified pass by a write-access author for that run, landing and digest. With
    *follows* (a release reader), also `ops-pre` while a run that owes it has no release for
    its current digest naming *merged_head* or a head it follows (review p5-r6: an unpassed
    pre-merge op holds a release whatever the labels say). A removed label erases none of
    them; none for a PR whose runs published nothing. Raises `OpsPreUnreadError` when a read
    fails (unknown, never "passed")."""
    from fr.verification.lifecycle import missing_post

    if not merged_head:
        raise OpsPreUnreadError(f"PR #{number}'s merged head was not read")
    trust = TrustReader(client, repo)
    try:
        comments = client.list_issue_comments(repo, number)
    except Exception as exc:  # noqa: BLE001 — any failed read is unknown, with its text
        raise OpsPreUnreadError(f"could not read the comments of PR #{number}: {exc}") from exc
    life = _lifecycle(comments, trust, number)
    waits = {i for left in missing_post(life, merged_head).values() for i in left}
    if follows is not None and _pre_unreleased(life, number, merged_head, follows):
        waits.add("ops-pre")
    return tuple(sorted(waits))


def _pre_unreleased(life: Lifecycle, number: int, merged_head: str, follows: Follows) -> bool:
    """Whether a run owing `ops-pre` on PR *number* has no release (its latest) for its
    current digest at *merged_head*, or at a head *merged_head* follows."""
    for run, owed in life.owed.items():
        if not owed.pre:
            continue
        latest = next((r for r in reversed(life.releases) if r.run == run), None)
        if latest is None or latest.digest != owed.digest:
            return True
        if latest.head == merged_head:
            continue
        try:
            if not follows(latest.head, merged_head):
                return True
        except TriageError as exc:
            raise OpsPreUnreadError(
                f"git could not tell whether PR #{number}'s merged head {merged_head} follows "
                f"the head run {run}'s ops-pre release verified ({latest.head}): {exc}"
            ) from exc
    return False


def typed_waits(
    client: Any, repo: str, number: int, *, follows: Follows | None = None
) -> tuple[str, ...]:
    """`lifecycle_waits` at merged PR *number*'s landing, its head as the forge reads it now:
    the one reader the release status and the merge queue's waiting list share (the release
    status passes *follows*, so an unreleased typed `ops-pre` holds it too). Raises
    `OpsPreUnreadError` when a read fails."""
    try:
        head = str(client.pr_view(repo, number).get("head_oid") or "")
    except Exception as exc:  # noqa: BLE001 — any failed read is unknown, with its text
        raise OpsPreUnreadError(f"could not read PR #{number}: {exc}") from exc
    return lifecycle_waits(client, repo, number, head, follows=follows)


def _lifecycle(comments: Sequence[dict[str, Any]], trust: TrustReader, number: int) -> Lifecycle:
    """What PR *number*'s trusted comments publish; `OpsPreUnreadError` when its obligations
    cannot be read (unknown, never none)."""
    try:
        return read_lifecycle_markers(comments, _writer(trust))
    except ObligationsUnknownError as exc:
        raise OpsPreUnreadError(f"PR #{number}: {exc}") from exc


def _writer(trust: TrustReader) -> Callable[[str], Trust]:
    def verdict(login: str) -> Trust:
        got = author_trusted(trust, login)
        if isinstance(got, Unread):  # only a failed permission read is Unread here
            raise OpsPreUnreadError(got.why)
        return got

    return verdict
