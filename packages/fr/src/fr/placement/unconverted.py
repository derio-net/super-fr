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
The two are compared by name, so the pushed one is converted first and the other is given the
names it made. A branch that holds both layouts is refused, whoever put the second one there;
work of the old layout that only the checkout holds, once the branch is clean, is named.

A conversion is built once for each commit. What was built is kept under `~/.cache/fr/`, the
commits themselves in the repository's object store, and an answer found there is trusted only
while the store holds all of it, its first parent is the commit asked about and no merge it
lacked has arrived since. Nothing keeps the objects from `git gc`: then they are built again.

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

import atexit
import copy
import functools
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Callable, Iterable
from contextlib import suppress
from contextvars import ContextVar
from pathlib import Path
from typing import Final

from fr.artifacts import paths
from fr.artifacts.bookkeeping import is_full_sha
from fr.artifacts.clean_layout import FEATURES, CleanLayout, _names_in, clean_over
from fr.artifacts.feature_kind import parse_feature
from fr.artifacts.layout import FEATURE_FILE
from fr.artifacts.view import ViewUnreachable, _cat, _git, _ls, links_at, view_for
from fr.placement import refhistory
from fr.placement.convert import ENGINE, IDENTITY, _unusable, build
from fr.placement.forms import (
    BOTH,
    CLEAN,
    EMPTY,
    OLD,
    Forms,
    clean_place,
    few,
    forms_of,
    mixed,
    old_place,
)
from fr.placement.join import covered
from fr.placement.pins import Pin, pins_of
from fr.settings import SettingsError

KEPT: Final = 64
"""How many conversions the cache remembers."""
_TRIES: Final = 5
"""How often the files of a checkout are read again when they change meanwhile."""


@functools.lru_cache(maxsize=KEPT)
def _forms_at(repo: Path, commit: str, base: str) -> Forms:
    return forms_of(_names(repo, commit, base))


def forms_at(repo: Path, commit: str, base: str = "") -> Forms:
    """Which layout the placement's root (*base*) is in at *commit*, a full id."""
    return _forms_at(Path(repo), commit, base)


def commit_of(repo: Path, rev: str) -> str:
    """The full id of the commit *rev* names in *repo*; empty when it names none here."""
    quick = _ref_file(Path(repo), rev)
    if quick is not None:
        return quick
    asked = ["rev-parse", "--verify", "--quiet", "--end-of-options", f"{rev}^{{commit}}"]
    return _git(Path(repo), asked, missing_ok=True).decode().strip()


def _ref_file(checkout: Path, rev: str) -> str | None:
    """The commit that HEAD, or a ref named in full, is at, from the files git keeps it in: a
    command asks this of its placement's checkout for every place it looks up. None where those
    do not say, and git is asked."""
    from fr.placement import quiet

    common = paths._common_dir(checkout)
    if common is None:
        return None
    if rev == "HEAD":
        branch = quiet.head_branch(checkout)
        rev = f"refs/heads/{branch}" if branch is not None else ""
    found = quiet._ref_sha(common, rev) if rev.startswith("refs/") else None
    return found if found is not None and is_full_sha(found) else None


def _names(repo: Path, commit: str, base: str) -> list[str]:
    prefix = f"{base}/" if base else ""
    return [n.removeprefix(prefix) for n in _ls(repo, commit, base)]


def _say(key: str, text: str) -> None:
    """*text* on stderr, once in this process for *key*."""
    if key not in _SAID:
        _SAID.add(key)
        print(f"fr: {text}", file=sys.stderr)


# --- what was built ---------------------------------------------------------------------------


def _cache_dir() -> Path:
    return Path.home() / ".cache" / "fr" / "converted"


