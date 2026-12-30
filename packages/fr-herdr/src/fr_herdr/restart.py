"""Restart idle Claude panes in place (spec 2026-10-06-driver-sessions-design §A).

`post_merge` rebuilds the tool env, so every other Claude session keeps the plugins it
loaded at start-up. This module restarts the idle ones on `--resume`, in the same pane,
with the same herdr agent name and launch flags.

The decisions are pure and kept apart from the herdr calls: `classify` (R2, the first
failing check names the reason), `kept_args` (which launch flags survive a restart),
`has_draft` and `has_background_work` (what the screen says), `transcript_path`.

The herdr surfaces parsed here are recorded from live herdr 0.9.1 under
`tests/fixtures/herdr/restart/` (see its README). Two things it found that the spec's
first draft did not know: `← 1 agent` is on the status line of every idle Claude, so it
alone is not evidence of background work (`N shells`, `N monitors`, the agent panel and a
count above one are);
and herdr accepts the pane's own agent name again right after `/exit`.

Claude Code 2.1.332 (spec 2026-11-30-herdr-restart-truth, probed live 2026-11-30) added
three more: a running subagent shows `↓ to manage` on the status line (with or without
`N shells`), its panel row can start with any glyph, and `/exit` with background work up
opens a "Background work is running" dialog whose option 2 moves the session to the
background (the pane is then a shell, and `claude attach <id>` resumes it). A restart
therefore never reads "claude left the foreground" as "the session ended": the shell must be
in front, the screen is read for what `/exit` really did, and a resume counts only once the
planned session id has held with the input box showing.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr.session_age import FRESH_SESSION_GRACE

from fr_herdr import managed, omp, opencode
from fr_herdr._herdr import (
    HerdrError,
    _run_herdr,
    agent_cwd,
    agent_session,
    poll,
    start_agent,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Collection

EXIT_TIMEOUT = 30.0
"""Seconds `claude` gets to leave the pane's foreground after `/exit` (R3)."""
RESUME_TIMEOUT = 90.0
"""Seconds the relaunched `claude` gets to report the same session id (R3)."""
RESUME_HOLD = 5.0
"""Seconds the planned session id must stay reported, with the input box up (R6)."""
POLL_INTERVAL = 1.0

_sleep = time.sleep
_clock = time.monotonic

IDLE_STATUSES = frozenset({"idle", "done"})

# flag -> how many values follow it: 0, 1, or "*" (every following non-flag token)
_KEPT: dict[str, int | str] = {
    "--model": 1,
    "--permission-mode": 1,
    "--dangerously-skip-permissions": 0,
    "--add-dir": "*",
    "--settings": 1,
    "--mcp-config": "*",
    "--plugin-dir": 1,
    "--agent": 1,
}
# The flags a restart replaces: the relaunch carries its own `--resume <id>`.
_DROPPED: dict[str, int | str] = {
    "--resume": "?",
    "-r": "?",
    "--continue": 0,
    "-c": 0,
    "--session-id": 1,
}


@dataclass(frozen=True)
class Skip:
    """A pane that is not restarted, and why (R2). No key is ever sent to it."""

    pane_id: str
    reason: str


@dataclass(frozen=True)
class Plan:
    """A pane that will be restarted."""

    pane_id: str
    name: str | None
    session_id: str
    cwd: str
    kept: tuple[str, ...]


@dataclass(frozen=True)
class UnknownFlag:
    """A launch argument a restart cannot carry over (a flag outside the kept set, or a
    positional): the pane is skipped rather than resumed without it (sr-14)."""

    flag: str


def kept_args(argv: list[str]) -> list[str] | UnknownFlag:
    """The launch flags (with their values) a relaunch repeats; `argv[0]` is `claude`."""
    kept: list[str] = []
    rest = argv[1:]
    i = 0
    while i < len(rest):
        token = rest[i]
        i += 1
        flag, eq, _value = token.partition("=")
        if not token.startswith("-"):
            return UnknownFlag(token)
        table = _KEPT if flag in _KEPT else _DROPPED if flag in _DROPPED else None
        if table is None:
            return UnknownFlag(flag)
        arity = table[flag]
        values: list[str] = []
        if not eq:
            if arity == 1 and i < len(rest):
                values, i = [rest[i]], i + 1
            elif arity in ("*", "?"):
                while i < len(rest) and not rest[i].startswith("-"):
                    values.append(rest[i])
                    i += 1
                    if arity == "?":
                        break
        if table is _KEPT:
            kept.append(token)
            kept.extend(values)
    return kept


