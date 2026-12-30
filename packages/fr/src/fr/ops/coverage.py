"""Which acceptance rows a person walks before the merge, and whether a tracked op names each
(spec 2026-12-batch-premerge-ops-coverage R2, R5, R6, R8, R12).

The one definition. `owed_rows`, `coverage` and `coverage_message` are pure over data; the
loaders bind their inputs: `plan_coverage` for a plan and its spec (`fr plan self-review`,
spec-review before a plan exists), `run_coverage` for a run (`deliver`, the PR body, the stub),
and `debug_coverage` for a planless debug run's declaration (the `debug` resolve). None of the
callers decides coverage again.

A row is owed when its effective strategy is pre-merge and operator-driven
(`fr.verification.effective`'s order). It is covered when a pre-merge op names it in `rows:`,
left out when `rows_without_op:` gives its reason or a whole-file `none:` leaves out every row,
and missing otherwise. A walked row is never missing. An input that cannot be read raises
`CoverageError` with the read error: unknown is never "covered".
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

from fr.ops.model import PROOF, TODO_CHECK, Op

if TYPE_CHECKING:
    from fr.acceptance.model import Row
    from fr.run.followup import Followup
    from fr.run.model import RunState
    from fr.verification.rows import SpecVerification

WALKED = "walked"
PLAN_WHERE = "the plan's ops.yaml"
DEBUG_WHERE = "the debug followup (`followup:` in the debug step's record)"


class CoverageError(ValueError):
    """An input of the coverage check could not be read; the message names the read."""


@dataclass(frozen=True)
class OwedRow:
    """A row a person walks before the merge: its id, its effective strategy, the harnesses it
    names, whether it is walked already, its scenario and what it accepts."""

    id: str
    strategy: str
    harnesses: tuple[str, ...] = ()
    walked: bool = False
    scenario: str | None = None
    acceptance: str = ""


@dataclass(frozen=True)
class Coverage:
    """What `coverage` found: every owed row, which ops name each covered one, each left-out
    row's reason, the rows with neither, and the R6 and R12 problems."""

    rows: tuple[OwedRow, ...] = ()
    covered: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    left_out: Mapping[str, str] = field(default_factory=dict)
    missing: tuple[OwedRow, ...] = ()
    problems: tuple[str, ...] = ()
    where: str = PLAN_WHERE
    """Where an op or a reason for the rows goes, as the message names it."""
    stub: str = "fr ops stub --plan <plan-dir>"
    """The command that writes the missing ops."""

    @property
    def refused(self) -> bool:
        return bool(self.missing or self.problems)


def owed_rows(rows: Iterable[Row], verification: SpecVerification) -> list[OwedRow]:
    """The rows whose effective strategy is pre-merge and operator-driven, walked or not. A
    strategy that does not resolve is left to `row_verification_issues`, which reports it."""
    from fr.verification.model import RESERVED, StrategyError
    from fr.verification.resolve import resolve_strategy

    out: list[OwedRow] = []
    for row in rows:
        name = verification.strategy(row)
        if name is None or name == RESERVED:
            continue
        try:
            manifest = resolve_strategy(name, verification.repo_root)
        except StrategyError:
            continue
        if manifest.when == "pre-merge" and manifest.driver == "operator":
            walked = row.status == WALKED
            harnesses = tuple(row.harnesses)
            out.append(OwedRow(row.id, name, harnesses, walked, row.scenario, row.acceptance))
    return out


def _closes_by_check(op: Op) -> bool:
    return op.check is not None and op.check not in (PROOF, TODO_CHECK)


