"""Replacement and recovery under hc (spec 2026-12-herdr-core-runner R7, R9-R11).

The hc counterparts of `replacement.Operation` and `recovery.Operation`, with the same
checkpoints, the same ownership and the same pending detection, over hc_session and
hc_restart's building blocks:

- **In place (R9).** The source terminal keeps its address. Its harness leaves through its
  exit keys (`hc_restart.exit_to_shell`), which discard a draft hc cannot show, so every hc
  source needs the operator's acknowledgement (`discard_draft`, R7). The new harness is then
  typed into the terminal's shell with `hc keys` (`hc send` into a shell that has run a
  harness is wrapped in `<hc from=...>`). Claude and OpenCode start a fresh session on the
  reconstructed brief, which the shell reads from a file in fr's cache; omp is replaced only
  by omp and restores its recorded session, with no brief.
- **omp's restore takes no prompt (#2077).** omp 19.7.0 refuses one with `--restore`, and a
  restored session goes on with its interrupted turn. So an omp target is launched with no
  brief, confirmed in front on its session (idle or working), and the one brief it can owe, a
  recovery HOLD, is sent to it with `hc send --if idle` once it takes input, as classic herdr
  recovery does (`_restore_omp`).
- **Recovery (R10).** A positively absent source is recovered into a NEW terminal, labelled as
  dispatch labels one, whose launch line is sent with one `hc send`, as dispatch sends it: a
  fresh terminal's shell takes a send plain. The recovery HOLD brief is read by that line
  from a private file, never sent on it (omp: sent to the restored session, above). A
  recovery repair that confirms the new terminal holds only its shell aborts the recovery and
  removes that terminal, so a new `--recover` finds the item absent again.
- **Cross-host recovery (R11).** `CrossHostRecovery` moves a classic herdr batch whose server
  is gone onto hc. Absence is proved from the classic descriptor's server, never from
  herdr's rosters; the classic intent store, `HERDR_WORKSPACE_ID` and herdr's omp integration
  check play no part.

Nothing here replays a brief: a failure leaves a checkpoint that `--repair` reconciles from
what hc shows.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import uuid
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from fr.git import git_answer
from fr_dispatch.launch import validate_model
from fr_dispatch.protocols import ReplacementInspection, ReplacementRequest, ReplacementResult

from fr_herdr import _hc, hc_restart, hc_session, managed, omp, opencode, recovery
from fr_herdr._herdr import _error_code
from fr_herdr.runner import HARNESSES, agent_name, stable_checkout

DRAFT_REFUSAL = (
    "hc cannot show a draft in {harness}'s input box, and its exit keys discard one; pass "
    "--discard-drafts to acknowledge that a draft there would be discarded"
)
_SETTLED = frozenset({"uptake-confirmed", "batch-committed", "active"})
_IDENTITY = ("item", "name", "branch", "checkout", "harness", "model")


def _fingerprint(info: dict[str, Any]) -> tuple[Any, ...]:
    """What must not move between inspection and the exit keys."""
    fg = hc_session.foreground(info) or {}
    return (fg.get("pid"), tuple(fg.get("argv") or ()), hc_session.status_state(info))


def source_eligible(d: managed.Descriptor) -> dict[str, Any]:
    """The source terminal as R8 requires it before its harness is exited: ready, no working
    record, the harness fr launched in front with its session, in the batch's checkout, over a
    bash or zsh shell. Raises `ManagedError` naming the first thing that fails."""
    if d.pane == os.environ.get("HC_TERMINAL_ID"):
        raise managed.ManagedError("caller-self session")
    try:
        info = hc_session.get(d.pane)
    except _hc.HcError as exc:
        raise managed.ManagedError(f"source terminal {d.pane} is unreadable: {exc}") from exc
    labels = info.get("labels")
    labels = labels if isinstance(labels, dict) else {}
    if info.get("state") != "live" or labels.get("fr_item") != d.item:
        raise managed.ManagedError(f"terminal {d.pane} is not the live terminal of {d.item}")
    state = hc_session.status_state(info)
    if state not in hc_session.READY:
        raise managed.ManagedError(f"status {state}")
    if hc_session.working_records(info):
        raise managed.ManagedError("background-work")
    if not hc_session.harness_in_foreground(
        info, d.harness, d.session
    ) or not hc_restart.argv_is_ours(info, d):
        raise managed.ManagedError("foreground is not the harness fr launched")
    fg = hc_session.foreground(info) or {}
    if fg.get("cwd") != d.checkout:
        raise managed.ManagedError("foreground cwd is not the batch checkout")
    shell = hc_session.shell_name(info)
    if shell not in hc_session.SHELLS:
        raise managed.ManagedError(
            f"the terminal's shell is {shell or 'unknown'}, not bash or zsh: fr cannot type the "
            "new launch there"
        )
    return info


def _holds(info: dict[str, Any], d: managed.Descriptor) -> bool:
    """*d*'s harness is in front with the argv fr launched it with (its session and model).
    A source whose session the target's descriptor replaced is matched on harness and model."""
    if not hc_session.harness_in_foreground(info, d.harness, d.session):
        return False
    if d.session:
        return hc_restart.argv_is_ours(info, d)
    argv = (hc_session.foreground(info) or {}).get("argv") or []
    return d.harness == "opencode" or d.model in [str(a) for a in argv]


