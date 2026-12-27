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
