"""A finding keeps its identity when a held review is issued again (spec
2026-12-batch-review-convergence R14 to R16).

- **Ids are never used twice (R14).** `taken` counts the review's journal and everything the
  reviewers and checkers of the unit returned, in this attempt and in abandoned ones;
  `next_free` gives the next number of each series, and `reused_ids` refuses a returned id that
  an earlier finding of the unit already holds, until its agent returns the finding under a
  free one.
- **Abandoning keeps what was found (R15).** `keep` reads what the agents of each abandoned
  attempt returned and holds a journal entry for each finding the journal lacks: `fixed` when
  a fix check said so, else `open`. Where fr cannot read the returns, the draft step record
  stands in, all open, and fr says so. The entries are written with the cursor that closes the
  attempt, in one go (`fr.run.writes.save_run_state_noted`).
- **A finding that comes back is one finding (R16).** A reissued review's brief lists the
  earlier findings (`earlier_lines`); its reviewer answers each open one, and each that only
  the driver recorded fixed (`Lineage.claimed`): fixed in a `prior-findings` block, or still
  there as a new id ending `(same as <id>)`. `answer_problems` refuses what the resolve may
  not take; `fr.journal.model.superseded` folds the pair.

Engine code: no `typer`, no `rich`, no `fr.commands` (`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from fr.git import GitUnavailableError
from fr.run import fix_check
from fr.run.checkers import free_id
from fr.run.model import Attempt, RunState, RunStateError, Ticket
from fr.run.review_return import ReviewFindingsBlockError, parse_prior_findings, same_as_of

if TYPE_CHECKING:
    from fr.journal.model import JournalEntry
    from fr.run.checkers import AgentReturn, Broken, Finding, Returned
    from fr.run.evidence.target import EvidenceTarget


# --- R14: the next free id, and an id used twice --------------------------------------


def journal(root: Path, state: RunState, target: EvidenceTarget) -> list[JournalEntry]:
    """The review's own journal as this command leaves it: what is on disk, and what an
    abandon in this command holds for it (`fr.run.writes.held_entries`). One nobody wrote yet
    holds nothing; one fr cannot read is a `RunStateError` that names it."""
    from fr.run.evidence.journals import journal_entries, written_journal
    from fr.run.writes import held_entries

    written = written_journal(root, state, target)
    entries = journal_entries(root, *written, "")[1] if written is not None else []
    known = {e.id for e in entries}
    return [*entries, *(e for e in held_entries() if e.id not in known)]


def returns(
    state: RunState,
    key: str,
    attempts: Iterable[Attempt],
    target: EvidenceTarget,
    env: Mapping[str, str] | None = None,
) -> list[tuple[Attempt, Returned | None]]:
    """What the reviewers and checkers of each of `attempts` returned (None: unreadable)."""
    return [(a, fix_check.returned_findings(state, key, a, target, env)) for a in attempts]


def taken(
    root: Path,
    state: RunState,
    owner: str,
    key: str,
    target: EvidenceTarget,
    env: Mapping[str, str] | None = None,
) -> set[str]:
    """Every id the review's journal holds and every one the unit's agents returned since its
    last completed attempt, also those no journal holds yet."""
    ids = {e.id for e in journal(root, state, target)}
    for _attempt, found in returns(
        state, key, fix_check.attempts_since_done(state, owner, key), target, env
    ):
        ids.update(found.ids if found is not None else ())
    return ids


def next_free(
    target: EvidenceTarget, used: Collection[str], lenses: Iterable[str] = ()
) -> dict[str, str]:
    """The next free id of each series a reviewer of `target` may number in, by series: the
    phase's `p<N>-r` and each `p<N><letter>-r` some reviewer used, a lens's `l-<lens>-r`, the
    debug review's `d-r`, the spec review's `s`."""
    if target.feature:
        series = {f"l-{lens}-r" for lens in lenses}
        series |= {fid.rsplit("-r", 1)[0] + "-r" for fid in used if fid.startswith("l-")}
    elif target.phase is not None:
        lettered = re.compile(rf"^(p{target.phase}[a-z]-r)[1-9][0-9]*$")
        series = {f"p{target.phase}-r", *(m[1] for t in used if (m := lettered.match(t)))}
    else:
        series = {"d-r" if target.scope == "debug" else "s"}
    return {s: f"{s}{_after(s, used)}" for s in sorted(series)}


def _after(series: str, used: Collection[str]) -> int:
    numbered = re.compile(rf"^{re.escape(series)}([1-9][0-9]*)$")
    return max((int(m[1]) for t in used if (m := numbered.match(t))), default=0) + 1


def journaled(root: Path, state: RunState, key: str, ticket: Ticket) -> int | None:
    """How many entries the journal of the review `ticket` is about to be issued for holds, for
    its `Ticket.journaled`; None for a unit that is no such review."""
    from fr.run.rounds import review_of

    target = review_of(key, ticket)
    return None if target is None else len(journal(root, state, target))


@dataclass(frozen=True)
class Lineage:
    """What came before a review of the unit, and what is its own (R14 to R16)."""

    ticket: Ticket | None = None
    """The review it is about; None when there is none fr issued a ticket for."""
    reissued: bool = False
    findings: tuple[JournalEntry, ...] = ()
    """The findings of the unit's earlier attempts that the review's journal holds."""
    ids: frozenset[str] = frozenset()
    """Every id an earlier finding holds: one its journal held when the review was issued, or
    one an agent of an earlier attempt returned."""
    made: tuple[JournalEntry, ...] = ()
    """The entries journaled since the review was issued."""
    claimed: frozenset[str] = frozenset()
    """Those of `findings` recorded fixed since the unit's first attempt was issued, on nobody's
    word but the driver's: no fix check and no reviewer said so. This review's answers it."""

    @property
    def exact(self) -> bool:
        """Whether fr recorded where the review began in its journal. It did not before run
        version 15: `made` is then what the review's agents returned, and any link."""
        return self.ticket is not None and self.ticket.journaled is not None

    def newest(self) -> dict[str, str]:
        """Each earlier finding that had come back before this review, by its newest id."""
        from fr.journal.model import superseded

        return superseded(list(self.findings))

    def held(self) -> dict[str, str]:
        """Every id an earlier finding holds, with the newest id of that finding: what
        `fr.run.checkers.collect` reads this review's returns against."""
        newest = self.newest()
        return {fid: newest.get(fid, fid) for fid in self.ids}


