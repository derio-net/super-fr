"""The stale ops workspace (spec 2026-11-27-ops-gate-truth R1–R6, §A).

Stage 3 of `fr ops gate` is the only place the ops workspace used to move onto the default
branch. A later stage that failed and was rerun applied the ops as stage 3 saw them, even
after a fix to an op landed on the default branch (gh#1617). So before stages 4, 5, 6 and 7
act, `refresh` compares the workspace with `origin/<default>`:

- `drift` loads the run's ops on both sides (`fr.ops.load.load_ops`, compared op by op on
  the whole frozen definition) and the run's Test Plan steps (`fr.spec.test_plan_steps`).
  A side that cannot be read is a refusal, never "equal". Rows are left out on purpose:
  the ops branch writes row walks the default branch does not hold yet.
- `refresh` asks the operator (always, `--yes` or not), commits the workspace's records,
  merges `origin/<default>` with a merge commit (never a rebase: the pushed ops branch
  moves forward only), pushes it leased, reopens the changed and added ops in the host
  state and re-checks trust. A refresh after stage 4 that reopened anything sends the run
  back to stage 4.

Under quiet and stealth (spec 2026-12-01-gate-blockers-shared R15) the run's ops and Test
Plan live on the artifact branch, not the product: `refresh_artifact` compares them as the
stage last saw them (`artifact_seen`: the pin, then each confirmed update) with the
artifact branch's fetched tip, and a confirmed update fast-forwards the artifact checkout
and records that commit. Nothing is merged into the product ops branch, and the pin never
moves. The product workspace itself moves once only: a run whose own op moved the repo to
quiet cut it while the product still held fr's files, and `leave_removed_artifacts` brings
it to the default branch when their removal has landed (gh#2003).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fr.ops.gate import MergeConflict, Restart, StageFailed

if TYPE_CHECKING:
    from collections.abc import Callable

    from fr.ops.gate import Gate, GateState, OpsTree
    from fr.ops.model import Op
    from fr.ops.placement import ArtifactCheckout
    from fr.spec import Step


@dataclass(frozen=True)
class Drift:
    """What differs between the ops workspace and the default branch: op ids added on the
    default branch, removed from it, or changed, and whether the Test Plan changed."""

    added: tuple[str, ...]
    removed: tuple[str, ...]
    changed: tuple[str, ...]
    test_plan: bool

    @property
    def differs(self) -> bool:
        return bool(self.added or self.removed or self.changed or self.test_plan)


def _ops_of(
    root: Path,
    plan_rel: str,
    side: str,
    ops_root: Path | None = None,
    phase: str | None = None,
) -> dict[str, Op]:
    """The run's ops on one side, by id (runbook ops the plan needs included, read for
    *ops_root*, else *root*), only those of *phase* when it is given; a carrier that does not
    load is a refusal, never an empty set."""
    from fr.ops import load

    try:
        every = load.load_ops(root / plan_rel, ops_root or root).ops
    except (load.OpsLoadError, OSError) as exc:
        raise StageFailed(f"the ops on {side} cannot be read: {exc}", code=2) from exc
    return {lo.op.id: lo.op for lo in every if phase is None or lo.op.phase == phase}


def _steps_of(root: Path, spec_rel: str | None, side: str) -> list[Step] | None:
    """The run's Test Plan steps on one side; None when the spec is not there."""
    from fr.spec import TestPlanHeadingError, test_plan_steps

    if spec_rel is None:
        return []
    path = root / spec_rel
    try:
        if not path.is_file():
            return None
        return test_plan_steps(path.read_text(), source=f"{spec_rel} on {side}")
    except (OSError, UnicodeDecodeError, TestPlanHeadingError) as exc:
        raise StageFailed(f"the Test Plan on {side} cannot be read: {exc}", code=2) from exc


