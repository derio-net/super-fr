"""What a phase reviewer returned, read back out of its final message (spec
2026-10-02-opencode-observe-2 §E, R7).

A reviewer's return (`fr.run.observed.ChildDispatch.returned`) is the evidence
the orchestrator's journal is checked against. Pure text in, text out: no I/O,
no harness.

The reviewer ends its return with a fenced ```review-findings block, each line
`id | in/out | summary`, or the single line `none`. The fence is named
`review-findings` so it is never confused with the step's DERIVED `findings`
evidence (the closed-finding ids fr records at resolve).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from fr.run.evidence.target import EvidenceTarget

FENCE = "review-findings"

FINDING_ID_RE = re.compile(r"^p[1-9][0-9]*[a-z]?-r[1-9][0-9]*$")
"""The brief-prescribed id: `p<N>-r<k>`, or `p<N><letter>-r<k>` when several
reviewers share a phase (one letter each, assigned in the dispatch prompt)."""

_PHASE_ID_HINT = "the brief's p<N>-r<k> (or p<N><letter>-r<k> with several reviewers)"

DEBUG_FINDING_ID_RE = re.compile(r"^d-r[1-9][0-9]*$")
"""The fr-debugging review's id: `d-r<k>`, filed in the debug journal (spec
2026-11-29-batch-ci-evidence-truth R8)."""

SPEC_FINDING_ID_RE = re.compile(r"^s[1-9][0-9]*$")
"""A spec review's id: `s<k>`, filed in the spec journal — the ids
`fr-spec-reviewer` already gives its findings (spec 2026-11-29 R8, R10)."""

LEGACY_SPEC_FINDING_ID_RE = re.compile(r"^s-r[1-9][0-9]*(-[1-9][0-9]*)?$")
"""FROZEN: the spelling `fr-spec-reviewer` returned before `s<k>` — `s-r<k>` and
`s-r<k>-<n>` — still standing in live spec journals (spec
2026-12-01-run-leftovers-phase R1, review p1-r3). Read as reviewer-returned, owned by
the spec review alone; never offered to a reviewer again."""

REVIEWER_GRAMMARS = "p<N>-r<k>, d-r<k>, s<k>, l-<lens>-r<k>"
"""The reviewer grammars, as a reader is told them (spec 2026-12-01-run-leftovers-phase R1a)."""

_DEBUG_ID_HINT = "the brief's d-r<k>"
_SPEC_ID_HINT = "the brief's s<k>"


def fence_re(fence: str) -> re.Pattern[str]:
    """The regex that finds every fenced ```<fence> block; group 1 is its body.
    The one fence extractor for `review-findings` and `review-lens`."""
    return re.compile(
        rf"^[ \t]*```{re.escape(fence)}[ \t]*\r?\n(.*?)^[ \t]*```[ \t]*$",
        re.DOTALL | re.MULTILINE,
    )


def is_none(text: str) -> bool:
    """The word `none` as a reviewer or checker spells it: in any case, in backticks, with a
    full stop."""
    return text.strip(" \t`.").casefold() == "none"


PRIOR_FENCE = "prior-findings"
"""The block in which a reviewer of a review issued again says an earlier finding is fixed:
`<id> | fixed | <evidence>` (spec 2026-12-batch-review-convergence R16)."""

_SAME_AS = re.compile(r"\(\s*same as\s+`?([^\s()`]+)`?\s*\)[\s`.]*$", re.IGNORECASE)


def same_as_of(summary: str) -> str | None:
    """The earlier finding a returned summary names at its end, `(same as <id>)`, or None: in
    any case, in backticks, with a full stop, as `is_none` reads `none`."""
    found = _SAME_AS.search(summary)
    return found[1].rstrip(".") if found else None


def words_of(summary: str) -> str:
    """What a returned summary says of its finding, however it is spaced or ends, without the
    link at its end: the words under which one agent returns one finding again."""
    said = _SAME_AS.sub("", summary)
    return " ".join((said or summary).split()).strip(" .`").casefold()


def parse_prior_findings(text: str) -> dict[str, str] | None:
    """The last ```prior-findings block of `text` as `{id: evidence}`; None without one, and
    `ReviewFindingsBlockError` for a line that is not `<id> | fixed | <evidence>`."""
    body = last_block(text, PRIOR_FENCE)
    if body is None:
        return None
    found: dict[str, str] = {}
    for line in body.splitlines():
        if not line.strip() or is_none(line):
            continue
        parts = [p.strip() for p in line.split("|", 2)]
        parts[:2] = [p.strip("` ") for p in parts[:2]]
        if len(parts) != 3 or parts[1].casefold() != "fixed" or not parts[0] or not parts[2]:
            raise ReviewFindingsBlockError(
                f"{PRIOR_FENCE} line {line.strip()!r} is not `<id> | fixed | <evidence>`"
            )
        found[parts[0]] = parts[2]
    return found


