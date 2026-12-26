"""The fix check: a held review survives the fix of its own finding (spec
2026-12-batch-review-convergence R1 to R13).

A round names findings a reviewer or checker of the review returned and covers the change
from the checked commit to the current commit. `open_round` writes it as a `fix-check`
transition of the review's ticket (its own writer: `fr.run.returns.transition` refuses every
drift, a round accepts product code and nothing else). The checker is found by its return:
the agent whose answer since the round opened ends with a ```fix-check block naming the
round's commits; `settle` reads it, checks it against the changed code paths and appends the
`fix-checked` transition in the one write of the command that needed it (`fr run fix-check`
for the next round, `fr run resolve` for the review). A refused command writes neither. The
checker's block is read in `fr.run.check_block`, the sessions in `fr.run.checkers`.

Engine code: no `typer`, no `rich` but `rich.markup`, no `fr.commands`
(`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import datetime as _dt
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from fr.git import GitUnavailableError
from fr.run import steps, tickets, units
from fr.run.check_block import FENCE, Round, return_problems
from fr.run.checkers import Returned, read_returned, read_round
from fr.run.model import Attempt, RunState, RunStateError, StepRecord, Ticket, Transition
from fr.run.ticket_source import checkout

if TYPE_CHECKING:
    from fr.journal.model import JournalEntry
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.observed import ObservedSession
    from fr.workflow.model import WorkflowManifest

MAX_ROUNDS: Final = 3
"""Rounds a review may take before the operator is asked (R6): a constant, not a setting."""


def is_review(ticket: Ticket) -> bool:
    """A ticket of a review (the phase, lens, spec or debug review): it names a reviewer."""
    return ticket.terms.get("step") != "deliver" and (
        ticket.station == "reviewer" or "reviewer" in ticket.terms.get("evidence", [])
    )


def answers_of(ticket: Ticket) -> dict[str, str]:
    """Each finding's LAST answer over the answered rounds: `fixed` or `open`."""
    found: dict[str, str] = {}
    for _opened, answered in ticket.answered_rounds:
        for pair in answered.results.get("answers", "").split(","):
            fid, _, state = pair.partition("=")
            if fid:
                found[fid] = state
    return found


class ReviewVoidedError(RunStateError):
    """A checked change holds more than the named findings (R4): no further round mends it."""


class UnansweredRoundError(RunStateError):
    """No valid answer to a round: a round over newer code replaces it and it counts for
    nothing."""


class UnreadableRoundError(RunStateError):
    """Whether a round was answered cannot be read, or its commits are gone: it counts."""


class UnparsedAnswerError(RunStateError):
    """A checker's newest answer holds a block fr cannot parse: it says what is wrong with it,
    and no older or other answer stands in for it."""


def attempts_since_done(state: RunState, owner: str, key: str) -> list[Attempt]:
    """The unit's attempts since its last completed one that fr issued a ticket for. A debug
    restart (`fr run reshape --reopen-debug`) moves them to `reshape_history` and starts the
    step anew; any other reshape keeps them in the step and copies them there, so each is
    taken once, as it was recorded last."""
    found: dict[str, Attempt] = {}
    for records in (*(h.steps for h in state.reshape_history or ()), state.steps):
        if (record := records.get(owner)) is not None:
            for a in units.attempts(record, key):
                found[a.ticket.id if a.ticket else a.dispatched] = a
    held = list(found.values())
    last_done = max((i for i, a in enumerate(held) if a.outcome == "done"), default=-1)
    return [a for a in held[last_done + 1 :] if a.ticket is not None]


