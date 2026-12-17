"""The merged PRs that still wait on a post-merge gate, per repo, as the waiting list of
gated PRs reads them (spec 2026-12-09-gates-and-queue R36a), from the facts alone.

`collect` lists them (`Facts.gated_prs`, gate-backfill §I). A repo whose list failed, returned
its limit (so it may be cut) or was not collected at all is named with why: the queue then
admits no gated PR there, never reading a missing list as "none waits".

Only a PR merged since the repo's last final release counts (review t8-b1): the window `fr
release status` reads, so a gate that holds no final parks no wave. A repo whose window could
not be read (`since_unread`) is unread, fail closed; one the caller has no window for counts
every merged PR, as before (the board reads only the clone it runs in).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from fr.labels import release_holds
from fr.triage.batch import batch_pr
from fr.triage.model import Batch, Facts
from fr.triage.wave_queue import GatedMerged


def gated_reads(
    facts: Facts,
    batches: Sequence[Batch],
    *,
    since: Mapping[str, str | None] | None = None,
    since_unread: Mapping[str, str] | None = None,
) -> tuple[dict[str, tuple[GatedMerged, ...]], dict[str, str]]:
    """repo -> its merged PRs holding a post-merge gate (with the wave of the batch each one
    delivered), and repo -> why that list is unavailable. With *since* (repo -> the commit
    time of its last final tag, None when it has none), a PR merged at or before it is left
    out; a PR with no readable merge time stays (fail closed). A repo in *since_unread* is
    unread with the reason; a repo absent from *since* counts every merged PR."""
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
    for p in facts.gated_prs:
        bound = parse_aware((since or {}).get(p.repo) or "")
        merged = parse_aware(p.merged_at or "")
        if bound is not None and merged is not None and merged <= bound:
            continue  # merged before the last final: it holds no final (t8-b1)
        if p.labels is None:
            unread.setdefault(p.repo, f"the labels of #{p.number} were not read")
            continue
        if gates := release_holds(p.labels):  # l-errors-r5: what holds a final, R29a, #1833
            found.setdefault(p.repo, []).append(
                GatedMerged(p.number, wave_of.get((p.repo, p.number)), gates)
            )
    return {r: tuple(v) for r, v in found.items()}, unread