def last_block(text: str, fence: str) -> str | None:
    """The body of the LAST ```<fence> block in `text`, or None when there is none."""
    blocks = list(fence_re(fence).finditer(text))
    return blocks[-1].group(1) if blocks else None


def unreturned_problem(ids: list[str], who: str) -> str:
    """THE reverse reviewer-return problem (spec 2026-12-01-run-leftovers-phase R1a):
    findings journaled since the step opened, in its reviewers' grammar, that no
    observed review-findings block names. One builder, for every review step."""
    return (
        f"journaled finding(s) in the id grammar of {who} that no review-findings block "
        f"returned: {', '.join(ids)} — a reviewer-grammar id is a reviewer's; the "
        "orchestrator's own notes take ids outside the reviewer grammars "
        f"({REVIEWER_GRAMMARS}). Resolve each `refuted` (no reviewer returned it) and "
        "journal your note again under an id of your own"
    )


class ReviewFindingsBlockError(ValueError):
    """A review-findings block fr cannot read: empty, a malformed line, or an
    id that is not the brief's `p<N>(<letter>)?-r<k>`."""


def parse_review_findings(
    text: str,
    *,
    id_re: re.Pattern[str] = FINDING_ID_RE,
    id_hint: str = _PHASE_ID_HINT,
) -> list[tuple[str, str, str]] | None:
    """The `(id, scope, summary)` rows of the LAST ```review-findings block in
    `text` — `[]` for the single line `none`, `None` when the text carries no
    block. Raises `ReviewFindingsBlockError` naming the first line it cannot
    read. `id_re` is the id grammar (the phase review's by default; the lens
    review passes its own, spec 2026-11-12-review-lenses §3.C) and `id_hint`
    the grammar's name in the error."""
    body = last_block(text, FENCE)
    if body is None:
        return None
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if not lines:
        raise ReviewFindingsBlockError(
            f"{FENCE} block is empty — one line per finding, or the single line `none`"
        )
    if len(lines) == 1 and is_none(lines[0]):
        return []
    rows: list[tuple[str, str, str]] = []
    for line in lines:
        parts = [part.strip() for part in line.split("|", 2)]
        if len(parts) != 3 or parts[1] not in ("in", "out") or not parts[2]:
            raise ReviewFindingsBlockError(
                f"{FENCE} block line {line!r} is not `<id> | in|out | <summary>`"
            )
        if id_re.match(parts[0]) is None:
            raise ReviewFindingsBlockError(f"{FENCE} block id {parts[0]!r} is not {id_hint}")
        if any(parts[0] == row[0] for row in rows):
            raise ReviewFindingsBlockError(
                f"{FENCE} block lists {parts[0]!r} more than once — one line per finding"
            )
        rows.append((parts[0], parts[1], parts[2]))
    return rows


def review_findings_rule(phase: int, free: Mapping[str, str] | None = None) -> str:
    """What a review-phase brief tells its reviewer to end its return with
    (spec §E, R7): the block `parse_review_findings` reads, ids prescribed.
    The orchestrator puts this text into the reviewer's prompt verbatim. `free`: the next
    free id of each series, by series (`fr.run.review_lineage.next_free`, spec
    2026-12-batch-review-convergence R14); without it, every series starts at 1."""
    plain = f"p{phase}-r"
    first = (free or {}).get(plain, f"{plain}1")
    lettered = ", ".join(v for k, v in sorted((free or {}).items()) if k != plain)
    each = f" ({lettered}; a letter not listed from r1)" if lettered else " (from r1)"
    return (
        f"End your return with a fenced {FENCE} block, one line per finding, "
        f"`<id> | in|out | <one-line summary>`, ids p{phase}-r<k> from {first} on, the next "
        "free id: an id is never used twice — or, "
        f"when the orchestrator dispatched several reviewers, p{phase}a-r<k>, "
        f"p{phase}b-r<k>, ... with the letter your dispatch prompt gives you, each from its "
        f"own next free id{each} — or the "
        "single line `none` when you raised nothing. `in` = this change is wrong, "
        "incomplete or worse than it needs to be; `out` = true, but not caused by this "
        "change. fr refuses the review-phase resolve while any returned id is missing "
        f"from the plan journal for phase {phase} or a later phase, or carries another "
        "scope there:\n"
        f"```{FENCE}\n{first} | in | <one-line summary>\n```"
    )


