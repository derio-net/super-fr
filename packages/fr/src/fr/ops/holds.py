"""What still holds a run's post-merge gate, by recorded evidence only (spec
2026-10-22-fr-ops R14; for both gates and their rows, spec 2026-11-27-ops-gate-truth R10).

`fr gate pass --gate ops-post --run <id>` refuses while any of the run's plan ops is not
DONE/N/A by the evidence recorded in this checkout, or any Test Plan step whose
effective gate is `ops-post` has no `ran`/`n/a` outcome (`owed` does not close one).
Nothing here runs a probe: a pass is a statement about what was recorded, never a
fresh look at the live system.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence, Set
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fr.acceptance.model import AcceptanceError, Row, Walk
from fr.acceptance.walks import head_free_walks, owed_harnesses, row_walked
from fr.artifacts.layout import layout_for
from fr.artifacts.paths import plan_id
from fr.gates import POST_MERGE_OPS_GATE as OPS
from fr.gates import GateInstance, read_old_gate
from fr.journal.model import (
    STEP_OUTCOME_RE,
    JournalEntry,
    JournalScope,
    entries_at,
    journal_file_problem,
    journal_files,
)
from fr.ops.testplan import steps_gated
from fr.spec import Step

if TYPE_CHECKING:
    from fr.artifacts.layout import Layout
    from fr.ops.evidence import JournalEvidence
    from fr.ops.load import LoadedOp
    from fr.ops.model import Op
    from fr.run.model import RunState
    from fr.verification.exit import Exit


def _spec_file(repo_root: Path, state: RunState, layout: Layout | None = None) -> Path | None:
    from fr.archive import resolve_local_spec
    from fr.requirements import run_spec, run_spec_file

    if (found := run_spec_file(repo_root, state, layout=layout)) is not None:
        return found
    spec_rel = run_spec(state)
    if layout is not None or not spec_rel:
        return None
    return resolve_local_spec(repo_root, spec_rel)


def _latest_step_entries(
    entries: Iterable[JournalEntry], exclude: Set[str]
) -> dict[int, tuple[JournalEntry, str]]:
    """Step number -> `(latest outcome entry, its effective kind)`; the one walk
    `fold_step_outcomes` and `effective_step_entries` share."""
    latest: dict[int, tuple[JournalEntry, str]] = {}
    for e in entries:
        if e.id in exclude:
            continue
        if e.resolves is not None:
            m = STEP_OUTCOME_RE.match(e.resolves)
            if m and e.state == "fixed":
                n = int(m.group(1))
                if n in latest and latest[n][0].id == e.resolves:
                    latest[n] = (latest[n][0], "discovery")
            continue
        m = STEP_OUTCOME_RE.match(e.id)
        if m:
            latest[int(m.group(1))] = (e, e.kind)
    return latest


def fold_step_outcomes(
    entries: Iterable[JournalEntry], *, exclude: Set[str] = frozenset()
) -> dict[int, str]:
    """Step number -> the kind of its EFFECTIVE outcome (spec 2026-10-22-fr-ops R15,
    p4-r3): the latest outcome entry for the step wins (`test-plan-step-<n>`, or a later
    `test-plan-step-<n>-<k>` that `fr closeout outcome` writes over an owed one), and an
    owed entry a later record resolves `fixed` reads closed (`discovery`). Entries whose
    id is in *exclude* (those the PR head carries, inside the DevOps stage) are skipped."""
    return {n: kind for n, (_, kind) in _latest_step_entries(entries, exclude).items()}


def effective_step_entries(
    entries: Iterable[JournalEntry], *, exclude: Set[str] = frozenset()
) -> dict[int, JournalEntry]:
    """Step number -> the outcome entry `fold_step_outcomes` read as its latest (spec
    2026-11-29-closeout-across-release R7), as written: an owed one is still `owed`
    here, whether or not a record resolved it, so a caller that discharges one reads
    the same entry the fold did."""
    return {n: e for n, (e, _) in _latest_step_entries(entries, exclude).items()}


def run_journals(
    repo_root: Path, scope: JournalScope, beside: Path, *, layout: Layout | None = None
) -> list[Path]:
    """The journal files of the run's spec or plan, which is at *beside* (`journal_files`): its
    feature's own, then what was recorded after the merge. By the artifact's id, so a folder
    that was renamed since keeps its record."""
    from fr.archive import spec_slug_of

    layout = layout if layout is not None else layout_for(repo_root, read_only=True)
    found = None if layout.archives else layout.id_of(beside)
    if found is not None:
        slug = found[1]
    else:
        slug = spec_slug_of(beside) if scope == "spec" else plan_id(beside)
    return [p for p in journal_files(repo_root, scope, slug, layout=layout) if p.is_file()]


def _journal_problem(repo_root: Path, journals: Iterable[Path]) -> str | None:
    """Why the first unreadable one of *journals* cannot be read; None when all can."""
    problems = (journal_file_problem(repo_root, path) for path in journals)
    return next((p for p in problems if p is not None), None)


def _step_outcomes(journals: Iterable[Path], exclude: Set[str] | None) -> dict[int, str]:
    """Step number -> the kind of its effective outcome (`fold_step_outcomes`)."""
    entries = [e for path in journals for e in entries_at(path)]
    return fold_step_outcomes(entries, exclude=exclude or frozenset())


def _spec_journal_problem(
    repo_root: Path, state: RunState, layout: Layout | None = None
) -> str | None:
    """Why the journal holding the run's step outcomes cannot be read; None when it can, or
    the run's spec is not found."""
    spec = _spec_file(repo_root, state, layout)
    if spec is None:
        return None
    return _journal_problem(repo_root, run_journals(repo_root, "spec", spec, layout=layout))


