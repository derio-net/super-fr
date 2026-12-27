"""The feature's lens set, and the lens review's reviewers and returns (spec
2026-11-27-run-verdict R6, R7).

`lens_set_or_refuse` moved from `fr.commands.run_cmd` in slice 4, the lens reviewer and return
checks in slice 5. A lens set that cannot be computed is a `RunRefusal`, never an empty set in its
place. The reviewer checks refuse with `RunRefusal`; `lenses_witness` returns a `Verdict[str]`.

Engine code: no `typer`, no `rich` but `rich.markup`, no `fr.commands`
(`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import functools
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from rich.markup import escape

from fr.journal.model import JournalEntry, effective_finding_states
from fr.run import units
from fr.run.checkers import rounds_of
from fr.run.evidence.derived import derived_refusal_lines
from fr.run.evidence.journals import is_lens_finding, plan_journal_path
from fr.run.evidence.review import (
    lost_sessions,
    return_refusal,
    return_unobserved,
    returned_since,
    send_back,
    unreturned_since,
    verify_reviewer,
)
from fr.run.evidence.target import EvidenceTarget
from fr.run.model import Attempt, RunState
from fr.run.unobserved import why_unobservable
from fr.run.verdict import RunRefusal, Say, Verdict, Warn
from fr.workflow.model import Step

if TYPE_CHECKING:
    from fr.lenses.accumulate import LensSet
    from fr.run.checkers import AgentReturn


def lens_set_or_refuse(key: str, repo_root: Path, state: RunState) -> LensSet:
    """The feature's lens set (`fr.lenses.accumulate.lens_set`), or a refusal naming
    why it cannot be told. Never an empty set in place of an error."""
    from fr.lenses.accumulate import lens_set
    from fr.lenses.model import LensError

    try:
        return lens_set(repo_root, state)
    except LensError as e:
        raise RunRefusal(
            (
                Say(
                    f"[red]{key}: refused — the feature's lens set cannot be computed: "
                    f"{escape(str(e))}. Nothing was written.[/red]",
                    soft_wrap=True,
                ),
            )
        ) from e


def owed_on(step: Step, lenses: LensSet | None) -> list[str]:
    """What `step` owes: its evidence, less `review`/`reviewer` on a lens review
    whose set is empty (R11, `fr.lenses.review.owed_evidence`)."""
    from fr.lenses.review import owed_evidence

    return owed_evidence(step.evidence, lenses.ids) if lenses is not None else list(step.evidence)


def lens_lines(repo_root: Path, lenses: LensSet, lens_id: str) -> list[str]:
    """What a refusal over `lens_id` prints (R10): its title, instruction text, why
    it is in the set, and the return rule: the brief for the reviewer still owed."""
    from fr.lenses.review import lens_review_rule, why_line

    entry = next(e for e in lenses.lenses if e.lens == lens_id)
    found = lenses.definitions.get(lens_id)
    lines = [f"lens {lens_id}" + (f": {found.title}" if found is not None else "")]
    lines.append(f"  in the set because: {why_line(entry)}")
    if found is not None:
        lines.extend(f"  {line}" for line in found.brief.strip().splitlines())
    lines.extend(f"  {line}" for line in lens_review_rule(lens_id).splitlines())
    return lines


def verify_lens_reviewers(
    key: str,
    value: str,
    state: RunState,
    lenses: LensSet,
    repo_root: Path,
    *,
    target: EvidenceTarget,
    opened: str | None,
    warn: Warn,
) -> dict[str, str]:
    """The lens review's `reviewer` map, `<lens>=<dispatch-id>,...`, checked
    against the set computed at this resolve — or `RunRefusal` (R10). Each id is then
    verified as a phase reviewer's is (`verify_reviewer`)."""
    hint = (
        "on the lens review, --evidence reviewer= is a map, one <lens>=<dispatch-id> per "
        "lens in the feature's set, comma-separated"
    )
    named: dict[str, str] = {}
    problems: list[str] = []
    for pair in value.split(","):
        lens_id, sep, agent = (part.strip() for part in pair.partition("="))
        if not sep or not lens_id or not agent:
            problems.append(f"{pair.strip()!r} is not <lens>=<dispatch-id>: {hint}")
            continue
        if lens_id in named:
            problems.append(f"lens {lens_id} is named twice")
            continue
        named[lens_id] = agent
    unknown = [lid for lid in named if lid not in lenses.ids]
    if unknown:
        problems.append(
            f"{', '.join(unknown)} not in this feature's lens set ({', '.join(lenses.ids)})"
            if lenses.ids
            else f"{', '.join(unknown)} not in this feature's lens set, which is empty"
        )
    by_agent: dict[str, list[str]] = {}
    for lens_id, agent in named.items():
        by_agent.setdefault(agent, []).append(lens_id)
    for agent, lens_ids in by_agent.items():
        if len(lens_ids) > 1:
            problems.append(
                f"{agent} is named for two lenses ({', '.join(lens_ids)}) — one reviewer "
                "per lens, each given only its own lens"
            )
    owed = [lid for lid in lenses.ids if lid not in named]
    lines = [f"- {p}" for p in problems]
    for lens_id in owed:
        lines.append(f"- lens {lens_id} has no reviewer named for it; dispatch one with:")
        lines.extend(f"    {line}" for line in lens_lines(repo_root, lenses, lens_id))
    if lines:
        raise RunRefusal(
            derived_refusal_lines(
                key, ["refused — the lens reviewers named do not cover the lens set:", *lines]
            )
        )
    for agent in named.values():
        verify_reviewer(key, agent, state, target=target, opened=opened, warn=warn)
    return named


