"""The limit of a review's rounds, and the operator's answer at it (spec
2026-12-batch-review-convergence R6 to R8).

`fr.run.fix_check.rounds_used` counts what a unit took. Two places ask for one round more:
`fr run fix-check` (`allow`) and the issue of a whole review over changed code
(`before_issue`, from `fr.run.tickets.Decision.issue`), so abandoning a review does not pass
the limit. A resolve that leaves `in` findings open after the last round asks too
(`to_mark`). Each refuses with the same question, whose request id is bound to the open
findings and the checked code; the driver asks it, and fr reads the answer in the session when
the command is run again. One question is asked per review and checked code, and its answer
holds while what is open was on it; a finding returned later gets a question of its own.

`One more round` is recorded in the round's own transition, or the new ticket, so the same
answer covers marking what is open afterwards. Where fr cannot read the session, one round
goes ahead once, with a warning, and marking is refused.

Engine code: no `typer`, no `rich` but `rich.markup`, no `fr.commands`
(`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import os
import sys
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final

from fr.run import fix_check, units
from fr.run.model import RunState, RunStateError, Ticket
from fr.run.rounds import classify, closed, review_of, taken_back

if TYPE_CHECKING:
    from fr.git_policy.ask import RemoteWriteRequest
    from fr.journal.model import JournalEntry
    from fr.run.checkers import Returned
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.returns import Permit

MARK: Final = "Mark follow-ups"
ONE_MORE: Final = "One more round"
UNREAD: Final = "unread"
"""What a round records in place of an answer where fr could not read the session."""


class LimitReachedError(RunStateError):
    """The review took its rounds: what is open, and what the operator may choose."""


@dataclass(frozen=True)
class Open:
    """The open findings of a review, and the agents whose return could not be read."""

    findings: dict[str, str]
    unread: tuple[str, ...] = ()
    returned: frozenset[str] = frozenset()
    """Every finding returned so far, whatever became of it."""
    came_back: Mapping[str, str] = field(default_factory=dict)
    """Each finding that is an earlier one come back, mapped to that one: as the journal
    links them, or as a reviewer of the open review returned it (R16)."""

    def lines(self, only: Collection[str] | None = None) -> list[str]:
        """The findings, or `only` those a question is about."""
        ids = self.findings if only is None else only
        listed = [f"  - {fid}: {self.findings.get(fid, fid)}" for fid in ids] or ["  - none"]
        lost = f"  fr cannot read what {', '.join(self.unread)} returned: more may be open."
        return [*listed, lost] if self.unread else listed


@dataclass(frozen=True)
class Grant:
    """What the unit was answered at the limit: `ONE_MORE`, `MARK` for the findings the
    question listed, or `UNREAD`."""

    allowed: str
    findings: tuple[str, ...] = ()

    def record(self, request: str) -> dict[str, str]:
        listed = {"marked": ",".join(self.findings)} if self.allowed == MARK else {}
        return {"request": request, "allowed": self.allowed, **listed}


def grants(state: RunState, owner: str, key: str) -> dict[str, Grant]:
    """The answers kept in the cursor since the unit's last completed attempt, by request."""
    found: dict[str, Grant] = {}
    for attempt in fix_check.attempts_since_done(state, owner, key):
        assert attempt.ticket is not None
        records = [c.results for c in attempt.ticket.transitions if c.event == "fix-check"]
        for record in (attempt.ticket.extra_round or {}, *records):
            if "request" in record:
                marked = tuple(f for f in record.get("marked", "").split(",") if f)
                found[record["request"]] = Grant(record["allowed"], marked)
    return found


def _limit(given: Mapping[str, Grant]) -> int:
    """The rounds the unit may take: the limit, and one for each extra round it was given."""
    return fix_check.MAX_ROUNDS + sum(1 for g in given.values() if g.allowed != MARK)


def _one_more(given: Mapping[str, Grant]) -> str | None:
    return next((rid for rid, g in given.items() if g.allowed == ONE_MORE), None)