def _survivor(pane: str, target: managed.Descriptor, source: managed.Descriptor) -> str:
    """What holds the terminal now, read once; never a reason to send input."""
    try:
        info = hc_session.get(pane)
    except _hc.HcError:
        return "unknown"
    if _holds(info, target):
        return "target"
    if _holds(info, source):
        return "source"
    if hc_session.shell_in_front(info):
        return "shell"
    return "unknown"


def _brief_argv(d: managed.Descriptor, *, resume: bool) -> tuple[list[str], str]:
    """The launch argv without its brief, and the flag the brief follows."""
    argv = hc_session.launch_argv(d.harness, str(d.session), d.model, resume=resume)
    return argv, "--prompt" if d.harness == "opencode" else "--"


class Operation:
    """In-place replacement of an hc session in its own terminal (R9)."""

    def __init__(self, request: ReplacementRequest):
        try:
            validate_model(request.harness, request.model)
        except ValueError as exc:
            raise managed.ManagedError(str(exc)) from exc
        if not os.environ.get("HC_TERMINAL_ID"):
            raise managed.ManagedError(
                "replacement under hc needs an hc terminal (HC_TERMINAL_ID is unset)"
            )
        if not request.name:
            request = replace(request, name=agent_name(request.item))
        if request.old_harness not in HARNESSES or request.harness not in HARNESSES:
            raise managed.ManagedError("unsupported replacement harness")
        if "omp" in (request.old_harness, request.harness) and (
            request.old_harness != request.harness
        ):
            raise managed.ManagedError(
                "omp is replaced on omp only: the target reopens the source's recorded "
                "session with --restore"
            )
        self.request = request
        self.owned = False
        self.brief = ""
        self.before: dict[str, Any] | None = None
        self.target = managed.Descriptor.model_validate(
            {
                "server": managed.server_identity("hc"),
                "host": "hc",
                "pane": request.pane,
                "name": request.name,
                "item": request.item,
                "role": "batch",
                "branch": request.branch,
                "checkout": stable_checkout(request.checkout),
                "model": request.model,
                "harness": request.harness,
                "attempt": request.attempt,
                "old_harness": request.old_harness,
                "old_model": request.old_model,
                "checkpoint": "prepared",
            }
        )
        self.source = self.target.model_copy(
            update={
                "harness": request.old_harness,
                "model": request.old_model,
                "checkpoint": "active",
                "attempt": None,
                "old_harness": None,
                "old_model": None,
            }
        )

    @property
    def name(self) -> str:
        return self.target.name

    @contextmanager
    def ownership(self) -> Iterator[None]:
        with managed.pane_lock(self.target.pane, "hc"):
            self.owned = True
            try:
                yield
            finally:
                self.owned = False

    def _owner(self) -> None:
        if not self.owned:
            raise managed.ManagedError("replacement requires pane owner")

    def _checkpoint(self, checkpoint: str) -> None:
        self.target = self.target.model_copy(update={"checkpoint": checkpoint})
        managed.save(self.target)

    def inspect(self) -> ReplacementInspection:
        if not self.request.discard_draft:
            raise managed.ManagedError(DRAFT_REFUSAL.format(harness=self.request.old_harness))
        d = managed.load(self.target.pane, "hc")
        if d is None:
            raise managed.ManagedError(
                f"terminal {self.target.pane} has no hc descriptor: fr did not launch its session"
            )
        if d.checkpoint not in {"active", "aborted"}:
            how = (
                f": `fr-herdr repair {d.pane} --yes` once the harness is back"
                if d.attempt is None and not d.recovery_hold
                else ""
            )
            raise managed.ManagedError(f"pending checkpoint {d.checkpoint}; repair owed{how}")
        if any(getattr(d, key) != getattr(self.source, key) for key in _IDENTITY):
            raise managed.ManagedError("managed source identity mismatch")
        if not d.session:
            raise managed.ManagedError("no recorded session id")
        self.source = self.source.model_copy(update={"session": d.session})
        # R4: the recorded session is confirmed by the harness's own file, before any key.
        if not hc_restart.has_session_file(self.source, self.source.checkout):
            raise managed.ManagedError(
                ("no-transcript" if d.harness == "claude" else "no-session-file")
                + f": {d.harness} has no file for the recorded session {d.session}; inspect "
                f"terminal {d.pane}"
            )
        if self.target.harness == "omp":
            self.target = self.target.model_copy(update={"session": d.session})
        self.before = source_eligible(self.source)
        return ReplacementInspection(
            self.source.pane,
            self.source.name,
            self.source.harness,
            self.source.model,
            str(hc_session.status_state(self.before)),
        )

    def prepare(self) -> None:
        self._owner()
        if self.before is None:
            self.inspect()
        assert self.before is not None
        if _fingerprint(source_eligible(self.source)) != _fingerprint(self.before):
            raise managed.ManagedError("source changed before preparation")
        previous = managed.load(self.target.pane, "hc")
        if previous:
            self.target = self.target.model_copy(
                update={
                    "conflict_head": previous.conflict_head,
                    "conflict_brief": previous.conflict_brief,
                    "recovery_hold": previous.recovery_hold,
                    "source_pane": previous.source_pane,
                    "brief": previous.brief,
                }
            )
        # A restored omp session carries on its own turn: only a recovery HOLD is submitted.
        self.brief = (
            omp.brief(self.target)
            if self.target.harness == "omp"
            else managed.reconstruct(self.target)
        )
        if self.brief:
            hc_session.check_launch_text(self.target.harness, self.target.model, self.brief)
        if self.target.harness == "claude":
            self.target = self.target.model_copy(update={"session": str(uuid.uuid4())})
        managed.save(self.target)

    def _pending(self) -> managed.Descriptor:
        d = managed.load(self.target.pane, "hc")
        if not d or any(
            getattr(d, key) != getattr(self.target, key)
            for key in (*_IDENTITY, "attempt", "old_harness", "old_model")
        ):
            raise managed.ManagedError("pending descriptor identity mismatch; inspect both stores")
        self.target = d
        return d

    def execute(self) -> ReplacementResult:
        self._owner()
        d = self._pending()
        if d.checkpoint != "prepared":
            raise managed.ManagedError("operation already started; repair, never replay")
        pane = d.pane
        try:
            assert self.before is not None
            if _fingerprint(source_eligible(self.source)) != _fingerprint(self.before):
                raise managed.ManagedError("source changed immediately before exit")
            if self.target.harness == "opencode":
                # Everything that can refuse comes before any key.
                session = opencode.create_session(self.target.model, self.target.checkout)
                self.target = self.target.model_copy(update={"session": session})
                managed.save(self.target)
            shell = hc_restart.exit_to_shell(pane, self.source)
            self._checkpoint("source-exited")
            return self._launch(shell)
        except Exception as exc:  # noqa: BLE001 - keep the checkpoint; never restore the source
            return ReplacementResult(
                False,
                self.target.checkpoint,
                _survivor(pane, self.target, self.source),
                f"{exc}; inspect terminal {pane}; repair owed; never blindly resubmit",
            )
        finally:
            hc_restart.brief_file(pane).unlink(missing_ok=True)

    def _launch(self, shell: dict[str, Any]) -> ReplacementResult:
        """Type the target's launch into the terminal's shell and confirm it took (R8, R9)."""
        t = self.target
        if hc_session.shell_name(shell) not in hc_session.SHELLS:
            raise managed.ManagedError("the terminal's shell is not bash or zsh")
        cd = (hc_session.foreground(shell) or {}).get("cwd") != t.checkout
        restore = t.harness == "omp"
        argv, flag = _brief_argv(t, resume=restore)
        if self.brief and not restore:
            path = hc_restart._write_brief(t.pane, self.brief)
            line = hc_restart.brief_line(t.checkout, argv, flag, path, cd)
        else:  # an omp restore takes no prompt: its HOLD, if owed, is sent once it is up
            line = hc_session.shell_line(argv)
            if cd:
                line = f"cd {hc_session.shell_word(t.checkout)} && {line}"
        before_launch = hc_session.get(t.pane)
        if not hc_session.shell_in_front(before_launch):
            raise managed.ManagedError("shell-not-in-front: a program took the terminal")
        self._checkpoint("launch-started")
        if restore:
            hc_session.type_line(t.pane, line)
            self._restore_omp()
            return ReplacementResult(True, "uptake-confirmed", "target", session=t.session)
        self._checkpoint("submission-started")  # the brief rides the line
        hc_session.type_line(t.pane, line)
        # hc's turn count carries over a relaunch: the new turn is one above this.
        self._take(after=hc_session.turn_count(before_launch))
        return ReplacementResult(True, "uptake-confirmed", "target", session=self.target.session)

    def _take(self, *, after: int = 0) -> None:
        """Wait for the launched harness to take the brief on its argv (OpenCode's `--prompt`
        included: OpenCode v2.4.4 runs it at launch, gh#2072); checkpoint each step. The wait is
        for the turn above *after*, the terminal's count before the launch; an OpenCode that
        only fills its box gets enter."""
        t = self.target
        try:
            if t.harness == "opencode":
                hc_session.wait_prompt_taken(
                    t.pane,
                    t.session,
                    after=after,
                    on_enter=lambda: hc_session.drop_brief(t.pane),
                )
            else:
                hc_session.wait_turn_started(t.pane, t.harness, t.session, after=after)
        except Exception:
            self._checkpoint("submission-uncertain")
            raise
        hc_session.drop_brief(t.pane)
        self._checkpoint("uptake-confirmed")

    def _restore_omp(self) -> None:
        """Confirm a launched `omp --restore` and send it the HOLD it owes, if any (#2077).

        omp 19.7.0 takes no prompt with `--restore`, and the restored session goes on with its
        interrupted turn, so it may report idle or working: it is up once it is in front on its
        session with either (`target-ready`). A recovery HOLD then waits for input, up to
        `omp.INPUT_TIMEOUT`, and goes through `_send_hold`. A wait that runs out leaves
        `target-ready`, nothing sent, which --repair completes (`_unsent_hold`)."""
        t = self.target
        hc_session.wait_running(t.pane, "omp", t.session)
        self._checkpoint("target-ready")
        if self.brief:
            info = hc_session.wait_ready(t.pane, "omp", t.session, timeout=omp.INPUT_TIMEOUT)
            self._send_hold(info)
        self._checkpoint("uptake-confirmed")

    def _send_hold(self, info: dict[str, Any]) -> None:
        """Send the HOLD to the omp *info* read ready (t8 R1, R2). A `done` session is read again
        first and must still be done with omp in front on its session (hc has no `--if done`);
        an idle one goes with `--if idle`. `submission-started` is written only just before
        `hc send`: a send hc refused before typing (`NothingSentError`) goes back to `target-ready`,
        and any other failure is `submission-uncertain`: repair, never replay."""
        t = self.target
        state = hc_session.status_state(info)
        if state == "done":
            why = hc_session.done_still(t.pane, "omp", t.session)
            if why:
                raise hc_session.SessionError(f"omp in {t.pane} {why}; nothing was sent")
        elif state != "idle":
            raise hc_session.SessionError(f"omp in {t.pane} is {state}; nothing was sent")
        self._checkpoint("submission-started")
        try:
            hc_session.submit(t.pane, self.brief, if_status="idle" if state == "idle" else None)
        except hc_session.NothingSentError:
            self._checkpoint("target-ready")
            raise
        except Exception:
            self._checkpoint("submission-uncertain")
            raise

    def _unsent_hold(self) -> bool | None:
        """Repair of an omp HOLD that was never sent (t8 R1): None unless the target is an omp
        restore owing the HOLD at `target-ready` with omp in front on its session. Then an omp
        that takes input is sent the HOLD, under ownership only (True); without it (a --repair
        with no --yes) nothing is sent (False). An omp still working refuses, naming both ways
        on: repair again once it is idle, or stop it, after which repair aborts the recovery."""
        t = self.target
        if not (t.harness == "omp" and t.recovery_hold and t.checkpoint == "target-ready"):
            return None
        info = hc_session.get(t.pane)
        if not _holds(info, t):
            return None
        state = hc_session.status_state(info)
        if state not in hc_session.READY:
            raise managed.ManagedError(
                f"omp in {t.pane} is {state}: the HOLD was never sent (checkpoint target-ready); "
                "run --repair again once it is idle, or stop omp (C-c C-c) and --repair aborts "
                "the recovery"
            )
        if not self.owned:
            return False
        self.brief = omp.brief(t)
        hc_session.check_launch_text("omp", t.model, self.brief)
        self._send_hold(info)
        self._checkpoint("uptake-confirmed")
        return True

    def _hold_result(self, sent: bool) -> ReplacementResult:
        t = self.target
        if sent:
            return ReplacementResult(True, t.checkpoint, "target", session=t.session)
        return ReplacementResult(
            False,
            t.checkpoint,
            "target",
            "the HOLD was never sent; --repair --yes sends it once omp takes input",
            session=t.session,
        )

    def _restored_source(self) -> managed.Descriptor | None:
        """A completed failure restoration is distinct from a pending target descriptor."""
        d = managed.load(self.source.pane, "hc")
        if (
            d
            and d.checkpoint == "active"
            and d.attempt is None
            and all(getattr(d, key) == getattr(self.source, key) for key in _IDENTITY)
        ):
            return d
        return None

    def reconcile(self) -> ReplacementResult:
        restored = self._restored_source()
        if restored:
            return ReplacementResult(False, "active", "source", "original source already restored")
        d = self._pending()
        if d.pane == os.environ.get("HC_TERMINAL_ID"):
            raise managed.ManagedError("caller-self session")
        sent = self._unsent_hold()
        if sent is not None:
            return self._hold_result(sent)
        survivor = _survivor(d.pane, d, self.source)
        if survivor == "target":
            if d.checkpoint not in _SETTLED:
                raise managed.ManagedError(
                    "no persisted uptake confirmation; inspect the terminal, NEVER replay brief"
                )
            return ReplacementResult(True, d.checkpoint, "target", session=d.session)
        if survivor == "source":
            return ReplacementResult(False, d.checkpoint, "source", "original source remains")
        if survivor == "shell":
            return ReplacementResult(False, d.checkpoint, "shell", "confirmed shell; aborted")
        raise managed.ManagedError("unknown observation; repair refused")

    def activate(self, *, success: bool) -> None:
        self._owner()
        if success:
            self._pending()
            if self.target.checkpoint not in _SETTLED:
                raise managed.ManagedError("activation requires persisted uptake")
            if _survivor(self.target.pane, self.target, self.source) != "target":
                raise managed.ManagedError("live target disagrees with batch success")
            self._checkpoint("batch-committed")
            self._checkpoint("active")
            return
        result = self.reconcile()
        if result.ok:
            raise managed.ManagedError("live reconciliation disagrees with batch failure")
        if self._restored_source() is not None:
            return
        self._pending()
        if result.survivor == "source":
            managed.save(
                self.target.model_copy(
                    update={
                        "harness": self.source.harness,
                        "model": self.source.model,
                        "session": self.source.session,
                        "checkpoint": "active",
                        "attempt": None,
                        "old_harness": None,
                        "old_model": None,
                    }
                )
            )
        elif self.target.checkpoint != "aborted":
            self._checkpoint("aborted")


