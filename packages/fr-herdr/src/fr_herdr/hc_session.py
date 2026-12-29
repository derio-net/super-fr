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
- The brief never rides a line the shell is given (it would land in the shell's history):
  it is written to a private file in fr's cache, and the line reads it (`p=$(<file)`).
"""

from __future__ import annotations

import glob
import json
import os
import re
import shlex
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr_herdr import _hc, managed, omp, opencode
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


class NothingSentError(SessionError):
    """hc refused a send before typing anything (`--if` saw another status), or fr refused it
    before asking hc: nothing reached the terminal, so the send may be made again."""


RESTORE_NO_PROMPT = (
    "omp's --restore takes no prompt (omp 19.7.0: the session goes on with its interrupted "
    "turn); a restored session is sent its brief once it takes input"
)


def quote(argv: list[str]) -> str:
    """One shell command line: every argument shell-quoted, so a model with spaces or
    quotes stays one argument."""
    return " ".join(shlex.quote(a) for a in argv)


def control(text: str, allowed: str = "\n\t") -> str | None:
    """The first control character of *text* that is not *allowed*, as `U+XXXX`, else None."""
    for ch in text:
        if (ord(ch) < 0x20 and ch not in allowed) or 0x7F <= ord(ch) <= 0x9F:
            return f"U+{ord(ch):04X}"
    return None


MAX_ARG_BYTES = 131072
"""Linux's limit on one argument of a program's argv (MAX_ARG_STRLEN, 32 pages), its NUL
counted: the brief is one argument of the harness's argv, so a longer one cannot start."""


def check_launch_text(harness: str, model: str, brief: str) -> None:
    """Refuse, before any terminal opens, text a harness must not be started with.

    The model is part of the line the shell is given, so a C0/C1 control character other than
    newline and tab (ESC, hence a bracketed-paste end `ESC[201~`; `^C`; ...) could end the
    paste or act as a key; the brief reaches the harness from a file, and is held to the same
    rule because a harness's input box may read one as a key. A brief that starts with `-`
    would be read as an option, and omp reads a leading `@` as a file to attach. The brief is
    one argument of the harness's argv, so one over `MAX_ARG_BYTES` is refused too."""
    for what, text in (("model", model), ("brief", brief)):
        bad = control(text)
        if bad:
            raise SessionError(f"the {what} holds the control character {bad}; refusing to launch")
    if brief.startswith("-"):
        raise SessionError("the brief starts with '-', which a harness would read as an option")
    if harness == "omp" and brief.startswith("@"):
        raise SessionError("the brief starts with '@', which omp would read as a file to attach")
    size = len(brief.encode()) + 1
    if size > MAX_ARG_BYTES:
        raise SessionError(
            f"the brief is {size} bytes with its NUL, over the {MAX_ARG_BYTES} bytes Linux allows "
            "a single argument (MAX_ARG_STRLEN); the harness could not start: shorten it"
        )


def launch_argv(
    harness: str, session: str, model: str, *, resume: bool = False, brief: str | None = None
) -> list[str]:
    """The argv fr starts a harness with: its own session id, on the batch's model.

    *brief*, when given, is the harness's first prompt in the argv (spec R3): Claude's
    positional prompt (run as typed, a leading slash command included), OpenCode's
    `--prompt` (run at launch on OpenCode v2.4.4, measured; `wait_prompt_taken` also serves an
    OpenCode that only fills its box with it) and omp's positional message on a fresh start.
    omp's `--restore` takes none (`RESTORE_NO_PROMPT`, #2077): a restored session is sent its
    brief once it takes input. An `hc send` into a running harness arrives wrapped in
    `<hc from=...>`, so it cannot carry a slash command. A line given to a shell never holds
    the brief itself: `launch_line` reads it from a private file into that same place.
    """
    if harness == "omp" and resume and brief:
        raise SessionError(RESTORE_NO_PROMPT)
    if harness == "claude":
        argv = ["claude", "--model", model, "--resume" if resume else "--session-id", session]
        return [*argv, "--", brief] if brief else argv
    if harness == "omp":
        args = omp.restore_args(session, model) if resume else omp.start_args(session, model)
        return ["omp", *args, *(["--", brief] if brief else [])]
    argv = ["opencode", *opencode.launch_args(session)]
    return [*argv, "--prompt", brief] if brief else argv


def brief_file(address: str) -> Path:
    """The private file a launch line reads the brief from, beside the terminal's descriptor."""
    return managed.path_for(address, "hc").with_suffix(".brief")


def write_brief(address: str, text: str) -> Path:
    """Write *text* to the terminal's brief file, readable by the user alone (0600)."""
    path = brief_file(address)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)  # an old file would keep its old mode
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(text)
    return path


