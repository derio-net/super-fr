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

A post-merge pass counts only by `fr.triage.ops_pre_pass.vouched_passes` (review t8-a2, spec
2026-12-batch-only-operator-approves R7): the caller's `vouch` reads that, for a PR inside the
window carrying a pass label and for no other (bounded forge reads). A pass that does not count
holds its gate, also when its hold label is gone; a failed read, or no reader, leaves the repo
unread with its reason. `collect` lists the merged PRs that carry a pass label newest update first
(`facts.passed_prs`); where such a list returned its limit before it reached the last final
(`facts.passed_cut`), a PR in the window may be missing from it, so the repo is unread.

A schema-2 run's PR owes what its delivery published (spec 2026-12-batch-workflow-solo §D,
R13): the caller's `typed` reads, for each PR above and each merged batch PR in the window not
closed out yet, the post-merge instances its runs' obligations still owe at its landing with
no qualified pass, as `fr release status` reads them. They hold the PR whatever its labels
say, so a removed label or a pass label with no qualified pass erases none; a failed read
leaves the repo unread. With no `typed` reader the list is read from labels alone.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from fr.labels import post_merge_passes, release_holds, without_unvouched_passes
from fr.triage.batch import batch_pr
from fr.triage.model import Batch, Facts
from fr.triage.wave_queue import GatedMerged

Vouch = Callable[[str, int, Sequence[str]], Sequence[str]]
"""(repo, PR number, its labels) -> the post-merge pass labels that count
(`fr.triage.ops_pre_pass.vouched_passes`); raises when that cannot be read."""

Typed = Callable[[str, int], Sequence[str]]
"""(repo, merged PR number) -> the post-merge instances its schema-2 runs' published
obligations still owe at its landing (`fr.triage.ops_pre_pass.typed_waits`); raises when that
cannot be read."""

NO_VOUCH = "who added its pass labels is not read here"
PASSED_CUT = (
    "the list of merged PRs with a pass label returned its limit before it reached the last "
    "final, so it may be cut"
)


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
    typed: Typed | None = None


def gated_reads(
    facts: Facts,
    batches: Sequence[Batch],
    *,
    since: Mapping[str, str | None] | None = None,
    since_unread: Mapping[str, str] | None = None,
    vouch: Vouch | None = None,
    typed: Typed | None = None,
) -> tuple[dict[str, tuple[GatedMerged, ...]], dict[str, str]]:
    """repo -> its merged PRs holding a post-merge gate (with the wave of the batch each one
    delivered), and repo -> why that list is unavailable. With *since* (repo -> the commit
    time of its last final tag, None when it has none), a PR merged at or before it is left
    out; a PR with no readable merge time stays (fail closed). A repo in *since_unread* is
    unread with the reason; a repo absent from *since* counts every merged PR. A PR in the
    window carrying a post-merge pass label (`facts.gated_prs` and `facts.passed_prs`) has
    its passes vouched by *vouch*: one not vouched is dropped, so its gate holds; a failed
    read, or no *vouch*, leaves the repo unread with the reason (review t8-a2). *typed* adds,
    for those PRs and each merged batch PR in the window not closed out, the instances typed
    obligations still owe (spec 2026-12-batch-workflow-solo §D); a failed read leaves the repo
    unread."""
    from fr.reason_text import safe_reason
    from fr.triage.batch_drive import closeout_event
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
    for repo, cut in sorted(facts.passed_cut.items()):  # R8: a cut list may miss a swapped pass
        bound = parse_aware((since or {}).get(repo) or "")
        reached = parse_aware(cut)
        if bound is None or reached is None or reached > bound:
            unread.setdefault(repo, PASSED_CUT)
    labelled = [*facts.gated_prs, *facts.passed_prs]
    seen = {(p.repo, p.number) for p in labelled}
    landed = [
        pr
        for b in batches
        if typed is not None and closeout_event(b) is None
        and (pr := batch_pr(b, facts)) is not None and pr.state == "MERGED"
        and (pr.repo, pr.number) not in seen
    ]  # fmt: skip
    for p, by_label in [*((p, True) for p in labelled), *((p, False) for p in landed)]:
        bound = parse_aware((since or {}).get(p.repo) or "")
        merged = parse_aware(p.merged_at or "")
        if bound is not None and merged is not None and merged <= bound:
            continue  # merged before the last final: it holds no final (t8-b1)
        if by_label and p.labels is None:
            unread.setdefault(p.repo, f"the labels of #{p.number} were not read")
            continue
        labels = list(p.labels or ()) if by_label else []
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
        gates = release_holds(labels)  # l-errors-r5: what holds a final, R29a, #1833
        if typed is not None:  # §D: owed whatever the labels say
            try:
                owed = tuple(typed(p.repo, p.number))
            except Exception as exc:  # noqa: BLE001 — unread obligations are unknown
                unread.setdefault(p.repo, f"the typed obligations of #{p.number} could not "
                                          f"be read: {safe_reason(str(exc))}")  # fmt: skip
                continue
            gates = (*gates, *(g for g in owed if g not in gates))
        if gates:
            found.setdefault(p.repo, []).append(
                GatedMerged(p.number, wave_of.get((p.repo, p.number)), gates)
            )
    return {r: tuple(v) for r, v in found.items()}, unread