def rounds_used(state: RunState, owner: str, key: str) -> int:
    """The rounds the unit took since its last completed attempt (R6): every answered fix
    check, every one whose answer could no longer be read, and every abandoned (or failed)
    attempt whose successor was issued over code none of those rounds covered. A reviewer
    lost over unchanged code costs nothing."""
    issued = attempts_since_done(state, owner, key)
    used = sum(
        len(a.ticket.answered_rounds) + len(a.ticket.unread_trees) for a in issued if a.ticket
    )
    for before, after in zip(issued, issued[1:], strict=False):
        assert before.ticket is not None and after.ticket is not None
        if before.outcome in ("abandoned", "failed") and not counted(
            before.ticket, after.ticket.code_tree
        ):
            used += 1
    return used


def counted(ticket: Ticket, tree: str) -> bool:
    """Whether a review issued over `tree` after `ticket` is no round of its own: that code was
    checked, or its round was already counted."""
    return tree in (ticket.checked_tree, *ticket.unread_trees)


def with_ticket(state: RunState, owner: str, key: str, ticket: Ticket) -> RunState:
    """`state` with the closed attempt `ticket` belongs to holding it, in the unit's own step
    or in the step a restart moved to `reshape_history`."""

    def replaced(records: dict[str, StepRecord]) -> dict[str, StepRecord]:
        record = records.get(owner)
        for i, a in enumerate(units.attempts(record, key) if record is not None else ()):
            if a.ticket is not None and a.ticket.id == ticket.id:
                assert record is not None
                held = a.model_copy(update={"ticket": ticket})
                return {**records, owner: units.with_attempt_replaced(record, key, i, held)}
        return records

    history = state.reshape_history and tuple(
        h.model_copy(update={"steps": replaced(h.steps)}) for h in state.reshape_history
    )
    return state.model_copy(update={"steps": replaced(state.steps), "reshape_history": history})


def dropped(root: Path, ticket: Ticket, tree: str, head: str) -> bool:
    """Whether the pending round of `ticket` covers a change that was taken back: the code is
    the checked commit's again, or was at a commit since the round. The round then counts for
    nothing and holds nothing up, voided or not."""
    from fr.run.code_tree import code_tree, commits_after

    pending = ticket.pending_round
    if pending is None or pending.results["tree"] == ticket.checked_tree:
        return False  # none, or a round over code that was checked before (`_wanted`)
    if tree == ticket.checked_tree:
        return True
    try:
        since = commits_after(root, pending.results["to"], head)
        return any(code_tree(root, commit) == ticket.checked_tree for commit in since)
    except GitUnavailableError:
        return False


def as_unread(ticket: Ticket) -> Ticket:
    """`ticket` with its pending round closed and counted, its answer unread."""
    pending = ticket.pending_round
    assert pending is not None
    closed = Transition(
        event="fix-unread",
        predecessor=ticket.revision,
        results={"round": pending.results["round"], "tree": pending.results["tree"]},
    )
    return ticket.model_copy(update={"transitions": (*ticket.transitions, closed)})


# --- settling a round -------------------------------------------------------------


def _view(session: str, env: Mapping[str, str]) -> ObservedSession | None:
    from fr.run.observed import observed_session

    return observed_session(env, session or None) if session else None


def journal_of(root: Path, state: RunState, target: EvidenceTarget) -> list[JournalEntry]:
    """The review's own journal; empty while nothing was written to it."""
    from fr.run.evidence.journals import review_journal_entries

    return review_journal_entries(root, state, target, missing_ok=True)[1]


def target_of(root: Path, state: RunState, key: str) -> EvidenceTarget:
    from fr.run.evidence.target import evidence_target

    shape = steps.resolve_manifest_for_state(root, state)
    owner = steps.step_by_id(shape, state.cursor)
    step = owner
    phase: int | None = None
    if owner.iterates:
        item, step = steps.phase_member(owner, key)
        phase = steps.item_phase(item) if item else None
    target = evidence_target(step, phase)
    if target is None:
        raise RunStateError(f"{key}: no review journal to check a fix against")
    return target