def drop_brief(address: str) -> None:
    """Remove the terminal's brief file: once the harness took the brief, or on a failure."""
    brief_file(address).unlink(missing_ok=True)


def brief_line(checkout: str, argv: list[str], flag: str, brief: Path, cd: bool) -> str:
    """`[cd <checkout> &&] p=$(<brief) && command <argv> <flag> "$p"`: the brief reaches the
    harness as one word read by the shell (OpenCode's `--prompt`, the positional prompt after
    `--` for Claude and omp); none of it is on the line, so none of it reaches the shell's history.
    Every step is chained with `&&`, so a failed cd or brief read launches nothing. The shell
    drops the brief's trailing newlines, as every command substitution does."""
    head = f"cd {shell_word(checkout)} && " if cd else ""
    return f'{head}p=$(<{shell_word(str(brief))}) && {shell_line(argv)} {flag} "$p"'


def launch_line(
    address: str, harness: str, session: str, model: str, brief: str, *, resume: bool = False
) -> str:
    """The line a fresh terminal's shell is sent to start the harness (dispatch, recovery):
    with a brief, the brief is written to the terminal's brief file and the line reads it."""
    if harness == "omp" and resume and brief:
        raise SessionError(RESTORE_NO_PROMPT)
    argv = launch_argv(harness, session, model, resume=resume)
    if not brief:
        return shell_line(argv)
    flag = "--prompt" if harness == "opencode" else "--"
    return brief_line("", argv, flag, write_brief(address, brief), cd=False)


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


def wrong_shell(info: dict[str, Any], address: str) -> str | None:
    """Why fr must not send a launch line to terminal *address* (*info*, its `hc get`): its
    own shell is not bash or zsh, the shells the line is written and measured for. None when
    it is one of them."""
    shell = shell_name(info)
    if shell in SHELLS:
        return None
    return (
        f"terminal {address}'s shell is {shell or 'unknown'}, not bash or zsh: fr's launch line "
        "is written for those; nothing was sent"
    )


def shell_in_front(info: dict[str, Any]) -> bool:
    """The terminal's shell, not a program it started, is the foreground process."""
    fg = foreground(info)
    return fg is not None and fg.get("pid") is not None and fg.get("pid") == info.get("pid")


def read_text(address: str) -> str:
    return str(_hc._run_hc(["read", address]).get("text", ""))


_FR_FOOTER = re.compile(r"fr ⎇ \S+|\S+ · no fr-isolation|— · —")
"""The whole line fr's own omp extension puts below omp's status line inside a git repo
(`formatSegment`, `fr-harness-core/src/segment.ts`; both are held to
`tests/fixtures/fr-status-segment.json`). omp gives each extension's status a row of its own
there, so with another one, or any other text, the layout is not recognised."""