def _cache_file(
    repo: Path, tip: str, base: str, product: Path, default_branch: str | None, like: str
) -> Path:
    asked = [ENGINE, str(repo.resolve()), tip, base, str(product.resolve()), default_branch, like]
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
    repo: Path, tip: str, *, base: str, product: Path, default_branch: str | None, like: str = ""
) -> str:
    """The commit that holds in the clean layout what *tip* (a full id) of *repo* holds: *tip*
    itself when it is not in the old one, else its conversion, built when nobody built it. One
    that holds both is refused. *like* is the conversion of nearly the same tree, whose names
    this one is given (`fr.placement.pins`)."""
    forms = _forms_at(repo, tip, base)
    if forms.form == BOTH:
        raise SettingsError(
            f"{mixed(forms, f'the placement branch at {tip[:12]}')}. `fr placement convert --yes` "
            "folds the old part in"
        )
    if forms.form != OLD:
        return tip
    _say(
        str(repo),
        "the placement branch is in the old layout; it is read through a conversion "
        "made here and pushed nowhere (`fr placement convert` converts the branch)",
    )
    file = _cache_file(repo, tip, base, product, default_branch, like)
    if file not in _BUILT:
        found = _remembered(file, repo, tip, product)
        if found is None:
            made = build(
                repo, tip, base=base, product=product, default_branch=default_branch,
                pins=_pins(repo, like, base) if like else (),
            )  # fmt: skip
            found = made.sha
            _remember(file, found, made.needs)
        _BUILT[file] = found
    return _BUILT[file]


def _pins(repo: Path, commit: str, base: str) -> tuple[Pin, ...]:
    """The features of the conversion *commit*, for the next one to name alike."""
    prefix = f"{base}/" if base else ""
    files = {n: rel.split("/") for n in _ls(repo, commit, f"{prefix}{FEATURES}")
             if (rel := n.removeprefix(prefix)).count("/") == 3  # noqa: PLR2004
             and rel.endswith(f"/{FEATURE_FILE}")}  # fmt: skip
    return pins_of({
        f"{parts[1]}-{parts[2]}": parse_feature(text, name)
        for name, text in _cat(repo, commit, sorted(files)).items() for parts in (files[name],)
    })  # fmt: skip


# --- the checkout as it stands ----------------------------------------------------------------


_UNFINISHED: Final = re.compile(r"\..+\.fr-tmp", re.DOTALL)
"""What `fr.artifacts.atomic` calls a file it has not finished."""


def _ignored(rel: str, form: str) -> bool | None:
    """Whether the file *rel* (below the placement's root), which nobody added, is left out of
    a read of a checkout in the layout *form*: True, and it is said; None, and it is not (fr
    itself is writing it); False for one that has a place."""
    if _UNFINISHED.fullmatch(rel.rpartition("/")[2]):
        return None
    if form == CLEAN:
        return False  # its readers pass over what is no artifact
    if _unusable(rel, "100644") is not None:
        return True
    return not (covered(rel) or (form != OLD and clean_place(rel) is not None))


def _as_it_stands(top: Path, base: str = "") -> str:
    """The commit that holds the files of the checkout *top*: its HEAD, or, when they differ
    from it, a commit over HEAD made of them. No ref names it and no index is touched; the
    same files give the same commit. Empty when there is neither a commit nor a file.

    Many sessions write in one checkout. A file that nobody added and that has no place in the
    layout is left out, and said, so that what one leaves there stops no other's read; a
    committed one is not left out, and the conversion refuses it by name."""
    head = _git(
        top, ["rev-parse", "--verify", "--quiet", "HEAD^{commit}"], missing_ok=True
    ).decode().strip()  # fmt: skip
    if not _git(top, ["status", "--porcelain", "-z", "--untracked-files=all"]):
        return head
    form = _forms_at(top, head, base).form if head else EMPTY
    index = Path(_git(top, ["rev-parse", "--path-format=absolute", "--git-path", "index"])
                 .decode().rstrip("\n"))  # fmt: skip
    prefix = f"{base}/" if base else ""
    for left in reversed(range(_TRIES)):
        changed = _git(top, ["diff-files", "--name-only", "-z"]).split(b"\0")
        new: list[bytes] = []
        out: list[str] = []
        for raw in _git(top, ["ls-files", "--others", "--exclude-standard", "-z"]).split(b"\0"):
            name = raw.decode("utf-8", "surrogateescape")
            ours = name.startswith(prefix)  # beside it, a tracking branch holds others' files
            ignored = _ignored(name.removeprefix(prefix), form) if raw and ours else False
            if name.endswith("/") or (raw and (top / name).is_symlink()):
                ignored = True if ignored is False else ignored  # a repository in it, or a link
            if ignored is False:
                new.append(raw)
            elif ignored:
                out.append(name)
        with tempfile.TemporaryDirectory(prefix="fr-index-") as tmp:
            own = Path(tmp) / "index"
            if index.is_file():
                shutil.copy2(index, own)
            env = {"GIT_INDEX_FILE": str(own)}
            asked = b"".join(raw + b"\0" for raw in dict.fromkeys([*changed, *new]) if raw)
            try:  # one that is gone by now is taken out
                _git(top, ["update-index", "--add", "--remove", "-z", "--stdin"], asked, env=env)
                tree = _git(top, ["write-tree"], env=env).decode().strip()
                break
            except ViewUnreachable:
                if not left:  # it is no file that went while it was read
                    raise
    if out:
        _say(
            f"{top}: {out}",
            f"left out of this read, for no rule says where they belong in {top}: {few(out)}",
        )
    if head and tree == _git(top, ["rev-parse", f"{head}^{{tree}}"]).decode().strip():
        return head
    when = _git(top, ["show", "-s", "--format=%ct", head]).decode().strip() if head else "0"
    return _commit_of(top, tree, head, when, "files not committed")


