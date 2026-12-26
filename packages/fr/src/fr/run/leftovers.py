"""The generated leftovers phase (spec 2026-12-01-run-leftovers-phase R6–R9, R11–R13).

A grouped `for_each: phase` step about to complete while the run's journals hold
leftovers (`fr.journal.model.leftover_ids`) does not complete: fr appends one agentic
phase carrying them (R8), writes the plan-journal marker (R7) and reopens each carried
finding in its own journal (R9), so the fix moves it `open` → `fixed` with no operator.
The group then dispatches the new phase like any planned one. Above the budget (R11,
`fr.proportionality.size_figures` against 2× the estimate) fr asks the operator once
(R12): `Grow` generates the phase, `Hand off` files ONE follow-up issue (R13).

Every check and parse runs before the first write (review l-errors-r1), and every write
is remembered before it lands and noted for the calling command's one commit
(`fr.run.writes`), so a refused resolve restores every byte. Engine code: no `typer`,
no console, no `fr.commands` (`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts.paths import plan_id
from fr.journal.leftovers import (
    DIGEST_PREFIX,
    LEFTOVERS_MARKERS,
    Kind,
    is_marker,
    leftover_lines,
    leftover_task,
    marker_qids,
    names_id,
    parse_qualified_id,
    phase_digest,
    qualified_id,
    reopen_id,
)
from fr.journal.model import (
    JournalEntry,
    JournalParseError,
    JournalScope,
    append_journal_entry,
    effective_finding_states,
    journal_now,
    journal_write_path,
    leftover_ids,
    read_journal,
    resolution_entry,
)
from fr.run.model import RunState
from fr.run.verdict import RunRefusal, Say
from fr.run.writes import note_record_write, remember

if TYPE_CHECKING:
    from fr.ghclient import GhClient
    from fr.git_policy.ask import RemoteWriteRequest
    from fr.workflow.model import Step, WorkflowManifest

GROW, HAND_OFF = "Grow", "Hand off"

Journals = dict[tuple[str, str], list[JournalEntry]]
"""The run's spec and plan journals, read once per decision: `(scope, slug) -> entries`."""


@dataclass(frozen=True)
class Carried:
    """One finding a generated phase carries, in its own journal, with its effective
    state there (a leftover's is `out-of-scope`)."""

    scope: JournalScope
    slug: str
    id: str
    title: str
    body: str
    state: str = "out-of-scope"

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
            f"  fr checks the answer in the session. Where it cannot read one, only {GROW!r} is "
            "taken.",
        ]
        return RunRefusal(tuple(_say(line) for line in lines), 2)


Decision = Complete | Generate | HandOff | Ask


@dataclass(frozen=True)
class GroupOutcome:
    """The generated phase's number (None: the step completes), its kind, and lines to
    print."""

    phase: int | None = None
    says: tuple[Say, ...] = field(default_factory=tuple)
    kind: Kind = "phase"


def _say(text: str) -> Say:
    return Say(text, markup=False, soft_wrap=True)


def _refused(text: str) -> RunRefusal:
    return RunRefusal((_say(text),), 2)


# ── collect ─────────────────────────────────────────────────────────────────


def _journals(repo_root: Path, state: RunState) -> Journals:
    """The run's spec and plan journals, strictly read (a journal that does not parse
    refuses, naming it, as `deliver`'s gates do)."""
    from fr.record.pr_body import run_journals
    from fr.run.deliver import gate_journals

    return {
        (scope, slug): entries
        for scope, slug, entries in gate_journals(lambda: run_journals(repo_root, state))
        if scope in ("spec", "plan")
    }


def _collect(journals: Journals, kind: Kind) -> list[Carried]:
    from fr.run.evidence.journals import is_lens_finding

    out: list[Carried] = []
    for (scope, slug), entries in journals.items():
        by_id = {e.id: e for e in entries if e.kind == "finding" and e.resolves is None}
        for fid in leftover_ids(entries):
            if kind == "lens" and not is_lens_finding(fid):
                continue
            e = by_id.get(fid)
            title, body = (e.title, e.body) if e is not None else (fid, "")
            out.append(Carried(scope, slug, fid, title, body))  # type: ignore[arg-type]
    return out


