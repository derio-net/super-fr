"""Whether a merged PR's gate passes count: its `ops-pre` pass for a release (spec
2026-12-09-gates-and-queue R29c) and its post-merge passes for every reader of the gates
(`vouched_passes`, `counted_labels`), the one rule the driver, the board, the walkers and
`fr release status` share.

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

from fr.labels import (
    GATE_PREFIX,
    PASSED_SUFFIX,
    PRE_PASS_LABELS,
    post_merge_passes,
    without_unvouched_passes,
)
from fr.triage.approval import read_lifecycle_markers, read_release_marker
from fr.triage.errors import TriageError
from fr.triage.label_trust import Trust, Trusted, TrustReader, Unread, author_trusted, label_adder
from fr.triage.logins import record_is_bot, typed_login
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


def vouched_passes(
    client: Any, repo: str, number: int, labels: Sequence[str], *, trust: TrustReader | None = None
) -> tuple[str, ...]:
    """The post-merge pass labels on PR *number* (`fr.labels.post_merge_passes`) that count
    (R7): the newest add of the label was by a write-access, non-bot login, and a comment by
    such a login opens with the `fr:gate-pass` marker of the same gate instance (an old gate
    name reads as its new one). A label a session swapped in by hand has no such comment, so
    it passes nothing. Under `forge.comments: off` no pass leaves a comment, and the label
    alone counts. No read for a PR with no pass label. Raises `OpsPreUnreadError` when the
    events, a permission, the comments or the repo's settings cannot be read (unknown, never
    "held" and never "passed"). *trust* shares its event and permission reads with other PRs
    of *repo* that one command asks about."""
    passes = post_merge_passes(labels)
    if not passes:
        return ()
    why = f"PR #{number}'s gate passes could not be verified"
    trust = trust or TrustReader(client, repo)
    events = trust.events(number)
    if isinstance(events, Unread):
        raise OpsPreUnreadError(f"{why}: {events.why}")
    writer = _writer(trust)
    try:
        added = tuple(
            label for label in passes
            if (adder := label_adder(events, label)) is not None
            and isinstance(writer(adder), Trusted)
        )  # fmt: skip
        if not added or _comments_off(client, repo):
            return added
        try:
            comments = client.list_issue_comments(repo, number)
        except Exception as exc:  # noqa: BLE001 — any failed read is unknown, with its text
            raise OpsPreUnreadError(f"its comments could not be read: {exc}") from exc
        passed = _passed_instances(comments, writer)
    except OpsPreUnreadError as exc:
        raise OpsPreUnreadError(f"{why}: {exc}") from exc
    return tuple(label for label in added if _pass_instance(label) in passed)


def counted_labels(client: Any, repo: str, number: int, labels: Sequence[str]) -> list[str]:
    """PR *number*'s *labels* as every reader of its gates sees them: each pass label that
    does not count (`vouched_passes`) replaced by its hold (`fr.labels.without_unvouched_passes`).
    No read for a PR with no pass label; raises `OpsPreUnreadError` when a read fails."""
    if not post_merge_passes(labels):
        return [str(n) for n in labels]
    return without_unvouched_passes(labels, vouched_passes(client, repo, number, labels))


def _pass_instance(label: str) -> str:
    """The gate instance pass label *label* passes, under its new name (R29b)."""
    from fr.gates import read_old_gate

    return read_old_gate(label.removeprefix(GATE_PREFIX).removesuffix(PASSED_SUFFIX))


def _passed_instances(
    comments: Sequence[dict[str, Any]], writer: Callable[[str], Trust]
) -> set[str]:
    """The instances a `fr:gate-pass` comment passed: its first line the marker, its author a
    login *writer* reads as holding write access, whatever the association GitHub shows (the
    release checker asks the same). A marker quoted in prose is none, and an App's login never
    passes for the account of the same name (`typed_login`)."""
    from fr.verification.labels import parse_gate_pass

    out: set[str] = set()
    for c in comments:
        read = parse_gate_pass(str(c.get("body") or ""))
        if read is None or read.gate in out:
            continue
        if isinstance(writer(typed_login(c.get("author"), record_is_bot(c)) or ""), Trusted):
            out.add(read.gate)
    return out


def _comments_off(client: Any, repo: str) -> bool:
    """Whether *repo*'s `forge.comments` is off (the gate ledger's rule, `ledger_block`), read
    from its reviewed settings through *client*; `OpsPreUnreadError` when it cannot be read."""
    from fr.settings import SettingsError
    from fr.settings.remote import client_policy

    try:
        return client_policy(client, repo).ledger_block("comments") is not None
    except SettingsError as exc:
        raise OpsPreUnreadError(f"whether forge.comments is on could not be read: {exc}") from exc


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
