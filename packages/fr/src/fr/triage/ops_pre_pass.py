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
from fr.triage.approval import read_release_marker
from fr.triage.errors import TriageError
from fr.triage.label_trust import Trust, Trusted, TrustReader, Unread, author_trusted, label_adder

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


def _writer(trust: TrustReader) -> Callable[[str], Trust]:
    def verdict(login: str) -> Trust:
        got = author_trusted(trust, login)
        if isinstance(got, Unread):  # only a failed permission read is Unread here
            raise OpsPreUnreadError(got.why)
        return got

    return verdict