def lineage(
    state: RunState | None,
    owner: str,
    key: str,
    target: EvidenceTarget,
    entries: list[JournalEntry],
    env: Mapping[str, str] | None = None,
    *,
    of: Attempt | None = None,
) -> Lineage:
    """THE one answer to which findings are earlier ones, for the open review of the unit, or for
    its attempt `of`. It is read from the unit's attempts since its last completed one: how far
    the journal went when each review was issued (`Ticket.journaled`), and what the agents of
    each returned. No time stamp of an entry is compared: an abandon writes what it keeps after
    the next review is stamped."""
    from fr.run.review_return import owned_id_grammars

    if state is None or target.scope == "spec":
        return Lineage()
    held = fix_check.attempts_since_done(state, owner, key)
    now = of or next((a for a in reversed(held) if a.outcome is None), None)
    if now is None or now.ticket is None:
        return Lineage()
    ticket = now.ticket
    at = next(i for i, a in enumerate(held) if a.ticket and a.ticket.id == ticket.id)
    before, end = held[:at], ticket.journaled
    own = (
        fix_check.returned_findings(state, key, now, target, env) if before or end is None else None
    )
    mine = {a.agent for a in own.agents} if own is not None else set()
    returned: set[str] = set()
    confirmed: set[str] = set()
    for a in before:
        assert a.ticket is not None
        confirmed |= {f for f, said in fix_check.answers_of(a.ticket).items() if said == "fixed"}
        if (found := fix_check.returned_findings(state, key, a, target, env)) is not None:
            # The reading of an earlier attempt also sees the agents dispatched after it.
            returned |= {f.id for f in found.findings.values() if f.agent not in mine}
            confirmed |= prior_fixed(x for x in found.agents if x.agent not in mine)
    findings = [e for e in entries if e.kind == "finding" and e.resolves is None]
    if end is None:
        theirs = own.findings.keys() - returned if own is not None else set()
        return Lineage(
            ticket,
            bool(before),
            tuple(e for e in findings if e.id in returned),
            frozenset(returned),
            tuple(e for e in findings if e.id in theirs or e.same_as is not None),
        )
    prior = [e for e in entries[:end] if e.kind == "finding" and e.resolves is None]
    first = before[0].ticket.journaled if before and before[0].ticket else None
    since = {e.id for e in entries[first:end]} if before else set()
    series = owned_id_grammars(target)
    if first is None and target.phase is not None:  # which entries are the unit's own, then
        series = (re.compile(rf"^p{target.phase}[a-z]?-r[1-9][0-9]*$"),)
    earlier = tuple(
        e
        for e in prior
        if e.id in returned or (e.id in since and any(g.match(e.id) for g in series))
    )
    recorded = entries[first:end] if before else []
    return Lineage(
        ticket,
        bool(before),
        earlier,
        frozenset(returned | {e.id for e in prior}),
        tuple(entries[end:]),
        _claimed(entries, {e.id for e in earlier}, recorded) - confirmed,
    )