def _chose_mark(given: Mapping[str, Grant]) -> list[str]:
    return [rid for rid, g in given.items() if g.allowed == MARK]


def _marked(given: Mapping[str, Grant]) -> dict[str, str]:
    """Each finding the operator chose to mark, and the request that asked about it."""
    return {fid: rid for rid in _chose_mark(given) for fid in given[rid].findings}


def _prior_fixed(read: Returned) -> set[str]:
    """The earlier findings the reviewers of `read` answered fixed in a prior-findings block."""
    from fr.run.review_return import ReviewFindingsBlockError, parse_prior_findings

    found: set[str] = set()
    for agent in read.agents:
        try:
            found |= set(parse_prior_findings(agent.review or "") or {})
        except ReviewFindingsBlockError:
            continue  # the resolve refuses it; nothing is taken from it
    return found


def _linked(marked: dict[str, str], came_back: Mapping[str, str]) -> dict[str, str]:
    """`marked` with each finding that is a marked one come back (R16): fr counts the two as
    one, so the operator's answer about the earlier one is his answer about the later."""
    linked = dict(marked)
    while more := {n: linked[o] for n, o in came_back.items() if o in linked and n not in linked}:
        linked |= more
    return linked


def open_findings(
    state: RunState,
    owner: str,
    key: str,
    target: EvidenceTarget,
    entries: list[JournalEntry],
    env: Mapping[str, str],
) -> Open:
    """The review's findings that are this change's to fix and still open: what its reviewers
    and checkers returned as `in` and no check answered `fixed`, and what the journal holds
    open against it."""
    from fr.journal.model import effective_finding_states, runs_own_finding, superseded
    from fr.run.evidence.journals import target_finding_states
    from fr.run.review_return import same_as_of

    filed = {e.id: e for e in entries if e.kind == "finding" and e.resolves is None}
    states = effective_finding_states(entries)
    against = target_finding_states(entries, target)
    returned: dict[str, tuple[str, str]] = {}
    answers: dict[str, str] = {}
    unread: list[str] = []
    answered: set[str] = set()
    for attempt in reversed(fix_check.attempts_since_done(state, owner, key)):
        assert attempt.ticket is not None
        read = fix_check.returned_findings(state, key, attempt, target, env)
        answers = {**fix_check.answers_of(attempt.ticket), **answers}
        if read is None:
            unread.append(f"the reviewers of attempt {attempt.ticket.number}")
            continue
        returned = {**{f: (x.scope, x.summary) for f, x in read.findings.items()}, **returned}
        unread += read.unread
        if read.reviewed:
            answered = _prior_fixed(read)
            break  # no reviewer returned anything before: the review before it stands
    # A finding that came back counts once, as its newest; one a reviewer of the review issued
    # again answered fixed is no longer open (R16).
    came_back = {new: old for old, new in superseded(entries).items()}
    came_back |= {f: link for f, (_s, said) in returned.items() if (link := same_as_of(said))}
    gone = {*came_back.values(), *answered}
    found = {
        fid: filed[fid].title if fid in filed else summary
        for fid, (scope, summary) in returned.items()
        if scope == "in"
        and fid not in gone
        and answers.get(fid) != "fixed"
        and (fid not in filed or against.get(fid) == states.get(fid) == "open")
    }
    for fid, is_now in against.items():
        if (
            is_now == "open"
            and fid not in gone
            and answers.get(fid) != "fixed"
            and runs_own_finding(fid, filed[fid].review_scope)
        ):
            found.setdefault(fid, filed[fid].title)
    return Open(
        dict(sorted(found.items())), tuple(dict.fromkeys(unread)), frozenset(returned), came_back
    )


# --- the question -----------------------------------------------------------------


