"""Adoption — in-flight work acquires a cursor (2026-08-30 spec §3.E).

A node's installed `fr` changes mid-flight. The migration framework brings the
*artifacts* up to date; this module answers the other half of the operator's
ask — "I do want an adoption path of in-flight work as well" — by reconstructing
a run cursor from artifacts that already exist:

    | Observed                        | Cursor lands on                  |
    | spec only                       | plan                             |
    | plan exists, no phase complete   | implement                        |
    | some phases complete             | implement (per-phase state kept) |
    | all phases complete, no PR       | review                           |
    | PR open                          | deliver                          |

Three things this module deliberately does NOT do:

1. **It does not fork a second way to write a run file.** It builds a
   `RunState` out of the same `fr.run.model` types `fr run start` uses and
   saves it through the same `save_run_state`. It sets an *initial* state; it
   never reimplements a transition. `complete_step` in `fr.run.steps`
   remains the only implementation of the done/failed cursor asymmetry, and an
   adopted run moves from here on exactly like a started one.
2. **It does not decide anything the plan already decides.** "Is this phase
   done?" is `fr.render.plan_locally_complete` — the same offline predicate the
   archive gate, the `fr status` sweep and the unarchived-plans tripwire use.
   "Does this plan already have a run?" is `fr.archive.find_run_for_plan`,
   which matches on the recorded `emitted.plan` rather than on a name.
3. **It never runs as a side effect.** `adoptable_plans` is a read; only
   `adopt_run` writes, and its callers are the explicit `fr run adopt` command
   and `fr migrate artifacts --adopt`. The CLI-entry migration gate *reports*
   the offer and stops there — an operator typing `fr status` must not
   discover new git-tracked files.

**Why an adopted run records its emitted spec and plan.** Archival keys on
`emitted.plan` (2026-08-14 spec §4.B): an adopted plan's run is named after its
plan folder (super-fr#1219), but `fr run start`'s is `<date>-<flattened-branch>`,
`--run-id` can name it anything, and a plan slug is authored independently, so a
name-keyed match silently never fires. A run adopted without those recordings
would be a run that never archives with its plan.
"""

from __future__ import annotations

import datetime as _dt
import re
import subprocess
from collections.abc import Callable, Collection, Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from fr.artifacts.layout import Layout, held_here, layout_for, repo_rel
from fr.artifacts.paths import KIND_DIRS, emitted_path, plan_id
from fr.journal.model import (
    JournalEntry,
    JournalParseError,
    parse_journal,
    resolve_journal_read_path,
    reviews_phase,
    unauthorized_fixes,
)
from fr.parser import Plan, PlanSchemaError, parse
from fr.render import plan_locally_complete
from fr.run import units
from fr.run.historical import HISTORICAL_REVIEWER, findings_witness, historical_review_refusal
from fr.run.model import (
    RunState,
    RunStateError,
    StepRecord,
    StopAfter,
    UnitRecord,
    current_run_schema_version,
    load_run_state,
    run_path,
    save_run_state,
    validate_run_id,
)
from fr.workflow.model import Step, WorkflowError, WorkflowManifest
from fr.workflow.resolve import recorded_workflow, resolve_workflow

__all__ = [
    "AdoptError",
    "Adoption",
    "Superseded",
    "carry_forward",
    "open_holds",
    "MANUAL_ITEM",
    "PLANS_REL",
    "adopt_run",
    "adoptable_plans",
    "adoption_offer_lines",
    "default_pr_state",
    "infer_adoption",
    "plan_phase_numbers",
    "plan_phase_tags",
]

MANUAL_ITEM = "manual"
"""The unit STATE of a phase the run deliberately never dispatched.

Both writers of a group's unit states use this one spelling — `fr run advance`
(`fr.commands.run_cmd._advance_group`) and adoption's `build_run_state` — so
a resumed run cannot disagree with a started one about which phases were
skipped and why (#496, spec §3.D.3). It is a vocabulary, not a field: no
schema change and no artifact version bump follow from it.
"""

DEFAULT_WORKFLOW = "fr-goal"
"""The `unit: run` shape a run cursor belongs to, when `--workflow` is absent.

NOT `fr.workflow.resolve.workflow_for_plan`, which answers a different
question — the granularity a plan *dispatches* at, defaulting to the
`unit: phase` sub-shape whose only step is `implement`. A cursor over that
shape could never land on `plan`, `review` or `deliver`.

The two defaults are contrasted in full at
`fr.workflow.shapes.FR_GOAL_PHASE_DISPATCH`'s docstring — one place, so the
distinction cannot be half-remembered in two (review r5-e3).
"""

PLANS_REL = Path(KIND_DIRS["plan"])

PrStateFn = Callable[[str], str | None]
"""`url -> "OPEN" | "CLOSED" | "MERGED" | None`, the vocabulary of
`GhClient.pr_status_by_url`. `None` means *undeterminable*, not "no PR"."""


class AdoptError(Exception):
    """Adoption could not produce a run. The CLI maps it to exit 2."""


@dataclass
class Superseded:
    """What `adopt_run(..., supersede=True)` found and did over an existing run
    — an outparam, like `notes`: the CLI previews from it and commits from it."""

    old: str
    """The run id replaced."""
    holds: list[tuple[str, str, str | None, str | None]] = field(default_factory=list)
    """`(step, unit key, agent, session)` of each open attempt the carry closes."""
    removed: list[Path] = field(default_factory=list)
    """Files this removed (the old cursor, the old usage file after its move)."""
    written: list[Path] = field(default_factory=list)
    """Files this wrote beyond the new cursor (the moved usage file)."""
    written_new: bool = False
    """False under a preview, where nothing was written."""


@dataclass(frozen=True)
class Adoption:
    """What was observed, before any run file exists."""

    cursor: str
    spec: str | None = None
    """Repo-relative spec path, when one is resolvable."""
    plan: str | None = None
    """Repo-relative plan-dir path, when a plan exists."""
    pr: str | None = None
    """PR url, recorded only when it was OBSERVED open."""
    phases: dict[str, str] = field(default_factory=dict)
    """`phase/<n>` -> `done` | `pending`, for every phase of the plan.

    Lifecycle only. It answers "has this phase's work happened?" and the
    inference table below reads it for exactly that — a `tag: manual` phase
    is `pending` until it is ticked, which is why an unticked manual phase
    still lands the cursor on `implement` rather than declaring the plan
    finished (2026-08-14 §4.C: `[manual]` is a routing attribute, not a
    lifecycle state).
    """
    manual: tuple[int, ...] = ()
    """Phase numbers whose `tag` is `manual` — the ROUTING fact, kept apart
    from the lifecycle one above (#496, spec §3.D.3).

    `build_run_state` records these as `phase/<n>: manual` instead of a
    `phase/<n>/<member>` item, because the fan-out will never dispatch them.
    Separate from `phases` on purpose: the two answer different questions and
    fusing them would make an unticked trailing manual phase look like an
    unfinished plan to the inference table, or a ticked front-loaded one look
    like a phase this run implemented.
    """
    notes: tuple[str, ...] = ()
    """Lines the CLI prints — how a judgement was reached, or could not be."""


# --- inference ------------------------------------------------------------


def _completed_phases(plan: Plan) -> dict[str, str]:
    return {
        f"phase/{p.phase.number}": ("done" if plan_locally_complete(p) else "pending")
        for p in plan.phases
    }