def _claimed(
    entries: list[JournalEntry], earlier: Collection[str], recorded: Iterable[JournalEntry]
) -> frozenset[str]:
    """Those of the `earlier` findings that are fixed now by a record among `recorded` that is
    not the operator's: a resolution, or the finding's own state."""
    from fr.journal.model import effective_finding_states, superseded

    by: dict[str, JournalEntry] = {}
    for e in recorded:
        if (fid := e.resolves or e.id) in earlier and e.state is not None:
            by[fid] = e
    states, gone = effective_finding_states(entries), superseded(entries)
    return frozenset(
        fid
        for fid, e in by.items()
        if e.state == "fixed"
        and e.answered_by != "operator"
        and states.get(fid) == "fixed"
        and fid not in gone
    )


def prior_fixed(agents: Iterable[AgentReturn]) -> set[str]:
    """The earlier findings `agents` answered fixed in a prior-findings block."""
    found: set[str] = set()
    for agent in agents:
        try:
            found |= _prior_of(agent)
        except ReviewFindingsBlockError:
            continue  # the resolve refuses it; nothing is taken from it
    return found


def _prior_of(agent: AgentReturn) -> set[str]:
    """The earlier findings `agent` answers fixed: in its whole review and in what it added
    since (`AgentReturn.prior`). A block fr cannot read is refused until it gives another."""
    found: set[str] = set()
    unread: ReviewFindingsBlockError | None = None
    for text in agent.prior:
        try:
            rows = parse_prior_findings(text)
        except ReviewFindingsBlockError as e:
            unread = e
            continue
        if rows is not None:
            unread = None
            found |= rows.keys()
    if unread is not None:
        raise unread
    return found


def reused_ids(
    line: Lineage,
    returned: Returned,
    entries: list[JournalEntry],
    clashes: Collection[str] | None = None,
) -> list[str]:
    """R14's refusals of an id used twice, no free id named in two of them: each that two agents
    returned (only of the ids `clashes`, when given), and each that an earlier finding holds,
    with the id to return it under instead. A new reviewer that numbers from 1 again is never
    taken for the finding an earlier one returned, marked or not; its finding counts under the
    new id once its newest answer holds it there (`fr.run.checkers.collect`)."""
    used = {*line.ids, *(e.id for e in entries)}
    lines = returned.clash_lines(used, clashes)
    for fid in sorted(f for f in returned.findings if f in line.ids):
        found = returned.findings[fid]
        again = free_id(fid, used)
        used.add(again)
        lines.append(
            f"{fid} is the id of an earlier finding of this review, and an id is never used "
            f"twice: send {found.agent} back to give its whole answer again, this finding in the "
            f"same words ({' '.join(found.summary.split())}) under {again}, the next free id, its "
            f"summary ending `(same as {fid})` when it is that finding come back"
        )
    return lines


