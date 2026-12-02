"""The generated leftovers phase (spec 2026-12-01-run-leftovers-phase R6–R9, R11–R13).

A grouped `for_each: phase` step about to complete while the run's journals hold
leftovers (`fr.journal.model.leftover_ids`) does not complete: fr appends one agentic
phase carrying them (R8), writes the plan-journal marker (R7) and reopens each carried
finding in its own journal (R9), so the fix moves it `open` → `fixed` with no operator.
The group then dispatches the new phase like any planned one. Above the budget (R11,
`fr.proportionality.size_figures` against 2× the estimate) fr asks the operator once
(R12): `Grow` generates the phase, `Hand off` files ONE follow-up issue (R13).

Every write is remembered before it lands and noted for the calling command's one
commit (`fr.run.writes`), so a refused resolve restores every byte. Engine code: no
`typer`, no console, no `fr.commands` (`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from fr.journal.leftovers import (
    DIGEST_PREFIX,
    LEFTOVERS_MARKERS,
    names_id,
    phase_digest,
    qualified_id,
    reopen_id,
)
from fr.journal.model import (
    JournalEntry,
    JournalScope,
    append_journal_entry,
    journal_now,
    journal_path,
    leftover_ids,
    parse_journal,
    resolution_entry,
)
from fr.run.model import RunState
from fr.run.verdict import RunRefusal, Say
from fr.run.writes import note_record_write, remember

if TYPE_CHECKING:
    from fr.ghclient import GhClient
    from fr.git_policy.ask import RemoteWriteRequest
    from fr.plan_ops import TaskSpec
    from fr.workflow.model import Step, WorkflowManifest

Kind = Literal["phase", "lens"]

MARKERS: dict[Kind, str] = LEFTOVERS_MARKERS  # type: ignore[assignment]
"""The plan-journal decision fr writes once per kind (R7)."""

GROW, HAND_OFF = "Grow", "Hand off"


@dataclass(frozen=True)
class Carried:
    """One leftover a generated phase carries, in its own journal."""

    scope: JournalScope
    slug: str
    id: str
    title: str
    body: str

    @property
    def qid(self) -> str:
        return qualified_id(self.scope, self.slug, self.id)


@dataclass(frozen=True)
class Complete:
    """Nothing to carry, or this kind's marker already exists (R7): the group completes."""


@dataclass(frozen=True)
class Generate:
    carried: tuple[Carried, ...]
    notes: tuple[Say, ...] = ()


@dataclass(frozen=True)
class HandOff:
    carried: tuple[Carried, ...]
    notes: tuple[Say, ...] = ()


@dataclass(frozen=True)
class Ask:
    """R12: the operator chooses; the command that reached the decision refuses."""

    request_id: str
    question: str
    options: tuple[str, str]
    record_line: str
    why: str

    def refusal(self) -> RunRefusal:
        lines = [
            f"refused: the run's own leftovers would grow it past its budget ({self.why}). "
            f"fr asks the operator once: request {self.request_id}.",
            "  Ask the operator, with your harness's question tool, putting the request id "
            "in the question:",
            f"    {self.question}",
            f"  Offer exactly these two options: {self.options[0]!r} and {self.options[1]!r}.",
            "  Record the answer as the decision's title, then run this command again:",
            f"    {self.record_line}",
        ]
        return RunRefusal(tuple(_say(line) for line in lines), 2)


Decision = Complete | Generate | HandOff | Ask


@dataclass(frozen=True)
class GroupOutcome:
    """The generated phase's number (None: the group completes), and lines to print."""

    phase: int | None = None
    says: tuple[Say, ...] = field(default_factory=tuple)


def _say(text: str) -> Say:
    return Say(text, markup=False, soft_wrap=True)


def _refused(text: str) -> RunRefusal:
    return RunRefusal((_say(text),), 2)


# ── collect ─────────────────────────────────────────────────────────────────


def _journals(repo_root: Path, state: RunState) -> list[tuple[str, str, list[JournalEntry]]]:
    """The run's spec and plan journals, strictly read (a journal that does not parse
    refuses, naming it, as `deliver`'s gates do)."""
    from fr.record.pr_body import run_journals
    from fr.run.deliver import gate_journals

    return [
        (scope, slug, entries)
        for scope, slug, entries in gate_journals(lambda: run_journals(repo_root, state))
        if scope in ("spec", "plan")
    ]


