"""The human-readable epic index and its single machine-readable line (R13), with the
relationships it may disclose (spec 2026-12-batch-epic-relationships R9, R10)."""

from __future__ import annotations

import base64
import binascii
import difflib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from fr.epic.links import Disclosed
from fr.epic.model import (
    BARE_ISSUE_RE,
    REPO_ISSUE_RE,
    Epic,
    Relationship,
    SubFeature,
    brief_first_paragraph,
    needs_cycle,
)
from fr.forge_body import replace_hidden
from fr.issue_relations import QualifiedIssue

_RESERVED = re.compile(r"<!--\s*/?fr-epic\b", re.IGNORECASE)
_CONTROL = re.compile(r"<!--\s*/?fr[-:]", re.IGNORECASE)
_SUB_ID = re.compile(r"S[1-9][0-9]*")
_LINK_ID = re.compile(r"L[1-9][0-9]*")
_ISSUE = re.compile(r"#[1-9][0-9]*")
_LINK_KEYS = frozenset({"id", "kind", "from", "binding", "epic", "child", "issue"})
_OPEN = re.compile(r"<!-- fr-epic:([^\s/:#<>]+) -->")
_CLOSE = "<!-- /fr-epic -->"
_DATA = re.compile(r"<!-- fr-epic-data: ([A-Za-z0-9+/=]+) -->")


class IndexBlockError(ValueError):
    """The body cannot safely be treated as an fr-owned index."""


@dataclass(frozen=True)
class SubFeatureData:
    id: str
    issue: str | None
    needs: tuple[str, ...]


@dataclass(frozen=True)
class LinkData:
    """One row of a chart's Relationships as its index shows it: for a target chart with a
    parent issue, that issue (`epic`), the child the row names and the child's issue; for a
    `related` issue, `issue` alone; for any other target, nothing (R9)."""

    id: str
    kind: str
    source: str | None
    """The `S<n>` of this chart the row is from (`from`), `None` for the whole chart."""
    binding: bool
    epic: str | None
    child: str | None
    issue: str | None

    @property
    def disclosed(self) -> bool:
        return self.epic is not None or self.issue is not None

    def payload(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "from": self.source,
            "binding": self.binding,
            "epic": self.epic,
            "child": self.child,
            "issue": self.issue,
        }

    def text(self, why: str) -> str:
        """The row as the index prints it: the same fields as `payload`, and its reason."""
        if self.epic is None:
            target = str(self.issue)
        elif self.child is None:
            target = self.epic
        else:
            target = f"{self.child} of {self.epic} ({self.issue or 'no issue yet'})"
        source = f"{self.source} " if self.source else ""
        binds = ""
        if self.kind == "needs":
            binds = " · prerequisite" if self.binding else " · suggestion"
        return f"- {self.id} · {source}{self.kind} {target}{binds}: {why}"


@dataclass(frozen=True)
class IndexData:
    slug: str
    sub_features: tuple[SubFeatureData, ...]
    links: tuple[LinkData, ...] = ()

    def payload(self) -> dict[str, Any]:
        """The decoded form of the machine line, as collected facts store it."""
        rows = [{"id": r.id, "issue": r.issue, "needs": list(r.needs)} for r in self.sub_features]
        out: dict[str, Any] = {"slug": self.slug, "sub_features": rows}
        if self.links:
            out["links"] = [link.payload() for link in self.links]
        return out


@dataclass(frozen=True)
class Behind:
    """A published index that is no render of the chart today, proved fr's own: the render of
    the saved chart of *commit*, or (no commit) of the chart today with an issue number a
    related chart held when it was published (spec 2026-12-batch-epic-relationships R11)."""

    commit: str | None = None

    @property
    def why(self) -> str:
        if self.commit is None:
            return "holds an older issue number of a related chart"
        return f"holds the saved chart of {self.commit[:12]}"


@dataclass(frozen=True)
class ParsedBlock:
    body: str
    data: IndexData
    start: int


def _mapping(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    mapping = dict(pairs)
    if len(mapping) != len(pairs):
        raise IndexBlockError("duplicate key in epic index")
    return mapping


def _decode(encoded: str, slug: str) -> IndexData:
    try:
        raw = base64.b64decode(encoded, validate=True)
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_mapping)
    except (binascii.Error, ValueError, RecursionError) as e:
        raise IndexBlockError(f"invalid fr-epic-data: {e}") from e
    return index_data(payload, slug)