def input_empty(harness: str | None, screen: str) -> bool | None:
    """Whether *harness*'s input box on *screen* (`hc read`'s plain text) is empty: True,
    False (a draft), or None when fr cannot tell (spec 2026-12-batch-operator-wait-alerts R12).

    - omp: the box is the line between the last two full-width rules, blank when empty after
      a turn in every state (a form included, so the status must be read too). Typed text
      starts at its left edge and is a draft; a fresh omp shows a hint far to the right,
      which fr does not take for an empty box. Below the box stands omp's status line alone, or
      that and fr's own footer (`_FR_FOOTER`); any other layout is None.
    - Claude: the line between the last two rules is `❯` and the box; `❯` alone is empty,
      and any text is None, since plain text cannot tell a draft from Claude's suggestion.
    - OpenCode: its `┃` rows (`_opencode_box`).

    A screen without the box, and any other harness, is None."""
    if harness == "opencode":
        return _opencode_box(screen)
    if harness not in ("omp", "claude"):
        return None
    lines = screen.splitlines()
    width = max((len(line.rstrip()) for line in lines), default=0)
    rules = [i for i, line in enumerate(lines) if _is_rule(line, width)]
    if len(rules) < 2:
        return None
    below = [line for line in lines[rules[-1] + 1 :] if line.strip()]
    if harness == "omp" and not (
        len(below) == 1 or (len(below) == 2 and _FR_FOOTER.fullmatch(below[1].strip()))
    ):
        return None
    rows = [line.replace("\u00a0", " ").rstrip() for line in lines[rules[-2] + 1 : rules[-1]]]
    if harness == "omp":
        if not any(rows):
            return True
        return False if any(row[:3].strip() for row in rows) else None
    written = [row.strip() for row in rows if row.strip()]
    if len(written) != 1 or not written[0].startswith("❯"):
        return None
    return True if written[0] == "❯" else None


def _is_rule(line: str, width: int) -> bool:
    """A rule of `─` from column 0 across the screen's full *width*, as omp and Claude draw
    above and below their box: a rule pasted into a draft starts further in."""
    drawn = line.rstrip()
    return len(drawn) == width and width >= 20 and set(drawn) == {"─"}


