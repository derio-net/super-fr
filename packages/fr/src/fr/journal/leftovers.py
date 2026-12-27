"""A run's own leftovers, as the gates print them (spec 2026-12-01-run-leftovers-phase R3–R5).

`fr.journal.model.leftover_ids` is the one definition of a leftover; this module turns it
into the lines every refusal prints — `fr journal check --require-reviews`, `deliver` and
`fr journal file` — so the three cannot word the two ways out differently.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from pathlib import Path
from typing import TYPE_CHECKING, Literal, get_args

from fr.journal.model import JournalEntry, JournalScope, leftover_ids

if TYPE_CHECKING:
    from fr.plan_ops import TaskSpec

__all__ = [
    "LEFTOVER_RULE",
    "LEFTOVERS_MARKERS",
    "Kind",
    "generated_phases",
    "leftover_lines",
    "leftover_task",
    "marker_qids",
    "parse_qualified_id",
    "qualified_id",
    "reopen_command",
]

Kind = Literal["phase", "lens"]
"""Which leftovers phase: the phase group's (`phase`) or the lens review's (`lens`)."""

LEFTOVERS_MARKERS: dict[Kind, str] = {"phase": "leftovers-phase", "lens": "leftovers-lens"}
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


def exit_record_id(fid: str) -> bool:
    """An id `fr.verification.baseline` reads the run's exit from: `exit-baseline`, which fr
    writes when the spec review resolves, or `exit-change-<n>`, which `fr verification set`
    writes. Reserved for an entry of any kind: one that holds the id keeps fr from writing
    its own."""
    return fid == "exit-baseline" or fid.startswith("exit-change-")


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


def is_marker(entry: JournalEntry) -> bool:
    """A leftovers marker: the decision fr writes when it generates the phase (R7)."""
    return entry.kind == "decision" and entry.id in LEFTOVERS_MARKERS.values()


def marker_qids(marker: JournalEntry) -> list[str]:
    """The qualified ids a marker lists, one `- <qid>` line each, in order."""
    return [
        line.removeprefix("- ").strip()
        for line in marker.body.splitlines()
        if line.startswith("- ")
    ]


def leftover_task(number: int, n: int, qid: str, title: str, body: str) -> TaskSpec:
    """Task *n* of the generated phase *number*: fix the carried finding *qid* (R8).
    THE renderer: `fr.run.leftovers.generate` writes it, `generated_phases` re-renders
    it to tell fr's phase from an authored one."""
    scope, slug, fid = parse_qualified_id(qid) or ("<scope>", "<slug>", qid)
    sid = f"P{number}.T{n}"
    resolve = (
        f"fr journal resolve --scope {scope} --slug {slug} --id {fid} --state fixed "
        '--note "<what changed, and the test that pins it>"'
    )
    return {
        "number": n,
        "title": f"{qid} — {title}",
        "steps": [
            {"id": f"{sid}.S1", "text": f"RED: a test that fails while {qid} stands.\n\n"
             f"{body.strip() or title}"},
            {"id": f"{sid}.S2", "text": f"GREEN: fix it in this change, then {resolve}."},
            {"id": f"{sid}.S3", "text": "REFACTOR: clean what the fix touched; tests stay green."},
        ],
    }  # fmt: skip


def _rendered_tasks(repo_root: Path, marker: JournalEntry) -> list[TaskSpec] | None:
    """The tasks `generate` renders for the findings *marker* lists, each read from its
    own journal; None when one cannot be read (then nothing is waived)."""
    from fr.journal.model import JournalParseError, read_journal

    assert marker.phase is not None
    tasks: list[TaskSpec] = []
    for n, qid in enumerate(marker_qids(marker), start=1):
        parsed = parse_qualified_id(qid)
        if parsed is None:
            return None
        scope, slug, fid = parsed
        try:
            entries, _ = read_journal(repo_root, scope, slug)
        except OSError, JournalParseError:
            return None
        found = next(
            (e for e in entries if e.id == fid and e.kind == "finding" and e.resolves is None),
            None,
        )
        if found is None:
            return None
        tasks.append(leftover_task(marker.phase, n, qid, found.title, found.body))
    return tasks


