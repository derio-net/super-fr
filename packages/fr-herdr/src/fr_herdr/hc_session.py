"""Observe, launch and submit over hc (spec 2026-12-herdr-core-runner A, B).

The hc counterparts of the classic modules' observe/launch/submit, over `hc get`, `hc send`
and `hc read`. hc reports no session id: identity is the foreground argv fr launched
(which carries the id) and the harness's own session file for that id (R4).

Measured on hc 0.1.23 (tests/fixtures/hc/README.md):

- A harness started from the terminal's shell reports `status` (`idle`, `working`, `done`,
  `blocked`) and stops reporting when the shell returns to the foreground; a terminal with
  no status is a plain shell.
- `hc send` to a shell that never ran a reporting program types the text plain
  (`started: null`); after one has reported, a send to the shell is wrapped in an
  `<hc from=...>` note. So fr types a launch command with `hc send` only into a terminal
  it has just opened (dispatch, recovery) and never into a shell that ran a harness.
"""

from __future__ import annotations

import re
import shlex
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr_herdr import _hc, omp, opencode
from fr_herdr._herdr import poll

if TYPE_CHECKING:
    from collections.abc import Callable

READY_TIMEOUT = 120.0
"""Seconds the harness has to report ready after it is launched."""
READY = frozenset({"idle", "done"})
BINARY = {"claude": "claude", "opencode": "opencode", "omp": "omp"}
APPS = {"claude-code": "claude", "opencode": "opencode", "omp": "omp"}
"""hc's `status.app` for each harness it reports."""

_sleep = time.sleep
_clock = time.monotonic


class SessionError(Exception):
    """The harness did not come up, or did not take the brief; the message says why."""


def quote(argv: list[str]) -> str:
    """One shell command line: every argument shell-quoted, so a model with spaces or
    quotes stays one argument."""
    return " ".join(shlex.quote(a) for a in argv)


def _control(text: str) -> str | None:
    for ch in text:
        if (ord(ch) < 0x20 and ch not in "\n\t") or 0x7F <= ord(ch) <= 0x9F:
            return f"U+{ord(ch):04X}"
    return None


def check_launch_text(harness: str, model: str, brief: str) -> None:
    """Refuse, before any terminal opens, text that must not be pasted into a shell line.

    The launch line is typed into an interactive shell, so a C0/C1 control character other
    than newline and tab (ESC, hence a bracketed-paste end `ESC[201~`; `^C`; ...) could end
    the paste or act as a key. A brief that starts with `-` would be read as an option, and
    omp reads a leading `@` as a file to attach."""
    for what, text in (("model", model), ("brief", brief)):
        bad = _control(text)
        if bad:
            raise SessionError(f"the {what} holds the control character {bad}; refusing to launch")
    if brief.startswith("-"):
        raise SessionError("the brief starts with '-', which a harness would read as an option")
    if harness == "omp" and brief.startswith("@"):
        raise SessionError("the brief starts with '@', which omp would read as a file to attach")


def launch_argv(
    harness: str, session: str, model: str, *, resume: bool = False, brief: str | None = None
) -> list[str]:
    """The argv fr starts a harness with: its own session id, on the batch's model.

    *brief* rides the command line as the harness's first prompt (spec R3): Claude's
    positional prompt (run as typed, a leading slash command included), OpenCode's
    `--prompt` (fills the input box; fr presses enter once it shows) and omp's positional
    message. An `hc send` into a running harness arrives wrapped in `<hc from=...>`, so it
    cannot carry a slash command.
    """
    if harness == "claude":
        argv = ["claude", "--model", model, "--resume" if resume else "--session-id", session]
        return [*argv, "--", brief] if brief else argv
    if harness == "omp":
        args = omp.restore_args(session, model) if resume else omp.start_args(session, model)
        return ["omp", *args, *(["--", brief] if brief else [])]
    argv = ["opencode", *opencode.launch_args(session)]
    return [*argv, "--prompt", brief] if brief else argv


def get(address: str) -> dict[str, Any]:
    return _hc._run_hc(["get", address])


def status_state(info: dict[str, Any]) -> str | None:
    status = info.get("status")
    state = status.get("state") if isinstance(status, dict) else None
    return str(state) if state else None


def foreground(info: dict[str, Any]) -> dict[str, Any] | None:
    fg = info.get("foreground")
    return fg if isinstance(fg, dict) else None