def _opencode_box(screen: str) -> bool | None:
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
) -> dict[str, Any]:
    """Wait for the harness to be the foreground and report ready; raise on a dialog.

    OpenCode must also show its input box, empty. (A launch with `--prompt` waits with
    `wait_prompt_taken` instead.)"""
    seen: dict[str, Any] = {}

    def check() -> dict[str, Any] | None:
        info = get(address)
        seen.clear()
        seen.update(info)
        _refuse_blocked(info, harness, address)
        if (
            status_state(info) in READY
            and harness_in_foreground(info, harness, session)
            and (harness != "opencode" or input_empty(harness, read_text(address)) is True)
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


RUNNING = READY | {"working"}


def wait_running(
    address: str,
    harness: str,
    session: str | None,
    *,
    timeout: float = READY_TIMEOUT,
    sleep: Callable[[float], None] | None = None,
    clock: Callable[[], float] | None = None,
) -> dict[str, Any]:
    """Wait for a restored harness to be the foreground on *session* and report a status:
    ready, or working on the turn it resumed (an omp `--restore` goes on with its interrupted
    turn, #2077). A dialog raises; a stall puts the terminal's last lines in the error."""
    seen: dict[str, Any] = {}

    def check() -> dict[str, Any] | None:
        info = get(address)
        seen.clear()
        seen.update(info)
        _refuse_blocked(info, harness, address)
        if status_state(info) in RUNNING and harness_in_foreground(info, harness, session):
            return info
        return None

    up = poll(check, timeout=timeout, clock=clock or _clock, sleep=sleep or _sleep, interval=1.0)
    if up is None:
        tail = _tail(address)
        raise SessionError(
            f"{harness} in {address} did not come up on session {session} within "
            f"{timeout:.0f}s (status {status_state(seen)!r}); nothing was sent"
            + (f"; its last lines:\n{tail}" if tail else "")
        )
    return up


def _tail(address: str, lines: int = 12) -> str:
    """The last lines of the terminal's screen, best effort (never raises). None of a terminal
    hc reports blocked: its screen holds a question or a permission prompt, whose text never
    leaves the session (spec 2026-12-batch-operator-wait-alerts R17)."""
    try:
        if status_state(get(address)) == "blocked":
            return ""
        text = read_text(address)
    except _hc.HcError:
        return ""
    return "\n".join(text.rstrip().splitlines()[-lines:])


def turn_count(info: dict[str, Any]) -> int:
    """hc's turn count for the terminal (0 when it gives none). It is the terminal's, not the
    harness's: a relaunched harness carries the count on (measured, hc 0.1.23)."""
    turn = info.get("turn")
    return turn if isinstance(turn, int) and not isinstance(turn, bool) else 0


def turn_started(info: dict[str, Any], after: int = 0) -> bool:
    """hc reports the turn started: status working, or a turn count above *after*, the count
    the terminal had before the harness was launched (0 for a fresh terminal)."""
    return status_state(info) == "working" or turn_count(info) > after


def took_brief(info: dict[str, Any], harness: str, session: str | None, after: int = 0) -> bool:
    """The harness fr launched (in front, on *session*) has started on its brief: a turn
    started (`turn_started`), or a session record of it is working (OpenCode asking a question
    mid-turn reads `blocked` while its record works)."""
    return harness_in_foreground(info, harness, session) and (
        turn_started(info, after) or working_records(info)
    )


def _refuse_blocked(info: dict[str, Any], harness: str, address: str) -> None:
    """Raise on a dialog: a block names its kind alone, since `status.msg` is the question's
    or the prompt's text (R17); an error keeps hc's message."""
    state = status_state(info)
    if state in ("blocked", "error"):
        status = info.get("status") or {}
        said = status.get("msg") if state == "error" else None
        what = " ".join(str(w) for w in (status.get("kind"), said) if w)
        raise SessionError(
            f"{harness} in {address} is {state}"
            + (f" ({what})" if what else "")
            + "; answer it, then retry"
        )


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
    after: int = 0,
) -> dict[str, Any]:
    """Wait for the brief's first turn (R3): the harness is the foreground and hc reports it
    working or a turn above *after* (the terminal's count before the launch). A dialog raises;
    a stall puts the terminal's last lines in the error and is never retried."""
    seen: dict[str, Any] = {}

    def check() -> dict[str, Any] | None:
        info = get(address)
        seen.clear()
        seen.update(info)
        _refuse_blocked(info, harness, address)
        if turn_started(info, after) and harness_in_foreground(info, harness, session):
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


SETTLED_SECONDS = 5.0
"""How long a full box must stand with hc's `status_ms` unmoved before enter (t8-r1)."""


def wait_prompt_taken(
    address: str,
    session: str | None,
    *,
    after: int = 0,
    on_enter: Callable[[], None] | None = None,
    timeout: float = READY_TIMEOUT,
    sleep: Callable[[float], None] | None = None,
    clock: Callable[[], float] | None = None,
) -> dict[str, Any]:
    """Wait until an OpenCode launched with `--prompt` took the brief (gh#2072).

    OpenCode v2.4.4 runs `--prompt` at launch (measured: hc reads it working within a second,
    then idle a turn later with an empty box), so the launch is the submission and the wait is
    for the turn: working, or a turn count above *after* (the terminal's count before the
    launch).

    UNMEASURED: an OpenCode that only fills its box with the prompt. No such version was ever
    observed; the branch is kept so one would still run. Enter would submit the brief a second
    time if OpenCode runs it itself, so it is pressed only once the box is full, OpenCode idle
    and hc's `status_ms` unmoved for `SETTLED_SECONDS` of fr's own reads (settled, never a
    count of reads); a missing `status_ms` never settles. Then *on_enter* runs, enter is
    pressed once and the turn is awaited. A dialog raises; a stall puts the last lines in the
    error."""
    seen: dict[str, Any] = {}
    now = clock or _clock
    settled: dict[str, Any] = {}  # the status_ms seen with a full box, and since when

    def check() -> tuple[str, dict[str, Any]] | None:
        info = get(address)
        seen.clear()
        seen.update(info)
        _refuse_blocked(info, "opencode", address)
        if not harness_in_foreground(info, "opencode", session):
            settled.clear()
            return None
        if turn_started(info, after):
            return "started", info
        mark = info.get("status_ms")
        full = status_state(info) in READY and input_empty("opencode", read_text(address)) is False
        if not full or not isinstance(mark, int) or isinstance(mark, bool):
            settled.clear()
            return None
        if settled.get("mark") != mark:
            settled.update(mark=mark, since=now())
            return None
        return ("filled", info) if now() - settled["since"] >= SETTLED_SECONDS else None

    found = poll(check, timeout=timeout, clock=now, sleep=sleep or _sleep, interval=1.0)
    if found is None:
        tail = _tail(address)
        raise SessionError(
            f"opencode in {address} did not start a turn within {timeout:.0f}s "
            f"(status {status_state(seen)!r}, turn {turn_count(seen)}, before the launch "
            f"{after}); the terminal is not retried blindly"
            + (f"; its last lines:\n{tail}" if tail else "")
        )
    how, info = found
    if how == "started":
        return info
    if on_enter is not None:
        on_enter()
    press_enter(address)
    return wait_turn_started(
        address, "opencode", session, timeout=timeout, sleep=sleep, clock=clock, after=after
    )