def drift(
    workspace_root: Path,
    default_root: Path,
    plan_rel: str,
    spec_rel: str | None,
    *,
    ops_root: Path | None = None,
    sides: tuple[str, str] = ("the ops workspace", "the default branch"),
    phase: str | None = None,
) -> Drift:
    """The ops and the Test Plan of the ops workspace against the default branch (R1); the
    two sides are roots, a checkout or a snapshot (R15: under quiet and stealth, the artifact
    branch at the commit the stage last saw and at its fetched tip, named by *sides*, with
    the runbook read for *ops_root*). A plan directory the default side lacks is a refusal
    (R5), as is a side that cannot be read: unknown is never "equal". With *phase* only the
    ops of that phase are compared and the Test Plan is not (the ops-pre unit's refresh, spec
    2026-12-batch-premerge-ops-coverage R21)."""
    mine_side, tip_side = sides
    if not (default_root / plan_rel).is_dir():
        raise StageFailed(
            f"the run's plan directory {plan_rel} is not on {tip_side}; the ops "
            "workspace cannot be brought up to date",
            code=2,
        )
    mine = _ops_of(workspace_root, plan_rel, mine_side, ops_root, phase)
    tip = _ops_of(default_root, plan_rel, tip_side, ops_root, phase)
    return Drift(
        added=tuple(i for i in tip if i not in mine),
        removed=tuple(i for i in mine if i not in tip),
        changed=tuple(i for i in mine if i in tip and mine[i] != tip[i]),
        test_plan=phase is None
        and _steps_of(workspace_root, spec_rel, mine_side)
        != _steps_of(default_root, spec_rel, tip_side),
    )


def closure_exclusions(state: GateState, at_head: set[str]) -> Callable[[str], set[str]]:
    """Per op id, the plan-journal entries that do not close it: the PR head's own
    (*at_head*), and for an op a refresh reopened, also every entry present at that refresh.
    Only its live status, or evidence recorded after the refresh, closes it (R6)."""
    reopened, before = state.reopened()
    return lambda op_id: at_head | before if op_id in reopened else at_head


def _question(d: Drift, ref: str, branch: str) -> str:
    kinds = (("added", d.added), ("removed", d.removed), ("changed", d.changed))
    moved = [f"{what}: {', '.join(ids)}" for what, ids in kinds if ids]
    if d.test_plan:
        moved.append("Test Plan changed")
    return (
        f"REFRESH {branch} from {ref}? The ops workspace is behind it ({'; '.join(moved)}). "
        f"fr commits the workspace's records, merges {ref} with a merge commit (never a "
        "rebase), pushes the ops branch, reopens the changed and added ops and asks for "
        "trust again"
    )


def _entry_ids(tree: OpsTree, slug: str) -> set[str]:
    """The ids of the entries the ops workspace's plan journal holds now."""
    from fr.journal.model import JournalParseError, journal_files, parse_journal

    path = tree.path
    ids: set[str] = set()
    try:
        for path in journal_files(tree.path, "plan", slug):
            ids |= {e.id for e in parse_journal(path.read_text())} if path.is_file() else set()
        return ids
    except (OSError, JournalParseError) as exc:  # never an empty `before`: a refusal
        raise StageFailed(f"the plan journal {path} cannot be read: {exc}", code=2) from exc


def _merge_by_hand(gate: Gate, tree: OpsTree, ref: str, paths: tuple[str, ...]) -> str:
    """*ref* is the pinned sha: the commit the operator confirmed, never a moved tip."""
    where = tree.path
    return (
        f"merging {ref} into {gate.target.ops_branch} conflicts on {', '.join(paths)}; the "
        "merge was aborted and nothing was pushed. Merge by hand, then re-run the stage: "
        f"`git -C {where} merge {ref}`, resolve each path, `git -C {where} add <path>`, "
        f"`git -C {where} commit --no-edit`, then `fr ops gate --run {gate.target.run.run} --yes`"
    )


def _runbook_rel(root: Path) -> list[str]:
    """The runbook `.fr/ops.yaml` names under *root*, as a path to materialise: a runbook
    op a plan op `needs` is part of the ops either side loads (l-tests-r4). An unreadable
    config names nothing here; `drift` reports it when it loads the ops."""
    from fr.ops.load import OpsLoadError, load_ops_config

    try:
        runbook = load_ops_config(root).runbook
    except OpsLoadError, OSError:
        return []
    return [runbook] if runbook else []


