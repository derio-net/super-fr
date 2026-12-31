"""The planless debug carrier. Reading it never executes an operation."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictStr, model_validator

from fr.artifacts.clean_layout import unlinked
from fr.artifacts.layout import Layout, layout_for
from fr.gates import parse_envs
from fr.ops.load import LoadedOp, OpSet
from fr.ops.model import OP_ID_PATTERN, TODO_CHECK, Op, OpPhase, check_left_out
from fr.run import units
from fr.run.model import RunState, RunStateError, Ticket, validate_run_id, workflow_schema
from fr.run.ticket_inputs import content_digest
from fr.settings import SettingsError
from fr.yamlio import StrictLoader, load_foreign

if TYPE_CHECKING:
    from fr.run.returns import Permit
    from fr.workflow.model import Step

DEBUG = "fr-debugging@2"
"""The planless debug workflow: its `debug` step records the typed `followup` declaration."""
Text = Annotated[StrictStr, Field(pattern=r"\S")]
ROWS_VERSION = 2
"""The followup version that first carries `rows:` on an op and `rows_without_op:` (spec
2026-12-batch-premerge-ops-coverage, Artifact versions)."""


def pinned_text(text: str) -> str:
    """*text*, a followup declaration, as a run pins it: its stamp at the kind's `pinned_at`
    (version 1), so the stamp-only hop to 2 moves no digest a delivered run holds."""
    from fr.artifacts.registry import as_pinned

    return as_pinned("followup", "followup", text)


def followup_digest(text: str) -> str:
    """The digest a run pins its followup declaration *text* by: every reader of the pin
    (`pinned`, `resolve_proof`, the debug record's permit, the run source) asks this one."""
    return content_digest(pinned_text(text))


def is_debug(state: RunState) -> bool:
    """A run of the planless debug workflow (`DEBUG`), at any step."""
    return state.workflow == DEBUG


def is_planless(state: RunState) -> bool:
    """A debug run with no plan: its follow-up work is what its reviewed declaration carries.
    The one definition of a planless run every reader asks."""
    from fr.verification.exit import run_plan

    return is_debug(state) and run_plan(state) is None


def ops_post_route(run: str, pr: int | None = None, gate: str = "ops-post[@<env>]") -> str:
    """The commands that pass a planless run's ops-post instance *gate*, in the order they are
    run: such a run has no DevOps stage, so `fr ops gate` refuses it. The pass is made where
    the ops recorded their evidence, which under `repo` is the ops workspace's own checkout."""
    named = str(pr) if pr is not None else "<n>"
    return (
        f"`fr ops apply <op> --run {run} --yes` in an ops workspace for each of its ops, then, "
        f"on the host from that workspace's worktree, `fr gate pass --pr {named} --gate {gate} "
        f"--run {run} --notes '<what passed it>' --yes`"
    )


def after_merge_route(run: str, pr: int | None = None) -> str:
    """How a planless run's post-merge work is done, for every message that names it. One
    environment at a time: `fr ops apply --phase post-merge` would run a later environment's
    ops before the earlier one's tester walked it."""
    return (
        "one environment at a time, in the declared order. If it has post-merge ops, run "
        f"{ops_post_route(run, pr)}. If it has tester steps, then run "
        f"`fr tester gate --run {run} --yes`"
    )


class HumanStep(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: StrictStr = Field(pattern=OP_ID_PATTERN)
    phase: OpPhase
    action: Text
    expect: Text
    env: StrictStr | None = None


class Followup(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal[1, 2]
    none: Text | None = None
    environments: tuple[StrictStr, ...] = ()
    ops: tuple[Op, ...] = ()
    tester: tuple[HumanStep, ...] = ()
    rows_without_op: dict[StrictStr, StrictStr] = Field(default_factory=dict)
    """The pre-merge, operator-driven rows of the run's feature nobody walks before this merge,
    each with its reason (spec 2026-12-batch-premerge-ops-coverage R5)."""

    def work(self) -> Iterator[Op | HumanStep]:
        yield from self.ops
        yield from self.tester

    @model_validator(mode="after")
    def valid(self) -> Followup:
        from fr.ops.engine import OrderError, order
        from fr.ops.lint import print_only

        check_left_out(self.rows_without_op, self.none)
        if self.schema_version < ROWS_VERSION and (
            self.rows_without_op or any(op.rows for op in self.ops)
        ):
            raise ValueError(
                f"`rows:` and `rows_without_op:` need `schema_version: {ROWS_VERSION}`"
            )
        if "none" in self.model_fields_set:
            if self.none is None or self.model_fields_set != {"schema_version", "none"}:
                raise ValueError("none requires only a nonblank reason and schema_version")
            return self
        if not self.ops and not self.tester:
            raise ValueError("declare ops or tester steps, or give a none reason")
        if self.environments and parse_envs(",".join(self.environments)) != self.environments:
            raise ValueError("invalid environment names")
        seen: set[str] = set()
        for item in self.work():
            if item.id in seen:
                raise ValueError(f"duplicate followup id {item.id}")
            seen.add(item.id)
            if item.env is not None and item.env not in self.environments:
                raise ValueError(f"{item.id}: undeclared environment {item.env!r}")
        try:
            order(self.loaded(Path("followup")).ops)
        except OrderError as exc:
            raise ValueError(str(exc)) from exc
        ranks: dict[str | None, int] = {None: 0}
        ranks.update((env, i) for i, env in enumerate(self.environments, 1))
        rank = {o.id: -1 if o.phase == "pre-merge" else ranks[o.env] for o in self.ops}
        for op in self.ops:
            if not op.summary.strip() or (op.check or "").strip() == TODO_CHECK:
                raise ValueError(f"{op.id}: supply a summary and replace stub checks")
            if op.apply and print_only(op.apply):
                raise ValueError(f"{op.id}: apply only prints; use commands for instructions")
            for need in op.needs:
                if rank[need] > rank[op.id]:
                    raise ValueError(f"{op.id} needs {need} in a later phase or instance")
        return self

    def loaded(self, path: Path) -> OpSet:
        return OpSet(tuple(LoadedOp(op, path, i) for i, op in enumerate(self.ops, 1)))

    def policy(self, root: Path) -> None:
        from fr.settings import load_settings
        from fr.verification.spec_section import unlisted_envs

        if self.none:
            return
        settings = load_settings(root).settings
        if settings.artifacts.gates == "off" and self.gates:
            raise ValueError("gate-bearing followup work requires gates; artifacts.gates is off")
        if problem := unlisted_envs(self.environments, settings.final_envs()):
            raise ValueError(problem)

    @property
    def pre(self) -> tuple[HumanStep, ...]:
        return tuple(s for s in self.tester if s.phase == "pre-merge")

    @property
    def gates(self) -> frozenset[str]:
        gates = set()
        for item in self.work():
            if item.phase == "pre-merge":
                if isinstance(item, Op):
                    gates.add("ops-pre")
            else:
                kind = "ops-post" if isinstance(item, Op) else "tester"
                gates.add(f"{kind}@{item.env}" if item.env else kind)
        return frozenset(gates)

    def dump(self) -> str:
        return yaml.safe_dump(self.model_dump(mode="json", exclude_unset=True), sort_keys=False)


def parse_followup(text: str) -> Followup:
    try:
        return Followup.model_validate(load_foreign(text, StrictLoader))
    except yaml.YAMLError as exc:
        raise ValueError(f"invalid followup YAML: {exc}") from exc


def declaration_path(layout: Layout, run: str, kind: str = "followup") -> Path:
    try:
        path = layout.path(kind, validate_run_id(run))
        return unlinked(layout.root, path)
    except (SettingsError, RunStateError) as exc:
        raise ValueError(f"{run}: unsafe {kind}: {exc}") from exc


@dataclass(frozen=True)
class Obligations:
    """One validated source at a caller-selected revision, or an explicit refusal."""

    gates: frozenset[str]
    source: Path | None = None
    declaration: Followup | None = None
    digest: str | None = None


def _accepted(state: RunState, step: str) -> Ticket:
    from fr.run.tickets import ticket_id

    record = state.steps.get(step)
    key = f"step/{step}"
    attempts = units.attempts(record, key) if record else ()
    ticket = attempts[-1].ticket if attempts else None
    if (
        not record
        or record.state != "done"
        or not ticket
        or not ticket.receipt
        or not attempts[-1].returned
        or attempts[-1].outcome != "done"
        or ticket.refusal
        or ticket.effect != "agent"
        or ticket.terms.get("step") != step
        or ticket.id
        != ticket_id(
            ticket.repo,
            ticket.feature,
            state.run,
            step,
            key,
            ticket.number,
            ticket.predecessor,
            ticket.contract,
        )
    ):
        raise ValueError(f"{state.run}: missing or foreign {step} proof; reshape --reopen-debug")
    return ticket


def reviewed_product(state: RunState) -> tuple[str, str]:
    """`(head, code tree)` the run's accepted independent review covered: its checked commit,
    the one its last answered fix check ended at, else the one it was issued over (spec
    2026-12-batch-review-convergence R1). `ValueError`: none."""
    ticket = _accepted(state, "review")
    return ticket.checked_head, ticket.checked_tree


def pinned(state: RunState, text: str, *, reviewed: bool, tree: str | None = None) -> Obligations:
    if not is_debug(state) or any(
        {"plan", "spec"} & (s.emitted or {}).keys() for s in state.steps.values()
    ):
        raise ValueError(f"{state.run}: mixed or foreign followup carrier")
    data = parse_followup(text)
    digest = followup_digest(text)
    fix = _accepted(state, "debug")
    debug = state.steps["debug"]
    if units.evidence_of(debug, "step/debug").get("followup") != digest:
        raise ValueError(f"{state.run}: missing or changed followup; reshape --reopen-debug")
    if reviewed:
        ticket = _accepted(state, "review")
        review = state.steps["review"]
        proof = units.evidence_of(review, "step/review")
        reviewer = units.attempts(review, "step/review")[-1]
        if (
            (ticket.repo, ticket.space, ticket.feature) != (fix.repo, fix.space, fix.feature)
            or ticket.station != "reviewer"
            or (reviewer.agent and reviewer.agent != proof.get("reviewer"))
            or any(
                proof.get("reviewer") in (a.agent, a.session)
                for a in units.attempts(debug, "step/debug")
            )
            or not proof.get("reviewer")
            or not proof.get("review")
            or not proof.get("findings")
            or ticket.references.get("followup") != f"followup:{state.run}"
            or ticket.inputs.get("followup") != digest
            or tree is not None
            and ticket.checked_tree != tree
        ):
            raise ValueError(
                f"{state.run}: missing or stale independent review; reshape --reopen-debug"
            )
    return Obligations(data.gates, declaration=data, digest=digest)


def delivered(
    state: RunState, text: str | None, *, tree: str, results: Callable[[], str | None]
) -> Obligations:
    """Recheck the sealed input and human evidence, without relying on this host."""
    from fr.tester.pre import result_proof

    if text is None:
        raise ValueError(f"{state.run}: missing followup")
    source = pinned(state, text, reviewed=True, tree=tree)
    record = state.steps["deliver"]
    ticket = _accepted(state, "deliver")
    review = units.attempts(state.steps["review"], "step/review")[-1].ticket
    assert review
    if (
        (ticket.repo, ticket.space, ticket.feature) != (review.repo, review.space, review.feature)
        or ticket.code_tree != tree
        or ticket.references.get("followup") != f"followup:{state.run}"
        or ticket.inputs.get("followup") != source.digest
    ):
        raise ValueError(f"{state.run}: missing or stale delivery")
    assert source.declaration
    proof = result_proof(state.run, ticket, source, results() if source.declaration.pre else None)
    if units.evidence_of(record, "step/deliver").get("tester-pre") != proof:
        raise ValueError(f"{state.run}: missing or changed tester-pre proof")
    return source


def obligations(
    root: Path,
    state: RunState,
    *,
    layout: Layout | None = None,
    reviewed: bool = False,
    tree: str | None = None,
) -> Obligations:
    from dataclasses import replace

    from fr.ops.load import plan_op_promotion
    from fr.verification.exit import run_plan, run_plan_dir

    at = layout or layout_for(root, read_only=True)
    try:
        path = declaration_path(at, state.run)
    except KeyError as exc:
        # The frozen pre-conversion layout has no such kind. Its planned runs
        # can only have a plan; a new contract must never infer absence here.
        if exc.args != ("followup",):
            raise
        if workflow_schema(state) != 1:
            raise ValueError(f"{state.run}: layout cannot read followup") from exc
        path = None
    if is_debug(state):
        assert path is not None
        result = pinned(state, path.read_bytes().decode(), reviewed=reviewed, tree=tree)
        assert result.declaration
        result.declaration.policy(root)
        return replace(result, source=path)
    if path is not None and path.exists():
        raise ValueError(f"{state.run}: unexpected followup beside planned or legacy work")
    plan = run_plan_dir(root, state, layout=at)
    if plan is None:
        if run_plan(state) or state.workflow == "fr-debugging@1":
            raise ValueError(f"{state.run}: no readable carrier; legacy fixes need fr run reshape")
        return Obligations(frozenset())
    gates, unknown = plan_op_promotion(root, plan)
    if unknown:
        raise ValueError(f"{state.run}: cannot read operations in {plan}")
    return Obligations(gates, source=plan)


def refuse_uncovered(root: Path, run: str, declaration: Followup) -> None:
    """Spec 2026-12-batch-premerge-ops-coverage R7: `ValueError` naming each row of the run's
    feature a person walks before the merge that *declaration* neither proves by an op nor
    leaves out by a reason, and each wrong row it names. The `debug` resolve asks it before
    anything is written; `deliver` asks the same of the declaration on disk."""
    from fr.ops.coverage import coverage_message, debug_coverage, refusals_off

    if refusals_off(root):  # R8: nothing is refused, so nothing is read (p1-r15)
        return
    found = debug_coverage(root, run, declaration)
    message = coverage_message(found) if found is not None else None
    if message is not None:
        raise ValueError(message)


def resolve_proof(
    root: Path,
    state: RunState,
    step: Step,
    outcome: str,
    emitted: dict[str, str],
    permit: Permit | None,
) -> dict[str, str]:
    """The same checks for a flag return and a record, before an amendment or forge write."""
    if outcome != "done" or not is_debug(state):
        return {}
    if state.steps[step.id].state == "done":
        raise RunStateError("cannot amend a reviewed fix; use fr run reshape --reopen-debug")
    from fr.run.code_tree import code_tree
    from fr.run.ticket_inputs import artifact

    try:
        if step.id == "debug":
            if not permit or not permit.followup:
                raise ValueError("debug requires followup in its step record")
            layout = layout_for(root)
            path = declaration_path(layout, state.run)
            if followup_digest(path.read_bytes().decode()) != permit.followup:
                raise ValueError("followup changed during debug resolve")
            journal = emitted.get("debug") or (state.steps["debug"].emitted or {}).get("debug")
            if not journal:
                raise ValueError("debug requires an owned journal")
            artifact(layout, "debug", journal, legacy=False)
            return {"followup": permit.followup}
        if step.id == "review" and not {"review", "reviewer", "findings"} <= set(step.evidence):
            raise ValueError("debug review requires independent review, reviewer and findings")
        if step.id == "deliver":
            source = obligations(root, state, reviewed=True, tree=code_tree(root))
            from fr.tester.pre import witness

            return {"tester-pre": witness(root, state, source)}
    except (OSError, ValueError, SettingsError) as exc:
        raise RunStateError(f"{state.run}: {exc}") from exc
    return {}
