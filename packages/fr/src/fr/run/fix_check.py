"""The fix check: a held review survives the fix of its own finding (spec
2026-12-batch-review-convergence R1 to R13).

A round names findings a reviewer or checker of the review returned and covers the change
from the checked commit to the current commit. `open_round` writes it as a `fix-check`
transition of the review's ticket (its own writer: `fr.run.returns.transition` refuses every
drift, a round accepts product code and nothing else). The checker is found by its return:
the agent whose answer since the round opened ends with a ```fix-check block naming the
round's commits; `settle` reads it, checks it against the changed code paths and appends the
`fix-checked` transition in the one write of the command that needed it (`fr run fix-check`
for the next round, `fr run resolve` for the review). A refused command writes neither.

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

from fr.run import steps, tickets, units
from fr.run.model import Attempt, RunState, RunStateError, Ticket, Transition
from fr.run.ticket_source import checkout

if TYPE_CHECKING:
    from fr.journal.model import JournalEntry
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.observed import AgentAnswer, ChildDispatch, ObservedSession
    from fr.workflow.model import WorkflowManifest

MAX_ROUNDS: Final = 3
"""Rounds a review may take before the operator is asked (R6): a constant, not a setting."""

FENCE: Final = "fix-check"
_EPOCH: Final = _dt.datetime(1970, 1, 1, tzinfo=_dt.UTC)
_COMMIT_PREFIX: Final = 7


# --- the round --------------------------------------------------------------------


@dataclass(frozen=True)
class Round:
    """One `fix-check` transition, read."""

    number: int
    start: str
    end: str
    tree: str
    findings: tuple[str, ...]
    opened: str
    session: str

    @classmethod
    def of(cls, change: Transition) -> Round:
        r = change.results
        return cls(
            number=int(r["round"]),
            start=r["from"],
            end=r["to"],
            tree=r["tree"],
            findings=tuple(f for f in r["findings"].split(",") if f),
            opened=r["opened"],
            session=r.get("session", ""),
        )

    def results(self) -> dict[str, str]:
        return {
            "round": str(self.number),
            "from": self.start,
            "to": self.end,
            "tree": self.tree,
            "findings": ",".join(self.findings),
            "opened": self.opened,
            "session": self.session,
        }

    @property
    def opened_at(self) -> _dt.datetime:
        from fr.run.telemetry import parse_timestamp

        at = parse_timestamp(self.opened)
        assert at is not None, self.opened
        return at

    def commits(self) -> str:
        return f"{self.start[:12]}..{self.end[:12]}"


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


def attempts_since_done(state: RunState, owner: str, key: str) -> list[Attempt]:
    """The unit's attempts since its last completed one that fr issued a ticket for."""
    record = state.steps.get(owner)
    if record is None:
        return []
    held = units.attempts(record, key)
    last_done = max((i for i, a in enumerate(held) if a.outcome == "done"), default=-1)
    return [a for a in held[last_done + 1 :] if a.ticket is not None]


def rounds_used(state: RunState, owner: str, key: str) -> int:
    """The rounds the unit took since its last completed attempt (R6): every answered fix
    check, and every abandoned (or failed) attempt whose successor was issued over code
    other than its checked tree. A reviewer lost over unchanged code costs nothing."""
    issued = attempts_since_done(state, owner, key)
    used = sum(len(a.ticket.answered_rounds) for a in issued if a.ticket)
    for before, after in zip(issued, issued[1:], strict=False):
        assert before.ticket is not None and after.ticket is not None
        if before.outcome in ("abandoned", "failed") and (
            after.ticket.code_tree != before.ticket.checked_tree
        ):
            used += 1
    return used


# --- the block --------------------------------------------------------------------


class FixCheckBlockError(ValueError):
    """A ```fix-check block fr cannot read."""


@dataclass(frozen=True)
class CheckBlock:
    start: str
    end: str
    lines: tuple[tuple[str, str, tuple[str, ...]], ...]
    """`(finding, fixed|open, files)` in the order given."""
    unrelated: tuple[str, ...]

    def names(self, commit_from: str, commit_to: str) -> bool:
        return _same_commit(self.start, commit_from) and _same_commit(self.end, commit_to)

    def answers(self) -> str:
        return ",".join(f"{fid}={state}" for fid, state, _files in self.lines)

    def said(self) -> tuple[frozenset[tuple[str, str, frozenset[str]]], frozenset[str]]:
        """What it says, whatever order it lists findings and files in."""
        lines = frozenset((fid, state, frozenset(files)) for fid, state, files in self.lines)
        return lines, frozenset(self.unrelated)


