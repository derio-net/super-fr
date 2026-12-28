"""The fix check: a held review survives the fix of its own finding (spec
2026-12-batch-review-convergence R1 to R13).

A round names findings a reviewer or checker of the review returned and covers the change
from the checked commit to the current commit. `open_round` writes it as a `fix-check`
transition of the review's ticket (its own writer: `fr.run.returns.transition` refuses every
drift, a round accepts product code and nothing else). The checker is found by its return.
What became of the round, and what that allows, is `fr.run.rounds`'s to say; `settle` asks it
at the resolve, and `open_round` before the next round, each closing the round in the one
write of its command. A refused command writes nothing.

Engine code: no `typer`, no `rich` but `rich.markup`, no `fr.commands`
(`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import datetime as _dt
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from fr.run import steps, tickets, units
from fr.run.check_block import FENCE, ONLY_ON_ITS_LINE, Round, printed
from fr.run.checkers import Returned, read_returned, rounds_of, views_of
from fr.run.model import Attempt, RunState, RunStateError, StepRecord, Ticket, Transition
from fr.run.rounds import Commands, classify, closed, review_of, taken_back
from fr.run.ticket_source import checkout

if TYPE_CHECKING:
    from fr.journal.model import JournalEntry
    from fr.run.evidence.target import EvidenceTarget
    from fr.workflow.model import WorkflowManifest

MAX_ROUNDS: Final = 3
"""Rounds a review may take before the operator is asked (R6): a constant, not a setting."""


def answers_of(ticket: Ticket) -> dict[str, str]:
    """Each finding's last answer over the answered rounds, `fixed` or `open`, as it holds for
    the checked code: a `fixed` whose fix was taken back says nothing about that code, so the
    answer before it holds, and with none the finding is open."""
    found: dict[str, str] = {}
    for _opened, answered in ticket.answered_rounds:
        for pair in answered.results.get("answers", "").split(","):
            fid, _, state = pair.partition("=")
            if fid and state == "fixed" and "taken_back" in answered.results:
                found.setdefault(fid, "open")
            elif fid:
                found[fid] = state
    return found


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


# --- settling a round -------------------------------------------------------------


def journal_of(root: Path, state: RunState, target: EvidenceTarget) -> list[JournalEntry]:
    """The review's own journal; empty while nothing was written to it."""
    from fr.run.evidence.journals import review_journal_entries

    return review_journal_entries(root, state, target, missing_ok=True)[1]


def _changed(state: RunState, key: str, ticket: Ticket) -> RunStateError:
    """The refusal of code that is neither the checked commit's nor under a round: both ways
    on (R1, R2), or for what is no review of the change, abandon and reissue."""
    if review_of(key, ticket) is None:
        return RunStateError(f"{key}: issued product code changed; abandon and reissue")
    return RunStateError(f"{key}: issued product code changed {_ways_on(state, key, ticket)}")


def _ways_on(state: RunState, key: str, ticket: Ticket) -> str:
    ways = Commands(state.run, key, ticket)
    return (
        f"since the checked commit {ticket.checked_head[:12]}. A fix of a finding this review "
        f"returned: commit it and open a fix check (`{ways.check()}`), or undo it. Any other "
        f"change: abandon and reissue the review (`{ways.abandon}`, then `{ways.advance}`)"
    )


def settle(
    root: Path, state: RunState, key: str, ticket: Ticket, tree: str, env: Mapping[str, str]
) -> Ticket:
    """The ticket a return is checked against: its pending round closed, and the code the
    checked commit's, or `RunStateError`. A round over this very code must be answered; one
    whose change was taken back is closed as its state's rule says; and code that moved past
    it is a change no round covers."""
    if ticket.pending_round is not None and review_of(key, ticket) is not None:
        attempt = units.open_attempt(state.steps[state.cursor], key)
        assert attempt is not None
        standing = classify(root, state, key, attempt, env)
        back = taken_back(root, ticket, tree, checkout(root).head)
        here = ticket.pending_round.results["tree"] == tree
        if not back and (standing.state != "answered" if here else not standing.rule.replaced):
            raise standing.refusal(Commands(state.run, key, ticket), here=here)
        ticket = closed(ticket, standing, back=back)
    if ticket.product_changed(tree):
        raise _changed(state, key, ticket)
    return ticket


