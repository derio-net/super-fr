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

CONFIG_FILE: Final = re.compile(r"(?<![\w./\-])\.fr/[\w.\-/]*")
"""A path in the configuration space (R6)."""

COMMIT: Final = re.compile(
    r"(?i:\bgit\s+(?:add|commit)\b"
    r"|\bcommit\s+(?:it|them|both|the|this|these|those|your|each|every|all)\b"
    r"|\bcommit\s+[`.])"
)
"""Telling the reader to add or commit a file (R6): `git add`, `git commit`, or "commit"
used as a verb with its object ("commit it", "commit `.fr/x`"), never the noun ("at the
built commit", "a commit that nothing pushes")."""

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
_QUOTE = re.compile(r"^ {0,3}>")
_FENCE_COMMENT = ("#", "//", "<!--")


@dataclass
class _Unit:
    kind: str  # paragraph | item | row | quote | fence
    headings: str
    introducer: _Unit | None
    lines: list[tuple[int, str]] = field(default_factory=list)
    block: int = 0
    """Units of one list share a block (R6); every other unit is a block of its own."""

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
        if self.kind == "fence":  # a fence is qualified when its lead-in is
            return self.introducer.qualified()
        return self.introducer.names_qualifier()


def placement_findings(
    page: str, text: str, placement: str, tracked: Sequence[str]
) -> list[Finding]:
    """`placement` findings for *page* in a repo on *placement*; none under `repo` (R7)."""
    if placement == REPO:
        return []
    own = {r for r in REPO_ROOTS if any(t.startswith(f"{r}/") for t in tracked)}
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
                    f"{page}:{line}: names {path}, which exists only under the repo "
                    f"placement; this repo is {placement}. Fix: "
                    + FIXES.format(unit=_NOUN[unit.kind], placement=placement),
                )
    for line, path in _uncommitted_config(units):
        add(
            line,
            path,
            f"{page}:{line}: tells the reader to commit {path} without saying which "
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
        body = "\n".join(t for _, t in lines)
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


def _blanked(lines: list[str]) -> list[str]:
    """*lines* with the front matter and every HTML comment outside a fence blanked, each
    blanked line kept as an empty one (R7)."""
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
            start = rest.find("<!--")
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
    the paragraph before its list or table, or the unit before its fence."""
    units: list[_Unit] = []
    chain: list[tuple[int, str]] = []
    current: _Unit | None = None  # the unit a following line may continue
    last: _Unit | None = None  # the last unit since the last heading
    list_intro: _Unit | None = None
    list_block: int | None = None  # the block of the list in progress, None outside one
    blank = False
    fence: str | None = None
    blocks = 0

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
        return last if last is not None and last.kind in ("paragraph", "item") else None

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
        if heading is not None:
            level = len(heading["level"])
            chain = [h for h in chain if h[0] < level] + [(level, heading["text"] or "")]
            current = last = None
            list_intro = list_block = None
            blank = False
            continue
        if _RULE.match(line):
            current = None
            list_intro = list_block = None
            blank = False
            continue
        indented = len(line) - len(line.lstrip()) >= 2
        opened = _FENCE.match(line)
        if opened is not None:
            introducer = last if last is not None and last.kind != "fence" else None
            if not (list_block is not None and indented):
                list_intro = list_block = None
            start("fence", introducer).lines.append((number, line))
            fence = opened["mark"]
            blank = False
            continue
        if _ROW.match(line):
            if current is not None and current.kind == "row" and not blank:
                row = start("row", current.introducer, current.block)
            else:
                row = start("row", lead_in())
            row.lines.append((number, line))
            list_intro = list_block = None
        elif _QUOTE.match(line):
            if current is not None and current.kind == "quote" and not blank:
                current.lines.append((number, line))
            else:
                start("quote", None).lines.append((number, line))
                list_intro = list_block = None
        elif _ITEM.match(line):
            if list_block is None:
                list_intro = lead_in()
                blocks += 1
                list_block = blocks
            start("item", list_intro, list_block).lines.append((number, line))
        elif current is not None and not blank and current.kind in ("paragraph", "item", "quote"):
            current.lines.append((number, line))
        elif current is not None and current.kind == "item" and blank and indented:
            current.lines.append((number, line))
        else:
            start("paragraph", None).lines.append((number, line))
            list_intro = list_block = None
        blank = False
    return units