def infer_adoption(
    *,
    plan: Plan | None = None,
    spec_rel: str | None = None,
    plan_rel: str | None = None,
    pr_url: str | None = None,
    pr_state: PrStateFn | None = None,
) -> Adoption:
    """The inference table, and nothing else — pure, no I/O of its own.

    Two states the spec's table does not name, decided here:

    - **A plan folder with no phase files at all** (a skeleton `fr plan
      create` wrote before any phase) is *in flight*, cursor `implement`.
      `all(...)` over an empty sequence is vacuously true, so the opposite
      reading would call an empty plan finished; `completed_unarchived_plans`
      already guards the same trap with `plan.phases and all(...)`, and this
      agrees with it rather than inventing a second answer.
    - **An open PR over a plan whose phases are NOT all complete** does not
      reach `deliver`. The table's last two rows are one observation refined:
      "all phases complete" plus "and there is a PR". An open PR over
      unfinished work is a phase PR, not the delivery, and jumping the cursor
      to `deliver` would declare the implementation over.
    """
    if plan is None:
        return Adoption(cursor="plan", spec=spec_rel)

    phases = _completed_phases(plan)
    manual = tuple(sorted(p.phase.number for p in plan.phases if p.phase.tag == "manual"))
    if not phases or any(v == "pending" for v in phases.values()):
        return Adoption(
            cursor="implement", spec=spec_rel, plan=plan_rel, phases=phases, manual=manual
        )

    if pr_url is None:
        return Adoption(
            cursor="review",
            spec=spec_rel,
            plan=plan_rel,
            phases=phases,
            manual=manual,
            notes=(
                "every phase is complete and no PR was named (--pr <url>), so the cursor "
                "lands on `review`; pass --pr if one is already open.",
            ),
        )

    observed = pr_state(pr_url) if pr_state is not None else None
    if observed == "OPEN":
        return Adoption(
            cursor="deliver",
            spec=spec_rel,
            plan=plan_rel,
            pr=pr_url,
            phases=phases,
            manual=manual,
        )
    if observed is None:
        # Fail soft, downward. `pr_status_by_url` returns None for every
        # not-found/error condition — offline, no credentials, a deleted PR —
        # so "cannot tell" must never be reported as `deliver`. The cursor
        # lands on the row we CAN justify and says why.
        return Adoption(
            cursor="review",
            spec=spec_rel,
            plan=plan_rel,
            phases=phases,
            manual=manual,
            notes=(
                f"could not determine the state of {pr_url} (offline, or the host "
                "declined) — the cursor lands on `review`, the last row that is "
                "observable without the network.",
            ),
        )
    return Adoption(
        cursor="review",
        spec=spec_rel,
        plan=plan_rel,
        phases=phases,
        manual=manual,
        notes=(f"{pr_url} is {observed}, not open — the cursor lands on `review`.",),
    )


# --- building the run -----------------------------------------------------


def _step_emitting(manifest: WorkflowManifest, artifact: str) -> str | None:
    """The last step of the shape that declares `emits: [<artifact>]`."""
    found: str | None = None
    for step in manifest.steps:
        if artifact in step.emits:
            found = step.id
    return found


def _fan_out_step(manifest: WorkflowManifest) -> str | None:
    for step in manifest.steps:
        if step.for_each == "phase":
            return step.id
    return None


def plan_phase_tags(
    repo_root: Path, plan_rel: str, *, layout: Layout | None = None
) -> dict[int, str]:
    """Phase number -> `phase.tag` for the plan at repo-relative `plan_rel`.

    The tag-aware source of "which phases exist" (#496, 2026-09-20 spec
    §3.D.3). `for_each: phase` enumerates the **agentic** ones and records the
    rest as `phase/<n>: manual`, so the fan-out needs the typed set, not bare
    numbers — the narrowing that produced #496 was reading this plan for its
    phase numbers and discarding the tag that was right there.

    Raises `AdoptError` naming the path when the plan cannot be parsed
    (fail-closed, like every other unreadable-artifact path in this package).
    """
    try:
        plan = parse(emitted_path(repo_root, plan_rel, layout=layout))
    except PlanSchemaError as e:
        raise AdoptError(f"{plan_rel} is not a parseable plan: {e}") from e
    return {p.phase.number: p.phase.tag for p in plan.phases}


def plan_phase_numbers(repo_root: Path, plan_rel: str) -> list[int]:
    """Sorted phase numbers of the plan at repo-relative `plan_rel` — every
    phase, whatever its tag.

    Delegates to `plan_phase_tags` so there is ONE plan-reading path behind
    both questions. A caller that wants only the dispatchable phases filters
    the tags itself rather than re-deriving the phase list; the plan on disk
    is the one source of which phases exist, so a phase added mid-run is a
    new item, not a silent skip.
    """
    return sorted(plan_phase_tags(repo_root, plan_rel))


def _with_unit_states(record: StepRecord, states: dict[str, str]) -> StepRecord:
    """`record` carrying `states` — a one-line seam so adoption names the
    accessor layer once and phase 3 changes nothing here."""
    return units.with_unit_states(record, dict(states))