# --- R16: what became of the earlier findings ----------------------------------------------

CLAIMED = "claimed fixed, to be confirmed"
"""How a brief says the state of a finding only the driver recorded fixed."""


def earlier_lines(
    entries: list[JournalEntry], earlier: Sequence[JournalEntry], claimed: Collection[str]
) -> list[str]:
    """What a reissued review's brief says of its earlier findings (R16), each line of findings
    once, as its newest, and which are only `claimed` fixed; nothing for a review issued the
    first time."""
    from fr.journal.model import effective_finding_states, superseded

    gone = superseded(entries)
    shown = [e for e in earlier if e.id not in gone]
    if not shown:
        return []
    states = {**effective_finding_states(entries), **dict.fromkeys(claimed, CLAIMED)}
    return [
        "This review was issued before. Its earlier findings, with their states:",
        *(f"- {e.id} [{states.get(e.id, e.state)}] {e.title}" for e in shown),
        f"Answer each open one, and each {CLAIMED}. Fixed: a line `<id> | fixed | "
        "<evidence>` in a fenced prior-findings block. Still there, or come back: a finding "
        "under a new id whose summary ends `(same as <id>)`. fr refuses the resolve while "
        "one of these has neither.",
    ]


def link_problems(
    line: Lineage,
    returned: Returned | None,
    links: Iterable[tuple[str, str]],
) -> list[str]:
    """Each of `links`, `(finding, the earlier one it is journaled as the same as)`, that no
    reviewer returned: also one whose return fr cannot read."""
    findings = returned.findings if returned is not None else {}
    unread = returned.unread if returned is not None else ()
    problems: list[str] = []
    for fid, old in links:
        said = findings.get(fid)
        if line.ticket is None or said is None or said.agent in unread:
            problems.append(
                f"{fid} is journaled as the same as {old}, and fr cannot read a return "
                "that says so: a link counts only as the reviewer returned it"
            )
        elif same_as_of(said.summary) != old:
            problems.append(
                f"{fid} is journaled as the same as {old}, which {said.agent} did not "
                "return: keep the reviewer's words"
            )
    return problems


def refused_links(
    state: RunState,
    owner: str,
    key: str,
    ticket: Ticket,
    links: list[tuple[str, str]],
    *,
    done: bool,
) -> list[str]:
    """Why the record that returns the unit `key` may not journal `links`, asked before anything
    of it is written: only the record of a review fr reads the returns of may, under an id of
    that review's grammar, and only as a reviewer returned it. `answer_problems` asks the last
    of a review that is `done`, with what else is wrong; here it is asked of one that failed,
    which no gate judges."""
    from fr.run.review_return import owned_id_grammars
    from fr.run.rounds import review_of

    target = review_of(key, ticket)
    grammars = owned_id_grammars(target)
    foreign = [(f, old) for f, old in links if not any(g.match(f) for g in grammars)]
    if target is None or foreign:
        named = ", ".join(f"{f or 'a finding'} as the same as {old}" for f, old in foreign or links)
        return [
            f"this step may not journal {named}: a link is a reviewer's word, written only by the "
            "record of the review whose reviewer returned it, under the id it returned"
        ]
    if done:
        return []
    attempt = next(
        a
        for a in reversed(fix_check.attempts_since_done(state, owner, key))
        if a.ticket is not None and a.ticket.id == ticket.id
    )
    returned = fix_check.returned_findings(state, key, attempt, target)
    return link_problems(Lineage(ticket), returned, links)