def harness_in_foreground(info: dict[str, Any], harness: str, session: str | None = None) -> bool:
    """The harness (not the shell) is the foreground, and its argv names *session*."""
    fg = foreground(info)
    argv = fg.get("argv") if fg else None
    if not argv or Path(str(argv[0])).name != BINARY[harness]:
        return False
    if fg and fg.get("pid") == info.get("pid"):
        return False
    return session is None or session in argv


def working_records(info: dict[str, Any]) -> bool:
    """A `records` entry (a Claude subagent, an OpenCode session) is working."""
    records = info.get("records")
    return isinstance(records, dict) and any(
        isinstance(r, dict) and r.get("state") == "working" for r in records.values()
    )


def shell_name(info: dict[str, Any]) -> str:
    """The terminal's own shell program, from the argv it was started with (`-zsh` and
    `/bin/zsh` both read `zsh`)."""
    argv = info.get("argv")
    return Path(str(argv[0])).name.lstrip("-") if argv else ""


def shell_in_front(info: dict[str, Any]) -> bool:
    """The terminal's shell, not a program it started, is the foreground process."""
    fg = foreground(info)
    return fg is not None and fg.get("pid") is not None and fg.get("pid") == info.get("pid")


def read_text(address: str) -> str:
    return str(_hc._run_hc(["read", address]).get("text", ""))


def opencode_input_empty(screen: str) -> bool | None:
    """Plain-text readiness of OpenCode's input box (D4): the trailing block of `┃` rows
    is the input rows plus the model line; a draft is any text in a row above the model
    line. None when no box is on screen."""
    block: list[str] = []
    for line in screen.splitlines():
        if line.lstrip().startswith("┃"):
            block.append(line.lstrip().removeprefix("┃").strip())
        elif block and not line.strip():
            continue
        elif block and line.lstrip().startswith("╹"):
            break
        elif block:
            block = []
    if len(block) < 2:
        return None
    return not any(block[:-1])


def wait_ready(
    address: str,
    harness: str,
    session: str | None,
    *,
    timeout: float = READY_TIMEOUT,
    sleep: Callable[[float], None] | None = None,
    clock: Callable[[], float] | None = None,
    prefilled: bool = False,
) -> dict[str, Any]:
    """Wait for the harness to be the foreground and report ready; raise on a dialog.

    OpenCode must also show its input box: empty, or with *prefilled* holding the text a
    `--prompt` put there."""
    want_empty = not prefilled
    seen: dict[str, Any] = {}

    def check() -> dict[str, Any] | None:
        info = get(address)
        seen.clear()
        seen.update(info)
        state = status_state(info)
        if state in ("blocked", "error"):
            status = info.get("status") or {}
            raise SessionError(
                f"{harness} in {address} is {state} ({status.get('kind') or ''} "
                f"{status.get('msg') or ''}); answer it, then retry".replace("  ", " ")
            )
        if (
            state in READY
            and harness_in_foreground(info, harness, session)
            and (harness != "opencode" or opencode_input_empty(read_text(address)) is want_empty)
        ):
            return info
        return None

    ready = poll(check, timeout=timeout, clock=clock or _clock, sleep=sleep or _sleep, interval=1.0)
    if ready is None:
        tail = _tail(address)
        raise SessionError(
            f"{harness} in {address} did not report ready within {timeout:.0f}s "
            f"(status {status_state(seen)!r})" + (f"; its last lines:\n{tail}" if tail else "")
        )
    return ready


def _tail(address: str, lines: int = 12) -> str:
    """The last lines of the terminal's screen, best effort (never raises)."""
    try:
        text = read_text(address)
    except _hc.HcError:
        return ""
    return "\n".join(text.rstrip().splitlines()[-lines:])


def turn_started(info: dict[str, Any]) -> bool:
    """hc reports the turn started: status working, or a turn count above 0."""
    turn = info.get("turn")
    return status_state(info) == "working" or (isinstance(turn, int) and turn > 0)


def press_enter(address: str) -> None:
    _hc._run_hc(["keys", address, "enter"])


