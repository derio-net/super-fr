"""Restart idle sessions in place under hc (spec 2026-12-herdr-core-runner R7, R8).

The hc counterpart of `restart.restart_idle`. A session is restarted in its own terminal,
which keeps its address: the harness's exit keys return the terminal's shell to the
foreground, and the relaunch is typed into that shell with `hc keys` (`hc send` into a shell
that has run a harness is wrapped in `<hc from=...>`; hc_session explains the typed form).

- **No draft is visible.** hc cannot show whether an input box holds a draft, and every
  exit key discards one. So nothing here exits a harness unless the caller acknowledged that
  (`discard_drafts`); the driver never does, and counts the sessions it left alone.
- **Exit keys** (measured, plan journal hc-d5): `ctrl+c ctrl+c` in one `hc keys` call for
  Claude and omp; for OpenCode one `ctrl+c`, and a second only while it is still the
  foreground. No key is pressed only to clear the box: every one exits a harness whose box
  is empty.
- **Relaunch.** Claude `--resume <id>` and omp `--restore <id>` carry on the same session.
  OpenCode starts a fresh model-pinned session with the reconstructed brief, which a file in
  fr's cache hands to `--prompt` (read by the shell, never typed). OpenCode v2.4.4 runs it at
  launch, so the typed line is the submission (gh#2072); one that only fills its box gets enter
  (`hc_session.wait_prompt_taken`).
- Each step writes the descriptor checkpoint the classic restarts write. A refusal before any
  key puts the descriptor back to `active`: nothing happened. A failure after a key leaves its
  checkpoint, which every later restart, message and replacement skips until `repair` (`fr-herdr
  repair <address> --yes`) finds the harness fr recorded back in front and makes it active.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr.session_age import FRESH_SESSION_GRACE

from fr_herdr import _hc, hc_session, managed, omp, opencode
from fr_herdr._herdr import poll
from fr_herdr.restart import (
    PaneLine,
    RestartReport,
    UnknownFlag,
    kept_args,
    transcript_path,
)
from fr_herdr.restart import _process_age as process_age

if TYPE_CHECKING:
    from collections.abc import Callable, Collection

EXIT_TIMEOUT = 30.0
"""Seconds a harness has to leave the terminal's foreground after its exit keys."""
SETTLE = 3.0
"""Seconds OpenCode gets to exit on its first `ctrl+c` before a second is considered."""
IDLE = hc_session.READY
DRAFTS_UNKNOWN = "draft not observable"

_sleep = time.sleep
_clock = time.monotonic


def drafts_detail(harness: str) -> str:
    return f"{DRAFTS_UNKNOWN}; --discard-drafts restarts it anyway ({harness})"


def _prefixes(d: managed.Descriptor) -> list[list[str]]:
    """The argv a session launched by fr starts with: its start form or its restart form,
    possibly followed by the brief it was launched with."""
    session = str(d.session)
    if d.harness == "claude":
        return [
            ["claude", "--model", d.model, flag, session] for flag in ("--session-id", "--resume")
        ]
    if d.harness == "omp":
        return [
            ["omp", *omp.start_args(session, d.model)],
            ["omp", *omp.restore_args(session, d.model)],
        ]
    return [["opencode", *opencode.launch_args(session)]]


def argv_is_ours(info: dict[str, Any], d: managed.Descriptor) -> bool:
    fg = hc_session.foreground(info)
    argv = [str(a) for a in (fg.get("argv") or [])] if fg else []
    if not argv:
        return False
    argv[0] = Path(argv[0]).name
    return any(argv[: len(p)] == p for p in _prefixes(d))


def judge(
    info: dict[str, Any],
    d: managed.Descriptor | None,
    *,
    self_address: str | None,
    excluded: Collection[str],
    age: float | None,
    grace: float,
    session_file: Callable[[], bool],
) -> str | None:
    """Why a session is not restarted, or None when it is eligible (R8, in a fixed order).

    *session_file* is asked last, once every cheap check passed: omp's may read its session
    folders (t8-r1)."""
    address = str(info.get("address"))
    if d is None:
        return "not managed by fr"
    if d.checkpoint != "active":
        return "pending managed operation; repair owed"
    try:
        managed.restart_admission(d)
    except managed.ManagedError as exc:
        return str(exc)
    if not d.session:
        return "no recorded session id"
    state = hc_session.status_state(info)
    if state not in IDLE:
        return f"status {state}"
    if hc_session.working_records(info):
        return "background-work"
    fg = hc_session.foreground(info)
    if not hc_session.harness_in_foreground(info, d.harness) or not argv_is_ours(info, d):
        return "foreground is not the harness fr launched"
    if fg is None or fg.get("cwd") != d.checkout:
        return "foreground cwd is not the batch checkout"
    if (self_address and address == self_address) or address in excluded:
        return "self or excluded"
    if grace > 0 and age is None:
        return "age unreadable"
    if grace > 0 and age is not None and age < grace:
        return "fresh"
    if d.harness != "opencode" and not session_file():
        return "no-transcript" if d.harness == "claude" else "no-session-file"
    if d.harness == "claude" and isinstance(
        kept_args([str(a) for a in _before_brief(fg.get("argv") or [])]), UnknownFlag
    ):
        return "unknown-flag"
    return None


