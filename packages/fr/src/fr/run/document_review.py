"""One read-only inference for a review preview and its compare-before-adopt."""

from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path

from fr.artifacts.layout import held_here, layout_for
from fr.journal.model import (
    JournalParseError,
    effective_finding_states,
    journal_kinds,
    parse_journal,
    spec_journal_slug,
    unauthorized_fixes,
)
from fr.render import plan_locally_complete
from fr.run.adopt import (
    AdoptError,
    Adoption,
    _adopted_run_id,
    _observe,
    build_run_state,
    current_branch,
)
from fr.run.model import RunState, StopAfter
from fr.run.running import runs_on_branch
from fr.run.solo import check_target, select
from fr.workflow.artifacts import emitted_artifacts
from fr.workflow.model import WorkflowManifest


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
    layout = layout_for(root, read_only=True)
    kind = "spec" if stop.step in ("spec-review", "plan") else "plan"
    if not target.exists() and not layout.archives:
        target = layout.path(kind, str(target))
    target = target.absolute()
    if target.is_symlink() or target.resolve() not in held_here(layout, kind).values():
        raise AdoptError(f"{stop.step} requires a live, owned {kind}")
    plan, spec_rel, plan_rel = _observe(root, target, owned=False)
    if not spec_rel:
        raise AdoptError(f"{stop.step} needs the owned spec")
    spec = layout.emitted(spec_rel)
    if (
        not spec.is_file()
        or spec.is_symlink()
        or spec.resolve() not in held_here(layout, "spec").values()
    ):
        raise AdoptError(f"{spec_rel} is not a live, owned spec")
    if not layout.archives and layout.home_of(target) != layout.home_of(spec):
        raise AdoptError("the plan and spec must have the same owner")
    inputs = {"spec": spec}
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
                inputs[f"plan:{path.relative_to(target)}"] = path
    slug = spec_journal_slug(Path(spec_rel).stem)
    journal = layout.path(journal_kinds("spec")[0], slug)
    if journal.is_symlink():
        raise AdoptError("the spec journal cannot be a link")
    if journal.exists():
        inputs["journal:spec"] = journal
    prefix = shape.steps[: shape.steps.index(requested)]
    prior = [s.id for s in prefix]
    allowed = {
        "spec-review": [["brainstorm"]],
        "plan": [["brainstorm", "spec-review"], ["brainstorm"]],
        "spec-plan-review": [["brainstorm", "plan"]],
        "plan-review": [
            ["brainstorm", "spec-review", "plan"],
            ["brainstorm", "plan", "spec-plan-review"],
        ],
    }
    if prior not in allowed[stop.step]:
        raise AdoptError(f"cannot prove prerequisite steps {prior} before {stop.step}")
    for step in prefix:
        if step.kind != "agent" or step.iterates or (step.gate and step.id != "brainstorm"):
            raise AdoptError(f"cannot infer {step.id} from a document")
        outputs = emitted_artifacts(step.emits)
        if step.id in ("spec-review", "spec-plan-review"):
            if outputs or set(step.evidence) - {"review", "reviewer", "findings"}:
                raise AdoptError(
                    f"{step.id}: the journal does not prove all required outputs and evidence"
                )
            _require_review(journal, step.id)
        else:
            required = "spec" if step.id == "brainstorm" else "plan"
            allowed_evidence = {"single-phase"} if step.id == "plan" else set()
            if outputs != (required,) or set(step.evidence) - allowed_evidence:
                raise AdoptError(f"{step.id}: the {required} does not prove its prerequisites")
            if "single-phase" in step.evidence and (
                not plan or sum(p.phase.tag != "manual" for p in plan.phases) != 1
            ):
                raise AdoptError("single-phase requires exactly one agentic phase")
    runs, unreadable = runs_on_branch(root)
    if unreadable:
        raise AdoptError(f"cannot disambiguate runs: {unreadable[0][0]} is unreadable")
    applicable = [
        r.run
        for r in runs
        if any(
            layout.emitted(value) in (spec, target)
            for record in r.steps.values()
            for name, value in (record.emitted or {}).items()
            if name in ("spec", "plan")
        )
    ]
    if applicable:
        if len(applicable) > 1:
            raise AdoptError(f"ambiguous runs for this input: {', '.join(applicable)}")
        raise AdoptError(f"reuse fr run advance {applicable[0]} --stop-after {stop.step}")
    home = layout.home_of(target)
    rid = _adopted_run_id(root, run_id, plan_rel, branch, home.feature if home else None)
    if stop.step == "plan" and any(
        _observe(root, folder, owned=False)[1] == spec_rel
        for folder in held_here(layout, "plan").values()
    ):
        raise AdoptError("this spec already has a plan; do not start a second one")
    if layout.path("run", rid).exists():
        raise AdoptError(f"run {rid} already exists")
    state = build_run_state(
        shape,
        Adoption(stop.step, spec=spec_rel, plan=plan_rel),
        run_id=rid,
        branch=branch,
        started=dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat(),
    )
    digest = hashlib.sha256(shape.model_dump_json().encode())
    for value in (branch, rid, stop.step, spec_rel, plan_rel or ""):
        digest.update(b"\0" + value.encode())
    for name, path in sorted(inputs.items()):
        digest.update(b"\0" + name.encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return select(root, shape, state, stop, entering=True), digest.hexdigest()