def _unreadable(problem: str) -> str:
    """The reason an item holds when the journal recording it cannot be read: it stays
    held (no entry of an unreadable journal closes anything), and says why."""
    return f"journal unreadable, so nothing it records counts ({problem})"


@dataclass(frozen=True)
class GateItem:
    """One thing a post-merge gate owns (spec 2026-11-27-ops-gate-truth R10): what it is,
    whether recorded evidence discharges it, and a one-line reason."""

    what: str
    discharged: bool
    why: str
    step: int | None = None  # the Test Plan step number, for a step item (R17's owed group)

    @property
    def line(self) -> str:
        return f"{self.what}: {self.why}"


EXCLUDED_OP = (
    "closed only by evidence that does not count: a head of the PR carries or carried it, no "
    "`fr ops` here made it, or it is from before a refresh"
)
"""Why an op whose latest evidence `exclude_op_entries` names stays open (`_op_items`)."""

NO_OUTCOME = "no recorded outcome"
"""Why a Test Plan step with no outcome that counts stays open (`gate_items`)."""


def row_reason(row: Row, exclude: Collection[Walk] | None) -> str:
    """Why *row* is (or is not) walked (R10); with *exclude* (the PR head's walks, R12)
    judged head-free over the walks that remain, its status never counting."""
    if row_walked(row, exclude):
        return "walked"
    walks = list(row.walks) if exclude is None else head_free_walks(row, exclude)
    if not walks:
        return f"no walk (status {row.status})"
    owed = owed_harnesses(row, walks)
    if owed:
        return f"walk still owed on {', '.join(owed)} (status {row.status})"
    latest = max(enumerate(walks), key=lambda iw: (iw[1].at, iw[0]))[1]
    if latest.outcome != "pass":
        return f"its latest walk failed ({latest.harness}, {latest.at})"
    return f"status {row.status}, not walked"


