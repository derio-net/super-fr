"""The `placement` finding (spec 2026-12-docs-placement-accuracy R5-R7).

Pure: a page's text, the repo's placement and the tracked paths in, findings out; no git
and no filesystem. Under `repo` nothing is reported, since the `repo` layout is the truth
there. Under quiet and stealth a page that names a path below one of fr's `repo`-layout
roots (`REPO_ROOTS`: the artifact root, the old root and the acceptance root) in a unit
that does not say which placement it means misleads a reader of that repo (R5), and so does
a block that tells the reader to commit a `.fr/` configuration file without saying which
configuration space holds it (R6).

The page is read as Markdown units: a paragraph, one list item with its continuation lines,
one table row, a block quote, a fenced code block. Front matter and HTML comments outside
fences are blanked line for line first, so blocks split as in the source and every line
number is the source file's (R7).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final

from fr.artifacts.paths import (
    ARTIFACT_ROOT,
    KIND_DIRS,
    OLD_ARTIFACT_ROOT,
    REPO,
    shell_name,
)
from fr.docs.check import Finding
from fr.docs.stamps import shown

KIND: Final = "placement"
"""The finding kind (`fr.docs.check.Finding.kind`)."""

REPO_ROOTS: Final = (ARTIFACT_ROOT, OLD_ARTIFACT_ROOT, KIND_DIRS["acceptance"])
"""fr's `repo`-layout roots: under quiet and stealth none of them holds fr's artifacts."""

REPO_PATH: Final = re.compile(
    r"(?<![A-Za-z0-9\-._/])"
    rf"(?P<root>{'|'.join(re.escape(r) for r in REPO_ROOTS)})"
    r"(?=/|\.?(?![A-Za-z0-9_.\-]))"
    r"(?P<rest>/[^\s`'\"()\[\]{}|,;]*)?"
)
"""A path below a `repo`-layout root (R5): the root is followed by `/` or ends the path (a
sentence's full stop may follow), and no letter, digit, `-`, `.`, `_` or `/` comes before it,
so `docs/fr-writer-trust.md`, `docs/acceptance.md`, `mydocs/fr/x` and `site/docs/fr/x` are
other paths."""

PATHS_VARIABLES: Final = frozenset(
    {
        *(shell_name(kind) for kind in KIND_DIRS),
        "FR_PLACEMENT",
        "FR_ARTIFACT_ROOT",
        "FR_FEATURE",
        "FR_FEATURE_DIR",
        "FR_SPEC_FILE",
    }
)
"""The variables `fr settings paths --shell` prints that name a place (its
`paths_answers`)."""

QUALIFIER: Final = re.compile(
    r"(?i:`repo`|\bquiet\b|\bstealth\b|\bplacements?\b"
    r"|\bconfiguration\s+(?:space|branch)(?:e?s)?\b|\bfr-config\b|\bfr\s+settings\s+paths\b)"
    rf"|\b(?:{'|'.join(sorted(PATHS_VARIABLES))})\b"
)
"""What says which placement a unit means (R5): `repo` in backticks, quiet, stealth, the word
placement (so "repo placement" too), the configuration space or branch, `fr-config`,
`fr settings paths` or a variable that command prints."""

CONFIG_FILE: Final = re.compile(r"(?:(?<![\w./\-])\./|(?<![\w./\-]))\.fr/[\w.\-/]*")
"""A path in the configuration space (R6), spelled `.fr/<file>` or `./.fr/<file>`."""

COMMIT: Final = re.compile(
    r"\bgit\s+(?:add|commit)\b"
    r"|\bcommit\s+`?\.fr/"
    r"|(?:^\s*(?:[-*+]\s+|\d{1,9}[.)]\s+)?|[.:;!?]\s+|\b(?:then|and|to)\s+)commit\b",
    re.IGNORECASE | re.MULTILINE,
)
"""Telling the reader to add or commit a file (R6): `git add`, `git commit`, "commit
`.fr/x`", or "commit" in imperative position (opening a unit, a list item or a sentence, or
after then, and or to). The noun is never read: "at the built commit", "the commit it
makes", "rides the commit the queue builds". It is matched against one line per unit (a
unit's wrapped lines joined with spaces), so a noun that a wrap puts at a line start stays a
noun."""

FIXES: Final = (
    "say which placement it belongs to in this {unit} or a heading above it, or name where "
    "it lives under {placement} (`fr settings paths` prints it)"
)
"""The two fixes every finding names (R8)."""

_FENCE = re.compile(r"^\s*(?P<mark>`{3,}|~{3,})")
_HEADING = re.compile(r"^ {0,3}(?P<level>#{1,6})(?:\s+(?P<text>.*?))?\s*$")
_RULE = re.compile(r"^ {0,3}(?:(?:-\s*){3,}|(?:\*\s*){3,}|(?:_\s*){3,})$")
_ITEM = re.compile(r"^\s*(?:[-*+]|\d{1,9}[.)])(?:\s+|$)")
_ROW = re.compile(r"^\s*\|")
_DELIMITER = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?\s*$")
"""A table's delimiter row (`--- | ---`, `|:--|--:|`): it makes the line above a header."""
_SETEXT = re.compile(r"^ {0,3}(?P<mark>=+|-+)\s*$")
"""A setext underline: it makes the paragraph above a heading (level 1 for `=`, 2 for `-`)."""
_CODE_SPAN = re.compile(r"(`+)(?!`).*?(?<!`)\1(?!`)")
_QUOTE = re.compile(r"^ {0,3}>")
_FENCE_COMMENT = ("#", "//", "<!--")


