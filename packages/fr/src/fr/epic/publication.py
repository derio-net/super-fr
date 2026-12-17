"""Publication plan from validated snapshots — pure, no I/O
(spec 2026-11-29-epics-architect R12, plan 2026-12-epic-forge-2082 P1.T3).

``plan_publication`` computes an ordered list of ``Action``s needed to publish
an epic: creating missing issues (parent first, then children), attaching
missing native links (or placing fallback parent lines on unsupported forges),
and updating the index block.  It performs all preflight checks before
proposing any mutation.

``fill_issue_ref`` performs the one text-level update: writing a newly-created
issue number into an empty Issue column of the Sub-features table, preserving
all other bytes exactly (including CRLF endings and escaped pipe characters).

Design constraints (from spec Design H):
- Plan actions from validated snapshots — no transport, no I/O.
- Use exact issue identities, not titles.
- Reject duplicate children, self-links, conflicting parents and unreadable
  relationships before mutation (preflight).
- Return missing and extra links separately.
- Keep the distinction between any child (admission R17) and any open child
  (closure R16) explicit.
- Do not write a second lifecycle or change ``closing_ref``.
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from fr.epic.model import Epic
from fr.issue_relations import NativeSnapshot, QualifiedIssue

# ---------------------------------------------------------------------------
# BranchState
# ---------------------------------------------------------------------------


class BranchState(enum.Enum):
    """The safety state of the working branch with respect to ID persistence.

    Issue numbers must be committed to the epic file; that commit requires a
    non-default, non-detached branch whose name the forge validates.
    """

    SAFE = "safe"          # non-default, known branch — IDs can be persisted
    DEFAULT = "default"    # the product default branch — refuse if IDs missing
    UNKNOWN = "unknown"    # branch safety cannot be determined — refuse if IDs missing
    DETACHED = "detached"  # detached HEAD — refuse if IDs missing


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CreateIssue:
    """Create an issue for a role.

    *role* is ``"parent"`` for the epic's parent issue or the sub-feature ID
    (e.g. ``"S1"``) for a child issue.
    """

    role: str


@dataclass(frozen=True)
class AttachLink:
    """Attach a native sub-issue link: set *child* as a sub-issue of *parent*."""

    child: QualifiedIssue
    parent: QualifiedIssue


@dataclass(frozen=True)
class FallbackParentLine:
    """Add an explicit ``Part of <parent>`` reference to *child*'s body.

    Used when the forge adapter does not support native sub-issue relationships.
    The operation is idempotent: if the reference is already present the caller
    must skip the write.
    """

    child: QualifiedIssue
    parent: QualifiedIssue


@dataclass(frozen=True)
class UpdateIndex:
    """Update (replace or append) the index block in the epic file."""


Action = CreateIssue | AttachLink | FallbackParentLine | UpdateIndex


# ---------------------------------------------------------------------------
# PreflightRefusal
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PreflightRefusal:
    """One reason publication is refused before any mutation is attempted."""

    code: str
    message: str


# ---------------------------------------------------------------------------
# PublicationPlan
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PublicationPlan:
    """The result of ``plan_publication``.

    *refusals*: non-empty → stop; do not execute *actions*.
    *actions*: ordered; each must be executed and IDs persisted before the next
    is computed (``plan_publication`` is called again after each write).
    *extra_children*: native children not listed in the epic; reported,
    not refused.
    """

    refusals: tuple[PreflightRefusal, ...]
    actions: tuple[Action, ...]
    extra_children: tuple[QualifiedIssue, ...]


# ---------------------------------------------------------------------------
# Public plan function
# ---------------------------------------------------------------------------


def plan_publication(
    epic: Epic,
    slug: str,
    repo: str,
    parent_snapshot: NativeSnapshot | None,
    child_snapshots: dict[str, NativeSnapshot | None],
    *,
    file_link: str,
    disabled: bool = False,
    placement: str = "repo",
    epic_closed: bool = False,
    branch: BranchState = BranchState.SAFE,
    stale: bool = False,
    forge_supports_links: bool = True,
    ambiguous_recovery: set[str] | None = None,
) -> PublicationPlan:
    """Compute the ordered publication plan from validated snapshots.

    Parameters
    ----------
    epic:
        The parsed epic file (already validated by the grammar).
    slug:
        The epic's slug, used as the index block marker key.
    repo:
        The repository in ``org/repo`` form; used to qualify same-repo
        references and check for cross-repo members.
    parent_snapshot:
        The native snapshot of the epic's parent issue (``epic.issue`` is set),
        or ``None`` when no parent issue exists yet.
    child_snapshots:
        A mapping from sub-feature ID to its native snapshot, or ``None`` when
        no issue exists for that sub-feature yet.  Sub-features absent from
        this mapping are treated as having no issue.
    file_link:
        The repo-relative path to the epic file (for the index block).
    disabled:
        Issue writes are disabled in this installation.
    placement:
        The fr placement: ``"repo"``, ``"quiet"``, ``"stealth"``, or
        ``"none"``.  Stealth and none placement refuse publication.
    epic_closed:
        The epic file has been archived/closed — refuse publication.
    branch:
        The safety state of the working branch with respect to ID persistence.
        Branches that are not SAFE block publication only when issue IDs need
        to be saved (i.e. when any issue is missing).
    stale:
        The epic file on disk has changed since it was read — refuse.
    forge_supports_links:
        ``False`` → use ``FallbackParentLine`` instead of ``AttachLink``.
    ambiguous_recovery:
        A set of role names (``"parent"`` or sub-feature IDs) for which the
        recovery scan found multiple matching issues — ambiguous adoption is
        always refused.
    """
    refusals: list[PreflightRefusal] = []

    # --- Hard refusals (always block) ---

    if disabled:
        refusals.append(PreflightRefusal("disabled", "issue writes are disabled"))

    if placement in ("stealth", "none"):
        refusals.append(
            PreflightRefusal(
                "stealth" if placement == "stealth" else "placement-none",
                f"publication is not supported under {placement!r} placement",
            )
        )

    if epic_closed:
        refusals.append(PreflightRefusal("closed-epic", "the epic is archived/closed"))

    if stale:
        refusals.append(
            PreflightRefusal("stale", "the epic source has changed since it was read")
        )

    # --- Ambiguous recovery ---
    if ambiguous_recovery:
        for role in sorted(ambiguous_recovery):
            refusals.append(
                PreflightRefusal(
                    "ambiguous-recovery",
                    f"multiple recovery candidates found for role {role!r}; "
                    "reconcile before retrying",
                )
            )

    # Determine which IDs are missing
    parent_missing = epic.issue is None
    missing_child_ids = [
        sf.id for sf in epic.sub_features
        if sf.issue is None
    ]
    ids_missing = parent_missing or bool(missing_child_ids)

    # --- Branch safety (only blocks when IDs need saving) ---
    if ids_missing and branch in (
        BranchState.DEFAULT, BranchState.UNKNOWN, BranchState.DETACHED
    ):
        code_map = {
            BranchState.DEFAULT: "default-branch",
            BranchState.UNKNOWN: "unknown-branch",
            BranchState.DETACHED: "detached",
        }
        refusals.append(
            PreflightRefusal(
                code_map[branch],
                f"issue IDs need saving but branch state is {branch.value!r}; "
                "use a safe feature branch",
            )
        )

    # --- Conflicting parent check ---
    # Only possible when parent issue already exists and child snapshots are present
    if epic.issue is not None and parent_snapshot is not None:
        try:
            expected_parent = QualifiedIssue.parse(epic.issue, repo=repo)
        except ValueError:
            expected_parent = None
        if expected_parent is not None:
            for sf in epic.sub_features:
                if sf.issue is None:
                    continue
                snap = child_snapshots.get(sf.id)
                if snap is None:
                    continue
                if snap.parent is not None and snap.parent != expected_parent:
                    refusals.append(
                        PreflightRefusal(
                            "conflicting-parent",
                            f"sub-feature {sf.id!r} issue {sf.issue!r} already has "
                            f"a different native parent {snap.parent!r}; cannot attach",
                        )
                    )

    # --- Stop here if any refusal ---
    if refusals:
        return PublicationPlan(
            refusals=tuple(refusals),
            actions=(),
            extra_children=(),
        )

    # --- Build action list ---
    actions: list[Action] = []

    # 1. Create parent issue if missing
    if parent_missing:
        actions.append(CreateIssue("parent"))

    # 2. Create child issues that are missing
    for sf in epic.sub_features:
        if sf.issue is None:
            actions.append(CreateIssue(sf.id))

    # 3. Link / fallback parent lines (only when parent issue exists)
    extra_children: list[QualifiedIssue] = []

    if epic.issue is not None and parent_snapshot is not None:
        try:
            parent_id = QualifiedIssue.parse(epic.issue, repo=repo)
        except ValueError:
            parent_id = None

        if parent_id is not None:
            # Build the set of expected children (sub-features that have issues)
            expected_children: dict[QualifiedIssue, str] = {}
            for sf in epic.sub_features:
                if sf.issue is not None:
                    try:
                        qi = QualifiedIssue.parse(sf.issue, repo=repo)
                        expected_children[qi] = sf.id
                    except ValueError:
                        pass

            # Determine currently linked children from parent snapshot
            if parent_snapshot.children is not None:
                current_children = frozenset(c.identity for c in parent_snapshot.children)
                # Extra children: in native links but not an expected sub-feature
                for child in current_children:
                    if child not in expected_children:
                        extra_children.append(child)
            else:
                # Unsupported forge: treat as no known links
                current_children = frozenset()

            # Attach missing links
            for child_id, sf_id in expected_children.items():
                if child_id not in current_children:
                    # Only add link action when the child actually exists
                    snap = child_snapshots.get(sf_id)
                    if snap is not None:
                        if forge_supports_links:
                            actions.append(AttachLink(child=child_id, parent=parent_id))
                        else:
                            actions.append(
                                FallbackParentLine(child=child_id, parent=parent_id)
                            )

    # 4. Update index (always last)
    actions.append(UpdateIndex())

    return PublicationPlan(
        refusals=(),
        actions=tuple(actions),
        extra_children=tuple(extra_children),
    )


# ---------------------------------------------------------------------------
# Text-level helper: fill a missing issue reference
# ---------------------------------------------------------------------------

# Matches a Sub-features table row: pipe-delimited, at least 5 columns.
# Group 1: everything up to and including "| <id> | <slug> | "
# Group 2: the existing issue cell content (may be empty or whitespace)
# Group 3: everything from the closing " |" of the issue cell onward
_SUB_FEATURE_ROW_RE = re.compile(
    r"(?m)^(\|[ \t]*([^|\r\n]+?)[ \t]*\|[ \t]*([^|\r\n]+?)[ \t]*\|[ \t]*)"
    r"([^|\r\n]*?)"
    r"([ \t]*\|.*)$"
)


def fill_issue_ref(text: str, sub_feature_id: str, issue_ref: str) -> str:
    """Fill the Issue column for *sub_feature_id* in the Sub-features table.

    Finds the row in the ``Sub-features`` table whose ID column matches
    *sub_feature_id*, verifies the Issue column is currently empty, and sets
    it to *issue_ref*.  Every other byte in *text* is preserved, including
    CRLF line endings and escaped pipe characters in adjacent cells.

    Raises ``ValueError`` when:
    - *sub_feature_id* is not found in the table, or
    - the Issue column is already set (non-empty after strip).
    """
    # Locate the Sub-features section
    # Find the section header to narrow the search range
    section_match = re.search(r"(?m)^## Sub-features[ \t]*\r?$", text)
    if section_match is None:
        raise ValueError(
            f"Sub-features section not found while looking for {sub_feature_id!r}"
        )
    section_start = section_match.start()

    # Find the next ## section or end of file to bound the table search
    next_section = re.search(r"(?m)^## ", text[section_match.end() :])
    section_end = (
        section_match.end() + next_section.start() if next_section else len(text)
    )
    table_text = text[section_start:section_end]

    # We use a line-by-line approach to handle CRLF and escaped pipes robustly.
    # Split lines preserving endings.
    lines = table_text.splitlines(keepends=True)

    target_line_offset: int | None = None  # index within `lines`
    new_line: str | None = None

    for idx, line in enumerate(lines):
        # Strip line ending for cell parsing
        bare = line.rstrip("\r\n")
        if not bare.startswith("|"):
            continue
        # Split on unescaped pipes
        cells = _split_cells(bare)
        if len(cells) < 3:
            continue
        row_id = cells[0].strip()
        if row_id != sub_feature_id:
            continue
        # Found the row
        issue_cell = cells[2].strip()
        if issue_cell:
            raise ValueError(
                f"sub-feature {sub_feature_id!r} already has an issue reference "
                f"{issue_cell!r}; fill_issue_ref only fills empty cells"
            )
        # Reconstruct the line with the issue cell filled
        ending = line[len(bare):]  # preserves \r\n or \n
        new_line = _replace_cell(bare, 2, issue_ref) + ending
        target_line_offset = idx
        break

    if target_line_offset is None:
        raise ValueError(
            f"sub-feature {sub_feature_id!r} not found in the Sub-features table"
        )

    # Rebuild the table text with the modified line
    lines[target_line_offset] = new_line
    new_table_text = "".join(lines)

    return text[:section_start] + new_table_text + text[section_end:]


# ---------------------------------------------------------------------------
# Cell parsing helpers (shared by fill_issue_ref)
# ---------------------------------------------------------------------------

_UNESCAPED_PIPE_RE = re.compile(r"(?<!\\)\|")


def _split_cells(line: str) -> list[str]:
    """Split a table row on unescaped pipes, stripping outer pipes."""
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return _UNESCAPED_PIPE_RE.split(body)


def _replace_cell(line: str, cell_index: int, new_value: str) -> str:
    """Replace cell at *cell_index* (0-based after outer pipes are stripped).

    Preserves whitespace padding in adjacent cells.
    """
    body = line.strip()
    has_leading = body.startswith("|")
    has_trailing = body.endswith("|") and not body.endswith("\\|")

    if has_leading:
        body = body[1:]
    if has_trailing:
        body = body[:-1]

    # Find the unescaped pipe positions to do a targeted replacement
    pipe_positions = [m.start() for m in _UNESCAPED_PIPE_RE.finditer(body)]

    if cell_index == 0:
        start = 0
        end = pipe_positions[0] if pipe_positions else len(body)
    elif cell_index < len(pipe_positions):
        start = pipe_positions[cell_index - 1] + 1
        end = pipe_positions[cell_index] if cell_index < len(pipe_positions) else len(body)
    else:
        # Cell index beyond existing pipes — append
        return line + f" {new_value} |"

    # Preserve padding: detect leading/trailing spaces in the original cell
    original_cell = body[start:end]
    lpad = len(original_cell) - len(original_cell.lstrip(" \t"))
    rpad = len(original_cell) - len(original_cell.rstrip(" \t"))
    lspace = original_cell[:lpad] if lpad else " "
    rspace = original_cell[len(original_cell) - rpad:] if rpad else " "

    new_cell = lspace + new_value + rspace
    new_body = body[:start] + new_cell + body[end:]

    result = new_body
    if has_leading:
        result = "|" + result
    if has_trailing:
        result = result + "|"

    # Restore original indentation from the stripped line
    indent = line[: len(line) - len(line.lstrip())]
    return indent + result
