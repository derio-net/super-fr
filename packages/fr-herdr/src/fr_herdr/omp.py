"""omp (oh-my-pi) under herdr: the integration gate, launch argv, identity, exit and restore.

Grounding: tests/fixtures/herdr/omp/README.md (herdr 0.9.5, omp 19.6.1; plan journal omp-h7).

- **herdr's own omp integration is required.** Without `herdr integration install omp`, herdr
  reads an omp pane as `idle` for every moment of a run and reports no session for it, so
  fr could restart a working session and could not confirm which session a pane holds. Every
  dispatch, restart, replacement and recovery reads `herdr integration status` first and
  refuses unless omp's line reads `current` (an `outdated` one is refused too: herdr's own
  fix for it is the same command).
- **fr chooses the session id.** A dispatch launches `omp --session-id <uuid> --model <m>`
  with a uuid fr generated, and records it in `managed.Descriptor.session`. Restart,
  replacement and recovery reopen it with `omp --restore <uuid> --model <m>`
  (`restore_args`, the one relaunch argv), so the run's turn and its subagents carry on;
  none of them submits a brief. A session with no recorded uuid is refused by name, before
  any herdr call about its pane.
- **Exit** is one `agent send-keys <name> C-c C-c` (a single C-c only clears omp's prompt).
- **Identity.** herdr reports the session as the path of omp's session file, whose name ends
  in `_<uuid>.jsonl`; `session_of` reads the uuid from it.

No omp screen was captured, so nothing here reads one: readiness and idleness are herdr's
`agent_status` and `interactive_ready`, which the integration makes truthful.
"""

from __future__ import annotations

import os
import re
import shlex
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fr_herdr import managed, opencode
from fr_herdr._herdr import HerdrError, _run_herdr, poll, start_agent

INSTALL = "herdr integration install omp"
EXIT_KEYS = ("C-c", "C-c")
TIMEOUT = 30.0
# A restored session that resumed its turn takes input only when the turn ends: how long a
# recovery HOLD waits for that before its submission is recorded uncertain.
INPUT_TIMEOUT = 300.0
DRAFT_SKIP = "omp draft not observable"
DRAFT_REFUSAL = (
    "fr cannot see a draft in omp's input box, and exiting omp clears it; pass "
    "--discard-drafts (alias --discard-omp-draft) to acknowledge that a draft there "
    "would be discarded"
)
IDLE = frozenset({"idle", "done"})

_clock = time.monotonic
_sleep = time.sleep

Run = Callable[..., dict[str, Any]]

_SESSION_FILE = re.compile(
    r"_([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.jsonl$"
)


def integration_refusal(run: Run) -> str | None:
    """Why omp work may not start under this herdr, or None when its integration is current."""
    why = "without it herdr reads an omp pane as idle forever and reports no session id"
    try:
        raw = str(run(["integration", "status"]).get("raw", ""))
    except HerdrError as exc:
        return f"cannot read `herdr integration status` ({exc}); run `{INSTALL}`: {why}"
    for line in raw.splitlines():
        if line.startswith("omp:"):
            state = line.removeprefix("omp:").strip()
            if state.startswith("current"):
                return None
            shown = state.split(" (/", 1)[0]
            return f"herdr's omp integration is {shown}: run `{INSTALL}` first; {why}"
    return f"`herdr integration status` names no omp integration: run `{INSTALL}`; {why}"


def require_integration(run: Run, error: type[Exception] = HerdrError) -> None:
    reason = integration_refusal(run)
    if reason:
        raise error(reason)


def missing_session(d: managed.Descriptor | None, pane: str) -> str | None:
    """The refusal for an omp pane fr has no recorded session id for, else None."""
    if d is not None and d.session:
        return None
    return (
        f"omp session in pane {pane} has no recorded session id (fr records it only when it "
        "dispatched the session itself); refusing: --restore needs it"
    )


def require_session(d: managed.Descriptor | None, pane: str) -> str:
    reason = missing_session(d, pane)
    if reason or d is None or not d.session:
        raise managed.ManagedError(reason or "omp session id missing")
    return d.session


def new_session() -> str:
    return str(uuid.uuid4())


def start_args(session: str, model: str) -> list[str]:
    return ["--session-id", session, "--model", model]