def _settle_pending_merge(gate: Gate, tree: OpsTree, co: ArtifactCheckout | None = None) -> None:
    """A refresh whose merge failed left the pinned commit for the operator to merge by
    hand (l-errors-r3). Whatever that commit's plan journal holds is the default branch's,
    so it joins the reopened ops' `before` even when the hand merge left no drift. Under
    quiet and stealth (*co*) the commit is the artifact branch's, read there: the product
    tree holds no journal (review p4-r7)."""
    from fr.ops.gate import head_entry_ids
    from fr.ops.placement import journal_entry_ids

    pending = gate.state.pending_merge()
    if pending is None:
        return
    ops, before = gate.state.reopened()
    if ops:
        slug = gate.target.slug
        merged_in = (
            head_entry_ids(tree, pending, "plan", slug, pr=False)
            if co is None
            else journal_entry_ids(co, pending, "plan", slug)
        )
        gate.state.set_reopened(ops, before | merged_in)
    gate.state.set_pending_merge(None)


def refresh(gate: Gate, tree: OpsTree, stage: int) -> None:
    """Bring the ops workspace up to date with the default branch before stage *stage* acts
    (R1–R6); says nothing when nothing moved. Raises `Restart` when a refresh after stage 4
    reopened an op (back to stage 4, which applies it again), or after stage 5 changed only
    the Test Plan (back to stage 5, which walks it again)."""
    import shutil

    from fr.artifacts.layout import repo_rel
    from fr.ops.gate import _head_paths, valid_sha
    from fr.ops.placement import artifact_checkout
    from fr.requirements import run_spec

    if (co := artifact_checkout(gate)) is not None:
        if leave_removed_artifacts(gate, tree, gate.target.ops_branch):
            gate.trust(tree)  # the tree moved: the grant must cover what it now runs
        refresh_artifact(gate, tree, stage, co)
        return
    t = gate.target
    try:
        gate.host.fetch(gate.default, strict=True)  # a stale tip is never diffed (l-errors-r1)
    except Exception as exc:  # noqa: BLE001 — git's own words
        raise StageFailed(
            f"cannot fetch origin/{gate.default} to bring {t.ops_branch} up to date: {exc}",
            code=2,
        ) from exc
    _settle_pending_merge(gate, tree)
    # Pinned once (review p1-sec-r1): the diff, the question and the merge name ONE commit,
    # so a default branch that moves while the operator reads the question merges nothing new.
    tip = f"origin/{gate.default}"
    sha = valid_sha(gate.host.rev_parse(tip) or "", f"{tip}'s tip")
    ref = f"{tip} at {sha[:12]}"
    spec_rel = run_spec(t.run)
    paths = _head_paths(t, spec_rel or f"{repo_rel('spec')}/")
    scratch = gate.host.materialise(sha, [*paths, *_runbook_rel(tree.path)])
    try:
        if (more := _runbook_rel(scratch)) and not (scratch / more[0]).is_file():
            # the default branch names a runbook the workspace does not (l-tests-r4)
            shutil.rmtree(scratch, ignore_errors=True)
            scratch = gate.host.materialise(sha, [*paths, *more])
        d = drift(tree.path, scratch, t.plan, spec_rel)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if not d.differs:
        return
    if tree.is_ancestor(sha):  # merging it again changes nothing (review p1-r5)
        plan = ["the Test Plan"] if d.test_plan else []
        moved = ", ".join([*d.added, *d.removed, *d.changed, *plan])
        raise StageFailed(
            f"the ops workspace still differs from {gate.default} at {sha[:12]} after merging "
            f"it ({moved}); resolve by hand in {tree.path}, then re-run `fr ops gate`"
        )
    if not gate.prompt.confirm(_question(d, ref, t.ops_branch)):  # asked under --yes too (R2)
        raise StageFailed(f"bringing {t.ops_branch} up to date with {ref} declined; nothing done")
    try:
        tree.commit_paths(["docs"], f"chore(ops): {t.slug} records before merging {ref}")
    except Exception as exc:  # noqa: BLE001 — git's own words
        raise StageFailed(f"cannot commit the records on {t.ops_branch}: {exc}") from exc
    # Reopened before the merge, so a conflict merged by hand still re-applies them (R6).
    reopen = {*d.changed, *d.added}
    before = _entry_ids(tree, t.slug)
    if reopen:
        ops, _ = gate.state.reopened()
        gate.state.set_reopened(ops | reopen, before)
    back_to = 4 if reopen else 5 if d.test_plan else None  # stage 5 walks the Test Plan
    if back_to is not None and stage > back_to:
        gate.state.forget(back_to)
    else:
        back_to = None
    try:
        tree.merge_commit(sha, f"chore(ops): merge {ref} into {t.ops_branch}")
    except MergeConflict as exc:
        gate.state.set_pending_merge(sha)  # the hand merge brings in sha's entries (l-errors-r3)
        raise StageFailed(_merge_by_hand(gate, tree, sha, exc.paths)) from exc
    except Exception as exc:  # noqa: BLE001 — git's own words
        gate.state.set_pending_merge(sha)
        raise StageFailed(
            f"cannot merge {ref} into {t.ops_branch}: {exc}; if a merge is still in progress, "
            f"`git -C {tree.path} merge --abort`, then re-run `fr ops gate --run {t.run.run} --yes`"
        ) from exc
    if reopen:  # what the merge brought in is the default branch's, never recorded here
        ops, _ = gate.state.reopened()
        gate.state.set_reopened(ops, before | _entry_ids(tree, t.slug))
    try:
        gate.publish(tree)
    except StageFailed:  # the remote-write gate's refusal, already worded
        raise
    except Exception as exc:  # noqa: BLE001 — git's own words
        raise StageFailed(f"cannot push {t.ops_branch}: {exc}") from exc
    gate.say(f"{t.ops_branch} brought up to date with {ref}")
    gate.trust(tree)  # R4: the merged content, before any probe or apply
    if back_to == 4:
        raise Restart(f"ops reopened ({', '.join(sorted(reopen))}); back to stage 4")
    if back_to == 5:
        raise Restart("the Test Plan changed; back to stage 5")