def _commit_of(repo: Path, tree: str, parent: str, when: str, message: str) -> str:
    """A commit of *tree* that no ref names, by fr itself and dated *when*."""
    name, _, mail = IDENTITY.partition(" <")
    who = {
        f"GIT_{role}_{what}": value
        for role in ("AUTHOR", "COMMITTER")
        for what, value in (("NAME", name), ("EMAIL", mail.rstrip(">")), ("DATE", f"@{when} +0000"))
    }
    parents = ["-p", parent] if parent else []
    made = _git(
        repo, ["commit-tree", "--no-gpg-sign", *parents, "-m", message, tree], env=who
    )  # fmt: skip
    return made.decode().strip()


def _clean_part(repo: Path, base: str, files: str, pushed: str) -> str:
    """The commit a reader takes the files from when the PUSHED branch is clean and the
    checkout's files, *files*, hold some of the old layout (R21): those of them that are clean,
    or the pushed ones when none is (the checkout is behind the conversion). What was done here
    in the old layout and not pushed is not read, and is named."""
    forms = _forms_at(repo, files, base)
    if not forms.old:
        return files
    since = _git(repo, ["merge-base", files, pushed], missing_ok=True).decode().strip()
    prefix = f"{base}/" if base else ""
    listed = (
        _git(repo, ["diff-tree", "-r", "-z", "--no-renames", "--name-only", since, files])
        if since else _git(repo, ["ls-tree", "-r", "-z", "--name-only", files])
    ).decode("utf-8", "surrogateescape")  # fmt: skip
    new = {n for n in listed.split("\0") if n.startswith(prefix) and old_place(n[len(prefix) :])}
    if new:
        _say(
            f"{files} old",
            "the placement branch is in the clean layout, and this checkout holds work in the "
            f"old one that is not pushed, which is not read: {few(new)}",
        )
    if not forms.clean:
        return pushed
    old = [n for n in _ls(repo, files, base) if old_place(n.removeprefix(prefix))]
    with tempfile.TemporaryDirectory(prefix="fr-index-") as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        _git(repo, ["read-tree", files], env=env)
        gone = "".join(f"{n}\0" for n in old).encode("utf-8", "surrogateescape")
        _git(repo, ["update-index", "--force-remove", "-z", "--stdin"], gone, env=env)
        tree = _git(repo, ["write-tree"], env=env).decode().strip()
    when = _git(repo, ["show", "-s", "--format=%ct", files]).decode().strip()
    return _commit_of(repo, tree, files, when, "the clean files")


# --- the layout ---------------------------------------------------------------------------------

_LAYOUTS: dict[tuple[str, ...], Path] = {}
"""What a copy was made of -> the copy, in this process."""