def _before_brief(argv: list[Any]) -> list[Any]:
    return argv[: argv.index("--")] if "--" in argv else argv


def has_session_file(d: managed.Descriptor, cwd: str) -> bool:
    """The harness's own file for *d*'s recorded session exists (R4): Claude's transcript, omp's
    session file. OpenCode keeps its sessions on its server, so there is none to check."""
    if d.harness == "claude":
        return transcript_path(cwd, str(d.session)).is_file()
    if d.harness == "omp":
        return hc_session.omp_session_file(cwd, str(d.session)) is not None
    return True


def _inputs(info: dict[str, Any], d: managed.Descriptor | None, grace: float) -> dict[str, Any]:
    fg = hc_session.foreground(info)
    cwd = str(fg.get("cwd")) if fg and fg.get("cwd") else ""
    pid = fg.get("pid") if fg else None
    age = process_age(pid) if grace > 0 and isinstance(pid, int) else None
    return {
        "age": age,
        "grace": grace,
        "session_file": lambda: bool(d and d.session and has_session_file(d, cwd)),
    }


def relaunch_argv(d: managed.Descriptor, info: dict[str, Any]) -> list[str]:
    """The command that reopens *d*'s session: Claude keeps the flags it was launched with."""
    session = str(d.session)
    if d.harness == "claude":
        fg = hc_session.foreground(info) or {}
        kept = kept_args([str(a) for a in _before_brief(fg.get("argv") or [])])
        if isinstance(kept, UnknownFlag):
            raise managed.ManagedError(f"unknown-flag {kept.flag}")
        return ["claude", *kept, "--resume", session]
    return ["omp", *omp.restore_args(session, d.model)]


def hand_command(d: managed.Descriptor, info: dict[str, Any]) -> str | None:
    import shlex

    try:
        argv = relaunch_argv(d, info) if d.harness != "opencode" else None
    except managed.ManagedError:
        return None
    return f"cd {shlex.quote(d.checkout)} && command {shlex.join(argv)}" if argv else None


def _poll[T](check: Callable[[], T | None], timeout: float = EXIT_TIMEOUT) -> T | None:
    return poll(check, timeout=timeout, clock=_clock, sleep=_sleep, interval=1.0)


def _shell_up(address: str) -> dict[str, Any] | None:
    info = hc_session.get(address)
    return info if hc_session.shell_in_front(info) else None


def exit_to_shell(address: str, d: managed.Descriptor) -> dict[str, Any]:
    """Press the harness's exit keys and wait for the terminal's shell (R8, hc-d5)."""
    if d.harness == "opencode":
        _hc._run_hc(["keys", address, "ctrl+c"])
        shell = _poll(lambda: _shell_up(address), SETTLE)
        if shell is None:
            # One ctrl+c cleared a draft; exit OpenCode only if it is still the foreground.
            info = hc_session.get(address)
            if hc_session.shell_in_front(info):
                shell = info
            elif hc_session.harness_in_foreground(info, "opencode", d.session):
                _hc._run_hc(["keys", address, "ctrl+c"])
            else:
                raise hc_session.SessionError(
                    "foreground-mismatch: the harness fr launched is not in front"
                )
    else:
        _hc._run_hc(["keys", address, "ctrl+c", "ctrl+c"])
        shell = None
    shell = shell or _poll(lambda: _shell_up(address))
    if shell is None:
        raise hc_session.SessionError("exit-timeout: the terminal's shell is not the foreground")
    return shell


brief_file = hc_session.brief_file
_write_brief = hc_session.write_brief
brief_line = hc_session.brief_line


def opencode_line(d: managed.Descriptor, session: str, brief: Path, cd: bool) -> str:
    """`[cd <checkout> &&] p=$(<brief) && command opencode ... --prompt "$p"`: the shell reads
    the brief from the file, as one word; nothing of it is typed. Every step is chained with
    `&&`, so a failed cd or brief read launches nothing."""
    return brief_line(
        d.checkout, ["opencode", *opencode.launch_args(session)], "--prompt", brief, cd
    )