def restore_args(session: str, model: str) -> list[str]:
    """The one omp relaunch argv: restart, replacement and recovery all build it here."""
    return ["--restore", session, "--model", model]


def session_of(agent: dict[str, Any]) -> str | None:
    """The uuid of the omp session a `herdr agent list` entry reports, else None."""
    session = agent.get("agent_session")
    if not isinstance(session, dict) or session.get("agent") != "omp":
        return None
    value = session.get("value")
    match = _SESSION_FILE.search(str(value)) if session.get("kind") == "path" and value else None
    return match[1] if match else None


def process(info: dict[str, Any]) -> dict[str, Any] | None:
    """The one foreground omp process of a `pane process-info`, else None."""
    procs = info.get("result", {}).get("process_info", {}).get("foreground_processes", [])
    if len(procs) != 1:
        return None
    proc: dict[str, Any] = procs[0]
    argv = proc.get("argv") or []
    return proc if argv and Path(str(argv[0])).name == "omp" else None


def argv_matches(proc: dict[str, Any], d: managed.Descriptor) -> bool:
    argv = proc.get("argv")
    if not d.session or not isinstance(argv, list):
        return False
    return argv[1:] in (start_args(d.session, d.model), restore_args(d.session, d.model))


def _agent(pane: str, run: Run) -> dict[str, Any] | None:
    agents = run(["agent", "list"]).get("result", {}).get("agents", [])
    found = [a for a in agents if isinstance(a, dict) and a.get("pane_id") == pane]
    return found[0] if len(found) == 1 else None


def identity_problem(agent: dict[str, Any] | None, d: managed.Descriptor) -> str | None:
    if agent is None:
        return "missing or ambiguous live omp agent"
    if agent.get("agent") != "omp" or agent.get("name") != d.name:
        return "live identity mismatch"
    if session_of(agent) != d.session:
        return "herdr reports another omp session (or none) for the pane"
    return None


def eligible(
    d: managed.Descriptor,
    exclude: set[str],
    *,
    run: Run,
    restart: bool = True,
    working_ok: bool = False,
) -> dict[str, Any]:
    """An active, idle, ready omp under *d*'s identity, running *d*'s session in its checkout.

    *working_ok* also accepts a session that is `working`: a restored session that resumed
    its turn is a restore that worked, not a failed one."""
    if d.checkpoint != "active":
        raise managed.ManagedError(f"unresolved managed checkpoint {d.checkpoint}; repair owed")
    if restart:
        managed.restart_admission(d)
    if d.pane == os.environ.get("HERDR_PANE_ID") or d.pane in exclude:
        raise managed.ManagedError("self or excluded")
    agent = _agent(d.pane, run)
    problem = identity_problem(agent, d)
    if problem:
        raise managed.ManagedError(problem)
    assert agent is not None
    status = agent.get("agent_status")
    ready = status in IDLE and agent.get("interactive_ready") is True
    if not ready and not (working_ok and status == "working"):
        raise managed.ManagedError(f"omp is {agent.get('agent_status')}, not idle and ready")
    proc = process(run(["pane", "process-info", "--pane", d.pane]))
    if (
        not proc
        or not proc.get("pid")
        or not argv_matches(proc, d)
        or proc.get("cwd") != d.checkout
    ):
        raise managed.ManagedError("foreground omp process/session/model/cwd is unknown or changed")
    return proc


def _poll[T](check: Callable[[], T | None], timeout: float = TIMEOUT) -> T | None:
    return poll(check, timeout=timeout, clock=_clock, sleep=_sleep)


def wait_ready(
    d: managed.Descriptor, *, run: Run, working_ok: bool = False, timeout: float = TIMEOUT
) -> dict[str, Any]:
    """Bounded wait until herdr reports *d*'s omp session idle and ready in its pane (or,
    with *working_ok*, running a turn it resumed)."""

    def ready() -> dict[str, Any] | None:
        try:
            return eligible(
                d.model_copy(update={"checkpoint": "active"}),
                set(),
                run=run,
                restart=False,
                working_ok=working_ok,
            )
        except managed.ManagedError:
            return None

    proc = _poll(ready, timeout)
    if proc is None:
        state = "running" if working_ok else "idle and ready"
        raise HerdrError(f"omp session {d.session} not {state} in {d.pane}; no prompt sent")
    return proc


