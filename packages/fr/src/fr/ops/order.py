"""Post-merge ops run in landing order (spec 2026-12-09-gates-and-queue R29d).

A PR's `ops-post` instance waits while a PR that landed EARLIER on the default branch still
holds an `ops-post` instance it orders against: the same instance, or either side unscoped
(`ops-post` orders against every instance). A passed instance, or one at another
environment, does not hold it. The order is the first-parent log of the default branch, its
PR numbers read as `scripts/release_forge.py` reads them; the labels come from the forge. No triage
state is read: this runs on any host.

The operator may go ahead anyway with `fr ops gate --before <n> --why "<reason>"`: the skip
is recorded in the later feature's `after-merge/gate-passes.yaml` (`fr.verification.
gate_passes.OrderSkip`) and closes nothing of the earlier PR.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any, Protocol

from fr.gates import POST_MERGE_OPS_GATE, gate_of

PR_SUBJECT_RE = re.compile(r"\(#(\d+)\)\s*$|^Merge pull request #(\d+)\b")
"""A landing's subject, as `scripts/release_forge.py` reads it: a squash `(#N)` or a merge commit's
`Merge pull request #N`."""

MERGED_LIMIT = 1000
"""How many merged PRs per gate label are read: the earlier PRs that still hold one. A read
that reaches it refuses (`OrderReadError`): a held PR past it would go unseen."""


class OrderReadError(RuntimeError):
    """The landing order cannot be read whole; never read as "nothing earlier"."""


class OrderForge(Protocol):
    def list_label_names(self, repo: str, prefix: str) -> list[str]: ...

    def list_merged_prs_by_label(
        self, repo: str, label: str, limit: int
    ) -> list[dict[str, Any]]: ...


def landed(subjects: Iterable[str]) -> list[int]:
    """The PR numbers of a first-parent log's *subjects* (newest first), oldest first, each
    once (its first landing)."""
    seen: dict[int, None] = {}
    for subject in reversed(list(subjects)):
        m = PR_SUBJECT_RE.search(subject.strip())
        if m:
            seen.setdefault(int(m.group(1) or m.group(2)), None)
    return list(seen)


def orders_against(mine: str, theirs: str) -> bool:
    """Whether an earlier PR's held instance *theirs* holds this PR's *mine*: both ops-post,
    and the same instance or either unscoped."""
    if gate_of(mine) != POST_MERGE_OPS_GATE or gate_of(theirs) != POST_MERGE_OPS_GATE:
        return False
    return mine == theirs or POST_MERGE_OPS_GATE in (mine, theirs)


def holding(
    order: Sequence[int], pr: int, instance: str, held: Mapping[int, Iterable[str]]
) -> list[tuple[int, tuple[str, ...]]]:
    """The PRs landed before *pr* in *order* whose *held* (unpassed) instances order against
    *instance*, oldest first, each with those instances. A *pr* not in *order* has landed
    after every PR in it."""
    if pr in order:
        order = order[: order.index(pr)]
    out: list[tuple[int, tuple[str, ...]]] = []
    for n in order:
        hits = tuple(sorted(i for i in held.get(n, ()) if orders_against(instance, i)))
        if hits:
            out.append((n, hits))
    return out


def earlier_open(
    repo: str,
    pr: int,
    instance: str,
    *,
    forge: OrderForge,
    git: Callable[[], Sequence[str]],
) -> list[tuple[int, tuple[str, ...]]]:
    """The earlier PRs whose post-merge ops hold *pr*'s *instance* (R29d). *git* gives the
    default branch's first-parent subjects, newest first; *forge* the merged PRs that hold a
    gate label, with their labels. Any read failing raises, and so does a listing that
    reaches `MERGED_LIMIT`: an order that cannot be read whole is never "nothing earlier".
    Only `ops-post` instances are read, and a malformed or case-variant `ops-post` hold as
    the unscoped `ops-post` (super-fr#1833, fail closed): an `ops-pre` label is no order
    matter (the post-merge unit verifies that pass itself). An `ops-post` `-passed` label of a
    PR landed before *pr* counts only by `fr.triage.ops_pre_pass.counted_labels` (spec
    2026-12-batch-only-operator-approves R8): one that does not count holds; a failed read
    raises."""
    from fr.gates import read_old_gate
    from fr.labels import held_gates, malformed_holds
    from fr.triage.ops_pre_pass import OpsPreUnreadError, counted_labels

    def ops_post_hold(name: str) -> bool:  # l-errors-r8: a malformed or case variant too
        if malformed_holds([name]).get(name) == POST_MERGE_OPS_GATE:
            return True
        return not name.endswith("-passed") and (
            gate_of(read_old_gate(name.removeprefix("gate:"))) == POST_MERGE_OPS_GATE
        )

    def ops_post_pass(name: str) -> bool:
        hold = name.removesuffix("-passed")
        return (
            hold != name
            and not malformed_holds([hold])
            and (gate_of(read_old_gate(hold.removeprefix("gate:"))) == POST_MERGE_OPS_GATE)
        )

    every = forge.list_label_names(repo, "gate:")
    names = {n for n in every if ops_post_hold(n) or ops_post_pass(n)}
    labels_of: dict[int, list[str]] = {}
    for name in sorted(names):
        listed = forge.list_merged_prs_by_label(repo, name, MERGED_LIMIT)
        if len(listed) >= MERGED_LIMIT:
            raise OrderReadError(
                f"the merged PRs labelled {name} reach the read's limit of {MERGED_LIMIT}; "
                "one past it could still hold this instance"
            )
        for raw in listed:
            labels_of[int(raw["number"])] = [
                str(x.get("name") if isinstance(x, dict) else x) for x in raw.get("labels") or ()
            ]
    order = landed(git())
    earlier = order[: order.index(pr)] if pr in order else order
    held: dict[int, frozenset[str]] = {}
    for n, labels in labels_of.items():
        if n not in earlier:
            continue
        try:
            labels = counted_labels(forge, repo, n, labels)
        except OpsPreUnreadError as exc:
            raise OrderReadError(str(exc)) from exc
        # a hold that is no instance (#1833) is read as the unscoped `ops-post`, which
        # orders against every instance: fail closed, as `gate_held` reads it
        bad = POST_MERGE_OPS_GATE in malformed_holds(labels).values()
        held[n] = held_gates(labels) | ({POST_MERGE_OPS_GATE} if bad else set())
    if pr not in order:
        raise OrderReadError(
            f"PR #{pr} is not on the default branch's first-parent log; its place in the "
            "landing order cannot be told"
        )
    return holding(order, pr, instance, held)


__all__ = [
    "MERGED_LIMIT",
    "PR_SUBJECT_RE",
    "OrderReadError",
    "earlier_open",
    "holding",
    "landed",
    "orders_against",
]
