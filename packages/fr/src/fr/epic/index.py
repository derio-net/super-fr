"""The bounded index block: render, extract, decode and patch
(spec 2026-11-29-epics-architect R13, plan 2026-12-epic-forge-2082 P1.T1).

The block runs from ``<!-- fr-epic:<slug> -->`` to ``<!-- /fr-epic -->`` on
their own lines. One ``<!-- fr-epic-data: <base64> -->`` machine line inside
carries the slug and sub-feature list as compact UTF-8 JSON encoded in
standard base64. All other body lines are human-readable text.

Reserved marker prefixes must not appear in any authored field (decisions,
sub-feature builds, questions, non-goals, brief): ``render_index`` refuses
them with ``ValueError``. ``extract_block`` raises ``IndexBlockError`` for a
partial block (open marker with no close). ``parse_block`` validates the data
payload (slug match, unique IDs, acyclic needs). ``patch_index`` replaces or
appends the block while preserving all surrounding bytes, and raises
``IndexBlockError`` if a previously *observed* block has disappeared.
``check_index`` returns a compact diff when the current block matches none of
the supplied renders, ``None`` when it matches any.
"""

from __future__ import annotations

import base64
import difflib
import json
from dataclasses import dataclass
from typing import Final

from fr.epic.model import Epic, brief_first_paragraph

# ---------------------------------------------------------------------------
# Marker constants
# ---------------------------------------------------------------------------

OPEN_PREFIX: Final = "<!-- fr-epic:"
OPEN_SUFFIX: Final = " -->"
CLOSE_MARKER: Final = "<!-- /fr-epic -->"
DATA_PREFIX: Final = "<!-- fr-epic-data: "
DATA_SUFFIX: Final = " -->"

# Strings whose presence in an authored field would break the block grammar
_RESERVED_PREFIXES: Final = (OPEN_PREFIX, "<!-- /fr-epic", DATA_PREFIX[:-1])


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class IndexBlockError(ValueError):
    """The index block is malformed, missing data, or has disappeared."""


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SubFeatureData:
    """The machine-readable slice of one sub-feature from the index data line."""

    id: str
    issue: str | None  # canonical same-repo reference (``#NNNN``) or None
    needs: tuple[str, ...]  # IDs of needed sub-features, in file order


@dataclass(frozen=True)
class IndexData:
    """The decoded payload of the ``fr-epic-data`` machine line."""

    slug: str
    sub_features: tuple[SubFeatureData, ...]


@dataclass(frozen=True)
class ParsedBlock:
    """An extracted, validated index block."""

    slug: str
    body: str  # the full block text from open marker to close marker inclusive
    data: IndexData


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _open_marker(slug: str) -> str:
    return f"{OPEN_PREFIX}{slug}{OPEN_SUFFIX}"


def _check_injection(value: str, field: str) -> None:
    """Raise ``ValueError`` if *value* contains any reserved marker prefix."""
    for m in _RESERVED_PREFIXES:
        if m in value:
            raise ValueError(
                f"reserved marker {m!r} found in {field}: "
                "marker injection through authored fields is not allowed"
            )


def _encode_data(slug: str, epic: Epic) -> str:
    """Encode the sub-feature list as compact base64 UTF-8 JSON."""
    payload = {
        "slug": slug,
        "sub_features": [
            {
                "id": sf.id,
                "issue": sf.issue,
                "needs": list(sf.needs),
            }
            for sf in epic.sub_features
        ],
    }
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    return base64.b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_data(encoded: str, slug: str) -> IndexData:
    """Decode and validate the base64 payload. Raises ``IndexBlockError`` on any fault."""
    try:
        raw = base64.b64decode(encoded.encode("ascii")).decode("utf-8")
        payload = json.loads(raw)
    except Exception as e:  # noqa: BLE001
        raise IndexBlockError(f"bad fr-epic-data encoding: {e}") from e
    if not isinstance(payload, dict):
        raise IndexBlockError("fr-epic-data payload is not a mapping")
    got_slug = payload.get("slug")
    if got_slug != slug:
        raise IndexBlockError(
            f"fr-epic-data slug {got_slug!r} does not match expected slug {slug!r}"
        )
    sfs_raw = payload.get("sub_features", [])
    if not isinstance(sfs_raw, list):
        raise IndexBlockError("fr-epic-data sub_features is not a list")
    seen: set[str] = set()
    sfs: list[SubFeatureData] = []
    for item in sfs_raw:
        if not isinstance(item, dict):
            raise IndexBlockError("fr-epic-data sub_feature entry is not a mapping")
        sf_id = item.get("id")
        if not isinstance(sf_id, str):
            raise IndexBlockError("fr-epic-data sub_feature id is not a string")
        if sf_id in seen:
            raise IndexBlockError(f"fr-epic-data has duplicate sub_feature id {sf_id!r}")
        seen.add(sf_id)
        issue = item.get("issue")
        if issue is not None and not isinstance(issue, str):
            raise IndexBlockError(
                f"fr-epic-data sub_feature {sf_id!r} issue is not a string or null"
            )
        needs_raw = item.get("needs", [])
        if not isinstance(needs_raw, list):
            raise IndexBlockError(
                f"fr-epic-data sub_feature {sf_id!r} needs is not a list"
            )
        sfs.append(SubFeatureData(sf_id, issue, tuple(str(n) for n in needs_raw)))
    # Validate acyclic known dependencies
    needs_map: dict[str, tuple[str, ...]] = {sf.id: sf.needs for sf in sfs}
    if _has_cycle(needs_map):
        raise IndexBlockError("fr-epic-data sub_features needs contain a cycle")
    return IndexData(slug=slug, sub_features=tuple(sfs))


