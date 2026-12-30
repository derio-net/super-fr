"""`fr ops` — checkable, runnable manual operations (spec 2026-10-22-fr-ops).

The whole group is gated by the artifact trigger (R17): it is deliberately NOT in
`fr.artifacts.trigger.READ_ONLY_COMMANDS`, `status` included.

`status` (R3) runs each op's probes against the live system and folds the plan
journal's recorded evidence, and it writes nothing. Probes are repo-authored code
and run only once `fr ops trust` (R19) accepted the exact op set. Exit 0 when every
op is DONE or N/A, 1 when any is OPEN, UNVERIFIABLE or CANNOT-VERIFY, 3 when any
ESCALATEs, 2 on a refusal.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, NoReturn

import typer

from fr.artifacts.paths import plan_id
from fr.commands.common import plan_folder
from fr.ops.model import PHASES
from fr.ops.trust import CODE_KEY, diff, tree_changes

if TYPE_CHECKING:
    from fr.ops.apply import TtyPrompt
    from fr.ops.load import LoadedOp, OpsConfig, OpSet
    from fr.ops.record_commit import Recording
    from fr.ops.row_walks import OpRows
    from fr.ops.source import OpsSource
    from fr.parser import Plan
    from fr.run.model import RunState

ops_app = typer.Typer(
    help="Manual operations of a plan: check, apply, attest, prove.",
    no_args_is_help=True,
)

PROFILE_WARNING = (
    "fr ops status: not inside an ops profile — checks run with this environment's "
    "credentials, which may not be the ones the ops need"
)


def _refuse(message: str, verb: str = "status") -> NoReturn:
    """Exit 2, saying *message* without control characters: a refusal quotes names and link
    targets that anyone who can commit chooses."""
    from fr.ops.mask import strip_control

    typer.echo(f"fr ops {verb}: {strip_control(message)}", err=True)
    raise typer.Exit(code=2)


def _branch_runs(repo_root: Path) -> list[RunState]:
    """The readable runs whose `branch` is the one checked out here."""
    from fr.artifacts.layout import layout_for
    from fr.run.adopt import current_branch
    from fr.run.model import RunStateError, parse_run_state

    branch = current_branch(repo_root)
    if branch is None:
        return []
    found: list[RunState] = []
    for path in layout_for(repo_root, read_only=True).held("run").values():
        try:
            state = parse_run_state(path.read_text())
        except RunStateError, OSError:
            continue
        if state.branch == branch:
            found.append(state)
    return found


def plan_of_current_branch(repo_root: Path) -> Path | None:
    """The plan dir recorded by the run whose `branch` is the one checked out
    here; `None` when there is no such run, or the runs disagree. One that is not in the
    checkout raises `AcceptanceError`."""
    from fr.artifacts.emitted import inside
    from fr.artifacts.layout import layout_for

    plans = {
        r.emitted["plan"]
        for state in _branch_runs(repo_root)
        for r in state.steps.values()
        if r.emitted and "plan" in r.emitted
    }
    if len(plans) != 1:
        return None
    rel = plans.pop()
    return inside(layout_for(repo_root), rel, f"the plan {rel} of this branch's run")


def _walk_stubs(
    root: Path, plan: Plan, plan_dir: Path, taken: set[str]
) -> tuple[list[dict[str, object]], list[str]]:
    """`fr ops stub`'s `walk-<row-id>` ops (spec 2026-12-batch-premerge-ops-coverage R9): one
    per row of the plan's spec a person walks before the merge that no op names, with the
    walk's commands for this branch and its run; and a line for each row whose
    `walk-<row-id>` exists but does not name it (p1-r6). `CoverageError` naming an unreadable
    input."""
    from fr.ops.coverage import OwedRow, plan_coverage, plan_shape_default, unresolved_line
    from fr.ops.stub import propose_walks, walk_commands, walk_op_id
    from fr.run.adopt import current_branch
    from fr.verification.resolve import resolve_strategy

    assert plan.spec_path is not None
    found = plan_coverage(root, plan.spec_path, plan_dir, plan_shape_default(plan))
    if found is None:
        return [], []
    named = [
        f"fr ops stub: op `{walk_op_id(r.id)}` exists but does not name row `{r.id}`: add "
        f"`rows: [{r.id}]` to it"
        for r in found.missing
        if walk_op_id(r.id) in taken
    ] + [unresolved_line(r) for r in found.unresolved]  # p1-r16
    runs = {state.run for state in _branch_runs(root)}
    run = runs.pop() if len(runs) == 1 else "<run-id>"
    branch = current_branch(root) or "<branch>"

    def commands(row: OwedRow) -> list[str]:
        manifest = resolve_strategy(row.strategy, root)
        return walk_commands(manifest, row.id, row.scenario, run, branch)

    return propose_walks(found.missing, taken, commands), named


def render_text(rows: list[dict[str, object]], *, explain: bool) -> str:
    """The text rendering of `StatusRow.as_row()` rows — the same rows `--json` prints."""
    width = max((len(str(r["label"])) for r in rows), default=0)
    lines = []
    for r in rows:
        detail = r["reason"] or r["summary"]
        who = f" (as {r['identity']})" if r["identity"] else ""
        lines.append(f"{r['label']!s:<{width}}  {r['op']}  [{r['phase']}]  {detail}{who}")
        if explain and r["vacuous_if"]:
            lines.append(f"{'':<{width}}    vacuous if: {r['vacuous_if']}")
    return "\n".join(lines)


PLAN_OPTION = typer.Option(
    "--plan", callback=plan_folder, help="Plan dir (default: the plan of this branch's run)."
)
RUNBOOK_OPTION = typer.Option("--runbook", help="Also select every op in the repo runbook.")
RUN_OPTION = typer.Option(
    "--run", help="A run's ops instead of a plan's: a planless fix's pinned declaration."
)
HARNESS_OPTION = typer.Option(
    "--harness", help="The harness that walked the op's rows (default: operator)."
)
MODEL_OPTION = typer.Option("--model", help="The model that walked them (default: human).")


def _interactive() -> bool:
    """An operator at a terminal (the artifact gate's predicate); a seam for tests."""
    from fr.artifacts.trigger import is_interactive

    return is_interactive()


def _branch_plan(verb: str, root: Path) -> Path | None:
    """`plan_of_current_branch`, refusing (exit 2) one that is not in the checkout."""
    from fr.acceptance.model import AcceptanceError

    try:
        return plan_of_current_branch(root)
    except AcceptanceError as e:
        _refuse(str(e), verb)


def _plan_dir(verb: str, plan: Path | None) -> tuple[Path, Path]:
    """`(repo root, plan dir)`, refusing (exit 2) when either cannot be found."""
    from fr.artifacts.clean_layout import unlinked
    from fr.artifacts.paths import live_space
    from fr.git import repo_root as git_repo_root
    from fr.ops.trust import leaves_by_link, named_below
    from fr.settings import SettingsError

    try:
        root = git_repo_root(Path.cwd())
    except Exception:  # noqa: BLE001 — any git failure means "not in a repo"
        _refuse("not inside a git repository", verb)
    plan_dir = (root / plan) if plan is not None else _branch_plan(verb, root)
    if plan_dir is None:
        _refuse("no run on this branch records a plan; pass --plan <dir>", verb)
    if (left := leaves_by_link(root, plan_dir)) is not None:
        _refuse(f"{plan_dir} leads out of the checkout through a link (to {left})", verb)
    try:  # under quiet and stealth a plan is on the placement branch, where nothing is a link
        space = live_space(root)
        if space is not None and (rel := named_below(space.root, plan_dir)) is not None:
            unlinked(space.root, space.root / rel)
    except SettingsError as e:
        _refuse(str(e), verb)
    if not plan_dir.is_dir():
        _refuse(f"no plan at {plan_dir}", verb)
    return root, plan_dir


def _source(verb: str, plan: Path | None, run: str | None) -> OpsSource:
    """The op source a verb works on: `--run`'s pinned declaration (or plan), else the plan
    `_plan_dir` finds. Refuses (exit 2) both at once, and a source whose pin does not hold."""
    from fr.git import repo_root as git_repo_root
    from fr.ops.source import SourceError, plan_source, run_source

    if run is None:
        return plan_source(*_plan_dir(verb, plan))
    if plan is not None:  # the plan of a named run (the DevOps stage passes both)
        root, plan_dir = _plan_dir(verb, plan)
        try:
            named = run_source(root, run)
        except SourceError as e:
            _refuse(str(e), verb)
        if named.plan_dir is None or named.plan_dir.resolve() != plan_dir.resolve():
            _refuse(f"--run {run} and --plan {plan} name two sources: pass one", verb)
        return named
    try:
        root = git_repo_root(Path.cwd())
    except Exception:  # noqa: BLE001 — any git failure means "not in a repo"
        _refuse("not inside a git repository", verb)
    try:
        return run_source(root, run)
    except SourceError as e:
        _refuse(str(e), verb)


def _current_fingerprint(
    verb: str, ops: Sequence[LoadedOp], config: OpsConfig, root: Path, source: OpsSource
) -> tuple[dict[str, str], dict[str, str]]:
    """The op set's fingerprint with HEAD's committed tree (minus fr's evidence files),
    and that tree. Refuses (exit 2) while any other path is uncommitted: a probe runs
    only against what a commit pins, so a grant names exactly what it trusted. Under quiet
    and stealth the tree also holds the plan directory's files and the configuration
    space's `.fr/ops.yaml` by blob (spec 2026-12-01-gate-blockers-shared R16)."""
    from fr.git import GitUnavailableError
    from fr.ops import trust
    from fr.ops.load import OpsLoadError
    from fr.settings import SettingsError

    try:
        dirty = trust.dirty_paths(root)
        tree = trust.head_tree(root)
    except GitUnavailableError as e:
        _refuse(f"cannot read the committed tree: {e}", verb)
    try:
        tree = dict(sorted({**tree, **source.trust_tree()}.items()))
    except (GitUnavailableError, OpsLoadError, SettingsError, OSError, ValueError) as e:
        _refuse(f"cannot read the ops as the stage reads them: {e}", verb)
    if dirty:
        _refuse(
            "paths have uncommitted changes; probes run only against committed "
            "code: " + trust.shown_paths(dirty),
            verb,
        )
    try:
        fp = trust.fingerprint(ops, config, root, code_tree=trust.tree_digest(tree))
    except trust.EscapingLinkError as e:
        _refuse(str(e), verb)
    return dict(sorted({**fp, **source.fingerprint_extra()}.items())), tree


@dataclass
class Selection:
    """What a verb works on: the loaded ops, the ones it selected in `needs` order,
    and the repo's `.fr/ops.yaml`. ONE selection for `status` and `apply`, whether the
    ops come from a plan or a run's declaration (`source`)."""

    root: Path
    source: OpsSource
    opset: OpSet
    ordered: list[LoadedOp]
    config: OpsConfig
    fingerprint: dict[str, str]
    tree: dict[str, str]


def _closure(ids: Sequence[str], ops: Sequence[LoadedOp]) -> list[LoadedOp]:
    """`ids` and every op they need, transitively, in carrier order."""
    book = {lo.op.id: lo for lo in ops}
    wanted: set[str] = set()
    stack = list(ids)
    while stack:
        oid = stack.pop()
        if oid in wanted or oid not in book:
            continue
        wanted.add(oid)
        stack.extend(book[oid].op.needs)
    return [lo for lo in ops if lo.op.id in wanted]


def _require_known(
    verb: str, ids: Sequence[str], opset: OpSet, plan_dir: Path | None, root: Path, runbook: bool
) -> None:
    """Refuse (exit 2) naming every requested id no loaded op carries; say `--runbook`
    for one that exists only in the runbook."""
    from fr.ops.load import load_ops

    have = {lo.op.id for lo in opset.ops}
    missing = [i for i in ids if i not in have]
    if not missing:
        return
    in_book = (
        {lo.op.id for lo in load_ops(plan_dir, root, runbook=True).ops}
        if not runbook and plan_dir is not None
        else set()
    )
    parts = [
        f"{i!r} (exists only in the runbook: pass --runbook)" if i in in_book else repr(i)
        for i in missing
    ]
    _refuse(f"no such op: {', '.join(parts)}", verb)


def _select(
    verb: str,
    op_id: str | None,
    plan: Path | None,
    runbook: bool,
    phase: str | None,
    *,
    with_needs: bool = False,
    run: str | None = None,
) -> Selection:
    """Load and order the selected ops; refuses (exit 2) on a bad carrier, a cycle, an
    unknown `needs`. `with_needs` (apply) pulls an op's whole `needs` closure in."""
    from fr.ops.engine import OrderError, order
    from fr.ops.load import OpsLoadError, load_ops_config
    from fr.ops.source import SourceError

    if phase is not None and phase not in PHASES:
        _refuse(f"--phase must be one of {', '.join(PHASES)} (got {phase!r})", verb)
    source = _source(verb, plan, run)
    root = source.root
    ids = (op_id,) if op_id else ()
    try:
        opset = source.load(runbook=runbook, ids=() if with_needs else ids)
        config = load_ops_config(root)
        if with_needs and ids:
            _require_known(verb, ids, opset, source.plan_dir, root, runbook)
            selected = _closure(ids, opset.ops)
        else:
            selected = [lo for lo in opset.ops if phase is None or lo.op.phase == phase]
        # A filter narrows the selection, never what exists: a need on a loaded op
        # of the other phase, or (for one op id) on any op, is known, not unknown.
        known = {lo.op.id for lo in opset.ops}
        if ids and not with_needs:
            known |= {n for lo in selected for n in lo.op.needs}
        ordered = order(selected, known=known)
    except (OpsLoadError, OrderError, SourceError) as e:
        _refuse(str(e), verb)
    for warning in opset.warnings:
        typer.echo(f"fr ops {verb}: warning: {warning}", err=True)
    fp, tree = _current_fingerprint(verb, opset.ops, config, root, source)
    return Selection(root, source, opset, ordered, config, fp, tree)


def _require_trust(verb: str, sel: Selection, runbook: bool) -> None:
    """Refuse (exit 2) unless the operator trusted exactly this op set (R19)."""
    from fr.ops.trust import load_trust, shown_paths

    trusted = load_trust(sel.root, sel.source.key)
    changes = diff(sel.fingerprint, trusted)
    if not changes.untrusted:
        return
    since = f"changed since the grant of {trusted.granted}" if trusted else "never trusted"
    lines = changes.lines()
    if trusted is not None and CODE_KEY in changes.changed:
        paths = tree_changes(trusted.tree, sel.tree)
        lines.append("paths changed: " + (shown_paths(paths) or "(unknown)"))
    # Under quiet and stealth the plan lies in the feature root, outside the checkout.
    _refuse(
        f"the op set is not trusted ({since}); no probe ran.\n  "
        + "\n  ".join(lines)
        + f"\nReview the probes, then run `fr ops trust {sel.source.selector}"
        + (" --runbook" if runbook else "")
        + "`.",
        verb,
    )


def _post_merge_forge(root: Path) -> tuple[Any, str]:
    """The forge client and `OWNER/REPO` of the checkout at *root*'s origin; a seam for tests.
    Raises `OSError` when no origin names the repo."""
    from fr import _hosts
    from fr.hostclient import client_for_repo

    repo = _hosts.origin_slug(root)
    if repo is None:
        raise OSError("no `origin` remote here names the PR's repo")
    return client_for_repo(root), repo


def _require_post_merge_ready(verb: str, sel: Selection, ops: Sequence[LoadedOp]) -> None:
    """Review p5-r2: a planless run's post-merge op runs (or closes) only once its PR merged at
    the head its obligations bind and no earlier landing holds its `ops-post` instance
    (`fr.ops.post_ready`). Refuses (exit 2) naming why; a read that fails refuses too."""
    from fr.ghclient import UnsupportedForgeOperation
    from fr.git import remote_default_ref
    from fr.hostclient import FORGE_ERRORS
    from fr.ops.order import OrderReadError, order_window
    from fr.ops.post_ready import post_instances, refusal
    from fr.triage.gitseam import Checkout, GitError, git
    from fr.verification.lifecycle import ObligationsUnknownError

    if sel.source.plan_dir is not None or sel.source.run is None or not post_instances(ops):
        return

    def subjects() -> list[str]:
        default = remote_default_ref(sel.root)
        if not isinstance(default, str):
            raise GitError("the default branch of this checkout cannot be read")
        return git(["log", "--first-parent", "--format=%s", default], sel.root).splitlines()

    def follows(verified: str, merged: str) -> bool:
        return Checkout.at(sel.root).landed_succession(verified, merged)

    unread: tuple[type[Exception], ...] = (
        *FORGE_ERRORS, UnsupportedForgeOperation, GitError, OrderReadError, OSError,
        ObligationsUnknownError,
    )  # fmt: skip
    try:
        why = refusal(sel.source, ops, connect=lambda: _post_merge_forge(sel.root),
                      subjects=subjects, follows=follows,
                      window=lambda: order_window(sel.root))  # fmt: skip
    except unread as exc:
        why = f"whether its post-merge ops may run cannot be read ({exc}); nothing ran"
    if why is not None:
        _refuse(why, verb)


def _require_ops_profile(verb: str, plan: Path | None, run: str | None = None) -> None:
    """`apply`, `attest`, `prove` and `seal` refuse (exit 2) outside an ops profile (R6), printing
    the ops-workspace route."""
    from fr.git import repo_root as git_repo_root
    from fr.ops.profile import ProfilesUnreadError, in_ops_profile, refusal_route

    try:
        root = git_repo_root(Path.cwd())
    except Exception:  # noqa: BLE001
        _refuse("not inside a git repository", verb)
    try:
        inside = in_ops_profile(root)
    except ProfilesUnreadError as e:
        _refuse(f"{e}; nothing ran", verb)
    if inside:
        return
    folder = plan if plan is not None or run is not None else _branch_plan(verb, root)
    slug = run if run is not None else plan_id(folder) if folder is not None else "<slug>"
    _refuse(refusal_route(root, slug=slug), verb)


def _outside_needs(sel: Selection) -> list[LoadedOp]:
    """Loaded ops the selection needs but does not include (the other phase, the
    runbook): `apply` checks them and refuses unless they are DONE or N/A."""
    chosen = {lo.op.id for lo in sel.ordered}
    needed = {n for lo in sel.ordered for n in lo.op.needs} - chosen
    return [lo for lo in sel.opset.ops if lo.op.id in needed]


def _runners(sel: Selection):  # type: ignore[no-untyped-def]
    from fr.ops.engine import ShellRunner
    from fr.ops.evidence import JournalEvidence
    from fr.ops.identity import LiveIdentities

    return (
        ShellRunner(
            sel.root, passthrough=sel.config.env_passthrough, timeout=sel.config.timeout_seconds
        ),
        LiveIdentities(sel.config, sel.root),
        JournalEvidence(sel.root, sel.source.key, sel.source.journals()),
    )


def _recorder(sel: Selection, rec: Recording, rows: OpRows | None = None):  # type: ignore[no-untyped-def]
    """`record_op` for the selected source, each entry committed as it is written (gh#1990):
    a planless run's go to its debug journal, or its `after-merge/` part once it merged. With
    *rows*, the walks an entry settles are written and committed with it (spec
    2026-12-batch-premerge-ops-coverage R10)."""
    from fr.ops.evidence import record_op

    src = sel.source
    where: dict[str, Any] = {}
    if src.journal_name is not None:
        where = {"journal": src.journal(), "read": src.journals() or ()}

    def record(**kw: object) -> object:
        phase = kw.get("phase")
        return rec.write(
            lambda: record_op(sel.root, src.journal_name or src.key, **kw, **where),  # type: ignore[arg-type]
            phase=str(phase) if phase else None,
            after=rows.after if rows is not None else None,
        )

    return record


def _op_rows(verb: str, sel: Selection, selected: Sequence[LoadedOp]) -> OpRows | None:
    """The rows the *selected* ops name, resolved before any op runs (R10): refuses (exit 2)
    an unknown row, an unreadable fragment and one with uncommitted changes, nothing run."""
    from fr.ops.evidence import JournalEvidence
    from fr.ops.row_walks import RowWalkError, resolve

    src = sel.source

    def evidence() -> JournalEvidence:
        return JournalEvidence(sel.root, src.key, src.journals())

    try:
        return resolve(src, sel.opset.ops, selected, evidence)
    except RowWalkError as e:
        _refuse(f"{e}; nothing ran", verb)


def _say_walks(rows: OpRows | None) -> None:
    for line in rows.lines if rows is not None else ():
        typer.echo(f"row {line}")


def _recording(sel: Selection):  # type: ignore[no-untyped-def]
    """The `recording` of the selected source's evidence file."""
    from fr.ops.record_commit import recording

    src = sel.source
    return recording(sel.root, src.key, src.journal() if src.journal_name else None)


def _prompt() -> TtyPrompt:
    """The operator's terminal; a seam for tests."""
    from fr.ops.apply import TtyPrompt

    return TtyPrompt()


def _report_ready(sel: Selection, runner: Any) -> int:
    """R11, for the DevOps stage's stage 3: each selected op's `ready:` probe (no identity
    variables, like `apply`'s), READY or NOT READY with its reason; 0 when all pass."""
    from fr.ops.engine import runner_secrets
    from fr.ops.mask import last_line, sanitise_reason

    probed = [lo for lo in sel.ordered if lo.op.ready]
    if not probed:
        typer.echo("no selected op declares `ready:`")
        return 0
    failed = 0
    for lo in probed:
        rc, out = runner(lo.op.ready, {})
        line = last_line(out)
        if rc == 0:
            typer.echo(f"READY      {lo.op.id}")
            continue
        failed += 1
        why = sanitise_reason(line, runner_secrets(runner)) or f"exit {rc}"
        typer.echo(f"NOT READY  {lo.op.id}: {why}")
    return 1 if failed else 0


@ops_app.command("status")
def status(
    op_id: Annotated[str | None, typer.Argument(help="One op to report.")] = None,
    plan: Annotated[Path | None, PLAN_OPTION] = None,
    runbook: Annotated[bool, RUNBOOK_OPTION] = False,
    phase: Annotated[str | None, typer.Option("--phase", help="pre-merge | post-merge")] = None,
    as_json: Annotated[bool, typer.Option("--json", help="One JSON row per op.")] = False,
    explain: Annotated[
        bool, typer.Option("--explain", help="Show what a vacuous probe would look like.")
    ] = False,
    ready: Annotated[
        bool,
        typer.Option(
            "--ready",
            help="Only run each selected op's `ready:` probe: exit 0 once every one passes.",
        ),
    ] = False,
    run: Annotated[str | None, RUN_OPTION] = None,
) -> None:
    """Report each selected op's state, running its probes. Writes nothing.

    Probes are repo-authored code: they run only once `fr ops trust` accepted
    this exact op set, and status refuses (exit 2) while it differs."""
    from fr.ops.engine import exit_code
    from fr.ops.engine import status as op_status
    from fr.ops.profile import ProfilesUnreadError, in_ops_profile

    sel = _select("status", op_id, plan, runbook, phase, run=run)
    try:
        if not in_ops_profile(sel.root):
            typer.echo(PROFILE_WARNING, err=True)
    except ProfilesUnreadError as e:
        typer.echo(
            f"fr ops status: {e}, so whether this is an ops profile is unknown; checks run with "
            "this environment's credentials",
            err=True,
        )
    _require_trust("status", sel, runbook)

    runner, identities, journal = _runners(sel)
    if ready:
        raise typer.Exit(code=_report_ready(sel, runner))
    rows = op_status(sel.ordered, runner=runner, identities=identities, journal=journal)
    payload = [r.as_row() for r in rows]
    if as_json:
        typer.echo(json.dumps(payload, indent=2))
    elif payload:
        typer.echo(render_text(payload, explain=explain))
    else:
        typer.echo("no ops selected")
    raise typer.Exit(code=exit_code(rows))


@ops_app.command("apply")
def apply(
    op_id: Annotated[str | None, typer.Argument(help="One op (and what it needs).")] = None,
    plan: Annotated[Path | None, PLAN_OPTION] = None,
    runbook: Annotated[bool, RUNBOOK_OPTION] = False,
    phase: Annotated[str | None, typer.Option("--phase", help="pre-merge | post-merge")] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Confirm non-mutating ops.")] = False,
    yes_mutating: Annotated[
        bool, typer.Option("--yes-mutating", help="Also confirm mutating ops.")
    ] = False,
    run: Annotated[str | None, RUN_OPTION] = None,
    again: Annotated[
        bool,
        typer.Option(
            "--again",
            help="Record an op its check closes again, as a new entry with a new walk of its "
            "rows (the DevOps stage passes it when the earlier record does not count there).",
        ),
    ] = False,
) -> None:
    """Apply one op, or a whole phase, in `needs` order; stop at the first failure.

    Each op is checked first and skipped when DONE or N/A. Runs only in an ops profile
    and only on a trusted op set (`fr ops trust`)."""
    from fr.ops.apply import ApplyRefused, ShellApplier, apply_ops
    from fr.ops.engine import OrderError

    if (op_id is None) == (phase is None):
        _refuse("name one op or pass --phase pre-merge|post-merge", "apply")
    _require_ops_profile("apply", plan, run)
    sel = _select("apply", op_id, plan, runbook, phase, with_needs=True, run=run)
    if plan is None and any(lo.runbook for lo in sel.ordered):
        _refuse("a runbook op's evidence needs a named plan: pass --plan <dir>", "apply")
    _require_trust("apply", sel, runbook)
    _require_post_merge_ready("apply", sel, sel.ordered)
    rows = _op_rows("apply", sel, sel.ordered)

    runner, identities, journal = _runners(sel)
    try:
        with _recording(sel) as rec:

            def settle(lo: LoadedOp) -> list[str]:
                """R13: the walk an op closed earlier still owes, its apply not run."""
                if rows is None or not lo.op.rows:
                    return []
                before = len(rows.lines)
                rec.walks(lambda: rows.write(lo.op.rows), lo.op.id)
                return rows.lines[before:]

            result = apply_ops(
                sel.ordered,
                runner=runner,
                applier=ShellApplier(
                    sel.root,
                    passthrough=sel.config.env_passthrough,
                    timeout=sel.config.timeout_seconds,
                ),
                identities=identities,
                journal=journal,
                prompt=_prompt(),
                record=_recorder(sel, rec, rows),
                yes=yes,
                yes_mutating=yes_mutating,
                known={lo.op.id for lo in sel.opset.ops},
                outside=_outside_needs(sel),
                settle=settle,
                again=again,
            )
    except ApplyRefused as e:
        for step in e.result.steps if e.result else ():
            typer.echo(step.message)
        _refuse(str(e), "apply")
    except OrderError as e:
        _refuse(str(e), "apply")
    for step in result.steps:
        typer.echo(step.message)
    _say_walks(rows)
    if not result.steps:
        typer.echo("no ops selected")
    if result.needs_attestation:
        typer.echo(
            "needs attestation (applied, nothing to check): "
            + ", ".join(result.needs_attestation)
            + " — run `fr ops attest <op> --note …`"
        )
    if result.needs_proof:
        typer.echo(
            "needs a recorded proof: "
            + ", ".join(result.needs_proof)
            + " — run `fr ops prove <op> --note …`"
        )
    raise typer.Exit(code=0 if result.ok else 1)


@ops_app.command("attest")
def attest(
    op_id: Annotated[str, typer.Argument(help="The UNVERIFIABLE op to close.")],
    note: Annotated[str, typer.Option("--note", help="What you did or saw.")],
    plan: Annotated[Path | None, PLAN_OPTION] = None,
    runbook: Annotated[bool, RUNBOOK_OPTION] = False,
    run: Annotated[str | None, RUN_OPTION] = None,
    harness: Annotated[str, HARNESS_OPTION] = "operator",
    model: Annotated[str, MODEL_OPTION] = "human",
) -> None:
    """Close an UNVERIFIABLE op as DONE (attested), at a terminal, in an ops profile.

    Status and the PR body always show it apart from a checked op. For an op that names
    acceptance rows the record names the PR head and the op's text, and walks the rows."""
    _close_by_word("attest", op_id, note, plan, runbook, run, harness=harness, model=model)


@ops_app.command("prove")
def prove(
    op_id: Annotated[str, typer.Argument(help="The `check: proof` op to close.")],
    note: Annotated[str, typer.Option("--note", help="What proved it.")],
    plan: Annotated[Path | None, PLAN_OPTION] = None,
    runbook: Annotated[bool, RUNBOOK_OPTION] = False,
    run: Annotated[str | None, RUN_OPTION] = None,
    harness: Annotated[str, HARNESS_OPTION] = "operator",
    model: Annotated[str, MODEL_OPTION] = "human",
) -> None:
    """Record the proof of a `check: proof` op as DONE (proof), at a terminal, in an ops profile.

    No probe can close such an op; this records what you ran and saw. Status and the
    PR body show it apart from an attested op. For an op that names acceptance rows the record
    names the PR head and the op's text, and walks the rows."""
    _close_by_word("prove", op_id, note, plan, runbook, run, harness=harness, model=model)


def _close_by_word(
    verb: str,
    op_id: str,
    note: str,
    plan: Path | None,
    runbook: bool,
    run: str | None = None,
    *,
    harness: str = "operator",
    model: str = "human",
) -> None:
    """`attest` and `prove`: one op, closed on the operator's word, recorded once."""
    from fr.ops.attest import AttestRefused, attest_op, prove_op
    from fr.ops.binding import BindingError, bind

    _require_ops_profile(verb, plan, run)
    sel = _select(verb, op_id, plan, runbook, None, with_needs=True, run=run)
    lo = next((x for x in sel.opset.ops if x.op.id == op_id), None)
    if lo is None:
        _refuse(f"no op {op_id!r}", verb)
    if lo.runbook and plan is None:
        _refuse("a runbook op's evidence needs a named plan: pass --plan <dir>", verb)
    _require_trust(verb, sel, runbook)
    _require_post_merge_ready(verb, sel, [lo])
    for value, flag in ((harness, "--harness"), (model, "--model")):
        if not value.strip() or "\n" in value or "\r" in value:
            _refuse(f"{flag} must be one non-empty line", verb)
    try:
        binding = bind(sel.source, lo, harness.strip(), model.strip())
    except BindingError as e:
        _refuse(f"{e}; nothing written", verb)
    rows = _op_rows(verb, sel, [lo])
    runner, identities, journal = _runners(sel)
    close = prove_op if verb == "prove" else attest_op
    try:
        with _recording(sel) as rec:
            row = close(
                lo,
                note=note,
                runner=runner,
                identities=identities,
                journal=journal,
                prompt=_prompt(),
                record=_recorder(sel, rec, rows),
                binding=binding,
            )
    except AttestRefused as e:
        _refuse(str(e), verb)
    typer.echo(f"{op_id}: {row.label}")
    _say_walks(rows)


@ops_app.command("trust")
def trust(
    plan: Annotated[Path | None, PLAN_OPTION] = None,
    runbook: Annotated[bool, RUNBOOK_OPTION] = False,
    run: Annotated[str | None, RUN_OPTION] = None,
) -> None:
    """Show every probe and command of the selected ops, then record your trust.

    The record needs a confirmation at a terminal. It says that you trust this exact
    set, and lives in your own store outside the repo (a journal line records it
    for audit). Probes are repo-authored code; nothing runs them until then. A run's
    grant holds its pinned declaration: a changed declaration is never trusted by it."""
    from fr.ops.load import OpsLoadError, load_ops_config
    from fr.ops.record_commit import recording
    from fr.ops.source import SourceError
    from fr.ops.trust import describe, grant_source_trust, grant_trust, load_trust, set_hash

    source = _source("trust", plan, run)
    root = source.root
    try:
        opset = source.load(runbook=runbook)
        config = load_ops_config(root)
    except (OpsLoadError, SourceError) as e:
        _refuse(str(e), "trust")
    fp, tree = _current_fingerprint("trust", opset.ops, config, root, source)
    trusted = load_trust(root, source.key)
    if trusted is not None and trusted.sha256 == set_hash(fp):
        typer.echo(f"already trusted (granted {trusted.granted}); nothing written")
        return
    typer.echo(describe(opset.ops, config, root))
    changes = diff(fp, trusted)
    if trusted is not None:
        typer.echo(f"since the grant of {trusted.granted}: " + "; ".join(changes.lines()))
    if not _interactive():
        _refuse("trust is granted only at a terminal; nothing written", "trust")
    if not typer.confirm(f"Trust these {len(opset.ops)} op(s) to run on this machine?"):
        typer.echo("not trusted; nothing written")
        raise typer.Exit(code=1)
    journal = source.journal() if source.journal_name else None
    with recording(root, source.key, journal) as rec:
        entry = rec.write(
            lambda: (
                grant_trust(root, source.key, fp, tree=tree)
                if journal is None
                else grant_source_trust(root, source.key, journal, fp, tree=tree)
            )
        )
    typer.echo(f"trusted: {entry.id} (sha256 {set_hash(fp)}); the grant is yours, not the repo's")


# --- safety helpers (R10): generic, tool-neutral ---------------------------------


def _helper_root(verb: str) -> Path:
    from fr.git import repo_root as git_repo_root

    try:
        return git_repo_root(Path.cwd())
    except Exception:  # noqa: BLE001
        _refuse("not inside a git repository", verb)


def _read_settings(root: Path) -> dict[str, Any]:
    """`.fr/ops.yaml`'s probe settings, as `--from` reads them (like an identity's)."""
    from fr.ops.load import OpsLoadError, load_ops_config

    try:
        config = load_ops_config(root)
    except OpsLoadError as e:
        _refuse(str(e))
    return {"passthrough": config.env_passthrough, "timeout": config.timeout_seconds}


@ops_app.command("seal")
def seal(
    encrypt: Annotated[
        str,
        typer.Option(
            "--encrypt",
            help="Command that writes ciphertext to {out}; {in} is a 0600 plaintext temp "
            "file outside the repo (filled from stdin), {target} the target's path, shell-quoted.",
        ),
    ],
    target: Annotated[Path, typer.Option("--target", help="The file to replace with {out}.")],
) -> None:
    """Encrypt stdin into --target without ever leaving plaintext behind.

    The target changes only when the command exits 0 and wrote a non-empty {out}.
    Runs only in an ops profile."""
    import sys

    from fr.ops import helpers

    _require_ops_profile("seal", None)
    root = _helper_root("seal")
    try:
        rc = helpers.seal(encrypt, target, sys.stdin.buffer.read(), repo_root=root)
    except helpers.HelperError as e:
        _refuse(str(e), "seal")
    if rc != 0:
        typer.echo(
            f"fr ops seal: the encrypt command failed (exit {rc}); {target} is unchanged", err=True
        )
    raise typer.Exit(code=rc)


@ops_app.command("secret")
def secret(
    source: Annotated[str, typer.Option("--from", help="Command that prints the value.")],
    command: Annotated[
        list[str], typer.Argument(help="Command to run; it reads the value on stdin.")
    ],
) -> None:
    """Read a value live and pass it to COMMAND on stdin; never to stdout."""
    from fr.ops import helpers

    root = _helper_root("secret")
    try:
        rc = helpers.secret(source, command, repo_root=root, **_read_settings(root))
    except helpers.HelperError as e:
        _refuse(str(e), "secret")
    raise typer.Exit(code=rc)


@ops_app.command("clip")
def clip(
    source: Annotated[str, typer.Option("--from", help="Command that prints the value.")],
) -> None:
    """Put a value on the clipboard."""
    from fr.ops import helpers

    root = _helper_root("clip")
    try:
        rc = helpers.clip(source, repo_root=root, **_read_settings(root))
    except helpers.HelperError as e:
        _refuse(str(e), "clip")
    raise typer.Exit(code=rc)


@ops_app.command("scratch")
def scratch(
    cleanup: Annotated[str, typer.Option("--cleanup", help="Command run on any exit.")],
    command: Annotated[list[str], typer.Argument(help="Command to run.")],
) -> None:
    """Run COMMAND, then --cleanup on success, failure, Ctrl-C or SIGTERM."""
    from fr.ops import helpers

    raise typer.Exit(code=helpers.scratch(cleanup, command))


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    """Replace `path` with `data` byte for byte (no newline translation), atomically."""
    import os
    import tempfile

    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        if path.exists():
            os.chmod(tmp, path.stat().st_mode & 0o7777)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


@ops_app.command("stub")
def stub(
    plan: Annotated[Path | None, PLAN_OPTION] = None,
    run: Annotated[str | None, typer.Option("--run", help="Preview a debug fix checklist.")] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Write ops.yaml and the spec edits.")] = False,
) -> None:
    """Propose an op stub per ops-post command step of a plan's spec and per acceptance row a
    person walks before the merge that no op names, or with --run preview a planless fix's
    checklist.

    With --plan: prints the stubs and the `(op: step-<n>)` pointers and writes nothing;
    `--yes` writes `ops.yaml` (at the ops kind's current schema_version) and the spec. Each
    stub's `check:` is `TODO`: replace it with a real probe (R11), or with `proof` for a walk a
    person proves. With --run: a read-only checklist of the debug run's cause, fixed findings
    and uncovered rows, for its `followup` declaration; it takes neither --plan nor --yes."""
    import yaml

    from fr.ops.load import OPS_FILE, OpsLoadError, load_ops, ops_none
    from fr.ops.stub import StubError, append_ops, apply_edits, propose
    from fr.parser import parse
    from fr.spec import TestPlanHeadingError
    from fr.verification.exit import exit_for_spec

    if run is not None:
        from fr.git import GitUnavailableError, repo_root
        from fr.ops.debug_stub import checklist

        if yes or plan is not None:
            _refuse("--run is preview only; it takes neither --yes nor --plan", "stub")
        try:
            typer.echo("\n".join(checklist(repo_root(Path.cwd()), run)))
        except (ValueError, GitUnavailableError) as exc:
            _refuse(str(exc), "stub")
        return
    root, plan_dir = _plan_dir("stub", plan)
    try:
        parsed = parse(plan_dir)
        if parsed.spec_path is None:
            _refuse("the plan has no spec to read", "stub")
        spec = parsed.spec_file or root / parsed.spec_path
        if ops_none(plan_dir) is not None:
            _refuse("the plan's ops.yaml says `none:`; remove it first", "stub")
        existing = {lo.op.id for lo in load_ops(plan_dir, root).ops}
        spec_bytes = spec.read_bytes()
        spec_text = spec_bytes.decode()
        new_ops, edits = propose(
            spec_text,
            existing,
            exit_for_spec(root, parsed.spec_path).gates,
            source=parsed.spec_path,
        )
        new_spec = apply_edits(spec_text, edits)
        walks, named = _walk_stubs(
            root, parsed, plan_dir, existing | {str(o["id"]) for o in new_ops}
        )
        new_ops += walks
    except (StubError, OpsLoadError, ValueError, OSError, TestPlanHeadingError) as e:
        _refuse(str(e), "stub")  # a `CoverageError` too: it names the read that failed
    for line in named:
        typer.echo(line)
    if not new_ops and named:
        return
    if not new_ops:
        typer.echo(
            "fr ops stub: no ops-post command step without an op pointer, and no pre-merge "
            "row without an op"
        )
        return
    ops_path = plan_dir / OPS_FILE
    try:
        ops_bytes = ops_path.read_bytes() if ops_path.is_file() else None
        ops_text = append_ops(ops_bytes.decode() if ops_bytes is not None else None, new_ops)
    except (StubError, ValueError, OSError) as e:
        _refuse(str(e), "stub")
    typer.echo(yaml.safe_dump({"ops": new_ops}, sort_keys=False).rstrip())
    for edit in edits:
        typer.echo(
            f"{parsed.spec_path}: step {edit.n}: {edit.old.strip()}\n  -> {edit.new.strip()}"
        )
    if not yes:
        typer.echo("fr ops stub: nothing written; pass --yes to write")
        return
    # the spec first: if ops.yaml then fails, the spec is restored, and a re-run sees
    # no pointers and no stubs (review p3-r6)
    _write_bytes_atomic(spec, new_spec.encode())
    try:
        _write_bytes_atomic(ops_path, ops_text.encode())
    except BaseException:
        _write_bytes_atomic(spec, spec_bytes)
        raise
    typer.echo(f"fr ops stub: wrote {len(new_ops)} op(s) to {ops_path} and the spec")


def _publish_forge(root: Path) -> Any:
    """The forge client of the checkout at *root*; a seam for tests."""
    from fr.hostclient import client_for

    return client_for(root)


@ops_app.command("publish")
def publish(
    run: Annotated[
        str, typer.Option("--run", help="The delivered run whose changed ops go on its open PR.")
    ],
) -> None:
    """Publish a delivered run's changed ops on its open PR: its gate labels and its marker.

    Run it from the feature's workspace once the changed ops are committed and pushed. It needs
    no new delivery and no new PR head. It removes gate:ops-pre-passed when that pass no longer
    covers what the run owes, and never adds a pass. A refusal writes nothing."""
    from fr.commands.ops_gate_cmd import recorded_open
    from fr.git import repo_root
    from fr.ops.publish import PublishRefused
    from fr.ops.publish import publish as publish_ops

    try:
        root = repo_root(Path.cwd())
    except Exception:  # noqa: BLE001 — any git failure means "not in a repo"
        _refuse("not inside a git repository; run it from the feature's workspace", "publish")
    try:
        done = publish_ops(root, run, _publish_forge, recorded_open)
    except PublishRefused as exc:
        _refuse(exc.why, "publish")
    for line in done.lines(run):
        typer.echo(line)


# --- the DevOps stage (R15): its own module, registered here ------------------------

from fr.commands.ops_gate_cmd import gate as _gate  # noqa: E402

ops_app.command("gate")(_gate)
