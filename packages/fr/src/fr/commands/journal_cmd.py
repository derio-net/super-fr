"""`fr journal ...` CLI — the scope-keyed durable run-state primitive.

Spec: docs/fr/specs/2026-07-22-fr-goal-subagent-execution-design.md §A.

Verbs:
  - ``add``     append one entry (create-only; duplicate ``--id`` is refused).
  - ``resolve`` append a RESOLUTION RECORD closing a finding (spec §3.G.1) —
                never a rewrite of the finding, which would erase that it was
                ever open.
  - ``render``  emit the Markdown a PR body embeds (fail-open on missing/bad file).
  - ``check``   freshness gate: non-zero on open findings or a parse error
                (fail-closed), so a stale journal cannot ride into a PR silently.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, get_args

import typer
from rich.console import Console
from rich.markup import escape

from fr.artifacts.layout import layout_for, repo_rel
from fr.artifacts.paths import KIND_DIRS, outside_repo, plan_id
from fr.commands.common import plan_folder, resolve_repo_root
from fr.gates import Gate
from fr.git import head_on_default_branch
from fr.journal.model import (
    TRACKED_BY_RE,
    EffectiveFindingState,
    JournalEntry,
    JournalParseError,
    JournalScope,
    effective_finding_states,
    journal_kinds,
    journal_now,
    journal_path,
    journal_write_path,
    open_finding_ids,
    open_owed_ids,
    owed_filed_as,
    owed_issues,
    owed_key,
    owed_steps,
    parse_journal,
    read_journal,
    resolution_record_id,
    resolve_journal_read_path,
    serialize_entry,
    spec_journal_slug,
    superseded,
    unauthorized_fixes,
)
from fr.journal.operator import cure_without_operator
from fr.owed_refs import discharge_travels as _discharge_travels
from fr.owed_refs import own_issue as _own_issue
from fr.owed_refs import shown as _shown
from fr.run.model import AnsweredBy

if TYPE_CHECKING:
    from fr.ghclient import GhClient

console = Console(highlight=False)
err_console = Console(stderr=True, highlight=False)

journal_app = typer.Typer(
    help="Scope-keyed durable run-state (spec|plan|debug|epic): add / render / check.",
    no_args_is_help=True,
)


def _timestamp() -> str:
    """UTC ISO stamp with its offset. Isolated so tests could monkeypatch if needed."""
    return journal_now()


def _load(path: Path) -> list[JournalEntry]:
    if not path.exists():
        return []
    return parse_journal(path.read_text())


def _read(root: Path, scope: str, slug: str) -> list[JournalEntry]:
    """Every entry of a journal, what was recorded after its feature merged among them."""
    return read_journal(root, scope, slug)[0]  # type: ignore[arg-type]  # validated


def _plan_at(root: Path, plan_dir: str) -> Path:
    """The plan folder that *plan_dir* names: a path, or a plan of the placement."""
    found = plan_folder(Path(plan_dir))
    assert found is not None  # noqa: S101 — None in, None out
    return root / found


def _validate_scope(scope: str) -> None:
    scopes = get_args(JournalScope)
    if scope not in scopes:
        expected = ", ".join(scopes[:-1]) + f", or {scopes[-1]}"
        err_console.print(f"[red]invalid journal scope: {scope!r} (expected {expected})[/red]")
        raise typer.Exit(2)


def _resolve_slug_and_plan_dir(slug: str | None, plan_dir: str | None) -> tuple[str, str]:
    """Resolve `check`'s `--slug`/`--plan-dir` pair, exit 2 if neither resolves.

    `check` is the one journal verb where `--slug` is optional, because a
    `kind: cli` manifest step (spec §C) can interpolate `{{ artifacts.plan }}`
    as `--plan-dir` but cannot compute that folder's basename itself — without
    this, `--require-reviews` is not expressible as a manifest step at all.
    `--plan-dir` defaults symmetrically from `--slug` (mirroring `fr journal
    handoff`'s existing default of `docs/fr/plans/<slug>`) so either
    option alone is sufficient.

    A plan dir with no final component (`.`, `""`, a bare `/`) derives an EMPTY
    slug, and an empty slug is not a harmless one: it resolves the journal
    `journals/plans/.md`, which does not exist, which `_load` reads as an empty
    journal, so the whole command — including the pre-existing open-findings
    rule — exits 0 having checked nothing. Review r-p1-f1 found this live:
    `--plan-dir .` exited 0 on a plan whose journal carries four open findings.
    A gate whose premise is failing closed cannot have a spelling of its own
    arguments that fails open, so the empty derivation is refused here.

    Structured as two early returns rather than one combined guard so that
    neither branch needs a `type: ignore` for `Path(None)` (review r-p1-f5): a
    guard that mypy can check is one a later edit cannot silently loosen.
    """
    if plan_dir is not None:
        resolved_slug = slug if slug is not None else plan_id(Path(plan_dir))
        # `.` and `..` are path-navigation tokens, not names: `Path("a/b/..").name`
        # is `".."`, which is non-empty and so survives an emptiness check while
        # resolving the journal `plans/...md` — the same fail-open by a
        # different spelling, caught by the test written for the empty case.
        if resolved_slug in ("", ".", ".."):
            err_console.print(
                f"[red]cannot derive a journal slug from --plan-dir {plan_dir!r}[/red] — "
                "pass --slug, or a plan dir whose last component is the plan slug"
            )
            raise typer.Exit(2)
        return resolved_slug, plan_dir
    if slug is not None:
        return slug, repo_rel("plan", slug)
    err_console.print("[red]give --slug or --plan-dir (at least one is required)[/red]")
    raise typer.Exit(2)


_ANSWERED_BY = get_args(AnsweredBy)

_ANSWERED_BY_HELP = (
    "who authorized this resolution: operator | agent. Moving an out-of-scope "
    "finding to fixed needs `operator` (else `fr journal check` reports an "
    "unauthorized fix). fr checks the claim against the session; where it cannot "
    "read the session, a resolution claimed as the operator's is refused."
)


def _validate_answered_by(answered_by: str | None) -> None:
    if answered_by is not None and answered_by not in _ANSWERED_BY:
        err_console.print(
            f"[red]--answered-by must be one of {' | '.join(_ANSWERED_BY)} "
            f"(got {answered_by!r})[/red]"
        )
        raise typer.Exit(2)


def _orphan_refusal(root: Path, scope: str, slug: str, path: Path, *, is_input: bool) -> str | None:
    """Why a spec/plan/epic journal for `slug` would be an orphan, or None (gh#639).

    A journal filed under a slug that names no spec or plan (a run id, say) is
    read by nothing and archived by nothing. A debug journal owns its slug.
    An existing journal is already anchored, and the operator's brief
    (`--input`) is recorded before exploring, so before its spec exists
    (fr-brainstorming); it starts the journal the spec then joins.
    """
    # An epic's brief, like a spec's, is recorded before its file exists (spec
    # 2026-11-29-epics-architect R22); every other epic entry needs the epic.
    if scope == "debug" or path.exists() or (scope in ("spec", "epic") and is_input):
        return None
    if scope != "epic" and outside_repo(root) is not None:
        return None  # `_slug_to_write` judged it, before the feature's directory was made
    if scope == "epic":
        known = sorted(layout_for(root).held("epic"))
        where = repo_rel("epic", slug)
    elif scope == "spec":
        specs = layout_for(root).path("spec")
        known = sorted({spec_journal_slug(p.stem) for p in specs.glob("*.md")})
        where = repo_rel("spec", f"{slug}-design")
    else:
        plans = layout_for(root).path("plan")
        known = sorted(p.name for p in plans.iterdir() if p.is_dir()) if plans.is_dir() else []
        where = f"{repo_rel('plan', slug)}/"
    if slug in known:
        return None
    return (
        f"no {scope} named {slug!r} (looked for {where}): a {scope} journal under it would "
        "be orphaned. Known: " + (", ".join(known) or "none")
    )


def _slug_to_write(root: Path, scope: str, slug: str, *, is_input: bool) -> str:
    """The id that the journal *slug* goes by: *slug* itself under `repo` and for an epic. In the
    clean layout a spec's is its feature's and a plan's is below that (spec
    2026-12-12-fr-branch-layout R10), so a first entry may have to make the feature's directory
    (§A); an entry that would be an orphan is refused before that (`_orphan_refusal`)."""
    if scope == "epic" or outside_repo(root) is None:
        return slug
    kind = journal_kinds(scope)[0]
    layout = layout_for(root, read_only=True)
    if scope == "plan" or (scope == "spec" and not is_input):
        fid = layout.new_name(kind, slug, begin=False)
        if not layout.path(scope, fid).exists():
            known = list(layout.held(scope, feature=layout.own) if layout.own else ())
            err_console.print(
                f"no {scope} named {slug!r} (looked for {fid}): a {scope} journal under it "
                f"would be orphaned. Known here: {', '.join(known) or 'none'}",
                soft_wrap=True,
                markup=False,
            )
            raise typer.Exit(2)
    return layout_for(root).new_name(kind, slug)


@journal_app.command("add")
def add(
    scope: str = typer.Option(..., "--scope", help="spec | plan | debug | epic."),
    slug: str = typer.Option(..., "--slug", help="Journal slug (spec/plan/debug/epic slug)."),
    kind: str = typer.Option(..., "--kind", help="Entry kind (see spec §A)."),
    title: str = typer.Option(..., "--title", help="One-line entry title."),
    body: str = typer.Option("", "--body", help="Entry body (Markdown)."),
    phase: int | None = typer.Option(
        None, "--phase", help="Phase number (--scope plan: required unless --global)."
    ),
    is_global: bool = typer.Option(
        False,
        "--global",
        help="--scope plan only: this entry genuinely applies to every phase — "
        "the explicit escape from tagging one with --phase.",
    ),
    state: str | None = typer.Option(None, "--state", help="finding only: fixed | refuted | open."),
    entry_id: str | None = typer.Option(
        None, "--id", help="Stable id; re-adding the same id is idempotent."
    ),
    resolves: str | None = typer.Option(
        None,
        "--resolves",
        help="finding only: this entry is a resolution record for that finding id "
        "(`fr journal resolve` is the ergonomic form; use this to RE-OPEN one).",
    ),
    review_scope: str | None = typer.Option(
        None,
        "--review-scope",
        help="finding only: the reviewer's tag — in | out. Copied from the review, "
        "so a finding later resolved out-of-scope against the reviewer's `in` "
        "renders as reclassified.",
    ),
    answered_by: str | None = typer.Option(
        None,
        "--answered-by",
        help="--resolves or --kind decision: "
        + _ANSWERED_BY_HELP
        + " On a decision, `operator` says the operator answered it (verified the same way;"
        " where fr cannot read the session, a decision with --narrows is refused and any"
        " other is recorded with a note that it is unverified).",
    ),
    is_input: bool = typer.Option(
        False,
        "--input",
        help="--scope spec|epic --kind discovery only: this entry is the operator's brief, "
        "verbatim after third-party redaction, stored for the record at brainstorm.",
    ),
    gate: str | None = typer.Option(
        None,
        "--gate",
        help=f"--kind decision only: the gate role that owns it ({'|'.join(get_args(Gate))}).",
    ),
    narrows: str | None = typer.Option(
        None,
        "--narrows",
        help="--kind decision only: the issues it narrows, comma-separated "
        "(#N, owner/repo#N or an http(s) URL). `deliver` refuses `Closes` over one "
        "unless the operator answered the decision.",
    ),
    lens: str | None = typer.Option(
        None,
        "--lens",
        help="--kind lens only: the effective lens (`fr lenses list`) to add to the "
        "feature; --title is the reason. fr assigns the id (lens-<id>-<n>).",
    ),
    supersedes: str | None = typer.Option(
        None,
        "--supersedes",
        help="--scope epic --kind decision only: the id of the decision this one replaces.",
    ),
    imported: str | None = typer.Option(
        None,
        "--imported",
        help="--scope epic --kind decision only: the entry it was copied from, "
        "<scope>:<slug>#<entry id>.",
    ),
) -> None:
    """Append one entry to a journal. Under repo it is
    ``docs/fr/journals/<scope dir>/<slug>.md``. Under quiet and stealth it is a file in the
    feature's (or epic's) directory on the placement branch."""
    _validate_scope(scope)
    if kind == "lens":
        # spec 2026-11-12-review-lenses §3.B: an addition fr ids itself, read
        # from the run's spec and plan journals only.
        refusal = (
            "--kind lens needs --lens <id>"
            if lens is None
            else "--kind lens takes --scope spec or plan"
            if scope not in ("spec", "plan")
            else "--kind lens takes no --id: fr assigns it (lens-<id>-<n>)"
            if entry_id is not None
            else None
        )
        if refusal is not None:
            err_console.print(f"[red]{refusal}[/red]")
            raise typer.Exit(2)
    elif lens is not None:
        err_console.print("[red]--lens applies to --kind lens only[/red]")
        raise typer.Exit(2)
    if kind == "op":
        # spec 2026-10-22-fr-ops R17: evidence is recorded by `fr ops`, which
        # checks what it records; a hand-added op entry would read as DONE.
        err_console.print(
            "[red]--kind op is written only by `fr ops`[/red] (apply, attest), "
            "which records an op's outcome after checking it"
        )
        raise typer.Exit(2)
    # spec §5.A2: an untagged plan-scope entry hits `compose_handoff`'s
    # `e.phase is None` branch and renders in full at EVERY phase forever —
    # measured cost: 16 untagged discoveries / 13,281 chars at phase 6 of a
    # real journal. Spec and debug journals have no phases and are untouched.
    # Checked OUTSIDE the plan guard: on spec/debug `--global` used to be a
    # silent no-op, so `--phase 3 --global` on a spec journal wrote a
    # phase-3-tagged entry while the operator had asked for a global one.
    # Refusing a plan-only flag where it cannot apply beats honouring neither.
    if is_global and scope != "plan":
        err_console.print(
            "[red]--global applies to --scope plan only[/red] — spec and debug "
            "journals have no phases, so every entry in them is already global"
        )
        raise typer.Exit(2)
    if scope == "plan":
        if phase is None and not is_global:
            err_console.print(
                "[red]--scope plan needs --phase N or --global[/red] — an untagged "
                "entry renders in full in every handoff, at every phase; pass "
                "--phase N for a phase-scoped entry, or --global for one that "
                "genuinely applies everywhere"
            )
            raise typer.Exit(2)
        if phase is not None and is_global:
            err_console.print(
                "[red]--phase and --global are contradictory[/red] — an entry is "
                "either scoped to one phase or explicitly global, not both"
            )
            raise typer.Exit(2)
    if review_scope is not None and review_scope not in ("in", "out"):
        err_console.print(f"[red]--review-scope must be in | out (got {review_scope!r})[/red]")
        raise typer.Exit(2)
    _validate_answered_by(answered_by)
    root = resolve_repo_root()
    slug = _slug_to_write(root, scope, slug, is_input=is_input)
    # An epic's journal in the shared epic root is found, and checked, on the tip each write
    # builds on (spec 2026-12-09-epics-off-repo R5), never in a worktree that may be behind it.
    epic_root = scope == "epic" and outside_repo(root) is not None
    path = (_path_to_close if epic_root else journal_write_path)(root, scope, slug)  # type: ignore[arg-type]

    stamp = _timestamp()
    eid = (
        entry_id or hashlib.sha1(f"{kind}|{scope}|{slug}|{title}|{body}".encode()).hexdigest()[:12]
    )
    if kind == "lens":
        eid = f"lens-{lens}"  # validation only; the engine assigns the numbered id

    narrowed = tuple(ref.strip() for ref in (narrows or "").split(",") if ref.strip())
    try:
        entry = JournalEntry(
            kind=kind,  # type: ignore[arg-type]
            scope=scope,  # type: ignore[arg-type]
            id=eid,
            created=stamp,
            phase=phase,
            title=title,
            body=body,
            state=state,  # type: ignore[arg-type]
            resolves=resolves,
            review_scope=review_scope,  # type: ignore[arg-type]
            # A decision's `--answered-by` is its `decided_by=` token (p3-r1).
            answered_by=None if kind == "decision" else answered_by,  # type: ignore[arg-type]
            decided_by=answered_by if kind == "decision" else None,  # type: ignore[arg-type]
            input=is_input,
            gate=gate,
            narrows=narrowed,
            lens=lens,
            supersedes=supersedes,
            imported=imported,
        )
    except ValueError as e:
        err_console.print(f"[red]invalid entry:[/red] {escape(str(e))}")
        raise typer.Exit(2) from e

    def checks() -> str | None:
        there = journal_path(root, "epic", slug) if epic_root else path
        return _add_problem(
            root, scope, slug, there, kind=kind, eid=eid, is_input=is_input, resolves=resolves
        )

    problem = None if epic_root else checks()
    if problem is not None:
        err_console.print(problem, soft_wrap=True, markup=False)
        raise typer.Exit(2)
    # spec 2026-09-25 §5.C.6: a one-entry record through the step-record engine.
    from fr.record.model import JournalItem, StepRecord

    item = JournalItem.model_validate(
        {
            "kind": kind,
            "id": None if kind == "lens" else eid,
            "lens": lens,
            "title": title,
            "body": body,
            "state": state,
            "phase": phase,
            "global": is_global,
            "review_scope": review_scope,
            "resolves": resolves,
            "answered_by": answered_by,
            "input": is_input,
            "gate": gate,
            "narrows": narrowed,
            "supersedes": supersedes,
            "imported": imported,
        }
    )
    outcome = _apply(
        root,
        StepRecord(journal=(item,)),
        scope=scope,
        slug=slug,
        path=path,
        message=_add_message(root, path, scope, slug, entry),
        review_grammars=_running_review_grammars(root)
        if kind == "finding" and resolves is None
        else None,
        checks=checks if epic_root else None,
    )
    if kind == "lens" and not outcome.entries:
        typer.echo(f"already recorded: lens {lens} with that reason in {scope}/{slug}")
        return
    added = outcome.entries[0].id if outcome.entries else entry.id
    typer.echo(f"added {entry.kind} {added} to {scope}/{slug}")


def _add_problem(
    root: Path,
    scope: str,
    slug: str,
    path: Path,
    *,
    kind: str,
    eid: str,
    is_input: bool,
    resolves: str | None,
) -> str | None:
    """Why `add` refuses this entry as the journal at *path* stands, or None."""
    orphan = _orphan_refusal(root, scope, slug, path, is_input=is_input)
    if orphan is not None:
        return orphan
    try:
        existing = _existing(root, scope, slug, path)
    except JournalParseError as e:
        return f"journal parse error: {e}"
    if kind != "lens" and any(e.id == eid for e in existing):
        return f"journal entry {eid!r} already exists; use `fr journal resolve` to change a finding"
    # Review r7-m2: `resolve` refuses an unknown id, and so must `--resolves`.
    # `effective_finding_states` deliberately tolerates a record naming a
    # finding that is not there, so that a hand-spliced journal cannot crash the
    # gate — which means a typo'd id here would report as open FOREVER with
    # nothing in the file to explain it. A gate wedged by an unfindable id is
    # the silent-stall shape this PR exists to remove, so refuse it at the door.
    if resolves is not None and not any(e.id == resolves and e.kind == "finding" for e in existing):
        return (
            f"no finding with id {resolves!r} in this journal — "
            "`--resolves` must name a finding that exists"
        )
    return None


def _existing(root: Path, scope: str, slug: str, path: Path) -> list[JournalEntry]:
    """What the journal that *path* is written for holds. An epic's is *path* alone: the tip a
    write builds on, which no other reader sees yet. Under `repo` it is too: an entry starts a
    live journal anew beside an archived one."""
    if scope == "epic" or outside_repo(root) is None:
        return _load(path)
    return _read(root, scope, slug)


def _running_review_grammars(root: Path) -> tuple[re.Pattern[str], ...] | None:
    """The reviewer grammars `fr journal add` may journal a finding under (review
    p1-r2): those of every review unit running in a run on this branch
    (`fr.run.running.running_review_targets`), `()` when none runs, `None` when the
    branch has no run. A run fr cannot judge refuses, exit 2."""
    from fr.run.review_return import owned_id_grammars
    from fr.run.running import running_review_targets
    from fr.run.verdict import RunRefusal

    try:
        targets = running_review_targets(root)
    except RunRefusal as r:
        for line in r.lines:
            err_console.print(line.text, markup=False, soft_wrap=True)
        raise typer.Exit(r.exit_code) from r
    if targets is None:
        return None
    return tuple(dict.fromkeys(rx for t in targets for rx in owned_id_grammars(t)))


def _add_message(root: Path, path: Path, scope: str, slug: str, entry: JournalEntry) -> str:
    """The commit subject of an `add`. A lens entry's id is the engine's to assign
    (`fr.record.apply.next_lens_id`), so the subject asks it rather than naming the
    placeholder the entry was validated under."""
    eid = entry.id
    if entry.kind == "lens" and entry.lens is not None:
        from fr.record.apply import next_lens_id

        prior = parse_journal(path.read_text()) if path.is_file() else []
        eid = next_lens_id(entry.lens, prior)
    return f"chore(fr): journal {scope}/{slug} — {entry.kind} {eid}"


def _apply(
    root: Path,
    record: object,
    *,
    scope: str,
    slug: str,
    path: Path,
    message: str,
    discharges_owed: bool = False,
    review_grammars: tuple[re.Pattern[str], ...] | None = None,
    checks: Any = None,
    closing: bool = False,
) -> Any:
    """Hand a one-entry record to the engine; a refusal is exit 2, as before.
    Returns the engine's `ApplyOutcome`."""
    from fr.record import apply as engine

    try:
        outcome = engine.apply_record(
            root,
            None,
            record,  # type: ignore[arg-type]
            target=engine.RecordTarget(
                journal_scope=scope,
                journal_slug=slug,
                journal_file=path,
                message=message,
                discharges_owed=discharges_owed,
                review_grammars=review_grammars,
                checks=checks,
                closing=closing,
            ),
        )
    except engine.RecordRefusedError as e:
        err_console.print(f"[red]{escape(str(e))}[/red] — nothing written", soft_wrap=True)
        raise typer.Exit(2) from e
    for notice in outcome.notices:  # an unverifiable operator claim says so (p3-r1)
        err_console.print(notice, markup=False, soft_wrap=True)
    return outcome


