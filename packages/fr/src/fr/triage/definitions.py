"""The record of a scope's subsystem definitions (spec 2026-12-batch-origins-freshness,
R11, R12, R17).

`definitions/` in the scope's state directory holds one file for each change of
`subsystems.yaml`, named for the moment the render that recorded it ran (UTC, as snapshots
are named) and never changed, remeasured or pruned afterwards. The first holds the
definitions alone. Each later one holds the new definitions and their *effect*: for each
subsystem and for `Other` (the files no subsystem matches), the text files and lines of one
commit under the previous and under the new definitions. One commit under two definitions
holds no growth, so an effect is what redefinition alone moved.

Definitions are compared in their canonical form (`canonical`): by name, each subsystem's
globs sorted and unique, and each theme only on the subsystem it places issues in (the first
that lists it). Order, comments and formatting in `subsystems.yaml` are no change; an order
that gives a shared theme to another subsystem is one.

An effect also holds the previous definitions, so each entry says what it changed without the
one before it. An entry is written under a temporary name and linked into place (`append`), so
a write never replaces a file: when the name is taken nothing is written, and the next render
looks again. A new entry's name always sorts after the newest one's, whatever the clock says.
Two renders racing on one change can both record it. Each entry names the one that was the
newest when it was written, so `load_record` reads those two as one, the first, and keeps the
same change made again later.

This module knows no page and no HTML: Architecture renders what it returns.
"""

from __future__ import annotations

import fnmatch
import os
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

DEFINITIONS_DIR = "definitions"
OTHER = "Other"
_STAMP = "%Y%m%dT%H%M%S%fZ"  # the snapshots' file-name stamp


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class _Defined(Protocol):
    """What `canonical` reads of a subsystem (`architecture.Subsystem`)."""

    @property
    def name(self) -> str: ...
    @property
    def path(self) -> list[str]: ...
    @property
    def then_ref(self) -> str: ...
    @property
    def themes(self) -> list[str]: ...


class Definition(_Strict):
    """One subsystem in canonical form."""

    name: str
    path: tuple[str, ...]
    then_ref: str
    themes: tuple[str, ...]


Definitions = tuple[Definition, ...]
"""A whole `subsystems.yaml` in canonical form: sorted by name."""


def canonical(subsystems: Sequence[_Defined]) -> Definitions:
    """*subsystems*, in file order, in canonical form: sorted by name, globs sorted and
    unique, and each theme kept only on the first subsystem that lists it (the one it places
    issues in)."""
    owner: dict[str, str] = {}
    for s in subsystems:
        for theme in s.themes:
            owner.setdefault(theme, s.name)
    return tuple(
        sorted(
            (
                Definition(
                    name=s.name,
                    path=tuple(sorted(set(s.path))),
                    then_ref=s.then_ref,
                    themes=tuple(sorted({t for t in s.themes if owner[t] == s.name})),
                )
                for s in subsystems
            ),
            key=lambda d: d.name,
        )
    )


def matched(names: Iterable[str], globs: Sequence[str]) -> list[str]:
    """The paths of *names* that one of *globs* matches (`*` spans `/`): THE rule for which
    files a subsystem holds. The files no subsystem holds are its complement."""
    return [n for n in names if any(fnmatch.fnmatchcase(n, g) for g in globs)]


def unmatched(names: Iterable[str], definitions: Iterable[Sequence[str]]) -> list[str]:
    """The paths of *names* that no glob list of *definitions* matches: Other's files."""
    rest = list(names)
    for globs in definitions:
        held = set(matched(rest, globs))
        rest = [n for n in rest if n not in held]
    return rest


# --------------------------------------------------------------------- the record


class Counted(_Strict):
    """Text files and their lines at one commit."""

    files: int = Field(ge=0)
    lines: int = Field(ge=0)


class Moved(_Strict):
    """One row of an effect: a subsystem (or `Other`) under the previous and the new
    definitions; None where that side does not define it."""

    name: str
    before: Counted | None = None
    after: Counted | None = None


class Effect(_Strict):
    """What a redefinition alone moved, from *previous*, at the commit *commit* that *ref*
    named."""

    previous: Definitions
    ref: str
    commit: str
    rows: tuple[Moved, ...]  # the subsystems by name, then Other


class Entry(_Strict):
    """One file of the record: when it was recorded, the file name that was the newest then
    (*after*), the definitions, and their effect (both None on the first). *name* is the
    file's own name, never in its content."""

    version: Literal[1] = Field(default=1, alias="schema")
    recorded_at: AwareDatetime
    after: str | None = None
    definitions: Definitions
    effect: Effect | None = None
    name: str = Field(default="", exclude=True)


@dataclass(frozen=True)
class Record:
    """The record, oldest first, one change recorded twice in a row read as one (the first);
    *unreadable* names each file that could not be read, with why; *newest* is the last file
    name in the directory."""

    entries: tuple[Entry, ...] = ()
    unreadable: tuple[tuple[str, str], ...] = ()
    newest: str | None = None

    @property
    def latest(self) -> Entry | None:
        return self.entries[-1] if self.entries else None


def _counted(counts: Mapping[str, int], names: Sequence[str]) -> Counted:
    return Counted(files=len(names), lines=sum(counts[n] for n in names))


