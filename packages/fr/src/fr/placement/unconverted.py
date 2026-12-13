"""What a reader of a quiet or stealth branch reads (spec 2026-12-12-fr-branch-layout R20, §E).

The placement branch is in the clean layout, or in the old one that fr wrote before. No reader
knows the old one: for a branch that holds it, `reader_layout` builds the conversion
(`fr.placement.convert.build`), which writes objects and neither a ref, nor a checkout, nor
anything on the remote, and gives a `CleanLayout` over the built commit. It says so in one
line. The line and the refusal of a branch that cannot be converted are the only things a
reader sees of it.

Two commits are read. The FILES are those of the checkout as it stands, when there is one: the
commits of the `fr` worktree not pushed yet, and its files not committed yet, which are made a
commit that no ref names (`_as_it_stands`). What is judged by the branch's HISTORY (where a
merged feature froze, what was recorded after) is read from the PUSHED branch alone, as before.

A conversion is built once for each commit. What was built is kept under `~/.cache/fr/`, the
commits themselves in the repository's object store, and an answer found there is trusted only
while the store holds all of it, its first parent is the commit asked about and no merge it
lacked has arrived since. Nothing keeps the objects from `git gc`: then they are built again.

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

import atexit
import functools
import hashlib
import json
import os
import shutil
import sys
import tempfile
from collections.abc import Iterable
from contextlib import suppress
from pathlib import Path
from typing import Final

from fr.artifacts import paths
from fr.artifacts.bookkeeping import is_full_sha
from fr.artifacts.clean_layout import FEATURES, CleanLayout, clean_over
from fr.artifacts.clean_names import split_id
from fr.artifacts.layout import FEATURE_FILE, id_of_rel
from fr.artifacts.view import ViewUnreachable, _cat, _git, _ls, view_for
from fr.placement import refhistory
from fr.placement.convert import ENGINE, build
from fr.settings import SettingsError

CLEAN: Final = "clean"
OLD: Final = "old"
EMPTY: Final = "empty"
KEPT: Final = 64
"""How many conversions the cache remembers."""
_CLOSED: Final = "closed.yaml"


def form_of(names: Iterable[str]) -> str:
    """Which layout the files *names* (below the placement's root) are in (§E): `CLEAN` when
    any feature has its directory there, else `OLD` when there is a feature, a record or an
    epic where fr kept it before, else `EMPTY`."""
    old = False
    for name in names:
        parts = name.split("/")
        if parts[0] == FEATURES and len(parts) > 2:  # noqa: PLR2004
            if split_id(f"{parts[1]}-x") is None:
                old = True
            elif len(parts) == 4 and parts[3] == FEATURE_FILE:  # noqa: PLR2004
                return CLEAN
        elif parts[0] == paths.LEDGER_DIR or (
            parts[0] == paths.EPIC_ROOT_DIR
            and (parts[1:] == [_CLOSED] or id_of_rel("/".join(parts[1:])) is not None)
        ):
            old = True
    return OLD if old else EMPTY


@functools.lru_cache(maxsize=KEPT)
def _form_at(repo: Path, commit: str, base: str) -> str:
    prefix = f"{base}/" if base else ""
    return form_of(n.removeprefix(prefix) for n in _ls(repo, commit, base))


# --- what was built ---------------------------------------------------------------------------


def _cache_dir() -> Path:
    return Path.home() / ".cache" / "fr" / "converted"


def _cache_file(repo: Path, tip: str, base: str, product: Path, default_branch: str | None) -> Path:
    asked = [ENGINE, str(repo.resolve()), tip, base, str(product.resolve()), default_branch]
    return _cache_dir() / f"{hashlib.sha256(json.dumps(asked).encode()).hexdigest()[:40]}.json"


def _remembered(file: Path, repo: Path, tip: str, product: Path) -> str | None:
    """The commit *file* names, when it is still the whole answer for *tip*."""
    try:
        kept = json.loads(file.read_text(encoding="utf-8"))
        sha, needs = kept["sha"], kept["needs"]
    except OSError, ValueError, LookupError, TypeError:
        return None
    if not is_full_sha(sha) or not isinstance(needs, list) or not all(map(is_full_sha, needs)):
        return None
    try:
        if _git(repo, ["rev-parse", "--verify", "--quiet", f"{sha}^1"]).decode().strip() != tip:
            return None
        # git's own question "is all of it here?": commits, trees and files
        _git(repo, ["rev-list", "--quiet", "--objects", sha, f"^{tip}", "--"])
        arrived = refhistory.commit_times(product, needs)
    except ViewUnreachable:
        return None
    return None if arrived else sha


def _remember(file: Path, sha: str, needs: Iterable[str]) -> None:
    """Keep what was built. A cache that cannot be written costs the next reader a build."""
    with suppress(OSError):
        file.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=file.parent, prefix=".new-")
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump({"sha": sha, "needs": list(needs)}, out)
        os.replace(tmp, file)
        every = sorted(file.parent.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in every[KEPT:]:
            old.unlink(missing_ok=True)


_BUILT: dict[Path, str] = {}
"""What this process built or found, by its cache file's name."""
_SAID: set[str] = set()


def clean_commit(
    repo: Path, tip: str, *, base: str, product: Path, default_branch: str | None
) -> str:
    """The commit that holds in the clean layout what *tip* (a full id) of *repo* holds: *tip*
    itself when it is not in the old one, else its conversion, built when nobody built it."""
    if _form_at(repo, tip, base) != OLD:
        return tip
    if str(repo) not in _SAID:
        _SAID.add(str(repo))
        print(
            "fr: the placement branch is in the old layout; it is read through a conversion "
            "made here and pushed nowhere (`fr placement convert` converts the branch)",
            file=sys.stderr,
        )
    file = _cache_file(repo, tip, base, product, default_branch)
    if file not in _BUILT:
        found = _remembered(file, repo, tip, product)
        if found is None:
            made = build(repo, tip, base=base, product=product, default_branch=default_branch)
            found = made.sha
            _remember(file, found, made.needs)
        _BUILT[file] = found
    return _BUILT[file]


# --- the checkout as it stands ----------------------------------------------------------------


def _as_it_stands(top: Path) -> str:
    """The commit that holds the files of the checkout *top*: its HEAD, or, when they differ
    from it, a commit over HEAD made of them. No ref names it and no index is touched; the
    same files give the same commit. Empty when there is neither a commit nor a file."""
    from fr.placement.convert import IDENTITY

    head = _git(
        top, ["rev-parse", "--verify", "--quiet", "HEAD^{commit}"], missing_ok=True
    ).decode().strip()  # fmt: skip
    if not _git(top, ["status", "--porcelain", "-z", "--untracked-files=all"]):
        return head
    when = _git(top, ["show", "-s", "--format=%ct", head]).decode().strip() if head else "0"
    index = Path(_git(top, ["rev-parse", "--path-format=absolute", "--git-path", "index"])
                 .decode().rstrip("\n"))  # fmt: skip
    with tempfile.TemporaryDirectory(prefix="fr-index-") as tmp:
        own = Path(tmp) / "index"
        if index.is_file():
            shutil.copy2(index, own)
        env = {"GIT_INDEX_FILE": str(own)}
        _git(top, ["add", "--all", "--", "."], env=env)
        tree = _git(top, ["write-tree"], env=env).decode().strip()
    name, _, mail = IDENTITY.partition(" <")
    who = {
        f"GIT_{role}_{what}": value
        for role in ("AUTHOR", "COMMITTER")
        for what, value in (("NAME", name), ("EMAIL", mail.rstrip(">")), ("DATE", f"@{when} +0000"))
    }
    made = _git(
        top,
        ["commit-tree", "--no-gpg-sign", *(["-p", head] if head else []),
         "-m", "files not committed", tree],
        env=who,
    )  # fmt: skip
    return made.decode().strip()


# --- the layout ---------------------------------------------------------------------------------

_LAYOUTS: dict[tuple[str, ...], Path] = {}
"""(repository, commit, directory, pushed commit) -> the copy made of it in this process."""

_READ: dict[tuple[Path, Path, str | None], CleanLayout] = {}
"""(a copy, the product checkout, its branch) -> the layout over it. A copy never changes, so
neither do the features read from it."""


def clear() -> None:
    """Forget what this process read (tests)."""
    _READ.clear()
    _BUILT.clear()
    _SAID.clear()
    _LAYOUTS.clear()


def _copy(repo: Path, commit: str, base: str, pushed: str) -> Path:
    """The files of the placement's root at *commit*, in a directory of this process, whose
    history is that of *pushed* (`paths.snapshot_source`)."""
    key = (str(repo), commit, base, pushed)
    if key in _LAYOUTS and _LAYOUTS[key].is_dir():
        return _LAYOUTS[key]
    names = _ls(repo, commit, base)
    texts = _cat(repo, commit, names)
    absent = next((n for n in names if n not in texts), None)
    if absent is not None:
        raise ViewUnreachable(f"{absent} at {commit[:12]} cannot be read in {repo}")
    tmp = Path(tempfile.mkdtemp(prefix="fr-artifacts-")).resolve()
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    prefix = f"{base}/" if base else ""
    for name, text in texts.items():
        target = tmp / name.removeprefix(prefix)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8", "surrogateescape"))
    paths.register_source(paths.SnapshotSource(tmp, repo, pushed, base, commit))
    _LAYOUTS[key] = tmp
    return tmp


def _of_directory(layout: CleanLayout, name: str) -> str | None:
    """The feature made of the old directory *name*, when that directory did not say whose it
    was: then its name did, and the branch of that name read it as its own."""
    made = [
        fid for fid, e in layout.index.entries.items()
        if e.file is not None and e.file.branch is None and e.file.formerly is not None
        and name in e.file.formerly.features
    ]  # fmt: skip
    if len(made) > 1:
        raise SettingsError(
            f"the old directory {name!r} names no branch, and {', '.join(sorted(made))} were all "
            "made of it, so which of them is this checkout's cannot be told"
        )
    return made[0] if made else None


def reader_layout(product: Path, placement: str) -> CleanLayout:
    """The layout a reader of the checkout *product* asks, under quiet or stealth. Nothing is
    created but objects, a cache file and a temporary copy. A branch that cannot be converted
    is a `SettingsError` that names the file, never an empty layout."""
    from fr.placement.merged import default_ref, pushed_ref
    from fr.placement.quiet import branch_of

    product = Path(product)
    ref, _ = default_ref(product)
    default_branch = ref.removeprefix("refs/remotes/").split("/", 1)[-1] if ref else None
    space = paths.live_space(product)
    if space is None:
        view = view_for(product)
        repo, at, base = view.repo, view.ref or "", view.prefix.rpartition("/")[0]
        pushed = files = view.tip()
    else:
        repo = Path(_git(space.root, ["rev-parse", "--show-toplevel"]).decode().rstrip("\n"))
        base = space.root.resolve().relative_to(repo.resolve()).as_posix()
        base = "" if base == "." else base
        found = pushed_ref(space.root, placement)
        at = found[1] if found is not None else ""
        pushed = _git(
            repo,
            ["rev-parse", "--verify", "--quiet", "--end-of-options", f"{at}^{{commit}}"],
            missing_ok=True,
        ).decode().strip() if at else ""  # fmt: skip
        files = _as_it_stands(repo)

    def converted(commit: str) -> str:
        return clean_commit(repo, commit, base=base, product=product, default_branch=default_branch)

    here = converted(files) if files else ""
    history = converted(pushed) if pushed else at
    branch = branch_of(product) if space is not None else None
    if branch is not None and paths.unsafe_branch(branch) is not None:
        branch = None
    if space is not None and here == files and history == pushed:
        return _layout(space.root, placement, product, branch, converted=False)
    top = _copy(repo, here, base, history)
    key = (top, product, branch)
    if key not in _READ:
        _READ[key] = _layout(top, placement, product, branch, converted=here != files)
    return _READ[key]


def _layout(
    top: Path, placement: str, product: Path, branch: str | None, *, converted: bool
) -> CleanLayout:
    """The layout over *top* for a checkout of *branch*, whose feature is its own."""
    layout = clean_over(top, placement, product=product)
    if branch is None:
        return layout
    own = layout.feature_of_branch(branch)
    if own is None and converted:
        own = _of_directory(layout, paths.feature_id(branch))
    return clean_over(top, placement, own or layout.feature_for_branch(branch), product=product)


__all__ = ["CLEAN", "EMPTY", "OLD", "clean_commit", "clear", "form_of", "reader_layout"]