def _is_earlier(line: Lineage, link: str, journaled: Collection[str], own: Collection[str]) -> bool:
    """Whether `link`, which a finding of the review names, is an earlier finding of the same
    journal: one of `journaled` that the review's agents (`own`) did not return."""
    return link in journaled and (link in line.ids or (not line.exact and link not in own))


def _all_unread(returned: Returned | None) -> bool:
    """Whether no return of the review can be read."""
    return returned is None or (
        bool(returned.agents) and {a.agent for a in returned.agents} <= set(returned.unread)
    )


def answer_problems(
    line: Lineage, returned: Returned | None, entries: list[JournalEntry]
) -> list[str]:
    """R16's refusals at the resolve of a review: a link (`same-as`) the reviewer did not
    return, or that the journal leaves out, or to no earlier finding of this journal; any link
    where the return cannot be read; an earlier open finding that no reviewer answered; and an
    earlier finding recorded fixed, in this review's record or before it was issued
    (`Lineage.claimed`), that neither a reviewer nor a fix check says is. Where no
    return can be read, what the record says of an earlier finding is taken as claimed: the
    whole review was issued again, and the caller notes that its return is unobserved (R3)."""
    from fr.journal.model import effective_finding_states, superseded

    if line.ticket is None:
        return []
    links = [(e.id, e.same_as) for e in line.made if e.kind == "finding" and e.same_as is not None]
    problems = link_problems(line, returned, links)
    if returned is None or _all_unread(returned):
        return problems
    findings = returned.findings
    filed = {e.id: e for e in entries if e.kind == "finding" and e.resolves is None}
    came_back: dict[str, str] = {}
    for fid, said in findings.items():
        link = same_as_of(said.summary)
        if link is None:
            continue
        if link == fid or not _is_earlier(line, link, filed, findings):
            why = "itself" if link == fid else f"{link}, no earlier finding of this journal"
            problems.append(
                f"{fid} ({said.agent}) says it is the same as {why}: no such link: send "
                f"{said.agent} back to give its whole answer again, {fid} with the link it means "
                "or with none"
            )
            continue
        came_back[link] = fid
        if fid in filed and filed[fid].same_as != link:
            problems.append(
                f"{fid} is the same as {link}, as {said.agent} returned it, and the journal "
                f"leaves that out: journal it with `same_as: {link}`"
            )
    prior: set[str] = set()
    for agent in returned.agents:
        try:
            prior |= _prior_of(agent)
        except ReviewFindingsBlockError as e:
            problems.append(f"{agent.agent}: {e}: send it back to give that block again")
    if not line.reissued:
        return problems
    states = effective_finding_states(entries)
    checked = fix_check.answers_of(line.ticket)
    pending = {e.id for e in line.findings}
    # An earlier finding that had come back is answered as its newest one.
    newest = line.newest()
    said_fixed = {newest.get(fid, fid) for fid in prior}
    for fid in sorted(prior):
        now = newest.get(fid, fid)
        if fid not in pending:
            problems.append(
                f"the prior-findings block names {fid}, no earlier finding of this review: send "
                "its reviewer back to give its whole answer again without that line"
            )
        elif fid in came_back or now in came_back:
            again = came_back.get(fid) or came_back[now]
            problems.append(
                f"{fid} is answered as both fixed and come back as {again}: send the reviewer back "
                "to give its whole answer again with the one that holds"
            )
        elif states.get(now) == "open":
            problems.append(f"{now}: a reviewer says it is fixed: record it fixed")
    linked = {*came_back, *superseded(entries)}
    for old in line.findings:
        fid = old.id
        if states.get(fid) == "open" and fid not in said_fixed and fid not in linked:
            problems.append(
                f"{fid} is an earlier finding of this review and still open, and no reviewer "
                f"answered it: send a reviewer of this review back to give its whole answer again "
                f"with a prior-findings line `{fid} | fixed | <evidence>`, or with a new finding "
                f"ending `(same as {fid})`"
            )
        closed_now = any(r.resolves == fid and r.state == "fixed" for r in line.made)
        claimed = fid in line.claimed and states.get(fid) == "fixed" and fid not in linked
        if (closed_now or claimed) and fid not in said_fixed and checked.get(fid) != "fixed":
            problems.append(
                f"{fid} is recorded fixed, and only a reviewer's prior-findings line "
                f"(`{fid} | fixed | <evidence>`) says that of an earlier finding: send a reviewer "
                f"of this review back for it, or for a new finding ending `(same as {fid})` when "
                "it is still there"
            )
    return problems


