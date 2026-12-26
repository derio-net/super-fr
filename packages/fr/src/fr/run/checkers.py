"""What the reviewers and checkers of a held review answered, read from the sessions they ran
in (spec 2026-12-batch-review-convergence R3, R10 to R13): who answered a fix check, and the
findings the review's agents returned.

An answer fr cannot read is never taken for one that was not given: every reading here names
the agents whose transcript is gone (`unread`).

Engine code: no `typer`, no `rich`, no `fr.commands` (`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import datetime as _dt
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from fr.run.check_block import (
    CheckBlock,
    FixCheckBlockError,
    Round,
    has_check,
    parse_fix_check,
)
from fr.run.model import Attempt, RunState
from fr.run.read_only_calls import may_write

if TYPE_CHECKING:
    from fr.run.evidence.review import WhoCase
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.observed import AgentAnswer, ChildRecord, ObservedSession

_EPOCH: Final = _dt.datetime(1970, 1, 1, tzinfo=_dt.UTC)


@dataclass(frozen=True)
class Claim:
    agent: str
    block: CheckBlock


@dataclass(frozen=True)
class RoundRead:
    """What fr read for a pending round."""

    claims: tuple[Claim, ...]
    """The answers of the agents that may check it."""
    refused: tuple[str, ...]
    """The refusals of the agents that answered and may not count."""
    broken: tuple[str, ...]
    """`<agent>: <why>` for each agent that may count and whose newest block fr cannot parse."""
    unread: tuple[str, ...]
    """What could not be read: a session, or an agent's transcript."""


@dataclass(frozen=True)
class Returned:
    """What the reviewers and checkers of an attempt returned."""

    findings: dict[str, tuple[str, str]]
    """`id -> (scope, summary)`."""
    at: dict[str, _dt.datetime]
    """When each was first returned; absent where no record says."""
    reviewed: bool
    """A reviewer returned a review-findings block, `none` included."""
    unread: tuple[str, ...]
    """The agents whose transcript cannot be read."""


def grammar_of(target: EvidenceTarget) -> re.Pattern[str]:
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


def _has_review(text: str) -> bool:
    from fr.run.review_return import FENCE, last_block

    return not has_check(text) and last_block(text, FENCE) is not None


def _names(text: str, round_: Round) -> bool:
    try:
        block = parse_fix_check(text)
    except FixCheckBlockError:
        return False
    return block is not None and block.names(round_.start, round_.end)


def _executor(child: ChildRecord) -> bool:
    from fr.run.brief import PHASE_EXECUTOR_AGENT
    from fr.run.evidence.review import same_agent

    return same_agent(child.dispatch.agent_type, PHASE_EXECUTOR_AGENT)


# --- who checked ------------------------------------------------------------------


@dataclass(frozen=True)
class _Found:
    """When the review's first finding came back: whoever was first dispatched later may have
    been sent to fix it, whatever its return looks like. An agent whose transcript is gone may
    have returned one at any time since its dispatch."""

    at: _dt.datetime | None
    lost: _dt.datetime | None
    agent: str = ""

    @classmethod
    def of(cls, others: list[ChildRecord], since: _dt.datetime, grammar: re.Pattern[str]) -> _Found:
        returned = min(
            (
                a.at
                for c in others
                for a in c.answers or ()
                if a.at >= since and review_rows(a.text, grammar)
            ),
            default=None,
        )
        gone = min(
            (
                (c.first_started or since, c.agent_id)
                for c in others
                if c.answers is None and (c.first_started or since) >= since
            ),
            default=(None, ""),
        )
        return cls(returned, *gone)


def _last_answer(
    agent: str, answers: list[AgentAnswer], attempt: Attempt, grammar: re.Pattern[str]
) -> tuple[int, bool] | None:
    """The index in `answers` of the one after which `agent` may have done nothing before it
    is resumed to check a fix (R12), and whether it was a check: the one of the last round it
    checked, else its review of this attempt. Never a later one, which may report work on the
    fix. None: neither reviewer nor checker."""
    from fr.run.telemetry import parse_timestamp

    assert attempt.ticket is not None
    for opened, answered in reversed(attempt.ticket.answered_rounds):
        if answered.results.get("checker") == agent:
            checked = Round.of(opened)
            at = (
                i
                for i, a in enumerate(answers)
                if a.at >= checked.opened_at and _names(a.text, checked)
            )
            return next(((i, True) for i in at), None)
    issued = parse_timestamp(attempt.dispatched) or _EPOCH
    return next(
        (
            (i, False)
            for i, a in enumerate(answers)
            if a.at >= issued and review_rows(a.text, grammar) is not None
        ),
        None,
    )


