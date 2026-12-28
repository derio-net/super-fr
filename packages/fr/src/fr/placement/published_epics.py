"""The epics as published, beside a checkout of the placement branch that several sessions
share (spec 2026-12-batch-epic-write-isolation R5, R8).

An epic write lands on the remote without moving the shared checkout while that holds another
session's unpublished commits, so the checkout's own `epics/` can be behind what this clone
fetched. `beside` then lays the published epics in a temporary directory for a reader. An epic
that has an unpublished change of its own here (`unpublished`) is read as it is here: that is
the one whose next write is refused.

Nothing here moves a ref, a file or an index of the checkout."""

from __future__ import annotations

import errno
import functools
import hashlib
import json
import os
import shutil
from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.layout import tree_of
from fr.artifacts.view import ViewUnreachable, _git
from fr.git import NO_ORDER_FILE
from fr.placement import unconverted

Stamp = tuple[tuple[str, int, int, int, int], ...]

_SEEN: dict[tuple[str, ...], tuple[object, dict[str, str]]] = {}
"""(checkout, epics directory, its commits) -> what its files were when git was asked, and the
answer: a command asks for its layout at every place it looks up."""


def unpublished(checkout: Path, top: str, tracking: str, slug: str | None = None) -> dict[str, str]:
    """Each epic with a change in *checkout* that the ref *tracking* does not hold, and what it
    is, in words: a file that is not committed, or a commit. *top* is the epics' directory in
    the tree. With *slug*, that epic alone. The branch is asked as well as HEAD: while a rebase
    is under way HEAD holds only some of its commits."""
    below = f"{top}/{slug}" if slug is not None else top
    prefix = top.rpartition("/")[0]
    literal = ["--literal-pathspecs", "-c", "core.quotePath=false", *NO_ORDER_FILE]
    found: dict[str, str] = {}

    def note(name: str, what: str) -> None:
        rel = name.removeprefix(f"{top}/")
        found.setdefault(rel.split("/")[0], what)

    dirty = ["status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--", below]
    for raw in _git(checkout, [*literal, *dirty]).split(b"\0"):
        if raw:
            name = raw[3:].decode("utf-8", "surrogateescape")
            shown = raw[3:].decode("utf-8", "backslashreplace")  # a surrogate cannot be printed
            note(name, f"{shown.removeprefix(f'{prefix}/')} is uncommitted")
    branch = f"refs/heads/{tracking.removeprefix('refs/remotes/origin/')}"
    tips = ["HEAD", *([branch] if unconverted.commit_of(checkout, branch) else [])]
    log = ["log", "-z", "--format=commit:%h", "--name-only", "--no-renames", "--no-show-signature",
           *tips]  # fmt: skip
    commit = ""
    for raw in _git(checkout, [*literal, *log, "--not", tracking, "--", below]).split(b"\0"):
        name = raw.decode("utf-8", "surrogateescape").lstrip("\n")
        if name.startswith("commit:"):
            commit = name.removeprefix("commit:")
        elif name:
            note(name, f"commit {commit} is not on the remote")
    return found


@functools.lru_cache(maxsize=64)
def _same_epics(checkout: Path, top: str, here: str, published: str) -> bool:
    """Whether the commits *here* and *published* hold the same epics."""
    trees = [
        _git(checkout, ["rev-parse", "--verify", "--quiet", f"{c}:{top}"], missing_ok=True)
        for c in (here, published)
    ]
    return trees[0] == trees[1]


def _stamp(top: Path) -> Stamp:
    """What the files below *top* are, without git; no link is followed."""
    if top.is_symlink():
        return (("", 0, 0, 0, os.lstat(top).st_ino),)
    out = []
    for here, dirs, files in os.walk(top):
        for name in (*dirs, *files):
            path = Path(here) / name
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue
            rel = path.relative_to(top).as_posix()
            out.append((rel, info.st_mtime_ns, info.st_ctime_ns, info.st_size, info.st_ino))
    return tuple(sorted(out))


