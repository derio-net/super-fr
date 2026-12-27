"""The journal kind's 6 -> 7 hop: `same-as` on a finding that came back (spec
2026-12-batch-review-convergence R16).

Stamp-only. No stored value changes its meaning. An fr at 6 skips the token it does not know,
so it would read a linked pair as two findings: the stamp makes it say "written by a newer fr"
instead. A version-6 journal holding the token was spliced by hand or re-stamped backwards: the
hop REFUSES it rather than certify it, leaving it byte-identical. The structure validator
reports the same journal (`fr.artifacts.structure.validate_journal`).
"""

from __future__ import annotations

from pathlib import Path

from fr.artifacts.runner import MIGRATIONS, SchemaMigration

KIND = "journal"
VERSION = 7


def linked_ids(text: str) -> list[str]:
    """Ids of the findings in a journal's text that name an earlier one (`same-as`); a
    journal that does not parse has none this hop can name (the validator reports it)."""
    from fr.journal.model import JournalParseError, parse_journal

    try:
        return [e.id for e in parse_journal(text) if e.same_as is not None]
    except JournalParseError:
        return []


def _stamp_only(path: Path) -> None:
    linked = linked_ids(path.read_text())
    if linked:
        raise ValueError(
            f"{path.name}: stamped journal schema 6 but carries `same-as` on "
            f"{', '.join(linked)} — an fr at schema 6 could not have written it; left as it is "
            "(fix the journal by hand)"
        )


MIGRATIONS.register(
    SchemaMigration(
        kind=KIND,
        from_version=6,
        to_version=VERSION,
        fn=_stamp_only,
        description="journal 6 -> 7: `same-as` on a finding that came back (stamp only)",
    )
)
