"""Which layout the files of a placement branch are in: the clean one, the one fr wrote before,
both, or neither yet (spec 2026-12-12-fr-branch-layout §E, R20, R21).

It is told by the names alone, so there is no marker to go stale. `BOTH` is an answer of its
own, for the files of neither may be passed over: an older fr that pushed after the conversion
left them there, or somebody put them there by hand. Who reads or converts a branch says what
it does then.

Pure: no git, no disk.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Final

from fr.artifacts import paths
from fr.artifacts.clean_index import REPO_DIR
from fr.artifacts.clean_names import split_id
from fr.artifacts.layout import FEATURE_FILE, id_of_rel

CLEAN: Final = "clean"
OLD: Final = "old"
BOTH: Final = "both"
EMPTY: Final = "empty"
_CLOSED: Final = "closed.yaml"
_SHOWN: Final = 5


@dataclass(frozen=True)
class Forms:
    """What is there in each layout, as directories below the placement's root, sorted."""

    clean: tuple[str, ...] = ()
    old: tuple[str, ...] = ()

    @property
    def form(self) -> str:
        if self.clean:
            return BOTH if self.old else CLEAN
        return OLD if self.old else EMPTY


def old_place(path: str) -> str | None:
    """The directory (or the epic's file) of the old layout that the file *path* is in; None
    for a file of no old directory."""
    parts = path.split("/")
    if parts[0] == paths.FEATURES_DIR:
        if len(parts) > 2 and split_id(f"{parts[1]}-x") is None:  # noqa: PLR2004
            return "/".join(parts[:2])
        return None
    if parts[0] == paths.LEDGER_DIR and len(parts) > 1:
        return "/".join(parts[:2])
    if parts[0] == paths.EPIC_ROOT_DIR and (
        parts[1:] == [_CLOSED] or id_of_rel("/".join(parts[1:])) is not None
    ):
        return path
    return None


def clean_place(path: str) -> str | None:
    """The feature's directory, the epic's or `repo`, where the clean layout has the file
    *path*; None for a file that has no place in it."""
    parts = path.split("/")
    if parts[0] == REPO_DIR and len(parts) > 1:
        return REPO_DIR
    if len(parts) < 3 or old_place(path) is not None:  # noqa: PLR2004
        return None
    if parts[0] == paths.EPIC_ROOT_DIR:
        return "/".join(parts[:2])
    month = parts[0] == paths.FEATURES_DIR and split_id(f"{parts[1]}-x") is not None
    return "/".join(parts[:3]) if month and len(parts) > 3 else None  # noqa: PLR2004


def forms_of(names: Iterable[str]) -> Forms:
    """What the files *names* (below the placement's root) are of each layout. A clean feature
    is one that has its `feature.yaml`."""
    clean: set[str] = set()
    old: set[str] = set()
    for name in names:
        if (was := old_place(name)) is not None:
            old.add(was)
        elif name.startswith(f"{paths.FEATURES_DIR}/") and (here := clean_place(name)) is not None:
            if name == f"{here}/{FEATURE_FILE}":
                clean.add(here)
    return Forms(tuple(sorted(clean)), tuple(sorted(old)))


def few(names: Collection[str]) -> str:
    """The first of *names* for a message, and how many more there are."""
    first = sorted(names)[:_SHOWN]
    shown = ", ".join(n if n.isprintable() else repr(n) for n in first)
    return f"{shown} and {len(names) - _SHOWN} more" if len(names) > _SHOWN else shown


def plain(text: str) -> str:
    """*text*, which may hold a name or a line of the branch, as one line that changes nothing
    of what the terminal shows: each character that does not print is told by its escape."""
    return "".join(
        c if c.isprintable() else c.encode("unicode_escape", "surrogatepass").decode("ascii")
        for c in text
    )


def plain_path(path: str) -> str:
    """*path* of a file any writer of the branch may name, as ASCII: a character that shows as
    nothing, or as another letter, is told by its escape, so no path reads as another."""
    return ascii(path)[1:-1]


def plain_lines(text: str) -> str:
    """`plain`, of a text whose lines are its own (git's words, or a list of steps)."""
    return "\n".join(plain(line) for line in text.split("\n"))


def mixed(forms: Forms, where: str) -> str:
    """What is said of *where*, which holds both."""
    return (
        f"{where} holds features in the old layout and in the clean one, so neither can be read "
        f"alone. Old: {few(forms.old)}. Clean: {few(forms.clean)}"
    )


__all__ = [
    "BOTH",
    "CLEAN",
    "EMPTY",
    "OLD",
    "Forms",
    "clean_place",
    "few",
    "forms_of",
    "mixed",
    "old_place",
]
