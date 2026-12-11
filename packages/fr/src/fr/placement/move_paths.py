"""Where `fr placement move` puts an archived artifact, and when a moved feature is done
(spec 2026-12-09-epics-off-repo R12, Design E).

Under quiet and stealth "done" has one representation: a feature root's `merged:` record
with `closeout: true`. So the move writes every archived artifact (below `implemented/`,
or the legacy `archived-plans/` and `archived-specs/`) at its LIVE path, and closes out
the feature root whose archivable files all came from an archived path.

Every mapping is read from `fr.artifacts.paths.KIND_DIRS`: an archived kind's directory
maps to the directory of the kind it archives (`spec-archived` and `spec-legacy-archived`
to `spec`, `journal-archived-plans` to `journal-plans`, and so on). A layout rename in
that table moves the map with it. An archived kind with no live kind (`audit-archived`)
keeps its path.
"""

from __future__ import annotations

from collections.abc import Iterable
from functools import cache
from typing import Final

from fr.artifacts import paths

_ARCHIVED_MARKS: Final = ("-legacy-archived", "-archived")
"""The kind-name parts that name an archived form: removed, they name the live kind."""


def _live_kind(kind: str) -> str | None:
    """The live kind *kind* archives (`plan-archived` -> `plan`), or None when *kind* is
    not an archived form or archives no kind the table has (`audit-archived`)."""
    for mark in _ARCHIVED_MARKS:
        if mark in kind:
            live = kind.replace(mark, "")
            return live if live in paths.KIND_DIRS else None
    return None


@cache
def _remaps() -> tuple[tuple[str, str], ...]:
    """(archived directory, live directory), every pair the table defines, the longest
    archived directory first so the most specific one matches."""
    pairs = {
        paths.KIND_DIRS[kind]: paths.KIND_DIRS[live]
        for kind in paths.KIND_DIRS
        if (live := _live_kind(kind)) is not None
    }
    return tuple(sorted(pairs.items(), key=lambda p: len(p[0]), reverse=True))


@cache
def _live_dirs() -> tuple[str, ...]:
    """The directories of the kinds that HAVE an archived form (spec, plan, the journals,
    run, usage, epic): a file below one counts toward the closed-out rule."""
    return tuple(sorted({live for _, live in _remaps()}, key=len, reverse=True))


def _below(rel: str, top: str) -> str | None:
    return rel[len(top) + 1 :] if rel.startswith(f"{top}/") else None


def live_path(rel: str) -> str:
    """The live path of the repo-relative *rel*: an archived artifact's path in the kind
    it archives; any other path (a live artifact, an audit, a fragment) itself."""
    for archived, live in _remaps():
        rest = _below(rel, archived)
        if rest is not None:
            return f"{live}/{rest}"
    return rel


def _archivable(rel: str) -> bool:
    """Whether *rel* is a file of a kind with an archived form, archived or live; what R12's
    closed-out rule counts (a fragment or an audit does not count)."""
    return live_path(rel) != rel or any(_below(rel, live) is not None for live in _live_dirs())


def archived_plans(sources: Iterable[str]) -> tuple[str, ...]:
    """The plans among *sources* that came from the archive: a moved feature that is not
    closed out still owes its archive, but not for these (rehearse-cutover: a live spec
    beside an archived plan listed that plan as archivable again)."""
    plans = paths.KIND_DIRS["plan"]
    names: set[str] = set()
    for s in sources:
        live = live_path(s)
        rest = _below(live, plans) if live != s else None
        if rest and "/" in rest:
            names.add(rest.split("/", 1)[0])
    return tuple(sorted(names))


def closed_out(sources: Iterable[str]) -> bool:
    """R12: a feature is closed out when it holds at least one file of a kind with an
    archived form and every such file came from an archived path (its live path differs)."""
    counted = [s for s in sources if _archivable(s)]
    return bool(counted) and all(live_path(s) != s for s in counted)
