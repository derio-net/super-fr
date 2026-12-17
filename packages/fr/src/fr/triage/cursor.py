"""Where a batch's run stands at its PR's head (spec 2026-10-14-exit-gates R17, R18, §D).

The board's Developer and Reviewer lanes are decided from the run cursor at the batch
PR's head (`docs/fr/runs/<run-id>.yaml`), never from session status.
`cursor_position` reads a parsed cursor document, pure and version-tolerant: a raw
mapping, because a cursor at a PR head may be written by an older or newer `fr` than
this one, and the three facts it needs (a `blocked` step, a done `deliver`, a `manual`
unit) are spelled the same in every run version that has them. `read_cursor` reaches
the document through the git seam's `Checkout` alone: this module starts no process.

Fail-closed (spec 2026-11-24-batch-merge-readiness R1): a PR's head may carry more than one
cursor naming its branch, and its run is delivered only when EVERY one records `deliver`
done; the fold (`fold_positions`) lives here alone. `read_cursor` also says whether it read
at all, so "no cursor names the branch" is never mistaken for "the head could not be read",
and a run file it cannot use is "could not be read" too, with its cause, never skipped.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

from fr.artifacts import paths
from fr.artifacts.clean_names import RUN_SEPARATOR, split_id
from fr.artifacts.emitted import emitted_in
from fr.artifacts.layout import repo_rel
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.view import ArtifactView
from fr.settings import SettingsError
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.model import CursorAnswer, CursorPosition, PullRequest
from fr.triage.runview import view_of

RUNS_DIR = KIND_DIRS["run"]
DELIVER = "deliver"


class UnreadableCursorError(ValueError):
    """A run file that is no usable cursor (R1 fail closed): its text says why."""


def _step(steps: Mapping[str, Any], step_id: str) -> Mapping[str, Any]:
    record = steps.get(step_id)
    return record if isinstance(record, Mapping) else {}


def _usable(doc: Mapping[str, Any]) -> tuple[str, str, Mapping[str, Any]]:
    """*doc*'s run, cursor step and steps, or `UnreadableCursorError`: the shape
    `fr.isolation.preserve.branch_runs` reads (steps a mapping of mappings)."""
    run, cursor, steps = doc.get("run"), doc.get("cursor"), doc.get("steps")
    if not isinstance(run, str) or not run:
        raise UnreadableCursorError("names no run")
    if not isinstance(cursor, str) or not cursor:
        raise UnreadableCursorError("names no cursor step")
    if not isinstance(steps, Mapping):
        raise UnreadableCursorError("steps is not a mapping")
    bad = next((str(k) for k, v in steps.items() if not isinstance(v, Mapping)), None)
    if bad is not None:
        raise UnreadableCursorError(f"step {bad} is not a mapping")
    return run, cursor, steps


def cursor_position(doc: object, branch: str) -> CursorPosition | None:
    """The position of the run cursor *doc* when it names *branch*; None when it names
    another branch. A document that is no run (not a mapping, no `branch`) or that names
    *branch* with no usable run, cursor or steps raises `UnreadableCursorError`: unknown, never
    "no cursor" (R1). First match: `deliver` done, the cursor step `blocked` on its gate, a
    `manual` unit of the cursor step that is all that is left of it (every other unit done),
    else `none`."""
    if not isinstance(doc, Mapping):
        raise UnreadableCursorError("is not a mapping")
    if "branch" not in doc:
        raise UnreadableCursorError("names no branch")
    if doc.get("branch") != branch:
        return None
    run, cursor, steps = _usable(doc)
    if _step(steps, DELIVER).get("state") == "done":
        return CursorPosition(run=run, step=DELIVER, kind="deliver-done")
    record = _step(steps, cursor)
    if record.get("state") == "blocked":
        return CursorPosition(run=run, step=cursor, kind="gate")
    units = record.get("units")
    states = {
        str(key): unit.get("state")
        for key, unit in (units.items() if isinstance(units, Mapping) else ())
        if isinstance(unit, Mapping) and unit.get("state") is not None
    }
    manual = sorted(k for k, v in states.items() if v == "manual")
    if manual and all(v in ("done", "manual") for v in states.values()):
        return CursorPosition(run=run, step=cursor, kind="manual", unit=manual[0])
    return CursorPosition(run=run, step=cursor, kind="none")


def fold_positions(found: Sequence[CursorPosition]) -> CursorPosition | None:
    """One position for every cursor naming a branch (batch-merge-readiness R1): `deliver`
    done only when every one is, otherwise the first that is not; None for none."""
    return next((p for p in found if p.kind != "deliver-done"), found[0] if found else None)


def read_cursor(
    checkout: Checkout, pr: PullRequest, view: ArtifactView | None = None
) -> CursorAnswer:
    """The folded cursor position of *pr*'s run, read through the artifact view of
    *checkout* (spec 2026-12-03-metadata-off-product-branch R4), and whether it was read:
    every run cursor of the PR's branch naming it, folded by `fold_positions`. Under `repo`
    they are read at the PR's head commit; under quiet and stealth on the placement's own
    ref, by the head branch. `(None, "read")` when none names the branch. Fail closed (R1):
    the head not reached, a failed git read, and any run file that is not YAML or not a
    usable cursor (`cursor_position`) make the whole read `unread`, with the cause in `detail`
    (l-errors-r2), so a corrupt file beside a delivered cursor never delivers."""
    at = pr.head_oid[:12]
    found: list[CursorPosition] = []
    plans: list[tuple[str, list[str]]] = []  # (run, every plan it emitted), per position
    try:
        why = checkout.reach_failure(pr.head_oid, pr.head_ref)
        if why:
            return CursorAnswer(None, "unread", f"head {at} not reached: {why}")
        view = view_of(checkout, view)
        # one commit for the cursor and its plan (R29b): the placement's tip, resolved once
        commit = pr.head_oid if view.placement == paths.REPO else view.tip()
        runs = view.files("run", branch=pr.head_ref, commit=commit)
        for name, text in sorted(runs.items()):
            if not name.endswith(".yaml"):
                continue
            path = repo_rel("run", name.removesuffix(".yaml"))
            try:
                doc = yaml.safe_load(text)
                position = cursor_position(doc, pr.head_ref)
            except yaml.YAMLError as exc:
                return CursorAnswer(None, "unread", f"{path} at {at} is not YAML: {exc}")
            except UnreadableCursorError as exc:
                return CursorAnswer(None, "unread", f"{path} at {at} {exc}")
            if position is not None:
                found.append(position)
                plans.append((position.run, emitted_in(doc, "plan")))
    except (TriageError, SettingsError) as exc:
        return CursorAnswer(None, "unread", f"reading {RUNS_DIR} at {at} failed: {exc}")
    folded = fold_positions(found)
    if folded is not None:  # gates-and-queue R29b (p1-r4): what an old `gate:devops` means
        pre_ops, unread = plan_pre_ops_read(view, pr.head_ref, commit, plans)
        folded = folded.model_copy(update={"pre_ops": pre_ops, "pre_ops_unread": unread})
    return CursorAnswer(folded, "read")


_PLAN_FOLDER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_PLAN_FILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")  # `_meta.yaml`, `01.yaml`, `ops.yaml`


def _own_plan(run: str, plan: str) -> str | None:
    """The plan folder *plan* names when it is one *run* may own, else None: a plain folder
    name of the plan kind (no `.`, `..`, hidden or nested name) and, for a run of the clean
    layout, a plan of the run's own feature (`<feature id>--<name>`)."""
    slug = plan.rstrip("/").rpartition("/")[2] if plan.rstrip("/") else ""
    if not _PLAN_FOLDER.fullmatch(slug) or slug in {".", ".."} or plan != repo_rel("plan", slug):
        return None
    fid = run.partition(RUN_SEPARATOR)[0]
    if split_id(fid) is not None and not slug.startswith(f"{fid}{RUN_SEPARATOR}"):
        return None
    return slug