def _index_stamp(checkout: Path) -> object:
    """Whether something may have been staged since: a staged change can be one the file no
    longer shows."""
    from fr.placement.quiet import _git_dir

    git_dir = _git_dir(checkout)
    try:
        info = (git_dir / "index").stat() if git_dir is not None else None
    except OSError:
        info = None
    return None if info is None else (info.st_mtime_ns, info.st_size, info.st_ino)


def beside(checkout: Path, base: str, tracking: str) -> Path | None:
    """A directory that holds `epics/<slug>/...` as a reader sees it, or None when *checkout*'s
    own does already: it is at the ref *tracking*, or holds the same epics. *base* is the
    placement's root in the tree. When HEAD is the fetched commit no git process is started."""
    here = unconverted.commit_of(checkout, "HEAD")
    published = unconverted.commit_of(checkout, tracking)
    if not here or not published or here == published:
        return None
    top = tree_of(paths.QUIET, base).epics  # the clean layout's, under stealth too
    if _same_epics(checkout, top, here, published):
        return None
    files = _stamp(checkout / top)
    asked = (str(checkout), top, here, published)
    state = files, _index_stamp(checkout)
    if asked not in _SEEN or _SEEN[asked][0] != state:
        _SEEN[asked] = state, unpublished(checkout, top, tracking)
    own = sorted(_SEEN[asked][1])
    kept = [stamp for stamp in files if stamp[0].split("/")[0] in own]
    digest = hashlib.sha256(json.dumps([own, kept]).encode()).hexdigest()
    return unconverted.kept_copy(
        (*asked, digest), lambda tmp: _lay(tmp, checkout, base, top, published, own)
    )


def _lay(tmp: Path, checkout: Path, base: str, top: str, published: str, own: list[str]) -> None:
    prefix = f"{base}/" if base else ""
    mine = {f"{top}/{slug}" for slug in own}

    def theirs(name: str) -> bool:
        return "/".join(name.split("/")[: top.count("/") + 2]) not in mine

    unconverted.lay_files(tmp, checkout, published, top, prefix, keep=theirs)
    for slug in own:  # as it is here, a link still a link; gone when it was taken out here
        name = f"{top}/{slug}"
        _copy_here(checkout / name, tmp / name.removeprefix(prefix), slug)


def _copy_here(src: Path, dst: Path, slug: str) -> None:
    """Copy the epic *slug* as it is in the shared checkout. Another session may take a file
    away meanwhile: then once more. `ViewUnreachable` naming the file that cannot be read, and
    nothing to do to it: it may be all there is of a change. A copy that cannot be written is the
    `OSError` that `unconverted.kept_copy` tells of the temporary directory."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    for left in (1, 0):
        try:
            if src.is_dir() and not src.is_symlink():
                shutil.copytree(src, dst, symlinks=True)
            elif src.is_symlink() or src.exists():
                shutil.copy2(src, dst, follow_symlinks=False)
            return
        except OSError as e:
            # copytree goes on after a failure, and gives (file, copy, why) for each
            each = e.args[0] if isinstance(e, shutil.Error) else [(e.filename or src, "", e)]
            stuck = [(Path(f), why) for f, _, why in each if os.path.lexists(f)]
            if left and not stuck:
                shutil.rmtree(dst, ignore_errors=True)
                continue
            path, why = stuck[0] if stuck else (src, e)
            if any(f"[Errno {number}]" in str(why) for number in _NO_ROOM):
                raise OSError(str(why)) from e
            raise ViewUnreachable(
                f"epic {slug} has an unpublished change here, and {path} cannot be read ({why})"
            ) from e


_NO_ROOM = (errno.ENOSPC, errno.EDQUOT, errno.EROFS)
"""What only a write fails with. `shutil` gives an error as its text."""


def clear() -> None:
    """Forget what this process read (tests)."""
    _SEEN.clear()
    _same_epics.cache_clear()