def _why_not(
    child: ChildRecord,
    answers: list[AgentAnswer],
    harness: str,
    attempt: Attempt,
    round_: Round,
    grammar: re.Pattern[str],
    found: _Found,
) -> tuple[WhoCase, str] | None:
    """Why `child`, which answered since `round_` opened, may not check it: `(case, detail)`,
    or None. A fresh checker is first dispatched after the round opened. A resumed one is a
    first reviewer or an earlier checker of this attempt that did nothing between that review
    or check and the opening of the round, and nothing since the review was issued that can
    have written a file, on a harness whose resume fr reads (R12)."""
    from fr.run.observed import RESUME_READABLE
    from fr.run.telemetry import parse_timestamp

    opened = round_.opened_at
    first = child.first_started
    if first is not None and first >= opened:
        return None
    if harness not in RESUME_READABLE:
        return "unreadable-resume", harness
    issued = parse_timestamp(attempt.dispatched) or _EPOCH
    last = _last_answer(child.agent_id, answers, attempt, grammar)
    if last is None or answers[last[0]].at >= opened or first is None:
        return "not-a-reviewer", ""
    anchor, checked = last
    if not checked:
        if first < issued or (found.at is not None and first >= found.at):
            return "not-a-reviewer", ""
        if found.lost is not None and first >= found.lost and child.agent_id != found.agent:
            return "not-a-reviewer", (
                f"fr cannot read the transcript of {found.agent}, dispatched before it, and so "
                "cannot tell whether a finding was back by then. "
            )
    turn = answers[anchor + 1]  # it answered since the round opened, so there is one
    if turn.began is None or turn.began < opened:
        return "busy", ""
    # What it does once the round is open cannot be in the commits the round covers.
    for call in child.calls or ():
        if (call.at is None or issued <= call.at < opened) and (
            why := may_write(call.tool, call.input)
        ):
            return "wrote", why
    return None


def read_round(
    views: Mapping[str, ObservedSession | None],
    state: RunState,
    key: str,
    attempt: Attempt,
    round_: Round,
    target: EvidenceTarget,
) -> RoundRead:
    """Who answered `round_`, over every session it was printed in (`views`, by id). Of each
    agent the newest answer since the round opened that carries a fix-check fence decides."""
    from fr.run.evidence.review import implementers, who_counts_refusal
    from fr.run.telemetry import parse_timestamp

    claims: list[Claim] = []
    refused: list[str] = []
    broken: list[str] = []
    unread: list[str] = []
    grammar = grammar_of(target)
    doing = implementers(state, key, target)
    opened = round_.opened_at
    issued = parse_timestamp(attempt.dispatched) or _EPOCH
    for session, view in views.items():
        children = view.children() if view is not None else None
        if view is None or children is None:
            unread.append(f"session {session}" if session else "the session it was opened in")
            continue
        others = [c for c in children if not _executor(c) and c.agent_id not in doing]
        unread += [f"the transcript of {c.agent_id}" for c in others if c.answers is None]
        found = _Found.of(others, issued, grammar)
        for child in children:
            agent, answers = child.agent_id, child.answers or []
            newest = next(
                (a for a in reversed(answers) if a.at >= opened and has_check(a.text)), None
            )
            if newest is None:
                if any(a.at < opened and _names(a.text, round_) for a in answers):
                    refused.append(who_counts_refusal("stale", agent, check=True))
                continue
            block, problem = None, ""
            try:
                block = parse_fix_check(newest.text)
            except FixCheckBlockError as e:
                problem = str(e)
            if block is not None and not block.names(round_.start, round_.end):
                detail = f"{block.start[:12]}..{block.end[:12]}, not {round_.commits()}"
                refused.append(who_counts_refusal("other-commit", agent, check=True, detail=detail))
                continue
            if child not in others:
                refused.append(who_counts_refusal("implementer", agent, check=True))
                continue
            why = _why_not(child, answers, view.harness, attempt, round_, grammar, found)
            if why is not None:
                refused.append(who_counts_refusal(why[0], agent, check=True, detail=why[1]))
            elif block is None:
                broken.append(f"{agent}: {problem}")
            else:
                claims.append(Claim(agent, block))
    return RoundRead(tuple(claims), tuple(refused), tuple(broken), tuple(unread))


# --- what they returned -------------------------------------------------------------


def read_returned(
    views: Sequence[ObservedSession | None],
    state: RunState,
    key: str,
    attempt: Attempt,
    target: EvidenceTarget,
) -> Returned | None:
    """Every finding a reviewer or checker of `attempt` returned, from every answer of every
    child dispatched since the review opened; None when no session can be read. What an
    implementer or a phase executor returned is no review's finding (R10)."""
    from fr.run.evidence.review import implementers
    from fr.run.telemetry import parse_timestamp

    since = parse_timestamp(attempt.dispatched)
    if since is None:
        return None
    grammar = grammar_of(target)
    doing = implementers(state, key, target)
    findings: dict[str, tuple[str, str]] = {}
    at: dict[str, _dt.datetime] = {}
    unread: list[str] = []
    readable = reviewed = False
    for view in views:
        children = view.children() if view is not None else None
        if children is None:
            continue
        readable = True
        for child in children:
            started = child.dispatch.started
            if started is None or started < since or _executor(child) or child.agent_id in doing:
                continue
            answers = [a for a in child.answers or () if a.at >= since]
            texts: list[tuple[str, _dt.datetime | None]] = [(a.text, a.at) for a in answers]
            texts = texts or [(child.dispatch.returned or "", None)]
            if child.answers is None and not child.dispatch.returned:
                unread.append(child.agent_id)
            for text, when in texts:
                reviewed = reviewed or _has_review(text)
                for fid, scope, summary in review_rows(text, grammar) or ():
                    findings.setdefault(fid, (scope, summary))
                    if when is not None:
                        at[fid] = min(at.get(fid, when), when)
    return Returned(findings, at, reviewed, tuple(dict.fromkeys(unread))) if readable else None