def collect(repo_root: Path, state: RunState, kind: Kind) -> list[Carried]:
    """The leftovers a phase of *kind* would carry: every leftover of the run's spec and
    plan journals (`phase`), or the lens review's (`lens`)."""
    from fr.run.evidence.journals import is_lens_finding

    out: list[Carried] = []
    for scope, slug, entries in _journals(repo_root, state):
        by_id = {e.id: e for e in entries if e.kind == "finding" and e.resolves is None}
        for fid in leftover_ids(entries):
            if kind == "lens" and not is_lens_finding(fid):
                continue
            e = by_id.get(fid)
            title, body = (e.title, e.body) if e is not None else (fid, "")
            out.append(Carried(scope, slug, fid, title, body))  # type: ignore[arg-type]
    return out


def _plan_rel(state: RunState) -> str:
    from fr.run.steps import emitted_plan

    plan_rel = emitted_plan(state)
    if plan_rel is None:  # pragma: no cover — a grouped phase step needs a plan
        raise _refused("refused: the run has recorded no plan yet")
    return plan_rel


# ── decide ──────────────────────────────────────────────────────────────────


def decide(
    repo_root: Path, state: RunState, kind: Kind = "phase", *, env: Mapping[str, str] | None = None
) -> Decision:
    """R6, R7, R11–R13: complete, generate, hand off, or ask."""
    carried = tuple(collect(repo_root, state, kind))
    if not carried:
        return Complete()
    plan_slug = Path(_plan_rel(state)).name
    plan_entries = [
        e for sc, g, es in _journals(repo_root, state) if (sc, g) == ("plan", plan_slug) for e in es
    ]
    if any(e.kind == "decision" and e.id == MARKERS[kind] for e in plan_entries):
        return Complete()
    git_dir, head = _git_dir_and_head(repo_root)
    from fr.git_policy import ask

    request = ask.stored(git_dir, "leftovers", _request_key(state, kind))
    if request is not None:
        chosen = _recorded_choice(repo_root, request, env)
        if chosen is not None:
            title, notes = chosen
            return Generate(carried, notes) if title == GROW else HandOff(carried, notes)
    over = _over_budget(repo_root, state)
    if over is None:
        return Generate(carried)
    if request is None:
        request = _new_request(repo_root, state, head)
        ask.save(git_dir, request, _request_key(state, kind))
    return _ask(request, carried, over)


def _request_key(state: RunState, kind: Kind) -> str:
    """Where this run's request for *kind* is kept in the git dir (`ask.save`)."""
    return f"{state.branch}--{MARKERS[kind]}"


def _consume(repo_root: Path, state: RunState, kind: Kind) -> None:
    """Forget the request once its decision was acted on (as `git_policy.ask.consume`
    does after the write it approved): a later ask is a new request."""
    from fr.git_policy import ask

    git_dir, _head = _git_dir_and_head(repo_root)
    ask.consume(git_dir, "leftovers", _request_key(state, kind))


def _git_dir_and_head(repo_root: Path) -> tuple[Path, str]:
    from fr.git import git_answer

    git_dir = git_answer(repo_root, "rev-parse", "--absolute-git-dir")
    head = git_answer(repo_root, "rev-parse", "HEAD")
    if git_dir.returncode != 0 or head.returncode != 0:
        raise _refused("refused: git could not name this checkout's git dir and HEAD")
    return Path(git_dir.stdout.strip()), head.stdout.strip()


def _over_budget(repo_root: Path, state: RunState) -> str | None:
    """None at or below 2× the estimate (R11); else why fr asks (above it, or unreadable)."""
    from fr.artifacts.paths import emitted_path
    from fr.parser import parse
    from fr.proportionality import SizeUnreadable, over_budget, size_figures

    try:
        plan = parse(emitted_path(repo_root, _plan_rel(state)))
    except Exception as e:  # noqa: BLE001 — an unreadable plan has no estimate to keep within
        return f"the plan cannot be read: {e}"
    figures = size_figures(repo_root, plan, None)
    if isinstance(figures, SizeUnreadable):
        return f"the size cannot be read: {figures.reason}"
    if figures.estimate is None:
        return f"{figures.changed} lines changed, and no phase declares `estimate_lines`"
    if not over_budget(figures):
        return None
    return (
        f"{figures.changed} lines changed, above the budget of 2× the estimate {figures.estimate}"
    )