RESOLUTION_STATES = ("fixed", "refuted", "deferred", "out-of-scope")
"""What `resolve` may close a finding to. Re-opening is `add --resolves`:
`resolve` is the verb for "this is done with", and a re-open is new
information, which belongs in an entry with a body of its own."""


_record_id = resolution_record_id


@journal_app.command("resolve")
def resolve(
    scope: str = typer.Option(..., "--scope", help="spec | plan | debug."),
    slug: str = typer.Option(..., "--slug", help="Journal slug (spec/plan/debug slug)."),
    entry_id: str = typer.Option(..., "--id", help="The FINDING id being resolved."),
    state: str = typer.Option(
        ...,
        "--state",
        help="fixed | refuted | deferred | out-of-scope. `deferred` = the finding is "
        "valid but not this change's to fix; requires --tracked-by. `out-of-scope` = "
        "true, but not caused by this change (--note says why); no issue needed yet.",
    ),
    note: str = typer.Option(
        ...,
        "--note",
        help="Why it is resolved (required — 'resolved' with no reason is the "
        "silent state change the rules forbid).",
    ),
    phase: int | None = typer.Option(None, "--phase", help="Phase doing the resolving, if any."),
    tracked_by: str | None = typer.Option(
        None,
        "--tracked-by",
        help="--state deferred only: the issue that now carries the work "
        "(#N, owner/repo#N, or an http(s) URL).",
    ),
    answered_by: str | None = typer.Option(None, "--answered-by", help=_ANSWERED_BY_HELP),
) -> None:
    """Append a resolution record closing one finding (spec §3.G.1).

    `--state deferred --tracked-by <issue>` closes a finding that is REAL but
    belongs to another change. Before it existed the only closing states were
    fixed and refuted, so such findings were recorded as refuted — a claim the
    finding was wrong. A deferral must name its issue: it is where the work
    went, not a softer way to drop it.

    `--state out-of-scope` is the step before a deferral: the finding is true
    but this change did not cause it, and no issue exists yet. The PR body
    lists it for the operator to file; the gate does not wait on it.

    Append-only on purpose: the finding keeps its own text and `state: open`,
    and `fr journal check` folds records into an EFFECTIVE state. A finding
    rewritten in place would erase that it was ever open, which is what later
    phases read the journal to learn.

    Fails, loudly and without writing, on an unknown id — a silent success here
    would leave the gate red with the operator believing it was cleared.
    """
    _validate_scope(scope)
    root = resolve_repo_root()
    # Resolve through the read path: a journal archived alongside its plan is
    # still the file the finding lives in, and a resolution record must land
    # there rather than conjure a new active journal holding only the record.
    # NAMING THE TRADE-OFF (review r7-m3): that means this command can append
    # under `docs/fr/implemented/`, which
    # `.claude/rules/artifact-versioning.md` otherwise treats as frozen. The
    # exception is deliberate and narrow — the rule freezes archived artifacts
    # against MIGRATION, i.e. against a tool rewriting history nobody asked it
    # to touch. This is an operator resolving a finding they can still see, and
    # the alternative writes a phantom journal the gate never reads. Under quiet and stealth
    # there is no archive: once the feature merged, the record goes beside it.
    path = _path_to_close(root, scope, slug)
    if state not in RESOLUTION_STATES:
        err_console.print(
            f"[red]--state must be one of {' | '.join(RESOLUTION_STATES)} (got {state!r})[/red] "
            "— re-open a finding with `fr journal add --resolves <id> --state open --phase N`"
        )
        raise typer.Exit(2)
    if state == "deferred" and not tracked_by:
        err_console.print(
            "[red]--state deferred needs --tracked-by <issue>[/red] — a deferral says "
            "where the work went (#N, owner/repo#N, or a URL)"
        )
        raise typer.Exit(2)
    if tracked_by is not None and state != "deferred":
        err_console.print(
            "[red]--tracked-by is only for --state deferred[/red] — a fixed or refuted "
            "finding has nowhere left to go"
        )
        raise typer.Exit(2)
    _validate_answered_by(answered_by)
    if tracked_by is not None and not TRACKED_BY_RE.match(tracked_by):
        err_console.print(
            f"[red]--tracked-by must name an issue (#N, owner/repo#N, or an http(s) "
            f"URL), got {tracked_by!r}[/red]"
        )
        raise typer.Exit(2)
    epic_root = scope == "epic" and outside_repo(root) is not None

    tip_entries: list[JournalEntry] = []

    def checks() -> str | None:
        # Off repo this runs on each attempt's fetched tip (R5): the entries it read are the
        # ones the resolution lands on, so what is printed and discharged is read from them,
        # never from the worktree as it stood before the fetch (review p1-r1).
        there = journal_path(root, "epic", slug) if epic_root else path
        problem = _resolve_problem(root, scope, slug, there, entry_id, state)
        if problem is None and epic_root:
            try:
                tip_entries[:] = _load(there)
            except JournalParseError:
                tip_entries[:] = []
        return problem

    problem = None if epic_root else checks()
    if problem is not None:
        err_console.print(problem, soft_wrap=True, markup=False)
        raise typer.Exit(2)
    try:
        entries = _existing(root, scope, slug, path)
    except JournalParseError:
        entries = []
    target = next((e for e in entries if e.id == entry_id), None)
    from fr.record.model import Resolution, StepRecord

    record_id = _record_id(entry_id, {e.id for e in entries})
    if epic_root:  # the engine discharges only when the tip's entry is an owed one
        message = f"chore(fr): journal {scope}/{slug} — resolve {entry_id}"
    else:
        message = f"chore(fr): journal {scope}/{slug} — finding {record_id}"
    _apply(
        root,
        StepRecord(
            resolves=(
                Resolution(
                    id=entry_id,
                    state=state,  # type: ignore[arg-type]  # checked above
                    body=note,
                    phase=phase,
                    tracked_by=tracked_by,
                    answered_by=answered_by,  # type: ignore[arg-type]  # checked above
                ),
            )
        ),
        scope=scope,
        slug=slug,
        path=path,
        message=message,
        discharges_owed=epic_root or (target is not None and target.kind == "owed"),
        checks=checks if epic_root else None,
        closing=True,
    )
    if epic_root:
        entries = list(tip_entries)
        target = next((e for e in entries if e.id == entry_id), None)
        record_id = _record_id(entry_id, {e.id for e in entries})
    shown = f"deferred → {tracked_by}" if tracked_by else state
    typer.echo(f"{entry_id} → {shown} (record {record_id})")
    if target is not None and target.kind == "owed":
        discharge_filed(root, entries, target, note)