def gate_items(
    repo_root: Path,
    state: RunState,
    gate: str,
    *,
    exclude_walks: Mapping[str, Collection[Walk]] | None = None,
    exclude_outcomes: Set[str] | None = None,
    exclude_op_entries: Callable[[str], Set[str]] | None = None,
    exit_: Exit | None = None,
    layout: Layout | None = None,
    landing: str | None = None,
) -> list[GateItem]:
    """Every thing `state`'s *gate* owns, discharged or not (R10). *gate* is an instance
    (spec 2026-11-29-tester-gate-walker R6): each plan op (ops-post only) whose `env` is the
    instance's (none for the unscoped instance), each Test Plan step whose effective gate
    is *gate*, and each row whose effective gate is *gate* (none under `acceptance: off`).
    A walk in
    `exclude_walks[row]`, an outcome entry id in *exclude_outcomes* and an op's latest
    plan-journal entry in `exclude_op_entries(op_id)` do not count (the DevOps stage passes
    the ones the pinned PR head carries, R12, and for a reopened op those from before the
    refresh, R6); given *exclude_walks*,
    every row is judged head-free (`row_walked`: its status never counts). *exit_*: the
    run's exit when the caller already holds it, instead of a second `run_exit` (spec
    2026-12-01-gate-blockers-shared R1). *layout*: where the run's artifacts are (default: the
    checkout's own). A planless debug run's tester instance owns its declared post-merge
    tester steps (`fr.tester.post`, review p5-r1); *landing*, the PR's merged head when the
    caller read it, is the one their outcomes must name (`fr.tester.post.UNLANDED`: the caller
    knows no merged head, so none discharges). Raises
    `fr.ops.load.OpsLoadError` when the plan's ops cannot be read."""
    from fr.run.followup import is_planless
    from fr.verification.exit import run_exit

    gate = read_old_gate(gate)  # R29b: a caller may still hold the old name
    instance = GateInstance.parse(gate)
    out: list[GateItem] = []
    if instance.gate == OPS:
        env = instance.env
        out = _op_items(repo_root, state, lambda op: op.env == env, exclude_op_entries, layout)
    elif instance.gate == "tester" and is_planless(state):
        from fr.tester.post import PostWalkError, post_items

        try:  # unknown is never an empty set (R13): an unreadable pin holds the gate
            out = post_items(repo_root, state, gate, landing=landing)
        except PostWalkError as exc:
            raise AcceptanceError(str(exc)) from exc
    exit_ = exit_ if exit_ is not None else run_exit(repo_root, state, layout=layout)
    spec_problem = _spec_journal_problem(repo_root, state, layout)
    for step, kind in _gated_steps(
        repo_root, state, gate, exit_.gates, exclude_outcomes, exit_.envs, layout
    ):
        if kind == "discovery":  # `ran` or `n/a` (fr-ops R14); `owed` does not close it
            why = "recorded ran or n/a"
        elif kind is None and spec_problem:  # #1886: unreadable, never "no recorded outcome"
            why = _unreadable(spec_problem)
        else:
            why = "recorded owed, which does not close it" if kind else NO_OUTCOME
        out.append(
            GateItem(
                f"Test Plan step {step.n} ({gate})",
                kind == "discovery",
                f"{why} — {step.text}",
                step=step.n,
            )  # fmt: skip
        )
    for row, _ in gated_rows(repo_root, exit_, gate):
        skip = None if exclude_walks is None else set(exclude_walks.get(row.id, ()))
        why = row_reason(row, skip)
        done = why == "walked"
        if done and row.id in exit_.awaiting:
            why = f"walked; it counts everywhere once gate:{gate}-passed is on the PR"
        out.append(GateItem(f"row {row.id} ({gate})", done, why))
    return out


def pre_merge_op_items(
    repo_root: Path,
    state: RunState,
    *,
    exclude_op_entries: Callable[[str], Set[str]] | None = None,
    layout: Layout | None = None,
) -> list[GateItem]:
    """The `ops-pre` gate's items (spec 2026-12-09-gates-and-queue R29a): each plan op of
    `phase: pre-merge`, discharged or not, read as `gate_items` reads an op. Raises
    `fr.ops.load.OpsLoadError` when the plan's ops cannot be read."""
    return _op_items(
        repo_root, state, lambda op: op.phase == "pre-merge", exclude_op_entries, layout
    )