def _review_text(said: AgentReturn) -> str:
    """A lens reviewer's review: its last answer that carries a review-lens block, never one
    that checks a fix (spec 2026-12-batch-review-convergence R12); empty when it only checked
    one."""
    from fr.lenses.review import ReviewLensBlockError, parse_review_lens

    reviews = [text for text, _at in said.reviews]
    for text in reversed(reviews):
        try:
            if parse_review_lens(text) is not None:
                return text
        except ReviewLensBlockError:
            return text
    return reviews[-1] if reviews else ""


def _journal_problems(
    rows: list[tuple[str, str, str]], journaled: Mapping[str, JournalEntry]
) -> list[str]:
    """What the plan journal does not hold of the findings `rows` name, each `(id, scope, who
    returned it)`: a missing one, or one under another scope."""
    problems: list[str] = []
    for agent in dict.fromkeys(who for _fid, _scope, who in rows):
        absent = [fid for fid, _s, who in rows if who == agent and fid not in journaled]
        if absent:
            problems.append(
                f"returned finding(s) not in the plan journal: {', '.join(absent)} (reviewer "
                f"{agent}) — journal each under its id with the reviewer's tag, global "
                "(`fr journal add --kind finding --id <id> --global --review-scope in|out ...`)"
            )
    for fid, scope, agent in rows:
        entry = journaled.get(fid)
        if entry is not None and entry.review_scope != scope:
            problems.append(
                f"{fid} is journaled with review_scope {entry.review_scope} but {agent} "
                f"tagged it {scope} — keep the reviewer's tag; reclassify by resolving it "
                "out-of-scope"
            )
    return problems


def lenses_witness(
    key: str,
    repo_root: Path,
    lenses: LensSet,
    entries: list[JournalEntry],
    reviewers: Mapping[str, str] | None,
    since: str | None,
    state: RunState | None = None,
) -> Verdict[str]:
    """The derived `lenses` evidence (R11): per lens the number of changed files its
    reviewer examined, or `unobserved`, and the findings it raised —
    `security=2:l-security-r1;tests=5:none` — or `none` for an empty set. A refusal of
    the returns carries the warnings printed before it. A fix may have emptied the set: what
    was returned before it is still the review's (spec 2026-12-batch-review-convergence R5)."""
    attempt = units.last_attempt(state, key) if state is not None else None
    if not lenses.lenses and not rounds_of(attempt):
        from fr.run.review_lineage import lineage

        target = EvidenceTarget("plan", None, feature=True)
        # The findings of a review issued again are answered also when no lens is left (R16).
        if state is None or not lineage(state, state.cursor, key, target, entries).findings:
            return Verdict("none")
    assert reviewers is not None or not lenses.lenses  # owed while the set is non-empty
    warnings: list[Say] = []
    try:
        seen = check_lens_returns(
            key,
            repo_root,
            lenses,
            entries,
            reviewers or {},
            since,
            state=state,
            warn=warnings.append,
        )
    except RunRefusal as r:
        return Verdict(None, refusal=r.lines, exit_code=r.exit_code, warnings=tuple(warnings))
    witness = ";".join(
        f"{lens_id}={count}:{','.join(ids) or 'none'}" for lens_id, (count, ids) in seen.items()
    )
    return Verdict(witness or "none", warnings=tuple(warnings))