def _issue(value: object, what: str) -> str:
    """*value*, an issue `#<n>` whose number can be read, or `IndexBlockError` naming *what*:
    a reader of the index converts the number."""
    if not isinstance(value, str) or not _ISSUE.fullmatch(value):
        raise IndexBlockError(f"invalid issue for {what}")
    try:
        int(value[1:])
    except ValueError as exc:
        raise IndexBlockError(f"unreadable issue number for {what}") from exc
    return value


def _link(item: object, children: Mapping[str, SubFeatureData]) -> LinkData:
    """One entry of `links`, with the null pattern its kind allows."""
    if not isinstance(item, dict) or item.keys() != _LINK_KEYS:
        raise IndexBlockError("invalid link fields")
    lid, kind, source, binding = item["id"], item["kind"], item["from"], item["binding"]
    epic, child, issue = item["epic"], item["child"], item["issue"]
    if not isinstance(lid, str) or not _LINK_ID.fullmatch(lid):
        raise IndexBlockError("invalid link id")
    if kind not in ("part-of", "needs", "related") or type(binding) is not bool:
        raise IndexBlockError(f"invalid kind or binding for {lid}")
    if source is not None and (not isinstance(source, str) or source not in children):
        raise IndexBlockError(f"{lid} is from no listed sub-feature")
    if child is not None and (not isinstance(child, str) or not _SUB_ID.fullmatch(child)):
        raise IndexBlockError(f"invalid target of {lid}")
    for value in (epic, issue):
        if value is not None:
            _issue(value, f"the target of {lid}")
    whole = epic is not None and child is None and issue is None
    one = epic is not None and child is not None
    hidden = epic is None and child is None and issue is None
    alone = epic is None and child is None and issue is not None
    legal = {
        "part-of": source is None and not binding and (whole or hidden),
        "needs": (one or hidden) if binding else (whole or one or hidden),
        "related": not binding and (whole or one or hidden or alone),
    }
    if not legal[kind] or (binding and source is None):
        raise IndexBlockError(f"invalid target of {lid}")
    return LinkData(lid, kind, source, binding, epic, child, issue)


def index_data(payload: object, slug: str, *, facts: bool = False) -> IndexData:
    """Validate decoded index data, including when a reader loads collected facts. A block
    holds `links` only when it has one (fr leaves the key out otherwise); the facts form
    (*facts*) always has the list, empty or not."""
    if not _OPEN.fullmatch(f"<!-- fr-epic:{slug} -->") or slug.startswith("."):
        raise IndexBlockError("invalid epic index slug")
    keys = {"slug", "sub_features"}
    if not isinstance(payload, dict) or payload.keys() not in (keys, keys | {"links"}):
        raise IndexBlockError("invalid fr-epic-data fields")
    if payload["slug"] != slug or not isinstance(payload["sub_features"], list):
        raise IndexBlockError("invalid fr-epic-data slug or sub_features")
    rows: dict[str, SubFeatureData] = {}
    issues: set[str] = set()
    for item in payload["sub_features"]:
        if not isinstance(item, dict) or item.keys() != {"id", "issue", "needs"}:
            raise IndexBlockError("invalid sub-feature fields")
        sid, issue, needs = item["id"], item["issue"], item["needs"]
        if not isinstance(sid, str) or not _SUB_ID.fullmatch(sid) or sid in rows:
            raise IndexBlockError("invalid or duplicate sub-feature id")
        if issue is not None:
            if _issue(issue, sid) in issues:
                raise IndexBlockError(f"duplicate issue for {sid}")
            issues.add(issue)
        if not isinstance(needs, list) or not all(isinstance(n, str) for n in needs):
            raise IndexBlockError(f"invalid needs for {sid}")
        rows[sid] = SubFeatureData(sid, issue, tuple(needs))
    for row in rows.values():
        if any(n not in rows for n in row.needs):
            raise IndexBlockError(f"unknown dependency for {row.id}")
    if needs_cycle(SubFeature(r.id, "", r.issue, r.needs, "") for r in rows.values()):
        raise IndexBlockError("dependency cycle in epic index")
    links = payload.get("links", [])
    if not isinstance(links, list) or (not links and "links" in payload and not facts):
        raise IndexBlockError("invalid or empty links")
    found = tuple(_link(item, rows) for item in links)
    if len({link.id for link in found}) != len(found):
        raise IndexBlockError("duplicate link id")
    return IndexData(slug, tuple(rows.values()), found)