Heads = tuple[tuple[str, str | None], ...]
_READ: dict[tuple[Path, Path, Heads], CleanLayout] = {}
"""(a copy, the product checkout, its ordered branch/fork pairs) -> the layout over it. A copy
never changes, so neither do the features read from it."""


def product_of(path: Path) -> tuple[Path, Path] | None:
    """The copy *path* is in and the product checkout that reads it; None for a path in no copy
    of this process, and for a copy that two checkouts read, which names neither."""
    path = Path(path).resolve()
    found = {(top, root) for top, root, *_ in _READ if path.is_relative_to(top.resolve())}
    return found.pop() if len(found) == 1 else None


def clear() -> None:
    """Forget what this process read (tests)."""
    _READ.clear()
    _BUILT.clear()
    _SAID.clear()
    _LAYOUTS.clear()
    from fr.placement import published_epics

    published_epics.clear()


_COPIES: set[Path] = set()
"""Every copy this process made that is still there: what is removed at its exit."""
MADE: ContextVar[list[Path] | None] = ContextVar("fr_copies_made", default=None)
"""Where a reader that removes its copies itself (`fr.run.ticket_source.leaving_no_copy`)
collects those made for it."""


@atexit.register
def _remove_copies() -> None:
    for top in _COPIES:
        shutil.rmtree(top, ignore_errors=True)


def forget_copy(top: Path) -> None:
    """Remove the copy at *top* and what this module remembers of it."""
    shutil.rmtree(top, ignore_errors=True)
    _COPIES.discard(top)
    for key in [k for k, made in _LAYOUTS.items() if made == top]:
        del _LAYOUTS[key]
    for read in [k for k in _READ if k[0] == top]:
        del _READ[read]


def _copy(repo: Path, commit: str, base: str, pushed: str) -> Path:
    """The files of the placement's root at *commit*, in a directory of this process, whose
    history is that of *pushed* (`paths.snapshot_source`). A link is a link here too, one
    that leads nowhere: so it is refused and named as in a checkout, never read as an artifact
    nor as "there is none" (gh#2027)."""

    def fill(tmp: Path) -> None:
        if base and base in links_at(repo, commit, base):
            raise ViewUnreachable(
                f"{base} at {commit[:12]} in {repo} is a link: nothing is read there"
            )
        lay_files(tmp, repo, commit, base, f"{base}/" if base else "")
        paths.register_source(paths.SnapshotSource(tmp, repo, pushed, base, commit))

    return kept_copy((str(repo), commit, base, pushed), fill)


def kept_copy(key: tuple[str, ...], fill: Callable[[Path], None]) -> Path:
    """The directory of this process that *fill* filled for *key*, made at the first question
    and removed at the exit (or by whoever collects them, `MADE`). An `OSError` of *fill* is
    taken for one of that directory: `ViewUnreachable` naming the temporary directory."""
    if key in _LAYOUTS and _LAYOUTS[key].is_dir():
        return _LAYOUTS[key]
    tmp: Path | None = None
    try:
        tmp = Path(tempfile.mkdtemp(prefix="fr-artifacts-")).resolve()
        _COPIES.add(tmp)
        fill(tmp)
    except BaseException as e:
        if tmp is not None:
            forget_copy(tmp)
        if isinstance(e, OSError):
            why = str(e).replace(str(tmp), "<a temporary copy>")
            raise ViewUnreachable(
                f"cannot make a copy in the temporary directory ({why}): free space there, or set "
                "TMPDIR to a directory that can be written"
            ) from e
        raise
    if (made := MADE.get()) is not None:
        made.append(tmp)
    _LAYOUTS[key] = tmp
    return tmp


def lay_files(
    tmp: Path,
    repo: Path,
    commit: str,
    below: str,
    prefix: str,
    *,
    keep: Callable[[str], bool] = lambda _name: True,
) -> None:
    """Write below *tmp* every file at *commit* below the directory *below* that *keep* takes,
    named without *prefix*; a link as a link that leads nowhere."""
    links = {n for n in links_at(repo, commit, below) if keep(n)}
    names = [n for n in _ls(repo, commit, below) if n not in links and keep(n)]
    texts = _cat(repo, commit, names)
    absent = next((n for n in names if n not in texts), None)
    if absent is not None:
        raise ViewUnreachable(f"{absent!r} at {commit[:12]} cannot be read in {repo}")
    for name, text in texts.items():
        target = tmp / name.removeprefix(prefix)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8", "surrogateescape"))
    for name in links:
        target = tmp / name.removeprefix(prefix)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to("a-link-fr-does-not-follow")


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


