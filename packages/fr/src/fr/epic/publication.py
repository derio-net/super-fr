"""Pure preflight and preview for publication or a retry from the last saved ID."""

from __future__ import annotations

import enum
import re
from collections.abc import Mapping
from dataclasses import dataclass

import yaml

from fr.epic.index import Behind, find_index, patch_index, render_index
from fr.epic.links import Disclosed
from fr.epic.model import Epic, parse_epic
from fr.issue_relations import IssueState, NativeSnapshot, QualifiedIssue


class BranchState(enum.Enum):
    SAFE = "safe"
    DEFAULT = "default"
    UNKNOWN = "unknown"
    DETACHED = "detached"


@dataclass(frozen=True)
class IssueEvidence:
    native: NativeSnapshot
    body: str
    is_pr: bool
    trusted_author: bool


@dataclass(frozen=True)
class CreateIssue:
    role: str
    marker: str


@dataclass(frozen=True)
class SaveIssue:
    role: str
    identity: QualifiedIssue


@dataclass(frozen=True)
class AttachLink:
    role: str


@dataclass(frozen=True)
class FallbackParentLine:
    role: str


@dataclass(frozen=True)
class UpdateIndex:
    initialize: bool
    observed: str | None
    revision: Behind | None = None


Action = CreateIssue | SaveIssue | AttachLink | FallbackParentLine | UpdateIndex


@dataclass(frozen=True)
class PublicationPlan:
    actions: tuple[Action, ...]
    extra_children: tuple[QualifiedIssue, ...]
    missing_links: tuple[QualifiedIssue, ...]
    unchecked: bool


def creation_marker(repo: str, slug: str, role: str) -> str:
    return f"<!-- fr-publication:{repo.lower()}:{slug}:{role} -->"


def _recover(marker: str, matches: tuple[IssueEvidence, ...]) -> IssueEvidence | None:
    if not matches:
        return None
    if len(matches) != 1:
        raise ValueError(f"ambiguous recovery for {marker}")
    candidate = matches[0]
    markers = [line for line in candidate.body.splitlines() if "<!-- fr-publication:" in line]
    index = find_index(candidate.body)
    if (
        markers != [marker]
        or (index and marker in index.body)
        or candidate.is_pr
        or not candidate.trusted_author
    ):
        raise ValueError(f"cannot safely adopt {candidate.native.identity} for {marker}")
    return candidate


def fallback_missing(body: str, parent: QualifiedIssue | None) -> bool:
    lines = [
        line.strip()
        for line in body.splitlines()
        if re.match(
            r"^\s*Part of\s+(?:(?:(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+)?#[0-9]+"
            r"|https?://\S+/(?:issues|work_items)/[0-9]+)",
            line,
            re.I,
        )
    ]
    if not lines:
        return True
    if (
        parent is None
        or len(lines) != 1
        or lines[0].lower() not in (f"part of {parent}", f"part of #{parent.number}")
    ):
        raise ValueError("conflicting Part of reference; reconcile the child's parent first")
    return False


