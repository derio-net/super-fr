"""Delivered and ready (spec 2026-11-29-epics-architect R10, R19).

A sub-feature is delivered when its issue is closed; with no issue, when the spec that
names it is archived. The issue's state arrives through the `IssueStates` port, so this
module reads no forge: the command layer adapts the forge client to it, and `OfflineIssues`
is the port that can read nothing.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, Protocol

from fr.epic.model import Epic, EpicError, SubFeature
from fr.epic.speclink import SpecLink

State = Literal["open", "closed"]


class IssueStates(Protocol):
    def state(self, ref: str) -> State | None:
        """The state of the issue *ref* (`#<n>` or `<owner>/<repo>#<n>`, as the epic's Issue
        cell writes it); `None` when it cannot be read."""
        ...


class OfflineIssues:
    """The port with no forge: every issue is unreadable."""

    def state(self, ref: str) -> State | None:
        return None


def delivered(sub: SubFeature, specs: Sequence[SpecLink], issues: IssueStates) -> bool | None:
    """Whether *sub* is delivered: `True`, `False`, or `None` when its issue cannot be read.

    *specs* are the epic's specs; the ones naming *sub* decide a sub-feature with no issue."""
    if sub.issue is not None:
        state = issues.state(sub.issue)
        return None if state is None else state == "closed"
    return any(link.archived for link in specs if link.sub_feature == sub.id)


def undelivered(
    epic: Epic, specs: Sequence[SpecLink], issues: IssueStates
) -> list[tuple[SubFeature, bool | None]]:
    """Every sub-feature of *epic* that is not delivered, in table order, each with
    `False` (not delivered) or `None` (its issue cannot be read)."""
    found: list[tuple[SubFeature, bool | None]] = []
    for sub in epic.sub_features:
        state = delivered(sub, specs, issues)
        if state is not True:
            found.append((sub, state))
    return found


def refusal_text(sub: SubFeature, state: bool | None) -> str:
    """One undelivered sub-feature as a reason."""
    if state is None:
        return f"cannot read {sub.issue}: {sub.id} ({sub.slug}) may or may not be delivered"
    return f"{sub.id} ({sub.slug}) is not delivered"


def ready(epic: Epic, target: str, specs: Sequence[SpecLink], issues: IssueStates) -> list[str]:
    """Why sub-feature *target* is not ready to start; `[]` when it is.

    Raises `EpicError` for an id the epic does not hold."""
    if target not in {s.id for s in epic.sub_features}:
        raise EpicError(f"{target} is no sub-feature of this epic")
    sub = next(s for s in epic.sub_features if s.id == target)
    needed = set(sub.needs)
    reasons = [
        f"{target} needs {refusal_text(s, state)}"
        for s, state in undelivered(epic, specs, issues)
        if s.id in needed
    ]
    reasons += [
        f"{q.id} blocks {target}: {q.question}" for q in epic.open_questions if target in q.blocks
    ]
    return reasons
