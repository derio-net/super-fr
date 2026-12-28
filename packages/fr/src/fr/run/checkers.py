"""What the reviewers and checkers of a held review answered, read from every session of the
review (spec 2026-12-batch-review-convergence R3, R5, R10 to R13): who answered a fix check,
and the findings the review's agents returned.

An answer fr cannot read is never taken for one that was not given: every reading here names
the agents whose transcript is gone and the sessions that are (`unread`).

Engine code: no `typer`, no `rich`, no `fr.commands` (`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import datetime as _dt
import os
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final

from fr.run.check_block import (
    Answer,
    Changed,
    FixCheckBlockError,
    Round,
    called_unrelated,
    has_check,
    parse_fix_check,
)
from fr.run.model import Attempt, RunState
from fr.run.read_only_calls import may_write

if TYPE_CHECKING:
    from fr.run.evidence.review import WhoCase
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.observed import AgentAnswer, ChildRecord, ObservedSession

    Views = Mapping[str, ObservedSession | None]
    Rows = list[tuple[str, str, str]]

_EPOCH: Final = _dt.datetime(1970, 1, 1, tzinfo=_dt.UTC)


def views_of(attempt: Attempt | None, env: Mapping[str, str] | None = None) -> Views:
    """THE sessions of a review, by id, each None where fr cannot read it: this one, the one
    the review was issued in, and those its rounds were printed in. Every reader of its
    answers reads these."""
    from fr.run.observed import observed_session
    from fr.run.telemetry import current_session

    env = os.environ if env is None else env
    views = {current_session(env) or "": observed_session(env)}
    if attempt is not None:
        rounds = attempt.ticket.transitions if attempt.ticket else ()
        for session in (attempt.session, *(c.results.get("session") for c in rounds)):
            if session and session not in views:
                views[session] = observed_session(env, session)
    return views


def lost_in(views: Views) -> tuple[str, ...]:
    """What the sessions of `views` that fr cannot read may hold, each named."""
    return tuple(
        f"the reviewers of session {session or 'at hand'}"
        for session, view in views.items()
        if view is None or view.children() is None
    )


def rounds_of(attempt: Attempt | None) -> tuple[Round, ...]:
    """Every round of the review, in the order they were opened, replaced ones included, each
    with what the cursor keeps of its answer. A void round has none: what its checker raised
    is kept on the round that replaced it (`replaced`)."""
    found: list[Round] = []
    for change in attempt.ticket.transitions if attempt is not None and attempt.ticket else ():
        if change.event == "fix-check":
            new = Round.of(change)
            if kept := _pairs(change.results.get("replaced", "")):
                void = max(i for i, r in enumerate(found) if r.opened != new.opened)
                found[void] = replace(found[void], raised=kept)
            found.append(new)
        elif change.event in ("fix-checked", "fix-unread"):
            raised = _pairs(change.results.get("raised", ""))
            checker = change.results.get("checker", "")
            found[-1] = replace(found[-1], raised=raised, checker=checker)
    return tuple(found)


def _pairs(text: str) -> tuple[tuple[str, str], ...]:
    """`<id>:<scope>`, comma-separated, as `(id, scope)` pairs."""
    pairs = (pair.partition(":") for pair in text.split(","))
    return tuple((fid, scope) for fid, _, scope in pairs if fid)


def grammar_of(target: EvidenceTarget) -> tuple[re.Pattern[str], str]:
    """The ids the review's agents return, and how a refusal names them."""
    from fr.run.review_return import id_grammar_for

    if target.feature:
        from fr.lenses.review import LENS_FINDING_ID_RE, LENS_ID_HINT

        return LENS_FINDING_ID_RE, LENS_ID_HINT
    return id_grammar_for(target)


def review_rows(text: str, grammar: re.Pattern[str]) -> list[tuple[str, str, str]] | None:
    from fr.run.review_return import ReviewFindingsBlockError, parse_review_findings

    try:
        return parse_review_findings(text, id_re=grammar, id_hint="this review's ids")
    except ReviewFindingsBlockError:
        return None