def _is_clean(root: Path, placement: str) -> bool:
    """Whether the checkout at *root* and the branch as it was pushed hold nothing of the old
    layout, so a reader reads the files where they are."""
    from fr.placement.own import pushed_name

    checkout, base = (root, "") if placement == paths.QUIET else (root.parent, root.name)
    tips = [commit_of(checkout, tip) for tip in ("HEAD", pushed_name(placement, checkout))]
    if any(tip and forms_at(checkout, tip, base).form not in (CLEAN, EMPTY) for tip in tips):
        return False
    old = [n for n in _names_in(root / paths.FEATURES_DIR) if old_place(f"features/{n}/x")]
    epics = {"closed.yaml", "docs"} & set(_names_in(root / paths.EPIC_ROOT_DIR))
    return not (old or epics or _names_in(root / paths.LEDGER_DIR))


def reader_layout(product: Path, placement: str, root: Path | None = None) -> CleanLayout:
    """The layout over the space *product* was moved to (`paths.moved_space`), whatever a CI
    event, the checkout's HEAD or an earlier answer says; else `_reader_layout`, asked once in
    a `paths.one_reader_layout`."""
    if root is None and (moved := paths.moved_of(product)) is not None:
        return clean_over(moved.space.usable().root, placement, product=Path(product))
    held = paths.held_reader_layouts()
    if held is None:
        return _reader_layout(product, placement, root)
    key = (Path(product), placement, root)
    if key not in held:
        held[key] = _reader_layout(product, placement, root)
    found: CleanLayout = held[key]
    return found


def _reader_layout(product: Path, placement: str, root: Path | None) -> CleanLayout:
    """The layout a reader of the checkout *product* asks, under quiet or stealth; *root*: the
    placement's root, for a checkout that is no workspace of it (then no feature is its own).
    Nothing is created but objects, a cache file and a temporary copy. A branch that cannot be
    converted is a `SettingsError` that names the file, never an empty layout."""
    from fr.placement.merged import _rel, default_ref, pushed_ref

    product = Path(product)
    ref, _ = default_ref(product)
    event = _ci_heads(product, ref) if root is None else None
    # Actions can leave an attached checkout and a local placement worktree.
    # Neither the slot's branch name nor unpushed artifacts describe the push.
    space = None
    if root is not None:
        space = paths.ArtifactSpace(placement, root, None)
    elif event is None:
        space = paths.live_space(product)
    # Where the epics are read from does not depend on what else the checkout holds: one name
    # of the old layout there sends the rest through a conversion.
    epics = _epics_beside(product, placement, space.root) if space and root is None else None
    if space is not None and space.refused is None and _is_clean(space.root, placement):
        layout = clean_over(space.root, placement, space.feature, product=product)
        layout.epics_top = epics
        return layout
    default_branch = ref.removeprefix("refs/remotes/").split("/", 1)[-1] if ref else None
    if space is None:
        view = view_for(product)
        repo, at, base = view.repo, view.ref or "", view.prefix
        pushed = files = disk = view.tip()
    else:
        repo = Path(_git(space.root, ["rev-parse", "--show-toplevel"]).decode().rstrip("\n"))
        base = _rel(space.root, repo)
        base = "" if base == "." else base
        found = pushed_ref(space.root, placement)
        at = found[1] if found is not None else ""
        pushed = _git(
            repo,
            ["rev-parse", "--verify", "--quiet", "--end-of-options", f"{at}^{{commit}}"],
            missing_ok=True,
        ).decode().strip() if at else ""  # fmt: skip
        files = disk = _as_it_stands(repo, base)
        if files and pushed and _forms_at(repo, pushed, base).form == CLEAN:
            files = _clean_part(repo, base, files, pushed)

    def converted(commit: str, like: str = "") -> str:
        return clean_commit(
            repo, commit, base=base, product=product, default_branch=default_branch, like=like
        )

    history = converted(pushed) if pushed else at
    # named as the pushed ones are, for the two are compared by name
    like = history if pushed and pushed not in (history, files) else ""
    here = converted(files, like) if files else ""
    branch = _branch_for(product) if space is not None and root is None else None
    heads = ((branch, None),) if branch else event or ()
    if space is not None and here == files == disk and history == pushed:
        layout = _layout(space.root, placement, product, branch, converted=False)
        layout.epics_top = epics
        return layout
    top = _copy(repo, here, base, history)
    key = (top, product, heads)
    if key not in _READ:
        if space is not None:
            layout = _layout(top, placement, product, branch, converted=here != files)
        else:
            # Resolve each identity independently, without minting a feature for a
            # branch with no artifacts. Keep split parts of one claim together.
            layout = clean_over(top, placement, product=product)
            groups = []
            for name, fork in heads:
                own = _layout(top, placement, product, name, converted=here != files,
                              fork=fork, mint=False)  # fmt: skip
                if own.own is not None:
                    groups.append(own.own_parts)
            if groups:
                layout.own_id = groups[0][0]
                layout.candidates = tuple(groups)
        _READ[key] = layout
    if epics is None:
        return _READ[key]
    read = copy.copy(_READ[key])  # the epics move on without the copy it is of
    read.epics_top = epics
    return read


