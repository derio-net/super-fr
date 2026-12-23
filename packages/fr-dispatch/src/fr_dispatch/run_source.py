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
    from fr.run.ready.model import Row
    from fr.run.ready.refresh import Refreshed


class RunSource:
    """The offered tickets of every live run of the repository *root* is a checkout of, read
    through `fr.run.ready.listing`. *forge* says which branches merged (None: the repo's own).
    *refresh* runs before each read: the command's fetch (`fr.run.ready.refresh.refresh`), or
    with none given that without its network. A read is kept, and not made again, until what the
    refresh found, a ref, a checkout's commit or uncommitted fr files, a workspace record or the
    set of workspaces changes; a read in which the forge or a remote did not answer, or a
    publication of this host was unfinished, is not kept."""

    name = "runs"

    def __init__(
        self,
        root: Path,
        forge: MergedPrs | None = None,
        refresh: Callable[[], Refreshed] | None = None,
    ) -> None:
        self.root = Path(root)
        self.forge = forge
        self.refresh = refresh
        self._kept: tuple[str, list[WorkItem]] | None = None

    def discover(self) -> list[WorkItem]:
        from fr import _hosts
        from fr.run import ready
        from fr.run.ready.refresh import main_checkout, refresh

        main = main_checkout(self.root)
        repo = _hosts.origin_slug(main)
        if not repo:
            raise ValueError(f"{main}: the origin names no owner/name, so no run item has an id")
        got = self.refresh() if self.refresh is not None else refresh(main, fetch=False)
        seen = _digest(main, got)
        if self._kept is not None and self._kept[0] == seen:
            return list(self._kept[1])
        found = ready.listing(self.root, self.forge, got)
        items = [_item(repo, row) for row in found.rows if row.offered]
        self._kept = None if found.transient else (seen, items)
        return list(items)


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


def _digest(main: Path, got: Refreshed) -> str:
    """One digest of everything a listing of *main* reads that can move: what the refresh
    found, the refs of the product clone and of each stealth clone (tracking and configuration),
    each checkout's commit and the bytes of its uncommitted fr files, and the bytes of every
    workspace record."""
    from fr.isolation.types import state_dir
    from fr.placement import quiet
    from fr.run.ready.refresh import records, tracking_of
    from fr.settings import SettingsError

    asked = None if got.reported is None else sorted(got.reported.items())
    parts = [repr((asked, sorted(got.unfetched.items()), sorted(got.blocked.items())))]
    clones = [main]
    for state in records(main)[0]:
        try:
            found = tracking_of(state)
        except SettingsError, OSError:
            continue  # the listing names it, and its record's bytes are below
        if found is not None:
            clones += found[1:]
    checkouts: list[tuple[Path, bool]] = []  # and whether all of it is a placement's
    placements = {quiet.worktree_path(main).resolve(), quiet.config_worktree_path(main).resolve()}
    for clone in dict.fromkeys(clones):
        if not (clone / ".git").exists() and clone != main:
            parts.append(f"{clone}\0gone")
            continue
        parts.append(_git(clone, "for-each-ref", "--format=%(objectname) %(refname)"))
        worktrees = _git(clone, "worktree", "list", "--porcelain")
        parts.append(worktrees)
        for line in worktrees.split("\n"):
            if line.startswith("worktree "):
                here = Path(line.removeprefix("worktree "))
                checkouts.append((here, clone != main or here.resolve() in placements))
    for checkout, whole in checkouts:
        parts.append(f"{checkout}\0{_uncommitted(checkout, whole=whole)}")
    for record in sorted(state_dir(main).glob("*.json")):
        parts.append(f"{record.name}\0{_bytes(record).hex()}")
    return hashlib.sha256("\n".join(parts).encode("utf-8", "surrogateescape")).hexdigest()


def _bytes(path: Path) -> bytes:
    """The bytes of *path*, or why they cannot be read: the listing names what that hides."""
    try:
        return path.read_bytes()
    except OSError as exc:
        return repr(exc).encode()


def _git(root: Path, *args: str) -> str:
    from fr.git import git_answer

    return git_answer(root, *args, errors="surrogateescape").stdout


def _uncommitted(checkout: Path, *, whole: bool) -> str:
    """The digest of every uncommitted file of fr's in *checkout*: all of it when it is a
    placement's own (*whole*), the artifact roots and `.fr/` in a product one."""
    from fr.artifacts import paths
    from fr.config.space import SPACE_DIR

    if not checkout.is_dir():
        return "gone"
    tops = [] if whole else ["--", paths.ARTIFACT_ROOT, paths.OLD_ARTIFACT_ROOT, SPACE_DIR]
    status = _git(
        checkout, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all", *tops
    )
    digest = hashlib.sha256(status.encode("utf-8", "surrogateescape"))
    for entry in status.split("\0"):
        path = checkout / entry[3:] if len(entry) > 3 else None  # noqa: PLR2004
        if path is not None and path.is_file():
            digest.update(_bytes(path))
    return digest.hexdigest()
