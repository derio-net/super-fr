"""The names and ids of the clean layout (spec 2026-12-12-fr-branch-layout R2, R10).

A feature's directory is `<YYYY-MM>/<name>`; its id is the same text with `-` for the `/`.
The name comes from the branch; the month is the month in which fr first wrote for the
feature, and neither changes afterwards. A second run of a feature adds `--run-<n>`, and a
plan's id is `<feature id>--<plan name>`, so a name never holds `--` and no plan is named for
a run.

Pure: nothing is read, no path is built (`fr.artifacts.clean_layout` says where things are).
"""

from __future__ import annotations

import re
from collections.abc import Container
from typing import Final

from fr.artifacts import paths

TYPE_SEGMENTS: Final = ("feat", "fix", "chore", "docs", "refactor", "test", "perf", "ci", "build")
"""The leading type segments a branch name loses (R2)."""
_UNSAFE: Final = re.compile(r"[^A-Za-z0-9._-]+")
_DASHES: Final = re.compile(r"-{2,}")
_MONTH: Final = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])")
_SLASH_ID: Final = re.compile(r"(\d{4}-(?:0[1-9]|1[0-2]))/([A-Za-z0-9][^/\s]*)")
_RUN_PLAN: Final = re.compile(r"run-\d+")
_SEGMENT: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
RUN_SEPARATOR: Final = "--"
"""Between a feature's id and what is its own: `run-<n>`, or a plan's name."""


class NamingError(ValueError):
    """A branch, a month or a plan name that cannot give a name or an id."""


def _clean(text: str) -> str:
    """*text* with each unsafe run, and each run of dashes, as one `-`, and no `.`, `_` or `-` at
    either end."""
    return _DASHES.sub("-", _UNSAFE.sub("-", text)).strip("._-")


def name_of_branch(branch: str, *, fork: str | None = None) -> str:
    """The directory name of *branch*: its leading type segment dropped, each other unsafe
    run of characters one `-`. A fork's branch takes its owner in front (§A)."""
    why = paths.unsafe_branch(branch)
    if why is not None:
        raise NamingError(f"{branch!r} cannot name a feature: {why}")
    head, slash, rest = branch.partition("/")
    name = _clean(rest if slash and head in TYPE_SEGMENTS else branch)
    if fork is not None:
        owner = _clean(fork)
        if not owner:
            raise NamingError(f"{fork!r} cannot name a fork's feature")
        name = f"{owner}-{name}" if name else ""
    if not name:
        raise NamingError(f"{branch!r} has no name left once its unsafe characters are dropped")
    return name


def new_feature_id(month: str, name: str) -> str:
    """`<YYYY-MM>-<name>`."""
    if not _MONTH.fullmatch(month):
        raise NamingError(f"{month!r} is not a month (`YYYY-MM`)")
    if not _SEGMENT.fullmatch(name) or RUN_SEPARATOR in name:
        raise NamingError(f"{name!r} is not a feature's name")
    return f"{month}-{name}"


def choose_name(
    branch: str,
    month: str,
    *,
    taken: Container[str],
    formerly: Container[str],
    fork: str | None = None,
) -> str:
    """The first free name of *branch* in *month*: its own, else `<name>-2`, `<name>-3`. A
    name is not free when the id it would give is *taken* by a feature or equals an id one
    *formerly* had (R9): the old id must go on naming that feature alone."""
    base = name_of_branch(branch, fork=fork)
    for n in range(1, 10_000):
        name = base if n == 1 else f"{base}-{n}"
        fid = new_feature_id(month, name)
        if fid not in taken and fid not in formerly:
            return name
    raise NamingError(f"no free name for {branch!r} in {month}")  # pragma: no cover


def run_id(feature: str, number: int) -> str:
    """The id of the *number*th run of *feature*: the first is the feature's own id."""
    if number < 1:
        raise NamingError(f"a run is numbered from 1, not {number}")
    return feature if number == 1 else f"{feature}{RUN_SEPARATOR}run-{number}"


def check_plan_name(name: str) -> str:
    """*name* as a plan's name, refused when it is no segment, holds `--` or is `run-<n>`
    (that is a run's: R10)."""
    if not _SEGMENT.fullmatch(name) or RUN_SEPARATOR in name:
        raise NamingError(
            f"{name!r} is not a plan's name (letters, digits, `.`, `_`, `-`; no `--`)"
        )
    if _RUN_PLAN.fullmatch(name):
        raise NamingError(f"a plan cannot be named {name!r}: `run-<n>` names a feature's runs")
    return name


def normalise_id(text: str) -> str:
    """*text* with the slash after the month made a `-`: `2026-12/x` is `2026-12-x`. Anything
    else (an old id, a path) is returned as it is, for the index to read."""
    found = _SLASH_ID.fullmatch(text.split(RUN_SEPARATOR, 1)[0])
    return f"{found[1]}-{text[len(found[1]) + 1 :]}" if found else text


def split_id(fid: str) -> tuple[str, str] | None:
    """(month, name) of a new id; None for anything else."""
    month, name = fid[:7], fid[8:]
    ok = _MONTH.fullmatch(month) and fid[7:8] == "-" and _SEGMENT.fullmatch(name)
    return (month, name) if ok else None


__all__ = [
    "RUN_SEPARATOR",
    "TYPE_SEGMENTS",
    "NamingError",
    "check_plan_name",
    "choose_name",
    "new_feature_id",
    "name_of_branch",
    "normalise_id",
    "run_id",
    "split_id",
]