def pending(item: str, pane: str) -> ReplacementRequest | None:
    """The hc replacement or recovery left unfinished for *item* at *pane*, if any."""
    intent = recovery.load_intent(item, pane, "hc")
    if intent and intent.checkpoint not in {"active", "aborted"}:
        return replace(intent.request, target_pane=intent.target.pane if intent.target else None)
    d = managed.load(pane, "hc")
    if d and d.recovery_hold and d.source_pane and d.source_pane != pane:
        found = pending(item, d.source_pane)
        if found:
            return found
    if d is None or d.attempt is None or d.checkpoint in {"active", "aborted"}:
        return None
    if d.item != item or d.name != agent_name(item) or not d.old_harness or not d.old_model:
        raise managed.ManagedError("pending descriptor identity is not the batch's")
    return ReplacementRequest(
        d.item,
        d.pane,
        d.name,
        d.branch,
        d.checkout,
        d.old_harness,
        d.old_model,
        d.harness,
        d.model,
        d.attempt,
        discard_draft=True,
    )


class Recovery(Operation):
    """Recovery of a positively absent hc source into a new terminal (R10).

    The source's recorded session is reopened where fr recorded one for the same harness
    (Claude `--resume`, omp `--restore`); otherwise the harness starts fresh (OpenCode always,
    as under herdr). Every recovery submits the HOLD brief: Claude and OpenCode on their launch
    line, omp to the restored session once it takes input (`_restore_omp`, #2077). The durable
    intent, keyed by the hc core, the item and the source handle, is saved before `hc run`.
    """

    def __init__(self, request: ReplacementRequest):
        super().__init__(request)
        if not request.recover or self.name != agent_name(request.item):
            raise managed.ManagedError("recovery requires --recover and canonical item identity")
        self.target = self.target.model_copy(
            update={"recovery_hold": True, "source_pane": request.pane}
        )
        self.stack: ExitStack | None = None
        self.locked_target: str | None = None
        self.finished_source = False
        self.resume = False
        self.workspace = ""
        self.dirty = False
        # The batch's group, read from the source terminal's `where` label (R3) while hc
        # still answers for it (finished); a removed source leaves None, the caller's space.
        self.group: str | None = None

    @property
    def target_pane(self) -> str | None:
        return self.target.pane if self.target.pane != self.request.pane else None

    @property
    def failure_context(self) -> str:
        try:
            intent = recovery.load_intent(self.request.item, self.request.pane, "hc")
            target = self.target_pane or (intent.target.pane if intent and intent.target else None)
            checkpoint = (
                self.target.checkpoint
                if target
                else intent.checkpoint
                if intent
                else "before-intent"
            )
            where = target or "uncertain allocation: look for the terminal labelled with the item"
            return f"checkpoint {checkpoint}; source {self.request.pane}; target {where}"
        except managed.ManagedError, OSError:
            return "unreadable recovery intent; inspect both stores; never allocate/replay"

    @contextmanager
    def ownership(self) -> Iterator[None]:
        with ExitStack() as stack:
            stack.enter_context(managed.pane_lock(self.request.pane, "hc"))
            self.stack, self.owned = stack, True
            try:
                yield
            finally:
                self.stack, self.owned, self.locked_target = None, False, None

    def _lock_target(self) -> None:
        if self.owned and self.locked_target != self.target.pane:
            assert self.stack is not None
            self.stack.enter_context(managed.pane_lock(self.target.pane, "hc"))
            self.locked_target = self.target.pane

    def _source(self) -> managed.Descriptor | None:
        """The descriptor fr holds for the source handle."""
        return managed.load(self.request.pane, "hc")

    def _no_live_item(self) -> None:
        """No live terminal carries the item's `fr_item` label or its name (R10)."""
        item = self.request.item
        for entry in _hc.terminals(_hc._run_hc(["ls", "--label", f"fr_item={item}"])):
            if entry.get("state") != "finished":  # live, or a state fr cannot tell (t8-r2)
                raise managed.ManagedError(
                    f"terminal {entry.get('address')} is labelled {item} and "
                    f"{entry.get('state') or 'has no state'}; the source is not positively absent"
                )
        try:
            info = hc_session.get(self.name)
        except _hc.HcError as exc:
            if exc.kind not in ("not_found", "finished"):
                raise managed.ManagedError(f"terminal {self.name} is unreadable: {exc}") from exc
        else:
            if info.get("state") != "finished":  # live, or a state fr cannot tell (t8-r2)
                raise managed.ManagedError(
                    f"a terminal that is {info.get('state') or 'of no state'} is named "
                    f"{self.name}; the source is not positively absent"
                )

    def _absent(self) -> None:
        """`hc get` answers the handle not_found or finished, and nothing live holds the item.

        A finished source is removed (`prepare`) only when hc's JSON for it carries the item's
        `fr_item` label, as `source_eligible` requires of a live one; one labelled otherwise is
        not this batch's terminal and refuses. A `finished` error, which shows no label, leaves
        the terminal in place (review t8-r4)."""
        if self.request.pane == os.environ.get("HC_TERMINAL_ID"):
            raise managed.ManagedError("caller-self session")
        item = self.request.item
        try:
            info = hc_session.get(self.request.pane)
        except _hc.HcError as exc:
            if exc.kind not in ("not_found", "finished"):
                raise managed.ManagedError(f"source terminal is unreadable: {exc}") from exc
            self.finished_source = False
        else:
            if info.get("state") != "finished":
                raise managed.ManagedError(
                    f"terminal {self.request.pane} is live; the source is not positively absent"
                )
            labels = info.get("labels")
            label = labels.get("fr_item") if isinstance(labels, dict) else None
            if label != item:
                raise managed.ManagedError(
                    f"finished terminal {self.request.pane} is labelled "
                    f"{label or 'with no fr_item'}, not {item}: it is not this batch's source"
                )
            self.finished_source = True
            where = labels.get("where") if isinstance(labels, dict) else None
            self.group = (str(where).split(" / ", 1)[0] or None) if where else None
        self._no_live_item()

    def _adopt_session(self, previous: managed.Descriptor | None) -> None:
        """The session the target reopens (R10): the recorded one, where fr recorded one for
        the same harness AND the harness's own file for it exists (R4); else Claude starts
        fresh and omp, which can only be restored, is refused."""
        same = previous if previous and previous.harness == self.target.harness else None
        checkout = self.target.checkout
        if self.target.harness == "omp":
            session: str | None = omp.require_session(same, self.request.pane)
            if same and not hc_restart.has_session_file(same, checkout):
                raise managed.ManagedError(
                    f"no-session-file: omp has no file for the recorded session {session} "
                    f"under {checkout}; --restore needs it, and omp cannot start fresh here"
                )
        else:
            session = same.session if same and self.target.harness == "claude" else None
            if same and session and not hc_restart.has_session_file(same, checkout):
                session = None  # no transcript to resume: a fresh session from the brief
        self.resume = session is not None
        self.target = self.target.model_copy(update={"session": session})

    def inspect(self) -> ReplacementInspection:
        if pending(self.request.item, self.request.pane):
            raise managed.ManagedError("pending recovery; explicit repair owed")
        previous = self._source()
        self._adopt_session(previous)
        if previous and previous.checkpoint not in {"active", "aborted"}:
            raise managed.ManagedError("pending source operation; explicit repair owed")
        if previous and any(
            getattr(previous, key) != getattr(self.source, key) for key in _IDENTITY
        ):
            raise managed.ManagedError("source descriptor identity mismatch")
        self._absent()
        workspace, _ = managed.recovery_cursor(self.target)
        status = git_answer(workspace, "status", "--porcelain")
        if status.returncode:
            raise managed.ManagedError("existing workspace status is unreadable")
        self.workspace, self.dirty = str(workspace), bool(status.stdout.strip())
        return ReplacementInspection(
            self.request.pane, self.name, self.request.old_harness, self.request.old_model, "absent"
        )

    def prepare(self) -> None:
        self._owner()
        self.inspect()  # fresh absence and cursor check under ownership
        self.brief = (
            omp.brief(self.target)
            if self.target.harness == "omp"
            else managed.reconstruct(self.target)
        )
        hc_session.check_launch_text(self.target.harness, self.target.model, self.brief)
        if self.target.harness == "claude" and not self.resume:
            self.target = self.target.model_copy(update={"session": str(uuid.uuid4())})
        item, pane = self.request.item, self.request.pane
        recovery.keep_history(item, pane, "hc")
        if self.finished_source:
            _hc._run_hc(["rm", pane])
        # The only pre-allocation durable point: a lost reply never authorizes another `hc run`.
        intent = recovery.Intent(server=managed.server_identity("hc"), request=self.request)
        recovery.save_intent(intent, "hc")
        from fr_herdr.hc_runner import run_args, where_for

        reply = _hc._run_hc(
            run_args(self.name, self.target.checkout, item, where_for(item, self.group))
        )
        address = reply.get("address")
        if not isinstance(address, str) or not address:
            raise managed.ManagedError(
                "allocation response unknown; find it with --repair, NEVER allocate again"
            )
        self.target = self.target.model_copy(update={"pane": address})
        recovery.save_intent(
            intent.model_copy(update={"checkpoint": "allocated", "target": self.target}), "hc"
        )
        self._lock_target()
        managed.save(self.target)

    def _intent(self) -> recovery.Intent:
        intent = recovery.load_intent(self.request.item, self.request.pane, "hc")
        if not intent or any(
            getattr(intent.request, key) != getattr(self.request, key)
            for key in (*_IDENTITY, "attempt", "pane", "old_harness", "old_model")
        ):
            raise managed.ManagedError("pending recovery identity mismatch; inspect both stores")
        return intent

    def _discover(self) -> bool:
        """Find the allocation by its label; never allocate, launch or submit to find it."""
        intent = self._intent()
        live = [
            e
            for e in _hc.terminals(_hc._run_hc(["ls", "--label", f"fr_item={self.request.item}"]))
            if e.get("state") == "live" and e.get("address")
        ]
        if not live:
            if intent.target:
                raise managed.ManagedError("recorded target disappeared; inspect")
            return False
        if len(live) != 1:
            raise managed.ManagedError("ambiguous allocated item terminal; never allocate again")
        address = str(live[0]["address"])
        if address in (self.request.pane, os.environ.get("HC_TERMINAL_ID")):
            raise managed.ManagedError("source or caller-self terminal holds the item")
        recorded = intent.target.pane if intent.target else self.request.target_pane
        if recorded and recorded != address:
            raise managed.ManagedError("allocated terminal identity changed")
        self.target = intent.target or self.target.model_copy(update={"pane": address})
        self._lock_target()
        stored = managed.load(address, "hc")
        if stored:
            if any(
                getattr(stored, key) != getattr(self.target, key)
                for key in (*_IDENTITY, "attempt", "source_pane", "recovery_hold")
            ):
                raise managed.ManagedError("target descriptor identity mismatch")
            self.target = stored
        if self.owned and intent.target is None:
            recovery.save_intent(
                intent.model_copy(update={"checkpoint": "allocated", "target": self.target}), "hc"
            )
            if stored is None:
                managed.save(self.target)
        return True

    def execute(self) -> ReplacementResult:
        self._owner()
        self._discover()
        d = self._pending()
        if d.checkpoint != "prepared":
            raise managed.ManagedError("recovery already started; repair, NEVER replay")
        try:
            # Checked before any checkpoint moves: a refusal leaves the target `prepared`, which
            # --repair confirms as a shell and aborts (review t8-r3).
            refused = hc_session.wrong_shell(hc_session.get(d.pane), d.pane)
            if refused:
                return ReplacementResult(
                    False,
                    d.checkpoint,
                    "shell",
                    f"{refused}; --repair aborts the recovery",
                    pane=d.pane,
                    session=d.session,
                )
            if d.harness == "opencode":
                session = opencode.create_session(d.model, d.checkout)
                self.target = self.target.model_copy(update={"session": session})
                managed.save(self.target)
            t = self.target
            after = hc_session.turn_count(hc_session.get(t.pane))
            restore = t.harness == "omp"
            self._checkpoint("launch-started")
            if not restore:
                self._checkpoint("submission-started")  # the HOLD brief rides the launch
            # A fresh terminal's shell takes a send plain, as dispatch sends its launch; the
            # brief is read from a private file, never sent on the line (shell history). An
            # omp restore takes no prompt: its HOLD is sent once it is up.
            line = hc_session.launch_line(
                t.pane,
                t.harness,
                str(t.session),
                t.model,
                "" if restore else self.brief,
                resume=self.resume,
            )
            _hc._run_hc(["send", t.pane, line])
            if restore:
                self._restore_omp()
            else:
                self._take(after=after)
        except Exception as exc:  # noqa: BLE001 - the checkpoint is the reconciliation point
            return ReplacementResult(
                False,
                self.target.checkpoint,
                "unknown",
                f"{exc}; inspect terminal {self.target.pane}; --repair owed; NEVER replay",
                pane=self.target.pane,
                session=self.target.session,
            )
        finally:
            hc_session.drop_brief(self.target.pane)
        return ReplacementResult(
            True, "uptake-confirmed", "target", pane=self.target.pane, session=self.target.session
        )

    def _hold_result(self, sent: bool) -> ReplacementResult:
        result = super()._hold_result(sent)
        return replace(result, pane=self.target.pane)

    def reconcile(self) -> ReplacementResult:
        if not self._discover():
            return ReplacementResult(
                False,
                "allocation-pending",
                "absent",
                "confirmed absent allocation; abort, then a new explicit recovery is required",
            )
        sent = self._unsent_hold()
        if sent is not None:
            return self._hold_result(sent)
        info = hc_session.get(self.target.pane)
        if _holds(info, self.target):
            if self.target.checkpoint not in _SETTLED or not self.target.session:
                raise managed.ManagedError(
                    "no persisted uptake/session confirmation; NEVER replay brief"
                )
            return ReplacementResult(
                True,
                self.target.checkpoint,
                "target",
                pane=self.target.pane,
                session=self.target.session,
            )
        if hc_session.shell_in_front(info):
            return ReplacementResult(
                False,
                self.target.checkpoint,
                "shell",
                "confirmed shell; abort, no launch/input; the abort removes the terminal fr "
                "opened, then a new --recover may run",
                pane=self.target.pane,
            )
        raise managed.ManagedError("unknown observation of the target terminal; repair refused")

    def activate(self, *, success: bool) -> None:
        self._owner()
        result = self.reconcile()
        if result.ok != success:
            raise managed.ManagedError("live recovery truth disagrees with batch outcome")
        if self.target_pane:
            if success:
                self._checkpoint("batch-committed")
                self._checkpoint("active")
            else:
                self._checkpoint("aborted")
        recovery.save_intent(
            self._intent().model_copy(
                update={
                    "checkpoint": "active" if success else "aborted",
                    "target": self.target if self.target_pane else None,
                }
            ),
            "hc",
        )
        if not success and result.survivor == "shell" and self.target_pane:
            self._remove_aborted_target()

    def _remove_aborted_target(self) -> None:
        """Kill and remove the terminal an aborted recovery opened (#2077), once fr reads it
        again as the item's (its `fr_item` label) with only its shell in front: left live, it
        holds the item's label and every later `--recover` reads the source as not absent.
        The abort is recorded first; a removal hc refuses raises, naming the commands. A
        terminal an earlier try killed reads `finished` with its label: only `hc rm` is owed,
        as `HerdrCoreRunner.close` does (review d-r1)."""
        pane, item = self.target.pane, self.request.item
        try:
            info = hc_session.get(pane)
        except _hc.HcError as exc:
            if exc.kind in ("not_found", "finished"):
                return
            raise managed.ManagedError(f"aborted target {pane} is unreadable: {exc}") from exc
        labels = info.get("labels")
        finished = info.get("state") == "finished"  # killed by an earlier try: rm is owed
        if (labels.get("fr_item") if isinstance(labels, dict) else None) != item or not (
            finished or hc_session.shell_in_front(info)
        ):
            raise managed.ManagedError(
                f"aborted target {pane} is no longer {item}'s shell; it was left in place: "
                "inspect it"
            )
        for verb in ("rm",) if finished else ("kill", "rm"):
            try:
                _hc._run_hc([verb, pane])
            except _hc.HcError as exc:
                if exc.kind == "not_found" or (verb == "kill" and exc.kind == "finished"):
                    continue
                raise managed.ManagedError(
                    f"recovery aborted, but `hc {verb} {pane}` failed ({exc}): run `hc kill "
                    f"{pane}` and `hc rm {pane}` before a new --recover"
                ) from exc