def _executor(child: ChildRecord) -> bool:
    from fr.run.brief import PHASE_EXECUTOR_AGENT
    from fr.run.evidence.review import same_agent

    return same_agent(child.dispatch.agent_type, PHASE_EXECUTOR_AGENT)


# --- who checked ------------------------------------------------------------------


@dataclass(frozen=True)
class Claim:
    """What one agent that may check a round answered to it since it opened."""

    agent: str
    answers: tuple[Answer, ...]
    """Newest first: each about the round or another commit, and each that may call
    something unrelated and names no commit but the round's (spec
    2026-12-batch-review-unrelated R2), which `rounds.classify` judges."""
    newest: Answer | None
    """Its newest answer when that is about the round: the one that decides when it warned
    of nothing (R3)."""


@dataclass(frozen=True)
class RoundRead:
    """What fr read for a pending round."""

    claims: tuple[Claim, ...]
    """The answers of the agents that may check it."""
    refused: tuple[str, ...]
    """The refusals of the agents that answered and may not count."""
    unread: tuple[str, ...]
    """What could not be read and may hold an answer: a session, or an agent's transcript."""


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
    agent: str,
    first: _dt.datetime | None,
    answers: list[AgentAnswer],
    attempt: Attempt,
    grammar: re.Pattern[str],
) -> tuple[int, bool] | None:
    """The index in `answers` of the one after which `agent` may have done nothing before it
    is resumed to check a fix (R12), and whether it was a check: the one of the last round it
    checked, else its review of this attempt. Never a later one, which may report work on the
    fix. None: neither reviewer nor checker. A round that another replaced has no answer in the
    cursor: its checker is one first dispatched for it (`first`)."""
    from fr.run.telemetry import parse_timestamp

    assert attempt.ticket is not None
    for checked in reversed(rounds_of(attempt)[:-1]):
        if checked.checker != agent and (
            checked.checker or first is None or first < checked.opened_at
        ):
            continue
        at = (
            i
            for i, a in enumerate(answers)
            if a.at >= checked.opened_at and checked.answered_by(a.text)
        )
        if (i := next(at, None)) is not None:
            return i, True
        if checked.checker == agent:
            return None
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
    last = _last_answer(child.agent_id, first, answers, attempt, grammar)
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


def _may_have_answered(
    child: ChildRecord, harness: str, issued: _dt.datetime, opened: _dt.datetime
) -> bool:
    """Whether `child`, whose transcript is gone, could have answered the round opened at
    `opened`: sent after that, or an agent of this review that fr could have seen resumed."""
    from fr.run.observed import RESUME_READABLE

    first = child.first_started
    return first is None or first >= opened or (first >= issued and harness in RESUME_READABLE)


def read_round(
    views: Views, state: RunState, key: str, attempt: Attempt, round_: Round, target: EvidenceTarget
) -> RoundRead:
    """Who answered `round_`, over every session of the review, and every answer each gave
    to it since it opened, one fr cannot parse included. It judges none of them."""
    from fr.run.evidence.review import implementers, who_counts_refusal
    from fr.run.telemetry import parse_timestamp

    assert attempt.ticket is not None
    claims: list[Claim] = []
    refused: list[str] = []
    grammar, _hint = grammar_of(target)
    doing = implementers(state, key, target)
    opened = round_.opened_at
    rounds = rounds_of(attempt)
    issued = parse_timestamp(attempt.dispatched) or _EPOCH
    children = {s: v.children() if v is not None else None for s, v in views.items()}
    unread = [
        f"session {session}" if session else "the session it was opened in"
        for session in attempt.ticket.round_sessions
        if children.get(session) is None
    ]
    for session, view in views.items():
        found_here = children[session]
        if view is None or found_here is None:
            continue
        others = [c for c in found_here if not _executor(c) and c.agent_id not in doing]
        unread += [
            f"the transcript of {c.agent_id}"
            for c in others
            if c.answers is None and _may_have_answered(c, view.harness, issued, opened)
        ]
        found = _Found.of(others, issued, grammar)
        for child in found_here:
            agent, answers = child.agent_id, child.answers or []
            since = [a for a in reversed(answers) if a.at >= opened and has_check(a.text)]
            # A later answer to another round of this review, or a fence that is only quoted,
            # takes nothing back; one about any other commit does.
            given = [
                (a, Answer.of(a.text)) for a in since if not _aside(a.text, round_, rounds, True)
            ]
            newest = next((a for a in since if not _aside(a.text, round_, rounds)), None)
            ours = newest is not None and round_.answered_by(newest.text)
            if not ours:
                if since:
                    why = Answer.of((newest or since[0]).text).elsewhere(round_)
                    refused.append(
                        who_counts_refusal("other-commit", agent, check=True, detail=why)
                    )
                elif any(a.at < opened and round_.answered_by(a.text) for a in answers):
                    refused.append(who_counts_refusal("stale", agent, check=True))
                if not any(_may_warn(a.text, round_) for a, _given in given):
                    continue
            if child not in others:
                if ours:
                    refused.append(who_counts_refusal("implementer", agent, check=True))
                continue
            case = _why_not(child, answers, view.harness, attempt, round_, grammar, found)
            if case is not None:
                if ours:
                    refused.append(who_counts_refusal(case[0], agent, check=True, detail=case[1]))
                continue
            mine = next((g for a, g in given if a is newest), None) if ours else None
            claims.append(Claim(agent, tuple(g for _a, g in given), mine))
    return RoundRead(tuple(claims), tuple(refused), tuple(unread))