def build_run_state(
    manifest: WorkflowManifest,
    adoption: Adoption,
    *,
    run_id: str,
    branch: str,
    started: str,
    journal: Sequence[JournalEntry] = (),
    visual_phases: Collection[int] = (),
    notes: list[str] | None = None,
    prior: RunState | None = None,
    carried: Callable[[int], list[str]] | None = None,
) -> RunState:
    """An adopted `RunState`: the cursor, everything before it `done`, the
    cursor and everything after it `pending`.

    One rule, deliberately — a step is `done` iff the observed state proves the
    run got past it. Marking the cursor step `running` would claim a dispatch
    that never happened, and `fr run advance` would then refuse to dispatch it.

    Artifacts are attached to the step the SHAPE says emits them (`spec` to
    `brainstorm`, `plan` to `plan`, `pr` to `deliver` in the shipped fr-goal
    manifest), so the recording matches what a real run of that shape would
    have written. A shape with no such step still gets them, on the cursor
    step: archival depends on `emitted.plan` existing SOMEWHERE in the file,
    and losing it to a shape's authoring choice would strand the plan.
    """
    ids = [s.id for s in manifest.steps]
    group_id = _fan_out_step(manifest)
    group = next((s for s in manifest.steps if s.id == group_id), None)
    grouped = group is not None and bool(group.steps)
    cursor = adoption.cursor
    if cursor == "review" and "review" not in ids and grouped:
        # A grouped shape has no trailing `review` step — per-phase review
        # lives INSIDE the fan-out. An all-complete plan would otherwise be
        # unadoptable ("no step 'review'"), so the cursor lands on the group
        # with the review members still pending; the next `advance` dispatches
        # them. Fail soft, downward, per `infer_adoption`'s doctrine.
        assert group is not None
        cursor = group.id
        adoption = replace(
            adoption,
            cursor=cursor,
            notes=adoption.notes
            + (
                "every phase is implement-complete but the shape reviews "
                f"per phase inside {cursor!r} — the cursor lands there with "
                "the review members pending.",
            ),
        )
    if cursor not in ids:
        raise AdoptError(
            f"workflow {manifest.workflow!r} has no step {cursor!r} — the "
            f"observed state infers that cursor (steps: {', '.join(ids)}). A `unit: "
            f"{manifest.unit}` shape is not a run-level shape; adopt against a "
            f"`unit: run` shape such as {DEFAULT_WORKFLOW!r}."
        )
    cursor_index = ids.index(cursor)
    owed = _owed_before(manifest, cursor_index, prior)
    if owed is not None:
        # The lens review (spec 2026-11-12-review-lenses R13) leaves no artifact a
        # cursor could be inferred from, so adoption never calls it done: a run
        # carried onto a shape that has it owes it before `deliver`.
        cursor, cursor_index = ids[owed], owed
        adoption = replace(
            adoption,
            cursor=cursor,
            notes=adoption.notes
            + (
                f"{cursor!r} cannot be inferred from what is on disk, so the cursor "
                f"lands there, before {ids[owed + 1] if owed + 1 < len(ids) else 'the end'!r}.",
            ),
        )

    emitted: dict[str, dict[str, str]] = {}
    for artifact, value in (("spec", adoption.spec), ("plan", adoption.plan), ("pr", adoption.pr)):
        if value is None:
            continue
        target = _step_emitting(manifest, artifact) or adoption.cursor
        emitted.setdefault(target, {})[artifact] = value

    items_step = (group_id or cursor) if adoption.phases else None
    # #496 (spec §3.D.3): a manual phase is recorded as the flat
    # `phase/<n>: manual`, never as a member item, because the fan-out will
    # never dispatch it — `advance` writes exactly this, so a resumed run and
    # a started one agree. Keyed on `tag` alone, never on completion: a
    # ticked front-loaded manual phase waits on nobody (review `r4-f1`) but
    # is still not work this run did, and `done` would claim a dispatch that
    # never happened.
    manual = {f"phase/{n}" for n in adoption.manual}
    if grouped and adoption.phases:
        # Adoption reconstructs implement progress, never review outcomes: a
        # ticked-complete phase proves its implement member, so the items key
        # on the FIRST member and the review members stay pending for the next
        # `advance` to dispatch.
        assert group is not None
        first = group.steps[0].id
        items_map = {
            (key if key in manual else f"{key}/{first}"): (MANUAL_ITEM if key in manual else value)
            for key, value in adoption.phases.items()
        }
    else:
        items_map = {
            key: (MANUAL_ITEM if key in manual else value) for key, value in adoption.phases.items()
        }

    # The unit states go on through `fr.run.units` rather than into a field:
    # adoption is the FIRST writer of them (2026-08-30 §3.E — a half-implemented
    # plan has to record WHICH phases are already done, or the cursor says
    # `implement` and loses everything that made the adoption worth having), and
    # it writes NO attempts, because fr never dispatched those phases. An empty
    # history is the honest record of that; inventing an attempt to look uniform
    # would be the fabrication spec §3 forbids.
    steps = {
        step.id: _with_unit_states(
            StepRecord(
                state="done" if index < cursor_index else "pending",
                emitted=emitted.get(step.id) or None,
                members=[m.id for m in step.steps] or None,
            ),
            items_map if step.id == items_step else {},
        )
        for index, step in enumerate(manifest.steps)
    }
    from fr.run.tickets import execution

    state = RunState(
        # Born stamped with the version this fr writes — an adopted cursor is
        # a new artifact, not an old one, so it must not arrive stale.
        schema_version=current_run_schema_version(),
        run=run_id,
        workflow=f"{manifest.workflow}@{manifest.schema_version}",
        branch=branch,
        started=started,
        cursor=adoption.cursor,
        execution=execution(manifest),
        steps=steps,
    )
    if grouped and adoption.phases:
        assert group is not None
        state = _infer_historical_reviews(
            state,
            manifest,
            group,
            adoption,
            journal=journal,
            visual_phases=frozenset(visual_phases),
            notes=notes,
            prior=prior,
            carried=carried,
        )
    return state


def _owed_before(
    manifest: WorkflowManifest, cursor_index: int, prior: RunState | None
) -> int | None:
    """The index of the first step before the cursor that adoption may never infer
    done — the lens review, which declares `lenses` evidence — unless the run being
    superseded already did it; else None."""
    from fr.lenses.review import LENS_EVIDENCE

    for index, step in enumerate(manifest.steps[:cursor_index]):
        if LENS_EVIDENCE not in step.evidence:
            continue
        did = prior is not None and step.id in prior.steps and prior.steps[step.id].state == "done"
        if not did:
            return index
    return None


def _open_carried(repo_root: Path, plan_rel: str, phase: int) -> list[str]:
    """Qualified ids of the open findings a leftovers marker carries into *phase*; a
    marker fr cannot read refuses the adoption (review l-errors-r2)."""
    from fr.run.leftovers import carried_states
    from fr.run.verdict import RunRefusal

    try:
        carried = carried_states(repo_root, plan_rel, phase)
    except RunRefusal as r:
        raise AdoptError("\n".join(line.text for line in r.lines)) from r
    return [c.qid for c in carried if c.state == "open"]


def _infer_historical_reviews(
    state: RunState,
    manifest: WorkflowManifest,
    group: Step,
    adoption: Adoption,
    *,
    journal: Sequence[JournalEntry],
    visual_phases: frozenset[int],
    notes: list[str] | None,
    prior: RunState | None = None,
    carried: Callable[[int], list[str]] | None = None,
) -> RunState:
    """R8 (spec 2026-10-05-run-upgrade-midflight §D): a complete phase whose
    plan journal holds a review satisfying the historical bound, with no
    finding against it still open and none fixed without the operator, gets
    its review member `done` as `{review, reviewer: historical, findings}`.
    Every other phase's review member stays pending, and a note says why.
    When that leaves every unit of the group done, the group is done and the
    cursor moves to the step after it."""
    from fr.run.evidence.journals import target_finding_states
    from fr.run.evidence.target import EvidenceTarget

    review = next((m for m in group.steps if "review" in m.evidence), None)
    if review is None:
        return state
    entries = list(journal)
    unauthorized = set(unauthorized_fixes(entries))
    record = state.steps[group.id]
    said: list[str] = []
    manual = set(adoption.manual)
    # What clause 2 reads: the new cursor holds no attempts, so a superseded
    # cursor's steps stand in for it.
    seen = state.model_copy(update={"steps": {**state.steps, **(prior.steps if prior else {})}})
    for item, value in adoption.phases.items():
        n = int(item.removeprefix("phase/"))
        if value != "done" or n in manual:
            continue
        candidates = [e for e in entries if reviews_phase(e, n)]
        if not candidates:
            said.append(f"no `kind=review` entry for phase {n} — its review stays pending.")
            continue
        if n in visual_phases:
            said.append(f"phase {n} owes visual evidence — its review stays pending.")
            continue
        refusals = [
            historical_review_refusal(
                seen, n, e, owes_visual=False, review_key=f"{item}/{review.id}"
            )
            for e in reversed(candidates)
        ]
        chosen = next(
            (e for e, r in zip(reversed(candidates), refusals, strict=True) if r is None), None
        )
        if chosen is None:
            said.append(f"phase {n}'s review is not historical: {refusals[0]}.")
            continue
        # A finding that came back is one finding, its newest.
        states = target_finding_states(entries, EvidenceTarget("plan", n))
        still_open = [fid for fid, st in states.items() if st == "open"]
        # A generated leftovers phase also counts what its marker carries (spec
        # 2026-12-01-run-leftovers-phase R9), each finding folded in its own journal.
        still_open += carried(n) if carried is not None else []
        if still_open:
            said.append(f"phase {n} has open findings: {', '.join(still_open)}.")
            continue
        unauth = [fid for fid in states if fid in unauthorized]
        if unauth:
            said.append(f"phase {n} has findings fixed without the operator: {', '.join(unauth)}.")
            continue
        key = f"{item}/{review.id}"
        record = units.with_unit_state(record, key, "done")
        record = units.with_evidence(
            record,
            key,
            {
                "review": chosen.id,
                "reviewer": HISTORICAL_REVIEWER,
                "findings": findings_witness(states),
            },
        )
    steps = {**state.steps, group.id: record}
    ids = [s.id for s in manifest.steps]
    cursor = state.cursor
    settled = all(
        value == "done"
        and (
            int(item.removeprefix("phase/")) in manual
            or all(units.unit_state(record, f"{item}/{m.id}") == "done" for m in group.steps)
        )
        for item, value in adoption.phases.items()
    )
    if cursor == group.id and settled and ids.index(cursor) + 1 < len(ids):
        cursor = ids[ids.index(cursor) + 1]
        steps[group.id] = record.model_copy(update={"state": "done"})
        said.append(
            f"every phase was reviewed before this cursor existed — the cursor lands on {cursor!r}."
        )
    if notes is not None:
        notes.extend(said)
    return state.model_copy(update={"steps": steps, "cursor": cursor})


