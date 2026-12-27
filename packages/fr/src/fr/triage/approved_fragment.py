"""The digest of a PR's change fragment on `fr`, which an approval holds under quiet (spec
2026-12-batch-release-fragment-pin R6 to R11).

The fragment is on `fr`, outside the PR's diff, so an approval records its digest beside the
patch-id, and a later change voids it. The digest is the SHA-256 of the `change.yaml` of each
feature that names the head (several when a branch name was used again, so the one the release
picks is always bound), `none` when none has one. Files are read through the placement's view,
which refuses what the release's own reader (`scripts/changes.py`) could read otherwise: a tree
that holds both layouts, and a `feature.yaml` that is not valid and may name the head. A read
that cannot be made is `Unread`, never `none`.

`FragmentReader.now` reads at the fetched tip of `fr`, and `at` just before a time, where the
forge's push log says `fr` stood (`fr.placement.pushlog`).
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fr.artifacts import paths
from fr.placement.pushlog import At, PushLog
from fr.settings import SettingsError

NONE = "none"
"""The digest of no fragment."""


@dataclass(frozen=True)
class Unread:
    """The fragment's digest cannot be told, because of *why*."""

    why: str


Head = tuple[str, str | None]
"""A PR's head branch and, from a fork, the fork's owner: whose fragment it is."""


def head_of(view: Mapping[str, Any], repo: str) -> Head | Unread:
    """The head a `pr_view` answer names: a fork's by its owner. A fork that is gone names no
    owner, so whose fragment it is cannot be told."""
    branch = str(view.get("head_ref") or "")
    source = str(view.get("head_repo") or "")
    if not branch or not source:
        return Unread("the PR names no head branch or head repository")
    if source.lower() == repo.lower():
        return branch, None
    return branch, source.split("/", 1)[0]


class FragmentReader:
    """The digests of one repository's fragments in one pass, over *view* (the placement's,
    under quiet) and the push log of `fr` that *log* gives (read only when a time is asked)."""

    def __init__(self, view: Any, log: Callable[[], PushLog] | None = None) -> None:
        self._view = view
        self._log = log
        self._seen: dict[tuple[Head, str | None], str | Unread] = {}

    def now(self, head: Head | Unread) -> str | Unread:
        """The digest at the fetched tip of `fr`."""
        return head if isinstance(head, Unread) else self.at_commit(head, None)

    def at(self, head: Head | Unread, when: str | datetime | None) -> str | Unread:
        """The digest just before *when*: where the push log says `fr` stood then. `none` when
        `fr` did not exist yet."""
        if isinstance(head, Unread):
            return head
        if self._log is None:
            return Unread("no push log of fr is read here")
        stamp = when.isoformat() if isinstance(when, datetime) else when
        got = self._log().before(stamp)
        if isinstance(got, At):
            return self.at_commit(head, got.commit)
        if got.absent:
            return NONE
        return Unread(f"where fr stood at {stamp} cannot be told: {got.why}")

    def at_commit(self, head: Head, commit: str | None) -> str | Unread:
        """The digest at *commit* of `fr` (None: its fetched tip)."""
        key = (head, commit)
        if key not in self._seen:
            self._seen[key] = self._digest(head, commit)
        return self._seen[key]

    def _digest(self, head: Head, commit: str | None) -> str | Unread:
        branch, fork = head
        try:
            layout = self._view.layout(commit)
            layout.refuse_doubtful(branch, fork)
            fids = sorted(
                e.id for e in layout.index.entries.values()
                if e.file is not None and e.claims == (branch, fork)
            )  # fmt: skip
            digests = [
                hashlib.sha256(text.encode()).hexdigest()
                for fid in fids
                for text in self._view.of_feature(fid)
                .files("change", branch=branch, commit=commit)
                .values()
            ]
        except (SettingsError, paths.AmbiguousArtifactError) as exc:
            return Unread(f"the change fragment of {branch} cannot be read: {exc}")
        return ",".join(sorted(digests)) or NONE


class NoFragments(FragmentReader):
    """The reader of a pass that cannot read fragments (the clone, its placement or `fr`
    could not be read): every answer is *why*, so an approval is held, never judged without
    its fragment (R9)."""

    def __init__(self, why: str) -> None:
        super().__init__(None)
        self._why = why

    def at_commit(self, head: Head, commit: str | None) -> str | Unread:
        return Unread(self._why)

    def at(self, head: Head | Unread, when: str | datetime | None) -> str | Unread:
        return Unread(self._why)
