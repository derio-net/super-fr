"""A run's Definition of Done, derived (spec 2026-11-27-ops-gate-truth R17-R20).

Nothing here is authored and nothing is stored: the Definition of Done is what the run's
spec, plan and journals already declare, read the way the gates read them. Each post-merge
gate instance in the run's effective gates contributes its `gate_items`, in the one
instance order (spec 2026-11-29-tester-gate-walker R3, R5), after an `ops-pre` group of the
pre-merge ops no other group lists (spec 2026-12-09-gates-and-queue R29a) and the rows they name
(spec 2026-12-batch-premerge-ops-coverage R14); the plan contributes its
`[manual]` phases; the run's spec and plan journals contribute their open `owed` entries,
less those another group already reports (a Test Plan step's outcome, a manual phase that
`fr archive` wrote back). No probe runs: it states what was recorded.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping, Set
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fr.gates import ordered_instances

if TYPE_CHECKING:
    from fr.acceptance.model import Walk
    from fr.run.model import RunState

MANUAL_GROUP = "manual phases"
OWED_GROUP = "owed"
UNREADABLE = "cannot be read"
_MANUAL_OWED = re.compile(r"^manual-phase-(\d+)$")


class DodError(Exception):
    """The run's spec, plan, ops, matrix or journals cannot be read."""


@dataclass(frozen=True)
class DodItem:
    what: str
    discharged: bool
    why: str

    @property
    def line(self) -> str:
        return f"{self.what}: {self.why}"


@dataclass(frozen=True)
class DodGroup:
    name: str
    items: tuple[DodItem, ...]

    @property
    def discharged(self) -> bool:
        return all(i.discharged for i in self.items)


@dataclass(frozen=True)
class DefinitionOfDone:
    groups: tuple[DodGroup, ...]

    @property
    def discharged(self) -> bool:
        return all(g.discharged for g in self.groups)

    def owed(self) -> list[str]:
        """`<group>: <what>: <why>` for every item still owed, in group order."""
        return [f"{g.name}: {i.line}" for g in self.groups for i in g.items if not i.discharged]

    def as_json(self) -> dict[str, object]:
        return {
            "discharged": self.discharged,
            "groups": [
                {
                    "name": g.name,
                    "discharged": g.discharged,
                    "items": [
                        {"what": i.what, "discharged": i.discharged, "why": i.why} for i in g.items
                    ],
                }
                for g in self.groups
            ],
        }


def definition_of_done(
    repo_root: Path,
    run: RunState,
    *,
    exclude_walks: Mapping[str, Collection[Walk]] | None = None,
    exclude_outcomes: Set[str] | None = None,
    exclude_entries: Mapping[str, Set[str]] | None = None,
    exclude_manual_ticks: Set[int] = frozenset(),
    exclude_op_entries: Callable[[str], Set[str]] | None = None,
    landing: str | None = None,
) -> DefinitionOfDone:
    """The Definition of Done of *run* as *repo_root* records it (R17). *landing*: the head
    the run's PR merged at, which a planless run's post-merge tester outcomes must name, as
    `fr gate pass` reads them; None when the PR is not merged or its merged head is not known,
    and then none of them is discharged (spec 2026-12-batch-workflow-solo R13). The
    exclusions are the DevOps stage's (R12, R20: what the pinned PR head carries discharges
    nothing):
    *exclude_walks*, *exclude_outcomes* and *exclude_op_entries* pass to `gate_items`; a
    resolution record whose id is in *exclude_entries[scope]* does not close an owed entry
    of that journal; a `[manual]` phase in *exclude_manual_ticks* reads unticked. Raises
    `DodError` when an input cannot be read, a recorded plan that cannot be found
    included (R20)."""
    from fr.acceptance.model import AcceptanceError
    from fr.journal.model import JournalParseError
    from fr.ops.load import OpsLoadError
    from fr.parser import PlanSchemaError
    from fr.settings import SettingsError
    from fr.spec import TestPlanHeadingError
    from fr.verification.spec_section import SectionError

    try:
        return _derive(
            repo_root,
            run,
            exclude_walks,
            exclude_outcomes,
            exclude_entries or {},
            exclude_manual_ticks,
            exclude_op_entries,
            landing,
        )
    except (
        AcceptanceError,
        JournalParseError,
        OpsLoadError,
        PlanSchemaError,
        SectionError,
        SettingsError,
        TestPlanHeadingError,
        OSError,
        ValueError,
    ) as exc:
        raise DodError(str(exc)) from exc