def _same_commit(given: str, full: str) -> bool:
    return len(given) >= _COMMIT_PREFIX and full.startswith(given)


def _files(text: str) -> tuple[str, ...]:
    return tuple(f.strip() for f in text.split(",") if f.strip())


def parse_fix_check(text: str) -> CheckBlock | None:
    """The LAST ```fix-check block of `text`, or None when it carries none. Raises
    `FixCheckBlockError` naming the first thing it cannot read."""
    from fr.run.review_return import last_block

    body = last_block(text, FENCE)
    if body is None:
        return None
    start = end = None
    unrelated: tuple[str, ...] | None = None
    lines: list[tuple[str, str, tuple[str, ...]]] = []
    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            continue
        head, sep, rest = line.partition(":")
        if sep and head.strip() in ("from", "to", "unrelated") and "|" not in head:
            value = rest.strip()
            if head.strip() == "from":
                start = value
            elif head.strip() == "to":
                end = value
            else:
                unrelated = () if value == "none" else _files(value)
            continue
        parts = [p.strip() for p in line.split("|", 2)]
        if len(parts) < 2 or parts[1] not in ("fixed", "open") or not parts[0]:
            raise FixCheckBlockError(
                f"{FENCE} block line {line!r} is not `<finding> | fixed|open | <files>`"
            )
        if any(parts[0] == seen for seen, _s, _f in lines):
            raise FixCheckBlockError(
                f"{FENCE} block lists {parts[0]!r} more than once — one line per finding"
            )
        lines.append((parts[0], parts[1], _files(parts[2]) if len(parts) == 3 else ()))
    if not start or not end:
        raise FixCheckBlockError(f"{FENCE} block names no `from:` and `to:` commit")
    if unrelated is None:
        raise FixCheckBlockError(f"{FENCE} block has no `unrelated:` line (`none`, or the files)")
    return CheckBlock(start, end, tuple(lines), unrelated)


def return_problems(
    block: CheckBlock, round_: Round, changed: list[str], merges: list[str]
) -> tuple[list[str], list[str]]:
    """`(void, malformed)`: what in a checker's block voids the review (R4: a change no
    finding names) and what makes it no answer to this round (a line missing or extra, a
    file that did not change)."""
    void: list[str] = []
    malformed: list[str] = []
    named = {fid for fid, _s, _f in block.lines}
    missing = [f for f in round_.findings if f not in named]
    if missing:
        malformed.append(f"no line for {', '.join(missing)}")
    extra = sorted(named - set(round_.findings))
    if extra:
        malformed.append(f"lines for {', '.join(extra)}, which the round did not name")
    given = {f for _fid, _s, files in block.lines for f in files}
    unchanged = sorted(given - set(changed))
    if unchanged:
        malformed.append(f"files that did not change in {round_.commits()}: {', '.join(unchanged)}")
    nobody = sorted(set(changed) - given)
    if nobody:
        void.append(f"changed paths given to no finding: {', '.join(nobody)}")
    if block.unrelated:
        void.append(f"the checker calls changes unrelated: {', '.join(block.unrelated)}")
    if merges:
        void.append(
            f"{round_.commits()} holds merge commit(s) {', '.join(m[:12] for m in merges)}: "
            "a merge brings in code no finding names"
        )
    return void, malformed


# --- who checked ------------------------------------------------------------------


@dataclass(frozen=True)
class Claim:
    agent: str
    answer: AgentAnswer
    block: CheckBlock


@dataclass(frozen=True)
class RoundRead:
    """What fr read for a pending round: the eligible checkers' claims, the refusals of the
    agents that answered and may not count, and why nothing could be read."""

    claims: tuple[Claim, ...]
    refused: tuple[str, ...]
    unreadable: str | None