def coverage(
    rows: Sequence[OwedRow],
    ops: Iterable[Op],
    left_out: Mapping[str, str],
    none: str | None,
) -> Coverage:
    """Which of *rows* the pre-merge *ops* cover, which `rows_without_op:` (*left_out*) or a
    whole-file `none:` (*none*) leaves out, which have neither, and the problems: an id that
    is no owed row, a row both covered and left out, a blank reason, and an op that closes by
    a check naming a row that names harnesses (R6, R12)."""
    known = {r.id: r for r in rows}
    covered: dict[str, list[str]] = {}
    problems: list[str] = []
    for op in ops:
        if op.phase != "pre-merge":
            continue
        for rid in op.rows:
            row = known.get(rid)
            if row is None:
                problems.append(
                    f"op `{op.id}` names `{rid}` in `rows:`, which is no acceptance row of this "
                    "run that a person walks before the merge"
                )
                continue
            covered.setdefault(rid, []).append(op.id)
            if row.harnesses and _closes_by_check(op):
                problems.append(
                    f"op `{op.id}` closes by a check, but row `{rid}` names harnesses "
                    f"({', '.join(row.harnesses)}): a check walks no harness; close it by "
                    "`check: proof` or an attestation"
                )
    for rid, reason in left_out.items():
        if rid not in known:
            problems.append(
                f"`rows_without_op:` names `{rid}`, which is no acceptance row of this run that "
                "a person walks before the merge"
            )
        elif rid in covered:
            problems.append(
                f"row `{rid}` is both proved by op {', '.join(f'`{o}`' for o in covered[rid])} "
                "and left out by `rows_without_op:`; keep one"
            )
        if not reason.strip():
            problems.append(f"`rows_without_op:` leaves out `{rid}` with no written reason")
    out_by: dict[str, str] = {r: why for r, why in left_out.items() if r in known}
    if none is not None:
        out_by.update({r.id: none for r in rows if r.id not in covered and not r.walked})
    missing = tuple(r for r in rows if not r.walked and r.id not in covered and r.id not in out_by)
    return Coverage(
        tuple(rows),
        {rid: tuple(ids) for rid, ids in covered.items()},
        out_by,
        missing,
        tuple(problems),
    )


def coverage_message(
    found: Coverage, *, where: str | None = None, stub: str | None = None, owed: bool = False
) -> str | None:
    """The refusal: each missing row with its strategy, then each problem, then both fixes,
    naming *where* the op or the reason goes and the *stub* command that writes the op (default:
    the ones *found* carries). With *owed* (spec review, before a plan exists) the rows are said
    as rows that will need ops. None when there is nothing to say."""
    if not found.refused:
        return None
    where = where if where is not None else found.where
    stub = stub if stub is not None else found.stub
    lines: list[str] = []
    if found.missing:
        if owed:
            lines.append(
                "pre-merge rows that will need ops: a person walks these acceptance rows "
                f"before the merge, so {where} must name each in an op's `rows:`, or leave it "
                "out with a reason:"
            )
        else:
            lines.append(
                "pre-merge rows with no op: a person walks these acceptance rows before the "
                f"merge, and no op in {where} names them:"
            )
        lines += [f"  `{r.id}` ({r.strategy})" for r in found.missing]
    if found.problems:
        lines.append(f"the rows the ops in {where} name are wrong:")
        lines += [f"  {p}" for p in found.problems]
    lines.append(
        f"Fix: `{stub}` proposes an op `walk-<row-id>` per row (`rows: [<row-id>]`, the walk's "
        "commands, `check: TODO`): read its commands and give it `check: proof` or a real "
        "check. Or, when nobody walks a row before this merge, write "
        f"`rows_without_op: {{<row-id>: <reason>}}` in {where}."
    )
    return "\n".join(lines)


# --- the loaders ---------------------------------------------------------------------


def _off(repo_root: Path) -> bool:
    """R8: with acceptance rows or gates off there is nothing to check."""
    from fr.settings import disabled

    return disabled(repo_root, "acceptance") or disabled(repo_root, "gates")


def _spec_rows(repo_root: Path, spec_rel: str, shape_default: str | None) -> list[OwedRow]:
    from fr.acceptance.fold import has_fragments
    from fr.acceptance.model import AcceptanceError
    from fr.requirements import load_spec_matrix, rows_citing
    from fr.verification.rows import spec_verification
    from fr.verification.spec_section import SectionError

    try:
        if not has_fragments(repo_root):
            return []  # a repo with no acceptance rows has none to walk
        matrix, spec_ref = load_spec_matrix(repo_root, spec_rel)
        verification = spec_verification(repo_root, spec_rel, shape_default)
    except (AcceptanceError, SectionError, OSError) as exc:
        raise CoverageError(f"cannot read the rows of {spec_rel}: {exc}") from exc
    return owed_rows(rows_citing(matrix, spec_ref), verification)


