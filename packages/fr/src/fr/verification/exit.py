"""A run's exit — spec 2026-10-14 exit-gates R1, §A.

The exit is two things: its **kinds** (the effective strategies of the run and
of every row citing its spec, `none` where no strategy applies) and its
**gates** (the run-level gate plus each such row's effective gate). One
function computes it; labels, `deliver`, the driver, the board and release all
read this and none re-derives it. The ORDER in which a gate is decided lives in
`SpecVerification.run_gate` / `.gate`, not here.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts.layout import Layout, repo_rel
from fr.gates import is_instance
from fr.verification.model import RESERVED, StrategyError
from fr.verification.resolve import resolve_strategy
from fr.verification.rows import SpecVerification, run_verification, spec_verification

if TYPE_CHECKING:
    from fr.acceptance.fold import Effective
    from fr.acceptance.model import Matrix, Row
    from fr.run.model import RunState

__all__ = ["Exit", "exit_for_spec", "is_post_merge_gate", "kind_rank", "run_exit"]

IMPLEMENTED_PLANS_REL = Path(repo_rel("plan-archived"))


def is_post_merge_gate(gate: str) -> bool:
    """Whether `gate` names a post-merge gate instance (`tester`, `ops-post@prod`): the
    base gate decides (spec 2026-11-29-tester-gate-walker R2, R5)."""
    return is_instance(gate)


def kind_rank(kind: str, repo_root: Path | None) -> int:
    """How long a kind makes the exit wait: post-merge (3) > pre-merge
    operator-driven (2) > pre-merge agent-driven (1) > `none` or unresolvable (0)."""
    if kind == RESERVED:
        return 0
    try:
        manifest = resolve_strategy(kind, repo_root)
    except StrategyError:
        return 0
    if manifest.when == "post-merge":
        return 3
    return 2 if manifest.driver == "operator" else 1


@dataclass(frozen=True)
class Exit:
    kinds: frozenset[str]
    run_gate: str
    gates: frozenset[str]
    gated_rows: tuple[Row, ...]
    rank: int
    rows: tuple[Row, ...]
    row_gates: dict[str, str]
    row_kinds: dict[str, str]
    run_kind: str
    remap_problem: str | None = None
    ops_promoted: bool = False
    """Ops gates were added because the run's plan carries ops (spec 2026-10-22-fr-ops R13)."""
    promoted: frozenset[str] = frozenset()
    """The ops gates the plan's ops promoted (`ops-pre`, `ops-post[@<env>]`; spec
    2026-12-09-gates-and-queue R29a, 2026-11-29-tester-gate-walker R2a): only these pass by
    the ops' evidence; any other ops-post instance passes by rows."""
    envs: tuple[str, ...] = ()
    """The spec's declared environments, in order (spec 2026-11-29-tester-gate-walker R1)."""
    promotion_unknown: bool = False
    """The plan's ops carrier cannot be read: which ops-post instances its ops promote is
    unknown, so none passes on walked rows alone (fail closed, l-errors-r4)."""
    awaiting: Mapping[str, Row] = field(default_factory=dict)
    """Row id -> the row with the walks recorded after the merge that wait ONLY for this
    run's own PR to carry the passed label of the gate holding the row (quiet and stealth,
    spec 2026-12-03 R6). `rows` and `gated_rows` never hold them: only that gate's own check
    reads them (`fr.ops.holds.gated_rows`)."""

    @property
    def is_gated(self) -> bool:
        """R6: gated iff the gates hold a post-merge gate."""
        return any(is_post_merge_gate(g) for g in self.gates)


def _build(verification: SpecVerification, rows: list[Row]) -> Exit:
    def kind(strategy: str | None) -> str:
        return strategy if strategy is not None else RESERVED

    from fr.settings import disabled

    # R8: under `gates: off` no gate is computed, labelled or held; strategies still run.
    gates_off = verification.repo_root is not None and disabled(verification.repo_root, "gates")
    run_gate = "none" if gates_off else verification.run_gate()
    row_gates = {r.id: "none" if gates_off else verification.gate(r) for r in rows}
    run_kind = kind(verification.run_strategy())
    row_kinds = {r.id: kind(verification.strategy(r)) for r in rows}
    kinds = {run_kind, *row_kinds.values()}
    gates = {g for g in (run_gate, *row_gates.values()) if g != "none"}
    return Exit(
        kinds=frozenset(kinds),
        run_gate=run_gate,
        gates=frozenset(gates),
        gated_rows=tuple(r for r in rows if is_post_merge_gate(row_gates[r.id])),
        rank=max(kind_rank(k, verification.repo_root) for k in kinds),
        rows=tuple(rows),
        row_gates=row_gates,
        row_kinds=row_kinds,
        run_kind=run_kind,
        remap_problem=verification.remap_problem,
        envs=verification.envs,
    )