def collect(repo_root: Path, state: RunState, kind: Kind) -> list[Carried]:
    """The leftovers a phase of *kind* would carry: every leftover of the run's spec and
    plan journals (`phase`), or the lens review's (`lens`)."""
    return _collect(_journals(repo_root, state), kind)


def _plan_rel(state: RunState) -> str:
    from fr.run.steps import emitted_plan

    plan_rel = emitted_plan(state)
    if plan_rel is None:  # pragma: no cover — a grouped phase step needs a plan
        raise _refused("refused: the run has recorded no plan yet")
    return plan_rel


def _marker(journals: Journals, state: RunState, kind: Kind) -> JournalEntry | None:
    plan = journals.get(("plan", Path(_plan_rel(state)).name), [])
    return next((e for e in plan if is_marker(e) and e.id == LEFTOVERS_MARKERS[kind]), None)


# ── decide ──────────────────────────────────────────────────────────────────


def decide(
    repo_root: Path, state: RunState, kind: Kind, *, env: Mapping[str, str] | None = None
) -> Decision:
    """R6, R7, R11–R13: complete, generate, hand off, or ask."""
    journals = _journals(repo_root, state)
    carried = tuple(_collect(journals, kind))
    if not carried:
        return Complete()
    marker = _marker(journals, state, kind)
    if marker is not None:
        _require_reopened(journals, marker)
        return Complete()
    git_dir, head = _git_dir_and_head(repo_root)
    from fr.git_policy import ask

    digest = carried_digest(carried)
    request = ask.stored(git_dir, "leftovers", _request_key(state, kind))
    if request is not None and not request.id.endswith(f"-{digest}"):
        request = None  # asked over another set: the operator never saw these (l-errors-r6)
    if request is not None:
        chosen = _recorded_choice(repo_root, request, env)
        if chosen is not None:
            title, notes = chosen
            return Generate(carried, notes) if title == GROW else HandOff(carried, notes)
    over = _over_budget(repo_root, state)
    if over is None:
        return Generate(carried)
    if request is None:
        request = _new_request(journals, state, head, digest)
        ask.save(git_dir, request, _request_key(state, kind))
    return _ask(request, carried, over, journals.get((request.scope, request.slug), []))


def carried_digest(carried: Sequence[Carried]) -> str:
    """The first 8 hex of sha256 over the sorted qualified ids: the set a request asks
    about. Its id ends in it, so a changed set is a new request (review l-errors-r6)."""
    joined = "\n".join(sorted(c.qid for c in carried))
    return hashlib.sha256(joined.encode()).hexdigest()[:8]


def _require_reopened(journals: Journals, marker: JournalEntry) -> None:
    """The marker exists, so `generate` ran; refuse while a finding it lists was never
    reopened (a generate that stopped between its writes, review l-errors-r1), naming
    each with its way out. A listed finding reopened once and out of scope again is a
    new leftover: `deliver`'s gate (R4) owns it."""
    lines: list[str] = []
    for qid in marker_qids(marker):
        parsed = parse_qualified_id(qid)
        entries = journals.get(parsed[:2]) if parsed is not None else None
        if parsed is None or entries is None:
            continue  # `carried_states` refuses an unreadable qid at the phase's review
        scope, slug, fid = parsed
        if fid in leftover_ids(entries) and reopen_id(fid, entries) == f"{fid}-reopen-1":
            lines += leftover_lines(scope, slug, entries, only=[fid])
    if lines:
        raise RunRefusal(
            (
                _say(
                    f"refused: the leftovers phase {marker.phase}'s marker lists finding(s) fr "
                    "never reopened (the generate that wrote it did not finish). Reopen each "
                    "and fix it in this change, then run this command again:"
                ),
                *(_say(f"  {line}") for line in lines),
            ),
            2,
        )


