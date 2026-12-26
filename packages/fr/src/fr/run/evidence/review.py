"""Who reviewed a unit, and whether the record matches what the reviewers returned (spec
2026-11-27-run-verdict R7).

Moved from `fr.commands.run_cmd` in slice 5: the `reviewer=historical` bound, the
separate-context reviewer check, and the reviewer-return check. Each refuses with
`RunRefusal`; a check that cannot observe notes its gate (`fr.run.unobserved`) and warns
through the caller's `warn`.

Engine code: no `typer`, no `rich` but `rich.markup`, no `fr.commands`
(`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import datetime as _dt
import os
import re
from collections.abc import Callable, Collection, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Literal, NoReturn

from rich.markup import escape

from fr.journal.model import JournalEntry
from fr.run import units
from fr.run.evidence import refusal
from fr.run.evidence.derived import derived_refusal_lines
from fr.run.evidence.target import EvidenceTarget
from fr.run.historical import HISTORICAL_REVIEWER
from fr.run.model import RunState, workflow_schema
from fr.run.steps import emitted_plan
from fr.run.unobserved import note_unobserved, why_unobservable
from fr.run.verdict import RunRefusal, Say, Warn

if TYPE_CHECKING:
    from fr.run.observed import ChildDispatch


def refuse_unboundable_historical(
    key: str, target: EvidenceTarget, offered: Mapping[str, str]
) -> None:
    """`reviewer=historical` where no bound can apply — or return. A flat unit
    (spec-review) is refused: its review must postdate the step, and adoption
    never leaves it open. A phase unit must name the `review` entry the bound
    is checked against."""
    if target.phase is None:
        raise RunRefusal(
            refusal(
                f"[red]{key}: refused — reviewer={HISTORICAL_REVIEWER} is accepted only on a "
                "phase review unit; a spec review must be done by a reviewer dispatched after "
                "the step opened.[/red]"
            )
        )
    if "review" not in offered:
        raise RunRefusal(
            refusal(
                f"[red]{key}: refused — reviewer={HISTORICAL_REVIEWER} needs --evidence "
                "review=<entry-id>, the journal review it stands on.[/red]"
            )
        )


def verify_historical_bound(
    key: str,
    repo_root: Path,
    state: RunState,
    *,
    target: EvidenceTarget,
    entry_id: str,
    entries: list[JournalEntry],
) -> None:
    """The review entry `entry_id` meets spec §D's bound for `target`'s phase
    — or `RunRefusal` naming the clause it fails."""
    from fr.run.historical import historical_review_refusal
    from fr.run.visual import VisualRefusedError, owed_for_unit

    assert target.phase is not None
    entry = next(e for e in entries if e.id == entry_id)  # `verify_review_entry` found it
    try:
        owed = owed_for_unit(
            repo_root, plan_rel=emitted_plan(state), phase=target.phase, spec_rel=None
        )
    except VisualRefusedError as e:
        raise RunRefusal(derived_refusal_lines(key, e.lines)) from None
    attempt = units.last_attempt(state, key)
    why = historical_review_refusal(
        state,
        target.phase,
        entry,
        owes_visual=bool(owed),
        review_key=key,
        review_dispatched=attempt.dispatched if attempt is not None else None,
    )
    if why is not None:
        raise RunRefusal(
            refusal(f"[red]{key}: refused — reviewer={HISTORICAL_REVIEWER}: {escape(why)}.[/red]")
        )


def verify_reviewer(
    key: str,
    agent_id: str,
    state: RunState,
    *,
    target: EvidenceTarget,
    opened: str | None,
    expected_agent: str | None = None,
    warn: Warn,
) -> None:
    """`agent_id` is a SEPARATE context that reviewed this phase — or `RunRefusal`.

    2026-09-21 debug journal C6 (operator decision: separate-context review).
    The `review=<entry-id>` gate proved an entry EXISTS; on the #497 run the
    orchestrator typed that entry itself, reviewing nothing — #430 one layer
    down. So a review also names the subagent that did it, and fr checks two
    things: it is not the agent that IMPLEMENTED this phase (a context marking
    its own work), and — where the transcript is readable — this session really
    dispatched it after the review unit opened. Unobservable: warned, recorded
    as claimed, never silently.

    A spec review (`target.phase is None`, 2026-09-24 spec §E) has no
    implementer to exclude — the spec's author is the orchestrator, which has
    no agent id and so can never pass the dispatch check. Dispatches are read
    through `fr.run.observed` — Claude Code's transcript, OpenCode's child
    sessions (once the super-fr plugin exports the run session); on Hermes, or
    wherever the session cannot be read, the id is recorded as claimed.
    When the step names its reviewer (`expected_agent`, spec-review's
    `super-fr:fr-spec-reviewer`), an observed dispatch of any OTHER agent type
    is refused (review p4-f2) — every spelling `agent_name` folds matches.
    """
    # Imported here: `fr.run.brief` imports the lens checks, which import this module.
    from fr.run.brief import PHASE_EXECUTOR_AGENT

    phase = target.phase
    if workflow_schema(state) == 2 and target.feature:
        from fr.run.staffing import independent

        independent(state, key, agent_id)
        holder = units.open_attempt(state.steps[state.cursor], key)
        if holder:
            expected_agent = holder.agent_type
    # The review unit's own holders are reviewers by construction: a reviewer
    # that claims the unit it reviews is not an implementer, and counting it
    # here would refuse the very reviewer the step dispatched.
    if phase is not None and agent_id in implementers(state, key, target):
        raise RunRefusal(
            refusal(
                f"[red]{key}: --evidence reviewer={agent_id} is the agent that IMPLEMENTED phase "
                f"{phase} — a review must come from a separate context, not the one whose work "
                "it judges. Dispatch a reviewer subagent and name its id.[/red]"
            )
        )
    # Through the session protocol (spec 2026-10-02-opencode-observe-2 §A):
    # the dispatch named by the id, among those since the review opened.
    dispatched = dispatches_since(opened)
    observed: ChildDispatch | Literal[False] | None = (
        None
        if dispatched is None
        else next((d for d in dispatched if d.agent_id == agent_id), False)
    )
    if observed and same_agent(observed.agent_type, PHASE_EXECUTOR_AGENT):
        # Review r1-11: a phase executor is an IMPLEMENTER by construction —
        # any phase's — so it is never the separate context a review needs.
        raise RunRefusal(
            refusal(
                f"[red]{key}: --evidence reviewer={agent_id} is a {PHASE_EXECUTOR_AGENT} "
                "dispatch — an implementer, not a reviewer. Dispatch a reviewer subagent.[/red]"
            )
        )
    if (
        observed
        and expected_agent is not None
        and not same_agent(observed.agent_type, expected_agent)
    ):
        raise RunRefusal(
            refusal(
                f"[red]{key}: --evidence reviewer={agent_id} is a {observed.agent_type!r} "
                f"dispatch — this step's reviewer is {expected_agent}. Dispatch that agent "
                "and name its id.[/red]"
            )
        )
    if observed is False:
        why = who_counts_refusal(_absent_case(agent_id, opened), agent_id, check=False)
        raise RunRefusal(
            refusal(
                f"[red]{key}: --evidence reviewer={agent_id} names no subagent this session "
                f"dispatched since the review opened at {opened}. The review must be done by "
                "a dispatched reviewer (a separate context), and named by the id its dispatch "
                f"returned. {escape(why)}[/red]"
            )
        )
    first = (observed.first_started or observed.started) if observed else None
    opened_at = _parse(opened)
    if observed and first is not None and opened_at is not None and first < opened_at:
        # OpenCode records a resume as another dispatch of the same child (spec
        # 2026-12-batch-review-convergence R11): its first dispatch decides.
        why = who_counts_refusal(
            "resumed-review", agent_id, check=False, detail=f" (at {first.isoformat()})"
        )
        raise RunRefusal(refusal(f"[red]{key}: --evidence reviewer={escape(why)}[/red]"))
    if observed is None:
        note_unobserved("reviewer")
        warn(
            Say(
                f"[yellow]{key}: could not verify reviewer {agent_id!r} — "
                f"{why_unobservable('subagent dispatches')}; recorded as claimed, unverified "
                "(evidence: unobserved=reviewer).[/yellow]",
                soft_wrap=True,
            )
        )


def _parse(stamp: str | None) -> _dt.datetime | None:
    from fr.run.telemetry import parse_timestamp

    return parse_timestamp(stamp) if stamp else None


def _absent_case(agent_id: str, opened: str | None) -> WhoCase:
    """Why `agent_id` is no dispatch since the review opened (R13): this session never
    dispatched it, or it was dispatched before and gave no new answer, or answered again,
    resumed (which a whole review never counts)."""
    from fr.run.observed import observed_session

    view = observed_session(os.environ)
    everyone = view.dispatches(_dt.datetime(1970, 1, 1, tzinfo=_dt.UTC)) if view else None
    if view is None or everyone is None or all(d.agent_id != agent_id for d in everyone):
        return "never"
    start = _parse(opened)
    answered = view.answers(agent_id, start) if start is not None else None
    return "resumed-review" if answered else "stale"


def implementers(state: RunState, key: str, target: EvidenceTarget) -> set[str]:
    """The agents that wrote what `key` reviews: every holder of the phase's other units, or
    for the debug review the holders of its `debug` step. The review unit's own holders are
    reviewers by construction. One reading, for a reviewer and a checker (R10)."""
    phase = target.phase
    if phase is None:
        if target.scope != "debug":
            return set()
        # A debug restart moves the step that wrote the earlier fix to `reshape_history`.
        stages = (state.steps, *(h.steps for h in state.reshape_history or ()))
        return {
            a.agent
            for steps in stages
            if "debug" in steps
            for a in units.attempts(steps["debug"], "step/debug")
            if a.agent
        }
    return {
        a.agent
        for owner, record in state.steps.items()
        for unit_key in units.unit_keys(record)
        if (unit_key == f"phase/{phase}" or unit_key.startswith(f"phase/{phase}/"))
        and (owner, unit_key) != (state.cursor, key)
        for a in units.attempts(record, unit_key)
        if a.agent_type is not None and a.agent is not None
    }


WhoCase = Literal[
    "never",
    "stale",
    "other-commit",
    "unreadable-resume",
    "resumed-review",
    "implementer",
    "not-a-reviewer",
    "busy",
    "wrote",
]


def who_counts_refusal(case: WhoCase, agent: str, *, check: bool, detail: str = "") -> str:
    """THE refusal of an agent offered as a reviewer or found as a checker (spec
    2026-12-batch-review-convergence R10 to R13), one sentence per case and the step that
    follows it. The first four are R13's: never dispatched, dispatched before and silent
    since, answered about another commit, a resume this harness cannot read."""
    who = "checker" if check else "reviewer"
    fresh = f"Dispatch a fresh {who} with the brief and name the id its dispatch returned."
    if case == "never":
        return f"{agent}: this session never dispatched that agent. {fresh}"
    if case == "stale":
        then = "the round" if check else "the review"
        return f"{agent}: it was dispatched before {then} opened and gave no new answer since. " + (
            "Send it the round's brief and wait for its answer, or dispatch a fresh checker."
            if check
            else fresh
        )
    if case == "other-commit":
        return (
            f"{agent}: it answered, but about another commit ({detail}). Give it the round's "
            "brief again (`fr run fix-check` prints it) and wait for its new answer."
        )
    if case == "unreadable-resume":
        return (
            f"{agent}: it was resumed, and fr cannot read a resumed agent's answer on "
            f"{detail or 'this harness'}. Dispatch a fresh checker: there, only a fresh agent "
            "counts."
        )
    if case == "resumed-review":
        return (
            f"{agent}: it was first dispatched before this review opened{detail}, and a whole "
            "review needs a fresh reviewer, first dispatched after it opened, on every "
            f"harness. {fresh}"
        )
    if case == "implementer":
        return (
            f"{agent}: it wrote what is reviewed (the phase's implementer, a phase executor or "
            f"an agent sent to write the fix), and never checks it. {fresh}"
        )
    if case == "not-a-reviewer":
        return (
            f"{agent}: it was resumed, and only a first reviewer or an earlier checker of this "
            f"review may be resumed to check a fix (never an agent sent to write it: one "
            f"first dispatched after the review's first finding came back counts as that). "
            f"{detail}{fresh}"
        )
    if case == "wrote":
        return (
            f"{agent}: it was resumed, and between the review and the opening of the round it "
            f"made {detail}, so it may have written the fix. {fresh}"
        )
    return (
        f"{agent}: it did something between its last answer as reviewer or checker and the "
        f"opening of the round, so it may have written the fix. {fresh}"
    )


def who_counts(harness: str | None, *, check: bool) -> str:
    """What a review or fix-check brief says, before the dispatch, about who counts (R11)."""
    from fr.run.observed import RESUME_READABLE

    review = (
        "Who counts: a whole review needs a fresh reviewer, first dispatched after the review "
        "opened, on every harness; a resumed agent never counts as its reviewer."
    )
    if harness is None or harness == "hermes":
        checks = (
            f"fr cannot read a checker's return on {harness or 'this harness'}, so no fix "
            "check is accepted here: changed code needs a whole new review."
        )
    elif harness in RESUME_READABLE:
        checks = (
            "A fix check counts a fresh agent dispatched after the round opened, or a first "
            "reviewer or earlier checker of this review resumed after it opened, that did "
            "nothing since its last answer and only read files and ran read-only commands since "
            "the review opened (after a test run, a script or an edit it counts no more: "
            "dispatch a fresh agent); never the phase's implementer, a phase executor or an "
            "agent sent to write the fix."
        )
    else:
        checks = (
            "A fix check counts only a fresh agent dispatched after the round opened: fr "
            f"cannot read a resumed agent's answer on {harness}. Never the phase's "
            "implementer, a phase executor or an agent sent to write the fix."
        )
    return checks if check else f"{review} {checks}"


def same_agent(observed: str | None, expected: str) -> bool:
    """`observed` is `expected`, in any spelling `fr.run.observed.agent_name`
    folds: plugin-qualified or bare (`super-fr:fr-spec-reviewer` /
    `fr-spec-reviewer`), and OpenCode's tiered name (`fr-spec-reviewer-hard`)."""
    from fr.run.observed import agent_name

    if observed is None:
        return False
    return agent_name(observed) == agent_name(expected)


