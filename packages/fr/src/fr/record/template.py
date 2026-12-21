"""The pre-filled record a step is handed (spec
`2026-09-25-lean-cost-aware-process-design.md` §5.C.3): the template IS the
interface, so no agent needs `--help` mid-run.

`fr pickup` and `fr run advance`'s dispatch brief both carry one — run, step
and item set, only the sections the step's `emits:` allows, and the plan's
step ids listed where ticks are allowed. When a record for the unit already
exists (a session died mid-step), both show it as in progress instead, so a
fresh session continues it rather than starting over.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr.artifacts.paths import emitted_path
from fr.record.model import (
    RECORD_SCHEMA_VERSION,
    RecordError,
    StepRecord,
    allowed_sections,
    load_record,
    record_path,
)
from fr.workflow.artifacts import DERIVED_EVIDENCE, journal_scope

if TYPE_CHECKING:
    from fr.run.model import RunState
    from fr.workflow.model import Step

__all__ = ["RecordBrief", "in_progress_summary", "record_brief", "render_template"]

_EMITTED_NAMES = ("spec", "plan", "debug", "pr")


def render_template(
    *,
    run: str,
    step: str,
    item: str | None,
    allowed: frozenset[str],
    tick_ids: list[str],
    refactor_tasks: list[str],
    evidence: list[str],
    emitted: list[str],
    resolve: str,
    ticket: str | None = None,
    gated: bool = False,
    journal: str | None = None,
) -> str:
    """The YAML text of an empty record for one unit — valid as it stands.

    `gated` is whether the step being handed this template clears an operator
    gate (`Step.gate == "operator"`) — spec
    `2026-09-26-dynamic-brainstorm-question-rounds-design.md` §3.B: such a
    step's template carries a commented `questions:` hint, so the agent
    resolving it sees the declaration is available without reading the spec.

    `journal` is the scope the record's `journal:` entries land in; a plan
    journal refuses an entry with neither `phase` nor `global: true`, so its
    template says so (gh#653).
    """
    lines = [
        "# Step record. Fill it as you work and commit it with your work; then",
        f"#   {resolve}",
        "# applies all of it in one commit (spec 2026-09-25 §5.C).",
        f"schema_version: {RECORD_SCHEMA_VERSION}",
        f"run: {run}",
        f"step: {step}",
    ]
    if item is not None:
        lines.append(f"item: {item}")
    if ticket:
        lines.append(f"ticket: {ticket}")
    lines.append("outcome: done            # done | failed | blocked")
    if gated:
        lines.append(
            "# questions: {rounds: 1|2, trigger: design-risk|operator-request|"
            "answer-reopened-scope, reason: <why>}"
        )
    if "ticks" in allowed:
        lines.append("ticks: []                # step ids you completed, e.g. [P1.T1.S1]")
        if tick_ids:
            lines.append(f"#   this phase: {', '.join(tick_ids)}")
    if "refactor" in allowed:
        lines.append('refactor: {}             # P<n>.T<m>: "why there was nothing to clean"')
        if refactor_tasks:
            lines.append(f"#   owed by tasks with no refactor step: {', '.join(refactor_tasks)}")
    if "journal" in allowed:
        lines.append("journal: []")
        lines.append(
            "#   - {kind: decision|discovery|finding, id: <id>, title: <line>, body: <md>}"
        )
        lines.append("#     a finding also takes review_scope: in|out (state defaults to open)")
        if journal == "plan":
            lines.append("#     a plan-journal entry also takes phase: <n> or global: true")
        lines.append(
            "#     a spec-journal discovery holding the operator's brief takes input: true"
        )
        lines.append("#   - {kind: lens, lens: <id>, title: <why, one line>}")
        lines.append(
            "#     adds a review lens to the feature (`fr lenses list`); fr assigns its id"
        )
    if "resolves" in allowed:
        lines.append("resolves: []")
        lines.append(
            "#   - {id: <finding>, state: fixed|refuted|deferred|out-of-scope, body: <why>}"
        )
    if "acceptance" in allowed:
        lines.append("acceptance: []")
        lines.append(
            "#   - {id: <row>, capability: <c>, acceptance: <statement>, "
            "origin: ['spec:<slug>#R1'], status: not-implemented}"
        )
        lines.append(
            "#     a row may name its verification: verify: <strategy|none> "
            "(`fr verification list`), scenario: <path>"
        )
        lines.append(
            "#   - {row: <row>, op: reword|set-status|add-level|drop-level|retire, "
            "why: <reason>, base: <revision, optional>, ...}"
        )
        lines.append(
            "#     an amendment changes a row an earlier feature merged (spec 2026-11-04 "
            "R16): reword: acceptance/capability; set-status: status, notes; "
            "add-level/drop-level: level, ref; retire: notes"
        )
    if emitted:
        lines.append("emitted: {}")
        lines.append(f"#   {', '.join(f'{n}: <path or url>' for n in emitted)}")
    owed = [n for n in evidence if n not in DERIVED_EVIDENCE]
    lines.append("evidence: {}")
    if owed:
        # The lens review names one reviewer PER LENS (spec 2026-11-12-review-lenses R10).
        per_lens = "lenses" in evidence
        hints = {"reviewer": '"<lens>=<dispatch-id>,<lens>=<dispatch-id>"'} if per_lens else {}
        named = [f"{n}: {hints.get(n, '<id>')}" for n in owed]
        lines.append(f"#   owed: {', '.join(named)}")
    if "visual" in evidence:
        # 2026-09-28-ui-visual-evidence §B/§C: fr derives `visual` from this
        # section for every `visual` row the unit owes (none owed: leave it out).
        lines.append("# visual:              # one entry per owed `visual` acceptance row")
        lines.append("#   - row: <row-id>")
        lines.append("#     script: <capture script, optional — re-run it this unit>")
        lines.append("#     shots:           # git-ignored or outside the repo; opened this unit")
        lines.append("#       - {path: <image>, shows: [<state or interaction>, ...]}")
    return "\n".join(lines) + "\n"


def in_progress_summary(record: StepRecord) -> str:
    """`N ticks, M decisions, …` — what a resumed session is told it has."""
    parts = [f"{len(record.ticks)} ticks"]
    kinds = Counter(e.kind for e in record.journal)
    parts += [f"{n} {kind}s" for kind, n in sorted(kinds.items())]
    if not kinds:
        parts.append("0 decisions")
    if record.resolves:
        parts.append(f"{len(record.resolves)} resolutions")
    if record.acceptance:
        parts.append(f"{len(record.acceptance)} rows")
    return ", ".join(parts)


@dataclass(frozen=True)
class RecordBrief:
    path: str
    """Repo-relative path the record lives at."""
    template: str
    in_progress: str | None
    """`record in progress: …` when the file already exists, else None."""

    def as_dict(self) -> dict[str, Any]:
        return {"path": self.path, "template": self.template, "in_progress": self.in_progress}


def _phase_steps(
    repo_root: Path, plan_rel: str | None, phase: int | None
) -> tuple[list[str], list[str]]:
    if plan_rel is None or phase is None:
        return [], []
    from fr.parser import PlanSchemaError, parse
    from fr.record.gates import refactor_gaps

    try:
        plan = parse(emitted_path(repo_root, plan_rel))
    except PlanSchemaError:
        return [], []
    ph = next((p for p in plan.phases if p.phase.number == phase), None)
    if ph is None:
        return [], []
    ids = [s.id for t in ph.tasks for s in t.steps]
    return ids, refactor_gaps(plan, phase)


def _owed_evidence(repo_root: Path, state: RunState, step: Step) -> list[str]:
    """The step's evidence, less `review`/`reviewer` on a lens review whose set is
    empty (spec 2026-11-12-review-lenses R11). A set that cannot be computed keeps
    the full list: the brief that carries this template refuses on its own."""
    from fr.lenses.accumulate import lens_set
    from fr.lenses.model import LensError
    from fr.lenses.review import LENS_EVIDENCE, owed_evidence

    if LENS_EVIDENCE not in step.evidence:
        return list(step.evidence)
    try:
        ids = lens_set(repo_root, state).ids
    except LensError:
        return list(step.evidence)
    return owed_evidence(step.evidence, ids)


def record_brief(
    repo_root: Path,
    state: RunState,
    step: Step,
    group: Step | None = None,
    item: str | None = None,
) -> RecordBrief:
    """The record a unit of `state` is handed, or its in-progress form.

    It also makes the directory the record's path points into: an agent
    writing the record with a shell heredoc found none there, because only the
    apply engine ever made one (gh#653). Both callers, `fr run advance`'s brief
    and `fr pickup`, come through here. A failure to make it costs the agent
    nothing it had before, so it never costs the template."""
    path = record_path(repo_root, state.run, step.id, item)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    # Under quiet or stealth the records dir is in the `fr` worktree or tracking clone,
    # outside the checkout: name it absolutely (`--record` takes either form). A
    # `relative_to` here raised, and the brief went out with `record: null`.
    rel = path.relative_to(repo_root).as_posix() if path.is_relative_to(repo_root) else str(path)
    plan_rel = next(
        (r.emitted["plan"] for r in state.steps.values() if r.emitted and "plan" in r.emitted),
        None,
    )
    phase = None
    if item is not None:
        head, _, tail = item.partition("/")
        phase = int(tail) if head == "phase" and tail.isdigit() else None
    allowed = allowed_sections(step, group)
    ticks, gaps = _phase_steps(repo_root, plan_rel, phase) if "ticks" in allowed else ([], [])
    emits = tuple(step.emits) or (tuple(group.emits) if group is not None else ())
    resolve = f"fr run resolve {state.run} --step {step.id}"
    if item is not None:
        resolve += f" --item {item}"
    resolve += f" --record {rel}"
    from fr.run import units
    from fr.run.liveness import flat_unit_key
    from fr.run.model import workflow_schema

    key = f"{item}/{step.id}" if item and group and group.steps else item or flat_unit_key(step.id)
    owner = state.steps.get(group.id if group else step.id)
    attempt = units.open_attempt(owner, key) if owner else None
    ticket = attempt.ticket.id if attempt and attempt.ticket else None
    template = render_template(
        run=state.run,
        step=step.id,
        item=item,
        allowed=allowed,
        tick_ids=ticks,
        ticket=ticket,
        refactor_tasks=gaps,
        evidence=_owed_evidence(repo_root, state, step),
        emitted=[n for n in _EMITTED_NAMES if n in emits],
        resolve=resolve,
        gated=step.gate == "operator",
        journal=journal_scope(emits),
    )
    if attempt and attempt.ticket and "spec:edit" in attempt.ticket.terms["emits"]:
        before = attempt.ticket.expected_inputs["spec"]
        template += (
            "# Driver only: correct a fixed in-scope finding in place; omit emitted.spec.\n"
            f"# edits: {{spec: {{before: {before}, after: <new SHA-256>}}}}\n"
        )
    elif ticket and "spec" in emits and "spec" in step.needs:
        template += "# edits: {spec: {before: <issued digest>, after: <result digest>}}\n"
    if ticket and workflow_schema(state) == 2 and "acceptance" in allowed:
        template += "# The first row creates its fragment. Do not run acceptance init mid-ticket.\n"
    from fr.run.followup import is_debug

    if is_debug(state) and step.id == "debug":
        template += (
            "\n# Required: ask about operations and human checks before resolving.\n"
            "# followup: {schema_version: 1, none: <why no work remains>}\n"
            "# Or: followup: {schema_version: 1, environments: [...], ops: [...], tester: [...]}\n"
        )
    progress: str | None = None
    if path.is_file():
        try:
            pending = load_record(path)
            if (
                ticket
                and ticket != pending.ticket
                and (
                    pending.ticket
                    or workflow_schema(state) == 2
                    or (attempt and attempt.ticket and attempt.ticket.number > 1)
                )
            ):
                progress = f"Different attempt: do not reuse, retag or submit this record — {rel}"
            else:
                progress = f"record in progress: {in_progress_summary(pending)} — {rel}"
        except RecordError as e:
            progress = f"record in progress but unreadable ({e}) — {rel}"
    return RecordBrief(path=rel, template=template, in_progress=progress)
