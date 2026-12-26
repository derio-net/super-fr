"""Which asks each agentic phase serves (spec
`2026-09-28-phase-sizing-design.md` §A).

An *ask* is a requirement id (`R<n>`) of the plan's spec. A phase's asks are
derived, never declared: phase → the matrix rows it links (`acceptance:`) →
the `#R<n>` fragments of those rows' `origin`s naming the spec. One module,
imported by both `fr plan self-review` (§B, the gate) and `fr plan
proportionality` (§D, the report), so the two cannot disagree about what a
phase serves.

A phase's **own** asks are its asks minus those of every OTHER agentic phase
— except phases whose split decision WAIVES the floor (`tier:`,
`risk-first:`, `review-size:`). Those are left out of the subtraction (review
s2): one ask split by tier into p1 (standard) and p2 (hard, `tier:`) is
legitimate under R1, and without the exclusion p1 would fail the floor for a
split only p2 made. An `ask:` decision is not a waiver — it is a claim this
module lets the gate verify — so an `ask:` phase still subtracts, and its own
`own` subtracts EVERY other agentic phase, waived ones included (review r8):
an ask a waived phase also serves is not the claimant's alone.

Pure, no I/O: callers load the matrix and the spec journal (from the working
tree for self-review, from HEAD for proportionality).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, get_args

from fr.acceptance.model import Matrix
from fr.journal.model import JournalEntry
from fr.requirements import origin_fragment
from fr.types import PhaseHeader

SplitReason = Literal["ask", "tier", "risk-first", "review-size"]
REASONS: tuple[str, ...] = get_args(SplitReason)
WAIVING: frozenset[str] = frozenset({"tier", "risk-first", "review-size"})
"""The reasons that clear the floor: the phase exists for a reason other than
an ask of its own."""

_ASK_RE = re.compile(r"^R[1-9][0-9]*[a-z]?$")  # a requirement id (fr.requirements R1)
_REASON_RE = re.compile(r"^\s*(" + "|".join(re.escape(r) for r in REASONS) + r"):")


@dataclass(frozen=True)
class SplitDecision:
    """A spec-journal `phase-split-<plan>-p<N>` decision. `malformed` when its
    title starts with no known reason token (then `reason` is None)."""

    number: int
    reason: SplitReason | None
    title: str
    malformed: bool
    id: str = ""
    """The journal id of the decision that won (the highest superseding `k`)."""


@dataclass(frozen=True)
class PhaseAsks:
    number: int
    asks: frozenset[str]
    """Requirement ids cited by the rows this phase links."""
    own: frozenset[str]
    """`asks` no other (non-waived; for an `ask:` phase, no other at all)
    agentic phase's rows cite."""


def _any(names: str | Iterable[str]) -> str:
    """A group matching the plan's name: one, or any of several."""
    several = [names] if isinstance(names, str) else list(names)
    return f"(?:{'|'.join(re.escape(n) for n in several)})"


def _first(names: str | Sequence[str]) -> str:
    return names if isinstance(names, str) else names[0]


def split_id(plan_slug: str, number: int) -> str:
    return f"phase-split-{plan_slug}-p{number}"


def _split_id_re(plan: str | Sequence[str]) -> re.Pattern[str]:
    """`phase-split-<plan>-p<N>` (k = 0) or its superseding form
    `phase-split-<plan>-p<N>-<k>` (k a positive integer, review r1)."""
    return re.compile(rf"^phase-split-{_any(plan)}-p([1-9][0-9]*)(?:-([1-9][0-9]*))?$")


def split_decisions(
    entries: Iterable[JournalEntry], plan: str | Sequence[str]
) -> dict[int, SplitDecision]:
    """The split decisions of *plan* (its name, or every one of its `plan_names`) by phase
    number. Non-decision entries and
    other plans' ids are ignored. A journal is append-only and `fr journal
    add` refuses an existing id, so a decision is superseded by recording
    `phase-split-<plan>-p<N>-<k>`: per phase, the highest `k` wins (the bare
    id is k = 0) — a malformed decision superseded by a valid one is gone."""
    id_re = _split_id_re(plan)
    best: dict[int, tuple[int, SplitDecision]] = {}
    for e in entries:
        if e.kind != "decision":
            continue
        m = id_re.match(e.id)
        if m is None:
            continue
        n, k = int(m.group(1)), int(m.group(2) or 0)
        if n in best and best[n][0] > k:
            continue
        r = _REASON_RE.match(e.title)
        reason: SplitReason | None = r.group(1) if r else None  # type: ignore[assignment]
        best[n] = (
            k,
            SplitDecision(number=n, reason=reason, title=e.title, malformed=r is None, id=e.id),
        )
    return {n: d for n, (_, d) in best.items()}


