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
from fr.artifacts.layout import file_rel, repo_rel
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.view import ArtifactView, ViewUnreachable
from fr.git import GitUnavailableError
from fr.settings import SettingsError
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.model import (
    NO_PLAN_EMITTED,
    PLANLESS_CHANGED,
    PLANLESS_MOVED,
    PLANLESS_UNREAD,
    CursorAnswer,
    CursorPosition,
    PlanlessDebug,
    PullRequest,
)
from fr.triage.runview import view_of
from fr.yamlio import StrictLoader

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
        return CursorPosition(
            run=run, step=DELIVER, kind="deliver-done", queue_evidence=_relies_on_queue(steps)
        )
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


def _relies_on_queue(steps: Mapping[str, Any]) -> bool:
    """Whether `deliver`'s `tests` evidence relies on the merge queue (spec
    2026-12-batch-queue-delivery-evidence R7), or may: `;landing=queue`, also inside a reuse,
    or a witness this fr cannot read, as a newer one may have written. A step with none (its
    shape asks for no tests) relies on nothing."""
    from fr.run.witness import parse_witness

    units = _step(steps, DELIVER).get("units")
    for unit in units.values() if isinstance(units, Mapping) else ():
        evidence = unit.get("evidence") if isinstance(unit, Mapping) else None
        tests = evidence.get("tests") if isinstance(evidence, Mapping) else None
        if tests is None:
            continue
        parsed = parse_witness(tests) if isinstance(tests, str) else None
        if parsed is None or parsed.queue:
            return True
    return False


def fold_positions(found: Sequence[CursorPosition]) -> CursorPosition | None:
    """One position for every cursor naming a branch (batch-merge-readiness R1): `deliver`
    done only when every one is, otherwise the first that is not; None for none. It relies
    on the merge queue when any of them does (queue-delivery-evidence R7)."""
    first = next((p for p in found if p.kind != "deliver-done"), found[0] if found else None)
    relies = any(p.queue_evidence for p in found)
    return (
        first
        if first is None or first.queue_evidence == relies
        else (first.model_copy(update={"queue_evidence": relies}))
    )