def blocker(state: RunState, key: str, ticket: Ticket, tree: str) -> tuple[str, bool] | None:
    """What holds up the review `ticket` over the code `tree`, for the unit that `advance`,
    `status` and `pickup` show, and whether it only waits for its fix check: read from the
    cursor alone. None when nothing does."""
    review = review_of(key, ticket) is not None
    pending = ticket.pending_round if review else None
    if pending is not None and pending.results["tree"] == tree:
        round_ = Round.of(pending)
        return (
            f"{key}: the review waits for its fix check: round {round_.number} "
            f"({round_.commits()}), findings {', '.join(round_.findings)}, ticket {ticket.id}, "
            f"revision {ticket.revision}"
        ), True
    if not ticket.product_changed(tree):
        return None
    what = "changed product code"
    return (f"{what} {_ways_on(state, key, ticket)}" if review else what), False


def standing_lines(root: Path, state: RunState, env: Mapping[str, str]) -> list[str]:
    """What `fr run status` and `fr run advance` say of the held review while its code moved:
    `blocker`, and what fr reads of its pending round when that decides what leads on. Empty
    when nothing is held up, or in a checkout of another branch."""
    from fr.git import GitUnavailableError
    from fr.run import liveness
    from fr.run.code_tree import code_tree

    for owner, key, attempt in liveness.open_attempts(state):
        ticket = attempt.ticket
        if owner != state.cursor or ticket is None or review_of(key, ticket) is None:
            continue
        ways = Commands(state.run, key, ticket)
        try:
            source = checkout(root)
            if source.branch != state.branch:
                return []
            tree = code_tree(root, source.head)
            held = blocker(state, key, ticket, tree)
            if held is None:
                return []
            if ticket.pending_round is None:
                return [held[0]]
            standing = classify(root, state, key, attempt, env)
            if held[1]:
                return [held[0], *standing.lines(ways)]
            if standing.rule.replaced or taken_back(root, ticket, tree, source.head):
                return [held[0]]
            return [str(standing.refusal(ways, here=False))]
        except (GitUnavailableError, RunStateError) as e:
            return [f"{key}: fr cannot tell where its fix check stands: {e}"]
    return []


def witness(ticket: Ticket) -> str | None:
    """The derived `fix_checks` witness: `<round>:<checker>:<from>..<to>`, `;`-separated,
    with `:taken-back` after one whose change was undone."""
    if not ticket.answered_rounds:
        return None
    return ";".join(
        f"{a.results['round']}:{a.results['checker']}:{Round.of(o).commits()}"
        + (":taken-back" if "taken_back" in a.results else "")
        for o, a in ticket.answered_rounds
    )


def unchecked_fixes(
    key: str, entries: list[JournalEntry], state: RunState, target: EvidenceTarget
) -> str | None:
    """Why a finding recorded fixed is not (R3, R5): in a review that went through a fix
    check that counted, only a checker's last answer `fixed` says so, never the record. A
    review without one is judged as before."""
    from fr.journal.model import effective_finding_states
    from fr.run.evidence.review import send_back
    from fr.run.review_lineage import lineage, standing_blocks
    from fr.run.review_return import owned_id_grammars

    attempt = units.last_attempt(state, key)
    ticket = attempt.ticket if attempt is not None else None
    if attempt is None or ticket is None or not _went_through(ticket):
        return None
    states = effective_finding_states(entries)
    answers = answers_of(ticket)

    def then(way: str) -> str:
        """`way`, after what a findings block fr cannot parse needs first (R3): nothing else
        helps once it can no longer be corrected."""
        blocks = standing_blocks(returned_findings(state, key, attempt, target), target)
        if not blocks:
            return way
        first = f"First: {'; '.join(send_back(state, b) for b in blocks)}."
        return first if any(b.final for b in blocks) else f"{first} Then: {way}"

    left_open = sorted(f for f, a in answers.items() if a == "open" and states.get(f) == "fixed")
    if left_open:
        return (
            f"{key}: refused — {', '.join(left_open)} recorded fixed, but the fix check's last "
            "answer says open, or its fix was taken back since. "
        ) + then(
            "Fix it and open a fix check for it (where fr prints the same round again, its fix "
            "changed no code: send the checker back to look once more), or record it open."
        )
    grammars = owned_id_grammars(target)
    # An earlier finding that is fixed is answered by its reviewer, not by a check (R16).
    unread = sorted(
        e.id
        for e in lineage(state, state.cursor, key, target, entries).made
        if e.kind == "finding"
        and e.resolves is None
        and states.get(e.id) == "fixed"
        and e.id not in answers
        and any(g.match(e.id) for g in grammars)
    )
    if unread:
        return (
            f"{key}: refused — {', '.join(unread)} recorded fixed, but no fix check of this "
            "review says so. "
        ) + then(
            "Name it in the next one (`fr run fix-check ... --fixes`; when no code changed since "
            "the checked commit, that round reads the whole checked change again), or record it "
            "open."
        )
    return None


