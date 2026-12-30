"""The epic file: front matter, sections and three tables (spec 2026-11-29-epics-architect
R2, Design A).

`parse_epic` records what the file holds and refuses only what its grammar cannot read
(no front matter, a front matter that is not a mapping, a table whose header is not the
fixed one, a row with the wrong number of cells). Every refusal that needs more than the
grammar (an id, a reference, a cycle, the order of sections) is the structure validator's,
`fr.artifacts.structure.validate_epic`, which reads the line numbers kept here.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final

import yaml

SECTIONS: Final = (
    "Brief",
    "Vocabulary",
    "Decisions",
    "Sub-features",
    "Open questions",
    "Non-goals",
)
"""The six `## ` sections of an epic, in the order R2 fixes."""

RELATIONSHIPS: Final = "Relationships"
"""The optional section between `Open questions` and `Non-goals` (spec
2026-12-batch-epic-relationships R1). A chart that holds it is at `fr_schema: 2`."""
ORDER: Final = (*SECTIONS[:5], RELATIONSHIPS, SECTIONS[5])
"""Every section an epic may hold, in file order."""
RELATIONSHIPS_SCHEMA: Final = 2

DECISION_HEADERS: Final = ("ID", "Decision", "Journal")
SUB_FEATURE_HEADERS: Final = ("ID", "Slug", "Issue", "Needs", "Builds")
OPEN_QUESTION_HEADERS: Final = ("ID", "Question", "Blocks")
RELATIONSHIP_HEADERS: Final = ("ID", "Kind", "From", "To", "Why", "Decision")
KINDS: Final = ("part-of", "needs", "related")

# One expression per reference form, shared by the structure validator, the engine and the
# logical grammar (`fr.acceptance.logical`).
SLUG: Final = r"[^/:#\s]+"
ID_RE: Final = {p: re.compile(rf"^{p}[1-9]\d*$") for p in ("D", "S", "Q", "L")}
BARE_ISSUE_RE: Final = re.compile(r"^#[1-9]\d*$")
REPO_ISSUE_RE: Final = re.compile(r"^(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#[1-9]\d*$")
EPIC_REF_RE: Final = re.compile(rf"^epic:(?P<slug>{SLUG})(?:#(?P<child>S[1-9]\d*))?$")
"""`epic:<slug>` or `epic:<slug>#S<n>`: a chart, or one child of it."""

# The same shape as `fr.artifacts.registry._FRONT_MATTER_RE`, defined here because the
# registry imports `fr.artifacts.structure` at load, which imports this module.
_FRONT_MATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
_CELL_SPLIT_RE = re.compile(r"(?<!\\)\|")
_DELIMITER_CELL_RE = re.compile(r"^:?-+:?$")


class EpicError(ValueError):
    """The file cannot be read as an epic. The message names the line where one is known."""


@dataclass(frozen=True)
class Decision:
    id: str
    text: str
    journal: str
    line: int = field(default=0, compare=False)


@dataclass(frozen=True)
class SubFeature:
    id: str
    slug: str
    issue: str | None
    needs: tuple[str, ...]
    builds: str
    line: int = field(default=0, compare=False)


@dataclass(frozen=True)
class OpenQuestion:
    id: str
    question: str
    blocks: tuple[str, ...]
    line: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Relationship:
    """One row of `## Relationships`: *source* is `None` for the whole chart, *decision*
    `None` for a suggestion."""

    id: str
    kind: str
    source: str | None
    target: str
    why: str
    decision: str | None
    line: int = field(default=0, compare=False)

    @property
    def binding(self) -> bool:
        """A prerequisite that holds work: any Decision cell, on a row that is neither
        `part-of` nor `related` (a malformed kind binds rather than frees)."""
        return self.decision is not None and self.kind not in ("part-of", "related")


@dataclass(frozen=True)
class Epic:
    schema: int | None
    issue: str | None
    title: str | None
    decisions: tuple[Decision, ...]
    sub_features: tuple[SubFeature, ...]
    open_questions: tuple[OpenQuestion, ...]
    sections: Mapping[str, str]
    """Each section's raw body, keyed by its heading (the first one, when repeated)."""
    section_order: tuple[str, ...]
    """Every `## ` heading, in file order, repeats included."""
    front_matter: Mapping[str, Any] = field(default_factory=dict, compare=False)
    title_line: int | None = field(default=None, compare=False)
    section_lines: Mapping[str, int] = field(default_factory=dict, compare=False)
    """The line of each section's heading (the first one, when repeated)."""
    heading_lines: tuple[int, ...] = field(default=(), compare=False)
    """The line of every `## ` heading, parallel to `section_order`."""
    relationships: tuple[Relationship, ...] = ()

    @property
    def holds_relationships(self) -> bool:
        """Whether the chart has the `## Relationships` section, which needs schema 2."""
        return RELATIONSHIPS in self.section_order