def _seen_earlier(
    repo_root: Path, lenses: LensSet, attempt: Attempt | None, files: list[str]
) -> list[str]:
    """`files` less those the feature had changed at a commit this review was issued over or
    checked: a fix since may have deleted or renamed what its reviewer read (spec
    2026-12-batch-review-convergence R1). A commit git no longer holds takes nothing off."""
    from fr.git import GitUnavailableError, git_answer
    from fr.proportionality import feature_diff

    ticket = attempt.ticket if attempt is not None else None
    if ticket is None:
        return files
    heads = [ticket.product_head, *(r.end for r in rounds_of(attempt))]
    for head in reversed(dict.fromkeys(heads)):
        if not files:
            break
        if lenses.merge_base is None:
            listed = git_answer(repo_root, "ls-tree", "-r", "-z", "--name-only", head)
            there = set(listed.stdout.split("\0")) if listed.returncode == 0 else set()
        else:
            try:
                there = {c.path for c in feature_diff(repo_root, lenses.merge_base, head)}
            except GitUnavailableError:
                continue
        files = [f for f in files if f not in there]
    return files


def check_lens_returns(
    key: str,
    repo_root: Path,
    lenses: LensSet,
    entries: list[JournalEntry],
    reviewers: Mapping[str, str],
    since: str | None,
    *,
    state: RunState | None = None,
    warn: Warn,
) -> dict[str, tuple[str, list[str]]]:
    """Each lens reviewer's return matches its lens, the feature's diff and the
    plan journal — or `RunRefusal` (R9, R10). Per lens, `(files examined | unobserved,
    finding ids)`; where a return cannot be read the ids come from the journal and
    the check is noted `unobserved=reviewer-return`. In a review that went through a fix
    check, what any of its agents returned must be in the journal too, whichever session it
    ran in, and one id names one finding."""
    from fr.lenses.review import (
        LENS_ID_HINT,
        ReviewLensBlockError,
        lens_finding_ids,
        parse_review_lens,
    )
    from fr.run.review_lineage import Lineage, answer_problems, lineage, reused_ids
    from fr.run.review_return import (
        ReviewFindingsBlockError,
        parse_review_findings,
        unreturned_problem,
    )

    target = EvidenceTarget("plan", None, feature=True)
    journaled = {
        e.id: e
        for e in entries
        if e.kind == "finding" and e.resolves is None and is_lens_finding(e.id)
    }
    line = lineage(state, state.cursor, key, target, entries) if state else Lineage()
    returned, views = returned_since(key, target, since, state, line.held())
    if returned is None:
        return_unobserved(
            key, "the lens reviewers", why_unobservable("subagent returns"), warn=warn
        )
    attempt = units.last_attempt(state, key) if state is not None else None
    changed = set(lenses.changed) if lenses.changed is not None else None
    seen: dict[str, tuple[str, list[str]]] = {}
    problems: dict[str, list[str]] = {}
    for lens_id in lenses.ids:
        agent = reviewers[lens_id]
        mine = lens_finding_ids(lens_id)
        said = returned.of(agent) if returned is not None else None
        if returned is None or said is None or not said.texts:
            if returned is not None:
                return_unobserved(
                    key, f"reviewer {agent}", "its return is not readable yet", warn=warn
                )
            seen[lens_id] = ("unobserved", [fid for fid in journaled if mine.match(fid)])
            continue
        mine_problems = problems.setdefault(lens_id, [])
        text = _review_text(said)
        try:
            block = parse_review_lens(text)
        except ReviewLensBlockError as e:
            mine_problems.append(f"{agent}: {e}")
            block = None
        else:
            if block is None:
                mine_problems.append(
                    f"reviewer {agent} returned no review-lens block — its return must end "
                    f"with one naming lens {lens_id} and the changed files it examined"
                )
        if block is not None and block[0] != lens_id:
            mine_problems.append(
                f"reviewer {agent} was named for lens {lens_id}, and its review-lens block "
                f"names lens {block[0]}"
            )
        elif block is not None and changed is not None:
            outside = [f for f in block[1] if f not in changed]
            outside = _seen_earlier(repo_root, lenses, attempt, outside)
            if outside:
                mine_problems.append(
                    f"reviewer {agent} examined {', '.join(outside)}, which the feature "
                    "did not change — name the changed files you read"
                )
        elif block is not None:
            missing = [f for f in block[1] if f not in tracked_files(repo_root)]
            missing = _seen_earlier(repo_root, lenses, attempt, missing)
            if missing:
                mine_problems.append(
                    f"reviewer {agent} examined {', '.join(missing)}, which is not a "
                    "tracked file of this checkout"
                )
        try:
            # Sent back for one block, it need not give the other once more.
            rows = parse_review_findings(
                said.review or text,
                id_re=lens_finding_ids(lens_id),
                id_hint=f"{LENS_ID_HINT} for lens {lens_id} (l-{lens_id}-r<k>)",
            )
        except ReviewFindingsBlockError as e:
            mine_problems.append(f"{agent}: {e}")
            rows = None
        else:
            if rows is None:
                mine_problems.append(
                    f"reviewer {agent} returned no review-findings block — its return must "
                    "end with one (`none` when it raised nothing)"
                )
        ids = [fid for fid, _scope, _summary in rows or ()]
        if rows is not None:
            # An abandoned review's reviewers returned the earlier ones.
            kept = {e.id for e in line.findings}
            minted = unreturned_since(entries, mine.match, since, {*ids, *returned.findings, *kept})
            if minted and said.lost:
                return_unobserved(
                    key, f"reviewer {agent}", "its transcript cannot be read", warn=warn
                )
            elif minted:
                mine_problems.append(unreturned_problem(minted, f"the lens {lens_id} reviewer"))
        mine_problems += _journal_problems([(f, s, agent) for f, s, _t in rows or ()], journaled)
        count = str(len(block[1])) if block is not None else "0"
        seen[lens_id] = (count, ids)
    from_checks: list[str] = []
    if returned is not None and returned.rounds:
        # A fix check covers all lenses at once, and may raise a finding of any (R5, R9).
        if lost := lost_sessions(views):
            return_unobserved(key, lost, "it cannot be read here", warn=warn)
        named = {fid for _count, ids in seen.values() for fid in ids}
        rest = [(f.id, f.scope, f.agent) for f in returned.findings.values() if f.id not in named]
        from_checks = [
            *(send_back(state, block) for block in returned.broken if block.check is not None),
            *_journal_problems(rest, journaled),
        ]
    if returned is not None:
        clashes = None if returned.rounds else ()
        from_checks += reused_ids(line, returned, entries, clashes)
    unanswered = answer_problems(line, returned, entries)
    from_checks += unanswered
    if unanswered and not lenses.ids and state is not None:
        from_checks.append(_no_lens_left(repo_root, state, line.findings, entries))
    if from_checks or any(problems.values()):
        lines = [f"- {p}" for p in from_checks]
        for lens_id, found in problems.items():
            if not found:
                continue
            lines.extend(f"- {p}" for p in found)
            lines.extend(f"    {line}" for line in lens_lines(repo_root, lenses, lens_id))
        return_refusal(
            key,
            lines,
            "Journal every returned finding under its id with the reviewer's tag, or "
            "re-dispatch a lens reviewer whose return is malformed; never edit a return.",
            who="the lens reviewers",
            bulleted=True,
        )
    return seen


