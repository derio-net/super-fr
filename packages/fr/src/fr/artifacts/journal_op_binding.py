"""The journal kind's 7 -> 8 hop: an `op` entry's `head`, `text`, `harness` and `model` (spec
2026-12-batch-premerge-ops-coverage, Artifact versions).

Stamp-only. An `op` entry's body lines are read by name, and an fr at 7 skips a line it does not
know, so it would count a proof that is bound to another PR head or another definition of the op:
the stamp makes it say "written by a newer fr" instead. A version-7 journal whose `op` entry
already carries one of the four lines was spliced by hand or re-stamped backwards: the hop
REFUSES it rather than certify it, leaving it byte-identical. The structure validator reports the
same journal (`fr.artifacts.structure.validate_journal`).
"""

from __future__ import annotations

from pathlib import Path

from fr.artifacts.runner import MIGRATIONS, SchemaMigration

KIND = "journal"
VERSION = 8


def bound_ids(text: str) -> list[str]:
    """Ids of the `op` entries in a journal's text that carry a binding line; a journal that
    does not parse has none this hop can name (the validator reports it)."""
    from fr.journal.model import JournalParseError, parse_journal

    try:
        entries = parse_journal(text)
    except JournalParseError:
        return []
    return [e.id for e in entries if e.kind == "op" and is_bound(e.body)]


def is_bound(body: str) -> bool:
    """Whether an `op` entry's *body* carries one of the binding lines."""
    from fr.journal.model import OP_BINDING_KEYS

    return any(line.partition(": ")[0] in OP_BINDING_KEYS for line in body.splitlines())


def _stamp_only(path: Path) -> None:
    bound = bound_ids(path.read_text())
    if bound:
        raise ValueError(
            f"{path.name}: stamped journal schema 7 but its op entr(ies) {', '.join(bound)} "
            "carry `head`, `text`, `harness` or `model`: an fr at schema 7 could not have "
            "written them; left as it is (fix the journal by hand)"
        )


MIGRATIONS.register(
    SchemaMigration(
        kind=KIND,
        from_version=7,
        to_version=VERSION,
        fn=_stamp_only,
        description="journal 7 -> 8: what a proof of an op is bound to (stamp only)",
    )
)