def find_index(text: str, slug: str | None = None) -> ParsedBlock | None:
    """Validate the entire marker stream, even after the first complete block."""
    markers = list(_RESERVED.finditer(text))
    if not markers:
        return None
    if len(markers) != 3:
        raise IndexBlockError("malformed index: expected one opening, data and closing marker")
    lines = []
    for match in markers:
        start = match.start()
        end = text.find("\n", start)
        if start and text[start - 1] != "\n":
            raise IndexBlockError("malformed index: marker not on its own line")
        lines.append(text[start : end if end >= 0 else None].removesuffix("\r"))
    opening = _OPEN.fullmatch(lines[0])
    data = _DATA.fullmatch(lines[1])
    if not opening or not data or lines[2] != _CLOSE:
        raise IndexBlockError("malformed epic index delimiters or data line")
    name = opening[1]
    if name.startswith(".") or (slug is not None and name != slug):
        raise IndexBlockError(f"unexpected epic slug {name!r}")
    start = markers[0].start()
    block = text[start : markers[-1].start() + len(_CLOSE)]
    return ParsedBlock(block, _decode(data[1], name), start)


def _links(
    rows: tuple[Relationship, ...], disclosure: Mapping[str, Disclosed], repo: str
) -> list[LinkData]:
    """Each row as the index may show it: its target chart's numbers from *disclosure*, a
    `related` issue from its own To cell, any other target undisclosed."""
    found = []
    for row in rows:
        issue = epic = child = None
        if BARE_ISSUE_RE.match(row.target) or REPO_ISSUE_RE.match(row.target):
            issue = f"#{QualifiedIssue.parse(row.target, repo=repo).number}"
        elif (told := disclosure.get(row.id)) is not None:
            epic, child, issue = told.epic, told.child, told.issue
        found.append(LinkData(row.id, row.kind, row.source, row.binding, epic, child, issue))
    return found


def _relationships(rows: tuple[Relationship, ...], links: list[LinkData]) -> list[str]:
    """The Relationships section: each disclosed row, then one count of the others."""
    shown = [link.text(row.why) for row, link in zip(rows, links, strict=True) if link.disclosed]
    hidden = [link for link in links if not link.disclosed]
    if hidden:
        bound = sum(link.binding for link in hidden)
        count = f"- {len(hidden)} relationship{'s' * (len(hidden) > 1)} to charts with no issue"
        if bound:
            count += f", {bound} of them {'a prerequisite' if bound == 1 else 'prerequisites'}"
        shown.append(count)
    return shown


def render_index(
    epic: Epic,
    slug: str,
    file_link: str,
    *,
    repo: str,
    disclosure: Mapping[str, Disclosed] | None = None,
) -> str:
    """Render a validated epic with same-repo issues in one canonical spelling. *disclosure*:
    what the index may say of each row's target chart (`fr.epic.links.disclosure`); a row it
    leaves out is counted, never named."""
    from fr.debt.render import redact

    if not _OPEN.fullmatch(f"<!-- fr-epic:{slug} -->") or slug.startswith("."):
        raise IndexBlockError("invalid epic slug")
    if not file_link or "\n" in file_link or "\r" in file_link:
        raise IndexBlockError("invalid epic file link")
    lines = [brief_first_paragraph(epic), "", f"[{epic.title or slug}]({file_link})"]

    def section(name: str, items: list[str]) -> None:
        lines.extend(["", f"**{name}**", "", *(items or ["_(none)_"])])

    section("Decisions", [f"- {d.id}: {d.text}" for d in epic.decisions])
    members = []
    rows = []
    assigned: set[int] = set()
    if epic.issue:
        assigned.add(QualifiedIssue.parse(epic.issue, repo=repo).number)
    for sf in epic.sub_features:
        if not _SUB_ID.fullmatch(sf.id):
            raise IndexBlockError("invalid sub-feature id")
        issue = None
        if sf.issue is not None:
            number = QualifiedIssue.parse(sf.issue, repo=repo).number
            if number in assigned:
                raise IndexBlockError(f"duplicate or self-linked issue #{number}")
            assigned.add(number)
            issue = f"#{number}"
        members.append(SubFeatureData(sf.id, issue, sf.needs))
        needs = f" · needs: {', '.join(sf.needs)}" if sf.needs else ""
        rows.append(f"- {sf.id} · {sf.slug} · {issue or '—'}{needs}: {sf.builds}")
    section("Sub-features", rows)
    questions = []
    for q in epic.open_questions:
        blocks = f" (blocks: {', '.join(q.blocks)})" if q.blocks else ""
        questions.append(f"- {q.id}: {q.question}{blocks}")
    section("Open questions", questions)
    links = _links(epic.relationships, disclosure or {}, repo)
    if links:
        section("Relationships", _relationships(epic.relationships, links))
    section("Non-goals", [epic.sections.get("Non-goals", "").strip() or "_(none)_"])
    human = "\n".join(lines)
    if _CONTROL.search(human):
        raise IndexBlockError("reserved marker in authored epic content")
    if redact(human) != human:
        raise IndexBlockError("remove credentials or private paths from epic content")
    data = IndexData(slug, tuple(members), tuple(links)).payload()
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    encoded = base64.b64encode(raw.encode()).decode("ascii")
    return f"<!-- fr-epic:{slug} -->\n{human}\n\n<!-- fr-epic-data: {encoded} -->\n{_CLOSE}"