def check_returned_findings(
    key: str,
    entries: list[JournalEntry],
    target: EvidenceTarget,
    since: str | None,
    reviewer: str | None,
    *,
    warn: Warn,
) -> None:
    """Every finding a reviewer RETURNED is a finding of `target`'s journal
    with the reviewer's own scope tag — or `RunRefusal` (spec
    2026-10-02-opencode-observe-2 §E, R7; spec 2026-11-29-batch-ci-evidence-truth
    R8, R9).

    The id grammar comes from the target (`fr.run.review_return.id_grammar_for`):
    a phase review's `p<N>-r<k>`, matched against plan-journal findings for phase
    N or later; the debug review's `d-r<k>` and a spec review's `s<k>`, matched
    against findings with no phase in the debug or spec journal created at or
    after the step opened (`since`), so an earlier attempt's `s1` never matches a
    re-run's. The feature target (the lens review) is `_lenses_witness`'s, never
    this check's.

    A child dispatched since the review opened is a reviewer of this unit when
    it is the one the record names (`reviewer`), or when its return carries a
    ```review-findings fence; each owes a well-formed block (`none` when it
    raised nothing). Any other child — a helper dispatched while receiving the
    review — owes nothing. The journal may hold MORE findings than the blocks
    (the orchestrator's own), never fewer — but not under the reviewers' own ids:
    a finding journaled since the step opened in this review's grammar that no
    block returned is refused (spec 2026-12-01-run-leftovers-phase R1a), so the
    orchestrator's notes take ids outside the reviewer grammars. Where fr cannot
    read the session, or the named reviewer's return, the check is noted
    `unobserved=reviewer-return` and warned, never silently skipped."""
    from fr.run.check_block import has_check
    from fr.run.review_return import (
        FENCE,
        ReviewFindingsBlockError,
        id_grammar_for,
        last_block,
        owned_id_grammars,
        parse_review_findings,
        unreturned_problem,
    )

    id_re, id_hint = id_grammar_for(target)
    phase = target.phase
    dispatched = dispatches_since(since)
    if dispatched is None:
        who = "the phase reviewers" if phase is not None else "the reviewers"
        return_unobserved(key, who, why_unobservable("subagent returns"), warn=warn)
        return
    problems: list[str] = []
    returned: dict[str, tuple[str, str]] = {}  # id -> (scope, reviewer)
    unreadable = noted = malformed = False
    earlier = earlier_answers(since, dispatched)
    for d in dispatched:
        named = reviewer is not None and d.agent_id == reviewer
        # A reviewer resumed to check a fix answered again (spec
        # 2026-12-batch-review-convergence R12): what it returned before still counts.
        before = earlier.get(d.agent_id, [])
        if before is None:
            unreadable = True
        for text in before or ():
            try:
                kept = parse_review_findings(text, id_re=id_re, id_hint=id_hint) or []
            except ReviewFindingsBlockError:
                kept = []
            for fid, scope, _summary in kept:
                returned.setdefault(fid, (scope, d.agent_id))
        # What an earlier check raised in a block fr cannot parse is not lost.
        for text in standing_checks([*(before or ()), d.returned or ""]):
            if text == d.returned:
                continue  # judged below
            try:
                parse_review_findings(text, id_re=id_re, id_hint=id_hint)
            except ReviewFindingsBlockError as e:
                problems.append(f"{d.agent_id}: {e}")
                malformed = True
        if (
            named
            and before is not None
            and has_check(d.returned or "")
            and all(has_check(t) or last_block(t, FENCE) is None for t in before)
        ):
            problems.append(
                f"reviewer {d.agent_id} only checked a fix, and a check reads no more than "
                "that change — name the agent that reviewed the whole, or dispatch a fresh "
                "reviewer"
            )
        if d.returned is None:
            unreadable = True
            if named:
                noted = True
                return_unobserved(
                    key, f"reviewer {d.agent_id}", "its return is not readable yet", warn=warn
                )
            continue
        try:
            rows = parse_review_findings(d.returned, id_re=id_re, id_hint=id_hint)
        except ReviewFindingsBlockError as e:
            # An unnamed child whose block is well-formed in ANOTHER target's grammar
            # reviewed something else (a phase, the fix, the spec): not this review's.
            if not named and not has_check(d.returned) and _foreign_block(d.returned, id_re):
                warn(
                    Say(
                        f"[yellow]{key}: child {d.agent_id} returned a review-findings "
                        "block that uses another review's ids; it was not checked against "
                        "this journal.[/yellow]",
                        soft_wrap=True,
                    )
                )
                continue
            problems.append(f"{d.agent_id}: {e}")
            malformed = True  # refused below; its re-dispatch is judged afresh
            continue
        if rows is None:
            if named:
                malformed = True
                problems.append(
                    f"reviewer {d.agent_id} returned no review-findings block — its return "
                    "must end with one (`none` when it raised nothing)"
                )
            continue
        for fid, scope, _summary in rows:
            if fid in returned and returned[fid][1] == d.agent_id:
                continue
            if fid in returned:
                letters = (
                    " — give each reviewer its own letter (p<N>a-r<k>, p<N>b-r<k>)"
                    if phase is not None
                    else " — one reviewer per id: a later reviewer numbers on after the "
                    "highest id already in the journal"
                )
                problems.append(
                    f"{fid} is returned by both {returned[fid][1]} and {d.agent_id}{letters}"
                )
                continue
            returned[fid] = (scope, d.agent_id)
    owned = owned_id_grammars(target)
    minted = unreturned_since(
        entries, lambda fid: any(rx.match(fid) for rx in owned), since, returned
    )
    if minted and not unreadable and not malformed:
        problems.append(unreturned_problem(minted, "this review's reviewers"))
    elif minted and unreadable and not noted:
        return_unobserved(
            key,
            "a child dispatched since the review opened",
            "its return is not readable",
            warn=warn,
        )
    journaled = _journaled_findings(entries, target, since)
    missing = [fid for fid in returned if fid not in journaled]
    if missing:
        where = (
            f"the plan journal against phase {phase} or later"
            if phase is not None
            else f"the {target.scope} journal as a finding created since the step opened"
        )
        problems.append(
            f"returned finding(s) not in {where}: "
            + ", ".join(f"{fid} (reviewer {returned[fid][1]})" for fid in missing)
            + " — journal each under its id with the reviewer's tag "
            "(`fr journal add --kind finding --id <id> --review-scope in|out ...`)"
        )
    for fid, (scope, by) in returned.items():
        entry = journaled.get(fid)
        if entry is not None and entry.review_scope != scope:
            problems.append(
                f"{fid} is journaled with review_scope {entry.review_scope} but {by} "
                f"tagged it {scope} — keep the reviewer's tag; reclassify by resolving it "
                "out-of-scope"
            )
    if problems:
        return_refusal(
            key,
            problems,
            "Journal every returned finding under its id with the reviewer's tag, or "
            "re-dispatch a reviewer whose return is malformed; never edit a return.",
        )


