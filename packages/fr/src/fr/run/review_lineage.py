"""A finding keeps its identity when a held review is issued again (spec
2026-12-batch-review-convergence R14 to R16).

- **Ids are never used twice (R14).** `taken` counts the review's journal and everything the
  reviewers and checkers of the unit returned, in this attempt and in abandoned ones;
  `next_free` gives the next number of each series, and `reused` refuses a returned id that
  an earlier finding of the unit already holds.
- **Abandoning keeps what was found (R15).** `keep` reads what the agents of each abandoned
  attempt returned and holds a journal entry for each finding the journal lacks: `fixed` when
  a fix check said so, else `open`. Where fr cannot read the returns, the draft step record
  stands in, all open, and fr says so. The entries are written with the cursor that closes the
  attempt, in one go (`fr.run.writes.save_run_state_noted`).
- **A finding that comes back is one finding (R16).** A reissued review's brief lists the
  earlier findings (`earlier_lines`); its reviewer answers each open one, fixed in a
  `prior-findings` block or still there as a new id ending `(same as <id>)`. `answer_problems`
  refuses what the resolve may not take; `fr.journal.model.superseded` folds the pair.

Engine code: no `typer`, no `rich`, no `fr.commands` (`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import re
import sys
from collections.abc import Collection, Iterable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from fr.git import GitUnavailableError
from fr.run import fix_check
from fr.run.model import Attempt, RunState, RunStateError, Ticket

if TYPE_CHECKING:
    from fr.journal.model import JournalEntry
    from fr.run.checkers import Returned
    from fr.run.evidence.target import EvidenceTarget


# --- R14: the next free id, and an id used twice --------------------------------------


def journal(root: Path, state: RunState, target: EvidenceTarget) -> list[JournalEntry]:
    """The review's own journal as this command leaves it: what is on disk, and what an
    abandon in this command holds for it (`fr.run.writes.held_entries`)."""
    from fr.run.writes import held_entries

    try:
        entries = fix_check.journal_of(root, state, target)
    except RunStateError:
        entries = []  # a debug journal nobody wrote yet holds nothing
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
        ids.update(found.findings if found is not None else ())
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


def earlier_ids(
    entries: list[JournalEntry],
    earlier: Iterable[Returned | None],
    since: str | None,
) -> set[str]:
    """The ids of the unit that are not this attempt's: those the agents of `earlier`
    attempts returned before this attempt was issued at `since` (an earlier attempt's reading
    also sees the agents dispatched after it), and those of findings journaled before."""
    from fr.journal.model import journal_stamp_as_utc
    from fr.run.telemetry import parse_timestamp

    opened = parse_timestamp(since) if since else None
    if opened is None:
        return set()
    ids = {
        f.id
        for found in earlier
        if found is not None
        for f in found.findings.values()
        if f.at < opened
    }
    floor = opened.replace(microsecond=0)
    for e in entries:
        created = parse_timestamp(journal_stamp_as_utc(e.created))
        if e.kind == "finding" and e.resolves is None and created is not None and created < floor:
            ids.add(e.id)
    return ids


def reused(
    state: RunState | None,
    key: str,
    target: EvidenceTarget,
    returned: Returned,
    entries: list[JournalEntry],
    env: Mapping[str, str] | None = None,
) -> list[str]:
    """R14's refusal: each id this attempt's agents returned that an earlier finding of the
    unit holds, with the id to return it under instead. A new reviewer that numbers from 1
    again is never taken for the finding an earlier one returned, marked or not."""
    if state is None or target.scope == "spec":
        return []
    held = fix_check.attempts_since_done(state, state.cursor, key)
    if not held:
        return []
    *before, current = held
    old = earlier_ids(
        entries, (r for _a, r in returns(state, key, before, target, env)), current.dispatched
    )
    used = {*old, *returned.findings, *(e.id for e in entries)}
    lines: list[str] = []
    for fid in sorted(f for f in returned.findings if f in old):
        found = returned.findings[fid]
        series = fid.rstrip("0123456789")
        again = f"{series}{_after(series, used)}"
        used.add(again)
        lines.append(
            f"{fid} is the id of an earlier finding of this review, and an id is never used "
            f"twice: send {found.agent} back to return its finding under {again}, the next free "
            f"id, ending its summary with `(same as {fid})` when it is that finding come back"
        )
    return lines


# --- R16: what became of the earlier findings ----------------------------------------------


def _attempts(state: RunState, owner: str, key: str) -> tuple[list[Attempt], Attempt | None]:
    """`(earlier, current)`: the unit's closed attempts since its last completed one, and its
    open one."""
    held = fix_check.attempts_since_done(state, owner, key)
    current = next((a for a in reversed(held) if a.outcome is None), None)
    return [a for a in held if a is not current], current


def earlier_findings(
    state: RunState,
    owner: str,
    key: str,
    target: EvidenceTarget,
    entries: list[JournalEntry],
    env: Mapping[str, str] | None = None,
) -> list[JournalEntry]:
    """The findings of the unit's earlier attempts in the review's journal and grammar: what
    an abandoned review returned, kept by `keep`. Empty for a review issued the first time."""
    from fr.journal.model import journal_stamp_as_utc
    from fr.run.review_return import owned_id_grammars
    from fr.run.telemetry import parse_timestamp

    earlier, current = _attempts(state, owner, key)
    if not earlier:
        return []
    since = current.dispatched if current is not None else None
    ids = earlier_ids([], (r for _a, r in returns(state, key, earlier, target, env)), since)
    first = parse_timestamp(earlier[0].dispatched)
    until = parse_timestamp(since) if since else None
    grammars = owned_id_grammars(target)

    def kept(e: JournalEntry) -> bool:
        created = parse_timestamp(journal_stamp_as_utc(e.created))
        if created is None or first is None or created < first.replace(microsecond=0):
            return False
        return until is None or created < until.replace(microsecond=0)

    return [
        e
        for e in entries
        if e.kind == "finding"
        and e.resolves is None
        and any(g.match(e.id) for g in grammars)
        and (e.id in ids or kept(e))
    ]


def kept_ids(
    state: RunState | None, key: str, target: EvidenceTarget, entries: list[JournalEntry]
) -> set[str]:
    """The ids of the unit's earlier findings (`earlier_findings`): an abandoned review's
    agents returned them, so no reviewer of this attempt owes them a block."""
    if state is None or target.scope == "spec":
        return set()
    return {e.id for e in earlier_findings(state, state.cursor, key, target, entries)}


def earlier_lines(entries: list[JournalEntry], earlier: list[JournalEntry]) -> list[str]:
    """What a reissued review's brief says of its earlier findings (R16), each line of findings
    once, as its newest; nothing for a review issued the first time."""
    from fr.journal.model import effective_finding_states, superseded

    gone = superseded(entries)
    shown = [e for e in earlier if e.id not in gone]
    if not shown:
        return []
    states = effective_finding_states(entries)
    return [
        "This review was issued before. Its earlier findings, with their states:",
        *(f"- {e.id} [{states.get(e.id, e.state)}] {e.title}" for e in shown),
        "Answer each open one. Fixed: a line `<id> | fixed | <evidence>` in a fenced "
        "prior-findings block. Still there, or come back: a finding under a new id whose "
        "summary ends `(same as <id>)`. fr refuses the resolve while an open one has neither.",
    ]


def answer_problems(
    state: RunState | None,
    key: str,
    target: EvidenceTarget,
    returned: Returned | None,
    entries: list[JournalEntry],
    env: Mapping[str, str] | None = None,
) -> list[str]:
    """R16's refusals at the resolve of a review: a link (`same-as`) the reviewer did not
    return, or that the journal leaves out, or to no earlier finding of this journal; any link
    where the return cannot be read; an earlier open finding that no reviewer answered; and an
    earlier finding recorded fixed that neither a reviewer nor a fix check says is."""
    from fr.journal.model import effective_finding_states, journal_stamp_as_utc
    from fr.run.review_return import (
        ReviewFindingsBlockError,
        parse_prior_findings,
        same_as_of,
    )
    from fr.run.telemetry import parse_timestamp

    if state is None or target.scope == "spec":
        return []
    earlier, current = _attempts(state, state.cursor, key)
    since = current.dispatched if current is not None else None
    opened = parse_timestamp(since) if since else None
    if opened is None:
        return []
    floor = opened.replace(microsecond=0)
    ours = [
        e
        for e in entries
        if (created := parse_timestamp(journal_stamp_as_utc(e.created))) is not None
        and created >= floor
    ]
    problems: list[str] = []
    findings = returned.findings if returned is not None else {}
    for e in ours:
        if e.kind == "finding" and e.same_as is not None:
            said = findings.get(e.id)
            if said is None or (said.agent in (returned.unread if returned else ())):
                problems.append(
                    f"{e.id} is journaled as the same as {e.same_as}, and fr cannot read a return "
                    "that says so: a link counts only as the reviewer returned it"
                )
            elif same_as_of(said.summary) != e.same_as:
                problems.append(
                    f"{e.id} is journaled as the same as {e.same_as}, which {said.agent} did not "
                    "return: keep the reviewer's words"
                )
    old = earlier_ids(entries, (r for _a, r in returns(state, key, earlier, target, env)), since)
    finding_ids = {e.id for e in entries if e.kind == "finding" and e.resolves is None}
    journaled = {e.id: e for e in entries if e.kind == "finding" and e.resolves is None}
    for fid, said in findings.items():
        link = same_as_of(said.summary)
        if link is None:
            continue
        if link == fid or link not in finding_ids or link not in old:
            why = "itself" if link == fid else f"{link}, no earlier finding of this journal"
            problems.append(f"{fid} ({said.agent}) says it is the same as {why}: no such link")
        elif fid in journaled and journaled[fid].same_as != link:
            problems.append(
                f"{fid} is the same as {link}, as {said.agent} returned it, and the journal "
                f"leaves that out: journal it with `same_as: {link}`"
            )
    prior: dict[str, str] = {}
    for agent in returned.agents if returned is not None else ():
        try:
            prior |= parse_prior_findings(agent.review or "") or {}
        except ReviewFindingsBlockError as e:
            problems.append(f"{agent.agent}: {e}")
    if not earlier:
        return problems
    from fr.journal.model import superseded

    states = effective_finding_states(entries)
    pending = earlier_findings(state, state.cursor, key, target, entries, env)
    checked = fix_check.answers_of(current.ticket) if current and current.ticket else {}
    linked = {same_as_of(f.summary) for f in findings.values()} | set(superseded(entries))
    for fid, _evidence in prior.items():
        if fid not in {p.id for p in pending}:
            problems.append(
                f"the prior-findings block names {fid}, no earlier finding of this review"
            )
        elif states.get(fid) != "fixed":
            problems.append(f"{fid}: a reviewer says it is fixed: record it fixed")
    for old_one in pending:
        fid = old_one.id
        if states.get(fid) == "open" and fid not in prior and fid not in linked:
            problems.append(
                f"{fid} is an earlier finding of this review and still open, and no reviewer "
                f"answered it: a prior-findings line `{fid} | fixed | <evidence>`, or a new "
                f"finding ending `(same as {fid})`"
            )
        fixed_now = any(
            r.resolves == fid and r.state == "fixed" for r in ours if r.kind == "finding"
        )
        if fixed_now and fid not in prior and checked.get(fid) != "fixed":
            problems.append(
                f"{fid} is recorded fixed, and only a reviewer's prior-findings line or a fix "
                "check says that of an earlier finding"
            )
    return problems


# --- R15: an abandoned review keeps what was found ---------------------------------------


def keep(
    root: Path,
    state: RunState,
    owner: str,
    key: str,
    attempts: Iterable[Attempt | None],
    env: Mapping[str, str] | None = None,
) -> None:
    """Hold, for the write that closes `attempts` of the review `key`, a journal entry for
    each finding their agents returned that the review's journal lacks (R15). Nothing already
    recorded changes, and holding twice adds nothing twice. Says on stderr when a return
    cannot be read and the draft step record stands in."""
    from fr.journal.model import JournalEntry, journal_now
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
        known = {e.id for e in journal(root, state, target)}
        found = fix_check.returned_findings(state, key, attempt, target, env)
        rows = {
            f.id: (f.scope, f.summary, f.agent) for f in (found.findings.values() if found else ())
        }
        checked = fix_check.answers_of(_settled(root, state, key, attempt, env))
        answers = {fid: a for fid, a in checked.items() if fid in rows}  # never a draft's
        if found is None or found.unread:
            drafted = _drafted(root, state, key, target)
            lost = ", ".join(found.unread) if found is not None else "this review's agents"
            print(
                f"{key}: fr cannot read what {lost} returned; the findings of the draft step "
                f"record are kept as open ({', '.join(sorted(drafted)) or 'none'})",
                file=sys.stderr,
            )
            rows |= {fid: row for fid, row in drafted.items() if fid not in rows}
        stamp = journal_now()
        entries = [
            JournalEntry(
                kind="finding",
                scope=scope,  # type: ignore[arg-type]
                id=fid,
                created=stamp,
                phase=target.phase,
                title=" ".join(summary.split()) or fid,
                body=f"Returned by {agent} to a review that was abandoned (ticket "
                f"{ticket.id[:12]}); kept by fr at the abandon.",
                state="fixed" if answers.get(fid) == "fixed" else "open",
                review_scope=tag if tag in ("in", "out") else None,  # type: ignore[arg-type]
            )
            for fid, (tag, summary, agent) in sorted(rows.items())
            if fid not in known
        ]
        hold_entries(path, slug, entries)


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
    `{id: (scope, title, "the draft step record")}`. What it says of their state is no fix
    check's, so nothing of it is taken."""
    import yaml

    from fr.record.model import record_path
    from fr.run.review_return import owned_id_grammars

    unit = key.split("/")
    step, item = unit[-1], ("/".join(unit[:2]) if unit[0] == "phase" else None)
    try:
        data = yaml.safe_load(record_path(root, state.run, step, item).read_text())
    except OSError, yaml.YAMLError:
        return {}
    grammars = owned_id_grammars(target)
    items = data.get("journal") if isinstance(data, dict) else None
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