# --- R15: an abandoned review keeps what was found ---------------------------------------


@dataclass(frozen=True)
class _Found:
    """A finding of an abandoned review, for its journal entry."""

    scope: str
    title: str
    body: str
    link: str | None = None
    answer: str | None = None
    """What a fix check last said of it."""

    def entry(self, fid: str, scope: str, phase: int | None, created: str) -> JournalEntry:
        from fr.journal.model import JournalEntry

        return JournalEntry(
            kind="finding",
            scope=scope,  # type: ignore[arg-type]
            id=fid,
            created=created,
            phase=phase,
            title=self.title or fid,
            body=self.body,
            state="fixed" if self.answer == "fixed" else "open",
            review_scope=self.scope if self.scope in ("in", "out") else None,  # type: ignore[arg-type]
            same_as=self.link if self.link != fid else None,
        )


def keep(
    root: Path,
    state: RunState,
    owner: str,
    key: str,
    attempts: Iterable[Attempt | None],
    env: Mapping[str, str] | None = None,
) -> None:
    """Hold, for the write that closes `attempts` of the review `key`, a journal entry for
    each finding their agents returned that the review's journal lacks (R15), with the link its
    reviewer gave it. A finding returned under an id another one has gets the next free id, and
    a findings block fr cannot parse is kept whole as one open finding. Nothing already recorded
    changes, and holding twice adds nothing twice. Says on stderr what of this is not as it was
    returned, and when the draft step record stands in for what cannot be read."""
    from fr.journal.model import journal_now
    from fr.run.rounds import review_of
    from fr.run.writes import hold_entries

    for attempt in attempts:
        ticket = attempt.ticket if attempt is not None else None
        target = review_of(key, ticket) if ticket is not None else None
        if attempt is None or ticket is None or target is None:
            continue
        where = _journal_target(root, state, target)
        if where is None:
            continue
        scope, slug, path = where
        entries = journal(root, state, target)
        line = lineage(state, owner, key, target, entries, env, of=attempt)
        found = fix_check.returned_findings(state, key, attempt, target, env, line.held())
        answers = fix_check.answers_of(_settled(root, state, key, attempt, env))
        rows, others, notes = _to_keep(root, state, key, target, line, entries, found, answers)
        new = {fid: row for fid, row in rows.items() if fid not in {e.id for e in entries}}
        used = {*taken(root, state, owner, key, target, env), *new}
        said_before = {(e.title, e.body.strip()) for e in entries}
        for series, other, says in others:
            if (other.title, other.body.strip()) in said_before:
                continue
            fid = f"{series}{_after(series, used)}"
            used.add(fid)
            new[fid] = other
            notes.append(f"{key}: {says} is kept as {fid} (open)")
        stamp = journal_now()
        kept = [f.entry(fid, scope, target.phase, stamp) for fid, f in sorted(new.items())]
        hold_entries(path, slug, kept, notes)