def _journaled_findings(
    entries: list[JournalEntry], target: EvidenceTarget, since: str | None
) -> dict[str, JournalEntry]:
    """The findings a returned id may name, by id. A phase: phase N OR LATER
    (review p2-r3) — the manifest files a finding that belongs to a later phase
    against THAT phase, where it gates that review. A spec or debug review:
    findings with no phase created at or after `since`, the rule
    `verify_review_entry` applies to the review entry itself."""
    findings = [e for e in entries if e.kind == "finding" and e.resolves is None]
    phase = target.phase
    if phase is not None:
        return {e.id: e for e in findings if e.phase is not None and e.phase >= phase}
    return {e.id: e for e in created_since(findings, since) if e.phase is None}


def created_since(entries: list[JournalEntry], since: str | None) -> list[JournalEntry]:
    """The entries created at or after `since` (to the second); none without a `since`."""
    from fr.journal.model import journal_stamp_as_utc
    from fr.run.telemetry import parse_timestamp

    opened = parse_timestamp(since) if since else None
    if opened is None:
        return []
    floor = opened.replace(microsecond=0)
    kept: list[JournalEntry] = []
    for e in entries:
        created = parse_timestamp(journal_stamp_as_utc(e.created))
        if created is not None and created >= floor:
            kept.append(e)
    return kept


