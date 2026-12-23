"""What a runner says about a holder: present, absent, or one of three silences (R3, R10).

- `silent`: the runner was asked from the right place and refused, failed, or does not know.
  Only this starts R10's hour.
- `elsewhere`: the runner cannot be asked from here (another terminal server or none, or a
  runner this fr lacks while the server runs). Nothing is wrong with the slot.
- `server-gone`: the terminal server the slot was reserved from no longer runs.

An `absent` counts only when the asker and the holder see the same terminal server, because
another server does not list the session at all. A runner without a terminal server has no
place, and its `absent` counts as it is. This module imports no runner package: the loader and
the work item factory come in.
"""

from __future__ import annotations

import os
import socket
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from fr.capacity.model import Holder, Unread

AnswerState = Literal["present", "absent", "silent", "elsewhere", "server-gone"]
PRESENT = frozenset({"idle", "working", "blocked", "done"})
SERVERS: Mapping[str, str] = {"herdr": "HERDR_SOCKET_PATH", "herdr-core": "HC_TERMINAL_SOCKET"}
"""The variable naming the terminal server's socket, per runner that has one."""
ALIVE_TIMEOUT = 2.0


class RunnerMissing(Exception):  # noqa: N818 - reads as the state it names
    """No package in this fr registers the runner."""


@dataclass(frozen=True)
class Answer:
    state: AnswerState
    detail: str = ""


def server_place(runner: str, env: Mapping[str, str] = os.environ) -> str | None:
    """The terminal server a caller of *runner* sees: its socket's resolved path, or None."""
    var = SERVERS.get(runner)
    value = env.get(var) if var else None
    return str(Path(value).resolve()) if value else None


def server_alive(place: str, timeout: float = ALIVE_TIMEOUT) -> bool | Unread:
    """False only when the socket is missing or refuses. Any other failure proves nothing, so
    it is `Unread` with its reason."""
    probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    probe.settimeout(timeout)
    try:
        probe.connect(place)
    except FileNotFoundError, ConnectionRefusedError:
        return False
    except OSError as exc:
        return Unread(reason=_one_line(exc))
    finally:
        probe.close()
    return True


def _one_line(exc: BaseException) -> str:
    return " ".join(str(exc).split()) or type(exc).__name__


@dataclass(frozen=True)
class RunnerAnswers:
    """Ask each runner once about all its holders. Called with the holders, it returns an
    `Answer` per holder token, and never raises."""

    load: Callable[[str], Any]
    """Builds a runner by name; raises `RunnerMissing` when none is installed."""
    item: Callable[[str], Any]
    """The runner's work item for an item id."""
    place: Callable[[str], str | None] = server_place
    alive: Callable[[str], bool | Unread] = server_alive

    def __call__(self, holders: Sequence[Holder]) -> dict[str, Answer]:
        out: dict[str, Answer] = {}
        by_runner: dict[str, list[Holder]] = {}
        unsure: dict[str, str] = {}
        for holder in holders:
            alive = True if holder.place is None else self.alive(holder.place)
            if isinstance(alive, Unread):
                unsure[holder.token] = alive.reason
            if alive is False:
                out[holder.token] = Answer(
                    "server-gone",
                    f"the terminal server it was reserved from ({holder.place}) no longer runs",
                )
            else:
                by_runner.setdefault(holder.session.runner, []).append(holder)
        for runner, group in by_runner.items():
            said = self._ask(runner, group)
            here = self.place(runner) if runner in SERVERS else None
            for holder in group:
                answer = _from_here(runner, holder, said[holder.token], here)
                if answer.state == "elsewhere" and holder.token in unsure:
                    # "ask there" helps only when there is a server there to ask
                    answer = Answer(
                        "silent",
                        f"{answer.detail}; whether that server still runs could not be checked: "
                        f"{unsure[holder.token]}",
                    )
                out[holder.token] = answer
        return out

    def _ask(self, runner: str, group: list[Holder]) -> dict[str, Answer]:
        def every(state: AnswerState, detail: str) -> dict[str, Answer]:
            return {h.token: Answer(state, detail) for h in group}

        try:
            loaded = self.load(runner)
        except RunnerMissing as exc:
            why = _one_line(exc)
            return {
                h.token: Answer(
                    "elsewhere", f"{why}: ask with an fr that has it, from a terminal of {h.place}"
                )
                if h.place is not None
                else Answer("silent", why)
                for h in group
            }
        except Exception as exc:  # noqa: BLE001 - a broken runner is a silence, never a crash
            return every("silent", f"runner `{runner}` could not be loaded: {_one_line(exc)}")
        statuses = getattr(loaded, "session_statuses", None)
        if not callable(statuses):
            return every("silent", f"runner `{runner}` cannot report session status")
        out: dict[str, Answer] = {}
        items: list[Any] = []
        asked: list[Holder] = []
        for holder in group:
            try:
                items.append(self.item(holder.session.item))
                asked.append(holder)
            except Exception as exc:  # noqa: BLE001 - an id the runner cannot take
                out[holder.token] = Answer("silent", f"not a work item: {_one_line(exc)}")
        if not asked:
            return out
        try:
            refusal = loaded.preflight(items)
        except Exception as exc:  # noqa: BLE001
            return out | every("silent", f"runner `{runner}` preflight failed: {_one_line(exc)}")
        if refusal:
            return out | every("silent", f"runner `{runner}` refuses: {' '.join(refusal.split())}")
        try:
            found = dict(statuses(items))
        except Exception as exc:  # noqa: BLE001
            return out | every(
                "silent", f"runner `{runner}` failed to report sessions: {_one_line(exc)}"
            )
        for holder in asked:
            out[holder.token] = _judge(runner, found.get(holder.session.item))
        return out


def _judge(runner: str, value: object) -> Answer:
    if value in PRESENT:
        return Answer("present", str(value))
    if value == "absent":
        return Answer("absent", f"runner `{runner}` lists no session for it")
    if value is None:
        return Answer("silent", f"runner `{runner}` did not report it")
    if value == "unknown":
        return Answer("silent", f"runner `{runner}` says its state is unknown")
    return Answer("silent", f"runner `{runner}` said {value!r}, which fr does not know")


def _from_here(runner: str, holder: Holder, answer: Answer, here: str | None) -> Answer:
    """What *answer* is worth when the asker sees the terminal server *here*. Another server
    can say a session is present; its `absent` and its failures say nothing about the slot."""
    if runner not in SERVERS or answer.state not in ("absent", "silent"):
        return answer
    if holder.place is None:
        if answer.state == "silent":
            return answer
        return Answer(
            "silent",
            "absent, but the slot was reserved outside any terminal server, "
            "so no server can say it ended",
        )
    if here == holder.place:
        return answer
    asked = f"from {here}" if here else f"outside any `{runner}` terminal server"
    return Answer(
        "elsewhere",
        f"asked {asked}, but the slot was reserved from {holder.place}: "
        f"ask from a terminal of that server ({answer.detail})",
    )