def _no_lens_left(
    repo_root: Path,
    state: RunState,
    earlier: Sequence[JournalEntry],
    entries: list[JournalEntry],
) -> str:
    """What leads on when the feature's lens set is empty and an earlier finding still needs a
    reviewer's answer: the lens that raised it is added again (another effective one when the
    repo has it no more), and its reviewer's brief lists the finding."""
    import shlex

    from fr.lenses.resolve import effective_lenses
    from fr.lenses.review import lens_of

    states = effective_finding_states(entries)
    left = [e.id for e in earlier if states.get(e.id) in ("open", "fixed")] or [earlier[0].id]
    effective = effective_lenses(repo_root)
    lens = next((x for x in map(lens_of, left) if x in effective), min(effective, default=""))
    slug, _path = plan_journal_path(state, repo_root)
    title = shlex.quote(f"{', '.join(left)}: an earlier finding that needs a reviewer's answer")
    return (
        "no lens is left in this feature's set, so no reviewer reads the earlier findings. Add "
        f"one (`fr journal add --scope plan --slug {slug} --global --kind lens --lens {lens} "
        f"--title {title}`), then print its reviewer's brief (`fr run advance {state.run} "
        "--redispatch`). Or resolve each finding `refuted`, with the reasoning, when it is wrong"
    )


@functools.cache
def tracked_files(repo_root: Path) -> frozenset[str]:
    """The paths git tracks in this checkout: what a lens reviewer may name where
    there is no remote and so no diff (review l-security-r2: `is_file()` accepted
    `../` paths and untracked files)."""
    from fr.git import git_answer

    listed = git_answer(repo_root, "ls-files", "-z")
    return frozenset(listed.stdout.split("\0")) - {""} if listed.returncode == 0 else frozenset()
