"""Post-merge ops run in landing order (spec 2026-12-09-gates-and-queue R29d).

A PR's `ops-post` instance waits while a PR that landed EARLIER on the default branch still
holds an `ops-post` instance it orders against: the same instance, or either side unscoped
(`ops-post` orders against every instance). A passed instance, or one at another
environment, does not hold it. A pass is judged only where a PR merged after the last final or
at an environment that holds no final (`earlier_open`). The order is the first-parent log of
the default branch, its PR numbers read as `scripts/release_forge.py` reads them; the labels come
from the forge. No triage state is read: this runs on any host.

The operator may go ahead anyway with `fr ops gate --before <n> --why "<reason>"`: the skip
is recorded in the later feature's `after-merge/gate-passes.yaml` (`fr.verification.
gate_passes.OrderSkip`) and closes nothing of the earlier PR.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from fr.gates import POST_MERGE_OPS_GATE, FinalEnvs, gate_of, holds_final

if TYPE_CHECKING:
    from fr.triage.label_trust import TrustReader

PR_SUBJECT_RE = re.compile(r"\(#(\d+)\)\s*$|^Merge pull request #(\d+)\b")
"""A landing's subject, as `scripts/release_forge.py` reads it: a squash `(#N)` or a merge commit's
`Merge pull request #N`."""

MERGED_LIMIT = 1000
"""How many merged PRs per hold label are read: the earlier PRs that still hold one. A read
that reaches it refuses (`OrderReadError`): a held PR past it would go unseen."""

PASS_LIMIT = 100
"""How many merged PRs per pass label are read, newest update first."""


class OrderReadError(RuntimeError):
    """The landing order cannot be read whole; never read as "nothing earlier"."""


class OrderForge(Protocol):
    def list_label_names(self, repo: str, prefix: str) -> list[str]: ...

    def list_merged_prs_by_label(
        self, repo: str, label: str, limit: int, *, by_update: bool = False
    ) -> list[dict[str, Any]]: ...


@dataclass(frozen=True)
class OrderWindow:
    """What bounds the passes the order judges: the commit time of the last final tag (None:
    there is none) and the repo's environments, each with whether it holds a final.
    *unfetched* says why origin's tags could not be fetched: *since* is then the last final the
    clone holds, and None no longer proves that there is none."""

    since: str | None = None
    envs: FinalEnvs = None
    unfetched: str | None = None


def order_window(root: Path) -> OrderWindow:
    """The window of the clone at *root*, its tags fetched now, else the tags it holds (review
    p2-r1: an ops container may have no credential for origin). Raises when git or the repo's
    settings cannot say."""
    from fr.triage.final_envs import read_final_envs
    from fr.triage.gitseam import Checkout
    from fr.triage.release_facts import final_since_held

    envs, unread = read_final_envs(root)
    if unread is not None:
        raise OrderReadError(f"the repo's environments could not be read: {unread}")
    since, unfetched = final_since_held(Checkout.at(root))
    return OrderWindow(since, envs, unfetched)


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
    window: Callable[[], OrderWindow],
    trust: TrustReader | None = None,
) -> list[tuple[int, tuple[str, ...]]]:
    """The earlier PRs whose post-merge ops hold *pr*'s *instance* (R29d). *git* gives the
    default branch's first-parent subjects, newest first; *forge* the merged PRs that carry a
    gate label, with their labels. Only labels whose instance orders against *instance* are
    listed, and a malformed or case-variant `ops-post` hold as the unscoped `ops-post`
    (super-fr#1833, fail closed): an `ops-pre` label is no order matter (the post-merge unit
    verifies that pass itself). Any read failing raises, and so does a hold label's listing
    that reaches `MERGED_LIMIT`: an order that cannot be read whole is never "nothing earlier".

    A pass label counts by `fr.triage.ops_pre_pass.vouched_passes` (spec
    2026-12-batch-only-operator-approves R8), and one that does not count holds. That is asked
    where nothing else has proved the pass. *window* (read only when the repo defines such a
    label) says where: a PR merged by the last final at an instance that holds a final stands
    as passed, since no final is released over a held gate. The others are judged among
    the `PASS_LIMIT` newest updated PRs of each pass label. A PR past that limit stands as passed
    too, where no final bounds the list: there is none, or the instance's environment holds
    none. Where one does and the list stops short of it, the order refuses, and so it does when
    origin's tags could not be fetched and the clone holds no final. *trust* shares the event
    and permission reads across the instances of one command."""
    from fr.gates import read_old_gate
    from fr.labels import held_gates, malformed_holds, without_unvouched_passes
    from fr.triage.label_trust import TrustReader
    from fr.triage.ops_pre_pass import OpsPreUnreadError, vouched_passes
    from fr.triage.timestamps import parse_aware

    def held_by(name: str) -> str | None:
        """The `ops-post` instance hold label *name* holds, when it orders against ours."""
        if malformed_holds([name]).get(name) == POST_MERGE_OPS_GATE:  # l-errors-r8
            return POST_MERGE_OPS_GATE
        theirs = read_old_gate(name.removeprefix("gate:"))
        return theirs if not name.endswith("-passed") and orders_against(instance, theirs) else None

    def passed_by(name: str) -> str | None:
        """The `ops-post` instance pass label *name* passes, when it orders against ours."""
        hold = name.removesuffix("-passed")
        return held_by(hold) if hold != name and not malformed_holds([hold]) else None

    order = landed(git())
    if pr not in order:
        raise OrderReadError(
            f"PR #{pr} is not on the default branch's first-parent log; its place in the "
            "landing order cannot be told"
        )
    earlier = set(order[: order.index(pr)])
    labels_of: dict[int, list[str]] = {}
    merged_at: dict[int, str] = {}

    def keep(listed: Iterable[dict[str, Any]]) -> set[int]:
        numbers = set()
        for raw in listed:
            n = int(raw["number"])
            numbers.add(n)
            labels_of[n] = [
                str(x.get("name") if isinstance(x, dict) else x) for x in raw.get("labels") or ()
            ]
            merged_at[n] = str(raw.get("mergedAt") or "")
        return numbers

    every = forge.list_label_names(repo, "gate:")
    for name in sorted(n for n in every if held_by(n)):
        listed = forge.list_merged_prs_by_label(repo, name, MERGED_LIMIT)
        if len(listed) >= MERGED_LIMIT:
            raise OrderReadError(
                f"the merged PRs labelled {name} reach the read's limit of {MERGED_LIMIT}; "
                "one past it could still hold this instance"
            )
        keep(listed)
    passes = {n: theirs for n in every if (theirs := passed_by(n))}
    bounds = window() if passes else OrderWindow()
    since = parse_aware(bounds.since or "")
    if bounds.since is not None and since is None:
        raise OrderReadError(f"the time of the last final ({bounds.since!r}) could not be read")

    def bounded(name: str) -> bool:
        return since is not None and holds_final(passes[name], bounds.envs)

    judged: set[int] = set()
    for name in sorted(passes):
        listed = forge.list_merged_prs_by_label(repo, name, PASS_LIMIT, by_update=True)
        judged |= keep(listed)
        if len(listed) >= PASS_LIMIT and bounded(name):
            times = [parse_aware(str(r.get("updatedAt") or "")) for r in listed]
            if any(at is None for at in times) or all(at and since and at > since for at in times):
                raise OrderReadError(
                    f"the {PASS_LIMIT} merged PRs labelled {name} updated last do not reach back "
                    "to the last final; one past them could still hold this instance"
                )
        unbounded = since is None and bounds.unfetched is not None
        if len(listed) >= PASS_LIMIT and unbounded and holds_final(passes[name], bounds.envs):
            raise OrderReadError(
                f"origin's tags could not be fetched ({bounds.unfetched}) and this clone holds "
                f"no final tag, so the {PASS_LIMIT} merged PRs labelled {name} updated last may "
                "not reach back to the last final; one past them could still hold this instance"
            )
    trust = trust or TrustReader(forge, repo)
    held: dict[int, frozenset[str]] = {}
    for n in sorted(earlier & labels_of.keys()):
        labels = labels_of[n]
        merged = parse_aware(merged_at[n])
        settled = since is not None and merged is not None and merged <= since
        on = [x for x in labels if x in passes]
        doubtful = [x for x in on if n in judged and not (settled and bounded(x))]
        try:
            counted = vouched_passes(forge, repo, n, doubtful, trust=trust)
        except OpsPreUnreadError as exc:
            raise OrderReadError(str(exc)) from exc
        stand = [x for x in labels if x not in doubtful or x in counted]
        labels = without_unvouched_passes(labels, stand)
        # a hold that is no instance (#1833) is read as the unscoped `ops-post`, which
        # orders against every instance: fail closed, as `gate_held` reads it
        bad = POST_MERGE_OPS_GATE in malformed_holds(labels).values()
        held[n] = held_gates(labels) | ({POST_MERGE_OPS_GATE} if bad else set())
    return holding(order, pr, instance, held)


__all__ = [
    "MERGED_LIMIT",
    "PASS_LIMIT",
    "PR_SUBJECT_RE",
    "OrderReadError",
    "OrderWindow",
    "earlier_open",
    "holding",
    "landed",
    "order_window",
    "orders_against",
]