class _UntellableError(Exception):
    """Whether a classic descriptor is the batch's cannot be told; the message says why."""


def _tied(d: managed.Descriptor, path: Path, request: ReplacementRequest) -> bool:
    """Whether the classic descriptor *d* (at *path*) belongs to the batch's current dispatch.
    A classic Claude dispatch writes no descriptor, so a Claude one counts only when a
    successful replacement since that dispatch recorded its session; an OpenCode or omp one is
    written at dispatch, so it counts only when it is not older than the dispatch. Raises
    `_UntellableError` when the file's age or the dispatch's time cannot be read."""
    if d.harness == "claude":
        return d.session is not None and d.session in request.replaced_sessions
    try:
        since = datetime.fromisoformat(request.dispatched_at or "")
    except ValueError as exc:
        raise _UntellableError(
            f"the batch's dispatch time {request.dispatched_at!r} is unreadable"
        ) from exc
    try:
        return path.stat().st_mtime >= since.timestamp()
    except OSError as exc:
        raise _UntellableError(f"its age is unreadable ({exc})") from exc


def classic_source(item: str, pane: str, request: ReplacementRequest) -> managed.Descriptor | None:
    """The classic herdr descriptor fr holds for *item* in *pane*, found by a scan of the cache
    (its server, the socket it was keyed by, is not this process's to name). A file whose name is
    not its own key is no descriptor of fr's, and one an earlier dispatch left (`_tied`) is not
    the batch's; two that match refuse. A descriptor-named file that cannot be read or parsed,
    and one of the batch whose tie to the current dispatch cannot be told, could be the batch's:
    either refuses, naming the files, rather than reading as no descriptor (which would offer
    `--source-gone`)."""
    found = []
    doubts: list[str] = []
    for path in sorted(managed.cache_dir().glob("*.json")):
        if not re.fullmatch(r"[0-9a-f]{64}\.json", path.name):
            continue
        try:
            d = managed.Descriptor.model_validate_json(path.read_text())
        except (OSError, ValueError) as exc:
            doubts.append(f"{path} is unreadable ({type(exc).__name__})")
            continue
        key = hashlib.sha256(f"{d.server}\0{d.pane}".encode()).hexdigest()
        if d.host == "herdr" and d.item == item and d.pane == pane and path.stem == key:
            try:
                if _tied(d, path, request):
                    found.append(d)
            except _UntellableError as exc:
                doubts.append(f"{path}: {exc}")
    if doubts:
        raise managed.ManagedError(
            f"cannot tell which classic descriptor is {item}'s in pane {pane}: "
            + "; ".join(doubts)
            + "; inspect or remove those files, then retry"
        )
    if len(found) > 1:
        raise managed.ManagedError(f"{len(found)} classic descriptors name {item} in pane {pane}")
    return found[0] if found else None