def transcript_path(cwd: str, session_id: str) -> Path:
    """`<CLAUDE_CONFIG_DIR or ~/.claude>/projects/<slug>/<id>.jsonl`, where the slug is
    the cwd with every character outside `[A-Za-z0-9]` replaced by `-`: the one
    directory `claude --resume` searches from that cwd (never a glob over projects)."""
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    root = Path(config) if config else Path.home() / ".claude"
    return root / "projects" / re.sub(r"[^A-Za-z0-9]", "-", cwd) / f"{session_id}.jsonl"


_SGR = re.compile(r"\x1b\[([0-9;:]*)m")
_ANSI = re.compile(r"\x1b\[[0-9;:?]*[A-Za-z]")
_PROMPT = re.compile(r"^(?:\x1b\[[0-9;:]*m|\s)*❯")
_LINES = re.compile(r"\r?\n")


def _is_rule(line: str) -> bool:
    return _ANSI.sub("", line).strip().startswith("─")


def _live_prompt_index(lines: list[str]) -> int | None:
    """The input box's `❯` line: the last one that sits right under a horizontal rule.
    An earlier `❯` is the echo of a past message in the conversation, and a screen with
    no box at all (an overlay, a dialog) has no live prompt: None."""
    for idx in range(len(lines) - 1, 0, -1):
        if _PROMPT.match(lines[idx]) and _is_rule(lines[idx - 1]):
            return idx
    return None


def has_prompt(screen: str) -> bool:
    """True when the screen shows Claude's input box (so a draft can be judged at all)."""
    return _live_prompt_index(_LINES.split(screen)) is not None


def has_draft(screen: str) -> bool:
    """True when the input box holds text that is not rendered faint (SGR 2): on the
    prompt line, or on any continuation line down to the rule that closes the box.

    Claude draws its prompt suggestion faint right after the prompt
    (`❯\\xa0ESC[0mESC[2m<text>`), which a plain-text read cannot tell from typed input.
    A screen with no input box reports False; `classify` skips it as `no-prompt` first.
    """
    lines = _LINES.split(screen)
    idx = _live_prompt_index(lines)
    if idx is None:
        return False
    faint = False
    for n in range(idx, len(lines)):
        line = lines[n]
        if n > idx and _is_rule(line):
            break
        rest = line[_PROMPT.match(line).end() :] if n == idx else line  # type: ignore[union-attr]
        pos = 0
        for match in _SGR.finditer(rest):
            if _visible(rest[pos : match.start()]) and not faint:
                return True
            faint = _next_faint(faint, match.group(1))
            pos = match.end()
        if _visible(rest[pos:]) and not faint:
            return True
    return False


def _visible(text: str) -> str:
    return _ANSI.sub("", text).replace("\xa0", "").strip()


def _next_faint(faint: bool, params: str) -> bool:
    """The faint (SGR 2) state after one `ESC[<params>m`; a colour's operands are skipped,
    so the `2` in `38;2;r;g;b` is never read as "faint"."""
    codes = re.split(r"[;:]", params)
    i = 0
    while i < len(codes):
        code = codes[i] or "0"
        i += 1
        if code in ("38", "48"):
            mode = codes[i] if i < len(codes) else ""
            i += 1 + (3 if mode == "2" else 1 if mode == "5" else 0)
        elif code in ("0", "22"):
            faint = False
        elif code == "2":
            faint = True
    return faint


_SHELLS = re.compile(r"\b\d+ (?:shells?|monitors?)\b")
_AGENTS = re.compile(r"← (\d+) agents?\b")
_MANAGE = re.compile(r"↓ to manage")
_PANEL_HEAD = "⏺ main"