ALL_NA = "every op naming it is N/A, so nothing walks it"
"""Why a row whose every op is closed N/A holds (R10): its fix is `rows_without_op:`."""


def _entry_counts(
    lo: LoadedOp | None,
    entry_id: str,
    journal: JournalEvidence,
    exclude_op_entries: Callable[[str], Set[str]] | None,
    moved: Callable[[str], bool] | None,
) -> bool:
    """Whether the op entry *entry_id* still counts (R14, R15): its op is named, the entry is
    there, no exclusion names it, its record still closes the op (`recorded_close`: the op's
    text), no later `failed` or `open` record of the op took it back, and, with *moved* (the
    DevOps stage, which knows the PR head), a proof or attestation was made on this build."""
    from fr.ops.evidence import BOUND_RESULTS, recorded_close

    if lo is None:
        return False
    entries = journal.history(lo.op.id)
    at = next((i for i, ev in enumerate(entries) if ev.entry_id == entry_id), None)
    if at is None:
        return False
    ev = entries[at]
    if exclude_op_entries is not None and entry_id in exclude_op_entries(lo.op.id):
        return False
    if recorded_close(lo, ev) is None:
        return False
    if any(later.result in ("failed", "open") for later in entries[at + 1 :]):
        return False
    return not (moved is not None and ev.result in BOUND_RESULTS and ev.head and moved(ev.head))


def stale_walks(
    row: Row,
    ops: Sequence[LoadedOp],
    journal: JournalEvidence,
    exclude_op_entries: Callable[[str], Set[str]] | None = None,
    moved: Callable[[str], bool] | None = None,
) -> set[Walk]:
    """The passing walks of *row* that an op wrote and that no longer count: one entry they
    cite does not (`_entry_counts`). The one rule the ops-pre gate and `fr run dod` share."""
    from fr.ops.row_walks import cited, op_walk

    by_id = {lo.op.id: lo for lo in ops}
    out: set[Walk] = set()
    for walk in row.walks:
        if walk.outcome != "pass" or not op_walk(walk):
            continue
        pairs = cited(walk)
        counts = (_entry_counts(by_id.get(o), e, journal, exclude_op_entries, moved)
                  for o, e in pairs)  # fmt: skip
        if not pairs or not all(counts):
            out.add(walk)
    return out


def pre_merge_row_items(
    repo_root: Path,
    state: RunState,
    *,
    exclude_walks: Mapping[str, Collection[Walk]] | None = None,
    exclude_op_entries: Callable[[str], Set[str]] | None = None,
    moved: Callable[[str], bool] | None = None,
    layout: Layout | None = None,
) -> list[GateItem]:
    """The rows the `ops-pre` gate's ops name (spec 2026-12-batch-premerge-ops-coverage R14):
    each walked only by a passing walk per harness it names, never by its status; a walk that
    *exclude_walks* names (what the PR head and the artifact pin carry, inside the DevOps
    stage) and an op-written walk whose entries no longer count (`stale_walks`) left out. A row
    whose every op is closed N/A says so (`ALL_NA`). None under `artifacts.acceptance: off`.
    Raises `fr.ops.load.OpsLoadError` and `AcceptanceError` when an input cannot be read."""
    from fr.acceptance.fold import effective
    from fr.ops.row_walks import closed_as
    from fr.settings import disabled

    if disabled(repo_root, "acceptance"):
        return []
    loaded = run_ops(repo_root, state, layout)
    if loaded is None:
        return []
    every, journal, _ = loaded
    ops = [lo for lo in every if lo.op.phase == "pre-merge"]
    named = sorted({rid for lo in ops for rid in lo.op.rows})
    if not named:
        return []
    rows = {r.id: r for r in effective(repo_root, layout=layout).matrix.rows}
    out: list[GateItem] = []
    for rid in named:
        what = f"row {rid} (ops-pre)"
        row = rows.get(rid)
        if row is None:
            out.append(GateItem(what, False, "no such acceptance row here"))
            continue
        skip = set((exclude_walks or {}).get(rid, ()))
        skip |= stale_walks(row, ops, journal, exclude_op_entries, moved)
        if row_walked(row, skip):
            out.append(GateItem(what, True, "walked"))
            continue
        namers = [lo for lo in ops if rid in lo.op.rows]
        states = {closed_as(lo, journal.latest(lo.op.id, runbook=False)) for lo in namers}
        why = ALL_NA if states == {"N/A"} else row_reason(row, skip)
        out.append(GateItem(what, False, why))
    return out