def generated_phases(plan_entries: list[JournalEntry], plan_dir: Path, repo_root: Path) -> set[int]:
    """The phases fr generated: a leftovers marker names each, the phase file still
    matches the digest the marker recorded, and its tasks are exactly what `generate`
    renders for the findings the marker lists (review l-security-r2: a hand-written
    marker over an authored phase waives nothing). Any other phase is judged as usual."""
    import yaml

    out: set[int] = set()
    for e in plan_entries:
        if not is_marker(e) or e.phase is None:
            continue
        recorded = [
            line.removeprefix(DIGEST_PREFIX).strip()
            for line in e.body.splitlines()
            if line.startswith(DIGEST_PREFIX)
        ]
        path = plan_dir / f"{e.phase:02d}.yaml"
        if not (recorded and path.is_file()):
            continue
        text = path.read_text()
        if phase_digest(text) != recorded[-1]:
            continue
        tasks = _rendered_tasks(repo_root, e)
        if tasks and (yaml.safe_load(text) or {}).get("tasks") == tasks:
            out.add(e.phase)
    return out


LEFTOVER_RULE = (
    "a leftover is in-scope work, or the run's own note, moved out of scope without the "
    "operator: the run fixes it, or the operator lets it stand"
)


LET_IT_STAND_NOTE = (
    "    before you ask, tell the operator: where fr files issues, a finding that stands still "
    "needs a tracking issue before `deliver` passes. After the answer is recorded, name an "
    "existing issue with `fr journal resolve … --state deferred --tracked-by <issue>`, or open "
    "a new one with `fr journal file …`. Letting the finding stand does not approve a new "
    "issue: ask for that too"
)
"""What accepting a leftover still costs (gh#2266): `fr.record.pr_body.unaccounted` asks a
tracking issue of every finding left out of scope, the operator's included."""


def qualified_id(scope: str, slug: str, fid: str) -> str:
    """`<scope>/<slug>/<id>`: a finding named across a run's journals."""
    return f"{scope}/{slug}/{fid}"


def parse_qualified_id(qid: str) -> tuple[JournalScope, str, str] | None:
    """`qualified_id`'s inverse: `(scope, slug, id)`, or None when *qid* is not one (an
    unknown scope, or an empty slug or id)."""
    scope, _, rest = qid.partition("/")
    slug, _, fid = rest.rpartition("/")
    if scope not in get_args(JournalScope) or not slug or not fid:
        return None
    return scope, slug, fid  # type: ignore[return-value]


def reopen_id(fid: str, entries: list[JournalEntry]) -> str:
    """`<fid>-reopen-<n>`, n one past the highest reopen id the journal holds for
    `fid` (review p1-r4): the id `fr journal add` would derive is the same every
    time, so a second reopen of one finding would be refused as a duplicate."""
    pattern = re.compile(rf"^{re.escape(fid)}-reopen-([1-9][0-9]*)$")
    taken = [int(m.group(1)) for e in entries if (m := pattern.match(e.id))]
    return f"{fid}-reopen-{max(taken, default=0) + 1}"


def reopen_command(scope: str, slug: str, fid: str, entries: list[JournalEntry]) -> str:
    """The whole command that reopens finding `fid` of that journal."""
    entry = next((e for e in entries if e.id == fid and e.resolves is None), None)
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
            f"    fix it: {reopen_command(scope, slug, fid, entries)}; "
            "fix it in this change; then "
            f"fr journal resolve --scope {scope} --slug {slug} --id {fid} --state fixed "
            '--note "<the evidence>"'
        )
        lines.append(
            "    or let it stand: ask the operator, then "
            f"fr journal resolve --scope {scope} --slug {slug} --id {fid} --state out-of-scope "
            '--answered-by operator --note "<the operator\'s answer>" '
            "(it needs a session fr can read; without one, fix it)"
        )
    if lines:
        lines.append(LET_IT_STAND_NOTE)
    return lines
