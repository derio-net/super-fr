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
- **Recovery (R10).** A positively absent source is recovered into a NEW terminal, labelled as
  dispatch labels one, whose launch line (the recovery HOLD brief included) is sent with one
  `hc send`, as dispatch sends it: a fresh terminal's shell takes a send plain.
- **Cross-host recovery (R11).** `CrossHostRecovery` moves a classic herdr batch whose server
  is gone onto hc. Absence is proved from the classic descriptor's server, never from
  herdr's rosters; the classic intent store, `HERDR_WORKSPACE_ID` and herdr's omp integration
  check play no part.

Nothing here replays a brief: a failure leaves a checkpoint that `--repair` reconciles from
what hc shows.
"""

from __future__ import annotations

import os
import subprocess
import uuid
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

from fr.artifacts.atomic import write_text_atomic
from fr.git import git_answer
from fr_dispatch.launch import validate_model
from fr_dispatch.protocols import ReplacementInspection, ReplacementRequest, ReplacementResult
from pydantic import ValidationError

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
    labels = info.get("labels") if isinstance(info.get("labels"), dict) else {}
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
            raise managed.ManagedError(f"pending checkpoint {d.checkpoint}; repair owed")
        if any(getattr(d, key) != getattr(self.source, key) for key in _IDENTITY):
            raise managed.ManagedError("managed source identity mismatch")
        if not d.session:
            raise managed.ManagedError("no recorded session id")
        self.source = self.source.model_copy(update={"session": d.session})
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
        argv, flag = _brief_argv(t, resume=t.harness == "omp")
        if self.brief:
            path = hc_restart._write_brief(t.pane, self.brief)
            line = hc_restart.brief_line(t.checkout, argv, flag, path, cd)
        else:
            line = hc_session.shell_line(argv)
            if cd:
                line = f"cd {hc_session.shell_word(t.checkout)} && {line}"
        if not hc_session.shell_in_front(hc_session.get(t.pane)):
            raise managed.ManagedError("shell-not-in-front: a program took the terminal")
        self._checkpoint("launch-started")
        in_line = bool(self.brief) and t.harness != "opencode"
        if in_line:
            self._checkpoint("submission-started")  # the brief rides the line
        hc_session.type_line(t.pane, line)
        self._take(prefilled=t.harness == "opencode", in_line=in_line)
        return ReplacementResult(True, "uptake-confirmed", "target", session=self.target.session)

    def _take(self, *, prefilled: bool, in_line: bool) -> None:
        """Wait for the launched harness to take its brief; checkpoint each step."""
        t = self.target
        if not in_line:
            hc_session.wait_ready(t.pane, t.harness, t.session, prefilled=prefilled)
            self._checkpoint("target-ready")
        if prefilled or in_line:
            if not in_line:
                self._checkpoint("submission-started")
            try:
                if prefilled:
                    hc_session.press_enter(t.pane)
                hc_session.wait_turn_started(t.pane, t.harness, t.session)
            except Exception:
                self._checkpoint("submission-uncertain")
                raise
        self._checkpoint("uptake-confirmed")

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


def operation(request: ReplacementRequest) -> Operation:
    """The operation *request* names (`HerdrCoreRunner.replacement_session`)."""
    return Operation(request)
