"""What the clean layout holds, read once: every feature of a placement, from its working tree
or from a commit of its branch (spec 2026-12-12-fr-branch-layout R9, R10, section A).

An `Index` lists each feature (its id, month, name, parsed `feature.yaml` and whether it
merged), the entries of the features directory that are links out of it, and the old ids and
paths that `formerly` keeps. It is a snapshot: a layout takes a new one after a write.

`read_disk` reads a checkout. `read_git` (the pushed branch) reads a commit in two git
processes however many features there are, and keeps the answer per (repository, commit,
directory): a commit never changes, so a tip that moved is a miss, never an old answer.

`feature.yaml` is input from whoever can push to the placement branch: a file that does not
parse is a problem named with its path and field (never a crash, never trusted), a link where
a file belongs is a problem, and a name that is no feature's is listed as stray.

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Final

from fr.artifacts import paths
from fr.artifacts.clean_names import RUN_SEPARATOR, split_id
from fr.artifacts.feature_kind import (
    FeatureFile,
    FeatureFileError,
    RepoFormerly,
    parse_repo_formerly,
    problems_of,
)
from fr.artifacts.layout import FEATURE_FILE

AFTER: Final = "after-merge"
"""What is recorded for a feature after its merge goes below this, inside its directory."""
MERGED_FILE: Final = "merged.yaml"
REPO_DIR: Final = "repo"
"""What belongs to no feature (R8)."""
FORMERLY_FILE: Final = "formerly.yaml"
GROUPS: Final = ("features", "spec", "plans", "runs", "debug")
LINK_REFUSED: Final = "is a link, and no file is read through a link"


def read_text_checked(base: Path, path: Path) -> tuple[str | None, str | None]:
    """(the text of *path*, None), or (None, why not): refused when the file, or any directory
    between *base* and it (*base* included), is a link; a file that cannot be read, or is not
    UTF-8, is a reason too, never an exception. (None, None) when there is no such file."""
    here = Path(base)
    try:
        parts = Path(path).relative_to(base).parts
    except ValueError:
        return None, "is outside the layout"
    for part in ("", *parts):
        here = here / part if part else here
        if here.is_symlink():
            return None, LINK_REFUSED
    if not here.is_file():
        return None, None
    try:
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
    merged: bool
    """Whether it holds `after-merge/merged.yaml`."""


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
    links: tuple[str, ...] = ()
    """Links inside features' directories (below the root), which no reader follows."""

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
        empty for a feature's own, a spec's."""
        return list(self._old[group].get(old_id, []))

    @cached_property
    def old_ids(self) -> frozenset[str]:
        """Every id any feature held before: no new id may equal one (R9)."""
        return frozenset(i for named in self._old.values() for i in named)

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
    def _runs(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for e in self.entries.values():
            f = e.file.formerly if e.file is not None else None
            for folder in f.runs if f is not None else ():
                out.setdefault(f"{e.month}-{folder}", []).append(e.id)
        return out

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


def _entry(
    rel: str, month: str, name: str, text: str | None, *, merged: bool, why_not: str | None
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
    return Entry(fid, month, name, rel, file, tuple(problems), merged)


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
        stray[top] = f"{LINK_REFUSED} (no feature below it is listed)"
    for month in () if features.is_symlink() else _scan(features):
        rel = f"{top}/{month.name}"
        if not month.is_dir(follow_symlinks=False):
            if month.is_symlink():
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
            text, why_not = read_text_checked(directory, directory / FEATURE_FILE)
            after = directory / AFTER
            merged = (
                not after.is_symlink()
                and not (after / MERGED_FILE).is_symlink()
                and (after / MERGED_FILE).is_file()
            )
            entry = _entry(here, month.name, item.name, text, merged=merged, why_not=why_not)
            entries[entry.id] = entry
            dirs[entry.id] = directory
    formerly_file = Path(root) / REPO_DIR / FORMERLY_FILE
    formerly_text, why_formerly = read_text_checked(Path(root), formerly_file)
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


def _scan(directory: Path) -> list[os.DirEntry[str]]:
    try:
        with os.scandir(directory) as found:
            return sorted(found, key=lambda e: e.name)
    except OSError:
        return []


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
    "LINK_REFUSED",
    "MERGED_FILE",
    "REPO_DIR",
    "Entry",
    "Index",
    "read_disk",
    "read_text_checked",
    "walk",
]