def _path_to_close(root: Path, scope: str, slug: str) -> Path:
    """The file that a record closing an entry goes in."""
    if scope == "epic" or outside_repo(root) is None:
        return resolve_journal_read_path(root, scope, slug)  # type: ignore[arg-type]
    return journal_write_path(root, scope, slug)  # type: ignore[arg-type]


def _resolve_problem(
    root: Path, scope: str, slug: str, path: Path, entry_id: str, state: str
) -> str | None:
    """Why `resolve` refuses to close *entry_id* as the journal at *path* stands, or None."""
    try:
        entries = _existing(root, scope, slug, path)
    except JournalParseError as e:
        return f"journal parse error: {e}"
    target = next((e for e in entries if e.id == entry_id), None)
    if target is None:
        return (
            f"no journal entry `{entry_id}` in {path} — nothing resolved "
            "(`fr journal render` lists the ids this journal carries)"
        )
    if target.kind == "owed" and state != "fixed":
        return (
            f"entry `{entry_id}` is an owed action — it is discharged with "
            "`--state fixed --note <evidence>`, never refuted, deferred or scoped out"
        )
    if target.kind not in ("finding", "owed"):
        return (
            f"entry `{entry_id}` is a `{target.kind}`, not a finding — only a "
            "finding has a state to resolve"
        )
    return None