def _new_request(repo_root: Path, state: RunState, head: str) -> RemoteWriteRequest:
    """The request whose answer is recorded in the run's spec journal (R12)."""
    from fr.git_policy.ask import RemoteWriteRequest, request_id

    slug = next((g for scope, g, _e in _journals(repo_root, state) if scope == "spec"), None)
    if slug is None:
        raise _refused("refused: the run has no spec journal to record the operator's choice in")
    rid = request_id("leftovers", state.branch, head)
    return RemoteWriteRequest("leftovers", rid, state.branch, head, journal_now(), "spec", slug)


def _ask(request: RemoteWriteRequest, carried: tuple[Carried, ...], why: str) -> Ask:
    rid = request.id
    return Ask(
        request_id=rid,
        question=(
            f"Request {rid}: this run's own review left {len(carried)} leftover(s) "
            f"({', '.join(c.qid for c in carried)}), and fixing them grows the run past its "
            f"budget ({why}). Grow the plan by one leftovers phase that fixes them, or hand "
            "them off as one follow-up issue?"
        ),
        options=(f"{GROW} {rid}", f"{HAND_OFF} {rid}"),
        record_line=(
            f"fr journal add --scope {request.scope} --slug {request.slug} --kind decision "
            f'--id {rid} --answered-by operator --title "<{GROW} or {HAND_OFF}>"'
        ),
        why=why,
    )


def _recorded_choice(
    repo_root: Path, request: RemoteWriteRequest, env: Mapping[str, str] | None
) -> tuple[str, tuple[Say, ...]] | None:
    """The operator's recorded `Grow` / `Hand off` for *request*, checked against the
    transcript where fr can read it (R12); None while nothing is recorded."""
    from fr.git_policy import ask
    from fr.journal.model import journal_stamp_as_utc

    path = journal_path(repo_root, request.scope, request.slug)
    try:
        entries = parse_journal(path.read_text())
    except FileNotFoundError:
        return None
    since = journal_stamp_as_utc(request.at)
    recorded = [  # the request's own id, or a superseding `<id>-<k>` after a change of mind
        (journal_stamp_as_utc(e.created), e.title.strip())
        for e in entries
        if e.kind == "decision"
        and names_id(e.id, request.id)
        and e.decided_by == "operator"
        and journal_stamp_as_utc(e.created) >= since
    ]
    if not recorded or max(recorded)[1] not in (GROW, HAND_OFF):
        return None  # only a choice made after the request counts; the newest wins
    title = max(recorded)[1]
    env = os.environ if env is None else env
    rounds = ask.answered_rounds_since(env, since)
    advisory = (
        _say(
            f"note: request {request.id}: fr cannot read the operator's answer here, so the "
            f"recorded {title!r} is taken as stated (advisory)."
        ),
    )
    if rounds is None:
        return title, advisory
    # Only the NEWEST round naming the id is judged (review p2-r1): an earlier answer
    # (a change of mind, a free-text reply before a re-ask) is what it replaced.
    asked = [r for r in rounds if any(request.id in q for q in r.question_texts)]
    said = ask.answers_to(asked[-1], request.id) if asked else None
    if said is not None:
        if ask.chose(said, request.id, title):
            return title, ()
        seen = next((a.strip() for a in said), "no answer")
        why = f"the operator's answer to it was {seen!r}, not {title + ' ' + request.id!r}"
    elif asked:  # readable, yet the answers do not pair with their questions
        why = "fr cannot tell which answer belongs to the question naming it"
    else:
        why = "the transcript shows no answered question naming it"
    raise _refused(
        f"refused: request {request.id} is recorded {title!r}, but {why}. Only the "
        "operator's exact choice decides; ask again with the request id in the question, "
        "and record the title it names."
    )


# ── generate ────────────────────────────────────────────────────────────────


def _write_entry(repo_root: Path, path: Path, slug: str, entry: JournalEntry) -> None:
    remember(path)
    append_journal_entry(path, slug, entry)
    note_record_write(repo_root, path)