def settled_round(
    root: Path,
    state: RunState,
    key: str,
    attempt: Attempt,
    ticket: Ticket,
    env: Mapping[str, str],
) -> Ticket:
    """`ticket` with its pending round answered (a `fix-checked` transition, unsealed), or
    `RunStateError` saying why the round has no valid answer. A ticket with no pending
    round comes back unchanged."""
    from fr.run.code_tree import changed_code_paths, has_commit, merges_between

    pending = ticket.pending_round
    if pending is None:
        return ticket
    round_ = Round.of(pending)
    target = target_of(root, state, key)
    views = {session: _view(session, env) for session in ticket.round_sessions}
    read = read_round(views, state, key, attempt, round_, target)
    head = f"{key}: refused — fix check round {round_.number} ({round_.commits()})"
    refused = [f"- {why}" for why in read.refused]
    again = (
        "Have the same round checked again from a session fr can read (`fr run fix-check` with "
        "the same --fixes prints it)."
    )
    try:
        changed = changed_code_paths(root, round_.start, round_.end)
        merges = merges_between(root, round_.start, round_.end)
    except GitUnavailableError as e:
        if has_commit(root, round_.start) and has_commit(root, round_.end):
            raise RunStateError(f"{head} cannot be read: git gave no answer ({e})") from e
        raise UnreadableRoundError(
            f"{head} cannot be read: this repository no longer holds its commits (the branch was "
            "rewritten and git pruned them). Abandon and reissue the review."
        ) from e
    judged = [(c, *return_problems(c.block, round_, changed, merges)) for c in read.claims]
    for claim, void, malformed in judged:
        if void:
            raise ReviewVoidedError(
                "\n".join(
                    [
                        f"{head}: the change holds more than the named findings, which voids the "
                        "review (abandon and reissue it: `fr run claim ... --abandoned`, then "
                        "`fr run advance`; or take the whole change back):",
                        *(f"- {why}" for why in void + malformed),
                        f"Only when {claim.agent} forgot to give a file to its finding: send it "
                        "back to the round, and fr takes its last answer.",
                    ]
                )
            )
    if read.broken:
        raise UnparsedAnswerError(
            "\n".join(
                [
                    f"{head}: fr cannot parse the {FENCE} block of the newest answer:",
                    *(f"- {why}" for why in read.broken),
                    "Send that agent back to the round for a whole answer: fr takes its last "
                    "one, and no other answer in place of it. Or abandon and reissue the review.",
                ]
            )
        )
    if not judged and read.unread:
        raise UnreadableRoundError(
            "\n".join([f"{head} cannot be read: {', '.join(read.unread)}. {again}", *refused])
        )
    if not judged:
        lines = [f"{head} has no answer yet: no checker returned a {FENCE} block naming it."]
        raise UnansweredRoundError("\n".join([*lines, *refused]))
    if len({c.block.said(changed) for c in read.claims}) > 1:
        raise UnansweredRoundError(
            f"{head}: two checkers differ ({', '.join(c.agent for c in read.claims)}). fr "
            "takes each one's last answer: send the one that is wrong back to the round until "
            "both say the same, or abandon and reissue the review."
        )
    claim, _void, malformed = judged[0]
    if malformed:
        raise UnansweredRoundError(
            "\n".join(
                [
                    f"{head}: {claim.agent}'s {FENCE} block does not answer the round:",
                    *(f"- {why}" for why in malformed),
                    "Have the round checked again (`fr run fix-check` with the same --fixes "
                    "prints its brief).",
                ]
            )
        )
    answered = Transition(
        event="fix-checked",
        predecessor=ticket.revision,
        results={
            "round": str(round_.number),
            "checker": claim.agent,
            "answers": claim.block.answers(),
        },
    )
    return ticket.model_copy(update={"transitions": (*ticket.transitions, answered)})