def plan_pre_ops(
    view: ArtifactView,
    branch: str,
    commit: str | None,
    runs: Sequence[tuple[str, Sequence[str]]],
) -> bool:
    """Whether the plans of *runs* hold an op of `phase: pre-merge`: `plan_pre_ops_read`'s
    verdict alone."""
    return plan_pre_ops_read(view, branch, commit, runs)[0]


def plan_pre_ops_read(
    view: ArtifactView,
    branch: str,
    commit: str | None,
    runs: Sequence[tuple[str, Sequence[str]]],
) -> tuple[bool, str | None]:
    """Whether the plans of *runs* (each cursor naming *branch*: its run and every plan its
    steps emitted) hold an op of `phase: pre-merge` (spec 2026-12-09-gates-and-queue R29a,
    R29b), read through *view* at *commit*, the commit the cursor was read at, and why it
    could not tell (lens l-errors-r7; None when it read every plan). Fail closed: False only
    when every run emitted a plan, every plan is the run's own (`_own_plan`), and each was
    read whole with no pre-merge op. A run with no plan, a plan of another feature or of no
    plan folder, one the view does not hold or cannot read, ops that cannot be read, and any
    error at all while reading them are True with the cause: nothing here raises into a
    reader."""
    if not runs:
        return True, "no run names the branch"
    for run, plans in runs:
        if not plans:
            return True, f"run {run} emitted no plan"
        for plan in plans:
            slug = _own_plan(run, plan)
            if slug is None:
                return True, f"{plan} is not the run's own plan"
            held, why = _has_pre_op(view, branch, commit, slug)
            if held:
                return True, why
    return False, None