def _artifact_question(d: Drift, seen: str, tip: str) -> str:
    kinds = (("added", d.added), ("removed", d.removed), ("changed", d.changed))
    moved = [f"{what}: {', '.join(ids)}" for what, ids in kinds if ids]
    if d.test_plan:
        moved.append("Test Plan changed")
    return (
        f"UPDATE the run's ops from the artifact branch at {tip[:12]}? They changed since "
        f"{seen[:12]}, the commit the stage last saw ({'; '.join(moved)}). fr fast-forwards "
        "the artifact checkout, reopens the changed and added ops and asks for trust again; "
        "nothing is merged into the ops branch"
    )


def _restart_after(gate: Gate, d: Drift, stage: int) -> int | None:
    """Reopen the changed and added ops and forget the stages they send the run back to
    (R6): the stage to restart at, or None."""
    reopen = {*d.changed, *d.added}
    back_to = 4 if reopen else 5 if d.test_plan else None  # stage 5 walks the Test Plan
    if back_to is not None and stage > back_to:
        gate.state.forget(back_to)
        return back_to
    return None


MAX_MOVES = 3
"""How often an update follows the shared artifact checkout moving past the commit it diffed
before it refuses (review p5-r3)."""


def _artifact_drift(
    co: ArtifactCheckout,
    tree: OpsTree,
    plan_rel: str,
    spec_rel: str | None,
    seen: str,
    tip: str,
    phase: str | None = None,
) -> Drift:
    """The run's ops and Test Plan at *seen* against *tip*, both read from the artifact
    checkout's history (snapshots removed afterwards), the runbook read for the workspace;
    only the ops of *phase* when it is given (`drift`)."""
    import shutil

    rels = [plan_rel, *([spec_rel] if spec_rel else [])]
    mine = theirs = None
    try:
        mine = co.materialise(seen, rels)
        theirs = co.materialise(tip, rels)
        return drift(
            mine, theirs, plan_rel, spec_rel, ops_root=Path(tree.path),
            sides=(f"the artifact branch at {seen[:12]}", f"the artifact branch at {tip[:12]}"),
            phase=phase,
        )  # fmt: skip
    finally:
        for snapshot in (mine, theirs):
            if snapshot is not None:
                shutil.rmtree(snapshot, ignore_errors=True)


