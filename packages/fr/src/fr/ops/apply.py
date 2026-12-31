"""`fr ops apply` (spec 2026-10-22-fr-ops R4, R11, §C): run ops in `needs` order.

Pure over the same ports as `fr.ops.engine` plus an `Applier` (runs an op's `apply:`
once, for one identity), a `Prompt` (the terminal) and a `record` callback (the
evidence writer), so its tests run no subprocess. Each op is checked first through
`engine.status` — the one definition of DONE — so a DONE or N/A op is skipped and
writes nothing. Probes and applies run under `fr.ops.probe` (minimal env, closed
stdin, timeout) except an `interactive: true` op, which runs with the operator's
terminal attached (`probe.run_interactive`) and so needs one.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from fr.ops.engine import Journal, Runner, StatusRow, order, runner_secrets, status
from fr.ops.engine import OrderError as OrderError  # re-export for callers
from fr.ops.evidence import recorded_close
from fr.ops.identity import IdentityError, IdentityResolver
from fr.ops.lint import print_only
from fr.ops.load import LoadedOp
from fr.ops.mask import last_line, sanitise_reason, strip_control
from fr.ops.model import UndoNone
from fr.ops.probe import DEFAULT_TIMEOUT, NOT_FOUND, TIMED_OUT, run_interactive, run_probe_full

ALREADY_DONE = "already done, nothing written"


FOUND_DONE = "found done by its check; apply not run"
"""The reason on a `done` entry written for an op whose check already passed, so no
apply ran (gh#1614): the entry must not read as if fr performed the action."""

APPLIED_DONE = "applied by fr ops apply; check passed after"
"""The reason on a `done` entry written after fr ran the op's apply and its check passed."""

APPLIED_UNCHECKED = "applied; no check — attest it"
"""The reason recorded when an op with `apply:` and no `check:` was applied: status
cannot verify it, so a person attests it; a re-run does not silently re-apply."""


APPLIED_AWAITING_PROOF = "applied; awaiting a recorded proof"
"""The reason recorded when a `check: proof` op's apply ran: no probe can close it, so the
operator records its proof (`fr ops prove`); a re-run does not apply it again."""


class ApplyRefused(Exception):  # noqa: N818
    """The run cannot proceed at all (exit 2): nothing further is attempted. Carries
    what already ran, so the caller can report it before the refusal."""

    def __init__(self, message: str, result: ApplyResult | None = None) -> None:
        super().__init__(message)
        self.result = result


class Applier(Protocol):
    def __call__(
        self, lo: LoadedOp, env: Mapping[str, str], interactive: bool
    ) -> tuple[int, str]: ...


class Prompt(Protocol):
    def has_terminal(self) -> bool: ...
    def confirm(self, text: str) -> bool: ...


class TtyPrompt:
    """The operator's terminal: `/dev/tty` for the question, so an agent's piped
    stdin can never answer it. `has_terminal` is the artifact gate's predicate."""

    def __init__(self, tty: str = "/dev/tty") -> None:
        self.tty = tty

    def has_terminal(self) -> bool:
        from fr.artifacts.trigger import is_interactive

        return is_interactive()

    def confirm(self, text: str) -> bool:
        return self._line(f"{text}\nProceed? [y/N] ").lower() in ("y", "yes")

    def ask(self, text: str) -> str:
        """One line the operator types at the terminal ("" when there is none)."""
        return self._line(f"{text}\n> ")

    def _line(self, question: str) -> str:
        """Ask on the tty and read one line back, unbuffered at the descriptor (a text
        "r+" stream on a tty read nothing back after its own write). A question quotes the
        PR, so no control character of it reaches the terminal."""
        try:
            fd = os.open(self.tty, os.O_RDWR | os.O_NOCTTY)
        except OSError:
            return ""
        try:
            os.write(fd, strip_control(question).encode())
            got = bytearray()
            while not got.endswith(b"\n"):
                chunk = os.read(fd, 1)
                if not chunk:
                    break
                got += chunk
            return got.decode("utf-8", "replace").strip()
        except OSError:
            return ""
        finally:
            os.close(fd)


class Record(Protocol):
    def __call__(
        self,
        *,
        op: str,
        result: str,
        phase: str,
        identity: str | None = None,
        reason: str | None = None,
        attested_by: str | None = None,
        head: str | None = None,
        text: str | None = None,
        harness: str | None = None,
        model: str | None = None,
    ) -> object: ...


@dataclass(frozen=True)
class ApplyStep:
    op_id: str
    outcome: str
    """skipped | applied | needs-attestation | needs-proof | failed | open | declined |
    not-ready | manual"""
    message: str


@dataclass
class ApplyResult:
    steps: list[ApplyStep] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(
            s.outcome in ("skipped", "applied", "needs-attestation", "needs-proof")
            for s in self.steps
        )

    @property
    def needs_attestation(self) -> list[str]:
        return [s.op_id for s in self.steps if s.outcome == "needs-attestation"]

    @property
    def needs_proof(self) -> list[str]:
        return [s.op_id for s in self.steps if s.outcome == "needs-proof"]


class ShellApplier:
    """Runs an op's `apply:` through `fr.ops.probe`. Applies may legitimately run
    longer than a check, so the bound is ten times the probe timeout."""

    def __init__(
        self, repo_root: Path, *, passthrough: Sequence[str] = (), timeout: float = DEFAULT_TIMEOUT
    ) -> None:
        self.repo_root = repo_root
        self.passthrough = tuple(passthrough)
        self.timeout = timeout * 10

    def __call__(self, lo: LoadedOp, env: Mapping[str, str], interactive: bool) -> tuple[int, str]:
        command = lo.op.apply
        assert command is not None
        if interactive:
            return run_interactive(
                command, self.repo_root, extra=env, passthrough=self.passthrough
            ), ""
        rc, out, err = run_probe_full(
            command, self.repo_root, extra=env, passthrough=self.passthrough, timeout=self.timeout
        )
        if rc == TIMED_OUT:
            return rc, f"timed out after {self.timeout:g}s"
        if rc == NOT_FOUND and not out.strip():
            return rc, "bash could not run"
        for text in (out, err):  # stderr only when stdout said nothing
            lines = [line for line in text.splitlines() if line.strip()]
            if lines:
                return rc, lines[-1].strip()
        return rc, ""


def undo_text(lo: LoadedOp) -> str:
    undo = lo.op.undo
    if undo is None:
        return "none declared"
    return f"none: {undo.none}" if isinstance(undo, UndoNone) else undo


def confirmation_text(lo: LoadedOp) -> str:
    """What the prompt shows: the op, and for a mutating one its side effects and undo."""
    text = f"apply {lo.op.id} — {lo.op.summary}"
    if lo.op.rows:
        text += f"\n  walks the acceptance rows: {', '.join(lo.op.rows)}"
    if lo.op.mutating:
        effects = "; ".join(lo.op.side_effects) or "(none declared)"
        text += f"\n  MUTATING. side effects: {effects}\n  undo: {undo_text(lo)}"
    return text


def by_hand(lo: LoadedOp) -> str | None:
    """What a person does for an op with nothing to run (no `apply:`, or one that only
    prints, gh#1614), or None when its apply acts."""
    op = lo.op
    if op.apply and not print_only(op.apply):
        return None
    if op.apply:
        return op.apply.strip()
    return op.commands if isinstance(op.commands, str) else "; ".join(op.commands or ())


def _flag_gap(lo: LoadedOp, yes: bool, yes_mutating: bool) -> str | None:
    """The flag still missing for `lo` to run without a terminal (a mutating op needs
    BOTH `--yes` and `--yes-mutating`), or `None`."""
    if not yes:
        return "--yes --yes-mutating" if lo.op.mutating else "--yes"
    if lo.op.mutating and not yes_mutating:
        return "--yes-mutating"
    return None


def _confirmed(lo: LoadedOp, prompt: Prompt, yes: bool, yes_mutating: bool) -> bool:
    if _flag_gap(lo, yes, yes_mutating) is None:
        return True
    if prompt.has_terminal():
        return prompt.confirm(confirmation_text(lo))
    raise ApplyRefused(
        f"op {lo.op.id!r} needs confirmation and there is no terminal: pass "
        f"{_flag_gap(lo, yes, yes_mutating)}"
    )


def _latest_reason(lo: LoadedOp, journal: Journal) -> str | None:
    ev = journal.latest(lo.op.id, runbook=lo.runbook)
    return ev.reason if ev is not None else None


def _already_applied_unchecked(lo: LoadedOp, journal: Journal) -> bool:
    ev = journal.latest(lo.op.id, runbook=lo.runbook)
    return lo.op.check is None and ev is not None and ev.reason == APPLIED_UNCHECKED


def apply_ops(
    ops: Iterable[LoadedOp],
    *,
    runner: Runner,
    applier: Applier,
    identities: IdentityResolver,
    journal: Journal,
    prompt: Prompt,
    record: Record,
    yes: bool = False,
    yes_mutating: bool = False,
    known: set[str] | None = None,
    outside: Sequence[LoadedOp] = (),
    settle: Callable[[LoadedOp], list[str]] | None = None,
    again: bool = False,
) -> ApplyResult:
    """Apply `ops` in dependency order, stopping at the first failure. Raises
    `OrderError` (cycle / unknown need) before anything runs, `ApplyRefused` when a
    confirmation or terminal is missing — before the first apply, for every op still
    to run. `outside` are ops the selection needs but does not include: each must
    already be DONE or N/A. *settle*: for an op already closed by its record, the walks of
    the rows it names that its closure still owes, written with no apply run (spec
    2026-12-batch-premerge-ops-coverage R13); the lines it returns say so. *again*: an op its
    check closes is recorded again, as a new entry (the DevOps stage, whose earlier record of
    it the PR head or the artifact pin carries, R14)."""
    ordered = order(list(ops), known=known)
    result = ApplyResult()

    def keep(*, op: str, **kw: Any) -> object:
        """*record*, whose failure never hides what ran: the op may have moved the placement
        its workspace was set up under (review d-r4) or removed its own plan (d-r10), and
        under stealth a refused push takes the entry back (d-r6). The steps so far are
        reported with the refusal."""
        try:
            return record(op=op, **kw)
        except Exception as exc:
            said = f" ({kw['reason']})" if kw.get("reason") else ""
            raise ApplyRefused(
                f"op {op!r}: the result {kw['result']!r}{said} was NOT recorded: {exc}. Look at "
                "what the op did before you run it again",
                result,
            ) from exc

    def step(op_id: str, outcome: str, message: str) -> None:
        result.steps.append(ApplyStep(op_id, outcome, message))

    def row_of(lo: LoadedOp) -> StatusRow:
        return status([lo], runner=runner, identities=identities, journal=journal)[0]

    for need in outside:
        got = row_of(need)
        if got.state not in ("DONE", "N/A"):
            raise ApplyRefused(
                f"op {need.op.id!r} is needed but not selected and reads {got.label}"
                f"{f' ({got.reason})' if got.reason else ''}; bring it to DONE first"
            )

    if not prompt.has_terminal():  # nothing may be refused halfway through the run
        for lo in ordered:
            if (
                row_of(lo).state in ("DONE", "N/A", "CANNOT-VERIFY")
                or by_hand(lo) is not None  # a manual step, never run
            ):
                continue
            if lo.op.interactive:
                raise ApplyRefused(f"op {lo.op.id!r} is interactive and needs a terminal")
            gap = _flag_gap(lo, yes, yes_mutating)
            if gap is not None and not _already_applied_unchecked(lo, journal):
                raise ApplyRefused(
                    f"op {lo.op.id!r} needs confirmation and there is no terminal: pass {gap}"
                )

    for lo in ordered:
        op = lo.op
        row = row_of(lo)
        if row.state in ("DONE", "N/A"):
            if again and row.how == "checked":
                keep(op=op.id, result="done", phase=op.phase, reason=FOUND_DONE)
                step(op.id, "skipped", f"{op.id}: {row.label} — checked again; recorded it")
            elif recorded_close(lo, journal.latest(op.id, runbook=lo.runbook)) is None:
                # R7: record the closure observed, once; a rerun then writes nothing.
                if row.state == "DONE":
                    keep(op=op.id, result="done", phase=op.phase, reason=FOUND_DONE)
                else:
                    keep(op=op.id, result="na", phase=op.phase)
                step(op.id, "skipped", f"{op.id}: {row.label} — already done; recorded it")
            elif settle is not None and settle(lo):
                step(op.id, "skipped", f"{op.id}: {row.label} — already done; its rows walked")
            else:
                step(op.id, "skipped", f"{op.id}: {row.label} — {ALREADY_DONE}")
            continue
        if row.state == "CANNOT-VERIFY":
            step(op.id, "failed", f"{op.id}: cannot verify ({row.reason}); not applied")
            break
        if op.phase == "post-merge" and op.ready:
            rc, out = runner(op.ready, {})
            line = last_line(out)
            if rc != 0:
                why = sanitise_reason(line, runner_secrets(runner)) or f"exit {rc}"
                step(
                    op.id, "not-ready", f"{op.id}: `ready:` does not pass yet ({why}); not applied"
                )
                break
        prove = f"then record its proof: `fr ops prove {op.id} --note …`"
        closes = (
            prove
            if op.is_proof
            else f"then attest it: `fr ops attest {op.id} --note …`"
            if op.check is None
            else "its check closes it once that is done"
        )
        if not op.apply:
            todo = by_hand(lo)
            text = f"{op.id}: no apply — do it by hand" + (f": {todo}" if todo else "")
            # A proof op closes only by its proof, so the by-hand step is the expected path,
            # not a failure: the gate then names the ops-workspace `fr ops prove`.
            step(op.id, "needs-proof" if op.is_proof else "manual", f"{text}; {closes}")
            break
        if op.is_proof and _latest_reason(lo, journal) == APPLIED_AWAITING_PROOF:
            step(op.id, "needs-proof", f"{op.id}: already applied; {prove}")
            break
        if print_only(op.apply):
            # gh#1614: an echo exits 0 and changes nothing; counting it applied would
            # let the ledger say an action happened that never did.
            step(
                op.id,
                "manual",
                f"{op.id}: its apply only prints, so it changes nothing — do it by hand "
                f"(or give the op a real apply): {op.apply.strip()}; {closes}",
            )
            break
        if op.interactive and not prompt.has_terminal():
            raise ApplyRefused(f"op {op.id!r} is interactive and needs a terminal", result)
        if _already_applied_unchecked(lo, journal):
            if not prompt.has_terminal():
                step(
                    op.id,
                    "needs-attestation",
                    f"{op.id}: already applied and there is no check — attest it "
                    f"(`fr ops attest {op.id}`), or re-run at a terminal to apply again",
                )
                continue
            if not prompt.confirm(
                f"{op.id} was ALREADY APPLIED (unchecked); apply again?\n" + confirmation_text(lo)
            ):
                step(op.id, "declined", f"{op.id}: declined; nothing applied")
                break
        elif not _confirmed(lo, prompt, yes, yes_mutating):
            step(op.id, "declined", f"{op.id}: declined; nothing applied")
            break

        secrets: list[str] = []
        failed = False
        for name in op.identities or (None,):
            env: Mapping[str, str] = {}
            if name is not None:
                try:
                    env = identities(name)
                except IdentityError as e:
                    step(op.id, "failed", f"{op.id}: {e} (identity {name}); not applied")
                    return result
                secrets += list(env.values())
            rc, line = applier(lo, env, op.interactive)
            if rc != 0:
                masked = [*secrets, *runner_secrets(applier)]
                reason = sanitise_reason(line, masked) or f"exit {rc}"
                keep(op=op.id, result="failed", phase=op.phase, identity=name, reason=reason)
                step(
                    op.id,
                    "failed",
                    f"{op.id}: apply failed{f' as {name}' if name else ''} ({reason}); "
                    f"undo: {undo_text(lo)}",
                )
                failed = True
                break
        if failed:
            break

        after = row_of(lo)
        if after.state == "DONE":
            keep(op=op.id, result="done", phase=op.phase, reason=APPLIED_DONE)
            step(op.id, "applied", f"{op.id}: applied; {after.label}")
        elif op.is_proof and after.state == "OPEN":
            keep(op=op.id, result="open", phase=op.phase, reason=APPLIED_AWAITING_PROOF)
            step(op.id, "needs-proof", f"{op.id}: applied; {prove}")
            break
        elif after.state == "UNVERIFIABLE":
            keep(op=op.id, result="open", phase=op.phase, reason=APPLIED_UNCHECKED)
            step(
                op.id,
                "needs-attestation",
                f"{op.id}: {APPLIED_UNCHECKED} (`fr ops attest {op.id} --note …`)",
            )
        else:
            keep(
                op=op.id,
                result="open",
                phase=op.phase,
                identity=after.identity,
                reason=after.reason,
            )
            step(
                op.id,
                "open",
                f"{op.id}: applied but the check still reads {after.state} ({after.reason}); "
                f"undo: {undo_text(lo)}",
            )
            break
    return result
