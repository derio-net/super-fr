"""`fr epic close`: the offline half of the close invariant (spec 2026-11-29-epics-architect
R19). An epic closes when every sub-feature is delivered and no question is open: its file
and its journal move to the archive, and nothing else changes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from fr.acceptance.logical import resolve_logical_at
from fr.artifacts import paths
from fr.artifacts.layout import layout_for
from fr.epic.check import load_epic
from fr.epic.model import EpicError
from fr.epic.ready import IssueStates, refusal_text, undelivered
from fr.epic.speclink import specs_naming
from fr.journal.model import archived_journal_path, journal_path


@dataclass(frozen=True)
class Move:
    src: Path
    dst: Path


@dataclass(frozen=True)
class ClosePlan:
    """What closing would do: the *refusals* that stop it, else the *moves* it makes."""

    refusals: tuple[str, ...]
    moves: tuple[Move, ...]


def close_plan(root: Path, slug: str, issues: IssueStates) -> ClosePlan:
    """The refusals, or the two moves, for closing epic *slug*. Moves nothing. Under
    quiet and stealth closing moves no file (`fr.epic.root.close` records it), so a plan
    with no refusal holds no move either; an epic file with a change not yet on the remote
    refuses there (spec 2026-12-09-epics-off-repo R8)."""
    off_repo = paths.outside_repo(root) is not None
    loaded = load_epic(root, slug)
    if loaded.archived:
        done = "closed" if off_repo else "archived"
        return ClosePlan((f"epic {slug} is already {done}",), ())
    epic = loaded.epic
    refusals: list[str] = []
    if off_repo:  # the epic root is shared: only what is on the remote is closed (R8)
        from fr.epic.root import pending_change

        pending = pending_change(root, loaded.path)
        refusals += [pending] if pending is not None else []
    if not epic.sub_features:
        refusals.append("the epic has no sub-feature: there is nothing it delivered")
    refusals += [
        refusal_text(sub, state)
        for sub, state in undelivered(epic, specs_naming(root, slug), issues)
    ]
    refusals += [f"{q.id} is open: {q.question}" for q in epic.open_questions]
    if refusals or off_repo:  # off repo, closing moves nothing: a record (R8)
        return ClosePlan(tuple(refusals), ())

    found = resolve_logical_at(f"epic:{slug}", root)
    assert found is not None  # load_epic found it
    moves = [
        Move(
            found.path,
            layout_for(root, read_only=True).path_in(found.feature_root, "epic-archived", slug),
        )
    ]
    journal = journal_path(root, "epic", slug)
    if journal.is_file():
        moves.append(Move(journal, archived_journal_path(root, "epic", slug)))
    taken = [m.dst for m in moves if m.dst.exists()]
    if taken:
        return ClosePlan(tuple(f"{p} already exists" for p in taken), ())
    return ClosePlan((), tuple(moves))


def apply_close(plan: ClosePlan, mover: Callable[[Path, Path], None]) -> None:
    """Perform *plan*'s moves through *mover*, each `(src, dst)`. A plan with refusals moves
    nothing and raises `EpicError` naming them."""
    if plan.refusals:
        raise EpicError("; ".join(plan.refusals))
    for move in plan.moves:
        mover(move.src, move.dst)