def unreturned_since(
    entries: list[JournalEntry],
    owns: Callable[[str], object],
    since: str | None,
    returned: Collection[str],
) -> list[str]:
    """The reverse direction of the reviewer-return check (spec
    2026-12-01-run-leftovers-phase R1a): findings journaled since the step opened
    whose id is in the step's own grammar (`owns`) and that no observed block
    returned. A finding already resolved `refuted` is the cure, so it is not
    listed."""
    from fr.journal.model import effective_finding_states

    states = effective_finding_states(entries)
    findings = [e for e in entries if e.kind == "finding" and e.resolves is None]
    return [
        e.id
        for e in created_since(findings, since)
        if owns(e.id) and e.id not in returned and states.get(e.id) != "refuted"
    ]


def _foreign_block(text: str, own: re.Pattern[str]) -> bool:
    """Whether *text*'s block parses under a review grammar other than *own* (phase,
    debug, spec): the return of a reviewer of another target."""
    from fr.run.review_return import (
        DEBUG_FINDING_ID_RE,
        FINDING_ID_RE,
        SPEC_FINDING_ID_RE,
        ReviewFindingsBlockError,
        parse_review_findings,
    )

    for grammar in (FINDING_ID_RE, DEBUG_FINDING_ID_RE, SPEC_FINDING_ID_RE):
        if grammar is own:
            continue
        try:
            if parse_review_findings(text, id_re=grammar):
                return True
        except ReviewFindingsBlockError:
            continue
    return False