def _question(
    key: str, request: RemoteWriteRequest, used: int, still: Open, why: str, moved: str
) -> str:
    """`moved`: the checked commit, when the code has changed since."""
    rid = request.id
    marks = [
        "    the findings listed here, and no other, are recorded out of scope as the "
        "operator's decision, listed in the PR as known open defects and filed as issues at "
        "close-out"
    ]
    if moved:
        undone = f"the change made since the checked commit {moved[:12]} must be taken back"
        marks = (
            [*marks, f"    {undone} first: it is not part of what was reviewed"]
            if request.targets
            else [f"    nothing is open, so nothing is recorded. All this does: {undone}"]
        )
    return "\n".join(
        [
            f"{key}: the review took its {used} rounds. Still open:",
            *still.lines(request.targets),
            *([f"Request {rid}: {why}."] if why else []),
            f"fr asks the operator once: request {rid}. Ask with your harness's question tool, "
            "put the request id in the question, and offer exactly these two options:",
            f"  {MARK} {rid}",
            *marks,
            f"  {ONE_MORE} {rid}",
            "    one more fix check, or one more whole review; what is open after it is marked "
            "without a second question, findings it raises included",
            "Then run this command again: fr reads the answer in the session.",
        ]
    )


@dataclass(frozen=True)
class _Asked:
    """The questions fr asked about the review over one checked code, kept in the git dir, and
    what the session holds of their answers."""

    requests: tuple[RemoteWriteRequest, ...]
    answers: dict[str, Grant]
    said: dict[str, str]
    """What the operator said instead, for a request he answered with none of the options."""
    readable: bool


def _binding(run: str, key: str, tree: str, listed: Collection[str]) -> str:
    """One review, one checked code, and the findings a question lists."""
    from fr.run.ticket_inputs import digest

    return digest((run, key, tree, sorted(listed)))


def _where(run: str, key: str) -> str:
    return f"{run}--{key}--"


def _asked(
    root: Path, state: RunState, owner: str, key: str, ticket: Ticket, env: Mapping[str, str]
) -> _Asked:
    """What was asked over the checked code of `ticket` since the unit's last completed
    attempt. An answer counts for its own request only, given after that was printed."""
    from fr.git_policy import ask
    from fr.journal.model import journal_stamp_as_utc
    from fr.run.telemetry import MovedStoreError, parse_timestamp

    home = ask.request_home(root)
    if home is None:
        raise RunStateError(f"{key}: git could not name this checkout's git dir and HEAD")
    opened = parse_timestamp(fix_check.attempts_since_done(state, owner, key)[0].dispatched)
    requests: list[RemoteWriteRequest] = []
    answers: dict[str, Grant] = {}
    said: dict[str, str] = {}
    readable = True
    for request in ask.stored_under(home[0], "review-rounds", _where(state.run, key)):
        asked = parse_timestamp(journal_stamp_as_utc(request.at))
        if (
            request.binding != _binding(state.run, key, ticket.checked_tree, request.targets)
            or asked is None
            or opened is None
            or asked < opened.replace(microsecond=0)
        ):
            continue  # about another review, another code, or a review completed since
        requests.append(request)
        try:
            rounds = ask.answered_rounds_since(env, journal_stamp_as_utc(request.at))
        except MovedStoreError as e:
            raise RunStateError(f"{key}: request {request.id}: {e}") from e
        choice = ask.newest_choice(rounds or [], request.id, (MARK, ONE_MORE))
        if choice.label is not None:
            answers[request.id] = Grant(choice.label, tuple(request.targets))
        elif choice.said:
            said[request.id] = choice.why
        readable = readable and rounds is not None and not choice.unpaired
    return _Asked(tuple(requests), answers, said, readable)


