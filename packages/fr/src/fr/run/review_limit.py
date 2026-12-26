"""The limit of a review's rounds, and the operator's answer at it (spec
2026-12-batch-review-convergence R6 to R8).

`fr.run.fix_check.rounds_used` counts what a unit took. Two places ask for one round more:
`fr run fix-check` (`allow`) and the issue of a whole review over changed code
(`before_issue`, from `fr.run.tickets.Decision.issue`), so abandoning a review does not pass
the limit. A resolve that leaves `in` findings open after the last round asks too
(`to_mark`). Each refuses with the same question, whose request id is bound to the open
findings and the checked commit; the driver asks it, and fr reads the answer in the session
when the command is run again.

`One more round` is recorded in the round's own transition, or the new ticket, so the same
answer covers marking what is open afterwards. Where fr cannot read the session, one round
goes ahead once, with a warning, and marking is refused.

Engine code: no `typer`, no `rich` but `rich.markup`, no `fr.commands`
(`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from fr.run import fix_check, units
from fr.run.model import RunState, RunStateError, Ticket

if TYPE_CHECKING:
    from fr.journal.model import JournalEntry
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

    def lines(self) -> list[str]:
        listed = [f"  - {fid}: {title}" for fid, title in self.findings.items()] or ["  - none"]
        lost = f"  fr cannot read what {', '.join(self.unread)} returned: more may be open."
        return [*listed, lost] if self.unread else listed


def grants(state: RunState, owner: str, key: str) -> dict[str, str]:
    """What the unit was answered at the limit since its last completed attempt: the request
    id of each answer, and the answer (`ONE_MORE`, `MARK`, or `UNREAD`)."""
    found: dict[str, str] = {}
    for attempt in fix_check.attempts_since_done(state, owner, key):
        assert attempt.ticket is not None
        records = [c.results for c in attempt.ticket.transitions if c.event == "fix-check"]
        for record in (attempt.ticket.extra_round or {}, *records):
            if "request" in record:
                found[record["request"]] = record["allowed"]
    return found


def _limit(given: Mapping[str, str]) -> int:
    """The rounds the unit may take: the limit, and one for each extra round it was given."""
    return fix_check.MAX_ROUNDS + sum(1 for answer in given.values() if answer != MARK)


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
    from fr.journal.model import effective_finding_states, runs_own_finding
    from fr.run.evidence.journals import target_finding_states

    filed = {e.id: e for e in entries if e.kind == "finding" and e.resolves is None}
    states = effective_finding_states(entries)
    against = target_finding_states(entries, target)
    returned: dict[str, tuple[str, str]] = {}
    answers: dict[str, str] = {}
    unread: list[str] = []
    for attempt in reversed(fix_check.attempts_since_done(state, owner, key)):
        assert attempt.ticket is not None
        read = fix_check.returned_findings(state, key, attempt, target, env)
        answers = {**fix_check.answers_of(attempt.ticket), **answers}
        if read is None:
            unread.append(f"the reviewers of attempt {attempt.ticket.number}")
            continue
        returned = {**read.findings, **returned}
        unread += read.unread
        if read.reviewed:
            break  # no reviewer returned anything before: the review before it stands
    found = {
        fid: filed[fid].title if fid in filed else summary
        for fid, (scope, summary) in returned.items()
        if scope == "in"
        and answers.get(fid) != "fixed"
        and (fid not in filed or against.get(fid) == states.get(fid) == "open")
    }
    for fid, is_now in against.items():
        if (
            is_now == "open"
            and answers.get(fid) != "fixed"
            and runs_own_finding(fid, filed[fid].review_scope)
        ):
            found.setdefault(fid, filed[fid].title)
    return Open(dict(sorted(found.items())), tuple(dict.fromkeys(unread)))


# --- the question -----------------------------------------------------------------


def _question(key: str, rid: str, used: int, still: Open, why: str) -> str:
    return "\n".join(
        [
            f"{key}: the review took its {used} rounds. Still open:",
            *still.lines(),
            *([f"Request {rid}: {why}."] if why else []),
            f"fr asks the operator once: request {rid}. Ask with your harness's question tool, "
            "put the request id in the question, and offer exactly these two options:",
            f"  {MARK} {rid}",
            "    each open finding is recorded out of scope as the operator's decision, listed "
            "in the PR as a known open defect and filed as an issue at close-out",
            f"  {ONE_MORE} {rid}",
            "    one more fix check, or one more whole review; what is open after it is marked "
            "without a second question",
            "Then run this command again: fr reads the answer in the session.",
        ]
    )


def _answer(
    root: Path,
    state: RunState,
    key: str,
    ticket: Ticket,
    still: Open,
    used: int,
    env: Mapping[str, str],
) -> tuple[str, str]:
    """`(request id, MARK | ONE_MORE | UNREAD)`, or `LimitReachedError` with the question while the
    operator has not answered this request: an answer to another one, from before it was
    printed, or over other findings or another checked commit, is none."""
    from fr.git_policy import ask
    from fr.journal.model import journal_now, journal_stamp_as_utc
    from fr.run.telemetry import MovedStoreError
    from fr.run.ticket_inputs import digest

    home = ask.request_home(root)
    if home is None:
        raise RunStateError(f"{key}: git could not name this checkout's git dir and HEAD")
    git_dir, head = home
    binding = digest((state.run, key, ticket.checked_head, sorted(still.findings)))
    rid = ask.request_id("review-rounds", state.branch, binding)
    where = f"{state.run}--{key}"
    request = ask.stored(git_dir, "review-rounds", where)
    if request is None or request.id != rid:
        request = ask.RemoteWriteRequest(
            "review-rounds", rid, state.branch, head, journal_now(), "run", state.run, binding
        )
        ask.save(git_dir, request, where)
    try:
        rounds = ask.answered_rounds_since(env, journal_stamp_as_utc(request.at))
    except MovedStoreError as e:
        raise RunStateError(f"{key}: request {rid}: {e}") from e
    if rounds is None:
        return rid, UNREAD
    choice = ask.newest_choice(rounds, rid, (MARK, ONE_MORE))
    if choice.label is not None:
        return rid, choice.label
    if choice.unpaired:
        return rid, UNREAD
    raise LimitReachedError(_question(key, rid, used, still, choice.why if choice.said else ""))


def _answered_before(
    root: Path, state: RunState, key: str, since: str, env: Mapping[str, str]
) -> dict[str, str]:
    """The operator's answer to the question fr asked about this review since `since`, for the
    ticket that is about to replace the one it was asked over; empty when there is none, or fr
    cannot read one."""
    from fr.git_policy import ask
    from fr.journal.model import journal_stamp_as_utc
    from fr.run.telemetry import MovedStoreError, parse_timestamp

    home = ask.request_home(root)
    request = ask.stored(home[0], "review-rounds", f"{state.run}--{key}") if home else None
    if request is None:
        return {}
    asked, opened = parse_timestamp(journal_stamp_as_utc(request.at)), parse_timestamp(since)
    if asked is None or opened is None or asked < opened.replace(microsecond=0):
        return {}  # about a review of this unit that was completed since
    try:
        rounds = ask.answered_rounds_since(env, journal_stamp_as_utc(request.at))
    except MovedStoreError:
        return {}
    chosen = ask.newest_choice(rounds or [], request.id, (MARK, ONE_MORE)).label
    return {"request": request.id, "allowed": chosen} if chosen else {}


# --- one round more -----------------------------------------------------------------


def allow(
    root: Path, state: RunState, owner: str, key: str, env: Mapping[str, str]
) -> dict[str, str]:
    """What the round about to be opened records of its permission: nothing below the limit,
    else the request the operator answered, or could not be read answering. `LimitReachedError`
    when there is to be no such round. `state` holds the unit's settled rounds."""
    used = fix_check.rounds_used(state, owner, key)
    given = grants(state, owner, key)
    if used < _limit(given):
        return {}
    last = fix_check.attempts_since_done(state, owner, key)[-1].ticket
    assert last is not None
    back = (
        f"Bring the code back to the checked commit {last.checked_head[:12]} (`git revert`) and "
        "resolve the review; one that was abandoned is issued again over that code at no cost"
    )
    target = fix_check.target_of(root, state, key)
    still = open_findings(state, owner, key, target, fix_check.journal_of(root, state, target), env)
    chosen = next((r for r, answer in given.items() if answer == MARK), None)
    if chosen is not None:
        raise LimitReachedError(_marks(key, chosen, back))
    if ONE_MORE in given.values():
        raise LimitReachedError(
            "\n".join(
                [
                    f"{key}: the one more round the operator allowed is used. Still open:",
                    *still.lines(),
                    f"{back}: fr marks them as follow-ups.",
                ]
            )
        )
    rid, answer = _answer(root, state, key, last, still, used, env)
    if answer == MARK:
        raise LimitReachedError(_marks(key, rid, back))
    if answer == UNREAD:
        if given:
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
    return {"request": rid, "allowed": answer}


