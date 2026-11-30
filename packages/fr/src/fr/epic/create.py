"""`fr epic create`: an empty epic file and its journal (spec 2026-11-29-epics-architect
R26). The file is written first: the journal's writer refuses an entry for an epic with
no file (R5)."""

from __future__ import annotations

import re
from pathlib import Path

from fr.artifacts import paths
from fr.epic.check import epic_files
from fr.epic.model import (
    DECISION_HEADERS,
    OPEN_QUESTION_HEADERS,
    SUB_FEATURE_HEADERS,
    EpicError,
)
from fr.journal.model import journal_header, journal_path

_SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_DATED_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(-|$)")


def check_slug(slug: str) -> None:
    """An epic's slug names a design that lives for months and is typed often, so it has no
    date and no path part. `EpicError` when *slug* is not one."""
    if _DATED_RE.match(slug):
        raise EpicError(f"an epic slug has no date prefix (got {slug!r}): name the design")
    if not _SLUG_RE.match(slug):
        raise EpicError(
            f"an epic slug is lowercase words joined by `-`, no path separator (got {slug!r})"
        )


def _table(headers: tuple[str, ...]) -> str:
    return f"| {' | '.join(headers)} |\n|{'|'.join('-' * (len(h) + 2) for h in headers)}|\n"


def new_epic_text(title: str, version: int) -> str:
    """The text of an empty epic: its six sections and three empty tables."""
    return (
        f"---\nfr_schema: {version}\n---\n# {title}\n\n"
        "## Brief\n\n\n## Vocabulary\n\n\n"
        f"## Decisions\n{_table(DECISION_HEADERS)}\n"
        f"## Sub-features\n{_table(SUB_FEATURE_HEADERS)}\n"
        f"## Open questions\n{_table(OPEN_QUESTION_HEADERS)}\n"
        "## Non-goals\n\n"
    )


def create_epic(root: Path, slug: str, title: str | None) -> tuple[Path, Path]:
    """Write the empty epic *slug* and its journal header; return `(epic, journal)`.

    `EpicError` for a bad slug or one already taken, live or archived."""
    from fr.artifacts.registry import artifact_kind

    check_slug(slug)
    if epic_files(root, slug):
        raise EpicError(f"epic {slug!r} already exists (live or archived)")
    epic = paths.kind_dir("epic", paths.space_for(root)) / f"{slug}.md"
    epic.parent.mkdir(parents=True, exist_ok=True)
    epic.write_text(
        new_epic_text(
            title or slug.replace("-", " ").capitalize(), artifact_kind("epic").current_version
        )
    )
    journal = journal_path(root, "epic", slug)
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.write_text(journal_header(slug))
    return epic, journal