def _ask(
    root: Path,
    state: RunState,
    key: str,
    ticket: Ticket,
    asked: _Asked,
    about: Collection[str],
    still: Open,
    used: int,
    env: Mapping[str, str],
    *,
    recorded: bool,
    moved: bool = False,
) -> str:
    """Ask the operator about the open findings `about`, with the request that asks about them
    already or a new one: `LimitReachedError` with the question, or the request's id where fr
    cannot read an answer in this session. Unless a record says what is open (`recorded`), a
    finding that was returned before a question and is not on it was closed by the record that
    asked, and is no new one."""
    from fr.git_policy import ask
    from fr.journal.model import journal_now, journal_stamp_as_utc
    from fr.run.telemetry import MovedStoreError

    def covers(r: RemoteWriteRequest) -> bool:
        return set(about) <= {*r.targets, *(() if recorded else r.known)}

    waiting = [r for r in asked.requests if r.id not in asked.answers]
    request = next((r for r in reversed(waiting) if covers(r)), None)
    readable = asked.readable
    if request is None:
        home = ask.request_home(root)
        assert home is not None  # `_asked` read it
        listed = tuple(sorted(about))
        binding = _binding(state.run, key, ticket.checked_tree, listed)
        rid = ask.request_id("review-rounds", state.branch, binding)
        request = ask.RemoteWriteRequest(
            "review-rounds", rid, state.branch, home[1], journal_now(), "run", state.run, binding,
            listed, tuple(sorted(still.returned)),
        )  # fmt: skip
        ask.save(home[0], request, _where(state.run, key) + binding[:12])
        try:
            readable = ask.answered_rounds_since(env, journal_stamp_as_utc(request.at)) is not None
        except MovedStoreError as e:
            raise RunStateError(f"{key}: request {request.id}: {e}") from e
    if not readable:
        return request.id
    why = asked.said.get(request.id, "")
    at = ticket.checked_head if moved else ""
    raise LimitReachedError(_question(key, request, used, still, why, at))


# --- one round more -----------------------------------------------------------------


def allow(
    root: Path, state: RunState, owner: str, key: str, env: Mapping[str, str], *, moved: bool
) -> dict[str, str]:
    """What the round about to be opened records of its permission: nothing below the limit,
    else the request the operator answered, or could not be read answering. `LimitReachedError`
    when there is to be no such round. `state` holds the unit's settled rounds; `moved`: the
    code changed since the checked commit."""
    used = fix_check.rounds_used(state, owner, key)
    given = grants(state, owner, key)
    if used < _limit(given):
        return {}
    last = fix_check.attempts_since_done(state, owner, key)[-1].ticket
    assert last is not None
    back = (
        f"Bring the code back to the checked commit {last.checked_head[:12]} (`git revert`) and "
        "resolve the review; one that was abandoned is issued again over that code at no cost"
        if moved
        else "Resolve the review"
    )
    target = review_of(key, last)
    assert target is not None
    from fr.run.review_lineage import journal

    # With what this command keeps of an abandoned review, a block fr cannot parse included.
    still = open_findings(state, owner, key, target, journal(root, state, target), env)
    if _one_more(given) is not None:
        raise LimitReachedError(
            "\n".join(
                [
                    f"{key}: the one more round the operator allowed is used. Still open:",
                    *still.lines(),
                    f"{back}: fr marks them as follow-ups.",
                ]
            )
        )
    asked = _asked(root, state, owner, key, last, env)
    if (rid := _one_more(asked.answers)) is not None:
        return asked.answers[rid].record(rid)
    answers = {**given, **asked.answers}
    new = still.findings.keys() - _linked(_marked(answers), still.came_back).keys()
    if marks := _chose_mark(answers):
        new -= {f for r in asked.requests if r.id in asked.answers for f in r.known}
        if not new:
            chosen = ", ".join(repr(f"{MARK} {rid}") for rid in marks)
            raise LimitReachedError(
                f"{key}: the operator chose {chosen}, so there is no further round. {back}: fr "
                "marks what is open."
            )
    rid = _ask(root, state, key, last, asked, new, still, used, env, recorded=False, moved=moved)
    if any(g.allowed == UNREAD for g in given.values()):
        raise LimitReachedError(
            "\n".join(
                [
                    f"{key}: one round beyond the limit went ahead without an answer fr "
                    "could read, and a second is refused. Still open:",
                    *still.lines(),
                    "The review stays held until the operator answers in a session fr can "
                    f"read: run this command there. {back}.",
                ]
            )
        )
    print(
        f"warning: {key}: the review took its {used} rounds, and fr cannot read the "
        "operator's answer here. One more round goes ahead, once, because it only adds "
        "review; marking what is open after it needs a session fr can read.",
        file=sys.stderr,
    )
    return Grant(UNREAD).record(rid)