def generate(
    repo_root: Path,
    state: RunState,
    carried: tuple[Carried, ...],
    kind: Kind,
    review: str | None = None,
) -> int:
    """Append the leftovers phase, the marker and the reopen records (R6–R9); returns the
    new phase's number. A lens marker names the lens *review* entry it follows (R10)."""
    from fr.artifacts.paths import emitted_path
    from fr.parser import parse
    from fr.plan_ops import PhaseSpec, phase_text
    from fr.types import PHASE_TIERS

    plan_dir = emitted_path(repo_root, _plan_rel(state))
    headers = [p.phase for p in parse(plan_dir).phases]
    agentic = [h for h in headers if h.tag != "manual"]
    number = max((h.number for h in headers), default=0) + 1
    tiers = [h.tier for h in agentic if h.tier is not None]
    files: list[str] = []
    for h in agentic:
        files += [f for f in h.files if f not in files]
    spec = PhaseSpec(
        number=number,
        title=(
            "Leftovers — the run's own findings, fixed in the run"
            if kind == "phase"
            else "Lens leftovers — the lens review's findings, fixed in the run"
        )
        + " (spec 2026-12-01-run-leftovers-phase)",
        depends_on=tuple(h.number for h in agentic),
        tasks=tuple(_task(number, i, c) for i, c in enumerate(carried, start=1)),
        tier=max(tiers, key=PHASE_TIERS.index) if tiers else None,
        files=tuple(files),
        estimate_lines=0,
    )
    path, text = plan_dir / f"{number:02d}.yaml", phase_text(spec)
    remember(path)
    path.write_text(text)
    note_record_write(repo_root, path)
    plan_slug = plan_dir.name
    plan_path = journal_path(repo_root, "plan", plan_slug)
    _write_entry(
        repo_root,
        plan_path,
        plan_slug,
        JournalEntry(
            kind="decision",
            scope="plan",
            id=MARKERS[kind],
            created=journal_now(),
            phase=number,
            title=f"phase {number} carries the run's {len(carried)} leftover(s)",
            body=f"Phase {number} carries:\n\n"
            + "\n".join(f"- {c.qid}" for c in carried)
            + (f"\n\nAfter the lens review {review}." if review else "")
            + f"\n\n{DIGEST_PREFIX}{phase_digest(text)}",
        ),
    )
    for c in carried:
        _reopen(repo_root, c, number)
    return number


def _task(number: int, n: int, c: Carried) -> TaskSpec:
    sid = f"P{number}.T{n}"
    resolve = (
        f"fr journal resolve --scope {c.scope} --slug {c.slug} --id {c.id} --state fixed "
        '--note "<what changed, and the test that pins it>"'
    )
    return {
        "number": n,
        "title": f"{c.qid} — {c.title}",
        "steps": [
            {"id": f"{sid}.S1", "text": f"RED: a test that fails while {c.qid} stands.\n\n"
             f"{c.body.strip() or c.title}"},
            {"id": f"{sid}.S2", "text": f"GREEN: fix it in this change, then {resolve}."},
            {"id": f"{sid}.S3", "text": "REFACTOR: clean what the fix touched; tests stay green."},
        ],
    }  # fmt: skip


def _entries_and_target(
    repo_root: Path, c: Carried
) -> tuple[Path, list[JournalEntry], JournalEntry]:
    path = journal_path(repo_root, c.scope, c.slug)
    entries = parse_journal(path.read_text())
    target = next(e for e in entries if e.id == c.id and e.resolves is None)
    return path, entries, target


def _reopen(repo_root: Path, c: Carried, number: int) -> None:
    """R9: an `open` resolution record naming the phase, in the finding's own journal."""
    path, entries, target = _entries_and_target(repo_root, c)
    record = resolution_entry(
        target=target,
        scope=c.scope,
        taken={e.id for e in entries},
        created=journal_now(),
        state="open",
        body=f"Reopened: carried to the leftovers phase {number}, which fixes it.",
        phase=number if c.scope == "plan" else None,
    )
    _write_entry(
        repo_root, path, c.slug, record.model_copy(update={"id": reopen_id(c.id, entries)})
    )


# ── hand off ────────────────────────────────────────────────────────────────


def _client(repo_root: Path) -> GhClient:
    from fr.hostclient import client_for

    return client_for(repo_root)


