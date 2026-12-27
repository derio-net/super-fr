"""The commit a branch was at, at a given time, from the forge's push log (spec
2026-12-batch-landing-evidence R3, R4, R11).

The forge sets the time of each move of a branch, so its log says where the branch was
when a PR merged; a date written in a commit says nothing of that. `PushLog` reads the
moves newest first and only as far back as it is asked, so one log serves every question
about one branch. It knows nothing of gates, clients or repositories: a move is anything
with `at`, `before` and `after` (`fr.ghclient.HeadChange`).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from datetime import datetime
from typing import NamedTuple, Protocol

from fr.triage.timestamps import parse_aware

_ZERO = "0" * 40


class PushLogCutError(Exception):
    """The log cannot be followed further back: it ends with no creation of the branch, or
    runs past the page cap. Once the log read so far
    holds the fetched tip, no later read reaches further, so what it cuts off can never be
    told; before that, the log may only lag."""


class PushLogReadError(Exception):
    """The log could not be read this time (the forge failed, answered no page, answered a page
    or a cursor twice, or keeps no such log). A later read may succeed. *cause* names the
    failure in words that do not change from read to read (a forge's message carries request ids
    and times); the error's type when none."""

    def __init__(self, message: str, *, cause: str = "") -> None:
        super().__init__(message)
        self.cause = cause


class Move(Protocol):
    @property
    def at(self) -> str: ...
    @property
    def before(self) -> str: ...
    @property
    def after(self) -> str: ...


class At(NamedTuple):
    """The commit the branch was at."""

    commit: str
    newest: bool = False
    """`before` only: the answer is the newest move the log holds, so a later push may be
    missing from it."""


class Untold(NamedTuple):
    """Why the commit cannot be told; *final* when no later read can tell it."""

    why: str
    final: bool
    cause: str = ""
    """What a once-only report keys on when *why* holds text that changes from read to read
    (a forge's message); empty when *why* is that already."""
    absent: bool = False
    """`before` only: the branch did not exist yet."""
    oldest: str = ""
    """`before` only: the oldest commit the log knows, when the log is cut before the time."""


class PushLog:
    """The moves of one branch, newest first, read on demand and kept."""

    def __init__(self, moves: Iterable[Move]) -> None:
        self._moves: Iterator[Move] = iter(moves)
        self._seen: list[tuple[datetime | None, Move]] = []
        self._end: str | None = None  # why there are no more moves, once known
        self._failed = ""  # the read failed, rather than the log being cut: its stable cause
        self._created = False

    def _next(self) -> tuple[datetime | None, Move] | None:
        """The next older move, or None at the end of the log (`_end` then says why)."""
        if self._end is not None or self._created:
            return None
        try:
            move = next(self._moves)
        except StopIteration:
            self._end = "the push log ends with no creation of the branch"
            return None
        except PushLogCutError as exc:
            self._end = f"the push log does not reach back to the merge ({exc})"
            return None
        except PushLogReadError as exc:
            kind = exc.cause or type(exc.__cause__ or exc).__name__
            self._end = f"the push log could not be read ({exc})"
            self._failed = f"the push log could not be read ({kind})"
            return None
        entry = (parse_aware(move.at), move)
        self._seen.append(entry)
        self._created = move.before == _ZERO
        return entry

    def at(self, when: str | None, tip: str) -> At | Untold:
        """The commit the branch was at, at *when*, the forge's time of the merge, checked
        against *tip*, the branch's tip as fetched here."""
        moment = _moment(when)
        if isinstance(moment, Untold):
            return moment
        for index, stamp, move in self._walk():
            if stamp is None:
                return _unreadable(move)
            if stamp == moment:
                return Untold("a push has the same time as the merge", True)
            if stamp < moment:
                joined = self._joined(index)
                if joined is not None:
                    return joined
                if all(m.after != tip for _, m in self._seen[: index + 1]):
                    return Untold("the push log does not yet hold the fetched tip", False)
                return At(move.after)
        if self._created:
            return Untold("the branch did not exist when the PR merged", True)
        assert self._end is not None
        held = any(m.after == tip for _, m in self._seen)  # else the log may lag
        return Untold(self._end, held and not self._failed, self._failed)

    def before(self, when: str | None) -> At | Untold:
        """The commit the branch was at just before *when*: a push in that very second is
        after it. It needs no fetched tip, so its `At` says when it is the newest move the
        log holds, and its `Untold` says when the branch did not exist yet and, for a log
        cut before *when*, the oldest commit the log knows."""
        moment = _moment(when)
        if isinstance(moment, Untold):
            return moment
        for index, stamp, move in self._walk():
            if stamp is None:
                return _unreadable(move)
            if stamp < moment:
                joined = self._joined(index)
                return joined if joined is not None else At(move.after, newest=index == 0)
        if self._created:
            return Untold("the branch did not exist when the PR merged", True, absent=True)
        assert self._end is not None
        oldest = self._seen[-1][1].before if self._seen and not self._failed else ""
        return Untold(self._end, False, self._failed, oldest=oldest)

    def _walk(self) -> Iterator[tuple[int, datetime | None, Move]]:
        """The moves newest first, those already read and then the rest, each read once."""
        index = 0
        while True:
            entry = self._seen[index] if index < len(self._seen) else self._next()
            if entry is None:
                return
            yield index, entry[0], entry[1]
            index += 1

    def _joined(self, index: int) -> Untold | None:
        """Why the move at *index* is no answer: it deletes the branch, or the moves from it
        to the newest do not join up. None when it is one."""
        moves = [move for _, move in self._seen[: index + 1]]
        if moves[-1].after == _ZERO:
            return Untold("the branch was deleted when the PR merged", True)
        for newer, older in zip(moves, moves[1:], strict=False):
            if newer.before != older.after:
                return Untold(
                    f"two neighbouring pushes do not join up ({older.after[:12]} then "
                    f"{newer.before[:12]})",
                    False,
                )
        return None


def _moment(when: str | None) -> datetime | Untold:
    if when is None:
        return Untold("the merge time is not known", False)
    moment = parse_aware(when)
    if moment is None:
        return Untold(f"the merge time {when!r} cannot be read", False)
    return moment


def _unreadable(move: Move) -> Untold:
    return Untold(f"the push log holds a time that cannot be read ({move.at!r})", False)