def _went_through(ticket: Ticket) -> bool:
    """The review went through a fix check that counted, so only a checker says `fixed`."""
    return bool(ticket.answered_rounds or ticket.unread_trees)


def refuse_unchecked(
    key: str, entries: list[JournalEntry], state: RunState, target: EvidenceTarget
) -> None:
    """`unchecked_fixes` as the refusal of the findings witness."""
    from rich.markup import escape

    from fr.run.evidence import refusal
    from fr.run.verdict import RunRefusal

    if why := unchecked_fixes(key, entries, state, target):
        raise RunRefusal(refusal(f"[red]{escape(why)}[/red]"))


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
    named: str,
    env: Mapping[str, str] | None = None,
) -> Opened:
    """`fr run fix-check`: open a round over the change since the checked commit for the
    findings `named` (comma-separated, one said twice or in another order the same), print the
    pending round again, or replace a pending round the code moved past. Every refusal is
    a `RunStateError`, or a `RunRefusal` where the lens set cannot be told, before anything
    is written."""
    from fr.run import returns, review_limit
    from fr.run.code_tree import code_tree, dirty_code_paths, has_commit

    fixes = list(dict.fromkeys(f.strip() for f in named.split(",") if f.strip()))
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
    target = review_of(key, ticket)
    if target is None:
        raise RunStateError(
            f"{key}: a fix check is for the phase, lens and debug reviews; {step_id} is none"
        )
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
    from fr.run.review_lineage import lineage, reused_ids

    entries = journal_of(root, state, target)
    line = lineage(state, owner.id, key, target, entries, env)
    returned = returned_findings(state, key, held, target, env, line.held())
    if returned is None:
        raise RunStateError(
            f"{key}: fr cannot read what this review's reviewers returned here, so no fix "
            "check is accepted: changed code needs a whole new review (abandon and reissue)."
        )
    unknown = [f for f in fixes if f not in returned.findings]
    if unknown:
        lost = f" What {', '.join(returned.unread)} returned cannot be read."
        earlier = ", ".join(e.id for e in line.findings if e.id in unknown)
        raise RunStateError(
            f"{key}: {', '.join(unknown)} returned by no reviewer or checker of this review; "
            f"a fix check names their findings ({', '.join(sorted(returned.findings)) or 'none'})."
            + (lost if returned.unread else "")
            + (
                f" {earlier}: found before this review was issued again, so its reviewer answers "
                "it, fixed in a prior-findings line or still there under a new id, which a fix "
                "check may then name."
                if earlier
                else ""
            )
        )
    if twice := reused_ids(line, returned, entries, fixes):
        raise RunStateError(f"{key}: " + "; ".join(twice))
    replaced = ""
    if (pending := ticket.pending_round) is not None:
        prior = Round.of(pending)
        back = taken_back(root, ticket, tree, head)
        # fr's own bookkeeping commits move HEAD and no code: the code tree is the round's.
        if (
            prior.tree == tree
            and set(_wanted(key, ticket, tree, head, fixes)[2]) == set(prior.findings)
            and has_commit(root, prior.end)
        ):
            session = _session(env)
            if session is None or session in ticket.round_sessions:
                return Opened(None, brief(root, state, key, ticket, prior, target, returned, env))
            # Printed in another session, whose checkers fr then reads too: the same round.
            again = {**pending.results, "session": session}
            return _written(root, state, key, held, ticket, again, target, returned, env)
        standing = classify(root, state, key, held, env)
        added = set(fixes) - set(prior.findings)
        more = (
            prior.tree == tree
            and set(prior.findings) <= set(fixes)
            and bool(added)
            and added <= set(standing.unnamed)
        )
        if not (back or more or standing.rule.replaced):
            here = prior.tree == tree
            raise standing.refusal(Commands(state.run, key, ticket), here=here)
        ticket = closed(ticket, standing, back=back)
        if more and standing.raised:
            # A void round leaves no answer in the cursor: what its checker raised is kept
            # with the round that replaces it, so a transcript lost later loses no finding.
            replaced = ",".join(f"{fid}:{scope}" for fid, scope in standing.raised)
    start, end, findings = _wanted(key, ticket, tree, head, fixes)
    if first := uncorrected(state, returned, {*line.ids, *(e.id for e in entries)}, start, end):
        raise RunStateError(
            f"{key}: no further round over {start[:12]}..{end[:12]} while this stands, for fr "
            "would take what its agent says next for an answer to that round: " + "; ".join(first)
        )
    if not has_commit(root, start):
        raise RunStateError(
            f"{key}: this repository no longer holds the checked commit {start[:12]}, so there is "
            "nothing to compare the fix with. Abandon and reissue the review."
        )
    if target.feature:
        _lens_texts(root, state, key, findings)  # refused before the operator is asked
    settled = tickets.replace(state, key, held.model_copy(update={"ticket": ticket}))
    moved = tree != ticket.checked_tree
    allowed = review_limit.allow(root, settled, owner.id, key, env, moved=moved)
    round_ = Round(
        number=rounds_used(settled, owner.id, key) + 1,
        start=start,
        end=end,
        tree=tree,
        findings=findings,
        opened=_dt.datetime.now(_dt.UTC).isoformat(),
        session=_session(env) or "",
    )
    results = {**round_.results(), **allowed, **({"replaced": replaced} if replaced else {})}
    return _written(root, state, key, held, ticket, results, target, returned, env)