def hand_off(
    repo_root: Path,
    state: RunState,
    carried: list[Carried] | tuple[Carried, ...],
    kind: Kind,
    *,
    gh: GhClient | None = None,
) -> str | None:
    """R13: ONE follow-up issue listing every carried leftover, each then `deferred` to it
    with `answered_by=operator`; under `tracking: none`, `forge.issues: off` or
    `forge.labels: off` nothing is filed and each stands out of scope by the operator.
    Returns the issue's URL (None when nothing was filed)."""
    from fr.archive_followups import FOLLOW_UP_LABEL, existing_markers, marker_for, owed_identity
    from fr.services import ServicesError
    from fr.settings import ForgeQuietError, require_forge

    try:
        require_forge(repo_root, "issues", "labels")
    except ForgeQuietError as quiet:
        for c in carried:
            _close(repo_root, c, "out-of-scope", f"Handed off by the operator; {quiet}", None)
        return None
    except ServicesError as e:
        raise _refused(f"refused: cannot hand off the leftovers — {e}") from e
    repo, why = owed_identity(repo_root)
    if repo is None:
        raise _refused(f"refused: cannot hand off the leftovers — {why}")
    gh = gh if gh is not None else _client(repo_root)
    plan_slug = Path(_plan_rel(state)).name
    qid = qualified_id("plan", plan_slug, MARKERS[kind])
    lookup = existing_markers(gh, repo)
    if lookup.reason is not None:  # fail closed, as `file_open_ends` does (review p2-r2)
        raise _refused(
            f"refused: cannot hand off the leftovers — {lookup.reason}; fr cannot tell "
            "whether the follow-up issue already exists, so it files nothing. Retry."
        )
    url = lookup.found.get(qid)
    if url is None:
        labels = frozenset({FOLLOW_UP_LABEL})
        try:
            gh.ensure_labels(repo, [FOLLOW_UP_LABEL])
        except Exception:  # noqa: BLE001 — file without the label rather than not at all
            labels = frozenset()
        body = [
            f"The operator handed off run {state.run}'s leftovers: the run's own findings, "
            "which it would have fixed in a generated leftovers phase.",
            "",
        ]
        for c in carried:
            body += [f"- `{c.qid}` — {c.title}", "", f"  {c.body.strip() or c.title}", ""]
        body.append(marker_for(qid))
        try:
            url = gh.create_issue(
                repo,
                title=f"Leftovers of run {state.run}: {len(carried)} finding(s) handed off",
                body="\n".join(body),
                labels=labels,
            )
        except Exception as e:  # noqa: BLE001 — nothing was recorded; the operator retries
            raise _refused(f"refused: filing the hand-off issue failed ({e})") from e
    for c in carried:
        _close(repo_root, c, "deferred", f"Handed off by the operator as {url}.", url)
    return url


def _close(repo_root: Path, c: Carried, state: str, body: str, tracked_by: str | None) -> None:
    path, entries, target = _entries_and_target(repo_root, c)
    record = resolution_entry(
        target=target,
        scope=c.scope,
        taken={e.id for e in entries},
        created=journal_now(),
        state=state,
        body=body,
        phase=target.phase,
        tracked_by=tracked_by,
        answered_by="operator",
    )
    _write_entry(repo_root, path, c.slug, record)


# ── the carried findings of a generated phase (R9) ──────────────────────────


def carried_states(
    repo_root: Path, plan_rel: str, phase: int
) -> list[tuple[JournalScope, str, str, str]]:
    """`(scope, slug, id, effective state)` of each finding a marker names for *phase*,
    folded in its own journal: what the phase's review gate and `adopt` also count."""
    from fr.journal.model import effective_finding_states, resolve_journal_read_path

    plan_slug = Path(plan_rel).name
    try:
        entries = parse_journal(resolve_journal_read_path(repo_root, "plan", plan_slug).read_text())
    except FileNotFoundError:
        return []
    qids = [
        line.removeprefix("- ").strip()
        for e in entries
        if e.kind == "decision" and e.id in MARKERS.values() and e.phase == phase
        for line in e.body.splitlines()
        if line.startswith("- ")
    ]
    folded: dict[tuple[str, str], Mapping[str, str]] = {}
    out: list[tuple[JournalScope, str, str, str]] = []
    for qid in qids:
        scope, _, rest = qid.partition("/")
        slug, _, fid = rest.rpartition("/")
        if scope not in ("spec", "plan", "debug") or not slug:
            continue
        if (scope, slug) not in folded:
            path = resolve_journal_read_path(repo_root, scope, slug)  # type: ignore[arg-type]
            text = path.read_text() if path.is_file() else ""
            folded[(scope, slug)] = effective_finding_states(parse_journal(text))
        state = folded[(scope, slug)].get(fid)
        if state is not None:
            out.append((scope, slug, fid, state))  # type: ignore[arg-type]
    return out


# ── the group-completion hook (R6) ──────────────────────────────────────────


def kind_of(step: Step) -> Kind | None:
    """Which leftovers phase completing *step* may generate: `phase` for the grouped
    `for_each: phase` step (R6), `lens` for the step whose evidence derives `lenses`
    (R10), None for any other. Structural: no step id is named."""
    from fr.lenses.review import LENS_EVIDENCE

    if step.for_each == "phase":
        return "phase"
    return "lens" if LENS_EVIDENCE in step.evidence else None


