"""What the clean layout holds, read once: every feature of a placement, from its working tree
or from a commit of its branch (spec 2026-12-12-fr-branch-layout R9, R10, section A).

An `Index` lists each feature (its id, month, name, parsed `feature.yaml` and whether it
merged), the entries of the features directory that are links out of it, and the old ids and
paths that `formerly` keeps. It is a snapshot: a layout takes a new one after a write.

`read_disk` reads a checkout, and after the first time only the features whose files changed.
`read_git` (the pushed branch) reads a commit in two git processes however many features there
are, and keeps the answer per (repository, commit, directory): a commit never changes, so a tip
that moved is a miss, never an old answer.

`feature.yaml` is input from whoever can push to the placement branch: a file that does not
parse is a problem named with its path and field (never a crash, never trusted), a link where
a file belongs is a problem, and a name that is no feature's is listed as stray.

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

import functools
import os
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Final

from fr.artifacts import paths
from fr.artifacts.clean_names import RUN_SEPARATOR, split_id
from fr.artifacts.feature_kind import (
    MAX_REPO_TEXT,
    MAX_TEXT,
    FeatureFile,
    FeatureFileError,
    RepoFormerly,
    claimed_by,
    parse_repo_formerly,
    problems_of,
)
from fr.artifacts.layout import FEATURE_FILE, id_of_rel

if TYPE_CHECKING:  # fr.settings imports this module through fr.artifacts.structure
    from fr.settings import SettingsError

AFTER: Final = "after-merge"
"""What is recorded for a feature after its merge goes below this, inside its directory."""
LATE: Final = "late"
"""Below `AFTER`: the later version of a file that changed after its merge, kept by a conversion."""
MERGED_FILE: Final = "merged.yaml"
REPO_DIR: Final = "repo"
"""What belongs to no feature (R8)."""
FORMERLY_FILE: Final = "formerly.yaml"
LEGACY_FILE: Final = "legacy-acceptance.yaml"
GROUPS: Final = ("features", "spec", "plans", "runs", "debug")
LINK_REFUSED: Final = "is a link, and no file is read through a link"


def read_text_checked(
    base: Path, path: Path, limit: int = MAX_TEXT
) -> tuple[str | None, str | None]:
    """(the text of *path*, None), or (None, why not): refused when any component of *path*
    below *base* is a link (*base* itself, and what lies above it, are not judged: the same
    rule as `clean_layout.unlinked`); a file that cannot be read, is longer than *limit* bytes
    or is not UTF-8 is a reason too, never an exception. (None, None) when there is no such file."""
    here = Path(base)
    try:
        parts = Path(path).relative_to(base).parts
    except ValueError:
        return None, "is outside the layout"
    for part in parts:
        here = here / part
        if here.is_symlink():
            return None, LINK_REFUSED
    if not here.is_file():
        return None, None
    try:
        if here.stat().st_size > limit:
            return None, f"is longer than {limit} bytes"
        return here.read_text(encoding="utf-8"), None
    except (OSError, UnicodeDecodeError) as e:
        return None, f"cannot be read as text: {e}"


@dataclass(frozen=True)
class Entry:
    """One feature as the placement holds it."""

    id: str
    month: str
    name: str
    rel: str
    """Its directory, below the placement's root."""
    file: FeatureFile | None
    """Its `feature.yaml`; None when there is none or it is not valid (`problems` says)."""
    problems: tuple[str, ...]
    claims: tuple[str | None, str | None]
    """The (branch, fork) its `feature.yaml` names, also when it is not valid: an invalid file
    answers for no branch, but its branch is not free either."""
    merged: bool
    """Whether it holds `after-merge/merged.yaml`."""
    records: str | None = None
    """That file's text; None when there is none or it cannot be read."""