def _has_cycle(needs_map: dict[str, tuple[str, ...]]) -> bool:
    """``True`` when the needs graph contains a cycle (DFS)."""
    done: set[str] = set()
    for root in needs_map:
        if root in done:
            continue
        path: list[str] = [root]
        on_path: set[str] = {root}
        stack = [iter(needs_map.get(root, ()))]
        while stack:
            nxt = next(stack[-1], None)
            if nxt is None:
                stack.pop()
                finished = path.pop()
                on_path.discard(finished)
                done.add(finished)
            elif nxt not in needs_map or nxt in done:
                pass
            elif nxt in on_path:
                return True
            else:
                path.append(nxt)
                on_path.add(nxt)
                stack.append(iter(needs_map.get(nxt, ())))
    return False


def _find_block_range(text: str, slug: str) -> tuple[int, int] | None:
    """Return ``(start, end)`` byte positions of the block in *text*, or ``None`` if absent.

    *start* is the position of the first byte of the open marker line.
    *end* is the position just after the last byte of the close marker line
    (including its trailing newline when present).

    Raises ``IndexBlockError`` for a partial block (open with no close, or a
    nested open marker before the close).
    """
    open_marker = _open_marker(slug)
    pos = 0
    block_start: int | None = None

    while pos < len(text):
        eol = text.find("\n", pos)
        if eol == -1:
            line = text[pos:].rstrip("\r")
            line_end = len(text)
        else:
            line = text[pos:eol].rstrip("\r")
            line_end = eol + 1
        if line == open_marker:
            block_start = pos
            break
        pos = line_end
        if eol == -1:
            break

    if block_start is None:
        return None

    # Advance past the open marker line
    eol = text.find("\n", block_start)
    pos = eol + 1 if eol != -1 else len(text)

    while pos < len(text):
        eol = text.find("\n", pos)
        if eol == -1:
            line = text[pos:].rstrip("\r")
            line_end = len(text)
        else:
            line = text[pos:eol].rstrip("\r")
            line_end = eol + 1
        if line == CLOSE_MARKER:
            return (block_start, line_end)
        if line.startswith(OPEN_PREFIX):
            raise IndexBlockError(
                f"malformed index block: nested open marker at byte position {pos}"
            )
        pos = line_end
        if eol == -1:
            break

    raise IndexBlockError(
        f"malformed index block: open marker found at position {block_start} "
        "with no matching close marker"
    )


def _normalize(text: str) -> str:
    """Normalize line endings to LF for comparison."""
    return "\n".join(line.rstrip("\r") for line in text.splitlines())


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def render_index(epic: Epic, slug: str, file_link: str) -> str:
    """Render the full bounded index block for *epic* at *slug* with *file_link*.

    The block uses LF line endings and ends with ``<!-- /fr-epic -->`` (no
    trailing newline).  Raises ``ValueError`` when any authored field contains
    a reserved marker prefix.
    """
    brief = brief_first_paragraph(epic)
    _check_injection(brief, "Brief section first paragraph")

    for d in epic.decisions:
        _check_injection(d.text, f"decision {d.id!r}")

    for sf in epic.sub_features:
        _check_injection(sf.builds, f"sub-feature {sf.id!r} builds")
        if sf.slug:
            _check_injection(sf.slug, f"sub-feature {sf.id!r} slug")

    for q in epic.open_questions:
        _check_injection(q.question, f"open question {q.id!r}")

    non_goals = epic.sections.get("Non-goals", "").strip()
    _check_injection(non_goals, "Non-goals section")

    lines: list[str] = [_open_marker(slug)]

    # Brief first paragraph
    lines.append(brief)
    lines.append("")

    # File link
    title = epic.title or slug
    lines.append(f"[{title}]({file_link})")
    lines.append("")

    # Decisions
    lines.append("**Decisions**")
    lines.append("")
    if epic.decisions:
        for d in epic.decisions:
            lines.append(f"- {d.id}: {d.text}")
    else:
        lines.append("_(none)_")
    lines.append("")

    # Sub-features
    lines.append("**Sub-features**")
    lines.append("")
    if epic.sub_features:
        for sf in epic.sub_features:
            meta_parts: list[str] = [sf.id, sf.slug]
            if sf.issue:
                meta_parts.append(sf.issue)
            if sf.needs:
                meta_parts.append("needs: " + ", ".join(sf.needs))
            meta = " · ".join(meta_parts)
            lines.append(f"- {meta}: {sf.builds}")
    else:
        lines.append("_(none)_")
    lines.append("")

    # Open questions
    lines.append("**Open questions**")
    lines.append("")
    if epic.open_questions:
        for q in epic.open_questions:
            blocks_str = (
                " (blocks: " + ", ".join(q.blocks) + ")" if q.blocks else ""
            )
            lines.append(f"- {q.id}: {q.question}{blocks_str}")
    else:
        lines.append("_(none)_")
    lines.append("")

    # Non-goals
    lines.append("**Non-goals**")
    lines.append("")
    lines.append(non_goals or "_(none)_")
    lines.append("")

    # Machine data
    encoded = _encode_data(slug, epic)
    lines.append(f"{DATA_PREFIX}{encoded}{DATA_SUFFIX}")
    lines.append(CLOSE_MARKER)

    return "\n".join(lines)


