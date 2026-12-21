"""One read-only inference for a review preview and its compare-before-adopt."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

from fr.artifacts.layout import Layout, held_here, layout_for
from fr.journal.model import (
    JournalParseError,
    effective_finding_states,
    journal_kinds,
    parse_journal,
    spec_journal_slug,
    unauthorized_fixes,
)
from fr.parser import Plan
from fr.render import plan_locally_complete
from fr.run.adopt import (
    AdoptError,
    Adoption,
    adopted_run_id,
    build_run_state,
    current_branch,
    observe_target,
)
from fr.run.model import RunState, StopAfter
from fr.run.running import runs_on_branch
from fr.run.solo import check_target, select
from fr.run.ticket_inputs import content_digest
from fr.workflow.artifacts import emitted_artifacts
from fr.workflow.model import SPEC_REVIEWS, Step, WorkflowManifest

PROVABLE_PREFIXES: dict[str, list[list[str]]] = {
    "spec-review": [["brainstorm"]],
    "plan": [["brainstorm", "spec-review"], ["brainstorm"]],
    "spec-plan-review": [["brainstorm", "plan"]],
    "plan-review": [
        ["brainstorm", "spec-review", "plan"],
        ["brainstorm", "plan", "spec-plan-review"],
    ],
}
"""The steps a document review may stop after, each with the step prefixes its documents prove."""


@dataclass(frozen=True)
class ReviewInputs:
    """The owned documents a review is inferred from, and the files its revision covers."""

    target: Path
    plan: Plan | None
    spec: Path
    spec_rel: str
    plan_rel: str | None
    journal: Path
    files: dict[str, Path]


def _require_review(path: Path, review: str) -> None:
    if not path.is_file():
        raise AdoptError(f"{review} is still owed: no spec journal")
    try:
        entries = parse_journal(path.read_text(encoding="utf-8"))
    except JournalParseError as e:
        raise AdoptError(f"{review}: cannot read {path}: {e}") from e
    if (
        not any(
            e.kind == "review" and e.scope == "spec" and (e.step or e.id) == review for e in entries
        )
        or "open" in effective_finding_states(entries).values()
        or unauthorized_fixes(entries)
    ):
        raise AdoptError(f"{review} is not proven by a review and closed findings in {path}")


def _requested_step(shape: WorkflowManifest, stop: StopAfter) -> Step:
    """The step a review stops after, refused unless it is the kind a document review can be."""
    requested = check_target(shape, stop)
    if shape.unit != "run" or requested.iterates or stop.member is not None:
        raise AdoptError("a document review must be a top-level, non-iterating run step")
    if stop.step == "plan":
        if requested.kind != "agent" or "plan" not in requested.emits:
            raise AdoptError("plan must author a plan")
    elif stop.step == "plan-review":
        if requested.kind != "cli":
            raise AdoptError("plan-review must be the mechanical plan check")
    elif requested.kind != "agent" or not {"review", "reviewer", "findings"}.issubset(
        requested.evidence
    ):
        raise AdoptError(f"{stop.step} lacks independent review obligations")
    return requested


def _owned(layout: Layout, kind: str, path: Path) -> bool:
    return not path.is_symlink() and path.resolve() in held_here(layout, kind).values()


def _review_inputs(root: Path, layout: Layout, target: Path, step: str) -> ReviewInputs:
    """The live, owned spec (and plan) *target* names, and every file the review reads."""
    kind = "spec" if step in ("spec-review", "plan") else "plan"
    if not target.exists() and not layout.archives:
        target = layout.path(kind, str(target))
    target = target.absolute()
    if not _owned(layout, kind, target):
        raise AdoptError(f"{step} requires a live, owned {kind}")
    plan, spec_rel, plan_rel = observe_target(root, target, owned=False)
    if not spec_rel:
        raise AdoptError(f"{step} needs the owned spec")
    spec = layout.emitted(spec_rel)
    if not spec.is_file() or not _owned(layout, "spec", spec):
        raise AdoptError(f"{spec_rel} is not a live, owned spec")
    if not layout.archives and layout.home_of(target) != layout.home_of(spec):
        raise AdoptError("the plan and spec must have the same owner")
    files = {"spec": spec}
    if plan:
        if not plan.phases:
            raise AdoptError("plan review needs a plan with phases")
        if any(plan_locally_complete(phase) for phase in plan.phases):
            raise AdoptError(
                "plan already has completed work; use ordinary adoption to keep progress"
            )
        for path in target.rglob("*"):
            if path.is_symlink():
                raise AdoptError(f"a review input is a link: {path}")
            if path.is_file():
                files[f"plan:{path.relative_to(target)}"] = path
    journal = layout.path(journal_kinds("spec")[0], spec_journal_slug(Path(spec_rel).stem))
    if journal.is_symlink():
        raise AdoptError("the spec journal cannot be a link")
    if journal.exists():
        files["journal:spec"] = journal
    return ReviewInputs(target, plan, spec, spec_rel, plan_rel, journal, files)


def _prove_prefix(shape: WorkflowManifest, requested: Step, step: str, found: ReviewInputs) -> None:
    """Refuse unless the documents prove every step before *requested*."""
    prefix = shape.steps[: shape.steps.index(requested)]
    prior = [s.id for s in prefix]
    if prior not in PROVABLE_PREFIXES[step]:
        raise AdoptError(f"cannot prove prerequisite steps {prior} before {step}")
    for s in prefix:
        if s.kind != "agent" or s.iterates or (s.gate and s.id != "brainstorm"):
            raise AdoptError(f"cannot infer {s.id} from a document")
        outputs = emitted_artifacts(s.emits)
        if s.id in SPEC_REVIEWS:
            if outputs or set(s.evidence) - {"review", "reviewer", "findings"}:
                raise AdoptError(
                    f"{s.id}: the journal does not prove all required outputs and evidence"
                )
            _require_review(found.journal, s.id)
            continue
        required = "spec" if s.id == "brainstorm" else "plan"
        allowed_evidence = {"single-phase"} if s.id == "plan" else set()
        if outputs != (required,) or set(s.evidence) - allowed_evidence:
            raise AdoptError(f"{s.id}: the {required} does not prove its prerequisites")
        if "single-phase" in s.evidence and (
            not found.plan or sum(p.phase.tag != "manual" for p in found.plan.phases) != 1
        ):
            raise AdoptError("single-phase requires exactly one agentic phase")


def _refuse_existing_runs(root: Path, layout: Layout, found: ReviewInputs, step: str) -> None:
    """Refuse when a run on this branch already emitted the spec or plan: it is advanced."""
    runs, unreadable = runs_on_branch(root)
    if unreadable:
        raise AdoptError(f"cannot disambiguate runs: {unreadable[0][0]} is unreadable")
    applicable = [
        r.run
        for r in runs
        if any(
            layout.emitted(value) in (found.spec, found.target)
            for record in r.steps.values()
            for name, value in (record.emitted or {}).items()
            if name in ("spec", "plan")
        )
    ]
    if len(applicable) > 1:
        raise AdoptError(f"ambiguous runs for this input: {', '.join(applicable)}")
    if applicable:
        raise AdoptError(f"reuse fr run advance {applicable[0]} --stop-after {step}")


def _revision(shape: WorkflowManifest, identity: tuple[str, ...], files: dict[str, Path]) -> str:
    """What `--expect` compares: the shape, the run's identity and each input's content."""
    parts = [shape.model_dump_json().encode()]
    parts += [b"\0" + value.encode() for value in identity]
    parts += [
        b"\0" + name.encode() + b"\0" + bytes.fromhex(content_digest(path.read_bytes()))
        for name, path in sorted(files.items())
    ]
    return content_digest(b"".join(parts))


def infer_review(
    root: Path,
    target: Path,
    shape: WorkflowManifest,
    stop: StopAfter,
    branch: str,
    run_id: str | None,
) -> tuple[RunState, str]:
    """Recognise only known prefixes. Neither absence nor a later artifact proves review."""
    if branch != current_branch(root):
        raise AdoptError("a document review belongs to the checked-out branch")
    requested = _requested_step(shape, stop)
    layout = layout_for(root, read_only=True)
    found = _review_inputs(root, layout, target, stop.step)
    _prove_prefix(shape, requested, stop.step, found)
    _refuse_existing_runs(root, layout, found, stop.step)
    home = layout.home_of(found.target)
    rid = adopted_run_id(root, run_id, found.plan_rel, branch, home.feature if home else None)
    if stop.step == "plan" and any(
        observe_target(root, folder, owned=False)[1] == found.spec_rel
        for folder in held_here(layout, "plan").values()
    ):
        raise AdoptError("this spec already has a plan; do not start a second one")
    if layout.path("run", rid).exists():
        raise AdoptError(f"run {rid} already exists")
    state = build_run_state(
        shape,
        Adoption(stop.step, spec=found.spec_rel, plan=found.plan_rel),
        run_id=rid,
        branch=branch,
        started=dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat(),
    )
    identity = (branch, rid, stop.step, found.spec_rel, found.plan_rel or "")
    return select(root, shape, state, stop, entering=True), _revision(shape, identity, found.files)