# --- carry-forward (spec 2026-10-05-run-upgrade-midflight §C) ----------------


def open_holds(state: RunState) -> list[tuple[str, str, str | None, str | None]]:
    """`(step id, unit key, agent, session)` of every attempt still open — the
    holds `carry_forward` closes as `abandoned`, listed so the preview can name
    whose work a supersede cuts off."""
    found: list[tuple[str, str, str | None, str | None]] = []
    for step_id, record in state.steps.items():
        for key in units.unit_keys(record):
            held = units.open_attempt(record, key)
            if held is not None:
                found.append((step_id, key, held.agent, held.session))
    return found


def _carry_unit(old: UnitRecord, fresh: UnitRecord | None, *, now: str) -> UnitRecord:
    """One carried unit: the old attempts (an open one closed `abandoned`), the
    old state when it was `done` (or `manual`), else the inference's, else
    `pending`; the old evidence when the old unit was done (real evidence beats
    an inferred historical one), else the inference's when it set any."""
    attempts = tuple(
        a.model_copy(update={"returned": now, "outcome": "abandoned"})
        if a.returned is None and not a.synthesized
        else a
        for a in old.attempts
    )
    state: str | None
    if old.state is None:
        state = None
    elif old.state in ("done", "manual"):
        state = old.state
    elif fresh is not None and fresh.state is not None:
        state = fresh.state
    else:
        state = "pending"
    if fresh is not None and fresh.state == "manual":
        state = "manual"
    keep_old = old.state == "done" or fresh is None or not fresh.evidence
    evidence = old.evidence if keep_old and old.evidence else (fresh.evidence if fresh else None)
    return UnitRecord.model_validate(
        {
            "state": state,
            "attempts": [a.model_dump(exclude_none=True) for a in attempts],
            "evidence": evidence,
        }
    )


def _carried_key_exists(key: str, step_id: str, members: list[str] | None) -> bool:
    """Is `key` a unit the current shape still has under `step_id`?"""
    parts = key.split("/")
    if parts[0] == "step":
        return key == f"step/{step_id}"
    if parts[0] != "phase" or len(parts) < 2 or not parts[1].isdigit():
        return False
    if len(parts) == 2:
        return True
    return members is not None and "/".join(parts[2:]) in members


def carry_forward(old: RunState, new: RunState, *, now: str) -> RunState:
    """`new` with every fact of `old` that is still meaningful in `new`'s shape
    merged in (R6): gate clearance and who answered it, emitted keys `new` lacks,
    EVERY unit whose step and member `new` still has (with attempts and evidence),
    `driver`, and the `at` of a step both call `done`. Pure.

    An open attempt arrives with `returned=now` and `outcome=abandoned` — what
    `fr run claim --abandoned` writes — so the result holds nothing and `advance`
    can re-brief. Steps and members `new` no longer has are dropped."""
    steps: dict[str, StepRecord] = {}
    for step_id, fresh in new.steps.items():
        prior = old.steps.get(step_id)
        if prior is None:
            steps[step_id] = fresh
            continue
        update: dict[str, object] = {}
        if prior.gate is not None:
            update["gate"] = prior.gate
        if prior.answered_by is not None:
            update["answered_by"] = prior.answered_by
        if prior.emitted:
            update["emitted"] = {**prior.emitted, **(fresh.emitted or {})}
        if prior.state == "done" and fresh.state == "done" and prior.at is not None:
            update["at"] = prior.at
        record = fresh.model_copy(update=update)
        for key in units.unit_keys(prior):
            unit = units.unit_record(prior, key)
            if unit is None or not _carried_key_exists(key, step_id, fresh.members):
                continue
            record = units.with_unit_record(
                record, key, _carry_unit(unit, units.unit_record(fresh, key), now=now)
            )
        steps[step_id] = record
    return new.model_copy(
        update={
            "steps": steps,
            "driver": old.driver or new.driver,
            "base_branch": old.base_branch if old.base_branch is not None else new.base_branch,
        }
    )


def _rel(repo_root: Path, path: Path) -> str:
    """*path* relative to the checkout, or, under quiet and stealth, as a run cursor's reader
    is given the artifact there (`fr.artifacts.emitted.named`)."""
    layout = layout_for(repo_root, read_only=True)
    if not layout.archives:
        found = layout.id_of(path.resolve())
        if found is None:
            raise AdoptError(f"{path} is no artifact of a feature of this repo")
        return repo_rel(*found)
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        raise AdoptError(f"{path} is not inside the repo at {repo_root}") from None


# --- a feature nobody has started, or one that was given up (R7 of spec
# 2026-12-12-fr-branch-layout) -------------------------------------------------------------


@dataclass(frozen=True)
class Claimed:
    """What `claim_target` found below the placement: the plan or spec it names, the feature
    that holds it and the branch that has it, and the commit that gives that feature to this
    branch, still to make (None when it is this branch's already)."""

    target: Path
    feature: str
    owner: str | None = None
    move: Callable[[], None] | None = None