def discharge_filed(
    root: Path, entries: list[JournalEntry], entry: JournalEntry, note: str
) -> None:
    """The issues of an owed *entry* (`owed_issues`), after its discharge was recorded: closed
    through the forge on the default branch, or when the discharge does not travel (R15:
    under quiet and stealth it never rides a PR), else the `Closes` line the PR body
    carries for each is printed. `fr journal resolve` and `fr closeout outcome` both end here
    (spec 2026-11-29-closeout-across-release R7). *entries* are the journal's, read
    before the discharge."""
    issues = owed_issues(entries).get(entry.id, [])
    if not issues:
        return
    here = head_on_default_branch(root) or not _discharge_travels(root)
    steps = owed_steps(entries)
    same = {owed_key(e) for e in entries if e.id in steps and steps[e.id] == steps.get(entry.id)}
    for ref in issues:
        if here:
            _close_owed_issue(root, ref, note, {owed_key(entry), *same})
        else:
            close_guidance(root, ref, at_merge=True)


@journal_app.command("file")
def file_cmd(
    scope: str = typer.Option(..., "--scope", help="spec | plan | debug."),
    slug: str | None = typer.Option(None, "--slug", help="Journal slug."),
    plan_dir: str | None = typer.Option(
        None, "--plan-dir", help="--scope plan: the plan folder (its name is the slug)."
    ),
    ids: list[str] = typer.Option(
        ...,
        "--id",
        help="An entry to file (repeatable): a finding, an owed action, or a narrowing decision.",
    ),
) -> None:
    """File leftovers as issues before `deliver` (spec 2026-10-14 exit-gates R10).

    An out-of-scope finding or a narrowing decision is filed with the label
    `follow-up` and recorded as deferred to that issue (`tracked_by=`); an owed
    action with `fr:owed`, recorded as `filed_as=`. Through the archive's own
    filers, so an issue already filed for the entry is reused. Every id is
    checked before the forge is called; one that cannot be filed refuses them
    all and nothing is written."""
    from fr import archive_followups as af
    from fr.journal import file as jf
    from fr.services import ServicesError
    from fr.settings import require_forge

    _validate_scope(scope)
    if scope == "plan" and (slug is not None or plan_dir is not None):
        slug, _ = _resolve_slug_and_plan_dir(slug, plan_dir)
    if not slug:
        err_console.print("[red]give --slug (or --plan-dir with --scope plan)[/red]")
        raise typer.Exit(2)
    root = resolve_repo_root()
    path = _path_to_close(root, scope, slug)
    try:
        entries = _existing(root, scope, slug, path)
    except JournalParseError as e:
        err_console.print(f"[red]journal parse error:[/red] {escape(str(e))}")
        raise typer.Exit(2) from e
    plan = jf.plan_filing(entries, ids, scope=scope, slug=slug)
    if plan.refusals:
        err_console.print(
            "refused, nothing filed: " + "; ".join(plan.refusals), markup=False, soft_wrap=True
        )
        raise typer.Exit(2)
    try:
        require_forge(root, "issues", "labels")  # a filed issue carries its labels
    except ServicesError as e:
        err_console.print(
            f"refused, nothing filed: {e} With forge issues off a leftover stays recorded "
            "in the journal and the PR body; `deliver` does not ask for it.",
            markup=False,
            soft_wrap=True,
        )
        raise typer.Exit(2) from e
    repo, why = af.owed_identity(root)
    if repo is None:
        err_console.print(f"refused, nothing filed: {why}", markup=False, soft_wrap=True)
        raise typer.Exit(2)
    gh = _make_gh_client()
    filed: dict[str, list[jf.Filing]] = {"findings": [], "narrowings": [], "owed": []}
    errors: list[str] = []
    open_ends = [
        (bucket, jf.open_end(scope, slug, path, e))
        for bucket, group in (("findings", plan.findings), ("narrowings", plan.narrowings))
        for e in group
    ]
    by_id = {e.id: e for e in entries}
    for (bucket, _end), done in zip(
        open_ends, af.file_open_ends(root, [end for _, end in open_ends], gh, repo), strict=True
    ):
        if done.url is None:
            errors.append(f"{done.end.id}: {done.error}")
        else:
            filed[bucket].append(jf.Filing(by_id[done.end.id], done.url))
    owed = [jf.owed_end(scope, slug, path, e) for e in plan.owed]
    unsupported = False
    for result in af.file_owed_ends(root, owed, gh, repo):
        if result.unsupported:  # R13: stays in the journal, as under `forge.issues: off`
            if not unsupported:
                typer.echo(af.UNSUPPORTED_LISTING)
            unsupported = True
        elif result.ref is None:
            errors.append(f"{result.end.id}: {result.error}")
        else:
            filed["owed"].append(jf.Filing(by_id[result.end.id], result.ref))
    if any(filed.values()):
        _apply(
            root,
            jf.filing_record(entries, **filed),
            scope=scope,
            slug=slug,
            path=path,
            message=f"chore(fr): journal {scope}/{slug} — file "
            + ", ".join(f.entry.id for group in filed.values() for f in group),
            closing=True,
        )
    for group in filed.values():
        for f in group:
            typer.echo(f"{f.entry.id} → filed as {_shown(f.ref)}")
    if errors:
        err_console.print("could not file: " + "; ".join(errors), markup=False, soft_wrap=True)
        raise typer.Exit(1)