def _may_warn(text: str, round_: Round) -> bool:
    """Whether the last block of `text` may call something unrelated in this round: it says
    the word, and names no commit but the round's own (R2). Only `rounds.classify`, which
    knows the changed paths, can tell."""
    found = Answer.of(text)
    return round_.alone(found.text) and bool(called_unrelated(found.text, Changed(())))


def _aside(text: str, round_: Round, rounds: tuple[Round, ...], warns: bool = False) -> bool:
    """Whether the last block of `text` is no answer to `round_` that takes an earlier one
    back: a fence only quoted, or an answer to another round of this review. With `warns`,
    never one that may call something unrelated in this round (`_may_warn`)."""
    if round_.answered_by(text) or (warns and _may_warn(text, round_)):
        return False
    try:
        parse_fix_check(text)
    except FixCheckBlockError:
        return True
    return any(r.answered_by(text) for r in rounds)


# --- what they returned -------------------------------------------------------------


@dataclass(frozen=True)
class Finding:
    """One finding an agent returned: `at` is when that agent first returned it."""

    id: str
    scope: str
    summary: str
    agent: str
    at: _dt.datetime
    session: str
    check: Round | None = None
    """The round it was raised in; None in a whole review."""


@dataclass(frozen=True)
class Clash:
    """One id two agents returned for findings of their own."""

    first: Finding
    second: Finding

    def says(self, free: str) -> str:
        fid, one, two = self.first.id, self.first.agent, self.second.agent
        return (
            f"{fid} is returned by both {one} and {two}, and an id names one finding: send "
            f"{two} back to give its whole answer again, its own finding in the same words under "
            f"{free}, the next free id"
        )


@dataclass(frozen=True)
class Broken:
    """A standing review-findings block fr cannot parse, and what may be lost with it."""

    agent: str
    why: str
    text: str
    """The whole answer that holds it."""
    check: Round | None = None
    """The round it was given in; None in a whole review."""
    final: bool = False
    """It can no longer be corrected: a later round over the same commits is open, so what the
    agent says now is an answer to that one, and a line here gave no id to hold it against."""

    def about(self, start: str, end: str) -> bool:
        """Whether it was given in a round over `start..end`."""
        return self.check is not None and (self.check.start, self.check.end) == (start, end)

    @property
    def block(self) -> str:
        from fr.run.review_return import FENCE, last_block

        return (last_block(self.text, FENCE) or "").strip()


