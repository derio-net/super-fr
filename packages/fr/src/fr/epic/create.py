"""`fr epic create`: an empty epic file and its journal (spec 2026-11-29-epics-architect
R26). Every refusal fires before a byte is written, and a journal that cannot be written
takes the epic file back with it: the two exist together or not at all."""

from __future__ import annotations

import re
from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.atomic import write_text_atomic
from fr.artifacts.layout import layout_for
from fr.epic.check import epic_files
from fr.epic.model import (
    DECISION_HEADERS,
    OPEN_QUESTION_HEADERS,
    SUB_FEATURE_HEADERS,
    EpicError,
)
from fr.journal.model import archived_journal_path, journal_header, journal_path

_SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_DATED_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(-|$)")


def check_slug(slug: str) -> None:
    """An epic's slug names a design that lives for months and is typed often, so it has no
    date and no path part. `EpicError` when *slug* is not one."""
    if _DATED_RE.match(slug):
        raise EpicError(f"an epic slug has no date prefix (got {ascii(slug)}): name the design")
    if not _SLUG_RE.fullmatch(slug):
        raise EpicError(
            f"an epic slug is lowercase words joined by `-`, no path separator (got {ascii(slug)})"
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

    `EpicError` for a bad slug, a title that is not one line, a slug already taken (live
    or archived), and a journal that already exists for the slug: its entries are a record
    this verb never replaces. Under quiet and stealth the two files go to the epic root in
    one pushed commit (`fr.epic.root.create`), the slug checked against the fetched tip."""
    from fr.artifacts.registry import artifact_kind

    check_slug(slug)
    title = (title or slug.replace("-", " ").capitalize()).strip()
    if not title or any(ch in title for ch in "\r\n"):
        raise EpicError("an epic's title is one line of text")
    if paths.outside_repo(root) is not None:  # the shared epic root (2026-12-09 R4)
        from fr.epic.root import create

        return create(root, slug, title)
    if epic_files(root, slug):
        raise EpicError(f"epic {slug!r} already exists (live or archived)")
    journal = journal_path(root, "epic", slug)
    for taken in (journal, archived_journal_path(root, "epic", slug)):
        if taken.exists():
            raise EpicError(
                f"a journal for epic {slug!r} already exists at {taken}: "
                "restore its epic file, or choose another slug"
            )
    epic = layout_for(root).path("epic", slug)
    epic.parent.mkdir(parents=True, exist_ok=True)
    journal.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(epic, new_epic_text(title, artifact_kind("epic").current_version))
    try:
        write_text_atomic(journal, journal_header(slug))
    except OSError:
        epic.unlink(missing_ok=True)
        raise
    return epic, journal
