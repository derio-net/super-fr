"""The human-readable epic index and its single machine-readable line (R13)."""

from __future__ import annotations

import base64
import binascii
import difflib
import json
import re
from dataclasses import dataclass
from typing import Any

from fr.epic.model import Epic, SubFeature, brief_first_paragraph, needs_cycle
from fr.forge_body import replace_hidden
from fr.issue_relations import QualifiedIssue

_RESERVED = re.compile(r"<!--\s*/?fr-epic\b", re.IGNORECASE)
_CONTROL = re.compile(r"<!--\s*/?fr[-:]", re.IGNORECASE)
_SUB_ID = re.compile(r"S[1-9][0-9]*")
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
class IndexData:
    slug: str
    sub_features: tuple[SubFeatureData, ...]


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


def index_data(payload: object, slug: str) -> IndexData:
    """Validate decoded index data, including when a reader loads collected facts."""
    if not _OPEN.fullmatch(f"<!-- fr-epic:{slug} -->") or slug.startswith("."):
        raise IndexBlockError("invalid epic index slug")
    if not isinstance(payload, dict) or payload.keys() != {"slug", "sub_features"}:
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
            if (
                not isinstance(issue, str)
                or not re.fullmatch(r"#[1-9][0-9]*", issue)
                or issue in issues
            ):
                raise IndexBlockError(f"invalid or duplicate issue for {sid}")
            try:
                int(issue[1:])
            except ValueError as exc:
                raise IndexBlockError(f"unreadable issue number for {sid}") from exc
            issues.add(issue)
        if not isinstance(needs, list) or not all(isinstance(n, str) for n in needs):
            raise IndexBlockError(f"invalid needs for {sid}")
        rows[sid] = SubFeatureData(sid, issue, tuple(needs))
    for row in rows.values():
        if any(n not in rows for n in row.needs):
            raise IndexBlockError(f"unknown dependency for {row.id}")
    if needs_cycle(SubFeature(r.id, "", r.issue, r.needs, "") for r in rows.values()):
        raise IndexBlockError("dependency cycle in epic index")
    return IndexData(slug, tuple(rows.values()))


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


def render_index(epic: Epic, slug: str, file_link: str, *, repo: str) -> str:
    """Render a validated epic with same-repo issues in one canonical spelling."""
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
        members.append({"id": sf.id, "issue": issue, "needs": sf.needs})
        needs = f" · needs: {', '.join(sf.needs)}" if sf.needs else ""
        rows.append(f"- {sf.id} · {sf.slug} · {issue or '—'}{needs}: {sf.builds}")
    section("Sub-features", rows)
    questions = []
    for q in epic.open_questions:
        blocks = f" (blocks: {', '.join(q.blocks)})" if q.blocks else ""
        questions.append(f"- {q.id}: {q.question}{blocks}")
    section("Open questions", questions)
    section("Non-goals", [epic.sections.get("Non-goals", "").strip() or "_(none)_"])
    human = "\n".join(lines)
    if _CONTROL.search(human):
        raise IndexBlockError("reserved marker in authored epic content")
    if redact(human) != human:
        raise IndexBlockError("remove credentials or private paths from epic content")
    raw = json.dumps(
        {"slug": slug, "sub_features": members}, ensure_ascii=False, separators=(",", ":")
    )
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
    if closed and _drift(current.body, slug, checkout, authoritative):
        return (
            "the index differs from the chart of this closed epic, and fr publishes no closed "
            "epic again; compare them yourself:\n" + _diff(checkout, _lf(current.body))
        )
    return _drift(current.body, slug, checkout, authoritative)


def _drift(body: str, slug: str, checkout: str, authoritative: str | None) -> str | None:
    actual = _lf(body)
    if actual == checkout or (authoritative is not None and actual == authoritative):
        return None
    return (
        "reconcile the changed epic index before publishing. It matches no saved version of "
        "this chart: edited outside fr, never committed here, published by another fr "
        "version, or its link changed (chart moved, repository or default branch renamed). "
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
    drift = _drift(current.body, slug, checkout, authoritative)
    if drift:
        raise IndexBlockError(drift)
    return text[: current.start] + checkout + text[current.start + len(current.body) :]