def leave_removed_artifacts(gate: Gate, tree: OpsTree, branch: str) -> bool:
    """Bring a workspace that still holds the run's plan to the default branch's files, once
    that branch holds the plan no more (gh#2003); whether it moved. It was cut before the
    move to quiet, whose removal of fr's files landed since: nothing may read or compare that
    copy. *branch* (the workspace's) holds no evidence here (R14), but it may have been pushed
    under `repo` placement, so it moves forward: a merge commit whose files are exactly the
    default branch's. A commit that changed a file the default branch still holds, or a
    product file, is never dropped: it refuses with the merge to make by hand."""
    from fr.placement.stealth import is_fr_owned

    t = gate.target
    old = tree.head()
    if not tree.list_files(old, t.plan):
        return False
    ref = f"origin/{gate.default}"
    try:
        # against the default branch, never the carried head: what an open code PR carries
        # is the branch's own change too. The call fetches.
        committed, _ = tree.product_changes(gate.default)
        if tree.list_files(ref, t.plan):
            return False  # not removed yet: the byte-equal copy is the plan (`plan_dir`)
        mine = [
            f for f in committed
            if not is_fr_owned(f) or f in tree.list_files(ref, f.rpartition("/")[0])
        ]  # fmt: skip
        if not mine:
            tree.take_files_of(ref, f"chore(ops): take the files of {ref}")
    except Exception as exc:  # noqa: BLE001 — git's own words
        raise StageFailed(
            f"cannot bring {branch}, which still holds {t.plan}, to {ref}: {exc}; "
            f"if a change is uncommitted in {tree.path}, commit or remove it, then re-run",
            code=2,
        ) from exc
    if mine:
        raise StageFailed(
            f"{ref} no longer holds fr's files and {branch} does, beside changes "
            f"of its own ({', '.join(mine[:5])}); bring it up to date by hand: "
            f"`git -C {tree.path} merge {ref}`, then re-run",
            code=2,
        )
    gate.say(f"{branch} moved from {old[:12]} to the files of {ref}, which holds no plan of fr's")
    return True


def refresh_artifact(gate: Gate, tree: OpsTree, stage: int, co: ArtifactCheckout) -> None:
    """R15: compare the run's ops and Test Plan as the stage last saw them (`artifact_seen`,
    else the pin) with the artifact branch's fetched tip; says nothing when they did not
    change. A change is asked about (under `--yes` too); confirmed, the changed and added ops
    are reopened, the artifact checkout fast-forwarded to exactly the diffed tip and that
    commit recorded as the next comparison point (the pin never moves), and trust asked again.
    The checkout is shared: when another fr command already moved it past the tip, what it
    now holds is diffed instead, asked about again if it changed more, and recorded (review
    p5-r3). An update that cannot fast-forward refuses and stays pending: its plan journal is
    settled on the next run."""
    _update_artifact(gate, tree, co, lambda d: _restart_after(gate, d, stage))


def refresh_pre(gate: Gate, tree: OpsTree) -> None:
    """R21 (spec 2026-12-batch-premerge-ops-coverage): before the ops-pre unit acts again after
    its first stage was recorded, a pre-merge op added, removed or changed since is said and
    asked about (under `--yes` too); confirmed, the changed and added ops are reopened and the
    unit goes back to stage 1, as the post-merge unit's refresh does (`_update_artifact`).
    Declining stops it; nothing changed says nothing. Under `repo` the pre-merge ops are a file
    of the PR, so they move only with its head, and stage 2 asks for the workspace to be cut
    again from the new one: nothing is compared here. A planless debug run's ops are its
    declaration, pinned by digest (`fr.ops.source`), so nothing moves them here either."""
    from fr.ops.placement import artifact_checkout

    if gate.target.planless or (co := artifact_checkout(gate)) is None:
        return

    def back_to_stage_1(d: Drift) -> int | None:
        if not (d.added or d.removed or d.changed):
            return None
        gate.state.forget(1)
        return 1

    _update_artifact(gate, tree, co, back_to_stage_1, phase="pre-merge")