def has_background_work(screen: str) -> bool:
    """Something still runs under this Claude, read from the prompt line down (spec
    2026-11-30-herdr-restart-truth R1): the status line names shells or monitors, or says
    `↓ to manage` (a running subagent), or counts more than one agent (`← 1 agent` alone is on
    every idle Claude), or the agent panel (`⏺ main`) has a row under it, whatever glyph the row
    starts with. A `↓ to manage` in the conversation above the prompt is history, not evidence."""
    lines = _LINES.split(screen)
    idx = _live_prompt_index(lines)
    if idx is None:
        return False
    panel = False
    for line in lines[idx:]:
        text = _ANSI.sub("", line)
        if _SHELLS.search(text) or _MANAGE.search(text):
            return True
        found = _AGENTS.search(text)
        if found and int(found.group(1)) > 1:
            return True
        if panel and text.strip():
            return True
        if text.strip() == _PANEL_HEAD:
            panel = True
    return False


def classify(
    *,
    agent: dict[str, Any],
    screen: str,
    argv: list[str] | None,
    cwd: str,
    transcript_exists: bool,
    self_pane: str | None,
    excluded: Collection[str],
    age: float | None,
    grace: float,
) -> Skip | Plan:
    """R2 in a fixed order; the first failing check names the reason. With *grace* above
    zero, a claude process younger than it is `fresh` and one whose *age* could not be read
    is `age unreadable`: neither is ever restarted (2026-12-01-restart-fresh-sessions R3)."""
    pane = str(agent["pane_id"])
    status = str(agent.get("agent_status"))
    if status not in IDLE_STATUSES:
        return Skip(pane, f"status {status}")
    session = agent.get("agent_session") or {}
    session_id = session.get("value")
    if not session_id:
        return Skip(pane, "no-session")
    if argv is None:
        return Skip(pane, "no-process")
    if grace > 0 and age is None:
        return Skip(pane, "age unreadable")
    if grace > 0 and age is not None and age < grace:
        return Skip(pane, "fresh")
    if not transcript_exists:
        return Skip(pane, "no-transcript")
    kept = kept_args(argv)
    if isinstance(kept, UnknownFlag):
        return Skip(pane, f"unknown-flag {kept.flag}")
    if not has_prompt(screen):
        return Skip(pane, "no-prompt")
    if has_draft(screen):
        return Skip(pane, "draft")
    if has_background_work(screen):
        return Skip(pane, "background-work")
    if self_pane and pane == self_pane:
        return Skip(pane, "self")
    if pane in excluded:
        return Skip(pane, "excluded")
    return Plan(pane, agent.get("name") or None, str(session_id), cwd, tuple(kept))


@dataclass(frozen=True)
class Outcome:
    """How one pane's restart ended. *resume* is the command that resumes the pane by
    hand, set on every failure after `/exit` was sent."""

    pane_id: str
    ok: bool
    reason: str
    resume: str | None = None
    # what to do instead, when there is no command for it (a failure with its own recovery)
    hint: str = ""


@dataclass(frozen=True)
class PaneLine:
    """One report line: `ok|skip|fail`, the detail, the pane id and its tab label."""

    pane_id: str
    tab: str
    verdict: str
    detail: str
    resume: str | None = None
    # what an `ok` restart still owes the operator (batch-driver-truth R7: the agent's name
    # was not restored), shown on every verdict, unlike an `ok` line's detail
    note: str = ""

    def render(self) -> str:
        reason = f" {self.detail}" if self.detail and self.verdict != "ok" else ""
        note = f" ({self.note})" if self.note else ""
        return f"{self.verdict}{reason}{note}  {self.pane_id}  {self.tab}".rstrip()