@dataclass
class _Unit:
    kind: str  # paragraph | item | row | quote | fence
    headings: str
    introducer: _Unit | None
    lines: list[tuple[int, str]] = field(default_factory=list)
    block: int = 0
    """Units of one list (its nested lists and indented blocks included) share a block
    (R6); every other unit is a block of its own."""

    def text(self) -> str:
        return "\n".join(t for _, t in self.lines)

    def names_qualifier(self) -> bool:
        if self.kind == "fence":
            return any(
                QUALIFIER.search(t)
                for t in (t.strip() for _, t in self.lines[1:])
                if t.startswith(_FENCE_COMMENT)
            )
        return QUALIFIER.search(self.text()) is not None

    def qualified(self) -> bool:
        """R5: the unit itself, a heading above it, or what introduces it."""
        if self.names_qualifier() or QUALIFIER.search(self.headings):
            return True
        if self.introducer is None:
            return False
        if self.kind == "fence" or self.introducer.kind == "item":
            # a fence is qualified when its lead-in is; a nested list (or a block inside an
            # item) when the item that introduces it is, its own lead-in included
            return self.introducer.qualified()
        return self.introducer.names_qualifier()


@dataclass
class _Level:
    """One open list: its items' indent, what introduces it, and its latest item."""

    indent: int
    intro: _Unit | None
    item: _Unit | None = None


def tracked_roots(tracked: Sequence[str]) -> frozenset[str]:
    """The `REPO_ROOTS` under which the product tracks files: the repo's own content, never
    reported (R5). Read once per evaluation, whatever the number of pages."""
    return frozenset(r for r in REPO_ROOTS if any(t.startswith(f"{r}/") for t in tracked))


def placement_findings(page: str, text: str, placement: str, own: frozenset[str]) -> list[Finding]:
    """`placement` findings for *page* in a repo on *placement*; none under `repo` (R7).
    *own* is `tracked_roots` of the product's tracked files."""
    if placement == REPO:
        return []
    units = _units(_blanked(text.splitlines()))
    seen: set[tuple[int, str]] = set()
    out: list[tuple[int, str, str]] = []

    def add(line: int, path: str, message: str) -> None:
        if (line, path) not in seen:
            seen.add((line, path))
            out.append((line, path, message))

    for unit in units:
        if unit.qualified():
            continue
        for line, body in unit.lines:
            for hit in REPO_PATH.finditer(body):
                if hit["root"] in own:
                    continue
                path = hit[0].rstrip(".:")
                add(
                    line,
                    path,
                    f"{shown(page)}:{line}: names {shown(path)}, which exists only under the repo "
                    f"placement; this repo is {placement}. Fix: "
                    + FIXES.format(unit=_NOUN[unit.kind], placement=placement),
                )
    for line, path in _uncommitted_config(units):
        add(
            line,
            path,
            f"{shown(page)}:{line}: tells the reader to commit {shown(path)} without saying which "
            f"configuration space holds it; this repo is {placement}. Fix: "
            + FIXES.format(unit="block", placement=placement),
        )
    return [Finding(KIND, page, (path,), msg) for _, path, msg in sorted(out)]