def _has_pre_op(
    view: ArtifactView, branch: str, commit: str | None, slug: str
) -> tuple[bool, str | None]:
    """Whether the plan folder *slug* has a pre-merge op, and the doubt when it could not
    tell; True on any doubt or error."""
    from fr.gates import PRE_MERGE_GATE
    from fr.ops import load

    try:
        files = view.files("plan", branch=branch, commit=commit, below=slug)
        mine = {n.partition("/")[2]: t for n, t in files.items()}
        if not mine:
            return True, f"plan {slug} is not there"
        if odd := sorted(n for n in mine if not _PLAN_FILE.fullmatch(n)):
            return True, f"plan {slug} holds {odd[0]}, which no plan folder has"
        with tempfile.TemporaryDirectory() as tmp:
            plan_dir = Path(tmp) / slug
            plan_dir.mkdir()
            for name, text in mine.items():
                (plan_dir / name).write_text(text, encoding="utf-8")
            gates, unknown = load.plan_op_promotion(Path(tmp), plan_dir)
    except Exception as exc:  # noqa: BLE001 - fail closed: an unread plan holds the merge
        return (
            True,
            f"plan {slug} could not be read: {' '.join(str(exc).split()) or type(exc).__name__}",
        )
    if unknown:
        return True, f"the ops of plan {slug} could not be read"
    return PRE_MERGE_GATE in gates, None


def answer_at(pr: PullRequest, open_clone: Callable[[], Checkout] | None) -> CursorAnswer:
    """The driver's read of *pr*'s head cursor (batch-merge-readiness R1): `no-clone` when
    *open_clone* is None, else `read_cursor` through it, a clone that cannot be opened or
    read being `unread` with its cause (l-errors-r2)."""
    if open_clone is None:
        return CursorAnswer(None, "no-clone", f"no clone of {pr.repo}")
    try:
        return read_cursor(open_clone(), pr)
    except TriageError as exc:
        return CursorAnswer(None, "unread", f"the clone of {pr.repo} could not be read: {exc}")