@dataclass
class RestartReport:
    lines: list[PaneLine] = field(default_factory=list)
    dry_run: bool = True

    @property
    def failed(self) -> bool:
        return any(line.verdict == "fail" for line in self.lines)

    def summary(self) -> str:
        done = sum(1 for line in self.lines if line.verdict == "ok")
        skipped = sum(1 for line in self.lines if line.verdict == "skip")
        failed = sum(1 for line in self.lines if line.verdict == "fail")
        verb = "would restart" if self.dry_run else "restarted"
        unnamed = sum(1 for line in self.lines if line.note)
        tail = f", {unnamed} name(s) not restored" if unnamed else ""
        return f"{done} {verb}, {skipped} skipped, {failed} failed{tail}"


def _poll[T](check: Callable[[], T | None], *, timeout: float) -> T | None:
    """Call *check* until it answers something other than None, or *timeout* runs out.
    The one wait both the exit and the resume use."""
    return poll(check, timeout=timeout, clock=_clock, sleep=_sleep, interval=POLL_INTERVAL)


def _claude_process(info: dict[str, Any]) -> dict[str, Any] | None:
    procs = info.get("result", {}).get("process_info", {}).get("foreground_processes", [])
    for proc in procs:
        argv = proc.get("argv") or []
        if argv and Path(str(argv[0])).name == "claude":
            found: dict[str, Any] = proc
            return found
    return None


def _shell_cwd(info: dict[str, Any]) -> str | None:
    """The pane shell's cwd: the foreground process that is the shell itself (its pid is
    `shell_pid`), else the first foreground process that reports a cwd."""
    pinfo = info.get("result", {}).get("process_info", {})
    procs = [p for p in pinfo.get("foreground_processes", []) if p.get("cwd")]
    for proc in procs:
        if proc.get("pid") is not None and proc.get("pid") == pinfo.get("shell_pid"):
            return str(proc["cwd"])
    return str(procs[0]["cwd"]) if procs else None


_EXIT_DIALOG = re.compile(r"unsent feedback draft|Enter to review & send")
# Claude's background-work exit dialog: both lines, so a conversation quoting one is not it.
_BACKGROUND_DIALOG = (re.compile(r"Background work is running"), re.compile(r"Move to background"))
_MOVED = re.compile(r"moved to the background")
_BUSY_HINT = "wait for the background work to end, then rerun fr-herdr restart-idle --yes"
_AGENTS_HINT = "open the session from claude agents"
_ESC_RETURNS = re.compile(r"esc returns to it")
# The two reports Claude leaves in the shell when it leaves the pane: a clean exit's resume
# hint, or the id of a session it moved to the background. The LAST one on the screen is this
# exit's; an earlier one is shell history from another session.
_EXIT_REPORT = re.compile(r"Resume this session with|backgrounded · (\w+)")


def _shell_in_front(info: dict[str, Any]) -> bool:
    """The pane's own shell is a foreground process (its pid is `shell_pid`): what a pane
    that really left Claude shows, and what a pane that merely lost `claude` does not."""
    pinfo = info.get("result", {}).get("process_info", {})
    shell = pinfo.get("shell_pid")
    return shell is not None and any(
        p.get("pid") == shell for p in pinfo.get("foreground_processes", [])
    )


@dataclass(frozen=True)
class ExitState:
    """What `/exit` did (spec 2026-11-30-herdr-restart-truth R3-R5). *kind* is `gone`,
    `dialog`, `background-dialog` or `backgrounded`; *value* is the shell cwd (gone) or the
    background id (backgrounded, when shown); *esc* is whether the screen offers Esc back."""

    kind: str
    value: str | None = None
    esc: bool = False