@dataclass(frozen=True)
class AgentReturn:
    """What one agent said since the review was issued, oldest first."""

    agent: str
    session: str
    texts: tuple[tuple[str, _dt.datetime], ...]
    lost: bool
    """Its own transcript cannot be read: `texts` is at most what its dispatcher received."""
    rounds: tuple[Round, ...]

    def _round(self, text: str, at: _dt.datetime) -> Round | None:
        """The round `text`, given at `at`, answers: of two over the same commits, the one
        that was open then."""
        if not self.rounds or not has_check(text):
            return None
        about = [r for r in self.rounds if r.answered_by(text)]
        return next((r for r in reversed(about) if r.opened_at <= at), about[0] if about else None)

    @property
    def reviews(self) -> list[tuple[str, _dt.datetime]]:
        """Its answers that check no round of this review: also one that quotes a fix-check
        fence, which nobody asked it for."""
        return [(text, at) for text, at in self.texts if self._round(text, at) is None]

    @property
    def review(self) -> str | None:
        """Its whole review: the newest such answer that holds a review-findings block."""
        from fr.run.review_return import FENCE, last_block

        return next(
            (t for t, _at in reversed(self.reviews) if last_block(t, FENCE) is not None), None
        )

    @property
    def prior(self) -> list[str]:
        """What may say that an earlier finding is fixed: its whole review, and what it added
        since without a review-findings block, sent back for one line."""
        texts, whole = [text for text, _at in self.reviews], self.review
        if whole is None:
            return []
        return texts[len(texts) - 1 - texts[::-1].index(whole) :]

    @property
    def checks(self) -> list[tuple[str, _dt.datetime, Round]]:
        """Its standing answer to each round it checked, the newest one, with when it first
        answered that round."""
        standing: dict[str, tuple[str, _dt.datetime, Round]] = {}
        for text, at in self.texts:
            if (round_ := self._round(text, at)) is not None:
                key = round_.opened  # printed again in another session, it is the same round
                standing[key] = (text, standing[key][1] if key in standing else at, round_)
        return list(standing.values())


@dataclass(frozen=True)
class Returned:
    """What the reviewers and checkers of a review returned."""

    agents: tuple[AgentReturn, ...]
    findings: dict[str, Finding]
    clashes: tuple[Clash, ...]
    broken: tuple[Broken, ...]
    reviewed: bool
    """A reviewer returned a review-findings block, `none` included."""
    unread: tuple[str, ...]
    """What cannot be read and may hold a return: an agent's, or those of a whole session."""
    rounds: tuple[Round, ...] = ()
    """The rounds of the review."""
    ids: frozenset[str] = frozenset()
    """Every id an agent returned, also one whose finding it took back or gave a new id since."""

    def of(self, agent: str) -> AgentReturn | None:
        return next((a for a in self.agents if a.agent == agent), None)

    def clash_lines(self, used: set[str], of: Collection[str] | None = None) -> list[str]:
        """What is to be done about each clash (only those of the ids `of`, when given): who
        returns its finding again, and under which id free over `used` and all returned. The
        ids given are added to `used`: no other refusal of the same command names one of them."""
        used |= self.ids
        lines: list[str] = []
        for clash in self.clashes:
            if of is not None and clash.first.id not in of:
                continue
            free = free_id(clash.first.id, used)
            used.add(free)
            lines.append(clash.says(free))
        return lines


def free_id(fid: str, taken: Collection[str]) -> str:
    """The next id of `fid`'s own series (`p1a-r`, `l-tests-r`, `d-r`, `s`) after the highest."""
    series = fid.rstrip("0123456789")
    numbered = re.compile(rf"^{re.escape(series)}([1-9][0-9]*)$")
    return f"{series}{max(int(m[1]) for t in (*taken, fid) if (m := numbered.match(t))) + 1}"


def _agents(
    views: Views,
    since: _dt.datetime,
    rounds: tuple[Round, ...],
    doing: Collection[str],
    last_only: bool,
) -> list[AgentReturn]:
    found: list[AgentReturn] = []
    for session, view in views.items():
        for child in (view.children() if view is not None else None) or ():
            started = child.dispatch.started
            if started is None or started < since or _executor(child) or child.agent_id in doing:
                continue
            returned = child.dispatch.returned
            texts = tuple((a.text, a.at) for a in child.answers or () if a.at >= since)
            if last_only:
                texts = ()
            if returned is not None and all(returned.strip() != t.strip() for t, _at in texts):
                texts += ((returned, texts[-1][1] if texts else started),)
            found.append(AgentReturn(child.agent_id, session, texts, child.answers is None, rounds))
    return found