def _epics_beside(product: Path, placement: str, root: Path) -> Path | None:
    """Where a reader of *product* finds the epics when the shared checkout, whose root is
    *root*, does not hold the version last fetched (`fr.placement.published_epics`). None too
    while the published branch is not in the clean layout, whose epics it is that are laid."""
    from fr.placement import published_epics

    if placement == paths.QUIET:
        checkout, base, ref = root, "", paths.MEMORY_REF
    else:
        from fr.placement.stealth import _remote_ref, marker_tracking

        # the marker's branch, not HEAD's: somebody's rebase there may be unfinished
        found = marker_tracking(product)
        if found is None:
            return None
        checkout, base, ref = root.parent, root.name, _remote_ref(found[0])
    published = commit_of(checkout, ref)
    if not published or forms_at(checkout, published, base).form not in (CLEAN, EMPTY):
        return None
    return published_epics.beside(checkout, base, ref)


def _ci_heads(product: Path, default: str | None) -> Heads | None:
    from fr.git import CiHeadUnknownError
    from fr.queue_slot import ci_heads

    try:
        return ci_heads(product, default)
    except CiHeadUnknownError as e:
        raise SettingsError(f"cannot identify this pull request or queue slot in CI: {e}") from e


def _branch_for(product: Path) -> str | None:
    """The branch whose feature the checkout *product* writes: the one it acts for (R13 of spec
    2026-12-01-gate-blockers-shared), else its own."""
    from fr.isolation.marker import marker_at
    from fr.placement.quiet import branch_of

    acted = (marker_at(product) or {}).get("acts_for")
    return acted if isinstance(acted, str) else branch_of(product)


def _layout(
    top: Path,
    placement: str,
    product: Path,
    branch: str | None,
    *,
    converted: bool,
    fork: str | None = None,
    mint: bool = True,
) -> CleanLayout:
    """The layout over *top* for a checkout of *branch* (of *fork*'s owner, for a fork's pull
    request), whose feature is its own. Without *mint*, a branch that names no feature yet
    leaves the layout with none of its own, rather than the id a new one would take."""
    layout = clean_over(top, placement, product=product)
    if branch is None or paths.unsafe_branch(branch) is not None:
        return layout
    own = layout.feature_of_branch(branch, fork=fork)
    if own is None and converted and fork is None:
        own = _of_directory(layout, paths.feature_id(branch))
    if own is None and not mint:
        return layout
    own = own or layout.feature_for_branch(branch, fork=fork)
    return clean_over(top, placement, own, product=product)


__all__ = [
    "clean_commit", "clear", "commit_of", "forms_at", "reader_layout",
]  # fmt: skip