@dataclass
class Index:
    entries: dict[str, Entry]
    """Feature id -> entry, sorted by id."""
    linked_out: dict[str, str]
    """Id (a month, when the link is the month's directory) -> the link, below the root."""
    stray: dict[str, str]
    """A name below the features directory that is no feature's -> why."""
    repo_formerly: RepoFormerly | None
    repo_problems: tuple[str, ...]
    lister: Callable[[Entry], Sequence[str]]
    """The files below a feature's directory, relative to it, sorted; no link among them."""
    where: str
    """The root, or the commit, this was read from: for messages."""

    def files_of(self, entry: Entry) -> Sequence[str]:
        return self.lister(entry)

    @cached_property
    def _old(self) -> dict[str, dict[str, list[tuple[str, str]]]]:
        out: dict[str, dict[str, list[tuple[str, str]]]] = {g: {} for g in GROUPS}
        for e in self.entries.values():
            f = e.file.formerly if e.file is not None else None
            if f is None:
                continue
            for old in f.features:
                out["features"].setdefault(old, []).append((e.id, ""))
            if f.spec is not None:
                out["spec"].setdefault(f.spec, []).append((e.id, ""))
            for group, named in (("plans", f.plans), ("runs", f.runs), ("debug", f.debug)):
                for folder, old in named.items():
                    out[group].setdefault(old, []).append((e.id, folder))
        return out

    def old(self, group: str, old_id: str) -> list[tuple[str, str]]:
        """(feature id, folder) of each feature that held *old_id* in *group*; the folder is
        empty for a feature's own, a spec's. More than one is never settled here: whoever writes
        `formerly` gives no feature a name that another one has (`fr.placement.move_branch`)."""
        return list(self._old[group].get(old_id, []))

    def names(self) -> dict[tuple[str, str], tuple[str, ...]]:
        """(What kind of name, the name) -> who has it: every answer this index gives for a
        name, for whoever asks that a change left them as they were."""
        out = {(group, old): tuple(f"{fid} {at}" for fid, at in held)
               for group, named in self._old.items() for old, held in named.items()}  # fmt: skip
        out |= {
            ("path", p): tuple(" ".join(h) for h in held) for p, held in self._old_paths.items()
        }
        out |= {("run", run): tuple(held) for run, held in self._runs.items()}
        out |= {("feature", fid): (fid,) for fid in self.entries}
        out |= {("none", old): () for old in self.of_none}
        kept = self.repo_formerly.paths if self.repo_formerly is not None else {}
        return out | {("repo path", old): (new,) for old, new in kept.items()}

    @cached_property
    def old_ids(self) -> frozenset[str]:
        """Every id any feature held before, or a directory that was none: no new id may equal
        one (R9)."""
        return frozenset([*(i for named in self._old.values() for i in named), *self.of_none])

    @property
    def of_none(self) -> tuple[str, ...]:
        """The old ids of directories that held only what belongs to no feature."""
        return tuple(self.repo_formerly.features) if self.repo_formerly is not None else ()

    @cached_property
    def _old_paths(self) -> dict[str, list[tuple[str, str]]]:
        out: dict[str, list[tuple[str, str]]] = {}
        for e in self.entries.values():
            f = e.file.formerly if e.file is not None else None
            for old, new in (f.paths if f is not None else {}).items():
                out.setdefault(old, []).append((e.id, new))
        return out

    def old_path(self, path: str) -> list[tuple[str, str]]:
        """(feature id, path below its directory) of each feature that held the old *path*."""
        return list(self._old_paths.get(path, []))

    @cached_property
    def _apart(self) -> dict[tuple[str, str], list[str]]:
        out: dict[tuple[str, str], list[str]] = {}
        for old, held in self._old_paths.items():
            if (found := id_of_rel(old)) is not None:
                out.setdefault((found[0].replace("-archived", ""), found[1]), []).extend(
                    fid for fid, _ in held
                )
        return out

    def apart(self, kind: str, name: str) -> list[str]:
        """The features that kept the old path of the artifact *name* of *kind*, for its name
        was not the one its feature goes by: an old spec journal, with no date in its name."""
        return list(self._apart.get((kind, name), []))

    @cached_property
    def _runs(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for e in self.entries.values():
            f = e.file.formerly if e.file is not None else None
            for folder in f.runs if f is not None else ():
                out.setdefault(f"{e.month}-{folder}", []).append(e.id)
        return out

    def unavailable(self) -> set[str]:
        """Every id of this index that a new feature may not take (R9): the features', those
        of the runs a conversion named, every old id, and what stands at a feature's place and
        is none."""
        out = {*self.entries, *self._runs, *self.old_ids, *self.linked_out}
        return out | {
            rel.removeprefix(f"{paths.FEATURES_DIR}/").replace("/", "-", 1) for rel in self.stray
        }

    def run_feature(self, run: str) -> list[str]:
        """The feature(s) whose directory holds a run of this new id, one a conversion named
        by its folder (the id of such a run does not carry its feature's name)."""
        return list(self._runs.get(run, []))

    def problems(self) -> dict[str, list[str]]:
        """Id (or the name below the features directory) -> what is wrong there."""
        out = {e.id: list(e.problems) for e in self.entries.values() if e.problems}
        out.update({rel: [f"{rel}: {why}"] for rel, why in self.stray.items()})
        for group, named in self._old.items():
            for old, holders in named.items():
                live = old.partition(RUN_SEPARATOR)[0].removesuffix(
                    "-design" if group == "spec" else ""
                )
                if live not in self.entries:
                    continue
                for fid, _ in holders:
                    if fid != live:
                        rel = self.entries[fid].rel
                        out.setdefault(fid, []).append(
                            f"{rel}/{FEATURE_FILE}: formerly {group} id {old!r} is also the id "
                            f"of the feature {live}: an id two features hold is never guessed"
                        )
        if self.repo_problems:
            out[REPO_DIR] = list(self.repo_problems)
        return out


@functools.lru_cache(maxsize=8192)
def _entry(
    rel: str,
    month: str,
    name: str,
    text: str | None,
    *,
    merged: bool,
    why_not: str | None,
    records: str | None = None,
) -> Entry:
    fid = f"{month}-{name}"
    where = f"{rel}/{FEATURE_FILE}"
    file: FeatureFile | None = None
    problems: list[str] = []
    if why_not is not None:
        problems.append(f"{where}: {why_not}")
    elif text is not None:
        file, found = problems_of(text)
        problems += [f"{where}: {p}" for p in found]
    if file is not None:
        claims = (file.branch, file.fork)
    else:
        claims = claimed_by(text) if text is not None else (None, None)
    return Entry(fid, month, name, rel, file, tuple(problems), claims, merged, records)


def _usable(month: str, name: str) -> str | None:
    """Why *name*, in *month*, is no feature's, or None."""
    if split_id(f"{month}-{name}") is None or RUN_SEPARATOR in name:
        return "not a feature's name (letters, digits, `.`, `_`, `-`, and no `--`)"
    return None


def _formerly(text: str | None, rel: str) -> tuple[RepoFormerly | None, tuple[str, ...]]:
    if text is None:
        return None, ()
    try:
        return parse_repo_formerly(text, rel), ()
    except FeatureFileError as e:
        return None, tuple(f"{rel}: {p}" for p in e.problems)


_NO_FEATURES: Final = f"{LINK_REFUSED} (no feature below it is listed)"


_SETTLED_NS: Final = 2_000_000_000
_READ: dict[str, tuple[object, Entry]] = {}
"""A feature's directory -> (what the file system said of its two files, the entry they gave). A
command asks for the index many times, each a snapshot, and most features are old."""


def _signature(directory: str) -> tuple[object, bool]:
    """(What tells one state of the directory's `feature.yaml` and merge records from another,
    whether that can be trusted later). A file that changed within the last two seconds may
    change again and look the same, as git holds of its own index: read again."""
    out: list[object] = []
    newest = 0
    for rel in (FEATURE_FILE, AFTER, f"{AFTER}/{MERGED_FILE}"):
        try:
            s = os.lstat(f"{directory}/{rel}")
        except OSError as e:
            out.append(e.errno)
            continue
        out.append((s.st_mode, s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns))
        newest = max(newest, s.st_mtime_ns, s.st_ctime_ns)
    return tuple(out), newest < time.time_ns() - _SETTLED_NS


def _entry_at(directory: Path, rel: str, month: str, name: str) -> Entry | None:
    """The entry of the feature's *directory*; None when it holds no file at all: git keeps no
    such directory, so it is not in the commit and not here."""
    signature, settled = _signature(str(directory))
    known = _READ.get(str(directory))
    if known is not None and known[0] == signature and known[1].rel == rel:
        return known[1]
    text, why_not = read_text_checked(directory, directory / FEATURE_FILE)
    if text is None and why_not is None and not _has_a_file(directory):
        return None
    after = directory / AFTER
    merged = (
        not after.is_symlink()
        and not (after / MERGED_FILE).is_symlink()
        and (after / MERGED_FILE).is_file()
    )
    records = read_text_checked(directory, after / MERGED_FILE)[0] if merged else None
    entry = _entry(rel, month, name, text, merged=merged, why_not=why_not, records=records)
    _READ.pop(str(directory), None)
    if settled and text is not None and not (merged and records is None):
        _READ[str(directory)] = (signature, entry)
    return entry


_SHARED: ContextVar[dict[Path, Index] | None] = ContextVar("fr_one_reading", default=None)


@contextmanager
def one_reading() -> Iterator[None]:
    """Every layout over one root answers from one reading of its features inside: for a command
    that only reads, which asks for a layout at each place it looks up (R20). Each text read is
    migrated once too (`runner.one_migration`)."""
    from fr.artifacts.runner import one_migration

    token = _SHARED.set({})
    try:
        with one_migration():
            yield
    finally:
        _SHARED.reset(token)


def index_of(root: Path) -> Index:
    """The features below *root*, read now, or once in `one_reading`."""
    shared = _SHARED.get()
    if shared is None:
        return read_disk(root)
    if root not in shared:
        shared[root] = read_disk(root)
    return shared[root]


_WRITES: dict[Path, int] = {}
"""A placement root -> how often this process wrote a feature's bookkeeping there."""


def forget(root: Path) -> None:
    """This process wrote a feature's bookkeeping below *root*: `one_reading` reads again, and
    `stamp_of_all` is another, before git knows of it."""
    _WRITES[root] = _WRITES.get(root, 0) + 1
    shared = _SHARED.get()
    if shared is not None:
        shared.pop(root, None)


def stamp_of(root: Path, fid: str) -> object:
    """What tells one state of the feature *fid*'s bookkeeping from another, of its files alone."""
    month, name = split_id(fid) or ("", "")
    return _signature(str(Path(root) / paths.FEATURES_DIR / month / name))[0]


def stamp_of_all(root: Path, checkout: Path) -> object | None:
    """What tells one state of the branch in *checkout* from another, with no feature read: a new
    one is an entry of its month's directory, and a commit (another process's claim of one that
    was there) moves git's index. None where that cannot be trusted later: something moved within
    the last two seconds, or there is no index."""
    from fr.settings import SettingsError

    try:
        index = git_dir(checkout) / "index"
        months = _scan(Path(root) / paths.FEATURES_DIR)
        seen = [os.lstat(p) for p in (Path(root) / paths.FEATURES_DIR, index, *months)]
    except OSError, ValueError, SettingsError:
        return None
    if any(max(s.st_mtime_ns, s.st_ctime_ns) >= time.time_ns() - _SETTLED_NS for s in seen):
        return None
    return (
        _WRITES.get(Path(root), 0),
        *((s.st_ino, s.st_mtime_ns, s.st_ctime_ns) for s in seen),
    )


def git_dir(checkout: Path) -> Path:
    """The git directory of *checkout*, a clone or a linked worktree."""
    dot = Path(checkout) / ".git"
    if dot.is_dir():
        return dot
    return Path(checkout) / dot.read_text().removeprefix("gitdir:").strip()


def read_disk(root: Path) -> Index:
    """The features below *root*, a checkout of the placement branch. A directory that is a
    link is no feature (`linked_out`); nothing is followed."""
    features = Path(root) / paths.FEATURES_DIR
    entries: dict[str, Entry] = {}
    linked: dict[str, str] = {}
    stray: dict[str, str] = {}
    dirs: dict[str, Path] = {}
    top = paths.FEATURES_DIR
    if features.is_symlink():
        stray[top] = _NO_FEATURES
    for month in () if features.is_symlink() else _scan(features):
        rel = f"{top}/{month.name}"
        if not month.is_dir(follow_symlinks=False):
            if month.is_symlink() and split_id(f"{month.name}-x") is not None:
                linked[month.name] = rel
            continue
        if split_id(f"{month.name}-x") is None:
            continue  # an old feature's directory: no part of this layout
        for item in _scan(Path(month.path)):
            here = f"{rel}/{item.name}"
            if item.is_symlink():
                linked[f"{month.name}-{item.name}"] = here
                continue
            if not item.is_dir(follow_symlinks=False):
                continue
            why = _usable(month.name, item.name)
            if why is not None:
                stray[here] = why
                continue
            directory = Path(item.path)
            entry = _entry_at(directory, here, month.name, item.name)
            if entry is None:
                continue
            entries[entry.id] = entry
            dirs[entry.id] = directory
    formerly_file = Path(root) / REPO_DIR / FORMERLY_FILE
    formerly_text, why_formerly = read_text_checked(Path(root), formerly_file, MAX_REPO_TEXT)
    named = f"{REPO_DIR}/{FORMERLY_FILE}"
    repo_formerly: RepoFormerly | None
    repo_problems: tuple[str, ...]
    if why_formerly is not None:
        repo_formerly, repo_problems = None, (f"{named}: {why_formerly}",)
    else:
        repo_formerly, repo_problems = _formerly(formerly_text, named)

    def lister(entry: Entry) -> list[str]:
        return walk(dirs[entry.id])

    return Index(
        dict(sorted(entries.items())), dict(sorted(linked.items())), dict(sorted(stray.items())),
        repo_formerly, repo_problems, lister, str(root),
    )  # fmt: skip


_CACHE: dict[tuple[str, str, str], Index] = {}
"""(repository, commit, the root's directory) -> what was read there. A commit never changes, so an
answer is kept while it is among the last `KEPT` asked for, and a tip that moved is another key,
never an old answer."""
KEPT: Final = 8
"""How many commits' indexes are kept: a process that lives for days reads many tips."""


def clear() -> None:
    """Forget everything read (tests, and a process that wants memory back)."""
    _CACHE.clear()
    _READ.clear()


def tip_of(repo: Path, ref: str) -> str:
    """The commit *ref* names in *repo*: one git process. `ViewUnreachable` when it names none."""
    from fr.artifacts.view import ViewUnreachable, _git

    out = _git(
        Path(repo),
        ["rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}"],
        missing_ok=True,
    )
    tip = out.decode().strip()
    if not tip:
        remote, _, branch = ref.removeprefix("refs/remotes/").partition("/")
        how = f" (fetch it: `git fetch {remote} {branch}`)" if remote != ref and branch else ""
        raise ViewUnreachable(f"{ref} names no commit in {repo}{how}")
    return tip


def read_git(repo: Path, ref: str, base: str = "") -> Index:
    """The features at the commit *ref* names in *repo*: its tree is listed once
    (`git ls-tree -r`) and every `feature.yaml` is read in one `git cat-file --batch`, so the
    processes are three however many features there are, and none when the commit was read
    before but the one that names it. Names and links are judged as `read_disk` judges them;
    nothing is trusted: a path with a component git would write outside a copy of the tree is
    a problem of the feature that holds it, whose files then answer nothing. *base* is the
    directory the placement's root is at there."""
    from fr.artifacts.view import _git, _objects, unsafe_path

    tip = tip_of(repo, ref)
    key = (str(Path(repo).resolve()), tip, base)
    prefix = f"{base}/" if base else ""
    if key in _CACHE:
        _CACHE[key] = _CACHE.pop(key)  # asked for last
        return _CACHE[key]
    listing = _git(
        Path(repo),
        [
            "ls-tree",
            "-r",
            "-l",
            "-z",
            "--end-of-options",
            tip,
            "--",
            f"{prefix}{paths.FEATURES_DIR}",
            f"{prefix}{REPO_DIR}",
        ],
    )
    rows: list[tuple[str, str, int, str]] = []  # (mode, blob id, size, path)
    for raw in listing.split(b"\0"):
        if not raw:
            continue
        meta, _, name = raw.decode("utf-8", "surrogateescape").partition("\t")
        mode, _, blob, length = meta.split()
        size = int(length) if length.isdigit() else 0
        rows.append((mode, blob, size, name.removeprefix(prefix)))
    linked: dict[str, str] = {}
    stray: dict[str, str] = {}
    files: dict[str, list[str]] = {}
    sources: dict[str, str] = {}  # feature dir -> blob of its feature.yaml
    broken: dict[str, str] = {}
    merged: dict[str, str] = {}  # feature dir -> blob of its merge records
    formerly_blob = ""
    formerly_why: str | None = None
    for mode, blob, size, name in rows:
        parts = name.split("/")
        link = mode == "120000"
        if parts[0] == REPO_DIR:
            if link and name in (REPO_DIR, f"{REPO_DIR}/{FORMERLY_FILE}"):
                formerly_why = LINK_REFUSED
            elif name == f"{REPO_DIR}/{FORMERLY_FILE}" and size > MAX_REPO_TEXT:
                formerly_why = f"is longer than {MAX_REPO_TEXT} bytes"
            elif name == f"{REPO_DIR}/{FORMERLY_FILE}":
                formerly_blob = blob
            continue
        if link and len(parts) == 1:
            stray[name] = _NO_FEATURES
            continue
        if len(parts) < 3 or split_id(f"{parts[1]}-x") is None:  # noqa: PLR2004
            if len(parts) == 2 and link and split_id(f"{parts[1]}-x") is not None:  # noqa: PLR2004
                linked[parts[1]] = name
            continue
        here = "/".join(parts[:3])
        if len(parts) == 3:  # noqa: PLR2004
            if link:
                linked[f"{parts[1]}-{parts[2]}"] = name
            continue
        if _usable(parts[1], parts[2]) is not None:
            stray[here] = _usable(parts[1], parts[2]) or ""
            continue
        inside = "/".join(parts[3:])
        if unsafe_path(inside):
            broken[here] = (
                f"cannot be trusted beside {inside!r}: a component is empty, `.`, `..` or `.git`"
            )
            continue
        if link:
            if inside == FEATURE_FILE:
                broken.setdefault(here, LINK_REFUSED)
            continue
        if mode == "160000":
            continue
        files.setdefault(here, []).append(inside)
        if inside == FEATURE_FILE and size > MAX_TEXT:
            broken.setdefault(here, f"is longer than {MAX_TEXT} bytes")
        elif inside == FEATURE_FILE:
            sources[here] = blob
        if inside == f"{AFTER}/{MERGED_FILE}":
            merged[here] = blob
    names = [(here, blob) for here, blob in sorted(sources.items())]
    wanted = [blob for _, blob in names] + ([formerly_blob] if formerly_blob else [])
    recorded = sorted(merged.items())
    wanted += [blob for _, blob in recorded]
    objects = _objects(Path(repo), wanted)
    records = {
        here: found[2].decode("utf-8", "replace")
        for (here, _), found in zip(recorded, objects[len(wanted) - len(recorded) :], strict=True)
        if found is not None
    }
    texts: dict[str, str | None] = {}
    problems: dict[str, str] = dict(broken)
    for (here, _), found in zip(names, objects, strict=False):
        try:
            texts[here] = found[2].decode("utf-8") if found is not None else None
        except UnicodeDecodeError as e:
            texts[here] = None
            problems.setdefault(here, f"cannot be read as text: {e}")
    entries: dict[str, Entry] = {}
    seen = set(files) | set(broken)
    for here in sorted(seen):
        _, month, name = here.split("/")
        why = _usable(month, name)
        if why is not None:
            stray[here] = why
            continue
        entry = _entry(here, month, name, texts.get(here), merged=here in merged,
                       why_not=problems.get(here), records=records.get(here))  # fmt: skip
        entries[entry.id] = entry
    repo_formerly: RepoFormerly | None = None
    repo_problems: tuple[str, ...] = ()
    named = f"{REPO_DIR}/{FORMERLY_FILE}"
    if formerly_why is not None:
        repo_problems = (f"{named}: {formerly_why}",)
    elif formerly_blob:
        found = objects[len(names)] if len(objects) > len(names) else None
        try:
            text = found[2].decode("utf-8") if found is not None else None
        except UnicodeDecodeError as e:
            repo_problems = (f"{named}: cannot be read as text: {e}",)
        else:
            repo_formerly, repo_problems = _formerly(text, named)
    below = {e.rel: sorted(files.get(e.rel, [])) for e in entries.values()}

    def lister(entry: Entry) -> list[str]:
        return below[entry.rel]

    index = Index(
        dict(sorted(entries.items())), dict(sorted(linked.items())), dict(sorted(stray.items())),
        repo_formerly, repo_problems, lister, f"{ref} at {tip[:12]}",
    )  # fmt: skip
    _CACHE[key] = index
    while len(_CACHE) > KEPT:
        del _CACHE[next(iter(_CACHE))]
    return index


def _scan(directory: Path) -> list[os.DirEntry[str]]:
    """What *directory* holds, sorted; nothing when there is no such directory. One that cannot
    be listed is refused: read as empty, its features would be free names."""
    try:
        with os.scandir(directory) as found:
            return sorted(found, key=lambda e: e.name)
    except FileNotFoundError, NotADirectoryError:
        return []
    except OSError as e:
        raise unreadable(directory, e) from e


def unreadable(directory: Path, e: OSError) -> SettingsError:
    """The refusal for a directory of the placement branch that cannot be listed."""
    from fr.settings import SettingsError

    return SettingsError(
        f"{directory} cannot be read ({e.strerror or e}): fr does not take it for empty. Make it "
        "readable, then run the command again"
    )


def _has_a_file(directory: Path) -> bool:
    """Whether git would keep *directory* as a feature's: some file below it that is no link, and
    it is no submodule."""
    if (directory / ".git").exists():
        return False
    return any(
        not (Path(here) / n).is_symlink() for here, _, names in os.walk(directory) for n in names
    )


def walk(directory: Path) -> list[str]:
    """The files below *directory*, relative to it and sorted; no link, and none below one."""
    out: list[str] = []
    for here, subdirs, names in os.walk(directory, followlinks=False):
        subdirs[:] = sorted(d for d in subdirs if not (Path(here) / d).is_symlink())
        base = Path(here).relative_to(directory)
        out += [(base / n).as_posix() for n in names if not (Path(here) / n).is_symlink()]
    return sorted(out)


__all__ = [
    "AFTER",
    "LATE",
    "clear",
    "read_git",
    "tip_of",
    "LINK_REFUSED",
    "MERGED_FILE",
    "REPO_DIR",
    "Entry",
    "KEPT",
    "Index",
    "read_disk",
    "read_text_checked",
    "walk",
]