def _derive(
    repo_root: Path,
    run: RunState,
    exclude_walks: Mapping[str, Collection[Walk]] | None,
    exclude_outcomes: Set[str] | None,
    exclude_entries: Mapping[str, Set[str]],
    exclude_manual_ticks: Set[int],
    exclude_op_entries: Callable[[str], Set[str]] | None,
    landing: str | None,
) -> DefinitionOfDone:
    from fr.gates import PRE_MERGE_GATE
    from fr.ops.holds import gate_items, pre_merge_op_items, pre_merge_row_items
    from fr.tester.post import UNLANDED
    from fr.verification.exit import run_exit, run_plan_dir

    groups: list[DodGroup] = []
    steps: set[int] = set()
    exit_ = run_exit(repo_root, run)
    for gate in ordered_instances(exit_.gates, exit_.envs):
        items = gate_items(
            repo_root,
            run,
            gate,
            exclude_walks=exclude_walks,
            exclude_outcomes=exclude_outcomes,
            exclude_op_entries=exclude_op_entries,
            landing=landing or UNLANDED,
        )
        steps |= {i.step for i in items if i.step is not None}
        dod_items = tuple(DodItem(i.what, i.discharged, i.why) for i in items)
        groups.append(DodGroup(f"gate:{gate}", dod_items))
    if PRE_MERGE_GATE in exit_.gates:  # gates-and-queue R29a: its ops, once in the whole
        listed = {i.what for g in groups for i in g.items}
        pre = [
            *pre_merge_op_items(repo_root, run, exclude_op_entries=exclude_op_entries),
            # spec 2026-12-batch-premerge-ops-coverage R14: the rows its ops name
            *pre_merge_row_items(
                repo_root, run, exclude_walks=exclude_walks, exclude_op_entries=exclude_op_entries
            ),  # fmt: skip
        ]
        pre_items = tuple(DodItem(i.what, i.discharged, i.why) for i in pre if i.what not in listed)
        groups.insert(0, DodGroup(f"gate:{PRE_MERGE_GATE}", pre_items))
    plan_dir = run_plan_dir(repo_root, run)
    recorded = _recorded_plan(run)
    if recorded is not None and plan_dir is None:
        raise DodError(f"the run recorded the plan {recorded}, which is neither live nor archived")
    manual = _manual_phases(plan_dir, exclude_manual_ticks) if plan_dir is not None else []
    groups.append(DodGroup(MANUAL_GROUP, tuple(item for _, item in manual)))
    phases = {n for n, _ in manual}
    owed = _owed(repo_root, run, plan_dir, steps, phases, exclude_entries)
    groups.append(DodGroup(OWED_GROUP, tuple(owed)))
    return DefinitionOfDone(tuple(groups))


def _recorded_plan(run: RunState) -> str | None:
    return next(
        (r.emitted["plan"] for r in run.steps.values() if r.emitted and r.emitted.get("plan")),
        None,
    )


def _manual_phases(plan_dir: Path, head_ticked: Set[int]) -> list[tuple[int, DodItem]]:
    from fr.parser import parse
    from fr.render import plan_locally_complete

    plan = parse(plan_dir, enforce_fr_version=False)
    out: list[tuple[int, DodItem]] = []
    for p in plan.phases:
        if p.phase.tag != "manual":
            continue
        done = plan_locally_complete(p)
        if done and p.phase.number in head_ticked:
            done, why = False, f"ticked only on the PR head, which proves nothing — {p.phase.title}"
        else:
            why = ("ticked" if done else "not ticked") + f" — {p.phase.title}"
        out.append((p.phase.number, DodItem(f"phase {p.phase.number} [manual]", done, why)))
    return out


def _owed(
    repo_root: Path,
    run: RunState,
    plan_dir: Path | None,
    steps: Set[int],
    phases: Set[int],
    exclude_entries: Mapping[str, Set[str]],
) -> list[DodItem]:
    """Each open `owed` entry of the run's spec and plan journals, less those a gate group
    reports (its Test Plan step) or the manual group does (its phase); a resolution record
    in *exclude_entries* closes nothing."""
    from fr.journal.model import STEP_OUTCOME_RE, JournalScope, open_owed_ids, parse_journal
    from fr.ops.holds import run_journals
    from fr.requirements import run_spec, run_spec_file

    spec = run_spec_file(repo_root, run)
    if spec is None and (recorded := run_spec(run)) is not None:
        raise DodError(f"the run recorded the spec {recorded}, which is neither live nor archived")
    journals: list[tuple[JournalScope, Path, Set[int]]] = []
    if spec is not None:
        journals.append(("spec", spec, steps))
    if plan_dir is not None:
        journals.append(("plan", plan_dir, phases))
    out: list[DodItem] = []
    for scope, beside, reported in journals:
        skip = exclude_entries.get(scope, frozenset())
        entries = [
            e
            for path in run_journals(repo_root, scope, beside)
            for e in parse_journal(path.read_text())
            if e.resolves is None or e.id not in skip
        ]
        titles = {e.id: e.title for e in entries if e.resolves is None}
        pattern = STEP_OUTCOME_RE if scope == "spec" else _MANUAL_OWED
        for eid in open_owed_ids(entries):
            m = pattern.match(eid)
            if m and int(m.group(1)) in reported:
                continue
            out.append(DodItem(f"owed {eid} ({scope} journal)", False, titles.get(eid, eid)))
    return out


def dod_lines(dod: DefinitionOfDone) -> list[str]:
    """The text form every surface prints (`fr run dod`, the pickup briefs, the DevOps
    stage): a heading saying whether it is discharged, then each group and its items."""
    owed = len(dod.owed())
    state = "discharged" if dod.discharged else f"{owed} item{'s' * (owed != 1)} owed"
    lines = [f"## Definition of Done — {state}", ""]
    for g in dod.groups:
        lines.append(g.name)
        if not g.items:
            lines.append("  (none)")
        for i in g.items:
            lines.append(f"  [{'done' if i.discharged else 'owed'}] {i.line}")
    return lines


def dod_section(repo_root: Path, run: RunState) -> tuple[list[str], DefinitionOfDone | None]:
    """`dod_lines` for *run*, and the DoD itself; `(the unreadable heading, None)` when it
    cannot be derived (R19)."""
    try:
        dod = definition_of_done(repo_root, run)
    except DodError as exc:
        return [f"## Definition of Done — {UNREADABLE}: {exc}"], None
    return dod_lines(dod), dod