def run_ops(
    repo_root: Path, state: RunState, layout: Layout | None
) -> tuple[Sequence[LoadedOp], JournalEvidence, list[Path]] | None:
    """The run's ops, the port of their evidence and the journals it reads: the plan's, or a
    planless debug run's pinned declaration (spec 2026-12-batch-workflow-solo §D) with its
    evidence in its debug journal, the one `fr.ops.source` every `fr ops` verb reads. None for
    a run with neither. Raises `AcceptanceError` when the recorded plan or the pin cannot be
    read: unknown is never no ops (R13)."""
    from fr.ops.evidence import JournalEvidence
    from fr.ops.load import load_ops
    from fr.ops.source import SourceError, run_source
    from fr.run.followup import is_debug
    from fr.verification.exit import run_plan, run_plan_dir

    plan_dir = run_plan_dir(repo_root, state, layout=layout)
    if plan_dir is not None:
        journals = run_journals(repo_root, "plan", plan_dir, layout=layout)
        journal = JournalEvidence(repo_root, plan_id(plan_dir), journals)
        return load_ops(plan_dir, repo_root).ops, journal, journals
    if run_plan(state) is not None:
        raise AcceptanceError(
            f"run {state.run}'s plan {run_plan(state)} is not here, live or archived, so "
            "which ops its gate holds cannot be told"
        )
    if not is_debug(state):
        return None
    try:  # unknown is never an empty set (R13): an unreadable pin holds the gate
        source = run_source(repo_root, state.run, state=state)
        ops = source.load().ops
    except (SourceError, ValueError, OSError) as exc:
        raise AcceptanceError(
            f"run {state.run}'s pinned operations cannot be read, so which ops its gate "
            f"holds cannot be told: {exc}"
        ) from exc
    journals = list(source.journals() or ())
    return ops, JournalEvidence(repo_root, source.key, journals), journals


def _op_items(
    repo_root: Path,
    state: RunState,
    keep: Callable[[Op], bool],
    exclude_op_entries: Callable[[str], Set[str]] | None,
    layout: Layout | None,
) -> list[GateItem]:
    """One item per op *keep* selects (a runbook op never: R2), closed by its latest
    evidence entry unless `exclude_op_entries` names it (`_run_ops`)."""
    from fr.ops.evidence import recorded_close, recorded_state

    loaded = run_ops(repo_root, state, layout)
    if loaded is None:
        return []
    ops, journal, journals = loaded
    out: list[GateItem] = []
    plan_problem = _journal_problem(repo_root, journals)
    for lo in ops:
        if lo.runbook or not keep(lo.op):  # R2: never in the R14 set; R6: its env
            continue
        what = f"op {lo.op.id} [{lo.op.phase}]"
        ev = journal.latest(lo.op.id, runbook=False)
        if ev is not None and exclude_op_entries and ev.entry_id in exclude_op_entries(lo.op.id):
            out.append(GateItem(what, False, EXCLUDED_OP))
            continue
        closed = recorded_close(lo, ev) is not None
        state_why = recorded_state(lo, ev)
        if not closed and plan_problem:  # #1886: unreadable, never "never checked"
            state_why = _unreadable(plan_problem)
        out.append(GateItem(what, closed, state_why))
    return out