def _send_own_records(gate: Gate, tree: OpsTree, co: ArtifactCheckout, tip: str) -> None:
    """When the checkout and the diffed *tip* each hold commits the other lacks, push the
    checkout's (`push_placement`, which replays them over what others pushed): the stage's own
    records, which stage 1, `fr ops prove` and a stage that stopped commit and leave unpushed. No
    fast-forward could take *tip* otherwise. A push that is refused (a commit there that fr
    cannot vouch for, a conflict) refuses, and the update stays pending."""
    from fr.ops.placement_writes import push_placement

    head = co.head()
    if co.is_ancestor(head, tip) or co.is_ancestor(tip, head):
        return
    try:
        push_placement(gate, tree, co)
    except Exception as exc:  # noqa: BLE001 — git's and the push's own words
        raise StageFailed(
            f"the artifact checkout {co.toplevel} has commits that origin lacks, and they cannot "
            f"be pushed over {tip[:12]}: {exc}; nothing was updated",
            code=2,
        ) from exc


def _update_artifact(
    gate: Gate,
    tree: OpsTree,
    co: ArtifactCheckout,
    restart: Callable[[Drift], int | None],
    *,
    phase: str | None = None,
) -> None:
    """The update both units share (`refresh_artifact`, `refresh_pre`): the drift since the
    commit the stage last saw, asked about, the changed and added ops reopened, the checkout's
    own unpushed records sent, the checkout fast-forwarded and the commit recorded. *restart*
    forgets the stages the drift sends the run back to and names the one to restart at, or None;
    *phase* narrows the ops compared."""
    from fr.ops.gate import valid_sha
    from fr.ops.placement import missing_pin, working_entry_ids
    from fr.requirements import run_spec

    t = gate.target
    seen = gate.state.artifact_seen() or gate.state.artifact_pin()
    if seen is None:
        raise missing_pin(gate)
    seen = valid_sha(seen, "the artifact commit the stage last saw")
    tip = co.fetch()  # first: a pending update's commit is read from what it fetched
    _settle_pending_merge(gate, tree, co)
    if tip == seen:
        return
    spec_rel = run_spec(t.run)
    d = _artifact_drift(co, tree, t.plan, spec_rel, seen, tip, phase)
    if not d.differs:
        return
    confirmed: Drift | None = None
    reopen: set[str] = set()
    before = working_entry_ids(co, "plan", t.slug)  # the feature root's journal, read now
    for _ in range(MAX_MOVES):
        if d.differs and d != confirmed:  # asked under --yes too; asked again if it grew
            if not gate.prompt.confirm(_artifact_question(d, seen, tip)):
                raise StageFailed(
                    f"updating the run's ops to the artifact branch at {tip[:12]} declined"
                )
            confirmed = d
        reopen |= {*d.changed, *d.added}
        if reopen:
            ops, _ = gate.state.reopened()
            gate.state.set_reopened(ops | reopen, before)
        gate.state.set_pending_merge(tip)  # settled by the next run if the update fails
        _send_own_records(gate, tree, co, tip)
        head = co.fast_forward_to(tip)  # exactly the diffed commit; refuses, left pending
        if head == tip:
            break
        # another fr command moved the shared checkout past it: what the stage now reads
        # is *head*, so that is diffed (and asked about when it changed more) and recorded
        tip = head
        d = _artifact_drift(co, tree, t.plan, spec_rel, seen, tip, phase)
    else:
        raise StageFailed(
            f"the artifact checkout {co.toplevel} keeps moving while the run's ops are "
            "updated; re-run once other fr commands there are done",
            code=2,
        )
    back_to = restart(Drift(tuple(sorted(reopen)), d.removed, (), d.test_plan))
    gate.state.set_pending_merge(None)
    if reopen:  # what the update brought in is the artifact branch's, never recorded here
        ops, _ = gate.state.reopened()
        gate.state.set_reopened(ops, before | working_entry_ids(co, "plan", t.slug))
    gate.state.set_artifact_seen(tip)
    gate.say(f"the run's ops updated to the artifact branch at {tip[:12]}")
    gate.trust(tree)  # R4, R16: the updated ops, before any probe or apply
    if back_to == 1:
        moved = ", ".join(sorted({*reopen, *d.removed}))
        raise Restart(f"pre-merge ops moved ({moved}); back to stage 1")
    if back_to == 4:
        raise Restart(f"ops reopened ({', '.join(sorted(reopen))}); back to stage 4")
    if back_to == 5:
        raise Restart("the Test Plan changed; back to stage 5")