def claim_target(repo_root: Path, target: Path, *, take_over: bool = False) -> Claimed | None:
    """Under quiet and stealth, *target* as a plan or a spec of some feature: its id (new, old
    or with a slash), or a path below the placement. A spec's own id names its plan where it has
    exactly one, as the spec and the feature have one id. None when it names neither; then, and
    under `repo`, adoption goes on with *target* as it is. A feature that is another branch's,
    and a plan that a run drives already, are refused before anything is written."""
    from fr.artifacts.clean_layout import CleanLayout
    from fr.artifacts.paths import outside_repo
    from fr.placement.claim import catch_up, claim, feature_of, refuse_unseen
    from fr.settings import SettingsError

    if outside_repo(repo_root) is None:
        if take_over:
            raise AdoptError("--take-over is for the quiet and stealth placements")
        return None
    try:
        catch_up(repo_root)
        layout = layout_for(repo_root, read_only=True)
        assert isinstance(layout, CleanLayout)  # noqa: S101 — the only layout outside `repo`
        asked: Path | str = target.resolve() if target.exists() else target.as_posix()
        fid = feature_of(layout, asked, "plan", "spec")
        if fid is None:
            refuse_unseen(repo_root, layout, asked, "plan", "spec")
            return None
        found = _adoptable(layout, fid, asked)
        move = claim(repo_root, fid, take_over=take_over)  # another branch's is refused first
        run = next((r for r, f in layout.held("run", feature=fid).items()
                    if _drives(f, found, layout)), None)  # fmt: skip
        if run is not None and move is not None and not take_over:
            raise AdoptError(
                f"{found.name if found.is_dir() else fid} already has a run, {run}, and no "
                f"branch: add `branch:` to {fid}'s feature.yaml, or adopt it with --take-over"
            )
        return Claimed(found, fid, layout.index.entries[fid].claims[0], move)
    except SettingsError as e:
        raise AdoptError(str(e)) from e


def _adoptable(layout: Any, fid: str, asked: Path | str) -> Path:
    """The plan folder or the spec file that *asked* names in feature *fid*."""
    plans = layout.held("plan", feature=fid)
    if isinstance(asked, Path):
        found = layout.id_of(asked)
        if found is not None and found[0] == "plan":
            return Path(layout.path(*found))
        return asked
    with suppress(Exception):
        path = layout.path("plan", asked)
        if path.is_dir():
            return Path(path)
    if len(plans) > 1:
        raise AdoptError(f"{fid} has {len(plans)} plans ({', '.join(plans)}): name one")
    return Path(next(iter(plans.values()), None) or layout.path("spec", fid, feature=fid))


def _drives(cursor: Path, target: Path, layout: Any) -> bool:
    """Whether the run at *cursor* drives *target* (a run of the spec drives its plans); one
    that cannot be read may."""
    import yaml

    try:
        doc = yaml.safe_load(cursor.read_text(encoding="utf-8"))
    except OSError, yaml.YAMLError:
        return True
    steps = doc.get("steps") if isinstance(doc, dict) else None
    plans = [
        e["plan"]
        for r in (steps or {}).values()
        if isinstance(r, dict) and isinstance(e := r.get("emitted"), dict) and e.get("plan")
    ]
    feature = layout.home_of(cursor).feature
    return not plans or any(
        layout.emitted(str(p).rstrip("/"), feature=feature) == target for p in plans
    )


ARCHIVE_SEGMENT = "implemented"


def _check_live_plan_location(repo_root: Path, target: Path) -> None:
    """The plan must be a LIVE plan of THIS repo (review r5-e4).

    `_rel` already refuses a target outside the repo, which covers traversal.
    Two more shapes need saying out loud:

    - a directory that merely happens to hold a `_meta.yaml` (a scratch copy, a
      vendored tree) — adoption would write a run about a plan `fr archive`,
      `fr apply` and the bridge will never see, because none of them look
      outside `docs/fr/plans/`;
    - an **archived** plan under `implemented/` — archived work is not in
      flight, `implemented/` is frozen (2026-08-30 spec §2), and a cursor over
      completed work is exactly the noise §3.E says adoption must not create.
    """
    layout = layout_for(repo_root, read_only=True)
    if not layout.archives:
        found = layout.id_of(target.resolve())
        if found is None or found[0] != "plan":
            raise AdoptError(f"{target} is not a plan of this repo")
        return
    rel = Path(_rel(repo_root, target))
    if ARCHIVE_SEGMENT in rel.parts:
        raise AdoptError(
            f"{rel} is an archived plan — adoption gives a cursor to work in flight, "
            "and archived plans are frozen (they record what shipped)"
        )
    if rel.parent != PLANS_REL:
        raise AdoptError(
            f"{rel} is not a plan of this repo: a plan folder lives directly under "
            f"{PLANS_REL.as_posix()}/"
        )


def observe_target(
    repo_root: Path, target: Path, *, owned: bool = True
) -> tuple[Plan | None, str | None, str | None]:
    """`(plan, spec_rel, plan_rel)` for an adoption target.

    The target is a **plan dir** in the normal case. A **spec file** is also
    accepted, because the table's first row — "spec only" — is a state in
    which no plan dir exists to point at; refusing it would make the row
    unreachable through the command that implements the table. *owned* is False for a plan
    whose feature is no checkout's yet.
    """
    if target.is_dir() and (target / "_meta.yaml").is_file():
        _check_live_plan_location(repo_root, target)
        try:
            plan = parse(target, say_unnamed=owned)
        except PlanSchemaError as e:
            raise AdoptError(f"{target} is not a parseable plan: {e}") from e
        return plan, plan.spec_path, _rel(repo_root, target)
    if target.is_file() and target.suffix == ".md":
        return None, _rel(repo_root, target), None
    raise AdoptError(
        f"{target} is neither a plan folder (a directory with _meta.yaml) nor a spec "
        "markdown file — `fr run adopt` reconstructs a cursor from artifacts that "
        "already exist"
    )


def current_branch(repo_root: Path) -> str | None:
    """The checked-out branch, or `None` (detached HEAD, not a repo, no git)."""
    try:
        out = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except subprocess.CalledProcessError, FileNotFoundError:
        return None
    return out if out and out != "HEAD" else None


def default_pr_state(repo_root: Path, warn: Callable[[str], None] | None = None) -> PrStateFn:
    """PR state via the host adapter, not a `gh` subprocess.

    `GhClient.pr_status_by_url` exists for exactly this question and is
    implemented for GitHub, GitLab and Gitea, so adoption inherits multi-backend
    support instead of hardcoding one host's CLI. It already fails soft
    (`None` on any not-found/error condition); this keeps that contract by
    swallowing transport failures too — an adoption must not die because the
    network is down, it must fall back to the row it can justify. The failure is
    not silent: `warn`, when given, gets `fr.forge_body.read_failure`'s one line
    (the command layer prints it; `fr.run` writes to no stream).
    """

    def observe(url: str) -> str | None:
        try:
            from fr.hostclient import client_for

            info = client_for(repo_root).pr_status_by_url(url)
        except Exception as exc:
            if warn is not None:
                from fr.forge_body import read_failure

                warn(read_failure(url, exc))
            return None
        if not info:
            if warn is not None:
                from fr.forge_body import NO_STATE, read_failure

                warn(read_failure(url, NO_STATE))
            return None
        state = info.get("state")
        return state if isinstance(state, str) else None

    return observe


_PR_URL_RE = re.compile(
    r"^https?://[^/]+/(?P<repo>.+?)(?:/-)?/(?:pull|pulls|merge_requests)/\d+/?$"
)
"""`<host>/<owner>/<name>/{pull,pulls,-/merge_requests}/<n>` — the three PR-URL
shapes `fr.hostclient` already speaks (2026-07-09 multi-backend spec). GitLab
subgroups make `<repo>` more than two segments, hence the non-greedy `.+?`."""


def _pr_repo(pr_url: str) -> str | None:
    """The `owner/name` a PR URL names, or `None` when it is unreadable."""
    m = _PR_URL_RE.match(pr_url.strip())
    return m.group("repo") if m else None