_NOUN = {
    "paragraph": "paragraph",
    "item": "list item",
    "row": "table row",
    "quote": "block quote",
    "fence": "code block's lead-in",
}


def _uncommitted_config(units: list[_Unit]) -> list[tuple[int, str]]:
    """R6: each `.fr/` path a list, paragraph or fence names when that block tells the
    reader to add or commit a file and neither it nor its heading says which space."""
    blocks: dict[int, list[_Unit]] = {}
    for unit in units:
        if unit.kind in ("paragraph", "item", "fence"):
            blocks.setdefault(unit.block, []).append(unit)
    found: list[tuple[int, str]] = []
    for members in blocks.values():
        lines = [(n, t) for u in members for n, t in u.lines]
        body = "\n".join(
            u.text() if u.kind == "fence" else " ".join(t.strip() for _, t in u.lines)
            for u in members
        )
        if not COMMIT.search(body) or not CONFIG_FILE.search(body):
            continue
        first = members[0]
        if any(u.names_qualifier() for u in members) or QUALIFIER.search(first.headings):
            continue
        if first.introducer is not None and (
            first.introducer.qualified()
            if first.kind == "fence"
            else first.introducer.names_qualifier()
        ):
            continue
        found += [(n, hit[0].rstrip(".:")) for n, t in lines for hit in CONFIG_FILE.finditer(t)]
    return found


def _fence_closes(mark: str, line: str) -> bool:
    """A line of *mark*'s character alone, at least as long as *mark*."""
    stripped = line.strip()
    return len(stripped) >= len(mark) and set(stripped) == {mark[0]}


def _comment_start(text: str) -> int:
    """Where an HTML comment opens in *text*, or -1: a `<!--` inside an inline code span is
    text, never an opener (lens review l-errors-r1)."""
    spans = [m.span() for m in _CODE_SPAN.finditer(text)]
    for opener in re.finditer("<!--", text):
        if not any(a <= opener.start() < b for a, b in spans):
            return opener.start()
    return -1


def _blanked(lines: list[str]) -> list[str]:
    """*lines* with the front matter and every HTML comment outside a fence and outside a
    code span blanked, each blanked line kept as an empty one (R7)."""
    out = list(lines)
    if out and out[0].strip() == "---":
        end = next((i for i in range(1, len(out)) if out[i].strip() in ("---", "...")), None)
        if end is not None:
            out[: end + 1] = [""] * (end + 1)
    fence: str | None = None
    in_comment = False
    for i, line in enumerate(out):
        if fence is not None:
            if _fence_closes(fence, line):
                fence = None
            continue
        kept = ""
        rest = line
        while rest:
            if in_comment:
                end = rest.find("-->")
                if end < 0:
                    rest = ""
                    break
                rest = rest[end + 3 :]
                in_comment = False
                continue
            start = _comment_start(rest)
            if start < 0:
                kept += rest
                break
            kept += rest[:start]
            rest = rest[start + 4 :]
            in_comment = True
        out[i] = kept if kept.strip() else ""
        opened = _FENCE.match(out[i])
        if opened is not None and not in_comment:
            fence = opened["mark"]
    return out


