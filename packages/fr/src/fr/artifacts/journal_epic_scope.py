"""The journal kind's 4 -> 5 hop: the `epic` scope and its `supersedes` and `imported`
decision tokens (spec 2026-11-29-epics-architect R5, Design B).

Stamp-only. An fr at 4 reaches `journals/epics/` (the locator is `**/*.md`) but cannot
read an epic-scope entry or either token, so a version-4 journal holding one was spliced
by hand or re-stamped backwards: the hop REFUSES it rather than certify it, leaving it
byte-identical. The structure validator reports the same journal
(`fr.artifacts.structure.validate_journal`).
"""

from __future__ import annotations

from pathlib import Path

from fr.artifacts.runner import MIGRATIONS, SchemaMigration

KIND = "journal"


def epic_material_ids(text: str) -> list[str]:
    """Ids of the entries in a journal's text that need schema 5; a journal that does not
    parse has none this hop can name (the validator reports the parse)."""
    from fr.journal.model import JournalParseError, is_epic_material, parse_journal

    try:
        return [e.id for e in parse_journal(text) if is_epic_material(e)]
    except JournalParseError:
        return []


def _stamp_only(path: Path) -> None:
    ids = epic_material_ids(path.read_text())
    if ids:
        raise ValueError(
            f"{path.name}: stamped journal schema 4 but carries epic-scope or "
            f"`supersedes`/`imported` entr(ies) {', '.join(ids)} — an fr at schema 4 could "
            "not have written them; left as it is (fix the journal by hand)"
        )


MIGRATIONS.register(
    SchemaMigration(
        kind=KIND,
        from_version=4,
        to_version=5,
        fn=_stamp_only,
        description="journal 4 -> 5: the epic scope and its tokens (stamp only)",
    )
)