def _fenced(lines: list[str], first_line: int) -> Iterator[tuple[int, str, bool]]:
    """Each line with its index and whether it is a code fence or inside one. As in CommonMark,
    a backtick fence opens only with no backtick after it (else the line starts with a code
    span), and a fence closes only with a line of the character that opened it, at least as
    long and with nothing after it; a fence still open at the end is an `EpicError` naming its line
    (*first_line* is the file line of `lines[0]`): what it hides would be skipped silently."""
    opened: tuple[str, int] | None = None
    for index, line in enumerate(lines):
        m = _FENCE_RE.match(line)
        if m is None or (opened is None and m[1][0] == "`" and "`" in m[2]):
            yield index, line, opened is not None
            continue
        marker = m[1]
        if opened is None:
            opened = (marker, index)
        elif marker[0] == opened[0][0] and len(marker) >= len(opened[0]) and not m[2].strip():
            opened = None
        yield index, line, True
    if opened is not None:
        raise EpicError(
            f"line {first_line + opened[1]}: a code fence that is never closed "
            f"(close it with {opened[0]})"
        )


def _cells(line: str) -> list[str]:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return [c.strip().replace("\\|", "|") for c in _CELL_SPLIT_RE.split(body)]


def _table(
    body: str, headers: tuple[str, ...], first_line: int, section: str
) -> list[tuple[list[str], int]]:
    """The rows of the first table in a section body, each with its file line number. A table
    in a code fence is prose.

    *first_line* is the file line of the body's first line. A section with no table has
    no rows; a header other than *headers*, a missing delimiter line, one whose cell count
    is not the header's, a row with the wrong number of cells, or a table line after the
    table ended (a row split off by a blank line, a second table) is an `EpicError` naming
    the line: a row a reader sees and fr does not is never dropped silently.
    """
    walked = list(_fenced(body.splitlines(), first_line))
    lines = [line for _, line, _ in walked]
    start = next(
        (i for i, ln, fenced in walked if not fenced and ln.lstrip().startswith("|")), None
    )
    if start is None:
        return []
    head_no = first_line + start
    got = _cells(lines[start])
    if tuple(got) != headers:
        raise EpicError(
            f"line {head_no}: the {section} table's header must be "
            f"| {' | '.join(headers)} |, found | {' | '.join(got)} |"
        )
    delimiter = _cells(lines[start + 1]) if start + 1 < len(lines) else []
    if len(delimiter) != len(headers) or not all(_DELIMITER_CELL_RE.match(c) for c in delimiter):
        raise EpicError(
            f"line {head_no + 1}: the {section} table needs a delimiter line of "
            f"{len(headers)} cells"
        )
    rows: list[tuple[list[str], int]] = []
    ended = False
    for offset, line, fenced in walked[start + 2 :]:
        number = first_line + offset
        if fenced or not line.lstrip().startswith("|"):
            ended = True
            continue
        if ended:
            raise EpicError(
                f"line {number}: a table line after the {section} table ended "
                "(a section holds one table, its rows unbroken)"
            )
        cells = _cells(line)
        if len(cells) != len(headers):
            raise EpicError(
                f"line {number}: a {section} row needs {len(headers)} cells, found {len(cells)}"
            )
        rows.append((cells, number))
    return rows


def _refs(cell: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in cell.split(",") if part.strip())


def _front_matter(text: str) -> tuple[dict[str, Any], int]:
    """The front matter mapping and the number of lines it spans."""
    m = _FRONT_MATTER_RE.match(text)
    if m is None:
        raise EpicError("line 1: an epic starts with a `---` front matter block")
    try:
        data = yaml.safe_load(m.group(1))
    except Exception as e:  # YAML's constructors raise whatever they meet: a date that is none
        raise EpicError(f"line 1: the front matter is not valid YAML: {e}") from e
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise EpicError("line 1: the front matter must be a mapping")
    return data, m.group(0).count("\n")