def standing_checks(texts: list[str]) -> list[str]:
    """Of one agent's answers, oldest first, those that check a fix: the newest per round, for
    a checker sent back to a round answers it again. One whose block fr cannot parse names no
    round; the next check supersedes it."""
    from fr.run.check_block import FixCheckBlockError, has_check, parse_fix_check

    standing: dict[tuple[str, str] | None, str] = {}
    for text in texts:
        if not has_check(text):
            continue
        try:
            block = parse_fix_check(text)
        except FixCheckBlockError:
            block = None
        standing.pop(None, None)
        standing[(block.start[:7], block.end[:7]) if block is not None else None] = text
    return list(standing.values())


def earlier_answers(
    since: str | None, dispatched: list[ChildDispatch] | None
) -> dict[str, list[str] | None]:
    """Each child's answers since `since` before its last one (`returned`), where the session
    can be read: a reviewer resumed to check a fix answered more than once. None for a child
    whose own transcript cannot be read."""
    from fr.run.observed import observed_session
    from fr.run.telemetry import parse_timestamp

    start = parse_timestamp(since) if since is not None else None
    view = observed_session(os.environ) if start is not None and dispatched else None
    if view is None or start is None:
        return {}
    found: dict[str, list[str] | None] = {}
    for d in dispatched or ():
        answers = view.answers(d.agent_id, start)
        if answers is None:
            found[d.agent_id] = None
        elif len(answers) > 1:
            found[d.agent_id] = [a.text for a in answers[:-1]]
    return found


