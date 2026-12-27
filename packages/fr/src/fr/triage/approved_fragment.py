"""The digest of a PR's change fragment on `fr`, which an approval holds under quiet (spec
2026-12-batch-release-fragment-pin R6 to R11).

The fragment is on `fr`, outside the PR's diff, so an approval records its digest beside the
patch-id, and a later change voids it. The digest is the SHA-256 of the `change.yaml` of each
feature that names the head (several when a branch name was used again, so the one the release
picks is always bound), `none` when none has one. Files are read through the placement's view.
The release has a reader of its own (`scripts/changes.py`), which takes files the view passes
over; the files that reader could take are asked too (`fr.placement.release_reader`), and one
the digest does not cover is `Unread`, naming it. A read that cannot be made is `Unread`, never
`none`: `fr` holds what any writer pushed, so no failure here may end the driver's pass.

`FragmentReader.now` reads at the fetched tip of `fr`, and `at` just before a time, where the
forge's push log says `fr` stood (`fr.placement.pushlog`).
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fr.placement.pushlog import At, PushLog
from fr.placement.release_reader import ReleaseReader
from fr.settings import SettingsError

NONE = "none"
"""The digest of no fragment."""


@dataclass(frozen=True)
class Unread:
    """The fragment's digest cannot be told, because of *why*. *cause* is why in words that do
    not change from read to read (default: *why*), and *lasting* that no later read can tell it."""

    why: str
    cause: str = ""
    lasting: bool = False


Head = tuple[str, str | None]
"""A PR's head branch and, from a fork, the fork's owner: whose fragment it is."""


def head_of(view: Mapping[str, Any], repo: str) -> Head | Unread:
    """The head a `pr_view` answer names: a fork's by its owner. A fork that is gone names no
    owner, so whose fragment it is cannot be told."""
    branch = str(view.get("head_ref") or "")
    source = str(view.get("head_repo") or "")
    if not branch or not source:
        return Unread("the PR names no head branch or head repository", lasting=True)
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
        self._release: ReleaseReader | None = None

    def now(self, head: Head | Unread) -> str | Unread:
        """The digest at the fetched tip of `fr`."""
        return head if isinstance(head, Unread) else self.at_commit(head, None)

    def at(self, head: Head | Unread, when: str | datetime | None) -> str | Unread:
        """The digest just before *when*: where the push log says `fr` stood then. `none` when
        `fr` did not exist yet. The log's newest move is an answer only when it is the fetched
        tip: else a push before *when* may be missing from the log."""
        if isinstance(head, Unread):
            return head
        if self._log is None:
            return Unread("no push log of fr is read here")
        stamp = when.isoformat() if isinstance(when, datetime) else when
        got = self._log().before(stamp)
        if isinstance(got, At):
            if got.newest and got.commit != (tip := self._tip()):
                return tip if isinstance(tip, Unread) else Unread(
                    f"the push log's newest move is {got.commit[:12]}, not the fetched tip of fr "
                    f"{tip[:12]}: a later push may be missing from the log", cause="lag"
                )  # fmt: skip
            return self.at_commit(head, got.commit)
        if got.absent:
            return NONE
        # a log cut before the time only grows at its other end
        return Unread(f"where fr stood at {stamp} cannot be told: {got.why}", cause=got.cause,
                      lasting=got.final or bool(got.oldest))  # fmt: skip

    def _tip(self) -> str | Unread:
        try:
            return str(self._view.tip())
        except SettingsError as exc:
            return Unread(f"the tip of fr cannot be read: {exc}")

    def at_commit(self, head: Head, commit: str | None) -> str | Unread:
        """The digest at *commit* of `fr` (None: its fetched tip)."""
        key = (head, commit)
        if key not in self._seen:
            self._seen[key] = self._digest(head, commit)
        return self._seen[key]

    def _digest(self, head: Head, commit: str | None) -> str | Unread:
        branch, fork = head
        try:
            sha = commit or self._view.tip()
            covered = self._covered(head, sha)
            uncovered = self._uncovered(head, sha, covered)
        except Exception as exc:  # R9: whatever a writer pushed holds this one approval
            why = str(exc) or type(exc).__name__
            return Unread(f"the change fragment of {branch} cannot be read: {why}")
        if uncovered:
            return Unread(
                f"a release would read {', '.join(uncovered)} as the change fragment of "
                f"{branch}, and fr does not: its feature.yaml names the branch, but its directory "
                "or its text is not a feature's; remove it from the fr branch"
            )
        digests = sorted(hashlib.sha256(text).hexdigest() for text in covered.values())
        return ",".join(digests) or NONE

    def _covered(self, head: Head, sha: str) -> dict[str, bytes]:
        """Path -> the exact bytes of the change fragment of each feature that names *head*."""
        layout = self._view.layout(sha)
        layout.refuse_doubtful(*head)
        out: dict[str, bytes] = {}
        for entry in layout.index.entries.values():
            if entry.file is None or entry.claims != head:
                continue
            view = self._view.of_feature(entry.id)
            for name, text in view.files("change", branch=head[0], commit=sha).items():
                path = view.place("change", name.removesuffix(".yaml"), feature=entry.id,
                                  commit=sha)  # fmt: skip
                out[path] = text.encode("utf-8", "surrogateescape")
        return out

    def _uncovered(self, head: Head, sha: str, covered: Mapping[str, bytes]) -> list[str]:
        """The files the release could read for *head* that are not among *covered*. A branch
        in the old layout is read through a conversion, whose paths are others: there the
        content is compared."""
        if self._release is None:
            self._release = ReleaseReader(self._view.repo)
        found = self._release.candidates(sha, *head)
        if self._view.clean_commit(sha) == sha:
            return sorted(found.keys() - covered.keys())
        held = {_blob_id(text, len(blob)) for text in covered.values() for blob in found.values()}
        return sorted(path for path, blob in found.items() if blob not in held)


def _blob_id(text: bytes, length: int) -> str:
    """git's id of a blob that holds *text*, in a repository whose ids have *length* digits."""
    data = b"blob %d\0" % len(text) + text
    return (hashlib.sha256 if length == 64 else hashlib.sha1)(data).hexdigest()  # noqa: PLR2004


