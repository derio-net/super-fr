"""A run's own leftovers, as the gates print them (spec 2026-12-01-run-leftovers-phase R3–R5).

`fr.journal.model.leftover_ids` is the one definition of a leftover; this module turns it
into the lines every refusal prints — `fr journal check --require-reviews`, `deliver` and
`fr journal file` — so the three cannot word the two ways out differently.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from pathlib import Path

from fr.journal.model import JournalEntry, leftover_ids

__all__ = [
    "LEFTOVER_RULE",
    "LEFTOVERS_MARKERS",
    "generated_phases",
    "leftover_lines",
    "qualified_id",
]

LEFTOVERS_MARKERS = {"phase": "leftovers-phase", "lens": "leftovers-lens"}
"""The plan-journal decision fr writes once per kind when it generates a leftovers phase
(spec 2026-12-01-run-leftovers-phase R7); its `phase` is the generated phase's number."""


DIGEST_PREFIX = "phase file digest: sha256:"
"""The marker body's line binding it to the phase file fr generated (security review)."""


def names_id(fid: str, base: str) -> bool:
    """*fid* is *base*, or a `<base>-<digits>` form of it (the id a later entry takes
    when *base* is already in the journal)."""
    tail = fid.removeprefix(f"{base}-")
    return fid == base or (tail != fid and tail.isdigit())


def reserved_marker_id(fid: str) -> bool:
    """A marker id, or a `<marker>-<k>` form of one: written only by
    `fr.run.leftovers.generate`, never through the record engine."""
    return any(names_id(fid, marker) for marker in LEFTOVERS_MARKERS.values())


def phase_digest(text: str) -> str:
    """sha256 of a phase file's header and tasks — what its author wrote. The `state`
    section (ticks, completion) and `tracking_issue` move as the phase runs, so they are
    left out: ticking the generated phase keeps it fr's."""
    import hashlib
    import json

    import yaml

    doc = yaml.safe_load(text) or {}
    header = {k: v for k, v in (doc.get("phase") or {}).items() if k != "tracking_issue"}
    canonical = json.dumps({"phase": header, "tasks": doc.get("tasks")}, sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def generated_phases(plan_entries: list[JournalEntry], plan_dir: Path) -> set[int]:
    """The phases fr generated: a leftovers marker names each, and the phase file still
    matches the digest the marker recorded. An edited phase is judged like any other."""
    out: set[int] = set()
    for e in plan_entries:
        if e.kind != "decision" or e.id not in LEFTOVERS_MARKERS.values() or e.phase is None:
            continue
        recorded = [
            line.removeprefix(DIGEST_PREFIX).strip()
            for line in e.body.splitlines()
            if line.startswith(DIGEST_PREFIX)
        ]
        path = plan_dir / f"{e.phase:02d}.yaml"
        if recorded and path.is_file() and phase_digest(path.read_text()) == recorded[-1]:
            out.add(e.phase)
    return out


LEFTOVER_RULE = (
    "a leftover is in-scope work, or the run's own note, moved out of scope without the "
    "operator: the run fixes it, or the operator lets it stand"
)


def qualified_id(scope: str, slug: str, fid: str) -> str:
    """`<scope>/<slug>/<id>`: a finding named across a run's journals."""
    return f"{scope}/{slug}/{fid}"


def reopen_id(fid: str, entries: list[JournalEntry]) -> str:
    """`<fid>-reopen-<n>`, n one past the highest reopen id the journal holds for
    `fid` (review p1-r4): the id `fr journal add` would derive is the same every
    time, so a second reopen of one finding would be refused as a duplicate."""
    pattern = re.compile(rf"^{re.escape(fid)}-reopen-([1-9][0-9]*)$")
    taken = [int(m.group(1)) for e in entries if (m := pattern.match(e.id))]
    return f"{fid}-reopen-{max(taken, default=0) + 1}"


def _reopen(
    scope: str, slug: str, entry: JournalEntry | None, fid: str, entries: list[JournalEntry]
) -> str:
    where = ""
    if scope == "plan":
        where = f" --phase {entry.phase}" if entry and entry.phase is not None else " --global"
    return (
        f"fr journal add --scope {scope} --slug {slug} --kind finding --resolves {fid} "
        f"--state open --id {reopen_id(fid, entries)} "
        f'--title "reopen {fid}: a leftover is this change\'s"{where}'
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
            f"    fix it: {_reopen(scope, slug, entry, fid, entries)}; fix it in this change; then "
            f"fr journal resolve --scope {scope} --slug {slug} --id {fid} --state fixed "
            '--note "<the evidence>"'
        )
        lines.append(
            "    or let it stand: ask the operator, then "
            f"fr journal resolve --scope {scope} --slug {slug} --id {fid} --state out-of-scope "
            '--answered-by operator --note "<the operator\'s answer>"'
        )
    return lines
