"""Review stamps in their own files (spec 2026-12-batch-reviewed-note-conflicts R1, R2, R5, R6).

A pull request that leaves a page true says so in one file of its own,
`.docs-reviews/<name>.yaml`, so two pull requests add two files and never conflict. Pure:
file texts come in, stamps and errors go out. Whoever opens a pull request writes the file,
so it is read as a foreign text (`fr.yamlio.load_foreign`).
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass

import yaml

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