FragmentAnswers = dict[int, dict[str | None, str | Unread]]
"""PR -> when (None: now) -> the answer."""


class PageFragments:
    """The last fragment answers a driver got for each PR, for a page: it reads nothing. A PR
    nobody asked about is not `known`; of one that was, what was not asked is unread."""

    def __init__(self, answers: FragmentAnswers) -> None:
        self._answers = answers

    def known(self, pr: int) -> bool:
        return pr in self._answers

    def _of(self, pr: int, when: str | None) -> str | Unread:
        return self._answers.get(pr, {}).get(when, Unread("the driver did not read it"))

    def now(self, pr: int, head: Head | Unread) -> str | Unread:
        return self._of(pr, None)

    def at(self, pr: int, head: Head | Unread, when: str | datetime | None) -> str | Unread:
        return self._of(pr, _stamp(when))


class PassFragments:
    """*reader*, asked by PR: an unread answer is *noted* (the PR, the answer), and every answer
    is put in *kept* for the pages (`PageFragments`). The first one for a PR replaces what
    earlier passes left there of it."""

    def __init__(self, reader: FragmentReader, noted: Callable[[int, Unread], None],
                 kept: FragmentAnswers) -> None:  # fmt: skip
        self.reader, self._noted, self._kept = reader, noted, kept
        self._asked: set[int] = set()

    def _keep(self, pr: int, when: str | None, got: str | Unread) -> str | Unread:
        if pr not in self._asked:
            self._asked.add(pr)
            self._kept[pr] = {}
        self._kept[pr][when] = got
        if isinstance(got, Unread):
            self._noted(pr, got)
        return got

    def now(self, pr: int, head: Head | Unread) -> str | Unread:
        return self._keep(pr, None, self.reader.now(head))

    def at(self, pr: int, head: Head | Unread, when: str | datetime | None) -> str | Unread:
        return self._keep(pr, _stamp(when), self.reader.at(head, when))

    def answered(self) -> PageFragments:
        return PageFragments(self._kept)


def _stamp(when: str | datetime | None) -> str:
    return when.isoformat() if isinstance(when, datetime) else str(when)


class NoFragments(FragmentReader):
    """The reader of a pass that cannot read fragments (the clone, its placement or `fr`
    could not be read): every answer is *why*, so an approval is held, never judged without
    its fragment (R9)."""

    def __init__(self, why: str, cause: str = "") -> None:
        super().__init__(None)
        self._why, self._cause = why, cause

    def at_commit(self, head: Head, commit: str | None) -> str | Unread:
        return Unread(self._why, cause=self._cause)

    def at(self, head: Head | Unread, when: str | datetime | None) -> str | Unread:
        return Unread(self._why, cause=self._cause)