def _grammar(target: EvidenceTarget) -> re.Pattern[str]:
    from fr.run.review_return import id_grammar_for

    if target.feature:
        from fr.lenses.review import LENS_FINDING_ID_RE

        return LENS_FINDING_ID_RE
    return id_grammar_for(target)[0]


def review_rows(text: str, grammar: re.Pattern[str]) -> list[tuple[str, str, str]] | None:
    from fr.run.review_return import ReviewFindingsBlockError, parse_review_findings

    try:
        return parse_review_findings(text, id_re=grammar, id_hint="this review's ids")
    except ReviewFindingsBlockError:
        return None


def check_block(text: str) -> CheckBlock | None:
    try:
        return parse_fix_check(text)
    except FixCheckBlockError:
        return None


def _first_finding(
    view: ObservedSession,
    children: list[ChildDispatch],
    since: _dt.datetime,
    grammar: re.Pattern[str],
) -> _dt.datetime | None:
    """When the first finding of this review was returned: whoever was first dispatched later
    may have been sent to fix it, whatever its return looks like."""
    return min(
        (
            a.at
            for c in children
            for a in view.answers(c.agent_id, since) or ()
            if review_rows(a.text, grammar)
        ),
        default=None,
    )


def _last_answer(
    agent: str,
    first: _dt.datetime,
    answers: list[AgentAnswer],
    attempt: Attempt,
    grammar: re.Pattern[str],
    found: _dt.datetime | None,
) -> int | None:
    """The index in `answers` of the one after which `agent` may have done nothing before it
    is resumed to check a fix (R12): the one of the last round it checked, else its review of
    this attempt, when it was `first` dispatched before a finding was `found` that it could
    have been sent to fix. Never a later one, which may report work on the fix. None: neither
    reviewer nor checker."""
    from fr.run.telemetry import parse_timestamp

    assert attempt.ticket is not None
    for opened, answered in reversed(attempt.ticket.answered_rounds):
        if answered.results.get("checker") == agent:
            checked = Round.of(opened)
            return next(
                (
                    i
                    for i, a in enumerate(answers)
                    if a.at >= checked.opened_at
                    and (b := check_block(a.text)) is not None
                    and b.names(checked.start, checked.end)
                ),
                None,
            )
    issued = parse_timestamp(attempt.dispatched) or _EPOCH
    if first < issued or (found is not None and first >= found):
        return None
    return next(
        (
            i
            for i, a in enumerate(answers)
            if a.at >= issued and review_rows(a.text, grammar) is not None
        ),
        None,
    )


def read_round(
    view: ObservedSession | None,
    state: RunState,
    key: str,
    attempt: Attempt,
    round_: Round,
    target: EvidenceTarget,
    *,
    why_not: str = "",
) -> RoundRead:
    """Who answered `round_` (R10 to R13). A fresh checker is first dispatched after the
    round opened; a resumed one is a first reviewer or an earlier checker of this attempt
    that did nothing between that review or check (`_last_answer`) and the opening of the
    round, on a harness whose resume fr reads."""
    from fr.run.evidence.review import implementers, who_counts_refusal
    from fr.run.observed import RESUME_READABLE
    from fr.run.telemetry import parse_timestamp

    if view is None:
        return RoundRead((), (), why_not or "its session cannot be read here")
    review_opened = parse_timestamp(attempt.dispatched) or _EPOCH
    children = view.dispatches(_EPOCH)
    if children is None:
        return RoundRead((), (), f"session {view.session} cannot be read")
    grammar = _grammar(target)
    doing = implementers(state, key, target)
    opened = round_.opened_at
    found = _first_finding(view, children, review_opened, grammar)
    claims: list[Claim] = []
    refused: list[str] = []
    for child in children:
        answers = view.answers(child.agent_id, _EPOCH)
        if answers is None:
            continue
        after = [a for a in answers if a.at >= opened and check_block(a.text) is not None]
        before = [a for a in answers if a.at < opened]
        if not after:
            if any(
                (b := check_block(a.text)) and b.names(round_.start, round_.end) for a in before
            ):
                refused.append(who_counts_refusal("stale", child.agent_id, check=True))
            continue
        answer = after[-1]
        block = check_block(answer.text)
        assert block is not None
        agent = child.agent_id
        if not block.names(round_.start, round_.end):
            refused.append(
                who_counts_refusal(
                    "other-commit",
                    agent,
                    check=True,
                    detail=f"{block.start[:12]}..{block.end[:12]}, not {round_.commits()}",
                )
            )
            continue
        if _executor(child) or agent in doing:
            refused.append(who_counts_refusal("implementer", agent, check=True))
            continue
        first = child.first_started or child.started
        if first is not None and first >= opened:
            claims.append(Claim(agent, answer, block))
            continue
        if view.harness not in RESUME_READABLE:
            refused.append(
                who_counts_refusal("unreadable-resume", agent, check=True, detail=view.harness)
            )
            continue
        anchor = (
            _last_answer(agent, first, before, attempt, grammar, found)
            if first is not None
            else None
        )
        if anchor is None:
            refused.append(who_counts_refusal("not-a-reviewer", agent, check=True))
            continue
        turn = answers[anchor + 1]  # it answered since the round opened, so there is one
        if turn.began is None or turn.began < opened:
            refused.append(who_counts_refusal("busy", agent, check=True))
            continue
        claims.append(Claim(agent, answer, block))
    return RoundRead(tuple(claims), tuple(refused), None)


