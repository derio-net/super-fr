"""How far each workstream of an initiative is, and what proves it (spec
2027-01-batch-roadmap-lifecycle R1-R3, R6-R8). Pure, and it imports nothing of
`fr.triage.roadmap` at run time.

`merged_work` is the one reading of what the merged pull requests of an issue prove: a post-merge
gate still owed, labels that cannot be told, a pass that counts, or that nothing was asked for.
Roadmap's completion (R8) and the stages read it, so they cannot disagree. Merged is never
Verified without a pass that counts, and what was not read is never read as none.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from fr.gates import POST_MERGE_GATES
from fr.labels import GATE_PREFIX, gate_held, held_gates, malformed_holds, passed_gates
from fr.triage.batch import batch_pr, batch_repo, pr_gate_labels
from fr.triage.model import Batch, Facts, Issue, PullRequest

PASSES_SCHEMA = 27
"""The facts schema from which the merged pull requests with a gate or a pass label are listed
in full: below it a pull request missing from those lists proves no absence of a gate."""

MergedKind = Literal["owed", "unrecorded", "passed", "unasked", "none"]


@dataclass(frozen=True)
class MergedWork:
    """What the merged pull requests of one issue prove (R2): a post-merge gate still `owed`,
    labels that cannot be told (`unrecorded`), a pass that counts and nothing held (`passed`),
    no post-merge check asked for (`unasked`), or no merged pull request on record (`none`)."""

    kind: MergedKind
    prs: tuple[PullRequest, ...] = ()
    """The merged pull requests of the issue, by repo and number."""
    held: tuple[tuple[PullRequest, tuple[str, ...]], ...] = ()
    """Each of them that holds a post-merge gate, with the gates' labels."""
    unread: tuple[PullRequest, ...] = ()
    """Each of them whose gate labels cannot be told."""
    passed: tuple[str, ...] = ()
    """The post-merge gates a counted pass settled."""

    @property
    def gates(self) -> tuple[str, ...]:
        """The labels of the gates still owed, each once, sorted."""
        return tuple(sorted({g for _, held in self.held for g in held}))


def _owed(labels: list[str]) -> tuple[str, ...]:
    """The gates *labels* hold, by label: each unpassed instance, then each malformed hold of
    a post-merge gate, which only relabelling releases."""
    bad = sorted(n for n, gate in malformed_holds(labels).items() if gate in POST_MERGE_GATES)
    return (*sorted(GATE_PREFIX + g for g in held_gates(labels)), *bad)


def _labels(pr: PullRequest, facts: Facts) -> list[str] | None:
    """*pr*'s gate labels (`pr_gate_labels`); None also where only facts older than
    `PASSES_SCHEMA` would read its absence from the lists as none held."""
    labels = pr_gate_labels(pr, facts)
    if labels == [] and pr.labels is None and facts.schema_ < PASSES_SCHEMA:
        return None
    return labels


def merged_work(issue: Issue, facts: Facts, batches: Iterable[Batch]) -> MergedWork:
    """What the merged pull requests of *issue* prove: its linked ones and the one of each of
    *batches* that lists it (`batch_pr`), each once. Any held gate is owed; else any pull
    request whose labels cannot be told leaves it unrecorded; else a counted pass is a pass;
    else nothing was asked for."""
    found: dict[tuple[str, int], PullRequest] = {}
    for pr in issue.prs:
        if pr.state == "MERGED":
            found.setdefault((pr.repo.lower(), pr.number), pr)
    for batch in batches:
        if issue.key not in batch.ids or (batch_repo(batch, facts) or "").lower() != (
            issue.repo.lower()
        ):
            continue
        pr = batch_pr(batch, facts)
        if pr is not None and pr.state == "MERGED":
            found.setdefault((pr.repo.lower(), pr.number), pr)
    if not found:
        return MergedWork("none")
    prs = tuple(pr for _, pr in sorted(found.items()))
    held: list[tuple[PullRequest, tuple[str, ...]]] = []
    unread: list[PullRequest] = []
    passed: set[str] = set()
    for pr in prs:
        labels = _labels(pr, facts)
        if labels is None:
            unread.append(pr)
        elif gate_held(labels):
            held.append((pr, _owed(labels)))
        else:
            passed |= passed_gates(labels)
    kind: MergedKind = (
        "owed" if held else "unrecorded" if unread else "passed" if passed else "unasked"
    )
    return MergedWork(kind, prs, tuple(held), tuple(unread), tuple(sorted(passed)))