def reported_harness(info: dict[str, Any]) -> str | None:
    """The harness hc's status reports for the terminal (`status.app`), else None."""
    status = info.get("status")
    app = status.get("app") if isinstance(status, dict) else None
    return APPS.get(str(app)) if app else None


def done_still(address: str, harness: str | None, session: str | None = None) -> str | None:
    """Why text must not be sent to a terminal read `done` a moment ago, else None. hc has no
    `--if done`, so the terminal is read again: it must still be `done` AND have *harness* (on
    *session*) in front. A harness that exited while hc still reports `done` would leave the
    text to its shell, typed as a command line (t8 R2)."""
    info = get(address)
    state = status_state(info)
    if state != "done":
        return f"is {state} now"
    if not harness or not harness_in_foreground(info, harness, session):
        return f"has no {harness or 'harness'} in front now (its shell may be)"
    return None


def send_guard(
    address: str, status: str, harness: str | None, session: str | None = None
) -> tuple[str | None, str | None]:
    """The `--if` of a send to *address*, read *status* a moment ago, and why it must not go
    (None when it may). hc itself refuses an `idle` or `working` terminal whose status changed
    meanwhile (`--if`); it has no `--if done`, so a done one is read again (`done_still`). Any
    other status is refused here."""
    if status in ("idle", "working"):
        return status, None
    if status == "done":
        return None, done_still(address, harness, session)
    return None, f"is {status}"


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
            raise NothingSentError(
                f"{address} is no longer {if_status}; nothing was typed"
            ) from exc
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
    """*argv* as the line that runs it. The terminal's shell is interactive, so a bare program
    name would be looked up among the user's aliases and functions first; `command` runs the
    program on PATH with exactly these arguments (#2067, measured under bash and zsh)."""
    return " ".join(["command", *(shell_word(a) for a in argv)])


def typable(line: str) -> list[str]:
    """The keys that make a shell run *line*: an `eval` of a backtick `printf` that holds every
    byte of *line* in octal, so that `"`, `$`, `_` and the rest never have to be typed."""
    octal = "".join(f"\\{b:03o}" for b in line.encode())
    return ["space" if ch == " " else ch for ch in f"eval `printf '{octal}'`"]


def type_line(address: str, line: str) -> None:
    """Type *line* into the terminal's shell and press enter. Only for a shell that is the
    foreground (the caller has checked): into a harness the same keys would be a message.

    The keys go in chunks of `KEY_CHUNK`. A chunk hc refuses after the first leaves part of the
    line typed: while the shell is still in front, `ctrl+u` clears it, and the error says a
    partial line may remain either way. Enter is never pressed on a partial line."""
    keys = typable(line)
    for start in range(0, len(keys), KEY_CHUNK):
        try:
            _hc._run_hc(["keys", address, "--", *keys[start : start + KEY_CHUNK]])
        except _hc.HcError as exc:
            if start == 0:
                raise
            raise _hc.HcError(
                f"{exc}; typing stopped after {start} of {len(keys)} keys, so a partial line "
                f"may remain in {address}'s shell" + _clear_partial(address),
                exc.kind,
            ) from exc
    press_enter(address)