def require_checked(key: str, ticket: Ticket, tree: str) -> None:
    """`RunStateError` while the code is not the checked commit's: both ways on (R1, R2)."""
    if not ticket.product_changed(tree):
        return
    if not is_review(ticket):
        raise RunStateError(f"{key}: issued product code changed; abandon and reissue")
    raise RunStateError(
        f"{key}: issued product code changed since the checked commit "
        f"{ticket.checked_head[:12]}. A fix of a finding this review returned: commit it and "
        "open a fix check "
        "(`fr run fix-check <run> --step <step> [--item <unit>] --ticket <t> --revision <r> "
        "--fixes <ids>`), or undo it. Any other change: abandon and reissue the review."
    )


def settle(
    root: Path, state: RunState, key: str, ticket: Ticket, tree: str, env: Mapping[str, str]
) -> Ticket:
    """The ticket a return is checked against: its pending round settled, and the code the
    checked commit's — or `RunStateError`. A ticket that is no review, or no fix check ever
    touched, keeps today's refusal of any product change. Code that is back at the checked
    commit's is no change, so a round over what was taken back is dropped (`dropped`)."""
    if (
        not is_review(ticket)
        or ticket.pending_round is None
        or dropped(root, ticket, tree, checkout(root).head)
    ):
        require_checked(key, ticket, tree)
        return ticket
    attempt = units.open_attempt(state.steps[state.cursor], key)
    assert attempt is not None
    settled = settled_round(root, state, key, attempt, ticket, env)
    require_checked(key, settled, tree)
    return settled


def witness(ticket: Ticket) -> str | None:
    """The derived `fix_checks` witness: `<round>:<checker>:<from>..<to>`, `;`-separated."""
    if not ticket.answered_rounds:
        return None
    return ";".join(
        f"{a.results['round']}:{a.results['checker']}:{Round.of(o).commits()}"
        for o, a in ticket.answered_rounds
    )


def unchecked_fixes(
    key: str, entries: list[JournalEntry], state: RunState, target: EvidenceTarget
) -> str | None:
    """Why a finding recorded fixed is not (R3, R5): in a review that went through a fix
    check, only a checker's last answer `fixed` says so, never the record. A review without
    one is judged as before."""
    from fr.journal.model import effective_finding_states
    from fr.run.evidence.review import created_since
    from fr.run.review_return import owned_id_grammars

    attempt = units.last_attempt(state, key)
    if attempt is None or attempt.ticket is None or not attempt.ticket.answered_rounds:
        return None
    states = effective_finding_states(entries)
    answers = answers_of(attempt.ticket)
    left_open = sorted(f for f, a in answers.items() if a == "open" and states.get(f) == "fixed")
    if left_open:
        return (
            f"{key}: refused — {', '.join(left_open)} recorded fixed, but the fix check's last "
            "answer says open. Fix it and open a fix check for it, or record it as the checker "
            "said."
        )
    grammars = owned_id_grammars(target)
    unread = sorted(
        e.id
        for e in created_since(entries, attempt.dispatched)
        if e.kind == "finding"
        and e.resolves is None
        and states.get(e.id) == "fixed"
        and e.id not in answers
        and any(g.match(e.id) for g in grammars)
    )
    if unread:
        return (
            f"{key}: refused — {', '.join(unread)} recorded fixed, but no fix check of this "
            "review named it. Name it in the next one (`fr run fix-check ... --fixes`; when its "
            "fix is already in the checked code, that round reads the whole checked change "
            "again), or record it open."
        )
    return None


def refuse_unchecked(
    key: str, entries: list[JournalEntry], state: RunState, target: EvidenceTarget
) -> None:
    """`unchecked_fixes` as the refusal of the findings witness."""
    from fr.run.evidence import refusal
    from fr.run.verdict import RunRefusal

    if why := unchecked_fixes(key, entries, state, target):
        raise RunRefusal(refusal(f"[red]{why}[/red]"))


# --- opening a round ----------------------------------------------------------------


@dataclass(frozen=True)
class Opened:
    """What `open_round` decided: the state to save (None: nothing to write) and the brief."""

    state: RunState | None
    lines: tuple[str, ...]