def _units(lines: list[str]) -> list[_Unit]:
    """The Markdown units of *lines*, each with the headings above it and its introducer:
    the paragraph before its list or table, the item that opens a nested list or holds an
    indented block, or the unit before its fence. A list stays open across an indented
    fence, quote, table or continuation inside one of its items."""
    units: list[_Unit] = []
    chain: list[tuple[int, str]] = []
    current: _Unit | None = None  # the unit a following line may continue
    last: _Unit | None = None  # the last unit since the last heading or rule
    lists: list[_Level] = []  # the open lists, outermost first
    list_block = 0  # the block every unit of the open lists shares
    blank = False
    fence: str | None = None
    blocks = 0
    paragraph_lead: _Unit | None = None  # the lead-in of the paragraph in progress

    def start(kind: str, introducer: _Unit | None, block: int | None = None) -> _Unit:
        nonlocal current, last, blocks
        if block is None:
            blocks += 1
            block = blocks
        unit = _Unit(kind, " ".join(h for _, h in chain), introducer, block=block)
        units.append(unit)
        current = last = unit
        return unit

    def lead_in() -> _Unit | None:
        """Only a paragraph introduces a top-level list or table (R5)."""
        return last if last is not None and last.kind == "paragraph" else None

    def enclosing(indent: int) -> _Unit | None:
        """The deepest open item a line indented by *indent* sits inside."""
        for level in reversed(lists):
            if level.item is not None and level.indent < indent:
                return level.item
        return None

    for number, line in enumerate(lines, start=1):
        if fence is not None:
            assert current is not None
            current.lines.append((number, line))
            if _fence_closes(fence, line):
                fence = None
                current = None
            continue
        if not line.strip():
            blank = True
            if current is not None and current.kind in ("row", "quote", "paragraph"):
                current = None
            continue
        heading = _HEADING.match(line)
        setext = _SETEXT.match(line)
        if (
            heading is None
            and setext is not None
            and not blank
            and current is not None
            and current.kind == "paragraph"
            and units
            and units[-1] is current
        ):
            units.pop()  # the paragraph is the heading's text, not a unit
            heading_text = " ".join(t.strip() for _, t in current.lines)
            level = 1 if setext["mark"][0] == "=" else 2
            chain = [h for h in chain if h[0] < level] + [(level, heading_text)]
            current = last = None
            lists.clear()
            blank = False
            continue
        if heading is not None:
            level = len(heading["level"])
            chain = [h for h in chain if h[0] < level] + [(level, heading["text"] or "")]
            current = last = None
            lists.clear()
            blank = False
            continue
        if (
            _DELIMITER.match(line)
            and not blank
            and current is not None
            and current.kind == "paragraph"
            and len(current.lines) == 1
            and "|" in current.lines[0][1]
        ):
            current.kind = "row"  # a pipe-less table: its header row
            current.introducer = paragraph_lead
            start("row", paragraph_lead, current.block).lines.append((number, line))
            lists.clear()
            blank = False
            continue
        if _RULE.match(line):
            current = last = None
            lists.clear()
            blank = False
            continue
        indent = len(line) - len(line.lstrip())
        inner = enclosing(indent) if lists and indent >= 2 else None  # inside an open item
        lists_kept = inner is not None
        opened = _FENCE.match(line)
        if opened is not None:
            introducer = last if last is not None and last.kind != "fence" else None
            if not lists_kept:
                lists.clear()
            start("fence", introducer, list_block if lists_kept else None).lines.append(
                (number, line)
            )
            fence = opened["mark"]
            blank = False
            continue
        in_table = current is not None and current.kind == "row" and not blank
        if _ROW.match(line) or (in_table and "|" in line):
            if current is not None and current.kind == "row" and not blank:
                row = start("row", current.introducer, current.block)
            else:
                row = start("row", inner if lists_kept else lead_in())
            row.lines.append((number, line))
            if not lists_kept:
                lists.clear()
        elif _QUOTE.match(line):
            if current is not None and current.kind == "quote" and not blank:
                current.lines.append((number, line))
            else:
                start("quote", inner).lines.append((number, line))
                if not lists_kept:
                    lists.clear()
        elif _ITEM.match(line):
            if not lists:
                blocks += 1
                list_block = blocks
                lists.append(_Level(indent, lead_in()))
            elif indent > lists[-1].indent and lists[-1].item is not None:
                lists.append(_Level(indent, lists[-1].item))  # a nested list
            else:
                while len(lists) > 1 and lists[-1].indent > indent:
                    lists.pop()
            open_list = lists[-1]
            open_list.item = start("item", open_list.intro, list_block)
            open_list.item.lines.append((number, line))
        elif current is not None and not blank and current.kind in ("paragraph", "item", "quote"):
            current.lines.append((number, line))
        elif inner is not None:  # an indented continuation of an item, after a blank or a block
            inner.lines.append((number, line))
            current = last = inner
        else:
            paragraph_lead = lead_in()
            start("paragraph", None).lines.append((number, line))
            lists.clear()
        blank = False
    return units