def gated_rows(repo_root: Path, exit_: Exit, gate: str) -> list[tuple[Row, str]]:
    """The rows of *exit_* whose effective gate is *gate*, each with its effective
    strategy; none under `acceptance: off` (ops-gate-truth R8). A row whose walk waits only
    for this gate's own passed label on the run's PR reads with that walk
    (`Exit.awaiting`): passing the gate is what adds the label."""
    from fr.settings import disabled

    if disabled(repo_root, "acceptance"):
        return []
    return [
        (exit_.awaiting.get(r.id, r), exit_.row_kinds[r.id])
        for r in exit_.gated_rows
        if exit_.row_gates[r.id] == gate
    ]


def gate_blockers(
    repo_root: Path,
    state: RunState,
    gate: str,
    *,
    exclude_walks: Mapping[str, Collection[Walk]] | None = None,
    exclude_outcomes: Set[str] | None = None,
    exclude_op_entries: Callable[[str], Set[str]] | None = None,
    exit_: Exit | None = None,
) -> list[str]:
    """One line per item of `gate_items` still owed; `[]` when nothing holds the gate.
    *exit_*: the run's exit when the caller holds it (`gate_items`)."""
    items = gate_items(
        repo_root,
        state,
        gate,
        exclude_walks=exclude_walks,
        exclude_outcomes=exclude_outcomes,
        exclude_op_entries=exclude_op_entries,
        exit_=exit_,
    )
    return [i.line for i in items if not i.discharged]


def devops_blockers(repo_root: Path, state: RunState) -> list[str]:
    """One line per thing holding `state`'s ops-post gate; `[]` when nothing does
    (`gate_blockers(..., "ops-post")`). Raises `fr.ops.load.OpsLoadError` when the plan's
    ops cannot be read."""
    return gate_blockers(repo_root, state, OPS)


def gated_steps(
    repo_root: Path, state: RunState, gate: str, *, exclude: Set[str] | None = None
) -> list[tuple[Step, str | None]]:
    """The run's Test Plan steps whose effective gate is `gate`, each with the kind of its
    effective outcome (`discovery` for ran and n/a, `owed`), or `None` when it has none.
    *exclude*: outcome entry ids not to count (the DevOps stage's PR-carried ones)."""
    from fr.verification.exit import run_exit

    exit_ = run_exit(repo_root, state)
    return _gated_steps(repo_root, state, gate, exit_.gates, exclude, exit_.envs)


def _gated_steps(
    repo_root: Path,
    state: RunState,
    gate: str,
    gates: Set[str],
    exclude: Set[str] | None,
    envs: tuple[str, ...] = (),
    layout: Layout | None = None,
) -> list[tuple[Step, str | None]]:
    """Raises `fr.ops.testplan.TestPlanInstanceError` when a step breaks the instance
    rule (spec 2026-11-29-tester-gate-walker R2), and `AcceptanceError` when the run names a
    spec this checkout does not hold: its steps are unknown, never none."""
    from fr.ops.testplan import check_step_instances
    from fr.requirements import run_spec
    from fr.spec import test_plan_steps

    spec_rel = run_spec(state)
    if spec_rel is None:
        return []
    spec = _spec_file(repo_root, state, layout)
    if spec is None:
        raise AcceptanceError(
            f"run {state.run}'s spec {spec_rel} is not here, live or archived, so which Test "
            "Plan steps its gate holds cannot be told"
        )
    journals = run_journals(repo_root, "spec", spec, layout=layout)
    outcomes = _step_outcomes(journals, exclude)
    steps = test_plan_steps(spec.read_text(), source=spec_rel)
    check_step_instances(steps, envs)
    return [(step, outcomes.get(step.n)) for step in steps_gated(steps, gates, gate)]