def open_round(
    root: Path,
    state: RunState,
    shape: WorkflowManifest,
    step_id: str,
    item: str | None,
    token: str | None,
    revision: str | None,
    fixes: list[str],
    env: Mapping[str, str] | None = None,
) -> Opened:
    """`fr run fix-check`: open a round over the change since the checked commit, print the
    pending round again, or replace a pending round the code moved past. Every refusal is
    a `RunStateError`, before anything is written."""
    from fr.run import returns, review_limit
    from fr.run.code_tree import code_tree, dirty_code_paths, has_commit

    env = os.environ if env is None else env
    step, group = steps.find_step(shape, step_id)
    owner = group or step
    key = steps.unit_key(root, state, step, group, item)
    held = units.open_attempt(state.steps[owner.id], key)
    if held is not None and held.ticket is None:
        raise RunStateError(
            f"{key}: this review was dispatched before tickets existed, so it is bound to no "
            "commit and there is nothing to check. Abandon and reissue it."
        )
    ticket = returns.current(root, state, owner.id, key, token)
    if ticket is None or held is None:
        raise RunStateError(f"{key}: no review is held: there is nothing to check")
    returns.require_revision(state, ticket, token, revision)
    if not is_review(ticket):
        raise RunStateError(f"{key}: a fix check is for a review; {step_id} is none")
    decision = tickets.decide(checkout(root), state, shape)
    if decision.key != key:
        raise RunStateError(f"{key}: not the unit fr issues now ({decision.key})")
    drift = decision.inputs.drift(ticket)
    if drift.problems:
        raise RunStateError(f"{key}: inputs cannot be read ({', '.join(drift.problems)})")
    if drift.source or drift.inputs:
        raise RunStateError(f"{key}: an input moved since the review was issued ({drift.reason()})")
    dirty = dirty_code_paths(root)
    if dirty:
        raise RunStateError(
            f"{key}: uncommitted code ({', '.join(dirty[:5])}); commit the fix first"
        )
    head = checkout(root).head
    tree = code_tree(root, head)
    if not fixes:
        raise RunStateError(f"{key}: name the findings the fix is for (--fixes <ids>)")
    target = target_of(root, state, key)
    returned = returned_findings(state, key, held, target, env)
    if returned is None:
        raise RunStateError(
            f"{key}: fr cannot read what this review's reviewers returned here, so no fix "
            "check is accepted: changed code needs a whole new review (abandon and reissue)."
        )
    unknown = [f for f in fixes if f not in returned.findings]
    if unknown:
        lost = f" What {', '.join(returned.unread)} returned cannot be read."
        raise RunStateError(
            f"{key}: {', '.join(unknown)} returned by no reviewer or checker of this review; "
            f"a fix check names their findings ({', '.join(sorted(returned.findings)) or 'none'})."
            + (lost if returned.unread else "")
        )
    pending = ticket.pending_round
    if pending is not None and not dropped(root, ticket, tree, head):
        prior = Round.of(pending)
        # fr's own bookkeeping commits move HEAD and no code: the code tree is the round's.
        if (
            prior.tree == tree
            and _wanted(key, ticket, tree, head, fixes, returned)[2] == prior.findings
            and has_commit(root, prior.end)
        ):
            session = _session(env)
            if session is None or session in ticket.round_sessions:
                return Opened(None, brief(root, state, key, ticket, prior, target, returned, env))
            # Printed in another session, whose checkers fr then reads too: the same round.
            again = {**pending.results, "session": session}
            return _written(root, state, key, held, ticket, again, target, returned, env)
        try:
            ticket = settled_round(root, state, key, held, ticket, env)
        except UnansweredRoundError:
            pass  # the round is replaced, and it counts for nothing
        except UnreadableRoundError:
            ticket = as_unread(ticket)
    start, end, findings = _wanted(key, ticket, tree, head, fixes, returned)
    if not has_commit(root, start):
        raise RunStateError(
            f"{key}: this repository no longer holds the checked commit {start[:12]}, so there is "
            "nothing to compare the fix with. Abandon and reissue the review."
        )
    settled = tickets.replace(state, key, held.model_copy(update={"ticket": ticket}))
    allowed = review_limit.allow(root, settled, owner.id, key, env)
    round_ = Round(
        number=rounds_used(settled, owner.id, key) + 1,
        start=start,
        end=end,
        tree=tree,
        findings=findings,
        opened=_dt.datetime.now(_dt.UTC).isoformat(),
        session=_session(env) or "",
    )
    results = {**round_.results(), **allowed}
    return _written(root, state, key, held, ticket, results, target, returned, env)


