"""Fixtures for the epic tests: an epic file, its journal and specs in a tmp repo."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fr.artifacts.paths import ARTIFACT_ROOT
from fr.journal.model import JournalEntry, append_journal_entry, journal_path

EPIC = """\
---
fr_schema: 1
---
# Demo epic

## Brief
The brief.

## Vocabulary
Words.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | One. | d1 |
| D2 | Two. | d2 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | first | | | The first. |
| S2 | second | | S1 | The second. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals
None.
"""


RELATIONSHIP_ROWS = """\
| L1 | part-of | | epic:ops | The overview explains the split. | |
| L2 | needs | S2 | epic:observe#S2 | Reads its observation contract. | D1 |
| L3 | related | | #1730 | Existing owner. | |
"""


def charted(text: str = EPIC, rows: str = RELATIONSHIP_ROWS, *, stamp: int = 2) -> str:
    """*text* stamped *stamp*, with a `## Relationships` table of *rows* before Non-goals."""
    table = (
        "## Relationships\n| ID | Kind | From | To | Why | Decision |\n"
        "|----|------|------|----|-----|----------|\n" + rows + "\n"
    )
    stamped = text.replace("fr_schema: 1", f"fr_schema: {stamp}", 1)
    return stamped.replace("## Non-goals", table + "## Non-goals", 1)


def git_repo(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.email", "t@example.com"], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "T"], check=True)
    return root


def write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def write_epic(root: Path, slug: str = "demo", text: str = EPIC, *, archived: bool = False) -> Path:
    base = f"{ARTIFACT_ROOT}/implemented/epics" if archived else f"{ARTIFACT_ROOT}/epics"
    return write(root, f"{base}/{slug}.md", text)


def decision(
    id: str,
    *,
    operator: bool = True,
    supersedes: str | None = None,
    imported: str | None = None,
    kind: str = "decision",
) -> JournalEntry:
    return JournalEntry(
        kind=kind,  # type: ignore[arg-type]
        scope="epic",
        id=id,
        created="2026-11-30T10:00:00+00:00",
        title=f"{id} title",
        decided_by="operator" if operator and imported is None and kind == "decision" else None,
        supersedes=supersedes,
        imported=imported,
    )


def add_entries(root: Path, slug: str, *entries: JournalEntry, scope: str = "epic") -> Path:
    path = journal_path(root, scope, slug)  # type: ignore[arg-type]
    for entry in entries:
        append_journal_entry(path, slug, entry)
    return path


def write_spec(root: Path, name: str, epic_key: str | None, *, archived: bool = False) -> Path:
    base = f"{ARTIFACT_ROOT}/implemented/specs" if archived else f"{ARTIFACT_ROOT}/specs"
    front = (
        f"---\nfr_schema: 2\nepic: {epic_key}\n---\n" if epic_key else "---\nfr_schema: 2\n---\n"
    )
    return write(root, f"{base}/{name}-design.md", front + f"# {name}\n\n## Implementation Plans\n")