def effect(
    previous: Definitions,
    current: Definitions,
    counts: Mapping[str, int],
    *,
    ref: str,
    commit: str,
) -> Effect:
    """The files and lines of the commit whose line counts are *counts*, for each subsystem
    and for Other, under *previous* and under *current*: one commit, two definitions."""
    before = {d.name: d for d in previous}
    after = {d.name: d for d in current}
    names = list(counts)
    rows = [
        Moved(
            name=name,
            before=_counted(counts, matched(names, before[name].path)) if name in before else None,
            after=_counted(counts, matched(names, after[name].path)) if name in after else None,
        )
        for name in sorted(before.keys() | after.keys())
    ]
    rows.append(
        Moved(
            name=OTHER,
            before=_counted(counts, unmatched(names, (d.path for d in previous))),
            after=_counted(counts, unmatched(names, (d.path for d in current))),
        )
    )
    return Effect(previous=previous, ref=ref, commit=commit, rows=tuple(rows))


@dataclass(frozen=True)
class Change:
    """What changed between two definitions, in words a page can show as they are."""

    added: tuple[str, ...]
    removed: tuple[str, ...]
    changed: tuple[tuple[str, tuple[str, ...]], ...]  # name, what changed on it


def _diff(label: str, old: Sequence[str], new: Sequence[str]) -> str | None:
    gained = [x for x in new if x not in old]
    lost = [x for x in old if x not in new]
    if not gained and not lost:
        return None
    parts = [f"+ {x}" for x in gained] + [f"− {x}" for x in lost]
    return f"{label} {', '.join(parts)}"


def change(previous: Definitions, current: Definitions) -> Change:
    """The subsystems *current* adds and removes, and per subsystem in both what changed:
    its globs, its themes and its baseline ref."""
    before = {d.name: d for d in previous}
    after = {d.name: d for d in current}
    changed = []
    for name in sorted(before.keys() & after.keys()):
        old, new = before[name], after[name]
        what = [
            x
            for x in (
                _diff("globs", old.path, new.path),
                _diff("themes", old.themes, new.themes),
                None
                if old.then_ref == new.then_ref
                else f"baseline ref {old.then_ref} → {new.then_ref}",
            )
            if x is not None
        ]
        if what:
            changed.append((name, tuple(what)))
    return Change(
        added=tuple(sorted(after.keys() - before.keys())),
        removed=tuple(sorted(before.keys() - after.keys())),
        changed=tuple(changed),
    )


# ------------------------------------------------------------------------- files


def _moment(name: str) -> datetime:
    """The moment an entry's file name records; `ValueError` when it is no such name."""
    return datetime.strptime(name, f"{_STAMP}.json").replace(tzinfo=UTC)


def append(
    state_dir: Path,
    definitions: Definitions,
    *,
    at: datetime,
    effect: Effect | None,
    newest: str | None,
) -> bool:
    """Write one entry into `<state_dir>/definitions/`, named for *at*, or one microsecond
    after *newest* (the record's last file name) when a clock puts *at* before it. False when
    that name is taken (nothing is written; the next render looks again). The file is written
    under a temporary name and linked into place, so no file is ever replaced."""
    folder = state_dir / DEFINITIONS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    named = at.astimezone(UTC)
    if newest is not None:
        named = max(named, _moment(newest) + timedelta(microseconds=1))
    entry = Entry(
        recorded_at=at.astimezone(UTC), after=newest, definitions=definitions, effect=effect
    )
    body = entry.model_dump_json(indent=2, by_alias=True, exclude_none=True) + "\n"
    fd, tmp = tempfile.mkstemp(prefix=".entry-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(body)
        try:
            os.link(tmp, folder / f"{named.strftime(_STAMP)}.json")
        except FileExistsError:
            return False
        return True
    finally:
        os.unlink(tmp)


def _repeats(entry: Entry, last: Entry) -> bool:
    """Whether *entry* records again what *last* did, as two renders racing on one change do:
    the same definitions, by renders that saw the same newest entry. The same change made
    again later saw another one, and stays."""
    return entry.definitions == last.definitions and entry.after == last.after


def load_record(state_dir: Path) -> Record:
    """Every `definitions/*.json` of *state_dir*, oldest name first, one change recorded twice
    in a row read as one (the first). A file that cannot be read is named in
    `unreadable` with why, never skipped silently and never raised."""
    paths = sorted((state_dir / DEFINITIONS_DIR).glob("*.json"))
    entries: list[Entry] = []
    unreadable: list[tuple[str, str]] = []
    for path in paths:
        try:
            _moment(path.name)
            entry = Entry.model_validate_json(path.read_text(encoding="utf-8"))
        except ValidationError as exc:
            first = exc.errors()[0]
            where = ".".join(str(x) for x in first["loc"])
            unreadable.append((path.name, f"{where}: {first['msg']}" if where else first["msg"]))
        except (OSError, ValueError) as exc:
            unreadable.append((path.name, str(exc)))
        else:
            if not entries or not _repeats(entry, entries[-1]):
                entries.append(entry.model_copy(update={"name": path.name}))
    return Record(tuple(entries), tuple(unreadable), paths[-1].name if paths else None)