def _exit_state(pane: str, seen: list[str] | None = None) -> ExitState | None:
    """Read processes and the visible screen once. While claude is in front, only a screen
    with no input box can be one of its exit screens (each replaces the box), so text quoted
    in a conversation never counts. Once claude is gone and the shell is in front, the last
    exit report on the screen decides between a clean exit and a backgrounded session.
    A poll that decides nothing records in *seen* whether claude still owned the pane, so a
    timeout can say which state it gave up in (l-errors-r2)."""
    info = _run_herdr(["pane", "process-info", "--pane", pane])
    raw = str(_run_herdr(["pane", "read", pane, "--source", "visible"]).get("raw", ""))
    text = _ANSI.sub("", raw)
    if _claude_process(info) is not None:
        if seen is not None:
            seen[:] = ["claude still in front"]
        if has_prompt(raw):
            return None
        if _EXIT_DIALOG.search(text):
            return ExitState("dialog")
        if all(rule.search(text) for rule in _BACKGROUND_DIALOG):
            return ExitState("background-dialog")
        if _MOVED.search(text):
            return ExitState("backgrounded", None, bool(_ESC_RETURNS.search(text)))
        return None
    if not _shell_in_front(info):
        if seen is not None:
            seen[:] = ["shell not in front"]
        return None
    reports = list(_EXIT_REPORT.finditer(text))
    if reports and reports[-1].group(1):
        return ExitState("backgrounded", reports[-1].group(1))
    return ExitState("gone", _shell_cwd(info))


def _resume_state(pane: str, planned: str) -> tuple[str, str | None] | None:
    """R6: `("match", None)` when claude is in front, shows its input box and `agent list`
    reports *planned* for the pane; `("mismatch", <id>)` when claude is in front and the pane
    reports another session; else None. Nothing before claude is in front counts: `agent list`
    can still show the pre-exit registration, or none yet."""
    if _claude_process(_run_herdr(["pane", "process-info", "--pane", pane])) is None:
        return None
    agents = _run_herdr(["agent", "list"]).get("result", {}).get("agents", [])
    entry = next(
        (a for a in agents if a.get("pane_id") == pane and a.get("agent") == "claude"), None
    )
    reported = (entry.get("agent_session") or {}).get("value") if entry else None
    if not reported:
        return None
    if reported != planned:
        return "mismatch", str(reported)
    screen = str(_run_herdr(["pane", "read", pane, "--source", "visible", "--ansi"]).get("raw", ""))
    return ("match", None) if has_prompt(screen) else None


def _start_named(plan: Plan) -> bool:
    """`agent start` on the pane under its own name, which the managed-pane checks and
    `herdr agent list` read (messages address the pane, R6). False when herdr refuses the name
    (`agent_name_taken`: another pane holds it), so the caller types the command.
    A pane whose shell is not up yet is retried, as the runner's own starts are."""
    argv = ["agent", "start", str(plan.name), "--kind", "claude", "--pane", plan.pane_id]
    try:
        start_agent(
            [*argv, "--", *plan.kept, "--resume", plan.session_id],
            run=_run_herdr,
            sleep=_sleep,
        )
    except HerdrError as exc:
        if exc.code == "agent_name_taken":
            return False
        raise
    return True


def _restore_name(plan: Plan) -> str | None:
    """R7 (spec 2026-11-30-batch-driver-truth): the typed fallback resumes a nameless agent;
    give it `plan.name` back. None when nothing was owed or it worked, else why not. A
    rename counts only once the listing reads it back (2026-12-01-restart-fresh-sessions
    R6). Never raises (l-errors-r3): `restart` returns an Outcome whatever the listing
    holds."""
    if not plan.name:
        return None
    try:
        here = _listed(plan.pane_id)
        if here is None:
            return f"pane {plan.pane_id} not listed"
        if here.get("name") == plan.name:
            return None
        _run_herdr(["agent", "rename", plan.pane_id, plan.name])
        back = _listed(plan.pane_id)
        if back is None:
            return f"pane {plan.pane_id} not listed"
        if back.get("name") != plan.name:
            return f"name still {back.get('name') or 'unset'}"
    except Exception as exc:  # noqa: BLE001 - a lost name is a note, never a failed restart
        return str(exc) or type(exc).__name__
    return None


def _listed(pane: str) -> dict[str, Any] | None:
    """*pane*'s `agent list` entry, or None when it is not listed. The runner's
    `_list_agents` guards, copied: importing the runner here is circular."""
    result = _run_herdr(["agent", "list"]).get("result")
    agents = result.get("agents") if isinstance(result, dict) else None
    if not isinstance(agents, list):
        raise HerdrError("herdr agent list returned no list of agents")
    return next((a for a in agents if isinstance(a, dict) and a.get("pane_id") == pane), None)