def _clear_partial(address: str) -> str:
    """Press `ctrl+u` if the terminal's shell is in front; say what was done (never raises)."""
    try:
        if not shell_in_front(get(address)):
            return " (the shell is not in front: nothing was cleared; inspect it)"
        _hc._run_hc(["keys", address, "ctrl+u"])
    except _hc.HcError as err:
        return f" (clearing it with ctrl+u failed: {err}; inspect it)"
    return " (ctrl+u was pressed to clear it; inspect it before retrying)"


OMP_HEADER_LINES = 4
"""Lines of an omp session file read for its `session` header (omp 19.7.0 writes it second,
after a title line)."""


def omp_sessions() -> Path:
    return Path.home() / ".omp" / "agent" / "sessions"


def _omp_header(path: Path) -> dict[str, Any] | None:
    """The `{"type": "session", "id": ..., "cwd": ...}` line near the top of an omp session file,
    else None (unreadable, or no such line where omp writes it). A line that does not parse (omp
    rewrites its title line in place, so a read can catch it torn) is skipped, not fatal."""
    try:
        with path.open(encoding="utf-8") as handle:
            for _ in range(OMP_HEADER_LINES):
                line = handle.readline()
                if not line:
                    return None
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if isinstance(entry, dict) and entry.get("type") == "session":
                    return entry
    except OSError, ValueError:  # ValueError: bytes that are not UTF-8
        return None
    return None


def omp_folders(cwd: str) -> list[str]:
    """The folders omp's measured rule gives *cwd*, as given and resolved (#2073): below home
    `-<path below home, '/' as ->`, elsewhere `--<path, '/' as ->--`. Only where to look first:
    the header still decides, and a miss falls back to every folder."""
    home, names = Path.home(), []
    for here in dict.fromkeys((Path(cwd), Path(cwd).resolve())):
        if here.is_relative_to(home) and here != home:
            names.append("-" + str(here.relative_to(home)).replace("/", "-"))
        else:
            names.append("--" + str(here).strip("/").replace("/", "-") + "--")
    return list(dict.fromkeys(names))


def _omp_match(path: Path, session: str, want: Path) -> bool:
    """*path*'s header names *session* and an absolute cwd that resolves to *want*."""
    header = _omp_header(path)
    where = header.get("cwd") if header else None
    if not header or header.get("id") != session or not isinstance(where, str):
        return False
    if not Path(where).is_absolute():  # it would resolve against fr's own working directory
        return False
    try:
        return Path(where).resolve() == want
    except OSError, ValueError:  # a corrupt header cwd (a NUL byte) is no match
        return False


def omp_session_file(cwd: str, session: str) -> Path | None:
    """omp's session file for *session* started in *cwd* (D8): `<sessions>/<folder>/<time>_<id>
    .jsonl` whose header names *session* and a cwd that is *cwd* once both are resolved.

    omp's rule for `<folder>` is its own (it keeps `.`, resolves symlinks first and has a
    separate form for the temp directory, #2073). So the folders its measured rule gives are read
    first, then, only on a miss, every folder; the header decides either way."""
    want = Path(cwd).resolve()
    name = f"*_{glob.escape(session)}.jsonl"
    base = omp_sessions()
    first = [p for f in omp_folders(cwd) for p in sorted((base / f).glob(name))]
    for path in first:
        if _omp_match(path, session, want):
            return path
    for path in sorted(base.glob(f"*/{name}")):
        if path not in first and _omp_match(path, session, want):
            return path
    return None
