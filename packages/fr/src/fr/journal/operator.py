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

from fr.journal.leftovers import reopen_command, reopen_id
from fr.journal.model import (
    JournalEntry,
    effective_finding_states,
    journal_stamp_as_utc,
    leftover_ids,
    runs_own_finding,
    unauthorized_fixes,
)

__all__ = [
    "OperatorClaimRefusedError",
    "cure_in_record",
    "cure_without_operator",
    "verify_operator_answer",
    "verify_operator_claim",
]

_WITHOUT_CLAIM = "without the operator's claim (`answered_by: operator`)"


def _own(entries: list[JournalEntry], fid: str) -> bool:
    return runs_own_finding(fid, next((e.review_scope for e in entries if e.id == fid), None))


def cure_without_operator(scope: str, slug: str, entries: list[JournalEntry], fid: str) -> str:
    """How a leftover, or a finding flagged as an unauthorized fix, is settled with no word
    from the operator. The run's own finding is reopened first: only then does a fix of it
    stand. Another change's goes back out of scope."""
    if _own(entries, fid):
        return (
            f"reopen the finding (`{reopen_command(scope, slug, fid, entries)}`), fix it, and "
            f"resolve it as fixed {_WITHOUT_CLAIM}"
        )
    return "resolve it out of scope again and file the fix as its own finding"


def cure_in_record(entries: list[JournalEntry], fid: str) -> str:
    """`cure_without_operator` in the words of the step record that holds the journal."""
    if not _own(entries, fid):
        return (
            f'`- {{id: {fid}, state: out-of-scope, body: "<why>"}}`, and file the fix as its own '
            "finding"
        )
    found = next(e for e in entries if e.id == fid and e.resolves is None)
    where = ""
    if found.scope == "plan":
        where = f", phase: {found.phase}" if found.phase is not None else ", global: true"
    return (
        f"reopen the finding, under `journal`: `- {{kind: finding, id: {reopen_id(fid, entries)}, "
        f'resolves: {fid}, state: open, title: "reopen {fid}: this change\'s to fix"{where}}}`, '
        f"and close it under `resolves` {_WITHOUT_CLAIM}: "
        f'`- {{id: {fid}, state: fixed, body: "<what changed, and the test that pins it>"}}`'
    )


def _way_forward(slug: str, entries: list[JournalEntry], claim: JournalEntry) -> str:
    """What a refused resolution can still do with no readable session: one text per case."""
    fid = claim.resolves or claim.id
    if fid in unauthorized_fixes(entries) or fid in leftover_ids(entries):
        return cure_without_operator(claim.scope, slug, entries, fid)
    if effective_finding_states(entries).get(fid) == "out-of-scope":
        return "leave it out of scope, and file a fix of it as its own finding"
    if claim.out_of_scope and _own(entries, fid):
        return f"fix the finding, and resolve it as fixed {_WITHOUT_CLAIM}"
    return f"resolve it {_WITHOUT_CLAIM}, when it is yours to close"


class OperatorClaimRefusedError(Exception):
    """fr observed the transcript and the operator claim does not hold, or the claim
    binds and fr cannot read the session, or the session store is moved."""


def verify_operator_claim(
    slug: str,
    entries: Iterable[JournalEntry],
    claim: JournalEntry,
    env: Mapping[str, str] | None = None,
) -> str | None:
    """Check the `answered_by: operator` claim of `claim`, a resolution of the finding it
    names; `entries` are those of its journal, `slug`, so far, without it.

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
    entries, finding_id = list(entries), claim.resolves or claim.id
    since = next(
        (
            e.created
            for e in reversed(entries)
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
        instead=_way_forward(slug, entries, claim),
    )


def verify_operator_answer(
    subject: str,
    since: str | None,
    since_utc: str | None,
    env: Mapping[str, str] | None = None,
    *,
    binding: bool,
    instead: str = "",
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
    from fr.run.observed import why_unobservable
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
    why = why_unobservable(harness, env, "questions")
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