def read_returned(
    views: Views,
    state: RunState | None,
    key: str,
    since: _dt.datetime | None,
    rounds: tuple[Round, ...],
    target: EvidenceTarget,
    earlier: Mapping[str, str] | None = None,
) -> Returned | None:
    """Every finding a reviewer or checker returned since `since`, from every child of `views`
    dispatched since; None when no session can be read. A session that is lost while another is
    read is part of what is `unread`. What an implementer or a phase
    executor returned is no review's finding (R10). `earlier`: as `collect` takes it."""
    from fr.run.evidence.review import implementers

    if since is None or all(v is None or v.children() is None for v in views.values()):
        return None
    doing = implementers(state, key, target) if state is not None else set()
    # A spec review is no review of this feature: its reviewer's last answer, as ever.
    agents = _agents(views, since, rounds, doing, target.scope == "spec")
    found = collect(agents, *grammar_of(target), rounds, earlier)
    return replace(found, unread=(*lost_in(views), *found.unread))


def collect(
    agents: Sequence[AgentReturn],
    grammar: re.Pattern[str],
    hint: str,
    rounds: tuple[Round, ...] = (),
    earlier: Mapping[str, str] | None = None,
) -> Returned:
    """The findings of `agents`, each with the agent that returned it first, whatever order
    they are listed in. Only standing answers are held against each other: an agent's newest
    whole review, and its newest answer to each round. What an older review of an agent held
    is kept while no standing answer uses its id, and so is what the cursor keeps of `rounds`:
    a checker's transcript may be gone. An id that was known when a round opened, or that the
    round names, is a repeat in its checker's block and no new finding. `earlier`: the ids that
    findings of earlier reviews hold, each with the newest id of its finding (`_taken_back`)."""
    from fr.run.review_return import ReviewFindingsBlockError, parse_review_findings

    claims: list[Finding] = []
    older: list[Finding] = []
    asked = {fid for r in rounds for fid in r.findings}
    broken: list[Broken] = []
    for a in agents:
        first: dict[str, _dt.datetime] = {}
        standing = a.review
        replaced: list[Rows] = []
        for text, at in a.reviews:
            held = review_rows(text, grammar) or []
            for fid, _scope, _summary in held:
                first.setdefault(fid, at)
            if text != standing:
                replaced.append(held)
        back = _taken_back(a, replaced, review_rows(standing or "", grammar) or [], earlier or {})
        last = {row[0]: row for older_rows in replaced for row in older_rows}
        older += [
            Finding(fid, scope, summary, a.agent, first[fid], a.session)
            for fid, scope, summary in last.values()
            if fid not in back or fid in asked
        ]
        answers: list[tuple[str, _dt.datetime | None, Round | None]] = [*a.checks]
        if standing is not None:
            answers.insert(0, (standing, None, None))
        for answer, when, round_ in answers:
            try:
                rows = parse_review_findings(answer, id_re=grammar, id_hint=hint)
            except ReviewFindingsBlockError as e:
                ids = _ids_of(answer, grammar)
                later = _later_answers(a, round_) if round_ is not None else []
                if ids is None or not any(_repeats_all(ids, text, grammar) for text in later):
                    final = ids is None and round_ is not None and _asked_again(rounds, round_)
                    broken.append(Broken(a.agent, str(e), answer, round_, final))
                continue
            claims += [
                Finding(fid, scope, summary, a.agent, when or first[fid], a.session, round_)
                for fid, scope, summary in rows or ()
            ]
    findings: dict[str, Finding] = {}
    clashes: dict[tuple[str, str], Clash] = {}
    for new in sorted(claims, key=lambda c: c.at):
        owner = findings.setdefault(new.id, new)
        if not (owner.agent == new.agent or _repeats(owner, new)):
            clashes.setdefault((new.id, new.agent), Clash(owner, new))
    for old in older:
        findings.setdefault(old.id, old)
    for r in rounds:
        for fid, scope in r.raised:
            who, said = r.checker or "a checker", f"raised in fix check round {r.number}"
            findings.setdefault(fid, Finding(fid, scope, said, who, r.opened_at, r.session, r))
    named = {fid for a in agents for t, _at in a.texts for fid, *_ in review_rows(t, grammar) or ()}
    return Returned(
        tuple(agents),
        findings,
        tuple(clashes.values()),
        tuple(broken),
        any(a.review is not None for a in agents),
        tuple(dict.fromkeys(a.agent for a in agents if a.lost and not a.texts)),
        rounds,
        frozenset({*named, *findings}),
    )