def next_split_id(entries: Iterable[JournalEntry], plan: str | Sequence[str], number: int) -> str:
    """The id a new split decision for phase `number` must take: the bare id
    when none exists yet, else one past the highest `k` any entry (of any
    kind — `fr journal add` refuses every taken id) already uses."""
    id_re = _split_id_re(plan)
    taken = [
        int(m.group(2) or 0)
        for e in entries
        if (m := id_re.match(e.id)) is not None and int(m.group(1)) == number
    ]
    base = split_id(_first(plan), number)
    return base if not taken else f"{base}-{max(taken) + 1}"


def misnamed_ids(
    entries: Iterable[JournalEntry],
    prefix: Literal["phase-split", "tier"],
    is_plan: Callable[[str], bool],
    number: int,
) -> list[str]:
    """The *prefix* decisions for phase *number* whose name is no plan (*is_plan*): what
    an author who guessed a plan's id wrote (gh#2265). Plans of one spec share its journal,
    so a decision that names another plan is that plan's, not a mistake."""
    written = re.compile(rf"^{prefix}-(.+)-p{number}(?:-[1-9][0-9]*)?$")
    return [
        e.id
        for e in entries
        if e.kind == "decision" and (m := written.match(e.id)) and not is_plan(m.group(1))
    ]


def _row_asks(matrix: Matrix, spec_ref: str) -> dict[str, frozenset[str]]:
    out: dict[str, frozenset[str]] = {}
    for row in matrix.rows:
        frags = {origin_fragment(o, spec_ref) for o in row.origin}
        out[row.id] = frozenset(f for f in frags if f is not None and _ASK_RE.match(f))
    return out


def phase_asks(
    phases: Sequence[PhaseHeader],
    matrix: Matrix,
    spec_ref: str,
    decisions: Mapping[int, SplitDecision],
) -> list[PhaseAsks]:
    """One `PhaseAsks` per agentic phase, in the order given. A row id the
    matrix does not hold contributes nothing (`_acceptance_link_issues`
    already errors on it)."""
    by_row = _row_asks(matrix, spec_ref)
    agentic = [p for p in phases if p.tag == "agentic"]
    asks = {
        p.number: frozenset().union(*(by_row.get(rid, frozenset()) for rid in p.acceptance))
        for p in agentic
    }

    def reason(n: int) -> str | None:
        d = decisions.get(n)
        return d.reason if d is not None else None

    out: list[PhaseAsks] = []
    for p in agentic:
        claims = reason(p.number) == "ask"
        others: set[str] = set()
        for q in agentic:
            if q.number == p.number:
                continue
            if claims or reason(q.number) not in WAIVING:
                others |= asks[q.number]
        out.append(PhaseAsks(number=p.number, asks=asks[p.number], own=asks[p.number] - others))
    return out


def tier_id(plan_slug: str, number: int) -> str:
    """The spec-journal decision that says why phase `number` is above
    `standard` (#813) — `tier-<plan>-p<N>`, superseded as `…-p<N>-<k>`."""
    return f"tier-{plan_slug}-p{number}"


def tier_reasons(entries: Iterable[JournalEntry], plan: str | Sequence[str]) -> frozenset[int]:
    """The phase numbers whose tier has a recorded reason: a
    `tier-<plan>-p<N>[-<k>]` decision, or a `phase-split-<plan>-p<N>` split
    whose reason is `tier:` (the phase exists because it needs that tier,
    which already says why — recording it twice would be ceremony)."""
    entries = list(entries)
    id_re = re.compile(rf"^tier-{_any(plan)}-p([1-9][0-9]*)(?:-[1-9][0-9]*)?$")
    reasoned = {
        int(m.group(1))
        for e in entries
        if e.kind == "decision" and e.title.strip() and (m := id_re.match(e.id)) is not None
    }
    reasoned |= {n for n, d in split_decisions(entries, plan).items() if d.reason == "tier"}
    return frozenset(reasoned)