def _request_key(state: RunState, kind: Kind) -> str:
    """Where this run's request for *kind* is kept in the git dir (`ask.save`)."""
    return f"{state.branch}--{LEFTOVERS_MARKERS[kind]}"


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

    plan_rel = _plan_rel(state)
    try:
        plan = parse(emitted_path(repo_root, plan_rel))
    except Exception as e:  # noqa: BLE001 — an unreadable plan has no estimate to keep within
        return f"the plan {plan_rel} cannot be read ({type(e).__name__}: {e})"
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


def _new_request(journals: Journals, state: RunState, head: str, digest: str) -> RemoteWriteRequest:
    """The request whose answer is recorded in the run's spec journal (R12), its id bound
    to the carried set's *digest*."""
    from fr.git_policy.ask import RemoteWriteRequest, request_id

    slug = next((g for scope, g in journals if scope == "spec"), None)
    if slug is None:
        raise _refused("refused: the run has no spec journal to record the operator's choice in")
    rid = f"{request_id('leftovers', state.branch, head)}-{digest}"
    return RemoteWriteRequest("leftovers", rid, state.branch, head, journal_now(), "spec", slug)


def _record_line(request: RemoteWriteRequest, entries: Sequence[JournalEntry], title: str) -> str:
    """The command that records the choice, under an id the journal does not hold yet: the
    request's own, or `<id>-<k>` once a choice was recorded (`_recorded_choice` reads both)."""
    taken = {e.id for e in entries}
    free = request.id
    k = 2
    while free in taken:
        free, k = f"{request.id}-{k}", k + 1
    return (
        f"fr journal add --scope {request.scope} --slug {request.slug} --kind decision "
        f'--id {free} --answered-by operator --title "{title}"'
    )


def _ask(
    request: RemoteWriteRequest,
    carried: tuple[Carried, ...],
    why: str,
    entries: Sequence[JournalEntry],
) -> Ask:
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
        record_line=_record_line(request, entries, f"<{GROW} or {HAND_OFF}>"),
        why=why,
    )


def _recorded_choice(
    repo_root: Path, request: RemoteWriteRequest, env: Mapping[str, str] | None
) -> tuple[str, tuple[Say, ...]] | None:
    """The operator's recorded `Grow` / `Hand off` for *request*, checked against the
    transcript (R12); None while nothing is recorded. Where fr cannot read the transcript,
    `Grow` (it only adds work) is taken with an advisory line, and `Hand off` (it spends
    the operator's authority) is refused, as the git-policy approval refuses."""
    from fr.git_policy import ask
    from fr.journal.model import journal_stamp_as_utc

    assert request.scope != "run"  # `_new_request` records the choice in the spec journal
    try:
        entries, _ = read_journal(repo_root, request.scope, request.slug)
    except JournalParseError as e:
        raise _refused(f"refused: the journal {request.slug} does not parse ({e})") from e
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
    from fr.run.telemetry import MovedStoreError

    env = os.environ if env is None else env
    try:
        rounds = ask.answered_rounds_since(env, since)
    except MovedStoreError as e:
        raise _refused(f"refused: request {request.id} is recorded {title!r}, but {e}") from e
    if rounds is None:
        if title == HAND_OFF:
            raise _refused(
                f"refused: request {request.id} is recorded {HAND_OFF!r}, but fr cannot read "
                "the operator's answer here, so the operator's choice could not be verified. "
                "A hand-off closes the leftovers as the operator's, so it needs a harness fr "
                f"can read; {GROW!r} needs none. If the operator agrees to grow the plan, "
                "record that and run this command again: " + _record_line(request, entries, GROW)
            )
        return title, (
            _say(
                f"note: request {request.id}: fr cannot read the operator's answer here, so "
                f"the operator's authority for the recorded {title!r} is unverified (advisory: "
                "growing the plan only adds work)."
            ),
        )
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
        "and record the title it names: "
        + _record_line(request, entries, f"<{GROW} or {HAND_OFF}>")
    )


# ── resolve the carried findings ────────────────────────────────────────────

