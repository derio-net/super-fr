"""The one path matcher behind plan overlap and wave overlap (spec
2026-11-29-queue-overlap-authority R2, Design A).

Pure. It matches and filters nothing: callers drop generated and version paths. Neither
overlap module imports the other; both import this one.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Literal

Source = Literal["pr", "plan", "cited"]


@dataclass(frozen=True)
class Unread:
    reason: str


@dataclass(frozen=True)
class Expected:
    """The files a batch is expected to change, and where that knowledge came from."""

    paths: frozenset[str]
    source: Source


def _is_glob(path: str) -> bool:
    # `[` alone is no glob: real paths carry it (route segments such as `app/[id]/page.tsx`).
    return any(c in path for c in "*?")


def matches(path: str, globs: Sequence[str]) -> bool:
    """`fnmatchcase`, where `*` spans `/`, except that a `**/` segment also matches no
    directory at all (`tests/**/*.py` matches `tests/x.py`), as plan authors mean it."""
    return any(
        fnmatchcase(path, g) or ("**/" in g and fnmatchcase(path, g.replace("**/", "")))
        for g in globs
    )


def _suffixes(path: str) -> Iterator[str]:
    """Every proper path suffix of *path*: what follows each of its `/`."""
    at = path.find("/")
    while at != -1:
        yield path[at + 1 :]
        at = path.find("/", at + 1)


def _longer_of_suffix_pairs(lit: Collection[str], other: Collection[str]) -> set[str]:
    """Each path of *lit* that has a proper suffix in *other*: the longer spelling of a pair
    `fr.triage.batch.same_file` matches, found by lookup in time linear in the paths."""
    return {p for p in lit if any(s in other for s in _suffixes(p))}


def shared_paths(a: Expected, b: Expected) -> tuple[str, ...]:
    """The files both sides name, sorted, each in its longer spelling. Literals match when
    equal, or when one is a path suffix of the other and either side is a PR's or cited
    paths (two plans' paths are exact); a literal also matches the other side's glob. Two
    globs never match. Suffixes are looked up, never compared pair by pair (triage-board-fixes
    R11)."""
    suffix = "plan" != a.source or "plan" != b.source
    lit_a = {p for p in a.paths if not _is_glob(p)}
    lit_b = {p for p in b.paths if not _is_glob(p)}
    glob_a = [p for p in a.paths if _is_glob(p)]
    glob_b = [p for p in b.paths if _is_glob(p)]
    common: set[str] = lit_a & lit_b
    if suffix:
        common |= _longer_of_suffix_pairs(lit_a, lit_b) | _longer_of_suffix_pairs(lit_b, lit_a)
    common |= {p for p in lit_b if matches(p, glob_a)}
    common |= {p for p in lit_a if matches(p, glob_b)}
    return tuple(sorted(common))