def before_issue(
    root: Path, state: RunState, owner: str, key: str, ticket: Ticket, env: Mapping[str, str]
) -> tuple[RunState, dict[str, str]]:
    """The limit before `ticket`, a review, is issued: `(state, what `allow` returned)`. A
    pending round of an abandoned attempt is closed here as its state's rule says, so that
    abandoning right after a check does not lose its count; `state` comes back with it. A
    review over code whose round was counted is no round: its reviewer was lost, or the
    operator was asked and the code brought back; it carries his answer, so that he is asked
    once."""
    if review_of(key, ticket) is None:
        return state, {}
    for attempt in fix_check.attempts_since_done(state, owner, key):
        held = attempt.ticket
        if held is None or held.pending_round is None or review_of(key, held) is None:
            continue
        back = taken_back(root, held, ticket.code_tree, ticket.product_head)
        after = closed(held, classify(root, state, key, attempt, env), back=back)
        if after is not held:
            state = fix_check.with_ticket(state, owner, key, after)
    before = fix_check.attempts_since_done(state, owner, key)
    from fr.run.review_lineage import keep

    # What the reviewers of the review this one replaces found is kept with it (R15).
    keep(
        root,
        state,
        owner,
        key,
        [a for a in before[-1:] if a.outcome in ("abandoned", "failed")],
        env,
    )
    last = before[-1].ticket if before else None
    if last is None:
        return state, {}
    if not fix_check.counted(last, ticket.code_tree):
        return state, allow(root, state, owner, key, env, moved=True)
    try:
        answers = _asked(root, state, owner, key, last, env).answers
    except RunStateError:
        return state, {}  # the question is asked again when it matters
    given = grants(state, owner, key)
    kept = [answer.record(rid) for rid, answer in answers.items() if rid not in given]
    return state, kept[-1] if kept and _one_more(given) is None else {}


# --- marking ------------------------------------------------------------------------


@dataclass(frozen=True)
class Marked:
    requests: dict[str, tuple[str, ...]]
    """The findings to mark under each request the operator answered."""
    rounds: int

    @property
    def findings(self) -> list[str]:
        return [fid for fids in self.requests.values() for fid in fids]


def to_mark(
    root: Path,
    state: RunState,
    key: str,
    target: EvidenceTarget,
    entries: list[JournalEntry],
    env: Mapping[str, str],
) -> Marked | None:
    """What the operator had marked, at a resolve that leaves findings open after the last
    round. None below the limit, or with nothing open: the gates judge as ever. The caller
    settled every round and checked that the code is the checked commit's
    (`fix_check.settle`). `LimitReachedError` when he has not answered, or chose otherwise.
    A finding the question did not list is asked about in a question of its own; after one
    more round everything open is marked."""
    owner = state.cursor
    used = fix_check.rounds_used(state, owner, key)
    given = grants(state, owner, key)
    if used < fix_check.MAX_ROUNDS and not _chose_mark(given):
        return None
    still = open_findings(state, owner, key, target, entries, env)
    findings = still.findings
    if not findings or findings.keys() - {e.id for e in entries}:
        return None  # nothing open, or a returned finding not journaled: its own refusal
    if (rid := _one_more(given)) is not None and used >= _limit(given):
        return Marked({rid: tuple(findings)}, used)
    last = fix_check.attempts_since_done(state, owner, key)[-1].ticket
    assert last is not None
    asked = None
    marked = _linked(_marked(given), still.came_back)
    if rid is None and findings.keys() - marked.keys():
        asked = _asked(root, state, owner, key, last, env)
        rid = _one_more(asked.answers)
        marked |= _linked(_marked(asked.answers), still.came_back)
    if rid is not None:
        raise LimitReachedError(
            "\n".join(
                [
                    f"{key}: the operator allowed one more round (request {rid}). Still open:",
                    *still.lines(),
                    "Fix them, commit, and open it (`fr run fix-check`); what is open after it "
                    "is marked.",
                ]
            )
        )
    if new := findings.keys() - marked.keys():
        assert asked is not None
        _ask(root, state, key, last, asked, new, still, used, env, recorded=True)
        raise LimitReachedError(
            "\n".join(
                [
                    f"{key}: the review took its {used} rounds. Still open:",
                    *still.lines(),
                    "fr cannot read the operator's answer here, so it marks nothing. The "
                    "review stays held until the operator answers in a session fr can read: "
                    "run this command there.",
                ]
            )
        )
    by_request: dict[str, tuple[str, ...]] = {}
    for fid in findings:
        by_request[marked[fid]] = (*by_request.get(marked[fid], ()), fid)
    return Marked(by_request, used)


