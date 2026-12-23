"""`RunSource`: the runs whose next ticket is offered, as run-unit `WorkItem`s (spec
2026-12-batch-ready-tickets R7). An item is an offer, never a permission: whoever starts it
goes through the same decision again. It never touches a runner, and `tick` does not know it.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING

from fr_dispatch.work_item import WorkItem, run_item_id

if TYPE_CHECKING:
    from fr.placement.live import MergedPrs
    from fr.run.ready import Row


class RunSource:
    """The offered tickets of every live run of the repository *root* is a checkout of, read
    through `fr.run.ready.listing`. *refresh* runs before each read (the command's fetch: it
    returns the origin's branches, or None when it did not ask). A read is kept, and not made
    again, until a ref, the origin's branches, a checkout's commit or uncommitted fr files, a
    workspace record or the set of workspaces changes; a read in which the forge or a remote
    did not answer, or a publication of this host was unfinished, is not kept."""

    name = "runs"

    def __init__(
        self,
        root: Path,
        forge: MergedPrs | None,
        refresh: Callable[[], frozenset[str] | None] | None = None,
    ) -> None:
        self.root = Path(root)
        self.forge = forge
        self.refresh = refresh
        self._kept: tuple[str, list[WorkItem]] | None = None

    def discover(self) -> list[WorkItem]:
        from fr import _hosts
        from fr.run.ready import listing, main_checkout

        origin = self.refresh() if self.refresh is not None else None
        main = main_checkout(self.root)
        repo = _hosts.origin_slug(main)
        if not repo:
            raise ValueError(f"{main}: the origin names no owner/name, so no run item has an id")
        seen = _digest(main, origin)
        if self._kept is not None and self._kept[0] == seen:
            return list(self._kept[1])
        found = listing(self.root, self.forge, origin=origin)
        items = [_item(repo, row) for row in found.rows if row.offered]
        self._kept = None if found.transient else (seen, items)
        return items


def _item(repo: str, row: Row) -> WorkItem:
    workflow = str(row.unit.get("workflow") or "").partition("@")[0]
    return WorkItem(
        id=run_item_id(repo, row.run),
        unit="run",
        workflow=workflow,
        repo=repo,
        parent=None,
        inputs=(),
        payload={"unit": row.unit, "here": asdict(row.here), "elsewhere": asdict(row.elsewhere)},
    )


def _digest(main: Path, origin: frozenset[str] | None) -> str:
    """One digest of everything a listing of *main* reads that can move: the refs of the
    product clone and of each tracking clone, the origin's branches, each checkout's commit and
    the bytes of its uncommitted fr files, and the bytes of every workspace record."""
    from fr.git import git_answer
    from fr.isolation.types import list_states, state_dir
    from fr.placement import stealth

    parts = [
        git_answer(main, "for-each-ref", "--format=%(objectname) %(refname)").stdout,
        git_answer(main, "worktree", "list", "--porcelain").stdout,
        repr(sorted(origin)) if origin is not None else "not asked",
    ]
    checkouts = [main]
    for line in parts[1].splitlines():
        if line.startswith("worktree "):
            checkouts.append(Path(line.removeprefix("worktree ")))
    for state in list_states(main):
        if state.tracking:
            clone = stealth.worktree_path(state.worktree, stealth.parse_ref(state.tracking))
            checkouts.append(clone)
            parts.append(
                git_answer(clone, "for-each-ref", "--format=%(objectname) %(refname)").stdout
            )
    for checkout in dict.fromkeys(checkouts):
        parts.append(f"{checkout}\0{_uncommitted(checkout)}")
    records = state_dir(main)
    for record in sorted(records.glob("*.json")) if records.is_dir() else ():
        parts.append(f"{record.name}\0{record.read_bytes().hex()}")
    return hashlib.sha256("\n".join(parts).encode("utf-8", "surrogateescape")).hexdigest()


def _uncommitted(checkout: Path) -> str:
    """The digest of every uncommitted file of fr's in *checkout* (all of it in a placement
    checkout, the artifact roots and `.fr/` in a product one)."""
    from fr.artifacts import paths
    from fr.git import git_answer

    if not checkout.is_dir():
        return "gone"
    tops = [paths.ARTIFACT_ROOT, paths.OLD_ARTIFACT_ROOT, ".fr", paths.FEATURES_DIR, "repo"]
    status = git_answer(
        checkout, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", *tops
    ).stdout
    digest = hashlib.sha256(status.encode("utf-8", "surrogateescape"))
    for entry in status.split("\0"):
        path = checkout / entry[3:] if len(entry) > 3 else None
        if path is not None and path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()
