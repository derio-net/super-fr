"""The names a conversion gave, kept when nearly the same tree is converted again (spec
2026-12-12-fr-branch-layout R20).

A reader asks about two trees: the files of its checkout, and the pushed branch whose history
says what merged. Each is converted, and the two are compared by feature id. But a name depends
on every other feature of the tree: one more run in the checkout may take the name that an
older feature has on the pushed side, and then the rows of both are read as the other's. So the
pushed tree is converted first, and the conversion of the checkout is given the names it made
(`Pin`): a feature that has what a pushed one was made of has that one's id and folders, and
the rest choose among the names that are left.

What a feature was made of is read from what its `feature.yaml` keeps of its old ids, never
from its new id.

Pure: no git, no disk.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field

from fr.artifacts import clean_names
from fr.artifacts.feature_kind import FeatureFile

Mark = tuple[str, str]
"""One thing a feature is made of: (`run`, `plan`, `spec`, `debug`, `path` or `branch`; its old
name)."""


@dataclass(frozen=True)
class Pin:
    """One feature of the tree converted before."""

    id: str
    directories: tuple[str, ...]
    """The old directories it was made from, its anchor first."""
    marks: frozenset[Mark]
    plans: Mapping[str, str] = field(default_factory=dict)
    """Old id -> folder; `runs` and `debug` alike."""
    runs: Mapping[str, str] = field(default_factory=dict)
    debug: Mapping[str, str] = field(default_factory=dict)


def pins_of(files: Mapping[str, FeatureFile]) -> tuple[Pin, ...]:
    """The features of a conversion, feature id -> its `feature.yaml`."""
    out = []
    for fid, file in sorted(files.items()):
        was = file.formerly
        if was is None or (split := clean_names.split_id(fid)) is None:
            continue
        marks: set[Mark] = {("run", old) for old in was.runs.values()}
        marks |= {("plan", old) for old in was.plans.values()}
        marks |= {("debug", old) for old in was.debug.values()}
        marks |= {("path", old) for old in was.paths}
        if was.spec is not None:
            marks.add(("spec", was.spec))
        if file.branch is not None and clean_names.clash_number(split[1], file.branch):
            marks.add(("branch", file.branch))  # the one that is named for its branch
        out.append(
            Pin(fid, tuple(was.features), frozenset(marks), *(
                {old: folder for folder, old in named.items()}
                for named in (was.plans, was.runs, was.debug)
            ))
        )  # fmt: skip
    return tuple(out)


def match(
    features: Iterable[tuple[int, str, frozenset[Mark]]], pins: Collection[Pin]
) -> dict[int, Pin]:
    """Which of *pins* each of *features* (number, anchor, what it is made of) is: the two that
    share the most, those of one old directory before the rest; nothing shared, no match."""
    ranked = sorted(
        (
            (pin.directories[:1] != (anchor,), -len(marks & pin.marks), pin.id, number, pin)
            for number, anchor, marks in features
            for pin in pins
            if marks & pin.marks
        ),
        key=lambda found: found[:4],
    )
    out: dict[int, Pin] = {}
    used: set[str] = set()
    for *_, number, pin in ranked:
        if number not in out and pin.id not in used:
            out[number] = pin
            used.add(pin.id)
    return out


__all__ = ["Mark", "Pin", "match", "pins_of"]