def _make_gh_client() -> GhClient:
    """Factory seam — tests monkeypatch it (the archive command's own shape)."""
    from fr.hostclient import client_for

    return client_for(Path.cwd())


def close_guidance(root: Path, ref: str, *, at_merge: bool) -> None:
    """Print a manual instruction or merge line only for a verified target."""
    from fr.archive_followups import owed_identity
    from fr.ghclient import live_close_verdict
    from fr.hostclient import client_for
    from fr.issue_relations import QualifiedIssue
    from fr.settings import forge_allows

    if not forge_allows(root, "issues", lenient=True):
        return
    own, why = owed_identity(root)
    target = why if own is None else _own_issue(root, ref, own)
    if isinstance(target, str):
        typer.echo(f"warning: not closing {_shown(ref)} — {target}")
        return
    repo, number = target
    verdict = live_close_verdict(client_for(root), QualifiedIssue(repo, number))
    if verdict.reference:
        # Keep the pasteable line free of *all* closing keywords, including "resolve".
        typer.echo(f"Open or unreadable child issues; keep this reference:\n  {verdict.reference}")
        return
    if at_merge:
        typer.echo(
            f"{_shown(ref)} closes when this branch merges: its PR body carries\n"
            f"  Closes {repo}#{number}"
        )
    else:
        typer.echo(f"close {repo}#{number} by hand")