_Write = tuple[Path, str, JournalEntry]
"""`(journal path, slug, entry)`: one append, built before any is made."""


def _read_journal(repo_root: Path, scope: JournalScope, slug: str, qid: str) -> list[JournalEntry]:
    try:
        entries, path = read_journal(repo_root, scope, slug)
        if path is None:
            raise FileNotFoundError("there is none")
        return entries
    except (OSError, JournalParseError) as e:
        raise _refused(
            f"refused: the journal of the carried finding {qid} cannot be read "
            f"({type(e).__name__}: {e}); nothing was written"
        ) from e


def _resolutions(
    repo_root: Path,
    carried: Sequence[Carried],
    *,
    state: str,
    body: str,
    phase: int | None = None,
    tracked_by: str | None = None,
) -> list[_Write]:
    """One resolution record per carried finding, each in its own journal, every one
    built and checked before any is written. `open` is R9's reopen (an id of its own,
    naming *phase*); any other *state* is the operator's hand-off (R13). Refuses, naming
    the finding, when its journal or the finding cannot be read."""
    loaded: dict[tuple[str, str], list[JournalEntry]] = {}
    writes: list[_Write] = []
    reopen = state == "open"
    for c in carried:
        path = journal_write_path(repo_root, c.scope, c.slug)
        entries = loaded.setdefault(
            (c.scope, c.slug), _read_journal(repo_root, c.scope, c.slug, c.qid)
        )
        target = next(
            (e for e in entries if e.id == c.id and e.kind == "finding" and e.resolves is None),
            None,
        )
        if target is None:
            raise _refused(
                f"refused: the carried finding {c.qid} is not in its journal {path}; "
                "nothing was written"
            )
        try:
            record = resolution_entry(
                target=target,
                scope=c.scope,
                taken={e.id for e in entries},
                created=journal_now(),
                state=state,
                body=body,
                phase=(phase if c.scope == "plan" else None) if reopen else target.phase,
                tracked_by=tracked_by,
                answered_by=None if reopen else "operator",
            )
        except ValueError as e:
            raise _refused(f"refused: cannot resolve the carried finding {c.qid} ({e})") from e
        if reopen:
            record = record.model_copy(update={"id": reopen_id(c.id, entries)})
        entries.append(record)  # the next record of this journal sees its id taken
        writes.append((path, c.slug, record))
    return writes


def _write(repo_root: Path, writes: Sequence[_Write]) -> None:
    for path, slug, entry in writes:
        remember(path)
        append_journal_entry(path, slug, entry)
        note_record_write(repo_root, path)


# ── generate ────────────────────────────────────────────────────────────────