def extract_block(text: str, slug: str) -> str | None:
    """Find and return the index block from *text* (preserving original line endings).

    Returns ``None`` when no open marker for *slug* is present.  Raises
    ``IndexBlockError`` when the open marker is present but no close marker
    follows (partial / malformed block).
    """
    result = _find_block_range(text, slug)
    if result is None:
        return None
    start, end = result
    return text[start:end]


def parse_block(block: str, slug: str) -> ParsedBlock:
    """Parse and validate *block*. Raises ``IndexBlockError`` on any fault.

    Accepts both LF and CRLF line endings.
    """
    # Normalize for parsing
    lines = [line.rstrip("\r") for line in block.splitlines()]
    if not lines:
        raise IndexBlockError("block is empty")
    if lines[0] != _open_marker(slug):
        raise IndexBlockError(
            f"block does not start with the expected open marker for slug {slug!r}; "
            f"got: {lines[0]!r}"
        )
    # Locate the data line
    data_encoded: str | None = None
    for line in lines:
        if line.startswith(DATA_PREFIX) and line.endswith(DATA_SUFFIX):
            data_encoded = line[len(DATA_PREFIX) : -len(DATA_SUFFIX)]
            break
    if data_encoded is None:
        raise IndexBlockError(
            "index block is missing the fr-epic-data machine line"
        )
    data = _decode_data(data_encoded, slug)
    return ParsedBlock(slug=slug, body=block, data=data)


def patch_index(
    text: str,
    epic: Epic,
    slug: str,
    file_link: str,
    *,
    observed: str | None = None,
) -> str:
    """Replace or append the index block in *text*.

    When *observed* is not ``None`` and the current block in *text* does not
    match it (normalized to LF), ``IndexBlockError`` is raised — the block has
    disappeared or been concurrently changed.

    Preserves all bytes outside the replaced block, including CRLF endings.
    The new block always uses LF endings and is followed by a trailing newline.
    """
    new_block = render_index(epic, slug, file_link)

    # Find existing block range (may raise on malformed)
    try:
        result = _find_block_range(text, slug)
    except IndexBlockError:
        result = None

    if observed is not None:
        current = text[result[0] : result[1]] if result is not None else None
        norm_current = _normalize(current) if current is not None else None
        norm_observed = _normalize(observed)
        if norm_current != norm_observed:
            raise IndexBlockError(
                f"index block for {slug!r} has disappeared or changed since it was observed"
            )

    if result is None:
        # Append the block
        sep = "" if text.endswith("\n") else "\n"
        return text + sep + "\n" + new_block + "\n"

    start, end = result
    return text[:start] + new_block + "\n" + text[end:]


def check_index(
    text: str,
    slug: str,
    *canonical_renders: str,
) -> str | None:
    """Return a unified diff when the block in *text* matches none of the renders.

    Returns ``None`` when the block is absent or matches any of
    *canonical_renders* (normalized to LF). Raises ``IndexBlockError`` for a
    malformed block.

    Accepts two or more renders for the "alternate authoritative render" case:
    the block is valid if it matches any of them.
    """
    existing = extract_block(text, slug)
    if existing is None:
        return None
    existing_norm = _normalize(existing)
    for render in canonical_renders:
        if existing_norm == _normalize(render):
            return None
    # Return a bounded diff against the first canonical render
    if canonical_renders:
        expected_norm = _normalize(canonical_renders[0])
        lines = list(
            difflib.unified_diff(
                expected_norm.splitlines(),
                existing_norm.splitlines(),
                fromfile="expected",
                tofile="current",
                lineterm="",
            )
        )
        return "\n".join(lines) if lines else "(content differs in whitespace)"
    return "(no canonical render provided)"
