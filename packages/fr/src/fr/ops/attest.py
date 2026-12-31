"""The two closures that rest on the operator's word, at a terminal, in an ops profile.

`fr ops attest` (spec 2026-10-22-fr-ops R8) closes an UNVERIFIABLE op, one with no
`check:`. `fr ops prove` writes the `result: proof` entry R7 reads for an op whose
`check:` is `proof`, which no probe can close. Each refuses the other's ops, so status
and the PR body always tell an attested op from a proved one.

Either records again over its own DONE, after a confirmation that says so: the gate ignores
an entry the PR head or the artifact pin carries, or one from before a refresh reopened the
op, while status still folds it, so a fresh entry on the ops branch is the way out
(gh#1987)."""

from __future__ import annotations

from dataclasses import replace

from fr.ops.apply import Prompt, Record
from fr.ops.binding import Binding
from fr.ops.engine import Journal, Runner, StatusRow, runner_secrets, status
from fr.ops.identity import IdentityResolver
from fr.ops.load import LoadedOp
from fr.ops.mask import REASON_MAX, sanitise_reason
from fr.ops.model import Op


class AttestRefused(Exception):  # noqa: N818
    """The attestation or proof cannot be recorded (exit 2)."""


def _clean_note(note: str, runner: Runner, prompt: Prompt) -> str:
    """The note as it will be recorded, or a refusal. Checked before any prompt."""
    if "\n" in note or "\r" in note:
        raise AttestRefused("--note must be a single line")
    if not prompt.has_terminal():
        raise AttestRefused("this needs a terminal; nothing written")
    if not note.strip():
        raise AttestRefused("--note must say what you did or saw")
    clean = sanitise_reason(note, runner_secrets(runner), typed=True)
    if not clean:
        raise AttestRefused(f"--note must be at most {REASON_MAX} characters")
    return clean


def _walked(op: Op, binding: Binding | None) -> str:
    """The confirmation's line on the acceptance rows the word walks, and as whom; "" for an op
    that names none."""
    if not op.rows:
        return ""
    who = f" (as {binding.harness} / {binding.model})" if binding is not None else ""
    return f"\n  walks the acceptance rows: {', '.join(op.rows)}{who}"


def _again(row: StatusRow, how: str) -> str:
    """The confirmation's lead for an op this verb closed before, "" when it did not."""
    if row.state != "DONE" or row.how != how:
        return ""
    return f"{row.op_id} is already {row.label}; record it again?\n"


def attest_op(
    lo: LoadedOp,
    *,
    note: str,
    runner: Runner,
    identities: IdentityResolver,
    journal: Journal,
    prompt: Prompt,
    record: Record,
    binding: Binding | None = None,
) -> StatusRow:
    """Record `result: attested` for a checkless op; *binding*: what it is bound to, for an op
    that names rows (`fr.ops.binding.bind`)."""
    op = lo.op
    if op.is_proof:
        raise AttestRefused(
            f"op {op.id!r} is a proof op (check: proof); record its proof with "
            f"`fr ops prove {op.id} --note …`"
        )
    if op.check is not None:
        raise AttestRefused(f"op {op.id!r} has a check; it is verified, not attested")
    clean = _clean_note(note, runner, prompt)
    row = status([lo], runner=runner, identities=identities, journal=journal)[0]
    lead = _again(row, "attested")
    if row.state != "UNVERIFIABLE" and not lead:
        raise AttestRefused(f"op {op.id!r} is {row.label}; only an UNVERIFIABLE op is attested")
    if not prompt.confirm(
        f"{lead}attest {op.id} — {op.summary}\n  as done by you, noting: {note}"
        + _walked(op, binding)
    ):
        raise AttestRefused("not confirmed; nothing written")
    bound = binding.fields() if binding is not None else {}
    record(op=op.id, result="attested", phase=op.phase, reason=clean, attested_by="operator",
           **bound)  # fmt: skip
    return replace(row, state="DONE", how="attested", reason=None)


def prove_op(
    lo: LoadedOp,
    *,
    note: str,
    runner: Runner,
    identities: IdentityResolver,
    journal: Journal,
    prompt: Prompt,
    record: Record,
    binding: Binding | None = None,
) -> StatusRow:
    """Record `result: proof` for a `check: proof` op. The note says what proved it; *binding*
    as for `attest_op`."""
    op = lo.op
    if not op.is_proof:
        how = "attest it (`fr ops attest`)" if op.check is None else "its check closes it"
        raise AttestRefused(f"op {op.id!r} is not a proof op (check: proof); {how}")
    clean = _clean_note(note, runner, prompt)
    row = status([lo], runner=runner, identities=identities, journal=journal)[0]
    lead = _again(row, "proof")
    if row.state != "OPEN" and not lead:
        raise AttestRefused(f"op {op.id!r} is {row.label}; nothing written")
    if not prompt.confirm(
        f"{lead}prove {op.id} — {op.summary}\n  as proved by you, noting: {note}"
        + _walked(op, binding)
    ):
        raise AttestRefused("not confirmed; nothing written")
    bound = binding.fields() if binding is not None else {}
    record(op=op.id, result="proof", phase=op.phase, reason=clean, attested_by="operator",
           **bound)  # fmt: skip
    return replace(row, state="DONE", how="proof", reason=None)
