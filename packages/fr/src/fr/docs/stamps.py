"""Review stamps in their own files (spec 2026-12-batch-reviewed-note-conflicts R1, R2, R5, R6).

A pull request that leaves a page true says so in one file of its own,
`.docs-reviews/<name>.yaml`, so two pull requests add two files and never conflict. Pure:
file texts come in, stamps and errors go out. Whoever opens a pull request writes the file,
so it is read as a foreign text (`fr.yamlio.load_foreign`).
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

import yaml

from fr.docs.model import Page
from fr.yamlio import StrictLoader, load_foreign

STAMPS_DIR = ".docs-reviews"
_KEYS = ("reviewed", "pages")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class Stamp:
    """One page said to be still true on `date` (ISO), with `note`, in stamp file `file`."""

    page: str
    date: str
    note: str
    file: str


@dataclass(frozen=True)
class StampError:
    """Why stamp file `path` is unusable (finding kind `bad-stamp`)."""

    path: str
    message: str


Mix = tuple[tuple[str, ...], tuple[str, ...]]
"""Stamp files a change deleted or renamed away, and stamp files it added."""


@dataclass(frozen=True)
class Review:
    """What the stamp files say, and what a change did to them.

    `errors`: the files at HEAD that break the shape. `stamps`: every stamp at HEAD. With a
    merge base: `new`, the stamps this change adds (R2); `void`, the stamps it wrote that do
    not count, each with why; `mixed`, the files it deleted and the files it added when it
    did both (R5)."""

    errors: tuple[StampError, ...] = ()
    stamps: tuple[Stamp, ...] = ()
    new: tuple[Stamp, ...] = ()
    void: tuple[tuple[Stamp, str], ...] = ()
    mixed: Mix | None = None


def is_stamp_file(path: str) -> bool:
    """A `.yaml` file directly in `STAMPS_DIR`."""
    head, _, name = path.partition("/")
    return head == STAMPS_DIR and "/" not in name and name.endswith(".yaml") and name != ".yaml"


def parse_stamps(path: str, text: str) -> list[Stamp] | StampError:
    """The stamps of stamp file `path`, one per page, or why it breaks the shape: exactly
    `reviewed` (an ISO date) and `pages` (a non-empty mapping of page path to a one-line,
    non-empty note)."""
    try:
        data = load_foreign(text, StrictLoader)
    except yaml.YAMLError as e:
        return StampError(path, f"unreadable YAML: {_reason(e)}")
    if not isinstance(data, dict):
        return StampError(path, "is not a mapping of `reviewed` and `pages`")
    for key in data:
        if key not in _KEYS:
            return StampError(path, f"unknown key `{key}` (a stamp file holds only {_KEYS})")
    for key in _KEYS:
        if key not in data:
            return StampError(path, f"lacks `{key}`")
    date = _date(data["reviewed"])
    if date is None:
        return StampError(path, "`reviewed` must be an ISO date (`YYYY-MM-DD`)")
    pages = data["pages"]
    if not isinstance(pages, dict) or not pages:
        return StampError(path, "`pages` must map each page's path to a one-line note")
    stamps: list[Stamp] = []
    for page, note in pages.items():
        if not isinstance(page, str) or not page.strip():
            return StampError(path, f"`pages` key {page!r} is no page path")
        if not isinstance(note, str) or not note.strip() or "\n" in note.strip():
            return StampError(path, f"the note of `{page}` must be one line of text")
        stamps.append(Stamp(page, date, note.strip(), path))
    return stamps


def review(after: Mapping[str, str], before: Mapping[str, str] | None = None) -> Review:
    """Judge the stamp files at HEAD (`after`, path -> text) against those at the merge base
    (`before`; None judges the files alone). A stamp is new when a file the merge base lacks
    holds it and no file there held its page, date and note, so an old stamp renamed,
    copied or spelled again never counts, nor one written into a file already there."""
    parsed = {path: parse_stamps(path, text) for path, text in sorted(after.items())}
    errors = tuple(p for p in parsed.values() if isinstance(p, StampError))
    stamps = tuple(s for p in parsed.values() if not isinstance(p, StampError) for s in p)
    if before is None:
        return Review(errors, stamps)
    held: dict[tuple[str, str, str], str] = {}
    for path, text in sorted(before.items()):
        got = parsed[path] if after.get(path) == text else parse_stamps(path, text)
        if not isinstance(got, StampError):
            for s in got:
                held.setdefault(_key(s), path)
    new: list[Stamp] = []
    void: list[tuple[Stamp, str]] = []
    for path, got in parsed.items():
        if isinstance(got, StampError) or after[path] == before.get(path):
            continue
        for s in got:
            if (old := held.get(_key(s))) is not None:
                void.append((s, _ALREADY.format(page=s.page, file=path, old=old)))
            elif path in before:
                void.append((s, _WRITTEN.format(page=s.page, file=path)))
            else:
                new.append(s)
    return Review(errors, stamps, tuple(new), tuple(void), mixed(before, after))


_ALREADY = (
    "the stamp for {page} in {file} was already there at the merge base, in {old}: "
    "a stamp counts only when it is new, so give it a note that names this change"
)
_WRITTEN = (
    "the stamp for {page} is written into {file}, which was already there at the merge base: "
    "put it in a file .docs-reviews/ does not hold yet (the branch slug, with a suffix such "
    "as -2 when that file exists)"
)


def mixed(before: Mapping[str, str], after: Mapping[str, str]) -> Mix | None:
    """The stamp files a change deleted or renamed and those it added, when it did both."""
    gone = tuple(sorted(set(before) - set(after)))
    added = tuple(sorted(set(after) - set(before)))
    return (gone, added) if gone and added else None


def latest(pages: Sequence[Page], stamps: Iterable[Stamp]) -> dict[str, Stamp | None]:
    """Each page's latest stamp, from the stamp files and the page's own `reviewed` line (a
    stamp whose `file` is the page), None with neither (R9). By date; on one date the later
    file name wins, and a file wins over the page's line, so every machine gives one answer."""
    out: dict[str, Stamp | None] = {}
    for page in pages:
        out[page.path] = None
        if page.reviewed is not None:
            date, _, note = page.reviewed.partition(" ")
            out[page.path] = Stamp(page.path, date, note, page.path)
    for s in stamps:
        if s.page in out and ((held := out[s.page]) is None or _order(s) > _order(held)):
            out[s.page] = s
    return out


def _order(stamp: Stamp) -> tuple[str, bool, str]:
    return stamp.date, stamp.file != stamp.page, stamp.file


def _key(stamp: Stamp) -> tuple[str, str, str]:
    return stamp.page, stamp.date, stamp.note


def _date(value: object) -> str | None:
    if isinstance(value, datetime.datetime):
        return None
    if isinstance(value, datetime.date):
        return value.isoformat()
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value.strip()):
        return None
    try:
        return datetime.date.fromisoformat(value.strip()).isoformat()
    except ValueError:
        return None


def _reason(error: yaml.YAMLError) -> str:
    if isinstance(error, yaml.MarkedYAMLError) and error.problem:
        mark = error.problem_mark
        return error.problem + (f" (line {mark.line + 1})" if mark is not None else "")
    return str(error).strip().splitlines()[0] if str(error).strip() else type(error).__name__