def marking_entries(
    root: Path, state: RunState, permit: Permit, entries: list[JournalEntry]
) -> list[JournalEntry]:
    """The decision and the out-of-scope records a review's return writes into its own journal
    for the findings the operator had marked (R8). `entries`: that journal as the record leaves
    it."""
    from fr.journal.model import MARKED_PREFIX, JournalEntry, journal_now, resolution_entry

    ticket = permit.settled or permit.ticket
    attempt = units.open_attempt(state.steps[permit.owner], permit.key)
    target = review_of(permit.key, ticket)
    if target is None or attempt is None:
        return []
    from fr.run.tickets import replace

    state = replace(state, permit.key, attempt.model_copy(update={"ticket": ticket}))
    if why := fix_check.unchecked_fixes(permit.key, entries, state, target):
        raise RunStateError(why)
    marked = to_mark(root, state, permit.key, target, entries, os.environ)
    if marked is None:
        return []
    taken = {e.id for e in entries}
    stamp = journal_now()
    written: list[JournalEntry] = []
    for request, findings in marked.requests.items():
        assert request.startswith(MARKED_PREFIX)
        did, k = request, 2
        while did in taken:
            did, k = f"{request}-{k}", k + 1
        taken.add(did)
        written.append(
            JournalEntry(
                kind="decision",
                scope=target.scope,
                id=did,
                created=stamp,
                phase=target.phase,
                title=f"the operator marks {len(findings)} open finding(s) as follow-ups",
                body=f"Open after {marked.rounds} rounds of review, known open defects, filed as "
                "issues at close-out:\n\n" + "\n".join(f"- {fid}" for fid in findings),
                decided_by="operator",
            )
        )
        for fid in findings:
            entry = resolution_entry(
                target=next(e for e in entries if e.id == fid),
                scope=target.scope,
                taken=taken,
                created=stamp,
                state="out-of-scope",
                body=f"A known open defect: the operator's answer to {request}.",
                phase=target.phase,
                answered_by="operator",
            )
            taken.add(entry.id)
            written.append(entry)
    return written


def refuse_unmarked(
    root: Path, state: RunState, key: str, entries: list[JournalEntry], target: EvidenceTarget
) -> None:
    """The limit at a resolve whose journal still holds open findings: one without a step
    record, which is what marks them."""
    from rich.markup import escape

    from fr.run.evidence import refusal
    from fr.run.verdict import RunRefusal

    attempt = units.open_attempt(state.steps[state.cursor], key)
    if attempt is None or attempt.ticket is None or review_of(key, attempt.ticket) is None:
        return
    try:
        marked = to_mark(root, state, key, target, entries, os.environ)
    except RunStateError as e:
        raise RunRefusal(refusal(f"[red]{escape(str(e))}[/red]")) from e
    if marked is not None:
        raise RunRefusal(
            refusal(
                f"[red]{key}: refused — fr marks {', '.join(marked.findings)} as follow-ups "
                "with the review's step record: resolve it with --record.[/red]"
            )
        )