def _lf(text: str) -> str:
    return text.replace("\r\n", "\n")


def _diff(expected: str, actual: str) -> str:
    from fr.debt.render import redact

    # Redact whole display copies: a token's value can be on the next line.
    keep = frozenset("\n")
    before = replace_hidden(redact(expected), "?", keep)
    after = replace_hidden(redact(actual), "?", keep)
    if before == after:
        return "[difference in redacted content]"
    lines = difflib.unified_diff(
        before.split("\n"), after.split("\n"), fromfile="expected", tofile="current", lineterm=""
    )
    shown: list[str] = []
    remaining = 1800
    for line in lines:
        if len(shown) == 40 or len(line) > remaining:
            shown.extend([line[:remaining] if len(shown) < 40 else "", "[diff truncated]"])
            break
        shown.append(line)
        remaining -= len(line)
    return "\n".join(shown)


def check_index(
    text: str,
    slug: str,
    checkout: str,
    authoritative: str | None = None,
    *,
    closed: bool = False,
) -> str | None:
    """Online check: absence is not a match. Only publication may initialize."""
    current = find_index(text, slug)
    if current is None:
        return f"missing index for {slug}"
    if closed and _drift(current, slug, checkout, authoritative):
        return (
            "the index differs from the chart of this closed epic, and fr publishes no closed "
            "epic again; compare them yourself:\n" + _diff(checkout, _lf(current.body))
        )
    return _drift(current, slug, checkout, authoritative)


def _drift(current: ParsedBlock, slug: str, checkout: str, authoritative: str | None) -> str | None:
    actual = _lf(current.body)
    if actual == checkout or (authoritative is not None and actual == authoritative):
        return None
    related = (
        ", a chart it names changed an issue number or lost the child a row names"
        if current.data.links
        else ""
    )
    return (
        "reconcile the changed epic index before publishing. It matches no saved version of "
        "this chart: edited outside fr, never committed here, published by another fr "
        "version, or its link changed (chart moved, repository or default branch renamed)"
        f"{related}. "
        "Move wanted edits into the chart, then replace the block with "
        f"`fr epic render {slug}`:\n" + _diff(checkout, actual)
    )


def patch_index(
    text: str, slug: str, checkout: str, *, authoritative: str | None, observed: str | None
) -> str:
    """Re-read the owned span just before writing. Retain all fresh outside text."""
    current = find_index(text, slug)
    if (current.body if current else None) != observed:
        raise IndexBlockError("epic index disappeared or changed since preview")
    if current is None:
        separator = "" if not text else "\n" if text.endswith("\n") else "\n\n"
        return text + separator + checkout
    if _lf(current.body) == checkout:
        return text
    drift = _drift(current, slug, checkout, authoritative)
    if drift:
        raise IndexBlockError(drift)
    return text[: current.start] + checkout + text[current.start + len(current.body) :]