def _marks(key: str, rid: str, back: str) -> str:
    return (
        f"{key}: the operator chose {MARK + ' ' + rid!r}, so there is no further round. "
        f"{back}: fr marks what is open."
    )


def before_issue(
    root: Path, state: RunState, owner: str, key: str, ticket: Ticket, env: Mapping[str, str]
) -> tuple[RunState, dict[str, str]]:
    """The limit before `ticket`, a review, is issued: `(state, what `allow` returned)`. A
    review over code whose round was counted is no round: its reviewer was lost, or the operator
    was asked and the code brought back; it carries his answer, so that he is asked once. A
    checked round the abandoned attempt never settled is read here, so abandoning right after
    a check does not lose its count, not even where its answer can no longer be read; `state`
    comes back with it."""
    if not fix_check.is_review(ticket):
        return state, {}
    for attempt in fix_check.attempts_since_done(state, owner, key):
        held = attempt.ticket
        if (
            held is None
            or held.pending_round is None
            or fix_check.dropped(root, held, ticket.code_tree, ticket.product_head)
        ):
            continue
        try:
            held = fix_check.settled_round(root, state, key, attempt, held, env)
        except fix_check.UnreadableRoundError:
            held = fix_check.as_unread(held)
        except (
            fix_check.UnansweredRoundError,
            fix_check.UnparsedAnswerError,
            fix_check.ReviewVoidedError,
        ):
            continue  # no valid answer: the round counts for nothing
        state = fix_check.with_ticket(state, owner, key, held)
    before = fix_check.attempts_since_done(state, owner, key)
    if not before or before[-1].ticket is None:
        return state, {}
    if fix_check.counted(before[-1].ticket, ticket.code_tree):
        if {MARK, ONE_MORE} & set(grants(state, owner, key).values()):
            return state, {}
        return state, _answered_before(root, state, key, before[0].dispatched, env)
    return state, allow(root, state, owner, key, env)