def _restart(
    address: str,
    d0: managed.Descriptor,
    info0: dict[str, Any],
    args: dict[str, Any],
    grace: float,
) -> PaneLine:
    tab = str(info0.get("name") or "")
    # Everything that can refuse comes before any key: the brief a fresh OpenCode starts on.
    is_oc = d0.harness == "opencode"
    brief = managed.reconstruct(d0) if is_oc else ""
    with managed.pane_lock(address, "hc"):
        d = managed.load(address, "hc")
        info = hc_session.get(address)
        again = judge(info, d, **args, **_inputs(info, d, grace)) if d is not None else "gone"
        before = hc_session.foreground(info0) or {}
        now = hc_session.foreground(info) or {}
        if again is not None or d != d0 or now.get("pid") != before.get("pid"):
            return PaneLine(address, tab, "skip", again or "changed before mutation")
        assert d is not None
        hand = hand_command(d, info)

        def checkpoint(state: str) -> None:
            nonlocal d
            assert d is not None
            d = d.model_copy(update={"checkpoint": state})
            managed.save(d)

        pressed = False

        def fail(exc: object) -> PaneLine:
            assert d is not None
            if not pressed:
                # Refused before any key: the session is as it was, so nothing is left to repair.
                checkpoint("active")
                return PaneLine(address, tab, "fail", f"{exc}; nothing was pressed", hand)
            where = (
                f"inspect terminal {address} before acting; once the harness fr launched is "
                f"back in front, `fr-herdr repair {address} --yes` makes it active again"
            )
            if d.harness == "opencode":
                where += "; or recover with `fr triage batch replace --recover`"
            return PaneLine(address, tab, "fail", f"{d.checkpoint}: {exc}; {where}", hand)

        checkpoint("prepared")
        try:
            # The foreground is read again, now that the descriptor says an operation is under
            # way: nothing is pressed unless the harness fr launched is still in front.
            fresh = hc_session.get(address)
            if not argv_is_ours(fresh, d) or not hc_session.harness_in_foreground(
                fresh, d.harness, d.session
            ):
                return fail("foreground-mismatch: the harness fr launched is not in front")
            if hc_session.shell_name(fresh) not in hc_session.SHELLS:
                return fail(
                    f"the terminal's shell is {hc_session.shell_name(fresh) or 'unknown'}, "
                    "not bash or zsh: fr cannot type the relaunch there"
                )
            # Everything that can refuse comes before any key. The new OpenCode session is made
            # here; a restart that then stops leaves it unused, which costs nothing.
            new_session = opencode.create_session(d.model, d.checkout) if is_oc else None
            pressed = True
            shell = exit_to_shell(address, d)
            checkpoint("source-exited")
            shell_fg = hc_session.foreground(shell) or {}
            if hc_session.shell_name(shell) not in hc_session.SHELLS:
                return fail("the terminal's shell is not bash or zsh")
            cd = shell_fg.get("cwd") != d.checkout
            if new_session is not None:
                d = d.model_copy(update={"session": new_session})
                managed.save(d)
                line = opencode_line(d, new_session, _write_brief(address, brief), cd)
            else:
                line = hc_session.shell_line(relaunch_argv(d, info))
                if cd:
                    line = f"cd {hc_session.shell_word(d.checkout)} && {line}"
            before_launch = hc_session.get(address)
            if not hc_session.shell_in_front(before_launch):
                return fail("shell-not-in-front: a program took the terminal; nothing was typed")
            # hc's turn count carries over a relaunch: the new turn is one above this.
            after = hc_session.turn_count(before_launch)
            checkpoint("launch-started")
            if is_oc:
                checkpoint("submission-started")  # the brief rides the line: --prompt runs it
            hc_session.type_line(address, line)
            if is_oc:
                try:
                    hc_session.wait_prompt_taken(address, d.session, after=after)
                except Exception:
                    checkpoint("submission-uncertain")
                    raise
                checkpoint("uptake-confirmed")
            else:
                hc_session.wait_ready(address, d.harness, d.session)
                checkpoint("target-ready")
            checkpoint("active")
        except Exception as exc:  # noqa: BLE001 - one terminal never stops the next
            return fail(exc)
        finally:
            # Typed, failed or never typed: the file is read once or useless, and holds a brief.
            if is_oc:
                brief_file(address).unlink(missing_ok=True)
    return PaneLine(address, tab, "ok", "")