def _executor(child: ChildDispatch) -> bool:
    from fr.run.brief import PHASE_EXECUTOR_AGENT
    from fr.run.evidence.review import same_agent

    return same_agent(child.agent_type, PHASE_EXECUTOR_AGENT)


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
    from fr.run.code_tree import changed_code_paths, merges_between

    pending = ticket.pending_round
    if pending is None:
        return ticket
    round_ = Round.of(pending)
    target = target_of(root, state, key)
    read = read_round(_view(round_.session, env), state, key, attempt, round_, target)
    head = f"{key}: refused — fix check round {round_.number} ({round_.commits()})"
    if read.unreadable:
        raise RunStateError(
            f"{head} cannot be read: {read.unreadable}. Have the same round checked again "
            "from a session fr can read (`fr run fix-check` with the same --fixes prints it)."
        )
    if not read.claims:
        lines = [f"{head} has no answer yet: no checker returned a {FENCE} block naming it."]
        lines += [f"- {why}" for why in read.refused]
        raise RunStateError("\n".join(lines))
    if len({c.block.said() for c in read.claims}) > 1:
        raise RunStateError(
            f"{head}: two checkers differ ({', '.join(c.agent for c in read.claims)}). fr "
            "takes each one's last answer: send the one that is wrong back to the round until "
            "both say the same, or abandon and reissue the review."
        )
    claim = read.claims[0]
    changed = changed_code_paths(root, round_.start, round_.end)
    merges = merges_between(root, round_.start, round_.end)
    void, malformed = return_problems(claim.block, round_, changed, merges)
    if void:
        raise ReviewVoidedError(
            "\n".join(
                [
                    f"{head}: the change holds more than the named findings, which voids the "
                    "review (abandon and reissue it: `fr run claim ... --abandoned`, then "
                    "`fr run advance`):",
                    *(f"- {why}" for why in void + malformed),
                    f"Only when {claim.agent} forgot to give a file to its finding: send it "
                    "back to the round, and fr takes its last answer.",
                ]
            )
        )
    if malformed:
        raise RunStateError(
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
    touched, keeps today's refusal of any product change."""
    if not is_review(ticket) or not (ticket.pending_round or ticket.answered_rounds):
        if ticket.product_changed(tree):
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
            "review named it. Name it in the next one (`fr run fix-check ... --fixes`), or "
            "record it open."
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
    from fr.run.code_tree import code_tree, dirty_code_paths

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
    returned = returned_findings(held, target, env)
    if returned is None:
        raise RunStateError(
            f"{key}: fr cannot read what this review's reviewers returned here, so no fix "
            "check is accepted: changed code needs a whole new review (abandon and reissue)."
        )
    unknown = [f for f in fixes if f not in returned]
    if unknown:
        raise RunStateError(
            f"{key}: {', '.join(unknown)} returned by no reviewer or checker of this review; "
            f"a fix check names their findings ({', '.join(sorted(returned)) or 'none'})"
        )
    pending = ticket.pending_round
    if pending is not None:
        prior = Round.of(pending)
        # fr's own bookkeeping commits move HEAD and no code: the code tree is the round's.
        if prior.tree == tree and tuple(fixes) == prior.findings:
            return Opened(None, brief(root, state, key, ticket, prior, target, returned, env))
        try:
            ticket = settled_round(root, state, key, held, ticket, env)
        except ReviewVoidedError:
            raise  # a new round would only hide the change that belongs to no finding
        except RunStateError:
            pass  # no answer: the round is replaced, and it counts for nothing
    replacing = ticket.pending_round is not None
    if not replacing and tree == ticket.checked_tree:
        raise RunStateError(
            f"{key}: no code changed since the checked commit {ticket.checked_head[:12]}: "
            "there is nothing to check"
        )
    settled = tickets.replace(state, key, held.model_copy(update={"ticket": ticket}))
    allowed = review_limit.allow(root, settled, owner.id, key, env)
    if replacing:
        assert pending is not None
        number, start = Round.of(pending).number, Round.of(pending).start
    else:
        number = rounds_used(settled, owner.id, key) + 1
        start = ticket.checked_head
    round_ = Round(
        number=number,
        start=start,
        end=head,
        tree=tree,
        findings=tuple(fixes),
        opened=_dt.datetime.now(_dt.UTC).isoformat(),
        session=_session(env) or "",
    )
    opened = Transition(
        event="fix-check", predecessor=ticket.revision, results={**round_.results(), **allowed}
    )
    updated = ticket.model_copy(update={"transitions": (*ticket.transitions, opened)})
    written = tickets.sealed(state, key, held, updated)
    sealed_ticket = units.open_attempt(written.steps[owner.id], key)
    assert sealed_ticket is not None and sealed_ticket.ticket is not None
    lines = brief(root, written, key, sealed_ticket.ticket, round_, target, returned, env)
    return Opened(written, lines)


def _session(env: Mapping[str, str]) -> str | None:
    from fr.run.telemetry import current_session

    return current_session(env)


def returned_findings(
    attempt: Attempt, target: EvidenceTarget, env: Mapping[str, str]
) -> dict[str, tuple[str, str]] | None:
    """`id -> (scope, summary)` of every finding a reviewer or checker of this attempt
    returned, from every answer of every child dispatched since the review opened, in this
    session, the one the review was issued in and those its rounds were opened in; None when
    none of them can be read."""
    from fr.run.telemetry import parse_timestamp

    since = parse_timestamp(attempt.dispatched)
    if since is None:
        return None
    rounds = attempt.ticket.transitions if attempt.ticket else ()
    sessions = dict.fromkeys(
        s
        for s in (_session(env), attempt.session, *(c.results.get("session") for c in rounds))
        if s
    )
    grammar = _grammar(target)
    found: dict[str, tuple[str, str]] = {}
    readable = False
    for session in sessions:
        view = _view(session, env)
        children = view.dispatches(since) if view is not None else None
        if view is None or children is None:
            continue
        readable = True
        for child in children:
            answers = view.answers(child.agent_id, since)
            texts = [a.text for a in answers] if answers else [child.returned or ""]
            for text in texts:
                for fid, scope, summary in review_rows(text, grammar) or ():
                    found.setdefault(fid, (scope, summary))
    return found if readable else None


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
    returned: Mapping[str, tuple[str, str]],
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
    taken = [e.id for e in entries] + list(returned)
    new_ids = next_ids(target, taken, round_.findings)
    lens_text = _lens_texts(root, state, round_.findings) if target.feature else []
    prompt = [
        f"You check one fix of a held review, not the whole change. Read only the change "
        f"from {round_.start} to {round_.end} (`git diff {round_.start} {round_.end}`), "
        "and say for each finding below whether it is fixed or still open.",
        "Findings:",
        *(
            f"- {fid}: {titles.get(fid) or returned.get(fid, ('', ''))[1]}"
            for fid in round_.findings
        ),
        *lens_text,
        f"End your return with a fenced {FENCE} block: both commits, one line per finding "
        "`<id> | fixed|open | <the changed files that belong to it>`, and `unrelated: none` "
        "— or the changed files that belong to no finding. Every changed path belongs to "
        "a line or to `unrelated`. Then a fenced review-findings block for anything new, "
        f"ids from {', '.join(new_ids)} on (`none` when you raised nothing):",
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
