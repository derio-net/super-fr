"""Verifying an `answered_by: operator` claim before it is written (p3-r1).

Lives in `fr.journal`, not in a command, because every path that writes a
resolution goes through the step-record engine (`fr.record.apply`) — the
verbs `fr journal add --resolves` / `fr journal resolve` and a whole step's
`fr run resolve --record` alike. A check that lived in one verb was a check
the record path skipped.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping

from fr.journal.model import JournalEntry, journal_stamp_as_utc

__all__ = ["OperatorClaimRefusedError", "verify_operator_answer", "verify_operator_claim"]

FIX_INSTEAD = (
    "fix the finding instead, or, for one filed out of scope and fixed since, file the fix "
    "as its own finding"
)
"""The way forward from a refused resolution that needs no readable session."""


class OperatorClaimRefusedError(Exception):
    """fr observed the transcript and the operator claim does not hold, or the claim
    binds and fr cannot read the session, or the session store is moved."""


def verify_operator_claim(
    entries: Iterable[JournalEntry],
    finding_id: str,
    env: Mapping[str, str] | None = None,
) -> str | None:
    """Check an `answered_by: operator` claim on a resolution of `finding_id`.

    The window opens at the finding's LAST out-of-scope record (else the
    finding itself): an operator answer from before the orchestrator moved it
    out answered something else. Same observation the brainstorm gate makes
    (`fr.run.telemetry.operator_answered_since`): observed and answered →
    `None` (record); observed and not → raise `OperatorClaimRefusedError`
    (nothing written). A resolution closes something, so it BINDS: where fr
    cannot read the session it is refused too (super-fr#1908, R3), with a way
    forward that needs no readable session.
    """
    env = os.environ if env is None else env
    since = next(
        (
            e.created
            for e in reversed(list(entries))
            if e.id == finding_id or (e.resolves == finding_id and e.out_of_scope)
        ),
        None,
    )
    return verify_operator_answer(
        finding_id,
        since,
        journal_stamp_as_utc(since) if since else None,
        env,
        binding=True,
        instead=FIX_INSTEAD,
    )


def verify_operator_answer(
    subject: str,
    since: str | None,
    since_utc: str | None,
    env: Mapping[str, str] | None = None,
    *,
    binding: bool,
    instead: str = FIX_INSTEAD,
) -> str | None:
    """The check under every operator claim: did the operator ANSWER a question in
    this session at or after `since_utc` (shown to the reader as `since`)?
    `subject` names the claim in the messages; no `since_utc` is "not observable".

    Observed and answered → `None`. Observed and not → `OperatorClaimRefusedError`.
    Not observable → a `binding` claim (one that closes or loosens something: a
    resolution, a narrowing, a lowered exit) is refused, naming why and `instead`,
    the way forward that needs no readable session; any other claim returns the
    line to print, and is recorded as the operator's, unverified. A moved session
    store (`fr.run.telemetry.MovedStoreError`) is refused whatever the claim."""
    from fr.harness.detect import detect_harness
    from fr.harness.model import HarnessError
    from fr.run.telemetry import MovedStoreError, operator_answered_since

    env = os.environ if env is None else env
    try:
        observed = operator_answered_since(env, since_utc) if since_utc else None
    except MovedStoreError as e:
        raise OperatorClaimRefusedError(f"{subject}: {e}") from e
    if observed is True:
        return None
    if observed is False:
        raise OperatorClaimRefusedError(
            f"{subject}: no answered question in this session's transcript since "
            f"{since} — `answered_by: operator` is a claim fr can check here, and it does "
            "not hold. Ask the operator with your harness's question tool, then resolve "
            "again."
        )
    try:
        harness = detect_harness(env)
    except HarnessError as e:
        raise OperatorClaimRefusedError(str(e)) from e
    why = _why_unread(harness, env)
    if binding:
        raise OperatorClaimRefusedError(
            f"{subject}: fr cannot read the operator's answer on "
            f"{harness or 'an unrecognised harness'} ({why}), and `answered_by: operator` "
            "here closes or loosens something, so it needs a session fr can read. Nothing "
            f"was written. Instead, {instead}; or run the command from a session fr can read."
        )
    return (
        f"{subject}: `answered_by: operator` recorded unverified on "
        f"{harness or 'an unrecognised harness'}: {why}"
    )


def _why_unread(harness: str | None, env: Mapping[str, str]) -> str:
    """Why fr could not read an operator's answer on `harness`."""
    if harness == "claude-code":
        return "the session transcript is not readable here"
    if harness in ("opencode", "omp"):
        # fr HAS a reader here, and the row's scope_note describes the
        # verification — quoting it now would claim a check that did not run
        # (p3-r3). Say what could not be read, as every gate does.
        from fr.run.observed import why_unobservable

        return why_unobservable(harness, env, "questions")
    from fr.harness import load_matrix

    # No reader: the reason is the parity row's own `scope_note`, never a
    # second hand-typed copy of it (the same rule the brainstorm gate
    # follows).
    row = next(s for s in load_matrix().surfaces if s.id == "out-of-scope-operator-guard")
    cell = row.harnesses.get(harness) if harness is not None else None
    return (cell.scope_note if cell else None) or "fr cannot read an operator answer here"