def _check_pr_repo(pr_url: str, target_repo: str) -> None:
    """`--pr` must name a PR in the plan's own repo (review r5-e4).

    "This PR delivers this plan" is what the flag asserts. A PR in another
    repo does not, and recording it lands the cursor on `deliver` pointing at
    somebody else's work — a wrong answer that looks like a right one. A URL
    this parser cannot read at all is left alone: `infer_adoption` already
    degrades unreadable PR state to `review` with a note, which is the
    conservative direction.
    """
    pr_repo = _pr_repo(pr_url)
    if pr_repo is None:
        return
    if pr_repo != target_repo:
        raise AdoptError(
            f"--pr names a PR in {pr_repo!r}, but this plan targets {target_repo!r}. "
            "A run's PR is the one delivering ITS plan."
        )


def _clean(repo_root: Path) -> bool:
    """Whether a run's id is its feature's: under quiet and stealth, not under `repo`."""
    return not layout_for(repo_root, read_only=True).archives


def adopted_run_id(
    repo_root: Path,
    run_id: str | None,
    plan_rel: str | None,
    branch: str,
    claiming: str | None = None,
) -> str:
    """The id an adopted run takes (super-fr#1219, spec
    `2026-11-17-batch-acceptance-edits` R9, R11).

    An explicit `--run-id` wins. Otherwise a plan's run is named after the plan
    folder (already `YYYY-MM-DD-<slug>`), so N plans adopted on one branch get N
    ids; the old `<date>-<branch>` id gave them one, and every plan after the
    first was refused. A spec with no plan keeps `<date>-<branch>`: its stem would
    be the id its plan's later adoption needs. Every id passes `validate_run_id`,
    the gate `fr run start` applies (review r5-b1) to what becomes a path segment.
    *claiming* is the feature this branch is about to take, which its checkout does not write
    yet.
    """
    if _clean(repo_root):
        from fr.run.steps import new_run_id, next_run_id

        if claiming is not None:
            return next_run_id(layout_for(repo_root, read_only=True), claiming, run_id)
        return new_run_id(repo_root, run_id)
    if run_id:
        return validate_run_id(run_id)
    if plan_rel is not None:
        return validate_run_id(Path(plan_rel).name)
    # Imported here, not at module scope: `fr.run.steps` imports this module
    # (`plan_phase_tags`), so a top-level import is a cycle. The derivation
    # must stay identical to `fr run start`'s.
    from fr.run.steps import derive_run_id

    return derive_run_id(branch)


def _default_branch_warning(repo_root: Path, branch: str) -> str | None:
    """One note when the adopted run records the repository's default branch
    (spec `2026-11-17-batch-acceptance-edits` R12), else `None`.

    The default is the remote default ref with its remote prefix removed
    (`origin/main` -> `main`). No remote, a ref fr cannot name, or a git that
    cannot answer mean no warning: adoption still adopts either way.
    """
    from fr.git import GitRefusal, GitUnavailableError, remote_default_ref

    try:
        ref = remote_default_ref(repo_root)
    except GitUnavailableError:
        return None
    if ref is None or isinstance(ref, GitRefusal) or "/" not in ref:
        return None
    if ref.split("/", 1)[1] != branch:
        return None
    return (
        f"the run records `{branch}`, this repository's default branch; if the work "
        "belongs on a feature branch, adopt it again with `--branch <b>` "
        "(`fr run adopt <target> --supersede --branch <b>`)."
    )