def generate(
    repo_root: Path,
    state: RunState,
    carried: tuple[Carried, ...],
    kind: Kind,
    review: str | None = None,
) -> int:
    """Append the leftovers phase, the marker and the reopen records (R6–R9); returns the
    new phase's number. A lens marker names the lens *review* entry it follows (R10).
    Every parse and check runs first: a refusal leaves nothing written."""
    from fr.artifacts.paths import emitted_path
    from fr.parser import parse
    from fr.plan_ops import PhaseSpec, phase_text
    from fr.types import PHASE_TIERS

    plan_rel = _plan_rel(state)
    plan_dir = emitted_path(repo_root, plan_rel)
    try:
        headers = [p.phase for p in parse(plan_dir).phases]
    except Exception as e:  # noqa: BLE001 — the parser raises many kinds; each is a refusal
        raise _refused(
            f"refused: cannot generate the leftovers phase: the plan {plan_rel} cannot be "
            f"read ({type(e).__name__}: {e}); nothing was written"
        ) from e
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
        tasks=tuple(
            leftover_task(number, i, c.qid, c.title, c.body) for i, c in enumerate(carried, start=1)
        ),
        tier=max(tiers, key=PHASE_TIERS.index) if tiers else None,
        files=tuple(files),
        estimate_lines=0,
    )
    try:
        text = phase_text(spec)
    except ValueError as e:
        raise _refused(f"refused: cannot generate the leftovers phase ({e})") from e
    reopens = _resolutions(
        repo_root,
        carried,
        state="open",
        body=f"Reopened: carried to the leftovers phase {number}, which fixes it.",
        phase=number,
    )
    plan_slug = plan_id(plan_dir)
    marker = JournalEntry(
        kind="decision",
        scope="plan",
        id=LEFTOVERS_MARKERS[kind],
        created=journal_now(),
        phase=number,
        title=f"phase {number} carries the run's {len(carried)} leftover(s)",
        body=f"Phase {number} carries:\n\n"
        + "\n".join(f"- {c.qid}" for c in carried)
        + (f"\n\nAfter the lens review {review}." if review else "")
        + f"\n\n{DIGEST_PREFIX}{phase_digest(text)}",
    )
    path = plan_dir / f"{number:02d}.yaml"
    remember(path)
    path.write_text(text)
    note_record_write(repo_root, path)
    _write(
        repo_root, [(journal_write_path(repo_root, "plan", plan_slug), plan_slug, marker), *reopens]
    )
    return number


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
) -> tuple[str | None, tuple[Say, ...]]:
    """R13: ONE follow-up issue listing every carried leftover, each then `deferred` to it
    with `answered_by=operator`; under `tracking: none`, `forge.issues: off` or
    `forge.labels: off` nothing is filed and each stands out of scope by the operator.
    Returns the issue's URL (None when nothing was filed) and lines to print."""
    from fr.archive_followups import (
        FOLLOW_UP_LABEL,
        existing_markers,
        inert_comments,
        marker_for,
        owed_identity,
    )
    from fr.services import ServicesError
    from fr.settings import ForgeQuietError, require_forge

    try:
        require_forge(repo_root, "issues", "labels")
    except ForgeQuietError as quiet:
        why = f"Handed off by the operator; {quiet}"
        _write(repo_root, _resolutions(repo_root, carried, state="out-of-scope", body=why))
        return None, ()
    except ServicesError as e:
        raise _refused(f"refused: cannot hand off the leftovers — {e}") from e
    repo, no_repo = owed_identity(repo_root)
    if repo is None:
        raise _refused(f"refused: cannot hand off the leftovers — {no_repo}")
    # Every journal and finding is read before the forge is written (l-errors-r1).
    _resolutions(repo_root, carried, state="out-of-scope", body="a dry build; nothing written")
    gh = gh if gh is not None else _client(repo_root)
    plan_slug = Path(_plan_rel(state)).name
    qid = qualified_id("plan", plan_slug, LEFTOVERS_MARKERS[kind])
    lookup = existing_markers(gh, repo)
    if lookup.reason is not None:  # fail closed, as `file_open_ends` does (review p2-r2)
        raise _refused(
            f"refused: cannot hand off the leftovers — {lookup.reason}; fr cannot tell "
            "whether the follow-up issue already exists, so it files nothing. Retry."
        )
    says: tuple[Say, ...] = ()
    url = lookup.found.get(qid)
    if url is None:
        labels = frozenset({FOLLOW_UP_LABEL})
        try:
            gh.ensure_labels(repo, [FOLLOW_UP_LABEL])
        except Exception as e:  # noqa: BLE001 — file without the label rather than not at all
            labels = frozenset()
            says = (
                _say(
                    f"note: the label {FOLLOW_UP_LABEL!r} could not be ensured "
                    f"({type(e).__name__}: {e}), so the hand-off issue is filed unlabeled"
                ),
            )
        body = [
            f"The operator handed off run {state.run}'s leftovers: the run's own findings, "
            "which it would have fixed in a generated leftovers phase.",
            "",
        ]
        for c in carried:
            body += [
                f"- `{c.qid}` — {inert_comments(c.title)}",
                "",
                f"  {inert_comments(c.body.strip() or c.title)}",
                "",
            ]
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
    body_line = f"Handed off by the operator as {url}."
    _write(
        repo_root,
        _resolutions(repo_root, carried, state="deferred", body=body_line, tracked_by=url),
    )
    return url, says


# ── the carried findings of a generated phase (R9) ──────────────────────────


