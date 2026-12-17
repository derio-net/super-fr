"""The merged PRs that still wait on a post-merge gate, per repo, as the waiting list of
gated PRs reads them (spec 2026-12-09-gates-and-queue R36a), from the facts alone.

`collect` lists them (`Facts.gated_prs`, gate-backfill §I). A repo whose list failed, returned
its limit (so it may be cut) or was not collected at all is named with why: the queue then
admits no gated PR there, never reading a missing list as "none waits".

Only a PR merged since the repo's last final release counts (review t8-b1): the window `fr
release status` reads, so a gate that holds no final parks no wave. A repo whose window could
not be read (`since_unread`) is unread, fail closed; one the caller has no window for counts
every merged PR. The board passes the window it read (`GatedInputs`) and names every repo it
has none for, so it holds and says so rather than guessing.

A post-merge pass counts only when a write-access, non-bot account added it (review t8-a2):
the caller's `vouch` reads that, for a PR inside the window carrying a pass label and for no
other (bounded forge reads). An unvouched pass is no pass; a failed read, or no reader, leaves
the repo unread with its reason.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from fr.labels import post_merge_passes, release_holds, without_unvouched_passes
from fr.triage.batch import batch_pr
from fr.triage.model import Batch, Facts
from fr.triage.wave_queue import GatedMerged

Vouch = Callable[[str, int, Sequence[str]], Sequence[str]]
"""(repo, PR number, its labels) -> the post-merge pass labels a write-access, non-bot account
added (`fr.triage.ops_pre_pass.vouched_passes`); raises when that cannot be read."""

NO_VOUCH = "who added its pass labels is not read here"


@dataclass(frozen=True)
class GatedInputs:
    """What the waiting list reads beside the facts, from a clone and the forge, the same
    way on the board and in the driver (review t8 leftovers B1, A2): repo -> the commit time
    of its last final tag (None: it has none), repo -> why that was not read, and the vouch
    reader (None: no pass label is verified here, so a repo whose window holds one is
    unread)."""

    since: Mapping[str, str | None] = field(default_factory=dict)
    since_unread: Mapping[str, str] = field(default_factory=dict)
    vouch: Vouch | None = None


def gated_reads(
    facts: Facts,
    batches: Sequence[Batch],
    *,
    since: Mapping[str, str | None] | None = None,
    since_unread: Mapping[str, str] | None = None,
    vouch: Vouch | None = None,
) -> tuple[dict[str, tuple[GatedMerged, ...]], dict[str, str]]:
    """repo -> its merged PRs holding a post-merge gate (with the wave of the batch each one
    delivered), and repo -> why that list is unavailable. With *since* (repo -> the commit
    time of its last final tag, None when it has none), a PR merged at or before it is left
    out; a PR with no readable merge time stays (fail closed). A repo in *since_unread* is
    unread with the reason; a repo absent from *since* counts every merged PR. A PR in the
    window carrying a post-merge pass label (`facts.gated_prs` and `facts.passed_prs`) has
    its passes vouched by *vouch*: one not vouched is dropped, so its gate holds; a failed
    read, or no *vouch*, leaves the repo unread with the reason (review t8-a2)."""
    from fr.reason_text import safe_reason
    from fr.triage.timestamps import parse_aware

    wave_of = {(pr.repo, pr.number): b.wave for b in batches if (pr := batch_pr(b, facts))}
    found: dict[str, list[GatedMerged]] = {}
    unread: dict[str, str] = {s.repo: f"not collected: {s.reason}" for s in facts.skipped}
    unread.update({u.repo: u.why for u in facts.gated_unread})
    for w in facts.warnings:
        if w.source == "gated-prs":
            unread.setdefault(w.target, f"the list returned its limit of {w.limit}, so it may "
                                        "be cut")  # fmt: skip
    for repo, why in sorted((since_unread or {}).items()):  # t8-b1: never assumed open
        unread.setdefault(repo, f"its last final release could not be read: {safe_reason(why)}")
    for p in [*facts.gated_prs, *facts.passed_prs]:
        bound = parse_aware((since or {}).get(p.repo) or "")
        merged = parse_aware(p.merged_at or "")
        if bound is not None and merged is not None and merged <= bound:
            continue  # merged before the last final: it holds no final (t8-b1)
        if p.labels is None:
            unread.setdefault(p.repo, f"the labels of #{p.number} were not read")
            continue
        labels = list(p.labels)
        if post_merge_passes(labels):  # t8-a2: a pass counts only when vouched
            if vouch is None:
                unread.setdefault(p.repo, f"#{p.number} carries a pass label and {NO_VOUCH}")
                continue
            try:
                labels = without_unvouched_passes(labels, vouch(p.repo, p.number, labels))
            except Exception as exc:  # noqa: BLE001 — a failed read is unknown, never "passed"
                unread.setdefault(p.repo, f"the pass labels of #{p.number} could not be "
                                          f"verified: {safe_reason(str(exc))}")  # fmt: skip
                continue
        if gates := release_holds(labels):  # l-errors-r5: what holds a final, R29a, #1833
            found.setdefault(p.repo, []).append(
                GatedMerged(p.number, wave_of.get((p.repo, p.number)), gates)
            )
    return {r: tuple(v) for r, v in found.items()}, unread