def _esc_failed(outcome: Outcome, exc: Exception) -> Outcome:
    """The Esc did not reach the pane, so it is still on Claude's dialog or background list,
    where Enter stops the work or opens another session: hand over no command, only the one
    safe key (l-errors-r1)."""
    return replace(
        outcome,
        reason=f"{outcome.reason} (esc failed: {exc})",
        resume=None,
        hint=f"press Esc in pane {outcome.pane_id} (never Enter), then {_BUSY_HINT}",
    )


def restart(plan: Plan) -> Outcome:
    """Restart one pane in place (R3): `/exit`, read what it did, relaunch on `--resume` from
    the cwd claude had, and count it ok only once the planned session id has held (spec
    2026-11-30-herdr-restart-truth). Background work is never touched: the dialog gets one Esc
    and a failure, a session moved to the background is never relaunched. Never raises: any
    failure is an Outcome."""
    pane = plan.pane_id
    # `command`: the pane's shell would run the user's alias or function of that name (#2067).
    command = shlex.join(["command", "claude", *plan.kept, "--resume", plan.session_id])
    cd = f"cd {shlex.quote(plan.cwd)}" if plan.cwd else ""
    # The by-hand line is correct from wherever the pane's shell is, so it carries the cd
    # unless the shell is known to be in claude's cwd already.
    hand = [command]
    step = "send /exit"
    sent = False

    def fail(
        reason: str, *, resume: str | None = None, bare: bool = False, hint: str = ""
    ) -> Outcome:
        """*bare*: the failure has no command to hand over, only the *hint*."""
        by_hand = None if bare else resume or (hand[0] if sent else None)
        return Outcome(pane, False, reason, by_hand, hint)

    def esc() -> None:
        _run_herdr(["pane", "send-keys", pane, "esc"])

    try:
        if cd:
            hand[0] = f"{cd} && {command}"
        _run_herdr(["pane", "send-text", pane, "/exit"])
        sent = True
        _run_herdr(["pane", "send-keys", pane, "enter"])
        step = "wait for exit"
        seen: list[str] = []
        state = _poll(lambda: _exit_state(pane, seen), timeout=EXIT_TIMEOUT)
        if state is None:
            if seen == ["claude still in front"]:
                # claude still owns the pane: a typed command would reach it as a message
                return fail(
                    "exit-timeout (claude still in front)",
                    bare=True,
                    hint=f"look at pane {pane}: claude still runs there and nothing was relaunched",
                )
            return fail(f"exit-timeout ({seen[0]})" if seen else "exit-timeout")
        if state.kind == "dialog":
            return fail("exit-dialog")
        if state.kind == "background-dialog":
            # The session is still in front with its work: never hand over a command, even
            # when the Esc itself fails (R7).
            busy = fail(
                "exit-background-work",
                bare=True,
                hint=_BUSY_HINT,
            )
            try:
                esc()
            except Exception as exc:  # noqa: BLE001 - the pane is left on the dialog
                return _esc_failed(busy, exc)
            return busy
        if state.kind == "backgrounded":
            # The session runs outside the pane: never relaunch it here (R5).
            if state.value:
                moved = fail("moved-to-background", resume=f"command claude attach {state.value}")
            else:
                moved = fail("moved-to-background", bare=True, hint=_AGENTS_HINT)
            if not state.esc:
                return moved
            try:
                esc()
            except Exception as exc:  # noqa: BLE001 - the pane is left on Claude's own screen
                return _esc_failed(moved, exc)
            # Esc brought the session back to the pane, still busy: nothing to type (R7).
            return fail("moved-to-background", bare=True, hint=_BUSY_HINT)
        shell_cwd = state.value
        if cd and shell_cwd and shell_cwd != plan.cwd:
            # claude ran in a directory the shell is no longer in (it `cd`ed, or was
            # started from elsewhere): `--resume` only finds the transcript from claude's.
            step = "cd to the session's directory"
            _run_herdr(["pane", "send-text", pane, cd])
            _run_herdr(["pane", "send-keys", pane, "enter"])
        elif shell_cwd == plan.cwd:
            hand[0] = command
        step = "agent start"
        if not plan.name or not _start_named(plan):
            step = "send claude command"
            _run_herdr(["pane", "send-text", pane, command])
            _run_herdr(["pane", "send-keys", pane, "enter"])
        step = "wait for resume"
        held: list[float] = []  # when the planned id was first seen; empty = not held

        def resumed() -> tuple[str, str | None] | None:
            seen = _resume_state(pane, plan.session_id)
            if seen is None or seen[0] != "match":
                held.clear()
                return seen
            if not held:
                held.append(_clock())
            return seen if _clock() - held[0] >= RESUME_HOLD else None

        result = _poll(resumed, timeout=RESUME_TIMEOUT)
        if result is None:
            return fail("resume-timeout")
        if result[0] == "mismatch":
            return fail(f"resumed {result[1]}, planned {plan.session_id}")
    except Exception as exc:  # noqa: BLE001  one pane's failure never stops the run (R4)
        return fail(f"{step}: {exc}")
    lost = _restore_name(plan)
    return Outcome(
        pane, True, "restarted" if lost is None else f"restarted; name not restored: {lost}"
    )