def plan_coverage(
    repo_root: Path,
    spec_rel: str,
    plan_dir: Path | None,
    shape_default: str | None = None,
) -> Coverage | None:
    """The coverage of the rows citing *spec_rel* by the ops of *plan_dir* (`ops.yaml` and the
    `# manual-operation` blocks of its phase files; none before the plan exists). None under
    R8. `CoverageError` naming what could not be read."""
    from fr.ops.load import OpsLoadError, load_ops, ops_left_out, ops_none

    if _off(repo_root):
        return None
    rows = _spec_rows(repo_root, spec_rel, shape_default)
    stub = plan_stub(repo_root, plan_dir)
    if plan_dir is None:
        return replace(coverage(rows, (), {}, None), stub=stub)
    try:
        ops = [lo.op for lo in load_ops(plan_dir, repo_root).ops]
        left_out, none = ops_left_out(plan_dir), ops_none(plan_dir)
    except (OpsLoadError, OSError) as exc:
        raise CoverageError(f"cannot read the ops of {plan_dir}: {exc}") from exc
    return replace(coverage(rows, ops, left_out, none), stub=stub)


def feature_rows(repo_root: Path) -> list[OwedRow]:
    """The owed rows of a run that emits no spec: those its own feature adds or amends
    (`fr.acceptance.fold.branch_row_ids`), each judged by its own `verify:` alone, as a
    run with no `## Verification` section is."""
    from fr.acceptance.fold import branch_row_ids, effective
    from fr.acceptance.model import AcceptanceError
    from fr.artifacts.layout import layout_for
    from fr.settings import SettingsError
    from fr.verification.rows import SpecVerification

    try:
        layout = layout_for(repo_root, read_only=True)
        ids = branch_row_ids(repo_root, layout)
        rows = [r for r in effective(repo_root, layout=layout).matrix.rows if r.id in ids]
    except (AcceptanceError, SettingsError, OSError) as exc:
        raise CoverageError(f"cannot read the acceptance rows of this branch: {exc}") from exc
    return owed_rows(rows, SpecVerification(repo_root))


def uncovered_feature_rows(repo_root: Path, declaration: Followup | None) -> tuple[OwedRow, ...]:
    """The rows of a debug run's feature that *declaration* (None before it is written) neither
    proves nor leaves out: what `fr ops stub --run` lists. None of them under R8."""
    if _off(repo_root):
        return ()
    if declaration is None:
        return coverage(feature_rows(repo_root), (), {}, None).missing
    found = coverage(
        feature_rows(repo_root), declaration.ops, declaration.rows_without_op, declaration.none
    )
    return found.missing


def debug_coverage(repo_root: Path, run: str, declaration: Followup) -> Coverage | None:
    """The coverage of debug run *run*'s feature rows by its *declaration* (R7). None under
    R8."""
    if _off(repo_root):
        return None
    found = coverage(
        feature_rows(repo_root), declaration.ops, declaration.rows_without_op, declaration.none
    )
    return replace(found, where=DEBUG_WHERE, stub=f"fr ops stub --run {run}")


def run_coverage(repo_root: Path, state: RunState) -> Coverage | None:
    """The coverage of run *state*: a planned run's spec rows by its plan's ops, a debug run's
    feature rows by its declaration. None under R8, and for a run with neither a spec nor a
    declaration. `CoverageError` naming what could not be read."""
    from fr.acceptance.model import AcceptanceError
    from fr.requirements import run_spec
    from fr.run.followup import is_debug
    from fr.settings import SettingsError
    from fr.verification.exit import run_plan_dir
    from fr.verification.rows import shape_default

    if is_debug(state):
        from fr.artifacts.layout import layout_for
        from fr.run.followup import declaration_path, parse_followup

        if _off(repo_root):
            return None
        try:
            path = declaration_path(layout_for(repo_root, read_only=True), state.run)
            declaration = parse_followup(path.read_text())
        except (ValueError, SettingsError, OSError) as exc:
            raise CoverageError(f"cannot read the followup of run {state.run}: {exc}") from exc
        return debug_coverage(repo_root, state.run, declaration)
    spec_rel = run_spec(state)
    if spec_rel is None:
        return None
    try:
        plan_dir = run_plan_dir(repo_root, state)
        default = shape_default(repo_root, state)
    except (AcceptanceError, ValueError, OSError) as exc:
        raise CoverageError(f"cannot read run {state.run}'s plan: {exc}") from exc
    return plan_coverage(repo_root, spec_rel, plan_dir, default)


def plan_stub(repo_root: Path, plan_dir: Path | None) -> str:
    """The command that writes a plan's missing ops (`fr ops stub --plan <dir>`)."""
    if plan_dir is None:
        return "fr ops stub --plan <plan-dir>"
    shown = plan_dir.relative_to(repo_root) if plan_dir.is_relative_to(repo_root) else plan_dir
    return f"fr ops stub --plan {shown}"
