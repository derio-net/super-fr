"""The one path matcher behind plan overlap and wave overlap (spec
2026-11-29-queue-overlap-authority R2, Design A).

Pure. It matches and filters nothing: callers drop generated and version paths. Neither
overlap module imports the other; both import this one.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Literal

from fr.triage.batch import same_file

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


def _matches(path: str, globs: Sequence[str]) -> bool:
    """`fnmatchcase`, where `*` spans `/`, except that a `**/` segment also matches no
    directory at all (`tests/**/*.py` matches `tests/x.py`), as plan authors mean it."""
    return any(
        fnmatchcase(path, g) or ("**/" in g and fnmatchcase(path, g.replace("**/", "")))
        for g in globs
    )


def shared_paths(a: Expected, b: Expected) -> tuple[str, ...]:
    """The files both sides name, sorted, each in its longer spelling. Literals match when
    equal, or when one is a path suffix of the other and either side is a PR's or cited
    paths (two plans' paths are exact); a literal also matches the other side's glob. Two
    globs never match."""
    suffix = "plan" != a.source or "plan" != b.source
    lit_a = {p for p in a.paths if not _is_glob(p)}
    lit_b = {p for p in b.paths if not _is_glob(p)}
    glob_a = [p for p in a.paths if _is_glob(p)]
    glob_b = [p for p in b.paths if _is_glob(p)]
    common: set[str] = {p for p in lit_a & lit_b}
    if suffix:
        common |= {max(p, q, key=len) for p in lit_a for q in lit_b if same_file(p, q)}
    common |= {p for p in lit_b if _matches(p, glob_a)}
    common |= {p for p in lit_a if _matches(p, glob_b)}
    return tuple(sorted(common))