def restart_idle(
    *,
    yes: bool,
    exclude: Collection[str] = (),
    grace: float = FRESH_SESSION_GRACE.total_seconds(),
    omp_discard_drafts: bool = False,
) -> RestartReport:
    """List every claude pane, classify each, and restart the eligible ones serially
    (R1-R4). A dry run (`yes=False`) sends no key. One pane's failure never stops the next;
    the caller's own pane is `HERDR_PANE_ID`. A claude process younger than *grace* seconds
    is left alone; `0` turns the age check off. An omp pane is skipped unless
    *omp_discard_drafts*: fr cannot see a draft in its input box, and its exit clears one
    (spec 2026-12-15-omp-harness R18); the driver's restart never passes it."""
    agents = _run_herdr(["agent", "list"]).get("result", {}).get("agents", [])
    tabs = {
        t.get("tab_id"): str(t.get("label", ""))
        for t in _run_herdr(["tab", "list"]).get("result", {}).get("tabs", [])
    }
    self_pane = os.environ.get("HERDR_PANE_ID") or None
    report = RestartReport(dry_run=not yes)
    for listed in agents:
        if listed.get("agent") == "omp" and not omp_discard_drafts:
            report.lines.append(
                PaneLine(
                    str(listed["pane_id"]),
                    tabs.get(listed.get("tab_id"), ""),
                    "skip",
                    f"{omp.DRAFT_SKIP}; --omp-discard-drafts restarts it anyway",
                )
            )
            continue
        if listed.get("agent") in ("opencode", "omp"):
            pane = str(listed["pane_id"])
            managed_restart = (
                omp.restart_pane if listed.get("agent") == "omp" else opencode.restart_pane
            )
            oc_verdict, detail, recovery = managed_restart(pane, yes=yes, exclude=set(exclude))
            report.lines.append(
                PaneLine(pane, tabs.get(listed.get("tab_id"), ""), oc_verdict, detail, recovery)
            )
            continue
        if listed.get("agent") != "claude":
            continue
        pane = str(listed["pane_id"])
        tab = tabs.get(listed.get("tab_id"), "")
        try:
            # The listing above is only the roster: a pane that turned `working` while
            # an earlier pane was being restarted is judged on its status now.
            descriptor = managed.load(pane) if os.environ.get("HERDR_SOCKET_PATH") else None
            if descriptor and descriptor.checkpoint != "active":
                report.lines.append(
                    PaneLine(pane, tab, "skip", "pending managed operation; repair owed")
                )
                continue
            agent = _fresh(pane)
            if agent is None:
                report.lines.append(PaneLine(pane, tab, "skip", "gone"))
                continue
            verdict = classify(**_inputs(agent, self_pane, exclude, grace))
        except Exception as exc:  # noqa: BLE001  an unreadable pane is skipped, never fatal
            report.lines.append(PaneLine(pane, tab, "skip", f"unreadable: {exc}"))
            continue
        if isinstance(verdict, Skip):
            report.lines.append(PaneLine(pane, tab, "skip", verdict.reason))
        elif not yes:
            report.lines.append(PaneLine(pane, tab, "ok", "would restart"))
        else:
            try:
                with managed.pane_lock(pane):
                    descriptor = managed.load(pane)
                    if descriptor and descriptor.checkpoint != "active":
                        report.lines.append(
                            PaneLine(pane, tab, "skip", "pending managed operation; repair owed")
                        )
                        continue
                    current = _fresh(pane)
                    if (
                        current is None
                        or classify(**_inputs(current, self_pane, exclude, grace)) != verdict
                    ):
                        report.lines.append(PaneLine(pane, tab, "skip", "changed before mutation"))
                        continue
                    outcome = restart(verdict)
            except Exception as exc:  # noqa: BLE001 - lock losers/unknown observations send nothing
                report.lines.append(PaneLine(pane, tab, "skip", str(exc)))
                continue
            if outcome.ok:
                note = outcome.reason.removeprefix("restarted; ")
                report.lines.append(
                    PaneLine(pane, tab, "ok", "", note=note if note != "restarted" else "")
                )
            else:
                detail = f"{outcome.reason}; {outcome.hint}" if outcome.hint else outcome.reason
                report.lines.append(PaneLine(pane, tab, "fail", detail, outcome.resume))
    return report


