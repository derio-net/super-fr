"""Which op records and row walks `fr ops` wrote itself, and on which branch (spec
2026-12-batch-premerge-ops-coverage R14, R15; lens l-security-r1).

Under `repo` the ops workspace holds the PR's files beside the stage's own evidence, and a merge
of a new head, by git or by hand, may keep what an earlier head carried. Neither a file nor a
commit then tells who wrote a record. So the writer notes each record it writes, by a digest of
its content, in this clone's git directory: no commit, merge or checkout reaches that, and every
worktree of the clone, an ops container's included, shares it. The DevOps stage counts only a
record noted for its ops branch. It holds whatever becomes of the branch afterwards (a replay, a
hand merge, a re-cut), and a record nobody noted, from a head no gate ever saw or from before fr
kept these notes, is asked for again.

Under quiet and stealth the evidence is on the artifact branch, which other machines write too
and no PR head is ever merged into; there the artifact pin decides (`fr.ops.placement`).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fr.acceptance.model import Walk
    from fr.journal.model import JournalEntry

NOTES = Path("fr") / "ops-records"
"""Below the common git directory: one `<branch> <digest>` line per record."""


def _digest(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def entry_digest(entry: JournalEntry) -> str:
    from fr.journal.model import op_fields

    return _digest("op", entry.id, entry.created, op_fields(entry))


def walk_digest(row_id: str, walk: Walk) -> str:
    return _digest("walk", row_id, walk.model_dump(mode="json"))


def note(root: Path, digests: Iterable[str]) -> None:
    """Note *digests* as written by `fr ops` on the branch checked out at *root*; nothing outside
    a git checkout or on no branch. A note that cannot be written is said and never replaces the
    result of what ran: the stage then asks for the record again."""
    from fr.artifacts.paths import _common_dir
    from fr.ops.record_commit import _say
    from fr.run.adopt import current_branch

    if (common := _common_dir(root)) is None or (branch := current_branch(root)) is None:
        return
    path = common / NOTES
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as notes:
            notes.write("".join(f"{branch} {d}\n" for d in digests))
    except OSError as exc:
        _say(
            f"fr: the record is written, but fr cannot note in {path} that it made it ({exc}), so "
            "the DevOps stage will not count it: record it again once that is cleared"
        )


def made_on(root: Path, branch: str) -> frozenset[str]:
    """The digests noted for *branch* in the clone of the checkout at *root*. `OSError` when the
    notes are there and cannot be read."""
    from fr.artifacts.paths import _common_dir

    common = _common_dir(root)
    if common is None:
        return frozenset()
    try:
        lines = (common / NOTES).read_text().splitlines()
    except FileNotFoundError:
        return frozenset()
    pairs = (line.rpartition(" ") for line in lines)
    return frozenset(digest for name, _, digest in pairs if name == branch)