def adopt_run(
    repo_root: Path,
    target: Path,
    *,
    branch: str | None = None,
    run_id: str | None = None,
    workflow: str | None = None,
    pr_url: str | None = None,
    pr_state: PrStateFn | None = None,
    shipped_root: Path | None = None,
    notes: list[str] | None = None,
    supersede: bool = False,
    take_over: bool = False,
    dry_run: bool = False,
    superseded: Superseded | None = None,
    preview: bool = False,
    expect: str | None = None,
    stop_after: StopAfter | None = None,
    warn: Callable[[str], None] | None = None,
) -> RunState:
    """Reconstruct and save a run cursor for `target`. Returns the saved state.

    `supersede` (spec 2026-10-05-run-upgrade-midflight §C) replaces the plan's
    existing run: the old cursor is parsed and carried forward
    (`carry_forward`), its file removed, its usage file moved to the new id. With
    no existing run it is a plain adopt. `dry_run` previews that replacement —
    nothing is written — and is ignored when there is nothing to replace.
    `superseded` is the outparam describing it.

    `take_over` (quiet and stealth) gives the feature of a branch that was given up to this
    one. A run that branch left stays as it is, and this one is the feature's next
    (`<feature>--run-2`), unless `supersede` says to replace it, with a preview like any other.
    Every refusal below comes before the claim is made, which is pushed at once: a refused
    adoption leaves the feature whose it was.

    The run file is written beside the artifacts it describes — in
    `repo_root`, never through `ensure_run_workspace`. `fr run start` enters
    isolation because a run being *born* has no workspace yet; an adopted run
    describes work already under way, so its workspace is wherever those
    artifacts are. Provisioning a worktree (or starting a container) as a side
    effect of adopting would be the reverse of the §4.B rule it looks like:
    the run belongs with its plan, and the plan is here.

    `notes` is an outparam (the `failures` shape `fr_dispatch.discover_plans`
    already uses): the inference's own explanations of what it could not
    observe, appended in order, for the caller to print. They are not part of
    the run file — a run file records where the cursor is, not why.
    """
    from fr.run import solo
    from fr.workflow.available import refuse_disabled
    from fr.workflow.check import check_workflow
    from fr.workflow.model import DOCUMENT_REVIEWS

    document = stop_after is not None and stop_after.step in DOCUMENT_REVIEWS
    if (preview or expect is not None) and not (
        document or stop_after and stop_after.step == "plan"
    ):
        raise AdoptError("--preview and --expect require --stop-after plan or a document review")
    if stop_after and stop_after.step == "review":
        raise AdoptError("debug review requires an existing debug run")

    resolved_branch = branch or current_branch(repo_root)
    if not resolved_branch:
        raise AdoptError(
            "could not determine the branch to adopt onto (detached HEAD, or not a git "
            "checkout) — pass --branch <b>"
        )

    name = workflow or DEFAULT_WORKFLOW
    try:
        manifest = resolve_workflow(name, repo_root, shipped_root=shipped_root)
    except WorkflowError as e:
        raise AdoptError(str(e)) from e

    if stop_after and (document or stop_after.step == "plan"):
        # Lazy: document_review builds on this module's adoption pieces, so a top-level
        # import here would be circular.
        from fr.run.document_review import infer_review

        if supersede or take_over or pr_url or (preview and expect is not None):
            raise AdoptError(
                "standalone plan or review cannot combine --supersede, --take-over, "
                "a PR or both --preview and --expect"
            )
        refuse_disabled(name, repo_root)
        if errors := check_workflow(manifest, repo_root):
            raise AdoptError(f"invalid workflow: {errors[0]}")
        try:
            state, revision = infer_review(
                repo_root, target, manifest, stop_after, resolved_branch, run_id
            )
        except (OSError, UnicodeError) as e:
            raise AdoptError(f"cannot read review inputs: {e}") from e
        if preview:
            if notes is not None:
                notes.append(
                    f"preview: {state.run} next: {state.cursor}; adopt with --expect {revision}"
                )
        elif expect != revision:
            raise AdoptError("review inputs not previewed or changed; repeat with --preview")
        else:
            save_run_state(repo_root, state)
        return state

    claimed = claim_target(repo_root, target, take_over=take_over)
    move = claimed.move if claimed is not None else None
    if claimed is not None:
        if move is not None and branch is not None and branch != current_branch(repo_root):
            raise AdoptError(
                f"--branch {branch}: the feature is given to the branch of this checkout, "
                f"{current_branch(repo_root) or '(a detached HEAD)'}"
            )
        target = claimed.target
        _refuse_unreadable_cursor(repo_root, claimed.feature)
    plan, spec_rel, plan_rel = observe_target(repo_root, target, owned=move is None)

    old_id: str | None = None
    old_state: RunState | None = None
    if plan_rel is not None:
        # IDEMPOTENT (review r5-e4). A plan that already has a run has a
        # cursor; minting a second splits the control log in two, and
        # `fr archive` moves only the one it finds. Matched by `emitted.plan`,
        # the same data `fr archive` keys on — never by a name convention.
        from fr.archive import find_run_for_plan

        existing = find_run_for_plan(repo_root, Path(plan_rel), branch=resolved_branch, raw=True)
        if existing is not None and not (move is not None and take_over and not supersede):
            if not supersede:
                raise AdoptError(
                    f"{plan_rel} already has a run: {existing}. Inspect it with "
                    f"`fr run status {existing}`, move it onto the current shape with "
                    f"`fr run reshape {existing}`, or replace it with "
                    f"`fr run adopt {plan_rel} --supersede` (carries its gate answers, "
                    "units and evidence forward)."
                )
            old_id = existing
            old_state = _owning_old_cursor(repo_root, existing, plan_rel)
            _refuse_live_step_records(repo_root, existing)

    # A disabled shape binds no NEW run (alacarte R2); superseding a run onto its own
    # shape is that run continuing, so it is allowed.
    if old_state is None or name != old_state.workflow.partition("@")[0]:
        try:
            refuse_disabled(name, repo_root)
        except WorkflowError as e:
            raise AdoptError(str(e)) from e

    if old_state is not None:
        if name == old_state.workflow.partition("@")[0]:
            try:
                manifest = recorded_workflow(
                    old_state.workflow, repo_root, shipped_root=shipped_root
                )
            except WorkflowError as e:
                raise AdoptError(str(e)) from e
        elif not old_state.workflow.endswith(f"@{manifest.schema_version}"):
            raise AdoptError("cross-schema supersession refused; use `fr run reshape` first")
    if manifest.schema_version == 2:
        if errors := check_workflow(manifest, repo_root):
            raise AdoptError(f"invalid workflow: {errors[0]}")

    if pr_url is not None and plan is not None:
        _check_pr_repo(pr_url, plan.meta.target_repo)

    adoption = infer_adoption(
        plan=plan,
        spec_rel=spec_rel,
        plan_rel=plan_rel,
        pr_url=pr_url,
        pr_state=pr_state if pr_state is not None else default_pr_state(repo_root, warn),
    )

    from fr.settings import SettingsError

    try:
        rid = (
            old_id
            if old_id is not None and _clean(repo_root) and run_id is None
            else adopted_run_id(
                repo_root,
                run_id,
                plan_rel,
                resolved_branch,
                claimed.feature if claimed is not None and move is not None else None,
            )
        )
    except (RunStateError, SettingsError) as e:
        raise AdoptError(str(e)) from e
    path = run_path(repo_root, rid)
    # The same-day case: the derived path IS the old cursor's, and overwriting
    # it is the point. Any OTHER existing path still refuses.
    if path.exists() and not (old_id is not None and rid == old_id):
        raise AdoptError(
            f"run {rid!r} already exists at {path} — adoption reconstructs a cursor for "
            "work that has none; use `fr run status` to see the one that exists"
        )

    if notes is not None:
        if claimed is not None and move is not None:
            was = f", in place of {claimed.owner}" if claimed.owner else ""
            notes.append(f"{claimed.feature} is {resolved_branch}'s{was}")
        notes.extend(adoption.notes)
        warning = _default_branch_warning(repo_root, resolved_branch)
        if warning is not None:
            notes.append(warning)

    journal, visual_phases = _review_inputs(repo_root, plan_rel, adoption, notes)
    started = _dt.datetime.now(_dt.UTC).replace(microsecond=0).isoformat()
    state = build_run_state(
        manifest,
        adoption,
        run_id=rid,
        branch=resolved_branch,
        started=started,
        journal=journal,
        visual_phases=visual_phases,
        notes=notes,
        prior=old_state,
        carried=lambda n: _open_carried(repo_root, plan_rel, n) if plan_rel else [],
    )
    if old_state and (old_state.stop_after or old_state.paused or old_state.reshape_history):
        raise AdoptError(
            "supersession would lose a stop or reshape history; resume the existing run"
        )
    # Select on the state that would actually be saved. Real attempts and
    # completed members take precedence over progress inferred from files.
    if old_id is not None and old_state is not None:
        from fr.run.tickets import check_supersession

        check_supersession(repo_root, old_state, manifest)
        state = carry_forward(old_state, state, now=started)
    if stop_after:
        state = solo.select(repo_root, manifest, state, stop_after, entering=True)
    if old_id is None or old_state is None:
        _take(move)
        save_run_state(repo_root, state)
        return state

    effects = superseded if superseded is not None else Superseded(old=old_id)
    effects.old = old_id
    effects.holds = open_holds(old_state)
    moves = [
        m for m in (_usage_move(repo_root, old_id, rid), _shape_move(repo_root, old_id, rid)) if m
    ]
    if dry_run:
        return state
    _take(move)
    save_run_state(repo_root, state)
    effects.written_new = True
    if old_id != rid:
        run_path(repo_root, old_id).unlink()
        effects.removed.append(run_path(repo_root, old_id))
    for src, dst in moves:
        dst.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dst)
        effects.removed.append(src)
        effects.written.append(dst)
    return state


def _refuse_unreadable_cursor(repo_root: Path, feature: str) -> None:
    """A cursor of *feature* that no reader takes may be the run of what is adopted: refused,
    naming it, and never read as "there is no run"."""
    from fr.archive import _read_any_version

    for path in layout_for(repo_root, read_only=True).held("run", feature=feature).values():
        try:
            known = _read_any_version(path.read_text(encoding="utf-8")) is not None
        except OSError, UnicodeDecodeError:
            known = False
        if not known:
            raise AdoptError(
                f"{path} cannot be read as a run cursor, so whether {feature} has a run is not "
                "known: nothing was written. Put the file right, or remove it, and run this again"
            )


def _take(move: Callable[[], None] | None) -> None:
    """Give the feature to this branch, the last thing before its run is written."""
    from fr.settings import SettingsError

    if move is None:
        return
    try:
        move()
    except SettingsError as e:
        raise AdoptError(str(e)) from e


def _readable_old_cursor(repo_root: Path, run_id: str) -> RunState:
    """The run `--supersede` replaces, parsed with the CURRENT model. One fr
    cannot read refuses: carrying forward from a file it cannot read would be a
    guess, and `fr migrate artifacts --yes` is the fix."""
    try:
        return load_run_state(repo_root, run_id)
    except RunStateError as e:
        raise AdoptError(
            f"run {run_id!r} was written for a different fr and cannot be read by this "
            f"one ({e}) — carrying its facts forward would be a guess. Run "
            "`fr migrate artifacts --yes` first, then retry."
        ) from e


