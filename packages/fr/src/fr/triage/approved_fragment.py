"""The digest of a PR's change fragment on `fr`, which an approval holds under quiet (spec
2026-12-batch-release-fragment-pin R6 to R11).

The fragment is on `fr`, outside the PR's diff, so an approval records its digest beside the
patch-id, and a later change voids it. The digest is one SHA-256 over the path and the content's
SHA-256 of each file the release could read for the head, and `none` when there is no such file.
Several (a branch name used again) are taken in the order the release would pick them, so a
push that only touches one, or swaps two, voids as an edit does; with one file, no push to
another file of `fr` changes it. Files are read through the placement's view.
The release has a reader of its own (`scripts/changes.py`), which takes files the view passes
over; the files that reader could take are asked too (`fr.placement.release_reader`), and one
the digest does not cover is `Unread`, naming it. So is one that is not UTF-8, which no release
can read. A read that cannot be made is `Unread`, never `none`: `fr` holds what any writer
pushed, so no failure here may end the driver's pass.

`FragmentReader.now` reads at the fetched tip of `fr`, and `at` just before a time, where the
forge's push log says `fr` stood (`fr.placement.pushlog`).
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fr.placement.forms import plain_path
from fr.placement.pushlog import At, PushLog
from fr.placement.release_reader import ReleaseReader, old_path
from fr.reason_text import safe_reason
from fr.settings import SettingsError

NONE = "none"
"""The digest of no fragment."""
_NAMED = 3  # the files a reason names; it counts the others
_NAME_LIMIT = 300
_WHY_LIMIT = 4000  # more than any reason with its remedy: git's words may be longer


def _shown(text: str, limit: int) -> str:
    """*text*, which may hold a file name any writer of `fr` chose, safe to print: each byte that
    is not UTF-8 as an escape (`\\udce9`), and no control character (`safe_reason`). A path is
    shown by `plain_path` first, so that one never reads as another."""
    return safe_reason(text.encode("utf-8", "backslashreplace").decode(), limit)


@dataclass(frozen=True)
class Unread:
    """The fragment's digest cannot be told, because of *why*. *cause* is why in words that do
    not change from read to read (default: *why*), and *lasting* that no later read can tell it.
    Both are printed, so they are made safe here."""

    why: str
    cause: str = ""
    lasting: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "why", _shown(self.why, _WHY_LIMIT))
        object.__setattr__(self, "cause", _shown(self.cause, _WHY_LIMIT))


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
            bound, uncovered = self._bound(head, sha)
        except Exception as exc:  # R9: whatever a writer pushed holds this one approval
            why = str(exc) or type(exc).__name__
            return Unread(f"the change fragment of {branch} cannot be read: {why}")
        if uncovered:
            named = ", ".join(_shown(plain_path(path), _NAME_LIMIT) for path in uncovered[:_NAMED])
            more = f" and {len(uncovered) - _NAMED} more" if len(uncovered) > _NAMED else ""
            return Unread(
                f"a release would read {named}{more} as the change fragment of "
                f"{branch}, and fr does not: its feature.yaml names the branch, but its directory "
                "or its text is not a feature's; remove it from the fr branch"
            )
        said = "".join(f"{path}\0{digest}\n" for path, digest in bound)
        return (
            hashlib.sha256(said.encode("utf-8", "surrogateescape")).hexdigest() if bound else NONE
        )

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

    def _bound(self, head: Head, sha: str) -> tuple[list[tuple[str, str]], list[str]]:
        """The path and content digest of each file the release could read for *head*, in the
        order it would pick them (the old layout's file is always the first); and those of them
        fr does not read. A branch in the old layout is read through a conversion, whose paths
        are others: there the content is compared."""
        if self._release is None:
            self._release = ReleaseReader(self._view.repo)
        found = self._release.candidates(sha, *head)
        covered = self._covered(head, sha)
        lengths = {len(blob) for blob in found.values()}
        held = {_blob_id(text, n): text for text in covered.values() for n in lengths}
        clean = self._view.clean_commit(sha) == sha
        uncovered = sorted(path for path, blob in found.items()
                           if (path not in covered if clean else blob not in held))  # fmt: skip
        if uncovered:
            return [], uncovered
        old = [path for path in found if path == old_path(*head)]
        rest = self._release.pick_order(sha, found.keys() - set(old))
        return [(path, _content_digest(path, held[found[path]])) for path in (*old, *rest)], []


def _content_digest(path: str, text: bytes) -> str:
    """The digest of *text*, the file at *path*; one that is not UTF-8 raises, for no release
    can read it."""
    try:
        text.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"{plain_path(path)} is not UTF-8 ({exc.reason}); write it again"
        ) from None
    return hashlib.sha256(text).hexdigest()


def _blob_id(text: bytes, length: int) -> str:
    """git's id of a blob that holds *text*, in a repository whose ids have *length* digits."""
    data = b"blob %d\0" % len(text) + text
    return (hashlib.sha256 if length == 64 else hashlib.sha1)(data).hexdigest()  # noqa: PLR2004


class PassFragments:
    """*reader*, asked by PR: an unread answer is *noted* (the PR, the answer)."""

    def __init__(self, reader: FragmentReader, noted: Callable[[int, Unread], None]) -> None:
        self.reader, self._noted = reader, noted

    def _told(self, pr: int, got: str | Unread) -> str | Unread:
        if isinstance(got, Unread):
            self._noted(pr, got)
        return got

    def now(self, pr: int, head: Head | Unread) -> str | Unread:
        return self._told(pr, self.reader.now(head))

    def at(self, pr: int, head: Head | Unread, when: str | datetime | None) -> str | Unread:
        return self._told(pr, self.reader.at(head, when))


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