def _close_owed_issue(root: Path, ref: str, note: str, keys: set[str | None]) -> None:
    """R24: close a discharged owed action's issue through the forge, the
    note as its comment — only when it is an open issue in THIS repo (the
    origin remote, review p3-r1) that `owned_owed_key` accepts for this very
    entry's key (review p3-r4), or for that of another entry of its Test Plan
    step, whose filing it took over. Never recommend closing an unchecked parent.
    The discharge is already recorded; this never changes the exit code."""
    from fr.archive_followups import owed_identity, owned_owed_key, owners
    from fr.ghclient import require_closable
    from fr.hostclient import issue_command
    from fr.services import ServicesError
    from fr.settings import require_forge

    shown = _shown(ref)
    comment = f"Discharged: {note}"
    try:
        require_forge(root, "issues")
    except ServicesError as e:
        typer.echo(f"no tracker configured ({e})")
        return
    own, why = owed_identity(root)
    target: tuple[str, int] | str = why if own is None else _own_issue(root, ref, own)
    if isinstance(target, str):
        typer.echo(f"warning: not closing {shown} — {target}")
        return
    repo, number = target
    try:
        gh = _make_gh_client()
        me = gh.viewer_login()
        issue = gh.view_issue_record(repo, number)  # R14: the one issue, never a listing
        require_closable(gh, repo, number)
    except Exception as e:  # noqa: BLE001 — the discharge has already been recorded
        typer.echo(f"not closing {shown} ({type(e).__name__}: {e})")
        return
    is_open = str(issue.get("state") or "").upper() == "OPEN"
    found = owned_owed_key(issue, owners(me)) if is_open else None  # the viewer alone
    if found is None or found not in keys:
        typer.echo(
            f"warning: not closing {shown} — it is not an open fr:owed issue this account "
            "filed ending in this entry's marker"
        )
        return
    from fr.settings import forge_allows

    try:
        if forge_allows(root, "comments"):  # R9: forge.comments off closes it silently
            gh.comment_issue(repo, number, comment)
    except Exception as e:  # noqa: BLE001 — an eligible leaf, but the comment failed
        command = issue_command(root, "issue-close", ref=f"{repo}#{number}", comment=comment)
        typer.echo(f"could not comment on {shown} ({e}) — close it yourself: {command}")
        return
    try:
        gh.edit_issue_state(repo, number, state="CLOSED")
    except Exception as e:  # noqa: BLE001 — a fresh transport check can itself refuse
        typer.echo(f"could not close {shown} ({type(e).__name__}: {e})")
        return
    typer.echo(f"closed {shown}")


def _deferrals(entries: list[JournalEntry]) -> list[tuple[str, str]]:
    """(finding id, tracked-by ref) for each finding whose EFFECTIVE state is
    deferred — the last deferral record naming it supplies the ref."""
    states = effective_finding_states(entries)
    gone = superseded(entries)  # a finding that came back is listed as its newest
    refs: dict[str, str] = {}
    for e in entries:
        if e.resolves is not None and e.tracked_by is not None:
            refs[e.resolves] = e.tracked_by
    return [
        (fid, refs[fid])
        for fid, st in states.items()
        if st == "deferred" and fid in refs and fid not in gone
    ]


def _group_findings(
    entries: list[JournalEntry], states: dict[str, EffectiveFindingState]
) -> tuple[list[str], list[str]]:
    """Serialized blocks split into (this change's, out-of-scope).

    A finding whose EFFECTIVE state is out-of-scope moves — with every record
    naming it — to its own section, so the PR body can ask the operator which
    to file as issues. `states` is the fold over the WHOLE journal, not the
    section-filtered slice, so the grouping cannot depend on `--section`.

    A finding the REVIEWER tagged in-scope that ended out-of-scope was moved by
    the orchestrator, and says so under its heading: that decision is the one
    the PR reader most needs to be able to question.
    """
    main: list[str] = []
    out: list[str] = []
    for e in entries:
        fid = e.resolves if e.resolves is not None else e.id
        block = serialize_entry(e)
        if e.kind != "finding" or states.get(fid) != "out-of-scope":
            main.append(block)
            continue
        if e.review_scope == "in":
            head, _, rest = block.partition("\n### ")
            heading, _, body = rest.partition("\n")
            block = (
                f"{head}\n### {heading}\n\n> reclassified by the orchestrator — the "
                f"reviewer tagged this in scope\n{body}"
            )
        out.append(block)
    return main, out


_SECTION_KINDS = {
    "findings": {"finding"},
    "decisions": {"decision"},
    "discoveries": {"discovery"},
    "reviews": {"review"},
    "owed": {"owed"},
}


