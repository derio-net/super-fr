"""Issue relationship model: qualified identity, state, admission and close decisions
(spec 2026-11-29-epics-architect R16, R17, plan 2026-12-epic-forge-2082 P1.T2).

This module is **pure**: no I/O, no transport, no dependency on future facts.

``QualifiedIssue`` carries a repository-qualified identity (``org/repo#number``).
Two issues with the same number in different repositories are always distinct.

``NativeSnapshot`` represents what we know about one issue's native state and
its native sub-issue children, as returned by the forge adapter. ``children``
is ``None`` when the forge explicitly does not support native sub-issue
relationships — the *unsupported* case — which is distinct from an empty
supported list.

``admission_verdict`` implements R17: refuse if the issue has ANY children
(any state) or a trusted epic index.  An untrusted marker alone cannot block
admission.  When the forge is unsupported (``children`` is ``None``) only a
trusted index can block admission; we cannot see native children.

``close_verdict`` implements R16: refuse direct closure when ANY child's state
is not ``CLOSED`` (``OPEN`` or ``UNKNOWN`` both block; unknown state cannot
authorize closure).  When the forge is unsupported the native check is skipped
and ordinary closure is allowed (reported as unchecked).  Closing the last
child never closes the parent automatically; that is an explicit operation
subject to the existing gates.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field  # field used for NativeSnapshot.parent default

# ---------------------------------------------------------------------------
# IssueState
# ---------------------------------------------------------------------------


class IssueState(enum.Enum):
    """The lifecycle state of an issue as reported by the forge adapter.

    ``UNKNOWN`` means the state was not readable (a failed or partial read on a
    supported forge).  It is distinct from ``None``/unsupported: we have an
    identity, we just do not know the state.
    """

    OPEN = "open"
    CLOSED = "closed"
    UNKNOWN = "unknown"


# ---------------------------------------------------------------------------
# QualifiedIssue
# ---------------------------------------------------------------------------


@dataclass(frozen=True, order=False)
class QualifiedIssue:
    """A repository-qualified issue identity: ``org/repo`` + ``number``.

    Two issues with the same number in different repositories are never equal.
    ``str(qi)`` yields the canonical form ``org/repo#number``.
    """

    repo: str
    """The repository in ``org/repo`` form, e.g. ``derio-net/super-fr``."""
    number: int

    def __str__(self) -> str:
        return f"{self.repo}#{self.number}"

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, QualifiedIssue):
            return NotImplemented
        return (self.repo, self.number) < (other.repo, other.number)

    def __le__(self, other: object) -> bool:
        if not isinstance(other, QualifiedIssue):
            return NotImplemented
        return (self.repo, self.number) <= (other.repo, other.number)

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, QualifiedIssue):
            return NotImplemented
        return (self.repo, self.number) > (other.repo, other.number)

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, QualifiedIssue):
            return NotImplemented
        return (self.repo, self.number) >= (other.repo, other.number)

    @classmethod
    def parse(cls, ref: str, *, repo: str = "") -> QualifiedIssue:
        """Parse a canonical reference into a ``QualifiedIssue``.

        Accepts two forms:
        - ``#NNNN`` — same-repo; *repo* is used as the repository.
        - ``org/repo#NNNN`` — fully qualified; *repo* is ignored.

        Raises ``ValueError`` for any other form.
        """
        if ref.startswith("#"):
            try:
                number = int(ref[1:])
            except ValueError as e:
                raise ValueError(f"invalid issue reference {ref!r}") from e
            if not repo:
                raise ValueError(
                    f"cannot parse same-repo reference {ref!r} without a repo context"
                )
            return cls(repo=repo, number=number)
        if "#" in ref:
            left, _, right = ref.partition("#")
            try:
                number = int(right)
            except ValueError as e:
                raise ValueError(f"invalid issue reference {ref!r}") from e
            return cls(repo=left, number=number)
        raise ValueError(
            f"invalid issue reference {ref!r}: "
            "expected '#NNNN' or 'org/repo#NNNN'"
        )


# ---------------------------------------------------------------------------
# ChildState
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChildState:
    """The identity and state of one native sub-issue child."""

    identity: QualifiedIssue
    state: IssueState


# ---------------------------------------------------------------------------
# NativeSnapshot
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NativeSnapshot:
    """What the forge adapter tells us about one issue.

    *children*: ``None`` means the forge adapter explicitly does not support
    native sub-issue relationships (the *unsupported* path).  An empty tuple
    means supported but no children found.  A non-empty tuple lists the known
    children with their states.

    *parent*: the native parent issue, if any.  ``None`` when there is no
    parent or the forge does not expose it.
    """

    identity: QualifiedIssue
    state: IssueState
    children: tuple[ChildState, ...] | None
    parent: QualifiedIssue | None = field(default=None)


# ---------------------------------------------------------------------------
# AdmissionVerdict
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AdmissionVerdict:
    """The admission decision for ``fr run start --issue`` and batch create/edit.

    When *allowed* is ``False``, *reason* names the cause and *children*
    lists the native children that blocked (empty when the cause is an index).
    """

    allowed: bool
    reason: str
    children: frozenset[QualifiedIssue]


# ---------------------------------------------------------------------------
# CloseVerdict
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CloseVerdict:
    """The close decision for an issue.

    When *allowed* is ``False``, *open_children* names the children blocking
    closure and *refs* provides their canonical forms for use in a ``Refs:``
    line in generated briefs and PR descriptions, in sorted order.
    """

    allowed: bool
    open_children: frozenset[QualifiedIssue]
    refs: tuple[str, ...]


# ---------------------------------------------------------------------------
# Decision functions
# ---------------------------------------------------------------------------


def admission_verdict(
    snapshot: NativeSnapshot,
    trusted_index: bool = False,
) -> AdmissionVerdict:
    """Compute the admission verdict for the issue described by *snapshot*.

    Rules (R17):
    - A **trusted epic index** in the issue body always blocks admission,
      regardless of native children.
    - Any **native children** (any state, any count) block admission when the
      forge is supported (``children`` is not ``None``).
    - When the forge is **unsupported** (``children`` is ``None``), native
      children are invisible; only a trusted index can block.
    - An **untrusted marker** alone cannot block admission.
    """
    if trusted_index:
        return AdmissionVerdict(
            allowed=False,
            reason="trusted epic index found in issue body",
            children=frozenset(),
        )
    if snapshot.children is not None and len(snapshot.children) > 0:
        kids = frozenset(c.identity for c in snapshot.children)
        return AdmissionVerdict(
            allowed=False,
            reason="children: " + ", ".join(str(c) for c in sorted(kids)),
            children=kids,
        )
    return AdmissionVerdict(allowed=True, reason="", children=frozenset())


def close_verdict(snapshot: NativeSnapshot) -> CloseVerdict:
    """Compute the close verdict for the issue described by *snapshot*.

    Rules (R16):
    - When the forge is **unsupported** (``children`` is ``None``), native
      children cannot be checked; ordinary closure is allowed and reported as
      unchecked (the caller is responsible for surfacing the unchecked notice).
    - Any child whose state is **not** ``CLOSED`` (i.e. ``OPEN`` or
      ``UNKNOWN``) blocks closure — unknown state cannot authorize closure.
    - Closing the final child **never** closes the parent automatically;
      explicit closure is then allowed subject to existing gates (this function
      returns ``allowed=True`` for a fully-closed child list).
    - When *allowed* is ``False``, *refs* contains the open children's
      canonical forms for use in a ``Refs:`` line instead of a closing keyword.
    """
    if snapshot.children is None:
        # Unsupported forge: skip native check; ordinary close allowed
        return CloseVerdict(allowed=True, open_children=frozenset(), refs=())

    open_kids = frozenset(
        c.identity
        for c in snapshot.children
        if c.state != IssueState.CLOSED
    )

    if not open_kids:
        return CloseVerdict(allowed=True, open_children=frozenset(), refs=())

    refs = tuple(str(c) for c in sorted(open_kids))
    return CloseVerdict(allowed=False, open_children=open_kids, refs=refs)
