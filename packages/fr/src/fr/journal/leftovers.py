"""A run's own leftovers, as the gates print them (spec 2026-12-01-run-leftovers-phase R3–R5).

`fr.journal.model.leftover_ids` is the one definition of a leftover; this module turns it
into the lines every refusal prints — `fr journal check --require-reviews`, `deliver` and
`fr journal file` — so the three cannot word the two ways out differently.
"""

from __future__ import annotations

from collections.abc import Collection

from fr.journal.model import JournalEntry, leftover_ids

__all__ = ["LEFTOVER_RULE", "leftover_lines", "qualified_id"]

LEFTOVER_RULE = (
    "a leftover is in-scope work, or the run's own note, moved out of scope without the "
    "operator: the run fixes it, or the operator lets it stand"
)


def qualified_id(scope: str, slug: str, fid: str) -> str:
    """`<scope>/<slug>/<id>`: a finding named across a run's journals."""
    return f"{scope}/{slug}/{fid}"


def _reopen(scope: str, slug: str, entry: JournalEntry | None, fid: str) -> str:
    where = ""
    if scope == "plan":
        where = f" --phase {entry.phase}" if entry and entry.phase is not None else " --global"
    return (
        f"fr journal add --scope {scope} --slug {slug} --kind finding --resolves {fid} "
        f'--state open --title "reopen {fid}: a leftover is this change\'s"{where}'
    )


def leftover_lines(
    scope: str, slug: str, entries: list[JournalEntry], *, only: Collection[str] | None = None
) -> list[str]:
    """Each leftover of one journal (of `only`, when given) by qualified id, then its two
    ways out: reopen and fix it (a fix from `open` needs no operator), or record the
    operator's answer on an out-of-scope record. Empty when the journal holds none."""
    by_id = {e.id: e for e in entries if e.kind == "finding" and e.resolves is None}
    lines: list[str] = []
    for fid in leftover_ids(entries):
        if only is not None and fid not in only:
            continue
        entry = by_id.get(fid)
        title = f" — {entry.title}" if entry is not None else ""
        lines.append(f"{qualified_id(scope, slug, fid)}{title}")
        lines.append(
            f"    fix it: {_reopen(scope, slug, entry, fid)}; fix it in this change; then "
            f"fr journal resolve --scope {scope} --slug {slug} --id {fid} --state fixed "
            '--note "<the evidence>"'
        )
        lines.append(
            "    or let it stand: ask the operator, then "
            f"fr journal resolve --scope {scope} --slug {slug} --id {fid} --state out-of-scope "
            '--answered-by operator --note "<the operator\'s answer>"'
        )
    return lines