def _split_owed(entries: list[JournalEntry]) -> tuple[list[JournalEntry], list[JournalEntry]]:
    """(everything else, the `owed` entries and every record naming one) — an
    owed action renders in its own block, never among the findings (spec §E)."""
    owed = {e.id for e in entries if e.kind == "owed"}
    rest = [e for e in entries if e.id not in owed and e.resolves not in owed]
    return rest, [e for e in entries if e.id in owed or e.resolves in owed]


@journal_app.command("render")
def render(
    scope: str = typer.Option(..., "--scope"),
    slug: str = typer.Option(..., "--slug"),
    section: str = typer.Option(
        "all", "--section", help="findings | decisions | discoveries | reviews | owed | all."
    ),
) -> None:
    """Emit journal entries as Markdown (fail-open: missing/bad file → nothing)."""
    _validate_scope(scope)
    root = resolve_repo_root()
    try:  # every part of it: a render still works after the spec or plan was archived
        entries = _read(root, scope, slug)
    except JournalParseError:
        return  # fail-open: never block a render on a malformed file
    states = effective_finding_states(entries)
    entries, owed = _split_owed(entries)
    keep = _SECTION_KINDS.get(section)
    if keep is not None:
        entries = [e for e in entries if e.kind in keep]
        if "owed" not in keep:
            owed = []
    if not entries and not owed:
        return
    main, out = _group_findings(entries, states)
    if out:
        main.append("## Out-of-scope findings\n\n" + "\n".join(out))
    if owed:
        main.append("## Owed actions\n\n" + "\n".join(serialize_entry(e) for e in owed))
    # Emit RAW — this feeds a PR body. A Rich console would treat `[...]` in a
    # finding title/body (Markdown links, `[PR #12]`) as markup and drop it.
    typer.echo("\n".join(main))


@journal_app.command("check")
def check(
    scope: str = typer.Option(..., "--scope"),
    slug: str | None = typer.Option(
        None,
        "--slug",
        help="Journal slug. Required unless --plan-dir is given (then derived "
        "as the plan dir's basename).",
    ),
    require_reviews: bool = typer.Option(
        False,
        "--require-reviews",
        help="Also fail when a phase the plan claims is done has no recorded "
        "`review` journal entry naming it. --scope plan only.",
    ),
    plan_dir: str | None = typer.Option(
        None,
        "--plan-dir",
        help=f"Plan folder (default {KIND_DIRS['plan']}/<slug>) --require-reviews "
        "checks phases against. May be given instead of --slug, which is then "
        "derived as this folder's basename.",
    ),
) -> None:
    """Freshness gate. Non-zero on a parse error or any EFFECTIVELY open finding.

    Effective, not per-entry: a finding closed by a later `fr journal resolve`
    record no longer counts, and one re-opened by a later record counts again
    (spec §3.G.1). A journal with no resolution records — every journal written
    before that verb existed — gates exactly as it did before.

    `--require-reviews` additionally fails when a locally-complete, non-manual
    phase has no `kind=review` entry naming it — opt-in, so `fr journal check
    --scope plan` without the flag behaves exactly as it did before the flag
    existed.
    """
    _validate_scope(scope)
    # Scope refusals come FIRST, before any slug resolution (review r-p1-f3).
    # Both are unsatisfiable whatever slug is supplied, so reporting a missing
    # `--slug` here would send the operator to fix the wrong thing and learn
    # the real objection only on the next run.
    if require_reviews and scope != "plan":
        err_console.print(
            f"[red]--require-reviews needs --scope plan (got {scope!r}) — only "
            "plan journals have phases[/red]"
        )
        raise typer.Exit(2)
    if plan_dir is not None and scope != "plan":
        err_console.print(
            f"[red]--plan-dir needs --scope plan (got {scope!r})[/red] — it names a "
            "plan, and outside plan scope it would silently pick a "
            f"{scope} journal named after that folder"
        )
        raise typer.Exit(2)
    resolved_slug, resolved_plan_dir = _resolve_slug_and_plan_dir(slug, plan_dir)
    root = resolve_repo_root()
    try:  # every part of it: a check still gates on an archived journal's findings
        entries = _read(root, scope, resolved_slug)
    except JournalParseError as e:
        err_console.print(f"[red]journal parse error:[/red] {escape(str(e))}")
        raise typer.Exit(2) from e
    failed = False
    # Deferrals pass the gate, but are SAID, never silent: each names the
    # issue that now carries it, so a reader of the check (or the PR it feeds)
    # sees what this change chose not to fix.
    deferred = _deferrals(entries)
    if deferred:
        console.print(
            f"{len(deferred)} deferred finding(s): "
            + ", ".join(f"{fid} → {ref}" for fid, ref in deferred)
        )
    # Same for out-of-scope: passes, and is listed, so the operator can still
    # choose to file each as an issue.
    states = effective_finding_states(entries)
    gone = superseded(entries)
    out_of_scope = [fid for fid, st in states.items() if st == "out-of-scope" and fid not in gone]
    if out_of_scope:
        console.print(f"{len(out_of_scope)} out-of-scope finding(s): " + ", ".join(out_of_scope))
    # Owed actions pass the gate (spec §E, R20) and are listed: they are the
    # operator's to do after the change, never this change's to fix.
    owed_open = open_owed_ids(entries)
    if owed_open:
        filed = owed_filed_as(entries)
        console.print(
            f"{len(owed_open)} owed action(s) open: "
            + ", ".join(f"{oid} → {filed[oid]}" if oid in filed else oid for oid in owed_open),
            soft_wrap=True,
            markup=False,
        )
    unauthorized = unauthorized_fixes(entries)
    if unauthorized:
        err_console.print(
            f"[red]{len(unauthorized)} unauthorized fix(es):[/red] "
            + ", ".join(unauthorized)
            + " — fixed out of out-of-scope without `answered_by=operator`. Ask the "
            "operator, then `fr journal resolve --id <id> --state fixed --answered-by "
            "operator --note …` (it needs a session fr can read), or without the operator:",
            soft_wrap=True,
        )
        for fid in unauthorized:
            err_console.print(
                f"  {fid}: {cure_without_operator(scope, resolved_slug, entries, fid)}",
                soft_wrap=True,
                markup=False,
            )
        failed = True
    still_open = open_finding_ids(entries)
    if still_open:
        # Output shape unchanged ("N open finding(s): <ids>") — things grep it.
        # Printed FIRST, and always, so composition with the reviews gate below
        # never reorders or swallows this line (spec §B, P2.T2.S1(f)).
        err_console.print(
            f"[yellow]{len(still_open)} open finding(s):[/yellow] " + ", ".join(still_open)
        )
        failed = True
    if require_reviews:
        # Imported here, not at module scope, so the cost of importing the
        # plan parser/renderer stays off every `fr journal` verb that never
        # touches a plan (the same convention `handoff` already uses below).
        from fr.journal.model import reviewed_phases
        from fr.parser import PlanSchemaError, parse
        from fr.render import plan_locally_complete

        plan_path = _plan_at(root, resolved_plan_dir)
        try:
            plan = parse(plan_path)
        except (PlanSchemaError, OSError) as e:
            # `markup=False, soft_wrap=True`, not a bare print (review r-p2-f4):
            # pydantic's error text carries `[type=missing, input_value=...]`,
            # which Rich parses as a style tag and SILENTLY DROPS — the most
            # diagnostic half of the message vanishing from a fail-closed exit.
            # Wrapping likewise folds the absolute plan path mid-token.
            err_console.print(
                f"cannot check --require-reviews: plan {plan_path} is not parseable ({e})",
                markup=False,
                soft_wrap=True,
            )
            raise typer.Exit(2) from e
        # A plan that parses to ZERO phases must not read as "nothing owed"
        # (review r-p2-f1). `parse` silently ignores any file not matching
        # `NN.yaml`, so a phase file misnamed `1.yaml` or `02.yml` yields
        # `phases == ()` — and a plan with real, complete, unreviewed phases
        # would sail through green. That is the vacuous pass this gate exists
        # to abolish, so it is refused rather than reported as clean. Spec §B:
        # a gate that cannot read the plan does not know whether it passed.
        if not plan.phases:
            err_console.print(
                f"cannot check --require-reviews: plan {plan_path} has no phase files "
                "(NN.yaml, zero-padded) — refusing rather than reporting a vacuous pass",
                markup=False,
                soft_wrap=True,
            )
            raise typer.Exit(2)
        # Which completion predicate, and why it matters (spec §B): NOT
        # `_phase_complete` (needs an observed merged PR that never exists
        # during an fr-goal run — a gate built on it would pass every plan
        # forever). `plan_locally_complete` answers "does the plan ITSELF
        # claim this phase is done" — completion.at set OR every step ticked
        # — which is what this gate actually asks. Tag-agnostic by design, so
        # the [manual] exemption (spec D4) is applied here at the call site.
        owed = {
            p.phase.number
            for p in plan.phases
            if plan_locally_complete(p) and p.phase.tag != "manual"
        }
        if _leftovers_fail(root, plan, resolved_slug, entries):
            failed = True
        missing = sorted(owed - reviewed_phases(entries))
        if missing:
            phases_str = ", ".join(str(n) for n in missing)
            err_console.print(
                f"[red]{len(missing)} phase(s) owed a review, none recorded: {phases_str}[/red]"
            )
            for n in missing:
                # `soft_wrap=True` is load-bearing, not cosmetic (review
                # r-p2-f2): this line ENDS IN A COMMAND the reader is meant to
                # paste. Rich folds at column 80 in any non-TTY — a pipe, CI,
                # or `fr run advance` executing the `kind: cli` step, which is
                # precisely the consumer spec D3 designed this for — turning
                # one command into three broken ones. Same convention and same
                # reason as `run_cmd.py`'s gate lines and `archive_cmd.py`.
                err_console.print(
                    f"  fr journal add --scope plan --slug {resolved_slug} --kind review "
                    f'--phase {n} --title "phase {n} review" '
                    "--body \"<findings raised, by id; or 'no findings'>\"",
                    markup=False,
                    soft_wrap=True,
                )
            err_console.print("(manual phases are exempt from --require-reviews — spec D4)")
            failed = True
    if failed:
        raise typer.Exit(1)