def _to_keep(
    root: Path,
    state: RunState,
    key: str,
    target: EvidenceTarget,
    line: Lineage,
    entries: list[JournalEntry],
    found: Returned | None,
    answers: Mapping[str, str],
) -> tuple[dict[str, _Found], list[tuple[str, _Found, str]], list[str]]:
    """`(findings by id, those that need a free id, what to say)`, the second as `(series,
    finding, what fr says of it)`: what the agents of an abandoned review returned, and the
    draft step record's findings where a return or a block cannot be read."""
    from fr.journal.model import effective_finding_states

    assert line.ticket is not None
    of = (
        f"to a review that was abandoned (ticket {line.ticket.id[:12]}); kept by fr at the abandon."
    )
    filed = {e.id: e for e in entries if e.kind == "finding" and e.resolves is None}
    returned = found.findings if found is not None else {}
    broken = standing_blocks(found, target)

    def row(f: Finding, *, renamed: bool = False) -> _Found:
        link = same_as_of(f.summary)
        if link is not None and not _is_earlier(line, link, filed, returned):
            link = None
        return _Found(
            f.scope,
            " ".join(f.summary.split()),
            f"Returned by {f.agent} {f'as {f.id}, the id of another finding, ' if renamed else ''}"
            f"{of}",
            link,
            None if renamed else answers.get(f.id),
        )

    rows: dict[str, _Found] = {}
    others: list[tuple[str, _Found, str]] = []
    notes: list[str] = []
    twice = [clash.second for clash in found.clashes] if found is not None else []
    # The states the reviewers were shown: what was closed since the abandon stays closed.
    shown = effective_finding_states(entries[: line.ticket.journaled])
    newest = line.newest()
    for f in returned.values():
        there = filed.get(f.id) if f.id in line.ids else None
        if there is None:
            rows[f.id] = row(f)
        elif there.title != " ".join(f.summary.split()):  # not that finding said once more
            twice.append(f)
        elif (was := shown.get(f.id, "open")) != "open":
            back = replace(
                row(f),
                body=f"Returned by {f.agent} as {f.id}, an earlier finding that was closed, {of}",
                link=newest.get(f.id, f.id),
                answer=None,
            )
            says = f"{f.id} was {was} and {f.agent} returned it once more: that"
            others.append((f.id.rstrip("0123456789"), back, says))
    for f in twice:
        says = f"{f.id} names two findings: the one of {f.agent}"
        others.append((f.id.rstrip("0123456789"), row(f, renamed=True), says))
    if found is None or found.unread or broken:
        drafted = {
            fid: _Found(tag, title, f"Returned by {who} {of}")
            for fid, (tag, title, who) in _drafted(root, state, key, target).items()
        }
        lost = found.unread if found is not None else ("this review's agents",)
        lost = tuple(dict.fromkeys((*lost, *(b.agent for b in broken))))
        notes.append(
            f"{key}: fr cannot read what {', '.join(lost)} returned; the findings of the draft "
            f"step record are kept as open ({', '.join(sorted(drafted)) or 'none'})"
        )
        rows = {**drafted, **rows}
    for b in broken:
        quoted = "\n".join(f"> {x}" for x in b.block.splitlines())
        title = " ".join(f"{b.agent} returned findings fr could not read: {b.block}".split())
        others.append(
            (
                _series_of(root, state, target, b),
                _Found("in", title, f"Returned by {b.agent} {of} {b.why}:\n\n{quoted}"),
                f"the findings block of {b.agent} that fr could not read",
            )
        )
    return rows, others, notes


def standing_blocks(found: Returned | None, target: EvidenceTarget) -> list[Broken]:
    """The blocks fr cannot parse, less those of an agent that reviewed something else."""
    from fr.run.checkers import grammar_of
    from fr.run.evidence.review import foreign_block

    own = grammar_of(target)[0]
    return [
        b
        for b in (found.broken if found is not None else ())
        if b.check is not None or not foreign_block(b.text, own)
    ]