def parse_epic(text: str) -> Epic:
    """Parse an epic file's text. Raises `EpicError` on what the grammar cannot read, and on a
    Relationships table a reader would skip: a second `## Relationships` section, or a table
    with its header under another heading (a misspelt one). A reader that runs no validator
    then refuses the chart instead of freeing a child that a binding row holds."""
    data, skip = _front_matter(text)
    lines = text.splitlines()
    title: str | None = None
    title_line: int | None = None
    order: list[str] = []
    bodies: dict[str, list[str]] = {}
    starts: dict[str, int] = {}
    heading_lines: dict[str, int] = {}
    every_heading: list[int] = []
    current: list[str] | None = None
    heading = ""  # the heading a line is under, "" above the first
    for offset, line, in_fence in _fenced(lines[skip:], skip + 1):
        number = skip + offset + 1
        if in_fence:
            pass
        elif line.startswith("## "):
            name = line[3:].strip()
            order.append(name)
            every_heading.append(number)
            heading = name
            if name == RELATIONSHIPS and name in bodies:
                raise EpicError(
                    f"line {number}: a second `## {RELATIONSHIPS}` section "
                    f"(the first is at line {heading_lines[name]}): a chart holds one"
                )
            if name in bodies:
                current = []  # a repeat: recorded in the order, its body dropped
            else:
                current = bodies.setdefault(name, [])
                starts[name] = number + 1
                heading_lines[name] = number
            continue
        elif line.startswith("# ") and title is None and not order:
            title, title_line = line[2:].strip(), number
            continue
        elif (
            heading != RELATIONSHIPS
            and line.lstrip().startswith("|")
            and tuple(_cells(line)) == RELATIONSHIP_HEADERS
        ):
            under = f"under `## {heading}`" if heading else "above the first section"
            raise EpicError(
                f"line {number}: a Relationships table {under}: it belongs in the one "
                f"`## {RELATIONSHIPS}` section, or fr skips its rows"
            )
        if current is not None:
            current.append(line)
    sections = {name: "\n".join(body) for name, body in bodies.items()}

    def rows(section: str, headers: tuple[str, ...]) -> list[tuple[list[str], int]]:
        if section not in sections:
            return []
        return _table(sections[section], headers, starts[section], section)

    decisions = tuple(Decision(c[0], c[1], c[2], n) for c, n in rows("Decisions", DECISION_HEADERS))
    sub_features = tuple(
        SubFeature(c[0], c[1], c[2] or None, _refs(c[3]), c[4], n)
        for c, n in rows("Sub-features", SUB_FEATURE_HEADERS)
    )
    questions = tuple(
        OpenQuestion(c[0], c[1], _refs(c[2]), n)
        for c, n in rows("Open questions", OPEN_QUESTION_HEADERS)
    )
    relationships = tuple(
        Relationship(c[0], c[1], c[2] or None, c[3], c[4], c[5] or None, n)
        for c, n in rows(RELATIONSHIPS, RELATIONSHIP_HEADERS)
    )

    schema = data.get("fr_schema")
    issue = data.get("issue")
    return Epic(
        schema=schema if isinstance(schema, int) and not isinstance(schema, bool) else None,
        issue=str(issue) if issue is not None else None,
        title=title,
        decisions=decisions,
        sub_features=sub_features,
        open_questions=questions,
        sections=MappingProxyType(sections),
        section_order=tuple(order),
        front_matter=MappingProxyType(data),
        title_line=title_line,
        section_lines=MappingProxyType(heading_lines),
        heading_lines=tuple(every_heading),
        relationships=relationships,
    )


def needs_cycle(sub_features: Iterable[SubFeature]) -> tuple[str, ...] | None:
    """The first `Needs` cycle among *sub_features*, as the ids walked with the first one
    repeated at the end (`("S1", "S2", "S1")`); `None` when there is none. A `Needs` entry
    naming no sub-feature here is ignored (the validator reports it on its own)."""
    needs = {sub.id: sub.needs for sub in sub_features}
    done: set[str] = set()
    for root in needs:
        if root in done:
            continue
        path: list[str] = [root]
        on_path = {root}
        frames = [iter(needs[root])]
        while frames:
            nxt = next(frames[-1], None)
            if nxt is None:
                frames.pop()
                finished = path.pop()
                on_path.discard(finished)
                done.add(finished)
                continue
            if nxt not in needs or nxt in done:
                continue
            if nxt in on_path:
                return (*path[path.index(nxt) :], nxt)
            path.append(nxt)
            on_path.add(nxt)
            frames.append(iter(needs[nxt]))
    return None


def brief_first_paragraph(epic: Epic) -> str:
    """The first paragraph under `## Brief`, its lines joined by newlines; `""` for none."""
    paragraph: list[str] = []
    for line in epic.sections.get("Brief", "").splitlines():
        if line.strip():
            paragraph.append(line.rstrip())
        elif paragraph:
            break
    return "\n".join(paragraph)