def wait_input(d: managed.Descriptor, *, run: Run) -> dict[str, Any]:
    """Bounded wait until a restored session takes input: its resumed turn, if any, ended."""
    return wait_ready(d, run=run, timeout=INPUT_TIMEOUT)


def brief(d: managed.Descriptor) -> str:
    """What a restore submits: nothing (the session carries on its own turn), except the
    recovery HOLD, which overrides carrying on as it does for Claude and OpenCode."""
    return managed.reconstruct(d) if d.recovery_hold else ""


def exit_to_shell(d: managed.Descriptor, *, run: Run) -> None:
    """C-c C-c, then a bounded wait for the pane's shell, in *d*'s checkout."""
    run(["agent", "send-keys", d.name, *EXIT_KEYS])
    cwd = _poll(lambda: opencode.shell_cwd(run(["pane", "process-info", "--pane", d.pane])))
    if cwd is None:
        raise HerdrError("exit-timeout: foreground shell not confirmed")
    if cwd != d.checkout:
        if not Path(d.checkout).is_dir():
            raise HerdrError("stable checkout is unavailable")
        run(["pane", "send-text", d.pane, f"cd {shlex.quote(d.checkout)}"])
        run(["pane", "send-keys", d.pane, "enter"])
        if not _poll(
            lambda: (
                True
                if opencode.shell_cwd(run(["pane", "process-info", "--pane", d.pane])) == d.checkout
                else None
            )
        ):
            raise HerdrError("shell-cwd-timeout")


def relaunch(d: managed.Descriptor, *, run: Run, sleep: Callable[[float], None]) -> None:
    """`omp --restore <uuid> --model <m>` in *d*'s pane under its name, then wait for it."""
    session = require_session(d, d.pane)
    start_agent(
        ["agent", "start", d.name, "--kind", "omp", "--pane", d.pane, "--",
         *restore_args(session, d.model)],
        run=run,
        sleep=sleep,
    )  # fmt: skip
    wait_ready(d, run=run, working_ok=True)


def hand_command(d: managed.Descriptor) -> str:
    return f"cd {shlex.quote(d.checkout)} && " + shlex.join(
        ["command", "omp", *restore_args(str(d.session), d.model)]
    )


def restart_pane(pane: str, *, yes: bool, exclude: set[str]) -> tuple[str, str, str | None]:
    """Restart one idle omp pane on `--restore`: `(verdict, detail, by-hand command)`.

    The descriptor's uuid is checked before any herdr call about the pane; then herdr's omp
    integration; then live eligibility, again under the pane lock. Every uncertain outcome
    keeps a non-active checkpoint, which a later restart skips.
    """
    try:
        loaded = managed.load(pane)
    except managed.ManagedError as exc:
        return "skip", str(exc), None
    if loaded is not None and loaded.harness != "omp":
        return "skip", f"pane {pane} holds a managed {loaded.harness} descriptor, not omp", None
    reason = missing_session(loaded, pane)
    if reason or loaded is None:
        return "skip", reason or "", None
    d: managed.Descriptor = loaded
    try:
        refusal = integration_refusal(_run_herdr)
        if refusal:
            return "skip", refusal, None
        original = eligible(d, exclude, run=_run_herdr)
        if not yes:
            return "ok", "would restart on --restore", None
        with managed.pane_lock(pane):
            if managed.load(pane) != d or eligible(d, exclude, run=_run_herdr) != original:
                return "skip", "identity/process changed before mutation", None

            def checkpoint(state: str) -> None:
                nonlocal d
                d = d.model_copy(update={"checkpoint": state})
                managed.save(d)

            checkpoint("prepared")
            try:
                exit_to_shell(d, run=_run_herdr)
                checkpoint("source-exited")
                checkpoint("launch-started")
                relaunch(d, run=_run_herdr, sleep=_sleep)
                checkpoint("target-ready")
                checkpoint("active")
                return "ok", "", None
            except Exception as exc:  # noqa: BLE001 - one pane never stops the next
                return (
                    "fail",
                    f"{d.checkpoint}: {exc}; inspect pane {pane} before acting",
                    hand_command(d),
                )
    except Exception as exc:  # noqa: BLE001 - an unreadable observation is a skip, not input
        return "skip", str(exc), None