def _series_of(root: Path, state: RunState, target: EvidenceTarget, broken: Broken) -> str:
    """The id series a finding made of a broken block is numbered in; for a lens review, the
    one of the lens its agent names, else of the findings its round names, else of the first
    lens in the set."""
    if not target.feature:
        return f"p{target.phase}-r" if target.phase is not None else "d-r"
    from fr.lenses.accumulate import lens_set
    from fr.lenses.model import LensError
    from fr.lenses.review import ReviewLensBlockError, parse_review_lens

    try:
        if (block := parse_review_lens(broken.text)) is not None:
            return f"l-{block[0]}-r"
    except ReviewLensBlockError:
        pass  # the block is as broken as the other: the lens is told otherwise
    text = " ".join([broken.block, *(broken.check.findings if broken.check else ())])
    if named := re.search(r"\b(l-[a-z][a-z0-9-]*-r)[1-9]", text):
        return named[1]
    try:
        ids = lens_set(root, state).ids
    except LensError:
        ids = ()
    return f"l-{ids[0] if ids else 'review'}-r"


def _settled(
    root: Path, state: RunState, key: str, attempt: Attempt, env: Mapping[str, str] | None
) -> Ticket:
    """`attempt`'s ticket with its pending round closed as its state's rule says, so that an
    answer read now counts as the next issue would count it; as it is when fr cannot tell."""
    import os

    from fr.run.code_tree import code_tree
    from fr.run.rounds import classify, closed, taken_back
    from fr.run.ticket_source import checkout

    ticket = attempt.ticket
    assert ticket is not None
    if ticket.pending_round is None:
        return ticket
    try:
        head = checkout(root).head
        back = taken_back(root, ticket, code_tree(root, head), head)
        return closed(ticket, classify(root, state, key, attempt, env or os.environ), back=back)
    except RunStateError, GitUnavailableError:
        return ticket


def _journal_target(
    root: Path, state: RunState, target: EvidenceTarget
) -> tuple[str, str, Path] | None:
    """`(scope, slug, path)` a finding of `target`'s review is written to; None when the run
    has no such journal yet."""
    from fr.journal.model import journal_write_path
    from fr.run.debug_journal import debug_slug
    from fr.run.evidence.journals import plan_journal_path

    try:
        if target.scope == "debug":
            slug = debug_slug(state)
            if slug is None:
                return None
            return "debug", slug, journal_write_path(root, "debug", slug)
        slug, _path = plan_journal_path(state, root)
        return "plan", slug, journal_write_path(root, "plan", slug)
    except RunStateError, ValueError:
        return None


def _drafted(
    root: Path, state: RunState, key: str, target: EvidenceTarget
) -> dict[str, tuple[str, str, str]]:
    """The findings the draft step record of `key` names in the review's own grammar:
    `{id: (scope, title, "the draft step record")}`; none without a draft, and `RunStateError`
    for one fr cannot read, whose findings would be lost. What it says of their state is no
    fix check's, so nothing of it is taken."""
    import yaml

    from fr.record.model import record_path
    from fr.run.review_return import owned_id_grammars

    unit = key.split("/")
    step, item = unit[-1], ("/".join(unit[:2]) if unit[0] == "phase" else None)
    path = record_path(root, state.run, step, item)
    why = ""
    items: object = None
    try:
        data = yaml.safe_load(path.read_text())
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
        why = str(e)
    else:
        items = data.get("journal") if isinstance(data, dict) else data
        if items is not None and not isinstance(data, dict):
            why = "it is no mapping"
        elif items is not None and not isinstance(items, list):
            why = "its `journal` is no list"
    if why:
        raise RunStateError(
            f"{key}: refused — fr cannot read everything this review's agents returned, and the "
            f"draft step record {path}, which stands in for it, cannot be read either: {why}. "
            "Correct the file, or remove it when it holds no finding, then run this again."
        )
    assert items is None or isinstance(items, list)
    grammars = owned_id_grammars(target)
    return {
        str(i["id"]): (
            str(i.get("review_scope") or ""),
            str(i.get("title") or ""),
            "the draft step record",
        )
        for i in items or ()
        if isinstance(i, dict)
        and i.get("kind") == "finding"
        and not i.get("resolves")
        and any(g.match(str(i.get("id") or "")) for g in grammars)
    }