def carried_states(repo_root: Path, plan_rel: str, phase: int) -> list[Carried]:
    """Each finding a marker names for *phase*, with its effective state folded in its
    own journal: what the phase's review gate and `adopt` count. Fails closed (review
    l-errors-r2): a qid fr cannot read, a journal that does not parse, or a finding its
    journal does not hold refuses, naming it."""
    plan_slug = Path(plan_rel).name
    try:
        entries, _ = read_journal(repo_root, "plan", plan_slug)
    except JournalParseError as e:
        raise _refused(f"refused: the plan journal {plan_slug} does not parse ({e})") from e
    qids = [q for e in entries if is_marker(e) and e.phase == phase for q in marker_qids(e)]
    loaded: dict[tuple[str, str], list[JournalEntry]] = {}
    out: list[Carried] = []
    for qid in qids:
        parsed = parse_qualified_id(qid)
        if parsed is None:
            raise _refused(
                f"refused: the leftovers marker of phase {phase} lists {qid!r}, which is no "
                "`<spec|plan|debug>/<slug>/<id>` — fr cannot tell what the phase carries"
            )
        scope, slug, fid = parsed
        if (scope, slug) not in loaded:
            loaded[(scope, slug)] = _read_journal(repo_root, scope, slug, qid)
        journal = loaded[(scope, slug)]
        found = next(
            (e for e in journal if e.id == fid and e.kind == "finding" and e.resolves is None),
            None,
        )
        if found is None:
            raise _refused(
                f"refused: the leftovers marker of phase {phase} carries {qid}, which its "
                "journal does not hold"
            )
        state = effective_finding_states(journal).get(fid, "open")
        out.append(Carried(scope, slug, fid, found.title, found.body, state))
    return out


def carried_of(repo_root: Path, state: RunState, phase: int | None) -> list[Carried]:
    """`carried_states` for the run's plan, or nothing when *phase* is None or the run
    has no plan yet."""
    from fr.run.steps import emitted_plan

    plan_rel = emitted_plan(state)
    if phase is None or plan_rel is None:
        return []
    return carried_states(repo_root, plan_rel, phase)


# ── the step-completion hook (R6, R10) ──────────────────────────────────────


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
    `kind_of` does not name; else generate the leftovers phase (the group then
    dispatches it; a lens review returns the run to it), hand the leftovers off, or
    raise the ask.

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
                return GroupOutcome(kind=kind)
            said = _say(
                f"leftovers: no lens leftovers phase — {no_return_target(state.workflow)}; "
                "the leftovers stay in the journal, and `deliver` refuses them (R4)"
            )
            return GroupOutcome(None, (said,), kind)
        if step.id in state.steps:
            review = units.evidence_of(state.steps[step.id], flat_unit_key(step.id)).get("review")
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
        return GroupOutcome(number, (*decision.notes, said), kind)
    if isinstance(decision, HandOff):
        url, notes = hand_off(repo_root, state, decision.carried, kind, gh=gh() if gh else None)
        _consume(repo_root, state, kind)
        where = (
            f"filed as {url}" if url else "nothing filed (no tracker); each stands by the operator"
        )
        said = _say(f"leftovers: handed off — {where}")
        return GroupOutcome(None, (*decision.notes, *notes, said), kind)
    return GroupOutcome(kind=kind)


def after_generated(
    repo_root: Path,
    state: RunState,
    manifest: WorkflowManifest,
    step: Step,
    outcome: GroupOutcome,
) -> RunState:
    """The cursor once resolving *step* generated `outcome.phase`: a lens review returns
    the run to its phase step (R10, `fr.run.steps.return_to_phases`); a whole-group
    resolve records the earlier units done."""
    assert outcome.phase is not None
    if outcome.kind == "lens":
        from fr.run.steps import return_to_phases

        return return_to_phases(state, manifest, step.id)
    return _units_done_before(repo_root, state, step, outcome.phase)


def _units_done_before(repo_root: Path, state: RunState, step: Step, phase: int) -> RunState:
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