def before_step_completes(
    repo_root: Path,
    state: RunState,
    step: Step,
    *,
    manifest: WorkflowManifest | None = None,
    env: Mapping[str, str] | None = None,
    gh: Callable[[], GhClient] | None = None,
) -> GroupOutcome:
    """The one leftovers decision before *step* completes (R6, R10): nothing for a step
    `kind_of` does not name; else `before_group_completes` for its kind.

    A lens step first asks the shape where its phase would return the run
    (`fr.run.steps.return_target`, the run's own *manifest* unless given) BEFORE anything
    is written (review p3-r1): with no grouped phase step before it, no lens leftovers
    phase can run, so fr generates nothing, asks nothing, hands nothing off, and the step
    completes; the leftovers stay in the journals for `deliver`'s run-leftovers gate (R4)."""
    from fr.run import units
    from fr.run.liveness import flat_unit_key

    kind = kind_of(step)
    if kind is None:
        return GroupOutcome()
    review = None
    if kind == "lens":
        from fr.run.steps import no_return_target, resolve_manifest_checked_schema, return_target

        shape = manifest or resolve_manifest_checked_schema(repo_root, state)
        if return_target(shape, step.id) is None:
            if not collect(repo_root, state, kind):
                return GroupOutcome()
            return GroupOutcome(
                None,
                (
                    _say(
                        f"leftovers: no lens leftovers phase — {no_return_target(state.workflow)}; "
                        "the leftovers stay in the journal, and `deliver` refuses them (R4)"
                    ),
                ),
            )
        if step.id in state.steps:
            review = units.evidence_of(state.steps[step.id], flat_unit_key(step.id)).get("review")
    return before_group_completes(repo_root, state, kind, env=env, gh=gh, review=review)


def before_group_completes(
    repo_root: Path,
    state: RunState,
    kind: Kind = "phase",
    *,
    env: Mapping[str, str] | None = None,
    gh: Callable[[], GhClient] | None = None,
    review: str | None = None,
) -> GroupOutcome:
    """Call before completing a grouped `for_each: phase` step (or the lens review, with
    *kind* `lens`): generates the leftovers phase (the group then dispatches it), hands
    the leftovers off, or raises the ask."""
    decision = decide(repo_root, state, kind, env=env)
    if isinstance(decision, Ask):
        raise decision.refusal()
    if isinstance(decision, Generate):
        number = generate(repo_root, state, decision.carried, kind, review)
        _consume(repo_root, state, kind)
        said = _say(
            f"leftovers: generated phase {number}, carrying "
            f"{', '.join(c.qid for c in decision.carried)} (each reopened) — "
            + (
                "the group dispatches it next"
                if kind == "phase"
                else "the run returns to its phase step, and the steps after it run again"
            )
        )
        return GroupOutcome(number, (*decision.notes, said))
    if isinstance(decision, HandOff):
        url = hand_off(repo_root, state, decision.carried, kind, gh=gh() if gh else None)
        _consume(repo_root, state, kind)
        where = (
            f"filed as {url}" if url else "nothing filed (no tracker); each stands by the operator"
        )
        said = _say(f"leftovers: handed off — {where}")
        return GroupOutcome(None, (*decision.notes, said))
    return GroupOutcome()


def after_generated(
    repo_root: Path, state: RunState, manifest: WorkflowManifest, step: Step, phase: int
) -> RunState:
    """The cursor once resolving *step* generated *phase*: a lens review returns the run
    to its phase step (R10, `fr.run.steps.return_to_phases`); a whole-group resolve
    records the earlier units done (`units_done_before`)."""
    if kind_of(step) == "lens":
        from fr.run.steps import return_to_phases

        return return_to_phases(state, manifest, step.id)
    return units_done_before(repo_root, state, step, phase)


def units_done_before(repo_root: Path, state: RunState, step: Step, phase: int) -> RunState:
    """A whole-group `resolve --state done` that generated *phase* (review p2-r3): the
    resolve said every earlier unit is done, so each expected unit of an earlier phase is
    recorded `done` (its attempts and evidence kept), and the group dispatches *phase*
    next rather than an earlier unit left `running` or `pending`."""
    from fr.run import units
    from fr.run.steps import expected_group_items, group_phases, with_step

    agentic, _manual = group_phases(repo_root, state)
    record = state.steps[step.id]
    items = units.unit_states(record)
    for key in expected_group_items(step, [n for n in agentic if n < phase]):
        items[key] = "done"
    return with_step(state, step.id, units.with_unit_states(record, items))
