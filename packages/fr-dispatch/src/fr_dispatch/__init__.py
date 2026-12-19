"""Queue protocol + runner framework — `discover_plans` + `tick`.

Runner-agnostic since the super-fr split (2026-06-05 design): `tick`
orchestrates observe → render → diff → apply → dispatch against the
`fr_dispatch.protocols.Runner` contract, which each runner adapter
(`fr_cncd`, `fr_herdr`, `fr_claude_cloud`) implements. These functions are
intentionally NOT wired into the CLI — a bridge daemon that ticks a runner
consumes them as a library.

`tick` iterates `WorkItem`s (2026-08-14 workflow-shapes spec §4.D), not
phases: the granularity is the shape's declared `unit`, and every item
comes from the one builder, `fr_dispatch.item_graph.build_items` —
`_eligible_items` below is a tracker-state filter over it, not a second
construction path. The backend dispatch is the runner's
`dispatch(item)`. Issue creation is operator-only (`apply(skip_issue_create=True)`)
— see the 2026-05-18 incident.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fr import plan_ops
from fr.apply import apply
from fr.artifacts.layout import held_here, layout_for
from fr.diff import Diff, IssueLabelChange, Mutation, RepoLabelEnsure, diff
from fr.ghclient import GhClient
from fr.item_state import DISPATCH_STAMP, ItemState, state_from_labels
from fr.observe import observe
from fr.parser import Plan, PlanSchemaError, parse
from fr.plan_errors import PlanEditError
from fr.render import render
from fr.spec import SpecMeta
from fr.states import GhState, RenderedIssue, RenderedState
from fr.workflow.model import WorkflowManifest
from fr.workflow.shapes import FR_GOAL_PHASE_DISPATCH

from fr_dispatch.capabilities import missing_capabilities
from fr_dispatch.item_graph import build_items, phase_item_ref
from fr_dispatch.metrics import MetricsPusher, NullMetrics
from fr_dispatch.protocols import Runner
from fr_dispatch.work_item import ArtifactRef, WorkItem

if TYPE_CHECKING:
    from fr.tracker.model import Tracker

__all__ = [
    "ArtifactRef",
    "Runner",
    "TickResult",
    "WorkItem",
    "build_items",
    "discover_plans",
    "tick",
]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TickResult:
    """Counters for one `tick()` invocation, returned to the cron caller.

    - `synced`: items successfully handed to the runner this tick.
    - `errors`: total failures accumulated (apply-side + per-item).
    - `skipped`: deferred items (slot budget) when any were eligible;
      1 when the plan had nothing eligible (idle-plan counting).
    - `failures`: human-readable accumulated failure strings.
    """

    synced: int
    errors: int
    skipped: int
    failures: tuple[str, ...] = ()


def _is_dispatchable(rendered_issue: RenderedIssue) -> bool:
    """True iff a rendered tracker item is queued and not yet stamped.

    The one eligibility rule, shared by discovery and the tick so the two
    can never drift apart. Expressed in `fr.item_state` terms rather than
    label names: the projected `ItemState` must be `queued`, and the
    dispatch stamp must be absent. The stamp is read separately because it
    is bookkeeping, not a state — `state_from_labels` ignores it outright.
    """
    label_names = {label.name for label in rendered_issue.labels}
    return state_from_labels(label_names) == "queued" and DISPATCH_STAMP.name not in label_names


def _plan_projects_ready(plan: Plan, gh: GhClient) -> bool:
    """True iff rendering the plan projects a phase as dispatchable.

    Projection-based (the #251 deadlock fix): a phase whose dependency
    just completed may project ready while its on-Issue label is still
    the stale blocked one — discovery must see the projection, not the
    label.
    """
    observed = observe(plan, gh)
    rendered = render(plan, observed)
    for phase in plan.phases:
        if not phase.phase.tracking_issue:
            continue
        ri = rendered.issue_per_phase.get(phase.phase.number)
        if ri is None:
            continue
        if _is_dispatchable(ri):
            return True
    return False


def _repo_checkout_root(repo: str) -> Path:
    """Resolve `owner/name` to a local checkout path.

    Matches the live bridge's REPOS_DIR convention (`~/repos/<name>`).
    Override the parent with `FR_REPOS_DIR` — used by tests and by any
    deployment where checkouts live somewhere other than `$HOME/repos`.
    """
    name = repo.split("/", 1)[1] if "/" in repo else repo
    base = os.environ.get("FR_REPOS_DIR")
    root = Path(base) if base else Path.home() / "repos"
    return root / name


def discover_plans(
    repo: str,
    gh: GhClient,
    *,
    metrics: MetricsPusher | None = None,
    failures: list[str] | None = None,
    notices: list[str] | None = None,
    runner: str | None = None,
) -> list[Plan]:
    """Walk local repo plans or the fetched quiet branch for plans with a ready phase.

    Under quiet, a ready plan is returned only with a verified dispatch pin for *runner*
    (`fr.placement.dispatch_pin.verified`: `fr-config` enforced, the pin binding this repo,
    feature, plan, runner and unit, its bytes unchanged on origin/fr), carrying the pinned
    bytes; a plan refused for its pin is named in `failures` (metric `unpinned`, or
    `unprotected` for `fr-config`) and the others are still listed. Quiet discovery without
    *runner* refuses: a pin binds one runner.

    Under quiet, a pushed plan whose feature has no claim yet waits for `fr run adopt`:
    it is never dispatched, and it is named in a WARNING log and in `notices`, never
    passed over in silence. A refused read is labelled by its cause (`refusal_cause`):
    the forge policy (`forge_off`), the forge (`gh_error`), the settings (`settings`)
    or the pushed inputs on origin/fr (`stale_artifact`).

    Returns `[]` (no exception) if the checkout is missing or the plans
    directory is absent. The per-plan I9 boundary still holds — one bad
    plan folder can't take down the cron tick — but a `PlanSchemaError`
    is no longer swallowed as a quiet warning (Phase 5, spec §3.C/§3.E.1).

    Under a `fr` version bump, a plan's `_meta.yaml` can fail `parse()`
    because its artifacts are stale (e.g. an `fr_version` ceiling that
    excludes the installed major) — and the old behaviour here was to log
    a WARNING and silently drop the plan, so the tick kept reporting
    healthy while dispatch quietly stopped for it. That is now a LOUD
    refusal: an ERROR log naming the plan, a `stale_artifact` failure
    metric, and (via the `failures` outparam, mirroring `tick`'s own
    `failures: list[str]` accumulator) a message the caller can count as
    an error and fold into its own totals. `metrics` defaults to
    `NullMetrics()` so a caller that doesn't care sees no behavior change;
    `failures` defaults to `None` and is simply not written to.

    This function never migrates or writes a worktree — it only reads.
    The bridge's checkout is hard-reset to `origin/main` every tick
    (#286), so a commit made here would be silently discarded next
    tick: refusing loudly is the only correct response to staleness in
    this context, mirroring `is_interactive()`'s daemon branch
    (`fr.artifacts.trigger`) without calling it — the bridge never goes
    through the CLI's `ensure_artifacts_current` gate at all (it calls
    `fr_dispatch`/`fr.parser` as a library, not `fr <command>` as a
    subprocess), so there is no TTY/CI context to test here: it is
    unconditionally non-interactive by construction, and refuses
    unconditionally rather than re-deriving that fact through the
    predicate.
    """
    m = metrics if metrics is not None else NullMetrics()
    repo_root = _repo_checkout_root(repo)
    if not repo_root.is_dir():
        return []
    from fr.artifacts.paths import QUIET, STEALTH
    from fr.placement.dispatch import (
        QuietPlans,
        read_placement,
        refusal_cause,
        require_dispatch_forge,
    )
    from fr.placement.dispatch_pin import PinError, PinHoldError, verified
    from fr.settings import SettingsError

    out: list[Plan] = []
    try:
        placement = read_placement(repo_root)
        if placement == STEALTH:
            raise SettingsError("runner dispatch is unavailable under placement stealth")
        if placement == QUIET:
            require_dispatch_forge(repo_root)
            if not runner:
                raise PinError("quiet discovery needs the runner its dispatch pins name")
            pushed = QuietPlans(repo_root)
            for plan in pushed.live(gh, None, repo=repo):
                if not _plan_projects_ready(plan, gh):
                    continue
                try:
                    out.append(verified(pushed, gh, plan, runner))
                except PinHoldError:
                    raise  # fr-config itself is not trusted: no plan of this repo is
                except PinError as e:
                    msg = f"{repo}: refusing {plan.meta.plan}: dispatch pin: {e}"
                    logger.error("bridge: %s", msg)
                    m.push_failure_total(reason="unpinned")
                    if failures is not None:
                        failures.append(msg)
            for fid in pushed.waiting:
                notice = f"{repo}: origin/fr: {fid} waits for `fr run adopt`; not dispatched"
                logger.warning("bridge: %s", notice)
                if notices is not None:
                    notices.append(notice)
            return out
    except Exception as e:  # the bridge reports a failed read without ending the daemon
        reason, subject = refusal_cause(e)
        msg = f"{repo}: refusing discovery: {subject}: {e}"
        logger.error("bridge: %s", msg)
        m.push_failure_total(reason=reason)
        if failures is not None:
            failures.append(msg)
        return []
    for plan_dir in held_here(layout_for(repo_root, read_only=True), "plan").values():
        try:
            plan = parse(plan_dir)
        except PlanSchemaError as e:
            msg = f"{plan_dir}: refusing (artifacts stale or unparseable): {e}"
            logger.error("bridge: %s", msg)
            m.push_failure_total(reason="stale_artifact")
            if failures is not None:
                failures.append(msg)
            continue
        try:
            ready = _plan_projects_ready(plan, gh)
        except Exception as e:  # noqa: BLE001 — one bad plan mustn't kill the tick
            logger.warning("bridge: discovery check failed for %s: %s", plan_dir, e)
            continue
        if ready:
            out.append(plan)
    return out


def _eligible_items(
    plan: Plan | SpecMeta | None,
    observed: GhState | None,
    rendered: RenderedState | None,
    failures: list[str],
    *,
    workflow: WorkflowManifest = FR_GOAL_PHASE_DISPATCH,
    repo: str | None = None,
    run_id: str | None = None,
) -> list[WorkItem]:
    """The subset of this plan's item graph that is dispatchable right now.

    A **filter over `build_items`**, never a second construction path —
    `item_graph.build_items` is the one builder, and the granularity is the
    shape's declared `unit`.

    The gate runs against the **rendered** state, not the pre-apply
    observation: a phase an agent claimed between dispatch and this tick
    projects `in_progress` and is correctly skipped. Eligible means the
    projected `ItemState` is `queued` **and** the dispatch stamp is absent
    — the stamp is bookkeeping, not a state (see `fr.item_state`), so the
    two are read separately.

    With no `observed`/`rendered` state there is no tracker projection to
    filter against at all (a shape with no plan — see `tick`), so the graph
    is returned whole.

    A **non-phase** item is passed through: `observed`/`rendered` project
    plan phases and nothing else, so there is no state to read for a run-
    or spec-unit item. Inventing "ineligible" for one would make a shape
    that tracks nothing undispatchable — re-dispatch protection for those
    is the runner's `existing_dispatches`. A phase item with no Issue *is*
    filtered out: its plan is tracked, so a missing Issue means the phase
    has not been queued yet, not that it needs no tracker.

    One malformed phase (bad tracking URL, un-composable id) fails only
    itself: the failure is accumulated and the graph is still returned.
    """
    items = build_items(workflow, plan, repo=repo, run_id=run_id, failures=failures)
    if observed is None or rendered is None:
        return items
    eligible: list[WorkItem] = []
    for item in items:
        if item.unit != "phase":
            # Run/spec items have no tracker projection to filter against.
            eligible.append(item)
            continue
        phase_number = _phase_number(item)
        if phase_number is None:
            # Fail CLOSED (review r5-a3). This used to share the branch
            # above, so a phase item whose number could not be read was
            # waved past the tracker gate — dispatching work the tracker
            # had marked blocked, in-progress or done. "Cannot tell" is
            # not "no gate applies"; it is a reason to skip.
            failures.append(f"{item.id}: cannot determine the phase number — not dispatched")
            continue
        if not item.tracking or phase_number not in observed.phases:
            continue
        ri = rendered.issue_per_phase.get(phase_number)
        if ri is None or not _is_dispatchable(ri):
            continue
        eligible.append(item)
    return eligible


def _pinned_items(plan: Plan, items: list[WorkItem], failures: list[str]) -> list[WorkItem]:
    """The items the plan's verified dispatch pin authorizes: phase items of the phases it
    names, each carrying the plan and phase read from the pinned bytes (`runner_plan`):
    origin/fr's tip decided eligibility and the tracker, and never reaches a runner.
    Anything else fails, named, and is not dispatched."""
    from dataclasses import replace

    from fr.placement.dispatch_pin import UNIT, phase_numbers, runner_plan

    assert plan.pinned is not None
    allowed = phase_numbers(plan.pinned)
    sent = runner_plan(plan)
    phases = {doc.phase.number: doc for doc in sent.phases}
    kept: list[WorkItem] = []
    for item in items:
        number = _phase_number(item)
        if item.unit != UNIT or number not in allowed or number not in phases:
            failures.append(
                f"{item.id}: not authorized by the dispatch pin (unit {item.unit!r}, "
                f"phase {number}); not dispatched"
            )
            continue
        payload = {**item.payload, "plan": sent, "phase": phases[number]}
        kept.append(replace(item, payload=payload))
    return kept


_PHASE_ID_TAIL = re.compile(r"/phase/(\d+)$")


def _phase_number(item: WorkItem) -> int | None:
    """The phase number of a `unit: phase` item, or `None` if unreadable.

    Two sources, because either alone has a hole. The payload is
    authoritative — `_phase_items` puts the parsed `PhaseDoc` there — but
    an item built elsewhere (a `Source` implementation, a test double, a
    future adapter) need not carry one. The **id** always does: §4.D fixes
    the phase form as `<repo>/<spec>/<plan>/phase/<n>`, composed by
    `item_id` before any tracker call, so it is the more stable of the two.

    `None` means the caller must fail closed, never "this isn't a phase".
    """
    if item.unit != "phase":
        return None
    number = getattr(getattr(item.payload.get("phase"), "phase", None), "number", None)
    if isinstance(number, int):
        return number
    m = _PHASE_ID_TAIL.search(item.id)
    return int(m.group(1)) if m else None


def _capability_blocker(runner: Runner, required_capabilities: frozenset[str]) -> str | None:
    """§4.F: the tick-wide capability check, run BEFORE `runner.preflight`.

    Ordered ahead of `runner.preflight` so a capability mismatch is
    reported as a capability problem rather than a config one — the caller
    (`tick`) skips the `preflight` call entirely when this returns
    non-`None`, feeding the result into the SAME blocker-handling code
    `preflight`'s own return value uses (one message, every eligible item
    fails, `synced=0`, `dispatch` never called). This is deliberately the
    one refusal mechanism, not a second one: Phase 10's tracker-state
    refusals are expected to produce a blocker string through this same
    path rather than add a third.

    `required_capabilities` is empty by default (see `tick`'s docstring —
    the Phase 6 seam), so every pre-Phase-6 caller sees no behavior change.
    """
    if not required_capabilities:
        return None
    missing = missing_capabilities(required_capabilities, runner.capabilities)
    if not missing:
        return None
    word = "capability" if len(missing) == 1 else "capabilities"
    return f"runner {runner.name!r} is missing {word}: {', '.join(missing)}"


def _tracker_blocker(
    tracker: Tracker | None,
    tracker_instance: str | None,
    required_tracker_states: frozenset[ItemState],
) -> str | None:
    """§4.G: the tracker-state refusal, chained AFTER `_capability_blocker`
    and BEFORE `runner.preflight` — the same short-circuit `tick` already
    runs for §4.F, not a second one. Phase 5's handoff named this shape
    exactly: "a tracker-state refusal should be a third function with the
    same `str | None` -> blocker-assignment shape, checked in the same
    short-circuit chain."

    `required_tracker_states` is empty by default, mirroring
    `required_capabilities`: no caller that doesn't pass it (every
    pre-Phase-10 caller, including the live bridge) sees any behavior
    change. `tracker=None` is equally silent — a tracker that cannot be
    reached (or was never configured) must not make dispatch impossible;
    it just cannot be checked, so nothing here refuses on its behalf.
    """
    if not required_tracker_states or tracker is None:
        return None
    missing = tuple(sorted(s for s in required_tracker_states if not tracker.supports(s)))
    if not missing:
        return None
    word = "state" if len(missing) == 1 else "states"
    instance = tracker_instance if tracker_instance is not None else "?"
    return (
        f"tracker {tracker.name!r} instance {instance!r} cannot express required "
        f"{word}: {', '.join(missing)}"
    )


def _forge_block(gh: GhClient, repo: str, kind: str) -> tuple[str | None, bool]:
    """`(why, unknown)`: why *repo* takes no tracker write of *kind* (R9; its
    `.fr/settings.yaml` at the default branch, read through *gh*), and whether that is
    because its policy could not be read. `(None, False)` when the write may proceed."""
    from fr.settings import SettingsError
    from fr.settings.remote import client_policy

    try:
        return client_policy(gh, repo).block(kind), False
    except SettingsError as exc:
        return str(exc), True


def _mutation_kind(mutation: Mutation) -> str:
    return "labels" if isinstance(mutation, IssueLabelChange | RepoLabelEnsure) else "issues"


def _quiet_filtered(d: Diff, gh: GhClient, failures: list[str]) -> Diff:
    """*d* without the mutations whose repo takes no write of their kind (R9). A
    mutation refused for an unreadable policy is reported; an off kind is skipped."""
    kept: list[Mutation] = []
    for mutation in d.mutations:
        why, unknown = _forge_block(gh, mutation.repo, _mutation_kind(mutation))
        if why is None:
            kept.append(mutation)
        elif unknown:
            failures.append(f"{mutation.repo}: tracker write refused: {why}")
        else:
            logger.info("%s: tracker write skipped: %s", mutation.repo, why)
    return Diff(tuple(kept), d.suppressed)


def tick(
    plan: Plan | SpecMeta | None,
    gh: GhClient,
    runner: Runner,
    *,
    workflow: WorkflowManifest = FR_GOAL_PHASE_DISPATCH,
    repo: str | None = None,
    run_id: str | None = None,
    required_capabilities: frozenset[str] = frozenset(),
    tracker: Tracker | None = None,
    tracker_instance: str | None = None,
    required_tracker_states: frozenset[ItemState] = frozenset(),
    metrics: MetricsPusher | None = None,
) -> TickResult:
    """One cron iteration for a single unit of work, against one runner.

    Pipeline: [tracker sync] → build a `WorkItem` for every eligible unit
    of work → capability check → `runner.preflight` → `runner.dispatch
    (item)` → [flip the dispatch stamp]. The bracketed stages are the
    tracker's, and they run only for the items that have one.

    `workflow` is the shape whose declared `unit` decides the granularity
    (§4.E); it defaults to the phase-unit shape the bridge has always
    dispatched, so an existing caller sees no change. `plan` is the source
    that shape decomposes — a `Plan` for `unit: phase`, a `SpecMeta` for
    `unit: spec` (§4.E fan-out: one item per repo its plan table names),
    and **`None` is legal** for `unit: run`: a run may have no plan at all
    (the spec's marketing-research example emits only a document), in
    which case `repo` and `run_id` name the run instead. Only a `Plan`
    source is ever observed/rendered/diffed/applied — those stages project
    a *plan* onto a GitHub tracker specifically, and neither `None` nor a
    `SpecMeta` source has a plan's phases to project. A run or spec-unit
    dispatch therefore makes no tracker call at all.

    When `plan` IS a `Plan`: observe → render → diff → apply (GH-side
    only, `skip_issue_create=True`) runs first, and eligibility is read
    off the **rendered** state via `fr.item_state` (projected `queued`,
    stamp absent), not off raw label strings and not off the pre-apply
    observation.

    `required_capabilities` (§4.F) is the whole tick's declared need —
    empty by default. Non-empty, it is checked against `runner.capabilities`
    BEFORE `runner.preflight` is even called; a shortfall fails every
    eligible item with one message and returns without touching `preflight`
    or `dispatch`. It stays a parameter rather than being read off
    `workflow.requires` so that passing a shape cannot silently start
    refusing work for a caller that never asked for the check.

    `tracker`/`tracker_instance`/`required_tracker_states` (§4.G) is the
    same negotiation, one step later in the SAME short-circuit: a
    tracker-state shortfall is checked after the capability check and
    still before `runner.preflight`, so a capability mismatch is always
    reported first when both are wrong. `required_tracker_states` is empty
    by default and `tracker` is `None` by default, so no pre-Phase-10
    caller — including the live bridge — sees any behavior change.

    All failure paths accumulate; a raising `runner.dispatch` leaves the
    dispatch stamp unwritten so the next tick retries. `skipped` counts
    slot-deferred items (or 1 when nothing was eligible — idle-plan
    counting, legacy behavior preserved).
    """
    m = metrics or NullMetrics()

    try:
        runner.refresh()
    except Exception as e:  # noqa: BLE001 — cache refresh must not kill the tick
        logger.warning("runner refresh failed: %s", e)

    failures: list[str] = []
    observed: GhState | None = None
    rendered: RenderedState | None = None
    if isinstance(plan, Plan):
        from fr.placement.dispatch import for_tick, refusal_cause

        try:
            plan = for_tick(plan, gh, getattr(runner, "name", None))
        except Exception as e:  # fail before any tracker write, even on a merge-read failure
            reason, subject = refusal_cause(e)
            m.push_failure_total(reason=reason)
            m.push_heartbeat()
            return TickResult(0, 1, 0, (f"{subject}: {plan.meta.plan}: {e}",))
        observed = observe(plan, gh)
        rendered = render(plan, observed)
        d = diff(rendered, observed, plan=plan)
        # Issue creation is operator-only (via `apply --yes`). The tick must
        # NEVER auto-create Issues — see the 2026-05-18 incident
        # (sfv#196-#214 and sfv#216-#234).
        d = _quiet_filtered(d, gh, failures)
        apply_result = apply(d, gh, plan=plan, skip_issue_create=True)
        failures.extend(f.error for f in apply_result.failures)
        for phase_n, url in apply_result.created_issues.items():
            try:
                plan_ops.set_tracking_issue(plan.dir, phase_n, url)
            except (PlanEditError, OSError, PlanSchemaError) as e:
                failures.append(f"{phase_item_ref(plan, phase_n, url)}: writeback failed: {e}")

    items = _eligible_items(
        plan, observed, rendered, failures, workflow=workflow, repo=repo, run_id=run_id
    )
    if isinstance(plan, Plan) and plan.pinned is not None:
        items = _pinned_items(plan, items, failures)

    synced = 0
    deferred = 0
    if items:
        # Each link of the refusal chain is wrapped, not just the last one
        # (review r5-a4). `preflight` was already guarded; the two blockers
        # were not, so a v1-shaped third-party runner with no
        # `capabilities` attribute raised `AttributeError` straight out of
        # `tick` and took the whole cron iteration with it — the one thing
        # this loop promises never to do. The messages stay distinct so the
        # failure still says WHICH check broke.
        try:
            blocker = _capability_blocker(runner, required_capabilities)
        except Exception as e:  # noqa: BLE001
            blocker = f"runner capability check raised: {e}"
        if blocker is None:
            try:
                blocker = _tracker_blocker(tracker, tracker_instance, required_tracker_states)
            except Exception as e:  # noqa: BLE001
                blocker = f"tracker state check raised: {e}"
        if blocker is None:
            try:
                blocker = runner.preflight(items)
            except Exception as e:  # noqa: BLE001
                blocker = f"runner preflight raised: {e}"
        if blocker:
            for item in items:
                failures.append(f"{item.id}: {blocker}")
                m.push_failure_total(reason="preflight")
            m.push_heartbeat()
            return TickResult(
                synced=0,
                errors=len(failures),
                skipped=len(items),
                failures=tuple(failures),
            )

        # Slot gate: snapshot capacity once per tick, decrement as we go.
        try:
            budget = max(0, runner.slot_budget())
        except Exception as e:  # noqa: BLE001 — never let slot-counting break a tick
            failures.append(f"slot check failed: {e}")
            budget = 0

        # Dedup snapshot: one backend call covers every item in this plan.
        # Keyed on `WorkItem.id` — identity lives on the item now, so there
        # is no `dedup_key` round trip through the adapter. The items are
        # passed explicitly: an adapter that inverts board state into ids
        # needs them, and reading them out of a `preflight`-set attribute
        # instead would make the call ORDER load-bearing and silent.
        #
        # A FAILED lookup is not an empty one (super-fr#1499): reading it as
        # "nothing dispatched yet" re-submitted every item the backend already
        # held. Fail each item for this tick instead and submit nothing; the
        # next tick retries the lookup.
        try:
            existing = runner.existing_dispatches(items)
        except Exception as e:  # noqa: BLE001
            for item in items:
                failures.append(f"{item.id}: dedup fetch failed: {e}")
                m.push_failure_total(reason="dedup")
            m.push_heartbeat()
            return TickResult(
                synced=0,
                errors=len(failures),
                skipped=len(items),
                failures=tuple(failures),
            )

        for item in items:
            try:
                routable = runner.can_dispatch(item)
            except Exception as e:  # noqa: BLE001
                failures.append(f"{item.id}: routing gate (can_dispatch) failed: {e}")
                m.push_failure_total(reason="repo_gate")
                continue
            if not routable:
                # Name the reason tick can KNOW (super-fr#644): a unit the
                # runner never declared is a unit mismatch, not a repo problem.
                # Any other refusal is the runner's own judgement — the repo is
                # the usual cause, a payload the runner can't serve another —
                # so it is reported as a refusal, not as a verdict on the repo.
                # The `unknown_repo` metric reason is kept for dashboards.
                units = getattr(runner, "units", None)
                if units is not None and item.unit not in units:
                    failures.append(
                        f"{item.id}: runner {runner.name!r} does not take {item.unit!r} "
                        f"items (it takes: {', '.join(sorted(units))})"
                    )
                    m.push_failure_total(reason="unit_mismatch")
                else:
                    failures.append(
                        f"{item.id}: runner {runner.name!r} refused the item "
                        f"(unit {item.unit!r}, repo {item.repo!r})"
                    )
                    m.push_failure_total(reason="unknown_repo")
                continue

            already_dispatched = item.id in existing

            if not already_dispatched and budget <= 0:
                # No slot left — defer this item to the next tick.
                deferred += 1
                continue

            # Split backend-side and tracker-side error paths so the
            # `reason` label on the failure metric points at the broken
            # system. A dedup hit skips the backend call entirely; the
            # stamp still runs so the next tick won't retry.
            if not already_dispatched:
                try:
                    runner.dispatch(item)
                    budget -= 1
                except Exception as e:  # noqa: BLE001 — one bad backend call mustn't kill the tick
                    failures.append(f"{item.id}: {e}")
                    m.push_failure_total(reason="backend_error")
                    continue

            if item.tracking is None:
                # No tracker artifact to stamp. The dispatch stamp is
                # bookkeeping that lives on the tracker item because there
                # is nowhere better — an item that has none is not "unsynced",
                # it simply has nothing to write to, and re-dispatch
                # protection for it is `runner.existing_dispatches`.
                synced += 1
                m.push_sync_total()
                continue

            why, unknown = _forge_block(gh, item.repo, "labels")
            if why is not None:
                # R9: no label write of an off kind. Under `forge.labels: off` there is
                # nothing to stamp (as with no tracker artifact, the dedup snapshot is
                # the re-dispatch protection); a policy that cannot be read refuses it.
                if unknown:
                    failures.append(f"{item.id}: gh stamp refused: {why}")
                    m.push_failure_total(reason="gh_error")
                else:
                    synced += 1
                    m.push_sync_total()
                continue

            try:
                # `payload` is deliberately opaque (`Mapping[str, object]`)
                # — the phase-unit builder puts the already-parsed number
                # there, so this is a narrowing, not a re-parse.
                issue_number = int(item.payload["issue_number"])  # type: ignore[call-overload]
                gh.ensure_labels(item.repo, [DISPATCH_STAMP])
                gh.edit_issue_labels(
                    item.repo,
                    issue_number,
                    add=frozenset({DISPATCH_STAMP.name}),
                    remove=frozenset(),
                )
                synced += 1
                m.push_sync_total()
            except Exception as e:  # noqa: BLE001 — GH outage mustn't kill the tick
                failures.append(f"{item.id}: gh stamp failed: {e}")
                m.push_failure_total(reason="gh_error")

    skipped = deferred if items else 1
    m.push_heartbeat()
    return TickResult(
        synced=synced,
        errors=len(failures),
        skipped=skipped,
        failures=tuple(failures),
    )
