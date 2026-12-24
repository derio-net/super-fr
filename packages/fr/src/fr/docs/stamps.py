"""Review stamps in their own files (spec 2026-12-batch-reviewed-note-conflicts R1, R2, R5, R6).

A pull request that leaves a page true says so in one file of its own,
`.docs-reviews/<name>.yaml`, so two pull requests add two files and never conflict. Pure:
file texts come in, stamps and errors go out. Whoever opens a pull request writes the file,
so it is read as a foreign text (`fr.yamlio.load_foreign`).
"""

from __future__ import annotations

import datetime
import math
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import yaml

from fr.docs.model import Page
from fr.yamlio import StrictLoader, load_foreign

STAMPS_DIR = ".docs-reviews"
_KEYS = ("reviewed", "pages")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_QUOTE = "put a page path or a note that holds ` #` or `: ` in double quotes"


_CUT = "a text is cut off at ` #`"
_COMMENT = re.compile(r"[ \t]*(?:\r?\n[ \t\r\n]*)?#")


class _StampLoader(StrictLoader):
    """`StrictLoader` that refuses two more things, before anything is built. A key that is
    no text: integers can be chosen to collide in a dict. An unquoted text cut off by a
    comment: YAML would read `still true after #12 did x` as `still true after` and say
    nothing. A comment on a line of its own cuts a text only when it is indented deeper than
    the text's key, where the text would go on."""

    def __init__(self, stream: Any) -> None:
        super().__init__(stream)
        self._columns: dict[int, float] = {}  # by node, for the file: aliases share theirs

    def compose_mapping_node(self, anchor: Any) -> yaml.MappingNode:
        node = super().compose_mapping_node(anchor)
        for key, value in node.value:
            text = isinstance(key, yaml.ScalarNode)
            if not (text and key.tag.endswith(":str")):
                kind = key.tag.rpartition(":")[2] if text else f"a {key.id}"
                raise yaml.composer.ComposerError(
                    None, None, f"a key is no text but {kind}", key.start_mark
                )
            if id(value) not in self._columns:
                self._columns[id(value)] = _comment_column(value)
            if self._columns[id(value)] > key.start_mark.column:
                raise yaml.composer.ComposerError(None, None, _CUT, value.end_mark)
        return node


def _comment_column(node: Any) -> float:
    """Where the comment after unquoted text *node* starts: its column on a line of its own,
    infinity on the text's line, -1 with none and for any other node."""
    if not (isinstance(node, yaml.ScalarNode) and node.style is None):
        return -1
    if not node.tag.endswith(":str"):
        return -1
    buffer, pointer = node.end_mark.buffer or "", node.end_mark.pointer
    found = _COMMENT.match(buffer, pointer)
    if found is None:
        return -1
    line = buffer.rfind("\n", pointer, found.end())
    return math.inf if line < 0 else found.end() - line - 2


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


Files = Mapping[str, str | StampError]
"""Stamp file path -> its text, or why its reader took none of it."""
MAX_BYTES = 256 * 1024
"""The largest stamp file fr reads: thousands of pages, asked before its content is."""


def no_file(path: str) -> StampError:
    return StampError(path, "is no readable regular file")


def too_large(path: str) -> StampError:
    return StampError(path, f"is larger than {MAX_BYTES // 1024} KiB")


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
        data = load_foreign(text, _StampLoader)
    except yaml.YAMLError as e:
        return StampError(path, f"unreadable YAML: {_reason(e)}")
    if not isinstance(data, dict):
        return StampError(path, "is not a mapping of `reviewed` and `pages`")
    for key in data:
        if key not in _KEYS:
            return StampError(path, f"unknown key `{shown(key)}` (a stamp file holds only {_KEYS})")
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
        if not page.strip() or _unprintable(page):
            return StampError(path, f"`pages` key `{shown(page)}` is no page path")
        if not isinstance(note, str) or not note.strip():
            return StampError(path, f"the note of `{page}` must be one line of text; {_QUOTE}")
        if _unprintable(note.strip()):
            return StampError(
                path,
                f"the note of `{page}` must be one line of text: it holds a line break, a tab or "
                "another control character",
            )
        stamps.append(Stamp(page, date, note.strip(), path))
    return stamps


def _read(path: str, text: str | StampError) -> list[Stamp] | StampError:
    if _unprintable(path):
        return StampError(ascii(path), "the file name holds a control character")
    return text if isinstance(text, StampError) else parse_stamps(path, text)


def review(after: Files, before: Files | None = None) -> Review:
    """Judge the stamp files at HEAD (`after`) against those at the merge base (`before`;
    None judges the files alone). A stamp is new when a file the merge base lacks
    holds it and no file there held its page, date and note, so an old stamp renamed,
    copied or spelled again never counts, nor one written into a file already there."""
    parsed = {path: _read(path, after[path]) for path in sorted(after)}
    errors = tuple(p for p in parsed.values() if isinstance(p, StampError))
    stamps = tuple(s for p in parsed.values() if not isinstance(p, StampError) for s in p)
    if before is None:
        return Review(errors, stamps)
    held: dict[tuple[str, str, str], str] = {}
    for path in sorted(before):
        same = path in after and after[path] == before[path]
        got = parsed[path] if same else _read(path, before[path])
        if not isinstance(got, StampError):
            for s in got:
                held.setdefault(_key(s), path)
    new: list[Stamp] = []
    void: list[tuple[Stamp, str]] = []
    for path, got in parsed.items():
        if isinstance(got, StampError) or after[path] == before.get(path):
            continue
        for s in got:
            if path in before:
                void.append((s, _WRITTEN.format(page=s.page, file=path)))
            elif (old := held.get(_key(s))) is not None:
                void.append((s, _ALREADY.format(page=s.page, file=path, old=old)))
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


def mixed(before: Files, after: Files) -> Mix | None:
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


def _unprintable(text: str) -> bool:
    """Whether `text` holds a line break, another control character or a lone surrogate."""
    return any(unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") for c in text)


def shown(text: str) -> str:
    """`text`, escaped when it would break the line or move the terminal it is printed on."""
    return ascii(text) if _unprintable(text) else text


_SYNTAX = (yaml.scanner.ScannerError, yaml.parser.ParserError)


def _reason(error: yaml.YAMLError) -> str:
    if isinstance(error, yaml.MarkedYAMLError) and error.problem:
        mark = error.problem_mark
        line = f" (line {mark.line + 1})" if mark is not None else ""
        helps = error.problem == _CUT or isinstance(error, _SYNTAX)
        return f"{shown(error.problem)}{line}" + (f"; {_QUOTE}" if helps else "")
    lines = str(error).strip().splitlines()
    return shown(lines[0]) if lines else type(error).__name__