def plan_publication(
    epic: Epic,
    slug: str,
    repo: str,
    *,
    existing: Mapping[QualifiedIssue, IssueEvidence],
    recovery: Mapping[str, tuple[IssueEvidence, ...]],
    file_link: str,
    disclosure: Mapping[str, Disclosed] | None = None,
    authoritative: str | None,
    branch: BranchState,
    placement: str,
    writes_enabled: bool,
    epic_closed: bool,
    source_ready: bool,
    native_links: bool,
    revision: Behind | None = None,
) -> PublicationPlan:
    """Use validated epic and complete reads; omitted recovery evidence is not an empty scan.

    A create includes immediate reporting and saving its ID before continuing. A
    recovered ID needs only the save. Later steps name roles, not invented numbers.
    *revision*: the saved chart the caller proved the parent's index to be (`Source.superseded`),
    so that exact index may be replaced. *disclosure*: what the index may say
    of the charts this one names (`fr.epic.links.disclosure`).
    """
    if not writes_enabled or placement not in ("repo", "quiet"):
        raise ValueError(f"issue publication disabled under {placement}")
    if epic_closed:
        raise ValueError("closed epic")
    roles = [("parent", epic.issue), *((sf.id, sf.issue) for sf in epic.sub_features)]
    if any(ref is None for _, ref in roles):
        if branch is not BranchState.SAFE:
            raise ValueError(f"cannot save issue IDs on {branch.value} branch")
        if not source_ready:
            raise ValueError("dirty or stale epic source")
    checkout = render_index(epic, slug, file_link, repo=repo, disclosure=disclosure)
    actions: list[Action] = []
    seen: set[QualifiedIssue] = set()
    known: dict[str, IssueEvidence] = {}
    for role, ref in roles:
        if ref is None:
            marker = creation_marker(repo, slug, role)
            if role not in recovery:
                raise ValueError(f"incomplete recovery scan for {role}")
            issue = _recover(marker, recovery[role])
            if issue is None:
                actions.append(CreateIssue(role, marker))
                continue
            identity = issue.native.identity
            actions.append(SaveIssue(role, identity))
        else:
            identity = QualifiedIssue.parse(ref, repo=repo)
            issue = existing.get(identity)
            if issue is None:
                raise ValueError(f"missing snapshot for {role}: {identity}")
        snap = issue.native
        if identity.repo != repo.lower() or identity != snap.identity or issue.is_pr:
            raise ValueError(f"wrong issue identity for {role}: {identity}")
        if identity in seen:
            raise ValueError(f"duplicate or self-linked issue {identity}")
        if snap.state is IssueState.UNKNOWN or (snap.children is not None) != native_links:
            raise ValueError(f"unreadable relationship snapshot for {identity}")
        known[role] = issue
        seen.add(identity)

    root = known.get("parent")
    parent = root.native.identity if root else None
    body = root.body if root else ""
    block = find_index(body, slug)
    observed = block.body if block else None
    if revision and observed:
        authoritative = observed.replace("\r\n", "\n")
    patched = patch_index(body, slug, checkout, authoritative=authoritative, observed=observed)
    update = bool(actions) or patched != body
    linked: set[QualifiedIssue] = set()
    if root and root.native.children is not None:
        for child in root.native.children:
            if (
                child.identity == parent
                or child.identity in linked
                or child.state is IssueState.UNKNOWN
            ):
                raise ValueError(f"invalid native child {child.identity}")
            linked.add(child.identity)
    missing: list[QualifiedIssue] = []
    for sf in epic.sub_features:
        child_issue = known.get(sf.id)
        if not native_links:
            if fallback_missing(child_issue.body if child_issue else sf.builds, parent):
                actions.append(FallbackParentLine(sf.id))
            continue
        if child_issue:
            child_snapshot = child_issue.native
            if child_snapshot.parent is not None and child_snapshot.parent != parent:
                raise ValueError(f"{sf.id} already has a different native parent")
            if root and (
                root.native.parent == child_snapshot.identity
                or any(c.identity == parent for c in child_snapshot.children or ())
            ):
                raise ValueError(f"{sf.id} would create a native parent cycle")
            if (child_snapshot.identity in linked) != (child_snapshot.parent is not None):
                raise ValueError(f"inconsistent native parent and child reads for {sf.id}")
            if child_snapshot.identity in linked:
                linked.remove(child_snapshot.identity)
                continue
            missing.append(child_snapshot.identity)
        actions.append(AttachLink(sf.id))
    if update:
        actions.append(UpdateIndex(block is None, observed, revision))
    return PublicationPlan(tuple(actions), tuple(sorted(linked)), tuple(missing), not native_links)


def _parent_text(text: str, epic: Epic, ref: str) -> str:
    if epic.issue is not None:
        raise ValueError("parent already has an issue")
    QualifiedIssue.parse(ref)
    front = re.match(r"---(\r?\n)(.*?)\r?\n---\r?\n", text, re.DOTALL)
    if not front:
        raise ValueError("missing front matter")
    source = front[2]
    node = yaml.compose(source, Loader=yaml.SafeLoader)
    if not isinstance(node, yaml.MappingNode):
        raise ValueError("expected a front matter mapping")
    if "issue" in epic.front_matter:
        entries = [(k, v) for k, v in node.value if k.value == "issue"]
        if len(entries) != 1:
            raise ValueError("ambiguous parent issue field")
        key, value = entries[0]
        if value.start_mark.index < key.end_mark.index:
            raise ValueError("cannot replace an aliased parent issue")
        start = front.start(2) + value.start_mark.index
        end = front.start(2) + value.end_mark.index
        return text[:start] + (" " if start == end else "") + ref + text[end:]
    if node.flow_style:
        pos = front.start(2) + node.start_mark.index + 1
        return text[:pos] + f"issue: {ref}, " + text[pos:]
    indent = " " * node.start_mark.column
    return text[: front.start(2)] + f"{indent}issue: {ref}" + front[1] + text[front.start(2) :]


def fill_issue_ref(text: str, role: str, issue_ref: str) -> str:
    """Write exactly one absent ID. Use the same parsed row the reader saw, not examples."""
    epic = parse_epic(text)
    if role == "parent":
        updated = _parent_text(text, epic, issue_ref)
        actual = parse_epic(updated).issue
    else:
        if not re.fullmatch(r"(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)?#[1-9][0-9]*", issue_ref):
            raise ValueError(f"invalid issue reference {issue_ref!r}")
        rows = [sf for sf in epic.sub_features if sf.id == role]
        if len(rows) != 1 or rows[0].issue is not None:
            raise ValueError(f"expected a single unassigned row for {role}")
        lines = text.splitlines(keepends=True)
        index = rows[0].line - 1
        line = lines[index]
        pipes = re.finditer(r"(?<!\\)\|", line)
        start, end = [m.end() for m in pipes][2:4]
        lines[index] = line[:start] + f" {issue_ref} " + line[end - 1 :]
        updated = "".join(lines)
        actual = next(sf.issue for sf in parse_epic(updated).sub_features if sf.id == role)
    if actual != issue_ref:
        raise ValueError(f"could not persist {role} as {issue_ref}")
    return updated