def _taken_back(
    a: AgentReturn, replaced: list[Rows], now: Rows, earlier: Mapping[str, str]
) -> set[str]:
    """The ids of the findings in the `replaced` reviews of `a`, oldest first, that its newest
    one, `now`, settles as fr asked when it refused them:

    - the id was an `earlier` finding's, and `now` holds the finding under a new id: in the
      same words, each row of `now` standing for one finding of one answer. A finding `now`
      only leaves out, or puts otherwise, may be lost, so it still counts.
    - it was an earlier finding come back, and `a` says since that this one is fixed."""
    from fr.run.review_lineage import prior_fixed
    from fr.run.review_return import same_as_of, words_of

    fixed = {earlier.get(fid, fid) for fid in prior_fixed([a])} if replaced else set()
    held = {fid for fid, _scope, _summary in now}
    newest = {fid: n for n, rows in enumerate(replaced) for fid, _scope, _summary in rows}
    back: set[str] = set()
    for n, rows in enumerate(replaced):
        there = {fid for fid, _scope, _summary in rows}
        moved = [words_of(summary) for fid, _scope, summary in now if fid not in there]
        for fid, _scope, summary in rows:
            if newest[fid] != n or fid in held:
                continue  # a later answer of its own says what became of it
            link = same_as_of(summary)
            if link is not None and earlier.get(link, link) in fixed:
                back.add(fid)
            elif fid in earlier and (said := words_of(summary)) in moved:
                moved.remove(said)
                back.add(fid)
    return back


def _again(later: Round, round_: Round) -> bool:
    """Whether `later` was opened after `round_`, over the same commits."""
    same = (later.start, later.end) == (round_.start, round_.end)
    return same and later.opened_at > round_.opened_at


def _asked_again(rounds: tuple[Round, ...], round_: Round) -> bool:
    return any(_again(r, round_) for r in rounds)


def _later_answers(a: AgentReturn, round_: Round) -> list[str]:
    """What `a` answered to a later round over the commits of `round_`."""
    return [text for text, _at, r in a.checks if _again(r, round_)]


def _ids_of(broken: str, grammar: re.Pattern[str]) -> list[str] | None:
    """The id of each line of the findings block fr cannot parse in `broken`; None when a line
    gives none, whose finding nothing can be held against."""
    from fr.run.review_return import FENCE, last_block

    lines = [x for x in (last_block(broken, FENCE) or "").splitlines() if x.strip()]
    ids = [line.split("|", 1)[0].strip(" `-*") for line in lines]
    return ids if all(grammar.match(fid) for fid in ids) else None


def _repeats_all(ids: list[str], text: str, grammar: re.Pattern[str]) -> bool:
    """Whether `text` holds a finding for each of `ids`, those of a broken block: a corrected
    answer is about both rounds, and one that leaves an id out may have lost its finding. An id
    the broken block gave twice stood for two."""
    rows = review_rows(text, grammar)
    return (
        rows is not None
        and len(rows) >= len(ids)
        and {*ids} <= {fid for fid, _scope, _summary in rows}
    )


def _repeats(owner: Finding, new: Finding) -> bool:
    """Whether `new` is `owner`'s finding said once more and no second one."""
    if new.check is not None:
        return new.id in new.check.findings or owner.at < new.check.opened_at
    # A reviewer in another session never saw the first one's ids; the same words under the
    # same id are the same finding.
    return owner.session != new.session and (owner.scope, owner.summary) == (new.scope, new.summary)