def _owning_old_cursor(repo_root: Path, run_id: str, plan_rel: str) -> RunState:
    """The cursor `--supersede` replaces — and proof that the file it will read,
    carry from and DELETE is the one that names this plan (reviews p3-r1, p3-r2).

    `find_run_for_plan` returns the `run:` string from inside the matching file,
    not that file's name. Used as a path segment unchecked, a crafted `run:
    ../…` steers the read, the unlink and the usage rename outside `runs/`; and a
    file whose name disagrees with its `run:` sends all three to a DIFFERENT
    run's file. So: the id must be a valid run id, and `runs/<id>.yaml` must
    itself record this plan — otherwise refuse, touching nothing."""
    try:
        validate_run_id(run_id)
    except RunStateError as e:
        raise AdoptError(
            f"the run file that names {plan_rel} records an invalid run id {run_id!r} "
            f"({e}) — fr will not build a path from it. Inspect {KIND_DIRS['run']}/ "
            "by hand."
        ) from e
    mismatch = AdoptError(
        f"a run file names {plan_rel} with `run: {run_id}`, but "
        f"{_shown(repo_root, run_path(repo_root, run_id))} is not that cursor — "
        "a run file whose name disagrees with its `run:` field. Superseding would "
        "read and delete the wrong file; rename the file to match its `run:` first."
    )
    if not run_path(repo_root, run_id).is_file():
        raise mismatch
    state = _readable_old_cursor(repo_root, run_id)
    owns = any(
        (record.emitted or {}).get("plan", "").rstrip("/") == plan_rel.rstrip("/")
        for record in state.steps.values()
    )
    if state.run != run_id or not owns:
        raise mismatch
    return state


def _shown(repo_root: Path, path: Path) -> str:
    """*path* as a message names it: below the checkout, or whole where it is outside it."""
    return (path.relative_to(repo_root) if path.is_relative_to(repo_root) else path).as_posix()


def _refuse_live_step_records(repo_root: Path, run_id: str) -> None:
    """A step record under `<old>.records/` is work in hand whose `run:` names the
    old id. `pr-body.md` is a rendering, not a record."""
    from fr.record.model import records_dir

    folder = records_dir(repo_root, run_id)
    if not folder.is_dir():
        return
    live = sorted(p.name for p in folder.iterdir() if p.is_file() and p.name != "pr-body.md")
    if live:
        raise AdoptError(
            f"run {run_id!r} has a live step record ({', '.join(live)} under "
            f"{_shown(repo_root, folder)}/) — work in hand that names it. "
            "Resolve it (`fr run resolve --record`) or delete it, then retry."
        )


def _usage_move(repo_root: Path, old_id: str, new_id: str) -> tuple[Path, Path] | None:
    """`(old usage file, new usage file)` when the old run has one that must move
    to the new id; refuses (before anything is written) when the destination
    already exists."""
    from fr.usage.file import usage_path

    return _file_move("usage file", usage_path, repo_root, old_id, new_id)


def _shape_move(repo_root: Path, old_id: str, new_id: str) -> tuple[Path, Path] | None:
    """`_usage_move` for the run's shape file (spec 2026-11-24-show-me-visuals R17)."""
    from fr.shape import shape_path

    return _file_move("shape file", shape_path, repo_root, old_id, new_id)


def _file_move(
    what: str, locate: Callable[[Path, str], Path], repo_root: Path, old_id: str, new_id: str
) -> tuple[Path, Path] | None:
    """`(old file, new file)` for a per-run file `locate` places, when the old run has
    one; refuses, before anything is written, when the destination already exists."""
    if old_id == new_id:
        return None
    src, dst = locate(repo_root, old_id), locate(repo_root, new_id)
    if not src.is_file():
        return None
    if dst.exists():
        raise AdoptError(
            f"{dst} already exists — the {what} of run {old_id!r} cannot move onto it. "
            "Pick another --run-id, or remove that file."
        )
    return src, dst


def _review_inputs(
    repo_root: Path, plan_rel: str | None, adoption: Adoption, notes: list[str] | None
) -> tuple[list[JournalEntry], frozenset[int]]:
    """What R8's inference reads from disk: the plan journal's entries (the
    reader the resolve-time evidence gate uses) and the complete phases that
    owe `visual` evidence. Fail-soft and downward: an unreadable journal infers
    no review, an unreadable matrix or plan counts the phase as owing visual."""
    if plan_rel is None:
        return [], frozenset()
    from fr.run.visual import VisualRefusedError, owed_for_unit

    entries: list[JournalEntry] = []
    path = resolve_journal_read_path(repo_root, "plan", Path(plan_rel).name)
    if path.is_file():
        try:
            entries = parse_journal(path.read_text())
        except (JournalParseError, OSError) as e:
            if notes is not None:
                notes.append(f"the plan journal {path} is unreadable ({e}) — no review inferred.")
    visual: set[int] = set()
    for item, value in adoption.phases.items():
        n = int(item.removeprefix("phase/"))
        if value != "done":
            continue
        try:
            if owed_for_unit(repo_root, plan_rel=plan_rel, phase=n, spec_rel=None):
                visual.add(n)
        except VisualRefusedError:
            visual.add(n)
    return entries, frozenset(visual)


# --- what the migration offers -------------------------------------------


def adoptable_plans(repo_root: Path) -> tuple[Path, ...]:
    """Live plan dirs that are in flight and have no run — the offer set.

    Excluded, each for its own reason:

    - **Complete plans.** Spec §3.E: "A plan whose work is finished gets no
      run — a cursor over completed work is noise." Completeness is
      `plan_locally_complete` over every phase, the same offline definition
      `completed_unarchived_plans` uses.
    - **Plans that already have a run**, found by `emitted.plan` rather than by
      slug (`fr.archive.find_run_for_plan`).
    - **Unparseable plans.** A malformed or version-excluded plan is a
      different problem, and must not wedge a migration that is otherwise fine.
    - **Archived plans**, structurally: only `docs/fr/plans/` is
      walked.
    """
    from fr.archive import find_run_for_plan

    layout = layout_for(repo_root, read_only=True)
    offers: list[Path] = []
    for name, plan_dir in held_here(layout, "plan").items():
        try:
            plan = parse(plan_dir)
        except PlanSchemaError:
            continue
        if plan.phases and all(plan_locally_complete(p) for p in plan.phases):
            continue
        if find_run_for_plan(repo_root, Path(repo_rel("plan", name))) is not None:
            continue
        offers.append(plan_dir)
    return tuple(offers)


def adoption_offer_lines(repo_root: Path) -> tuple[str, ...]:
    """The offer, as text. Reports; never adopts (spec §3.E: "offered, not
    forced"). Shared by the CLI-entry gate and `fr migrate artifacts` so the
    two cannot describe the same situation differently."""
    try:
        plans = adoptable_plans(repo_root)
    except Exception:  # pragma: no cover — a broken tree must not wedge a command
        return ()
    if not plans:
        return ()
    lines = [
        f"  {len(plans)} in-flight plan(s) have no run cursor. Adoption is offered, not forced:"
    ]
    layout = layout_for(repo_root, read_only=True)
    lines.extend(
        f"    fr run adopt {layout.rel('plan', p.name) if layout.archives else plan_id(p)}"
        for p in plans
    )
    return tuple(lines)