def restart_idle(
    *,
    yes: bool,
    exclude: Collection[str] = (),
    grace: float = FRESH_SESSION_GRACE.total_seconds(),
    discard_drafts: bool = False,
) -> RestartReport:
    """Judge every live hc terminal that runs a reporting harness; restart the eligible ones
    only with *discard_drafts*, which acknowledges that a draft in an input box is lost (R7).
    Without it an eligible session is counted, never touched. A dry run presses nothing."""
    report = RestartReport(dry_run=not yes)
    self_address = os.environ.get("HC_TERMINAL_ID") or None
    for entry in _hc.terminals(_hc._run_hc(["ls"])):
        if entry.get("state") != "live" or not entry.get("address"):
            continue
        address = str(entry["address"])
        try:
            info = hc_session.get(address)
            status = info.get("status")
            if info.get("state") != "live" or not isinstance(status, dict):
                continue
            if status.get("app") not in hc_session.APPS:
                continue
            tab = str(info.get("name") or "")
            d = managed.load(address, "hc")
            args: dict[str, Any] = {"self_address": self_address, "excluded": exclude}
            reason = judge(info, d, **args, **_inputs(info, d, grace))
        except Exception as exc:  # noqa: BLE001 - an unreadable terminal is skipped, never fatal
            name = str(entry.get("name") or "")
            report.lines.append(PaneLine(address, name, "skip", f"unreadable: {exc}"))
            continue
        if reason is not None:
            report.lines.append(PaneLine(address, tab, "skip", reason))
        elif not discard_drafts:
            assert d is not None
            report.lines.append(PaneLine(address, tab, "skip", drafts_detail(d.harness)))
        elif not yes:
            report.lines.append(PaneLine(address, tab, "ok", "would restart"))
        else:
            assert d is not None
            try:
                report.lines.append(_restart(address, d, info, args, grace))
            except Exception as exc:  # noqa: BLE001 - lock losers, unknown state: nothing sent
                report.lines.append(PaneLine(address, tab, "skip", str(exc)))
    return report


REPAIRABLE = frozenset(
    {
        "prepared",
        "source-exited",
        "launch-started",
        "target-ready",
        "submission-started",
        "submission-uncertain",
        "uptake-confirmed",
    }
)
"""The checkpoints a restart (or a dispatch) leaves when it stops after a key."""


def repair(address: str, *, yes: bool) -> str:
    """Make a restart's checkpoint `active` again once the terminal shows, from what hc reports,
    the harness fr recorded: in front, with the argv fr launched it with, on its recorded
    session, whose own file exists (R4), and not at a dialog. Raises `ManagedError` naming what
    is missing; a replacement's or a recovery's checkpoint is `batch replace --repair`'s. Without
    *yes* it only says what it would do."""
    with managed.pane_lock(address, "hc"):
        d = managed.load(address, "hc")
        if d is None:
            raise managed.ManagedError(f"terminal {address} has no hc descriptor")
        if d.checkpoint == "active":
            return f"{address}: already active"
        if d.attempt is not None or d.recovery_hold or d.checkpoint not in REPAIRABLE:
            raise managed.ManagedError(
                f"{address} holds a replacement or recovery checkpoint ({d.checkpoint}): use "
                "`fr triage batch replace <id> --repair`"
            )
        info = hc_session.get(address)
        state = hc_session.status_state(info)
        fg = hc_session.foreground(info) or {}
        if not hc_session.harness_in_foreground(info, d.harness, d.session) or not argv_is_ours(
            info, d
        ):
            raise managed.ManagedError(
                f"the harness fr recorded ({d.harness}, session {d.session}) is not in front of "
                f"{address}; relaunch it there first" + _by_hand(d)
            )
        if d.session and not has_session_file(d, str(fg.get("cwd") or d.checkout)):
            raise managed.ManagedError(f"{d.harness} has no file for session {d.session}")
        if state in ("blocked", "error"):
            raise managed.ManagedError(f"{d.harness} in {address} is {state}: answer it first")
        if not yes:
            return f"{address}: would make {d.checkpoint} active (pass --yes)"
        managed.save(d.model_copy(update={"checkpoint": "active"}))
        return f"{address}: {d.checkpoint} -> active"


def _by_hand(d: managed.Descriptor) -> str:
    """`; by hand: <command>` that reopens *d*'s session, else "" (OpenCode: a fresh session
    needs its brief, which `batch replace --recover` gives)."""
    import shlex

    session = str(d.session)
    if d.harness == "claude":
        argv = ["claude", "--model", d.model, "--resume", session]
    elif d.harness == "omp":
        argv = ["omp", *omp.restore_args(session, d.model)]
    else:
        return "; for OpenCode use `fr triage batch replace <id> --recover`"
    return f" (by hand: cd {shlex.quote(d.checkout)} && command {shlex.join(argv)})"