def uncorrected(
    state: RunState, returned: Returned, taken: set[str], start: str, end: str
) -> list[str]:
    """What an agent that checked `start..end` returned and has to return again, before another
    round over these commits opens: a findings block fr cannot parse, or an id used twice."""
    from fr.run.evidence.review import send_back

    twice = {
        clash.first.id
        for clash in returned.clashes
        if (r := clash.second.check) is not None and (r.start, r.end) == (start, end)
    }
    blocks = [send_back(state, b) for b in returned.broken if b.about(start, end)]
    return [*blocks, *(returned.clash_lines(taken, twice) if twice else ())]


def _wanted(
    key: str, ticket: Ticket, tree: str, head: str, fixes: list[str]
) -> tuple[str, str, tuple[str, ...]]:
    """`(from, to, findings)` of the round `fixes` asks for. Over changed code: the change since
    the checked commit. Over the checked code itself, once the review went through a fix check:
    the whole checked change once more, for findings no check answered `fixed` as that code
    stands (also one whose code fix was taken back). That code may hold the fix, or the fix is
    no code; the checker decides. It names the earlier ones too, so that every changed path
    still has its finding."""
    if tree != ticket.checked_tree:
        return ticket.checked_head, head, tuple(fixes)
    standing = [Round.of(opened) for opened, _answered in ticket.standing_rounds]
    answers = answers_of(ticket)
    asked = [f for f in fixes if answers.get(f) != "fixed"] if _went_through(ticket) else []
    if not asked:
        raise RunStateError(
            f"{key}: no code changed since the checked commit {ticket.checked_head[:12]}: "
            "there is nothing to check"
        )
    findings = dict.fromkeys([*(f for r in standing for f in r.findings), *asked])
    return ticket.product_head, ticket.checked_head, tuple(findings)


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
    env: Mapping[str, str] | None = None,
    earlier: Mapping[str, str] | None = None,
) -> Returned | None:
    """What the reviewers and checkers of `attempt` returned, over every session of the review
    (`fr.run.checkers.views_of`), read against the `earlier` findings (`Lineage.held`); None
    when none of them can be read."""
    from fr.run.telemetry import parse_timestamp

    since = parse_timestamp(attempt.dispatched)
    views = views_of(attempt, env)
    return read_returned(views, state, key, since, rounds_of(attempt), target, earlier)


