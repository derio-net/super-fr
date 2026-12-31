"""The record of a scope's subsystem definitions (spec 2026-12-batch-origins-freshness,
R11, R12, R17).

`definitions/` in the scope's state directory holds one file for each change of
`subsystems.yaml`, numbered from `000001.json` and never changed, remeasured or pruned
afterwards. The first holds the
definitions alone. Each later one holds the new definitions and their *effect*: for each
subsystem and for `Other` (the files no subsystem matches), the text files and lines of one
commit under the previous and under the new definitions. One commit under two definitions
holds no growth, so an effect is what redefinition alone moved.

Definitions are compared in their canonical form (`canonical`): by name, each subsystem's
globs sorted and unique, and each theme only on the subsystem it places issues in (the first
that lists it). Order, comments and formatting in `subsystems.yaml` are no change; an order
that gives a shared theme to another subsystem is one.

An effect also holds the previous definitions, so each entry says what it changed without the
one before it. Entries are numbered: a new one takes the number after the newest one's, is
written under a temporary name and linked into place (`write_entry`), so a write never
replaces a file. Of two renders that saw the same newest entry one writes; the other finds the
number taken and writes nothing.

This module knows no page and no HTML: Architecture renders what it returns.
"""

from __future__ import annotations

import contextlib
import fnmatch
import os
import re
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

DEFINITIONS_DIR = "definitions"
OTHER = "Other"
_NAME = re.compile(r"\d{6}\.json")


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


def theme_owners(subsystems: Sequence[_Defined]) -> dict[str, str]:
    """Theme -> the subsystem it places issues in: the first, in file order, that lists it."""
    owner: dict[str, str] = {}
    for s in subsystems:
        for theme in s.themes:
            owner.setdefault(theme, s.name)
    return owner


def canonical(subsystems: Sequence[_Defined]) -> Definitions:
    """*subsystems*, in file order, in canonical form: sorted by name, globs sorted and
    unique, and each theme kept only on its owner (`theme_owners`)."""
    owner = theme_owners(subsystems)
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
    """One file of the record: when it was recorded, the definitions, and their effect (None
    on the first). *name* is the file's own name, never in its content."""

    version: Literal[1] = Field(default=1, alias="schema")
    recorded_at: AwareDatetime
    definitions: Definitions
    effect: Effect | None = None
    name: str = Field(default="", exclude=True)


@dataclass(frozen=True)
class Record:
    """The record, oldest first; *unreadable* names each file (or the directory itself) that
    could not be read, with why."""

    entries: tuple[Entry, ...] = ()
    unreadable: tuple[tuple[str, str], ...] = ()

    @property
    def latest(self) -> Entry | None:
        return self.entries[-1] if self.entries else None


def _counted(counts: Mapping[str, int], names: Sequence[str]) -> Counted:
    return Counted(files=len(names), lines=sum(counts[n] for n in names))


def measure_effect(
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


def write_entry(
    state_dir: Path,
    record: Record,
    definitions: Definitions,
    *,
    at: datetime,
    effect: Effect | None,
) -> None:
    """Write one entry after *record*'s newest into `<state_dir>/definitions/`; nothing when
    that number is taken by now. The file is written under a temporary name and linked into
    place, so no file is ever replaced. An `OSError` is the caller's."""
    folder = state_dir / DEFINITIONS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    number = int(Path(record.latest.name).stem) + 1 if record.latest else 1
    entry = Entry(recorded_at=at.astimezone(UTC), definitions=definitions, effect=effect)
    body = entry.model_dump_json(indent=2, by_alias=True, exclude_none=True) + "\n"
    fd, tmp = tempfile.mkstemp(prefix=".entry-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(body)
        with contextlib.suppress(FileExistsError):
            os.link(tmp, folder / f"{number:06d}.json")
    finally:
        os.unlink(tmp)


def _read_entry(path: Path) -> Entry | str:
    """The entry at *path*, or why it cannot be read."""
    if not _NAME.fullmatch(path.name):
        return "its name is not an entry's number, like 000001.json"
    try:
        entry = Entry.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(x) for x in first["loc"])
        return f"{where}: {first['msg']}" if where else first["msg"]
    except (OSError, ValueError) as exc:
        return str(exc)
    return entry.model_copy(update={"name": path.name})


def load_record(state_dir: Path) -> Record:
    """Every `definitions/*.json` of *state_dir*, oldest first. A file, or the directory, that
    cannot be read is named in `unreadable` with why, never skipped silently and never
    raised."""
    folder = state_dir / DEFINITIONS_DIR
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(".json"))
    except FileNotFoundError:
        return Record()
    except OSError as exc:
        return Record(unreadable=((DEFINITIONS_DIR, exc.strerror or str(exc)),))
    read = [(n, _read_entry(folder / n)) for n in names]
    return Record(
        tuple(e for _, e in read if isinstance(e, Entry)),
        tuple((f"{DEFINITIONS_DIR}/{n}", e) for n, e in read if isinstance(e, str)),
    )
