"""Which open batches of one wave expect to change the same files (spec
2026-11-24-wave-queue-gaps R7-R10).

Pure over judgements and facts. A batch's expected change set is its PR's changed files
when it has one, else the paths its members' judgement details and trusted issue bodies
cite. Generated files and the version bump's files are left out: they conflict by
construction and the queue settles them itself. The surfaces (`batch suggest`, `create`,
`edit`, the dispatch brief) print what this module returns.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations

from fr.triage.batch import batch_pr, batch_repo, cited_paths, is_open, same_file
from fr.triage.intake import untrusted_issues
from fr.triage.model import Batch, Facts, Judgements
from fr.triage.path_match import Expected, Source, Unread, shared_paths
from fr.triage.regen import is_generated

Plans = Mapping[str, "frozenset[str] | Unread"]


@dataclass(frozen=True)
class Overlap:
    wave: int
    a: str  # batch ids, in id order
    b: str
    paths: tuple[str, ...]  # the shared files, sorted, each in its longer spelling
    a_source: Source = "cited"  # where each side's expected paths came from
    b_source: Source = "cited"


def expected_paths(
    batch: Batch,
    judgements: Judgements,
    facts: Facts,
    plan: frozenset[str] | Unread | None = None,
) -> Expected:
    """The files *batch* is expected to change (R7): its PR's changed files, else its
    plan's files when *plan* was read, else the paths its members cite."""
    pr = batch_pr(batch, facts)
    source: Source
    if pr is not None and pr.files:
        found = set(pr.files)
        source = "pr"
    elif isinstance(plan, frozenset) and plan:
        found = set(plan)
        source = "plan"
    else:
        source = "cited"
        distrusted = {i.key for i, _ in untrusted_issues(facts)}
        bodies = {i.key: i.body for i in facts.issues}
        found = set()
        for key in batch.ids:
            if (j := judgements.issues.get(key)) is not None:
                found |= cited_paths(j.detail, facts.repos)
            if key not in distrusted:
                found |= cited_paths(bodies.get(key, ""), facts.repos)
    repo = batch_repo(batch, facts)
    config = facts.config_for(repo) if repo else None
    generated = config.generated if config else []
    versioned = config.version.files if config and config.version else []
    return Expected(
        frozenset(
            p
            for p in found
            if not is_generated(p, generated) and not any(same_file(p, v) for v in versioned)
        ),
        source,
    )


def _live(batches: Sequence[Batch], facts: Facts) -> list[Batch]:
    return sorted(
        (b for b in batches if b.wave is not None and is_open(b, facts)), key=lambda b: b.id
    )


def _compared(x: Batch, y: Batch) -> bool:
    """The queue is per repo and per wave: batches of two repos or waves never conflict."""
    return x.wave == y.wave and x.wave is not None and x.repo_name.lower() == y.repo_name.lower()


def unread_plans(
    batches: Sequence[Batch], facts: Facts, plans: Plans | None, *, only: str | None = None
) -> list[tuple[str, str]]:
    """(batch id, reason) for each compared batch whose plan was not read (review
    l-errors-r2): its cited paths stand in for it, which the surfaces say once. With
    *only*, the batches compared with that one."""
    live = _live(batches, facts)
    me = next((b for b in live if b.id == only), None)
    return [
        (b.id, plan.reason)
        for b in live
        if isinstance(plan := (plans or {}).get(b.id), Unread)
        and (only is None or (me is not None and (b is me or _compared(me, b))))
    ]


def _unread_line(batch_id: str, reason: str) -> str:
    return f"`{batch_id}`: plan not read ({reason}); its cited paths are compared"


def wave_overlaps(
    batches: Sequence[Batch],
    judgements: Judgements,
    facts: Facts,
    *,
    only: str | None = None,
    plans: Plans | None = None,
) -> list[Overlap]:
    """Each unordered pair of open batches in one wave whose expected paths overlap (R8);
    with *only* (a batch id), just the pairs that batch forms."""
    live = _live(batches, facts)
    expected = {b.id: expected_paths(b, judgements, facts, (plans or {}).get(b.id)) for b in live}
    out: list[Overlap] = []
    for x, y in combinations(live, 2):
        if x.wave is None or not _compared(x, y):
            continue
        if only is not None and only not in (x.id, y.id):
            continue
        ex, ey = expected[x.id], expected[y.id]
        if paths := shared_paths(ex, ey):
            out.append(Overlap(x.wave, x.id, y.id, paths, ex.source, ey.source))
    return out


_SOURCE: dict[str, str] = {"pr": "PR", "plan": "plan", "cited": "cited"}


def overlap_line(o: Overlap, next_wave: int) -> str:
    """The R8 sentence: the pair, the shared paths and the two remedies."""
    return (
        f"overlap in wave {o.wave}: `{o.a}` ({_SOURCE[o.a_source]}) and `{o.b}` "
        f"({_SOURCE[o.b_source]}) both expect to change "
        f"{', '.join(o.paths)}; merge them into one batch, or move one to wave {next_wave} "
        "(`fr triage batch edit <batch> --wave N`)"
    )


def overlap_lines(
    batches: Sequence[Batch],
    judgements: Judgements,
    facts: Facts,
    *,
    only: str | None = None,
    plans: Plans | None = None,
) -> list[str]:
    """The lines a verb prints: one per overlapping pair, naming the next wave, then one
    per compared batch whose plan was not read."""
    return [
        *(overlap_line(o, o.wave + 1)
          for o in wave_overlaps(batches, judgements, facts, only=only, plans=plans)),
        *(_unread_line(b, why) for b, why in unread_plans(batches, facts, plans, only=only)),
    ]  # fmt: skip


def overlap_brief_lines(
    batch: Batch,
    batches: Sequence[Batch],
    judgements: Judgements,
    facts: Facts,
    plans: Plans | None = None,
) -> list[str]:
    """R10: the dispatch brief's lines for a batch that overlaps another open one."""
    out: list[str] = []
    for o in wave_overlaps(batches, judgements, facts, only=batch.id, plans=plans):
        other, src = (o.b, o.b_source) if o.a == batch.id else (o.a, o.a_source)
        out.append(
            f"- Batch `{other}` ({_SOURCE[src]}) of this wave also expects to change "
            f"{', '.join(o.paths)}. "
            "Whichever of the two lands second gets the queue's conflict hand-back, naming "
            "the commit to merge, and must resolve it then."
        )
    unread = unread_plans(batches, facts, plans, only=batch.id)
    return out + [f"- Batch {_unread_line(b, why)}." for b, why in unread]