def wait_turn_started(
    address: str,
    harness: str,
    session: str | None,
    *,
    timeout: float = READY_TIMEOUT,
    sleep: Callable[[float], None] | None = None,
    clock: Callable[[], float] | None = None,
) -> dict[str, Any]:
    """Wait for the brief's first turn (R3): the harness is the foreground and hc reports it
    working or a turn above 0. A dialog raises; a stall puts the terminal's last lines in
    the error and is never retried."""
    seen: dict[str, Any] = {}

    def check() -> dict[str, Any] | None:
        info = get(address)
        seen.clear()
        seen.update(info)
        state = status_state(info)
        if state in ("blocked", "error"):
            status = info.get("status") or {}
            raise SessionError(
                f"{harness} in {address} is {state} ({status.get('kind') or ''} "
                f"{status.get('msg') or ''}); answer it, then retry".replace("  ", " ")
            )
        if turn_started(info) and harness_in_foreground(info, harness, session):
            return info
        return None

    started = poll(
        check, timeout=timeout, clock=clock or _clock, sleep=sleep or _sleep, interval=1.0
    )
    if started is None:
        tail = _tail(address)
        raise SessionError(
            f"{harness} in {address} did not start a turn within {timeout:.0f}s "
            f"(status {status_state(seen)!r}); the terminal is not retried blindly"
            + (f"; its last lines:\n{tail}" if tail else "")
        )
    return started


def submit(address: str, text: str, *, if_status: str | None = None) -> None:
    """Send *text* to the harness; hc must report the turn started. A stall is never
    retried blindly: the text may already sit in the input box. *if_status* makes hc type
    only while the terminal has exactly that status (`idle` or `working`)."""
    args = ["send", address, text]
    if if_status:
        args += ["--if", if_status]
    try:
        reply = _hc._run_hc(args)
    except _hc.HcError as exc:
        if exc.kind == "status_mismatch":
            raise SessionError(f"{address} is no longer {if_status}; nothing was typed") from exc
        raise
    if reply.get("started") is not True:
        raise SessionError(
            f"hc did not start a turn in {address} (reply {reply!r}); the text may already "
            "be in its input box: read the terminal before retrying"
        )


# --- typing a command into a shell that has run a harness (spec R8) -------------------------
#
# `hc send` into such a shell is wrapped in `<hc from=...>` (hc-d3), so a command is typed
# with `hc keys`, one key a character. Measured on hc 0.1.23 (plan journal hc-d10): hc keys
# types letters, digits, space and ' , - . / ; = [ \ ] ` only; `"`, `$`, `_`, `(`, `)`, `<`
# and every other shifted character is refused, and `shift+4` types `4`. So the line to run is
# written as `eval `printf '<octal of every byte>'``, which uses only typable keys.

SHELLS = frozenset({"bash", "zsh"})
"""The shells the typed form is known to work in (measured under both)."""
KEY_CHUNK = 200
_PLAIN = re.compile(r"[A-Za-z0-9/.-]+")


def shell_word(text: str) -> str:
    """*text* as one shell word made of letters, digits, `-`, `.`, `/` and, for anything else,
    a `$'...'` word holding every other byte as a hex escape: no quote, backslash-newline or glob
    character is left for the shell to read, and a space never splits it."""
    if _PLAIN.fullmatch(text):
        return text
    out = "".join(chr(b) if b < 0x80 and chr(b).isalnum() else f"\\x{b:02x}" for b in text.encode())
    return f"$'{out}'"


def shell_line(argv: list[str]) -> str:
    return " ".join(shell_word(a) for a in argv)


def typable(line: str) -> list[str]:
    """The keys that make a shell run *line*: an `eval` of a backtick `printf` that holds every
    byte of *line* in octal, so that `"`, `$`, `_` and the rest never have to be typed."""
    octal = "".join(f"\\{b:03o}" for b in line.encode())
    return ["space" if ch == " " else ch for ch in f"eval `printf '{octal}'`"]


def type_line(address: str, line: str) -> None:
    """Type *line* into the terminal's shell and press enter. Only for a shell that is the
    foreground (the caller has checked): into a harness the same keys would be a message."""
    keys = typable(line)
    for start in range(0, len(keys), KEY_CHUNK):
        _hc._run_hc(["keys", address, "--", *keys[start : start + KEY_CHUNK]])
    press_enter(address)


def omp_session_dir(cwd: str) -> Path:
    """omp's folder for sessions started in *cwd* (D8): under the home directory it is
    `-<path below home, non-alphanumerics as ->`, elsewhere `--<path>--` the same way."""
    base = Path.home() / ".omp" / "agent" / "sessions"
    here, home = Path(cwd), Path.home()
    if here.is_relative_to(home) and here != home:
        return base / ("-" + re.sub(r"[^A-Za-z0-9]", "-", str(here.relative_to(home))))
    return base / ("--" + re.sub(r"[^A-Za-z0-9]", "-", cwd).strip("-") + "--")


def omp_session_file(cwd: str, session: str) -> Path | None:
    """omp's session file for *session*: `<sessions>/<folder>/<time>_<id>.jsonl`."""
    found = sorted(omp_session_dir(cwd).glob(f"*_{session}.jsonl"))
    return found[0] if found else None