def dispatches_since(since: str | None) -> list[ChildDispatch] | None:
    """The subagents this session dispatched since `since`, or None where fr cannot
    read the session. The one dispatch walk the reviewer check and both
    reviewer-return checks read."""
    from fr.run.observed import observed_session
    from fr.run.telemetry import parse_timestamp

    start = parse_timestamp(since) if since is not None else None
    view = observed_session(os.environ) if start is not None else None
    return view.dispatches(start) if view is not None and start is not None else None


def return_unobserved(key: str, who: str, why: str, *, warn: Warn) -> None:
    """A reviewer-return check skipped: warned and noted, never silent (§E)."""
    note_unobserved("reviewer-return")
    warn(
        Say(
            f"[yellow]{key}: could not read what {who} returned — {why}; the record is "
            "taken as claimed (evidence: unobserved=reviewer-return).[/yellow]",
            soft_wrap=True,
        )
    )


def return_refusal(
    key: str,
    problems: list[str],
    remedy: str,
    *,
    who: str = "the phase reviewers",
    bulleted: bool = False,
) -> NoReturn:
    """THE refusal of the reviewer-return checks (spec
    2026-10-02-opencode-observe-2 §E, 2026-11-12-review-lenses R10): the unit
    (its step and phase), every problem — each naming its reviewer and ids — on
    its own line, then what to do, as one `RunRefusal`. `bulleted` lines arrive formatted."""
    raise RunRefusal(
        derived_refusal_lines(
            key,
            [
                f"refused — the review record does not match what {who} returned:",
                *(problems if bulleted else [f"- {p}" for p in problems]),
                remedy,
            ],
        )
    )