# --- the brief ----------------------------------------------------------------------


def next_ids(
    root: Path,
    state: RunState,
    key: str,
    target: EvidenceTarget,
    returned: Returned,
    findings: tuple[str, ...],
    env: Mapping[str, str],
) -> list[str]:
    """The next free id of each series the checker may raise a finding in (R14): after the
    highest one in the journal and in everything the unit's agents returned, in this attempt
    and in abandoned ones (`fr.run.review_lineage`)."""
    from fr.run import review_lineage

    used = {*returned.ids, *review_lineage.taken(root, state, state.cursor, key, target, env)}
    lenses = sorted({f.rsplit("-r", 1)[0][2:] for f in findings if f.startswith("l-")})
    free = review_lineage.next_free(target, used, lenses)
    if target.feature:
        return [free[f"l-{lens}-r"] for lens in lenses]
    return [free[f"p{target.phase}-r" if target.phase is not None else "d-r"]]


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
    from fr.run.code_tree import changed_between
    from fr.run.evidence.review import who_counts

    try:
        harness = detect_harness(env)
    except HarnessError:
        harness = None
    entries = journal_of(root, state, target)
    titles = {e.id: e.title for e in entries if e.kind == "finding"}
    new_ids = next_ids(root, state, key, target, returned, round_.findings, env)
    lens_text = _lens_texts(root, state, key, round_.findings) if target.feature else []
    changed, _own = changed_between(root, round_.start, round_.end)
    prompt = [
        f"You check one fix of a held review, not the whole change. Read only the change "
        f"from {round_.start} to {round_.end} (`git diff {round_.start} {round_.end}`), "
        "and say for each finding below whether it is fixed or still open.",
        "Findings:",
        *(f"- {fid}: {titles.get(fid) or _said(returned, fid)}" for fid in round_.findings),
        "Changed files:",
        *([f"- {printed(path)}" for path in changed] or ["none"]),
        *lens_text,
        "`git diff` may show files of fr's own beside these (its runs, journals, acceptance "
        "rows): they belong to no line. A fix that changes none of the files listed is not in "
        "the diff: look for it as it is now, in the checkout or where `fr settings paths` says "
        "fr keeps it, and give `none` as its files.",
        f"End your return with a fenced {FENCE} block: both commits, one line per finding "
        "`<id> | fixed|open | <the changed files that belong to it, or none>`, and "
        "`unrelated: none` — or the changed files that belong to no finding. Every changed "
        "file listed above belongs to a line or to `unrelated`, written as it is listed, "
        f"separated by commas, with nothing after it. {ONLY_ON_ITS_LINE} Then a fenced "
        "review-findings "
        f"block for anything new, ids from {', '.join(new_ids)} on, never one named above "
        "(`none` when you raised nothing):",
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


def _said(returned: Returned, fid: str) -> str:
    found = returned.findings.get(fid)
    return found.summary if found is not None else ""


def _lens_texts(root: Path, state: RunState, key: str, findings: tuple[str, ...]) -> list[str]:
    """The text of each lens whose findings the round names (R9), also of one that the fix
    took out of the feature's set. A refusal when one of them cannot be read."""
    from fr.run.evidence.lenses import lens_set_or_refuse

    lenses = lens_set_or_refuse(key, root, state)
    lines: list[str] = []
    for lens in sorted({f.rsplit("-r", 1)[0][2:] for f in findings if f.startswith("l-")}):
        found = lenses.effective.get(lens)
        if found is None:
            raise RunStateError(
                f"{key}: this repo has no text of lens {lens} any more, and the checker is given "
                "it: define the lens again in .fr/lenses.yaml and commit that, or abandon and "
                "reissue the review"
            )
        lines.append(f"Lens {lens}: {found.title}")
        lines.extend(f"  {line}" for line in found.brief.strip().splitlines())
    return lines