def read_cursor(
    checkout: Checkout,
    pr: PullRequest,
    view: ArtifactView | None = None,
    *,
    cutover: str | Callable[[], str | None] | None = None,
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
    proof = None
    covers: bool | None = True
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
                doc = yaml.load(text, Loader=StrictLoader)
                position = cursor_position(doc, pr.head_ref)
            except yaml.YAMLError as exc:
                return CursorAnswer(None, "unread", f"{path} at {at} is not YAML: {exc}")
            except UnreadableCursorError as exc:
                return CursorAnswer(None, "unread", f"{path} at {at} {exc}")
            if position is not None:
                found.append(position)
                emitted = emitted_in(doc, "plan")
                plans.append((position.run, emitted))
                if len(runs) == 1 and not emitted and position.kind == "deliver-done":
                    # Each head must follow the one before it: an equal code tree does not
                    # say so once a merge lies between them (gh#2174, review d-r14).
                    if proven := _proven_heads(doc):
                        heads = [*(head for head, _tree in proven[1:]), pr.head_oid]
                        judged = [
                            _covers(checkout, a, tree, b)
                            for (a, tree), b in zip(proven, heads, strict=True)
                        ]
                        covers = False if False in judged else None if None in judged else True
                    if covers:
                        proof = _planless_debug(view, commit, pr, name, doc)
                    if proof and doc.get("workflow") == "fr-debugging@1":
                        pin = cutover() if callable(cutover) else cutover
                        if not pin or (pin != commit and _at_cutover(view, pin, pr) != proof):
                            proof = None
    except (TriageError, SettingsError, GitUnavailableError) as exc:
        return CursorAnswer(None, "unread", f"reading {RUNS_DIR} at {at} failed: {exc}")
    folded = fold_positions(found)
    if folded is not None:  # gates-and-queue R29b (p1-r4): what an old `gate:devops` means
        pre_ops, unread = plan_pre_ops_read(view, pr.head_ref, commit, plans)
        if not covers and unread == NO_PLAN_EMITTED:
            unread = PLANLESS_UNREAD if covers is None else PLANLESS_MOVED
        folded = folded.model_copy(
            update={"pre_ops": pre_ops, "pre_ops_unread": unread, "planless_debug": proof}
        )
    return CursorAnswer(folded, "read")


def _at_cutover(view: ArtifactView, pin: str, pr: PullRequest) -> PlanlessDebug | None:
    try:
        runs = view.files("run", branch=pr.head_ref, commit=pin)
        if len(runs) != 1:
            return None
        name, text = next(iter(runs.items()))
        doc = yaml.load(text, Loader=StrictLoader)
        if (
            not isinstance(doc, Mapping)
            or doc.get("branch") != pr.head_ref
            or doc.get("workflow") != "fr-debugging@1"
        ):
            return None
        return _planless_debug(view, pin, pr, name, doc)
    except OSError as exc:
        raise ViewUnreachable(f"the run at the cutover could not be read: {exc}") from exc
    except ValueError, yaml.YAMLError:
        return None


def _proven_heads(doc: Mapping[str, Any]) -> list[tuple[str, str | None]]:
    """The product heads a schema-2 debug run was reviewed (its checked commit, spec
    2026-12-batch-review-convergence R1, with its code tree) and delivered at, in that order;
    none for any other run."""
    from fr.run.followup import is_debug
    from fr.run.model import RunState
    from fr.run.units import attempts

    try:
        state = RunState.model_validate(doc)
    except ValueError:
        return []
    if not is_debug(state):
        return []
    last = [attempts(state.steps[s], f"step/{s}")[-1:] for s in ("review", DELIVER)
            if s in state.steps]  # fmt: skip
    return [
        (a.ticket.checked_head, a.ticket.checked_tree if a.ticket.station == "reviewer" else None)
        for found in last
        for a in found
        if a.ticket
    ]


def _covers(checkout: Checkout, proven: str, tree: str | None, head: str) -> bool | None:
    """Whether *head* carries the very diff proven at *proven*: the same commit, or one
    that follows it only by merges of the default branch that git makes alone
    (`Checkout.clean_succession`), judged against the default branch as origin has it now. A
    hand-resolved merge or any other commit does not. From a review, whose code *tree* is
    given, to its delivery a change and its revert may lie between, as the operations gate
    judges it (`Checkout.review_covers`). None when git cannot tell (gh#2174); False when the
    clone still lacks *proven* once the default branch was fetched, which no later pass mends."""

    def follows() -> bool:
        if tree is not None:
            return checkout.review_covers(proven, tree, head)
        return checkout.clean_succession(proven, head, base=checkout.default_ref)

    if proven == head:
        return True
    try:
        if follows():
            return True
    except TriageError, GitUnavailableError:
        pass  # perhaps only the default branch is stale: fetch it, and ask again
    try:
        checkout.refresh_remote_branch(checkout.default_branch())
        if not checkout.has_commit(proven):
            return False
        return follows()
    except TriageError, GitUnavailableError:
        return None


def _planless_debug(
    view: ArtifactView, commit: str, pr: PullRequest, name: str, doc: Mapping[str, Any]
) -> PlanlessDebug | None:
    """Corroborate the shipped, flat debug workflow on the placement, never a PR tree.
    A name alone is not a workflow: a repo may replace the whole shape under that name.
    Even a complete match is only evidence for `batch_pr`, not a gate decision. The caller
    has judged that a schema-2 run's reviewed and delivered heads cover *pr*'s (`_covers`)."""
    from fr.run.followup import DEBUG, is_debug

    if doc.get("workflow") not in ("fr-debugging@1", DEBUG) or doc.get("cursor") != DELIVER:
        return None

    from pydantic import ValidationError

    from fr.config.space import config_space
    from fr.journal.model import JournalParseError, parse_journal
    from fr.placement.view import PlacementView
    from fr.run.model import RunState, current_run_schema_version
    from fr.workflow.model import WorkflowError
    from fr.workflow.resolve import recorded_workflow

    if not isinstance(view, PlacementView):
        return None
    try:
        state = RunState.model_validate(doc)
    except ValidationError:
        return None
    steps = state.steps
    if (
        not 1 <= state.schema_version <= current_run_schema_version()
        or steps.keys() != {"debug", "review", DELIVER}
        or any(
            s.state != "done" or s.members is not None or s.exit is not None for s in steps.values()
        )
        or set(steps["debug"].emitted or {}) != {"debug"}
        or steps["review"].emitted
        or not pr.url
        or steps[DELIVER].emitted != {"pr": pr.url}
        or state.pr not in (None, pr.url)
    ):
        return None

    # A flat step owns its state. Its optional unit carries history only, never
    # another state, an outstanding dispatch, or a failed final attempt.
    for step, record in steps.items():
        for key, unit in (record.units or {}).items():
            if key != f"step/{step}" or unit.state is not None:
                return None
            if not unit.attempts and not unit.evidence:
                return None
            if any(a.returned is None and not a.synthesized for a in unit.attempts):
                return None
            if unit.attempts and unit.attempts[-1].outcome != "done":
                return None

    branch = pr.head_ref
    fid = view.feature_of(branch, commit=commit)
    if not fid or not view.names_run(
        name.removesuffix(".yaml"), state.run, feature=fid, commit=commit
    ):
        return None
    entries = view.layout(commit).index.entries
    entry = entries[fid]
    if entry.merged or not entry.file:
        return None
    # A schema-2 delivery names its own head, so a head pushed without `fr push` (a plain
    # push, the forge's "Update branch") needs no record in `heads` (gh#2174).
    if not is_debug(state) and pr.head_oid not in entry.file.heads:
        return None
    # feature_of picks one part, not necessarily every active part of this branch.
    if any(
        other is not entry and not other.merged and other.claims == (branch, None)
        for other in entries.values()
    ):
        return None
    if any(view.files(kind, branch=branch, commit=commit) for kind in ("plan", "journal-plans")):
        return None
    journals = view.files("journal-debug", branch=branch, commit=commit)
    debug = emitted_in(doc, "debug")
    journal = next(
        (text for n, text in journals.items() if debug == [file_rel("journal-debug", n)]), ""
    )
    if not journal.strip():
        return None
    try:
        journal_entries = parse_journal(journal)
        if any(e.scope != "debug" for e in journal_entries):
            return None
    except JournalParseError:
        return None

    space = config_space(view.product)
    try:
        override = space.at_default(file_rel("workflow", "fr-debugging.yaml"))
    except UnicodeDecodeError:  # there is one, whatever its bytes mean
        return None
    if space.placement != view.placement or override is not None:
        return None
    try:
        shape = recorded_workflow(state.workflow, view.product)
    except OSError as exc:
        raise ViewUnreachable(f"the workflow shape could not be read: {exc}") from exc
    except WorkflowError, UnicodeError:
        return None
    # The shipped schema-2 debug step also records the typed declaration (`followup`).
    debug_emits = ("debug", "journal:debug", *(("followup",) if is_debug(state) else ()))
    if (
        f"{shape.workflow}@{shape.schema_version}" != state.workflow
        or shape.unit != "run"
        or tuple((s.id, s.emits) for s in shape.steps)
        != (
            ("debug", debug_emits),
            ("review", ("journal:debug",)),
            (DELIVER, ("pr",)),
        )
        or any(s.kind != "agent" or s.steps or s.for_each or s.gate for s in shape.steps)
    ):
        return None
    if is_debug(state):
        from fr.run.code_tree import code_tree
        from fr.run.followup import delivered
        from fr.run.ticket_inputs import digest
        from fr.run.tickets import execution
        from fr.run.units import attempts, evidence_of

        review = evidence_of(steps["review"], "step/review").get("review")
        if not any(e.id == review and e.kind == "review" for e in journal_entries):
            return None
        last = attempts(steps[DELIVER], "step/deliver")
        ticket = last[-1].ticket if last else None
        if (
            not ticket
            or ticket.feature != fid
            or ticket.space != view.placement
            or state.execution != execution(shape)
            or ticket.contract != digest(state.execution)
            or len(view.files("followup", branch=branch, commit=commit)) != 1
        ):
            return None

        try:
            declaration = view.show("followup", name, branch=branch, commit=commit)
            source = delivered(
                state,
                declaration,
                tree=code_tree(view.product, ticket.product_head),
                results=lambda: view.show("tester-results", name, branch=branch, commit=commit),
            )
            assert source.declaration
            source.declaration.policy(view.product)
            if "ops-pre" in source.gates:
                return None
        except (GitUnavailableError, OSError, SettingsError) as exc:  # a failed read is no
            # answer: the cursor is unread. A refusal of the fix is a `ValueError`.
            raise ViewUnreachable(f"the planless fix could not be judged: {exc}") from exc
        except ValueError:
            return None
    elif view.files("followup", branch=branch, commit=commit):
        return None
    return PlanlessDebug(run=state.run, branch=branch, head=pr.head_oid, pr=pr.url)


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
        return True, "no run names the branch"  # l-errors-r7: cause classes, never a name
    for run, plans in runs:
        if not plans:
            return True, NO_PLAN_EMITTED
        for plan in plans:
            slug = _own_plan(run, plan)
            if slug is None:
                return True, "a plan that is not the run's own"
            held, why = _has_pre_op(view, branch, commit, slug)
            if held:
                return True, why
    return False, None


READ_FAILED = "a read failed"


def plan_read_failed(position: CursorPosition | None) -> bool:
    """Whether *position* holds the merge only because a read behind it failed (of its plan, or
    of what a planless fix's review covers) or is out of date: the next one may pass, so nobody
    keeps the answer."""
    doubt = (position.pre_ops_unread if position is not None else None) or ""
    return doubt in (PLANLESS_UNREAD, PLANLESS_CHANGED) or doubt.startswith(READ_FAILED)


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
            return True, "the plan file is missing"
        if any(not _PLAN_FILE.fullmatch(n) for n in mine):
            return True, "the plan holds a file no plan folder has"
        with tempfile.TemporaryDirectory() as tmp:
            plan_dir = Path(tmp) / slug
            plan_dir.mkdir()
            for name, text in mine.items():
                (plan_dir / name).write_text(text, encoding="utf-8")
            gates, unknown = load.plan_op_promotion(Path(tmp), plan_dir)
    except Exception as exc:  # noqa: BLE001 - fail closed: an unread plan holds the merge
        return True, f"{READ_FAILED} ({type(exc).__name__})"  # the class alone: no raw text
    if unknown:
        return True, "the plan could not be parsed"
    return PRE_MERGE_GATE in gates, None


def answer_at(
    pr: PullRequest,
    open_clone: Callable[[], Checkout] | None,
    *,
    cutover: Callable[[], str | None] | None = None,
) -> CursorAnswer:
    """The driver's read of *pr*'s head cursor (batch-merge-readiness R1): `no-clone` when
    *open_clone* is None, else `read_cursor` through it, a clone that cannot be opened or
    read being `unread` with its cause (l-errors-r2)."""
    if open_clone is None:
        return CursorAnswer(None, "no-clone", f"no clone of {pr.repo}")
    try:
        return read_cursor(open_clone(), pr, cutover=cutover)
    except TriageError as exc:
        return CursorAnswer(None, "unread", f"the clone of {pr.repo} could not be read: {exc}")