def exit_for_spec(
    repo_root: Path,
    spec_rel: str,
    shape_default: str | None = None,
    *,
    repo: str | None = None,
    matrix: Matrix | None = None,
) -> Exit:
    """The exit of the spec at `spec_rel` (`SectionError` / `AcceptanceError`
    when its section or the matrix is unreadable). *repo* names the repository when
    `repo_root` is not a checkout (a tree materialised from a ref, spec
    2026-11-01-ops-gate-probes R5); the matrix's own `repo:` key still wins. *matrix*,
    with *repo*, is the effective matrix when the caller folded it (a quiet tree of one
    feature, folded over every merged feature's rows); default: the fold of `repo_root`.
    A *matrix* without *repo* is refused (`ValueError`), never ignored."""
    from fr.requirements import load_spec_matrix, rows_citing

    if matrix is not None and repo is None:
        raise ValueError("exit_for_spec: matrix= is read only with repo=")

    verification = spec_verification(repo_root, spec_rel, shape_default)
    if repo is None:
        matrix, spec_ref = load_spec_matrix(repo_root, spec_rel)
    else:
        if matrix is None:
            from fr.acceptance.fold import load_effective

            matrix = load_effective(repo_root)
        spec_ref = f"{matrix.repo or repo}:{spec_rel}"
    return _build(verification, rows_citing(matrix, spec_ref))


def run_plan(state: RunState) -> str | None:
    """The plan dir the run recorded, relative to an artifact root; None when it has none."""
    return next(
        (r.emitted["plan"] for r in state.steps.values() if r.emitted and r.emitted.get("plan")),
        None,
    )


def run_plan_dir(repo_root: Path, state: RunState, *, layout: Layout | None = None) -> Path | None:
    """The plan dir the run emitted, live or archived, in whichever feature root holds it
    (`fr.artifacts.emitted.file_of_run`, which raises `AcceptanceError` when several hold different
    ones); `None` when it emitted none or the plan is nowhere."""
    from fr.artifacts.emitted import file_of_run
    from fr.artifacts.layout import layout_for

    plan_rel = run_plan(state)
    if plan_rel is None:
        return None
    rels = [plan_rel, repo_rel("plan-archived", Path(plan_rel).name)]
    what = f"run {state.run}'s plan {plan_rel}"
    at = layout if layout is not None else layout_for(repo_root, read_only=True)
    return file_of_run(at, rels, what)


def _promote(exit_: Exit, repo_root: Path, state: RunState, layout: Layout | None = None) -> Exit:
    """R13: the ops gates beside the declared gates whenever the run's plan has any op:
    `ops-pre` for a pre-merge op, and for a post-merge op `ops-post@<env>` per environment,
    the unscoped `ops-post` for one with none (spec 2026-12-09-gates-and-queue R29a,
    2026-11-29-tester-gate-walker R2a)."""
    from fr.acceptance.model import AcceptanceError
    from fr.run.followup import is_debug, obligations
    from fr.settings import SettingsError, disabled

    if not is_debug(state) and (not run_plan(state) or disabled(repo_root, "gates")):
        return exit_
    try:
        source = obligations(repo_root, state, layout=layout, reviewed=state.cursor == "deliver")
    except OSError, ValueError, SettingsError, AcceptanceError:
        # An unreadable source holds both gates (l-errors-r4). It is not a gate remap
        # failure: `remap_problem` stays for a real `exit:` remap.
        both = frozenset({"ops-pre", "ops-post"})
        return replace(
            exit_,
            gates=exit_.gates | both,
            ops_promoted=True,
            promoted=both,
            promotion_unknown=True,
        )
    ops = frozenset(g for g in source.gates if g.startswith("ops-"))
    return replace(
        exit_,
        gates=exit_.gates | source.gates,
        ops_promoted=bool(ops),
        promoted=ops,
        envs=source.declaration.environments if source.declaration else exit_.envs,
    )


def run_exit(
    repo_root: Path,
    state: RunState,
    *,
    rows: Effective | None = None,
    layout: Layout | None = None,
) -> Exit:
    """The exit of a run: its spec's section bound to the shape's default, and
    the rows citing that spec, plus the ops gates when its plan has ops (R13). A run
    with no spec has the empty exit, still promoted when its plan has ops. *rows*: the
    acceptance fold, when *repo_root* is a copy that cannot give it. *layout*: where the
    artifacts are (default: the checkout's own)."""
    from fr.requirements import load_spec_effective, rows_citing

    spec_rel, verification = run_verification(repo_root, state, layout=layout)
    if spec_rel is None:
        return _promote(_build(verification, []), repo_root, state, layout)
    found, spec_ref = load_spec_effective(repo_root, spec_rel, rows, layout=layout)
    built = _build(verification, rows_citing(found.matrix, spec_ref))
    awaiting = {
        rid: a.row
        for rid, each in found.awaiting.items()
        for a in each
        if rid in built.row_gates and a.needs == (built.row_gates[rid], state.branch)
    }
    return _promote(replace(built, awaiting=awaiting), repo_root, state, layout)