def _fresh(pane: str) -> dict[str, Any] | None:
    """The pane's `agent list` entry as it is now, or None when it is gone."""
    agents = _run_herdr(["agent", "list"]).get("result", {}).get("agents", [])
    for agent in agents:
        if agent.get("pane_id") == pane and agent.get("agent") == "claude":
            found: dict[str, Any] = agent
            return found
    return None


def _inputs(
    agent: dict[str, Any], self_pane: str | None, exclude: Collection[str], grace: float
) -> dict[str, Any]:
    """What `classify` needs, read from herdr. A pane that is not idle is not read at all."""
    pane = str(agent["pane_id"])
    inputs: dict[str, Any] = {
        "agent": agent,
        "screen": "",
        "argv": None,
        "cwd": agent_cwd(agent) or "",
        "transcript_exists": False,
        "self_pane": self_pane,
        "excluded": frozenset(exclude),
        "age": None,
        "grace": grace,
    }
    session_id = agent_session(agent)
    if agent.get("agent_status") not in IDLE_STATUSES or not session_id:
        return inputs
    proc = _claude_process(_run_herdr(["pane", "process-info", "--pane", pane]))
    if proc is None:
        return inputs
    inputs["argv"] = [str(a) for a in proc["argv"]]
    if grace > 0 and isinstance(proc.get("pid"), int):
        inputs["age"] = _process_age(proc["pid"])
    inputs["cwd"] = str(proc.get("cwd") or inputs["cwd"])
    inputs["transcript_exists"] = transcript_path(inputs["cwd"], str(session_id)).is_file()
    inputs["screen"] = str(
        _run_herdr(["pane", "read", pane, "--source", "visible", "--ansi"]).get("raw", "")
    )
    return inputs


_ETIME = re.compile(r"^(?:(?:(\d+)-)?(\d+):)?(\d+):(\d+)$")


def _process_age(pid: int, *, run: Callable[..., Any] = subprocess.run) -> float | None:
    """How long process *pid* has run, in seconds, from `ps -o etime=` (`[[dd-]hh:]mm:ss`,
    the format macOS and Linux both print); None on any failure (R3)."""
    try:
        done = run(
            ["ps", "-o", "etime=", "-p", str(pid)], capture_output=True, text=True, timeout=5
        )
    except OSError, subprocess.SubprocessError:
        return None
    match = _ETIME.match(str(done.stdout or "").strip()) if done.returncode == 0 else None
    if match is None:
        return None
    days, hours, minutes, seconds = (int(g) if g else 0 for g in match.groups())
    return float(((days * 24 + hours) * 60 + minutes) * 60 + seconds)