# --- marking ------------------------------------------------------------------------


@dataclass(frozen=True)
class Marked:
    request: str
    findings: tuple[str, ...]
    rounds: int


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
    (`fix_check.settle`). `LimitReachedError` when he has not answered, or chose otherwise."""
    owner = state.cursor
    used = fix_check.rounds_used(state, owner, key)
    given = grants(state, owner, key)
    if used < fix_check.MAX_ROUNDS and MARK not in given.values():
        return None
    still = open_findings(state, owner, key, target, entries, env)
    findings = still.findings
    if not findings or findings.keys() - {e.id for e in entries}:
        return None  # nothing open, or a returned finding not journaled: its own refusal
    answers = {answer: r for r, answer in given.items()}
    rid = answers.get(MARK, answers.get(ONE_MORE))
    if rid is None:
        last = fix_check.attempts_since_done(state, owner, key)[-1].ticket
        assert last is not None
        rid, answer = _answer(root, state, key, last, still, used, env)
        if answer == UNREAD:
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
        unused = answer == ONE_MORE
    else:
        unused = MARK not in answers and used < _limit(given)
    if unused:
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
    return Marked(rid, tuple(findings), used)


def marking_entries(
    root: Path, state: RunState, permit: Permit, entries: list[JournalEntry]
) -> list[JournalEntry]:
    """The decision and the out-of-scope records a review's return writes into its own journal
    for the findings the operator had marked (R8). `entries`: that journal as the record leaves
    it."""
    from fr.journal.model import MARKED_PREFIX, JournalEntry, journal_now, resolution_entry

    ticket = permit.settled or permit.ticket
    attempt = units.open_attempt(state.steps[permit.owner], permit.key)
    if not fix_check.is_review(ticket) or attempt is None:
        return []
    from fr.run.tickets import replace

    state = replace(state, permit.key, attempt.model_copy(update={"ticket": ticket}))
    target = fix_check.target_of(root, state, permit.key)
    if why := fix_check.unchecked_fixes(permit.key, entries, state, target):
        raise RunStateError(why)
    marked = to_mark(root, state, permit.key, target, entries, os.environ)
    if marked is None:
        return []
    assert marked.request.startswith(MARKED_PREFIX)
    taken = {e.id for e in entries}
    did, k = marked.request, 2
    while did in taken:
        did, k = f"{marked.request}-{k}", k + 1
    stamp = journal_now()
    written = [
        JournalEntry(
            kind="decision",
            scope=target.scope,
            id=did,
            created=stamp,
            phase=target.phase,
            title=f"the operator marks {len(marked.findings)} open finding(s) as follow-ups",
            body=f"Open after {marked.rounds} rounds of review, known open defects, filed as "
            "issues at close-out:\n\n" + "\n".join(f"- {fid}" for fid in marked.findings),
            decided_by="operator",
        )
    ]
    taken.add(did)
    for fid in marked.findings:
        entry = resolution_entry(
            target=next(e for e in entries if e.id == fid),
            scope=target.scope,
            taken=taken,
            created=stamp,
            state="out-of-scope",
            body=f"A known open defect: the operator's answer to {marked.request}.",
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
    if attempt is None or attempt.ticket is None or not fix_check.is_review(attempt.ticket):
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