def _wanted(
    key: str, ticket: Ticket, tree: str, head: str, fixes: list[str], returned: Returned
) -> tuple[str, str, tuple[str, ...]]:
    """`(from, to, findings)` of the round `fixes` asks for. Over changed code: the change since
    the checked commit. Over the checked code itself: the whole checked change once more, for
    findings no round named whose fix it may hold; it names the earlier ones too, so that every
    changed path still has its finding."""
    if tree != ticket.checked_tree:
        return ticket.checked_head, head, tuple(fixes)
    rounds = [Round.of(opened) for opened, _answered in ticket.answered_rounds]
    named = list(dict.fromkeys(f for r in rounds for f in r.findings))
    missed = [f for f in fixes if f not in named]
    # One returned after the last checked code was committed is about that very code.
    late = (
        [f for f in missed if f not in returned.at or returned.at[f] >= rounds[-1].opened_at]
        if rounds
        else missed
    )
    if not missed or late:
        raise RunStateError(
            f"{key}: no code changed since the checked commit {ticket.checked_head[:12]}: "
            "there is nothing to check"
            + (f" for {', '.join(late)}, which needs a fix first" if late and rounds else "")
        )
    return ticket.product_head, ticket.checked_head, (*named, *missed)


def _written(
    root: Path,
    state: RunState,
    key: str,
    held: Attempt,
    ticket: Ticket,
    results: dict[str, str],
    target: EvidenceTarget,
    returned: Returned,
    env: Mapping[str, str],
) -> Opened:
    """The round `results` describe, added to `ticket` and sealed, with its brief."""
    opened = Transition(event="fix-check", predecessor=ticket.revision, results=results)
    updated = ticket.model_copy(update={"transitions": (*ticket.transitions, opened)})
    written = tickets.sealed(state, key, held, updated)
    sealed = units.open_attempt(written.steps[state.cursor], key)
    assert sealed is not None and sealed.ticket is not None
    lines = brief(root, written, key, sealed.ticket, Round.of(opened), target, returned, env)
    return Opened(written, lines)


def _session(env: Mapping[str, str]) -> str | None:
    from fr.run.telemetry import current_session

    return current_session(env)


def returned_findings(
    state: RunState,
    key: str,
    attempt: Attempt,
    target: EvidenceTarget,
    env: Mapping[str, str],
) -> Returned | None:
    """What the reviewers and checkers of `attempt` returned (`fr.run.checkers.read_returned`),
    in this session, the one the review was issued in and those its rounds were printed in;
    None when none of them can be read."""
    rounds = attempt.ticket.transitions if attempt.ticket else ()
    sessions = dict.fromkeys(
        s
        for s in (_session(env), attempt.session, *(c.results.get("session") for c in rounds))
        if s
    )
    return read_returned([_view(s, env) for s in sessions], state, key, attempt, target)


# --- the brief ----------------------------------------------------------------------


