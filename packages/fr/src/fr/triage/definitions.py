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

An entry is written under a temporary name and linked into place (`append`), so a write never
replaces a file: when the name is taken nothing is written, and the next render looks again.
Two renders racing on one change can both record it; `load_record` reads consecutive equal
definitions as one, the first.

This module knows no page and no HTML: Architecture renders what it returns.
"""

from __future__ import annotations

import fnmatch
import json
import os
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

DEFINITIONS_DIR = "definitions"
SCHEMA = 1
OTHER = "Other"
_STAMP = "%Y%m%dT%H%M%S%fZ"  # the snapshots' file-name stamp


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


@dataclass(frozen=True)
class Definition:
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


@dataclass(frozen=True)
class Counted:
    """Text files and their lines at one commit."""

    files: int
    lines: int


@dataclass(frozen=True)
class Moved:
    """One row of an effect: a subsystem (or `Other`) under the previous and the new
    definitions; None where that side does not define it."""

    name: str
    before: Counted | None
    after: Counted | None


@dataclass(frozen=True)
class Effect:
    """What a redefinition alone moved, at the commit *commit* that *ref* named."""

    ref: str
    commit: str
    rows: tuple[Moved, ...]  # the subsystems by name, then Other


@dataclass(frozen=True)
class Entry:
    """One file of the record: *name* (its file name), when it was recorded, the
    definitions, and their effect (None on the first)."""

    name: str
    recorded_at: datetime
    definitions: Definitions
    effect: Effect | None


@dataclass(frozen=True)
class Record:
    """The record, oldest first, consecutive equal definitions read as one (the first);
    *unreadable* names each file that could not be read, with why."""

    entries: tuple[Entry, ...] = ()
    unreadable: tuple[tuple[str, str], ...] = ()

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
            name,
            _counted(counts, matched(names, before[name].path)) if name in before else None,
            _counted(counts, matched(names, after[name].path)) if name in after else None,
        )
        for name in sorted(before.keys() | after.keys())
    ]
    rows.append(
        Moved(
            OTHER,
            _counted(counts, unmatched(names, (d.path for d in previous))),
            _counted(counts, unmatched(names, (d.path for d in current))),
        )
    )
    return Effect(ref=ref, commit=commit, rows=tuple(rows))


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


def _definitions_json(definitions: Definitions) -> list[dict[str, Any]]:
    return [
        {"name": d.name, "path": list(d.path), "then_ref": d.then_ref, "themes": list(d.themes)}
        for d in definitions
    ]


def _counted_json(c: Counted | None) -> dict[str, int] | None:
    return None if c is None else {"files": c.files, "lines": c.lines}


def entry_bytes(definitions: Definitions, *, at: datetime, measured: Effect | None) -> bytes:
    """An entry's file content: deterministic JSON for the same inputs."""
    body: dict[str, Any] = {
        "schema": SCHEMA,
        "recorded_at": at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "definitions": _definitions_json(definitions),
    }
    if measured is not None:
        body["effect"] = {
            "ref": measured.ref,
            "commit": measured.commit,
            "rows": [
                {"name": r.name, "before": _counted_json(r.before), "after": _counted_json(r.after)}
                for r in measured.rows
            ],
        }
    return (json.dumps(body, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def append(
    state_dir: Path, definitions: Definitions, *, at: datetime, measured: Effect | None
) -> Path | None:
    """Write one entry, named for *at*, into `<state_dir>/definitions/`: its path, or None
    when that name is taken (nothing is written; the next render looks again). The file is
    written under a temporary name and linked into place, so no file is ever replaced."""
    folder = state_dir / DEFINITIONS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / f"{at.astimezone(UTC).strftime(_STAMP)}.json"
    fd, tmp = tempfile.mkstemp(prefix=".entry-", dir=folder)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(entry_bytes(definitions, at=at, measured=measured))
        try:
            os.link(tmp, final)
        except FileExistsError:
            return None
        return final
    finally:
        os.unlink(tmp)


class _BadEntryError(ValueError):
    """An entry that is not what `entry_bytes` writes."""


def _text(raw: object, what: str) -> str:
    if not isinstance(raw, str) or not raw:
        raise _BadEntryError(f"{what} is not text")
    return raw


def _texts(raw: object, what: str) -> tuple[str, ...]:
    if not isinstance(raw, list):
        raise _BadEntryError(f"{what} is not a list")
    return tuple(_text(x, what) for x in raw)


def _count(raw: object, what: str) -> Counted | None:
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) != {"files", "lines"}:
        raise _BadEntryError(f"{what} is not files and lines")
    files, lines = raw["files"], raw["lines"]
    if not all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in (files, lines)):
        raise _BadEntryError(f"{what} is not files and lines")
    return Counted(files, lines)


def _parse(name: str, raw: object) -> Entry:
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise _BadEntryError(f"not a schema {SCHEMA} definitions entry")
    if not set(raw) <= {"schema", "recorded_at", "definitions", "effect"}:
        raise _BadEntryError("unknown keys")
    try:
        at = datetime.strptime(_text(raw.get("recorded_at"), "recorded_at"), "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise _BadEntryError(f"recorded_at is not a UTC time: {exc}") from exc
    items = raw.get("definitions")
    if not isinstance(items, list):
        raise _BadEntryError("definitions is not a list")
    definitions = []
    for item in items:
        if not isinstance(item, dict) or set(item) != {"name", "path", "then_ref", "themes"}:
            raise _BadEntryError("a definition is not name, path, then_ref and themes")
        definitions.append(
            Definition(
                _text(item["name"], "name"),
                _texts(item["path"], "path"),
                _text(item["then_ref"], "then_ref"),
                _texts(item["themes"], "themes"),
            )
        )
    measured = None
    if (eff := raw.get("effect")) is not None:
        if not isinstance(eff, dict) or set(eff) != {"ref", "commit", "rows"}:
            raise _BadEntryError("effect is not ref, commit and rows")
        rows = eff["rows"]
        if not isinstance(rows, list):
            raise _BadEntryError("effect rows is not a list")
        moved = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"name", "before", "after"}:
                raise _BadEntryError("an effect row is not name, before and after")
            moved.append(
                Moved(
                    _text(row["name"], "name"),
                    _count(row["before"], "before"),
                    _count(row["after"], "after"),
                )
            )
        measured = Effect(_text(eff["ref"], "ref"), _text(eff["commit"], "commit"), tuple(moved))
    return Entry(name, at.replace(tzinfo=UTC), tuple(definitions), measured)


def load_record(state_dir: Path) -> Record:
    """Every `definitions/*.json` of *state_dir*, oldest name first, consecutive equal
    definitions read as one (the first). A file that cannot be read is named in
    `unreadable` with why, never skipped silently and never raised."""
    folder = state_dir / DEFINITIONS_DIR
    if not folder.is_dir():
        return Record()
    entries: list[Entry] = []
    unreadable: list[tuple[str, str]] = []
    for path in sorted(folder.glob("*.json")):
        try:
            entry = _parse(path.name, json.loads(path.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            unreadable.append((path.name, str(exc)))
            continue
        if entries and entries[-1].definitions == entry.definitions:
            continue
        entries.append(entry)
    return Record(tuple(entries), tuple(unreadable))