def id_grammar_for(target: EvidenceTarget) -> tuple[re.Pattern[str], str]:
    """The `(id_re, id_hint)` a reviewer of `target` returns its ids in: the
    phase review's `p<N>-r<k>`, the debug review's `d-r<k>`, a spec review's
    `s<k>`. The feature target (the lens review) has its own grammar,
    `fr.lenses.review.LENS_FINDING_ID_RE`, and is refused here."""
    if target.feature:
        raise ValueError("the lens review returns l-<lens>-r<k> ids: fr.lenses.review")
    if target.phase is not None:
        return FINDING_ID_RE, _PHASE_ID_HINT
    if target.scope == "debug":
        return DEBUG_FINDING_ID_RE, _DEBUG_ID_HINT
    return SPEC_FINDING_ID_RE, _SPEC_ID_HINT


def review_findings_rule_for(target: EvidenceTarget, free: Mapping[str, str] | None = None) -> str:
    """What a review brief tells its reviewer to end its return with, for
    `target` (spec 2026-11-29-batch-ci-evidence-truth R10). A phase target is
    `review_findings_rule(N)` unchanged; the debug and spec reviews name their
    own ids and journal, matched only against findings created since the step
    opened. The feature target (the lens review) carries `lens_review` instead
    and is refused."""
    id_grammar_for(target)  # refuses the feature target
    if target.phase is not None:
        return review_findings_rule(target.phase, free)
    series = "d-r" if target.scope == "debug" else "s"
    first = (free or {}).get(series, f"{series}1")
    ids = f"{series}<k>"
    numbered = f": from {first}, the next free id" if free else ""
    return (
        f"End your return with a fenced {FENCE} block, one line per finding, "
        f"`<id> | in|out | <one-line summary>`, ids {ids} with k continuing after the "
        f"highest {ids} already in the {target.scope} journal (k from 1 when it has none; "
        f"a second reviewer of the same attempt continues after the first's){numbered} — or the "
        "single line `none` when you raised nothing. `in` = this change is wrong, incomplete or "
        "worse than it needs to be; `out` = true, but not caused by this change. fr "
        "refuses the review's resolve while any returned id is missing from the "
        f"{target.scope} journal as a finding with no phase created since this step "
        "opened, or carries another scope there:\n"
        f"```{FENCE}\n{first} | in | <one-line summary>\n```"
    )


def reviewer_id_grammars() -> tuple[re.Pattern[str], ...]:
    """Every reviewer grammar (spec 2026-12-01-run-leftovers-phase R1): the phase,
    debug, spec (and its frozen legacy spelling) and lens reviews'. The ONE list:
    the leftover rule and the write-time ownership check read it."""
    from fr.lenses.review import LENS_FINDING_ID_RE  # lenses.review imports this module

    return (
        FINDING_ID_RE,
        DEBUG_FINDING_ID_RE,
        SPEC_FINDING_ID_RE,
        LEGACY_SPEC_FINDING_ID_RE,
        LENS_FINDING_ID_RE,
    )


def owned_id_grammars(target: EvidenceTarget | None) -> tuple[re.Pattern[str], ...]:
    """The reviewer grammars a review of `target` may journal (review p1-r2): the
    lens review's for the feature target, else `id_grammar_for`'s, plus the frozen
    legacy spelling for a spec review. `()` for no target."""
    if target is None:
        return ()
    if target.feature:
        from fr.lenses.review import LENS_FINDING_ID_RE

        return (LENS_FINDING_ID_RE,)
    id_re, _hint = id_grammar_for(target)
    if id_re is SPEC_FINDING_ID_RE:
        return (SPEC_FINDING_ID_RE, LEGACY_SPEC_FINDING_ID_RE)
    return (id_re,)


def unowned_reviewer_ids(ids: list[str], owned: tuple[re.Pattern[str], ...]) -> list[str]:
    """The ids in `ids` that match a reviewer grammar no pattern in `owned` covers."""
    return [
        fid
        for fid in ids
        if any(rx.match(fid) for rx in reviewer_id_grammars())
        and not any(rx.match(fid) for rx in owned)
    ]


def reviewer_id_refusal(ids: list[str], who: str) -> str:
    """THE write-time refusal (review p1-r2): a reviewer-grammar finding id journaled
    by a record that does not review in that grammar."""
    return (
        f"{who} may not journal finding(s) under a reviewer's id: {', '.join(ids)} — a "
        "reviewer-grammar id is written only by the review step that owns it; the "
        "orchestrator's own notes take ids outside the reviewer grammars "
        f"({REVIEWER_GRAMMARS})"
    )