def _leftovers_fail(root: Path, plan: Any, slug: str, entries: list[JournalEntry]) -> bool:
    """Spec 2026-12-01-run-leftovers-phase R3: print every leftover of the plan journal
    and of the journal of the spec its `_meta.yaml` names, with both ways out; True
    when there is one (or the spec journal does not parse)."""
    from fr.journal.leftovers import LEFTOVER_RULE, leftover_lines
    from fr.plan_review.journal import plan_spec_journal_slug

    lines = leftover_lines("plan", slug, entries)
    spec_slug = plan_spec_journal_slug(plan) if plan.repo_root is not None else None
    if spec_slug is not None:
        try:
            spec_entries = _read(root, "spec", spec_slug)
        except JournalParseError as e:
            err_console.print(
                f"cannot check the spec journal {spec_slug} for leftovers: {e}",
                markup=False,
                soft_wrap=True,
            )
            return True
        lines += leftover_lines("spec", spec_slug, spec_entries)
    if not lines:
        return False
    count = sum(1 for line in lines if not line.startswith(" "))
    err_console.print(f"{count} leftover(s) — {LEFTOVER_RULE}:", markup=False, soft_wrap=True)
    for line in lines:
        err_console.print(f"  {line}", markup=False, soft_wrap=True)
    return True


@journal_app.command("handoff")
def handoff(
    scope: str = typer.Option(..., "--scope", help="plan (only plan journals have phases)."),
    slug: str = typer.Option(..., "--slug", help="Journal slug (plan slug for scope=plan)."),
    phase: int = typer.Option(..., "--phase", help="Phase number to compose the handoff for."),
    plan_dir: str | None = typer.Option(
        None,
        "--plan-dir",
        help=f"Plan folder (default {KIND_DIRS['plan']}/<slug>); the phase's "
        "depends_on comes from here.",
    ),
) -> None:
    """Compose the curated executor handoff for one phase (fail-closed).

    Unlike `render` (PR-body feed, fail-open), the handoff feeds an executor
    brief — a silently-empty handoff makes the executor guess, so a missing
    plan, an unknown phase, or a malformed journal is exit 2 naming what is
    wrong. Only a journal that was never written is empty (exit 0, no output):
    there is nothing to curate yet.
    """
    from fr.journal.model import compose_handoff
    from fr.parser import PlanSchemaError, parse

    _validate_scope(scope)
    if scope != "plan":
        err_console.print(
            f"[red]handoff needs --scope plan (got {scope!r}) — only plan journals "
            "have phases to compose for[/red]"
        )
        raise typer.Exit(2)
    root = resolve_repo_root()
    try:  # every part of it, wherever the journal is now
        entries, path = read_journal(root, "plan", slug)
    except JournalParseError as e:
        err_console.print(f"[red]journal parse error:[/red] {escape(str(e))}")
        raise typer.Exit(2) from e
    if path is None:
        return  # fail-open: nothing written yet, nothing to curate
    plan_path = _plan_at(root, plan_dir or repo_rel("plan", slug))
    try:
        plan = parse(plan_path)
    except (PlanSchemaError, OSError) as e:
        err_console.print(
            f"[red]cannot compose a dependency-scoped handoff: plan {plan_path} "
            f"is not parseable ({escape(str(e))})[/red]"
        )
        raise typer.Exit(2) from e
    headers = [p.phase for p in plan.phases if p.phase.number == phase]
    if not headers:
        known = sorted(p.phase.number for p in plan.phases)
        err_console.print(
            f"[red]phase {phase} is not a phase of plan {slug} (phases: {known})[/red]"
        )
        raise typer.Exit(2)
    depends_on = tuple(headers[0].depends_on)
    # Emit RAW — this feeds a dispatch brief. A Rich console would treat `[...]`
    # in a title/body (Markdown links, `[PR #12]`) as markup and drop it, same
    # reason `render` echoes raw.
    typer.echo(compose_handoff(entries, phase=phase, scope=scope, slug=slug, depends_on=depends_on))