def next_ids(
    target: EvidenceTarget,
    taken: list[str],
    findings: tuple[str, ...],
) -> list[str]:
    """The next free id of each grammar the checker may raise a finding in (R14): after the
    highest one in the journal and in everything this unit's agents returned."""
    from fr.run.review_return import id_grammar_for

    def after(prefix: str, rest: str = "[a-z]?-r") -> int:
        pattern = re.compile(rf"^{re.escape(prefix)}{rest}([1-9][0-9]*)$")
        return max((int(m.group(1)) for t in taken if (m := pattern.match(t))), default=0) + 1

    if target.feature:
        lenses = sorted({f.rsplit("-r", 1)[0] for f in findings if f.startswith("l-")})
        return [f"{lens}-r{after(lens, '-r')}" for lens in lenses]
    id_grammar_for(target)
    if target.phase is not None:
        return [f"p{target.phase}-r{after(f'p{target.phase}')}"]
    if target.scope == "debug":
        return [f"d-r{after('d', '-r')}"]
    return [f"s{after('s', '')}"]


def brief(
    root: Path,
    state: RunState,
    key: str,
    ticket: Ticket,
    round_: Round,
    target: EvidenceTarget,
    returned: Returned,
    env: Mapping[str, str],
) -> tuple[str, ...]:
    """What `fr run fix-check` prints: the round, who counts, and the checker's prompt."""
    from fr.harness.detect import detect_harness
    from fr.harness.model import HarnessError
    from fr.run.evidence.review import who_counts

    try:
        harness = detect_harness(env)
    except HarnessError:
        harness = None
    entries = journal_of(root, state, target)
    titles = {e.id: e.title for e in entries if e.kind == "finding"}
    taken = [e.id for e in entries] + list(returned.findings)
    new_ids = next_ids(target, taken, round_.findings)
    lens_text = _lens_texts(root, state, round_.findings) if target.feature else []
    prompt = [
        f"You check one fix of a held review, not the whole change. Read only the change "
        f"from {round_.start} to {round_.end} (`git diff {round_.start} {round_.end}`), "
        "and say for each finding below whether it is fixed or still open.",
        "Findings:",
        *(
            f"- {fid}: {titles.get(fid) or returned.findings.get(fid, ('', ''))[1]}"
            for fid in round_.findings
        ),
        *lens_text,
        f"End your return with a fenced {FENCE} block: both commits, one line per finding "
        "`<id> | fixed|open | <the changed files that belong to it>`, and `unrelated: none` "
        "— or the changed files that belong to no finding. Every changed path belongs to "
        "a line or to `unrelated`, written as git prints it. Then a fenced review-findings "
        f"block for anything new, ids from {', '.join(new_ids)} on (`none` when you raised "
        "nothing):",
        f"```{FENCE}",
        f"from: {round_.start}",
        f"to: {round_.end}",
        *(f"{fid} | fixed | <files>" for fid in round_.findings),
        "unrelated: none",
        "```",
    ]
    of = f"of {MAX_ROUNDS}" if round_.number <= MAX_ROUNDS else f"(beyond the {MAX_ROUNDS})"
    return (
        f"{key}: fix check round {round_.number} {of} — {round_.commits()}, "
        f"findings {', '.join(round_.findings)} (ticket {ticket.id}, revision {ticket.revision})",
        who_counts(harness, check=True),
        "Give the checker this text, word for word:",
        *(f"  {line}" for line in prompt),
        "Then resolve the review as before: fr reads the checker's return at the resolve.",
    )


def _lens_texts(root: Path, state: RunState, findings: tuple[str, ...]) -> list[str]:
    """The text of each lens whose findings the round names (R9)."""
    from fr.lenses.accumulate import lens_set
    from fr.lenses.model import LensError

    try:
        lenses = lens_set(root, state)
    except LensError:
        return []
    lines: list[str] = []
    for lens in sorted({f.rsplit("-r", 1)[0][2:] for f in findings if f.startswith("l-")}):
        found = lenses.definitions.get(lens)
        if found is not None:
            lines.append(f"Lens {lens}: {found.title}")
            lines.extend(f"  {line}" for line in found.brief.strip().splitlines())
    return lines
