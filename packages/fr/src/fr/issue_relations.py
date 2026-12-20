"""Pure issue decisions. Native children are independent of epic membership."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass


class IssueState(enum.Enum):
    OPEN = "open"
    CLOSED = "closed"
    UNKNOWN = "unknown"


_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")

# Optional fields of a bulk issue record. Missing means unread; null parent means no parent.
NATIVE_ISSUE_FIELDS = ("nativeParent", "nativeChildCount")


@dataclass(frozen=True, order=True)
class QualifiedIssue:
    repo: str
    number: int

    def __post_init__(self) -> None:
        if not _REPO.fullmatch(self.repo) or self.number < 1:
            raise ValueError(f"invalid issue identity: {self}")
        object.__setattr__(self, "repo", self.repo.lower())

    def __str__(self) -> str:
        return f"{self.repo}#{self.number}"

    @classmethod
    def parse(cls, ref: str, *, repo: str = "") -> QualifiedIssue:
        """Resolve bare references in repo; a supplied repo also constrains qualified refs."""
        owner, sep, number = ref.partition("#")
        if not sep or not re.fullmatch(r"[1-9][0-9]*", number):
            raise ValueError(f"invalid issue reference {ref!r}")
        issue = cls(owner or repo, int(number))
        if repo and issue.repo != repo.lower():
            raise ValueError(f"{issue} is outside {repo}")
        return issue


@dataclass(frozen=True)
class ChildState:
    identity: QualifiedIssue
    state: IssueState


@dataclass(frozen=True)
class NativeSnapshot:
    """An exhaustive read. None means explicitly unsupported, never a failed read."""

    identity: QualifiedIssue
    state: IssueState
    children: tuple[ChildState, ...] | None
    parent: QualifiedIssue | None = None


@dataclass(frozen=True)
class AdmissionVerdict:
    allowed: bool
    reason: str
    children: frozenset[QualifiedIssue]


@dataclass(frozen=True)
class CloseVerdict:
    allowed: bool
    open_children: frozenset[QualifiedIssue]
    reference: str | None
    reason: str
    has_children: bool = False


def admission_verdict(snapshot: NativeSnapshot, trusted_index: bool = False) -> AdmissionVerdict:
    children = frozenset(c.identity for c in snapshot.children or ())
    if children:
        why = "children: " + ", ".join(map(str, sorted(children)))
    elif trusted_index:
        why = "trusted epic index"
    elif snapshot.children is not None and snapshot.state is IssueState.UNKNOWN:
        why = "unreadable issue state"
    else:
        return AdmissionVerdict(True, "", children)
    return AdmissionVerdict(False, f"{snapshot.identity}: {why}; select a child instead", children)


def close_verdict(snapshot: NativeSnapshot) -> CloseVerdict:
    """Eligibility for an explicit close, never an instruction to close automatically."""
    return child_close_verdict(
        snapshot.identity, snapshot.children, unreadable=snapshot.state is IssueState.UNKNOWN
    )


def child_close_verdict(
    identity: QualifiedIssue, children: tuple[ChildState, ...] | None, *, unreadable: bool = False
) -> CloseVerdict:
    """Live native lists validate the parent's state as part of reading the children."""
    if children is None:
        return CloseVerdict(True, frozenset(), None, "native links unchecked (unsupported)")
    blocking = frozenset(c.identity for c in children if c.state is not IssueState.CLOSED)
    if blocking:
        why = "open or unreadable children: " + ", ".join(map(str, sorted(blocking)))
    elif unreadable:
        why = "unreadable issue state"
    else:
        return CloseVerdict(True, blocking, None, "", bool(children))
    ref = f"Refs {identity}"
    reason = f"{why}; use {ref} or resolve the blockers first"
    return CloseVerdict(False, blocking, ref, reason, bool(children))
