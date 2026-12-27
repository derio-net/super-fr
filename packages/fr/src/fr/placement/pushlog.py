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
    """The log cannot be followed further back: it ends with no creation of the branch,
    hands out a page or a cursor twice, or runs past the page cap. Once the log read so far
    holds the fetched tip, no later read reaches further, so what it cuts off can never be
    told; before that, the log may only lag."""


class PushLogReadError(Exception):
    """The log could not be read this time (the forge failed, or keeps no such log). A
    later read may succeed. *cause* names the failure in words that do not change from read to
    read (a forge's message carries request ids and times); the error's type when none."""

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


class Untold(NamedTuple):
    """Why the commit cannot be told; *final* when no later read can tell it."""

    why: str
    final: bool
    cause: str = ""
    """What a once-only report keys on when *why* holds text that changes from read to read
    (a forge's message); empty when *why* is that already."""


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
        if when is None:
            return Untold("the merge time is not known", False)
        moment = parse_aware(when)
        if moment is None:
            return Untold(f"the merge time {when!r} cannot be read", False)
        index = 0
        while True:
            entry = self._seen[index] if index < len(self._seen) else self._next()
            if entry is None:
                if self._created:
                    return Untold("the branch did not exist when the PR merged", True)
                assert self._end is not None
                held = any(m.after == tip for _, m in self._seen)  # else the log may lag
                return Untold(self._end, held and not self._failed, self._failed)
            stamp, move = entry
            if stamp is None:
                return Untold(f"the push log holds a time that cannot be read ({move.at!r})", False)
            if stamp == moment:
                return Untold("a push has the same time as the merge", True)
            if stamp < moment:
                break
            index += 1
        return self._checked(index, tip)

    def _checked(self, index: int, tip: str) -> At | Untold:
        """`At` the move at *index* once the moves from it to the newest join up and hold
        *tip*."""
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
        if all(move.after != tip for move in moves):
            return Untold("the push log does not yet hold the fetched tip", False)
        return At(moves[-1].after)