def herdr_server_state(socket: str | None) -> str | None:
    """What herdr answers about the server at *socket* (None: its default one): `running`, its
    error code (`server_not_running` when none listens), or None when herdr cannot be asked."""
    env = {k: v for k, v in os.environ.items() if k != "HERDR_SOCKET_PATH"}
    if socket:
        env["HERDR_SOCKET_PATH"] = socket
    try:
        done = subprocess.run(
            ["herdr", "pane", "list"], env=env, capture_output=True, text=True, timeout=30
        )
    except OSError, subprocess.TimeoutExpired:
        return None
    if done.returncode == 0:
        return "running"
    return _error_code((done.stderr or done.stdout).strip())


class CrossHostRecovery(Recovery):
    """`--recover --to herdr-core` of a classic herdr batch (R11).

    The source is the classic descriptor fr holds for the batch's item and pane. It is
    positively absent when its server's socket is gone or herdr asked with that socket answers
    `server_not_running`. With no descriptor, the default herdr server must answer
    `server_not_running` and the operator must pass `--source-gone`. The session id is the
    classic descriptor's; nothing here reads herdr's rosters, its workspace or its omp check,
    or writes the classic intent store."""

    def _source(self) -> managed.Descriptor | None:
        return classic_source(self.request.item, self.request.pane, self.request)

    def _absent(self) -> None:
        source = self._source()
        if source is not None:
            if Path(source.server).exists():
                state = herdr_server_state(source.server)
                if state != "server_not_running":
                    raise managed.ManagedError(
                        f"the classic herdr server at {source.server} still answers "
                        f"({state or 'unreadable'}); its session may live"
                    )
        else:
            if not self.request.source_gone:
                raise managed.ManagedError(
                    f"fr holds no classic descriptor for {self.request.item} in pane "
                    f"{self.request.pane}, so it cannot name the batch's herdr server; pass "
                    "--source-gone to acknowledge that it is gone"
                )
            state = herdr_server_state(None)
            if state != "server_not_running":
                raise managed.ManagedError(
                    f"the default herdr server answers {state or 'nothing readable'}, not "
                    "server_not_running; the source is not positively absent"
                )
        self._no_live_item()


def operation(request: ReplacementRequest) -> Operation:
    """The operation *request* names (`HerdrCoreRunner.replacement_session`)."""
    if not request.recover:
        return Operation(request)
    if request.from_runner is None:
        return Recovery(request)
    if request.from_runner == "herdr":
        return CrossHostRecovery(request)
    raise managed.ManagedError(f"recovery from runner {request.from_runner} is unsupported")
