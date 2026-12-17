"""`fr tester gate --run <id>`: the tester gate's walker (spec 2026-11-29-tester-gate-walker
R9-R17), the DevOps stage's counterpart for the post-merge tester instances.

A sequencer in `fr.ops.gate`'s style: it decides and runs nothing itself. `TesterGate` is
the DevOps stage's `Gate` (the same ports: host, forge, prompt, the shared host state that
holds the evidence branch's push lease) with the evidence branch (R8) in place of the ops
branch and the PR head the forge names in place of stage 1's. Its stages, for the next held
tester instance:

1. merged     `fr isolation verify-merge`; the PR's labels pick the instance (R10);
2. workspace  the run's one evidence branch, reused or brought up (R11);
3. trust      only when a step names a probe: the operator's grant over the probe set and
              the committed code tree (R21), else the steps are walked without probes;
4. steps      each step not recorded ran or n/a, asked and recorded (R12, R13);
5. rows       each row of the instance not walked, asked (R14);
6. pass       `fr gate pass --gate <instance>`, confirmed (R15);
7. publish    commit, push with the shared lease, archive and open the PR when last (R16).

Everything the walker records goes through `fr closeout outcome`, `fr acceptance
set-status` and `fr gate pass` with the evidence workspace as the checkout; outcomes and
walks the merged PR's head carries are never counted (R12).
"""

from __future__ import annotations

import shlex
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar, Protocol

from fr.hostclient import FORGE_ERRORS
from fr.ops import placement as ops_placement
from fr.ops import placement_writes
from fr.ops.answers import TooManyMisses, ask_answer
from fr.ops.gate import (
    Gate,
    GateForge,
    GateResult,
    Housekeeping,
    OpsTree,
    StageFailed,
    _ask_rows,
    _owed_items,
    _record_outcome,
    archive_and_publish,
    push_branch,
    valid_sha,
)
from fr.ops.mask import strip_control
from fr.tester import probes as step_probes
from fr.tester.probes_model import Probe, load_probes
from fr.tester.state import HostTesterState, TesterStateError

STEP_ANSWERS = ("ran", "dev", "fail", "owed", "na", "retry", "stop")
WALKED_BY = "the Tester gate"


def _read_errors() -> tuple[type[Exception], ...]:
    """What reading the run's exit, Test Plan and acceptance rows raises: each is a refusal
    (exit 2) the command names, never a traceback (p4-r5)."""
    from fr.acceptance.model import AcceptanceError
    from fr.ops.testplan import TestPlanInstanceError
    from fr.settings import SettingsError
    from fr.spec import TestPlanHeadingError
    from fr.verification.spec_section import SectionError

    return (AcceptanceError, SectionError, SettingsError, TestPlanHeadingError,
            TestPlanInstanceError)  # fmt: skip


WALK_ERRORS: tuple[type[Exception], ...] = (TesterStateError, *_read_errors())


def _exit_errors() -> tuple[type[Exception], ...]:
    from fr.ops.load import OpsLoadError

    return (*_read_errors(), OpsLoadError, OSError)


EXIT_ERRORS: tuple[type[Exception], ...] = _exit_errors()
"""What reading the run's exit raises, its plan's ops included (the R13 promotion)."""


class EvidenceTree(OpsTree, Protocol):
    """The evidence workspace: the ops tree plus the branch it has checked out."""

    def branch(self) -> str: ...


class TesterForge(GateForge, Protocol):
    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]: ...


class Stopped(Exception):  # noqa: N818 — the operator's `stop`, not a fault
    """The operator ended the walk: nothing more is recorded (exit 1)."""


@dataclass(kw_only=True)
class TesterGate(Gate):
    """One `fr tester gate` invocation."""

    COMMAND: ClassVar[str] = "fr tester gate"

    root: Path  # the base checkout the run, its spec and its exit are read from
    ops_post: bool  # the run's exit holds an ops-post instance: the evidence branch is the ops one
    tester: HostTesterState
    granted: dict[str, Probe] = field(default_factory=dict, repr=False)

    # -- the evidence branch (R8, R11) ------------------------------------------

    @property
    def branch(self) -> str:
        """The run's one evidence branch: the DevOps stage's ops branch when the exit holds
        an ops-post instance, else `chore/archive-<plan-slug>`."""
        t = self.target
        return t.ops_branch if self.ops_post else f"chore/archive-{t.slug}"

    def tree(self) -> OpsTree:
        tree = self.host.workspace(self.branch)
        if tree is None:
            if self.ops_post:
                raise StageFailed(
                    f"the ops workspace {self.branch} is not up; the DevOps stage owns it: "
                    f"run `fr ops gate --run {self.target.run.run}` first",
                    code=2,
                )
            raise StageFailed(f"the evidence workspace {self.branch} is not up", code=2)
        if (why := ops_placement.reuse_problem(self.target, self.branch)) is not None:
            raise StageFailed(why, code=2)  # R13: never write a feature it does not act for
        return tree

    def pinned_head(self) -> str:
        """The merged feature PR's head: its own outcomes and walks count for nothing here
        (R12)."""
        head = str(self.view().get("head_oid") or "")
        return valid_sha(head, f"PR #{self.target.pr}'s head")

    def probes_granted(self, tree: OpsTree, steps: Sequence[Any]) -> bool:
        """Whether the probes the steps name may run (R21): they are declared in the plan's
        `probes.yaml` and the operator trusts that set and the committed code tree. Fills
        `granted`; when false no probe runs and the steps are walked without them."""
        from fr.tester import trust

        t = self.target
        try:
            declared = load_probes(ops_placement.plan_dir(t, tree.path))
        except ValueError as exc:
            self.say(f"  probes do not run: {exc}")
            return False
        named = {i for s in steps for i in s.probes}
        found = [p for p in (declared.probes if declared else ()) if p.id in named]
        for missing in sorted(named - {p.id for p in found}):
            self.say(f"  probe {missing} is not declared in the plan's probes.yaml")
        if not found or not trust.ensure_grant(
            tree.path, t.primary, t.slug, found, say=self.say, confirm=self.prompt.confirm
        ):
            return False
        self.granted = {p.id: p for p in found}
        return True

    def may_run_probes(self, tree: OpsTree) -> bool:
        """Re-check the grant against the workspace as it is now, before EVERY probe run
        (snapshots, the run after `done`, each `retry`). On a mismatch the grant is dropped:
        no probe runs for the rest of the walk, and the operator is told to re-run."""
        from fr.tester import trust

        if not self.granted:
            return False
        t = self.target
        problem = trust.grant_problem(tree.path, t.primary, t.slug, list(self.granted.values()))
        if problem is None:
            return True
        self.granted = {}
        self.say(f"  probes do not run: {problem}; re-run `fr tester gate` to be asked again")
        return False

    def probes_of(self, step: Any) -> list[Probe]:
        """The granted probes a step names, in the step's order."""
        return [self.granted[i] for i in step.probes if i in self.granted]


# -------------------------------------------------------------------- the reads


def _envs(gate: TesterGate) -> tuple[str, ...]:
    from fr.verification.exit import run_exit

    try:
        return run_exit(gate.root, gate.target.run).envs
    except EXIT_ERRORS as exc:
        raise StageFailed(f"the run's exit cannot be read: {exc}", code=2) from exc


def held_instances(gate: TesterGate, *, fresh: bool = False) -> tuple[str, ...]:
    """The post-merge instances the PR holds unpassed, in R3's order. With the evidence
    workspace up, a tester instance counts as held by the DevOps stage's own predicate
    (`Gate.tester_held`): owed items or a forgotten stage 7 hold it whatever its
    `-passed` label says (p4-r4)."""
    from fr.gates import ordered_instances
    from fr.labels import held_gates, passed_gates

    labels = gate.labels(fresh=fresh)
    named = set(held_gates(labels))
    if gate.host.workspace(gate.branch) is not None:
        named |= {i for i in passed_gates(labels) if _is_tester(i) and gate.tester_held(i)}
    return ordered_instances(named, _envs(gate))


def _is_tester(instance: str) -> bool:
    from fr.gates import gate_of

    return gate_of(instance) == "tester"


def pick_instance(gate: TesterGate) -> str:
    """The tester instance this walk is for (R10): a passed one this walker has not
    published yet, else the first held one. Refuses a PR holding none, and while an
    earlier instance in R3's order is held, naming the walker that owns it."""
    from fr.verification.labels import walker_command

    run = gate.target.run.run
    held = held_instances(gate, fresh=True)
    labels = gate.labels()
    for inst in sorted(gate.tester.passed() | gate.tester.finished()):
        if inst in held or f"gate:{inst}-passed" not in labels:
            gate.tester.forget_instance(inst)  # the PR holds it again: walk it afresh (p4-r3)
    unpublished = sorted(gate.tester.passed() - gate.tester.finished())
    if unpublished:
        return unpublished[0]
    mine = next((i for i in held if _is_tester(i)), None)
    if mine is None:
        raise StageFailed(
            f"PR #{gate.target.pr} holds no tester gate instance (held: "
            f"{', '.join(held) or 'none'}); there is nothing for `fr tester gate` to walk",
            code=2,
        )
    earlier = held[: held.index(mine)]
    if earlier:
        raise StageFailed(
            f"{earlier[0]} is held and comes before {mine}; walk it first with "
            f"`{walker_command(earlier[0], run)}`",
            code=2,
        )
    return mine


# ----------------------------------------------------------------- the workspace


def workspace(gate: TesterGate) -> EvidenceTree:
    """The evidence workspace (R11): the ops workspace for a run with a ops-post instance
    (refused while it is not up), else `chore/archive-<plan-slug>` brought up from the
    default branch's tip or reused; and the refusals that make recording there unsafe."""
    t = gate.target
    if gate.ops_post and 3 not in gate.state.stages():
        raise StageFailed(
            f"the DevOps stage has not rebased {gate.branch} onto {gate.default} (stage 3 is "
            f"not recorded); run `fr ops gate --run {t.run.run}` first",
            code=2,
        )
    reused = not gate.ops_post and gate.host.workspace(gate.branch) is not None
    if not gate.ops_post and not reused:
        gate.host.fetch(gate.default)
        tip = valid_sha(
            gate.host.rev_parse(f"origin/{gate.default}") or "", f"origin/{gate.default}'s tip"
        )
        code, _ = gate.host.fr(["isolation", "up", "--repo", str(t.primary), "--branch",
                                gate.branch, "--base", tip,
                                *ops_placement.isolation_up_args(t.placement, t.feature_branch,
                                                   t.stealth_ref)])  # fmt: skip
        if code != 0 or gate.host.workspace(gate.branch) is None:
            raise StageFailed(f"`fr isolation up --branch {gate.branch}` exited {code}", code=2)
        gate.say(f"evidence workspace {gate.branch} up, from {gate.default} at {tip[:12]}")
    tree: EvidenceTree = gate.tree()  # type: ignore[assignment]
    on = tree.branch()
    if on == gate.default or on != gate.branch:
        raise StageFailed(
            f"the evidence workspace has {on!r} checked out, not {gate.branch}"
            + (" (the default branch)" if on == gate.default else "")
            + "; nothing is recorded there",
            code=2,
        )
    if ops_placement.artifact_checkout(gate) is not None:
        from fr.ops.refresh import leave_removed_artifacts

        leave_removed_artifacts(gate, tree, gate.branch)  # gh#2003; before a merge conflicts
    if reused:
        _refresh(gate, tree)
    forge: TesterForge = gate.forge  # type: ignore[assignment]
    if any(
        p.get("merged") or p.get("state") == "MERGED" or p.get("mergedAt")
        for p in forge.list_prs_by_head(t.repo, gate.branch)
    ):
        raise StageFailed(
            f"the housekeeping PR of {gate.branch} has already merged; record each step on a "
            "new branch with `fr closeout outcome --run "
            f"{t.run.run} --step <n> --ran --evidence '<what it showed>'`",
            code=2,
        )
    return tree


def _refresh(gate: TesterGate, tree: OpsTree) -> None:
    """Bring a reused evidence workspace up to date with the default branch before anything
    is recorded, as the DevOps stage does for its own (p4-evidence-workspace-not-refreshed)."""
    from fr.ops.gate import MergeConflict

    gate.host.fetch(gate.default)
    tip = valid_sha(
        gate.host.rev_parse(f"origin/{gate.default}") or "", f"origin/{gate.default}'s tip"
    )
    if tree.is_ancestor(tip):
        return
    try:
        tree.merge_commit(tip, f"chore(tester): merge {gate.default} into {gate.branch}")
    except MergeConflict as exc:
        raise StageFailed(
            f"{gate.default} conflicts with {gate.branch} in {', '.join(exc.paths)}; merge it "
            "by hand in the evidence workspace, then re-run",
            code=2,
        ) from exc
    gate.say(f"{gate.branch} brought up to date with {gate.default}")


def record_pin(gate: TesterGate) -> None:
    """The artifact pin, before the walk reads any evidence (spec
    2026-12-01-gate-blockers-shared R7): on its own evidence branch the walker records it
    while it has recorded nothing; on the ops branch the DevOps stage's stage 1 owns it."""
    if gate.ops_post:
        return
    ops_placement.ensure_pin(gate, fresh=gate.tester.untouched())


def _ensure_head(gate: TesterGate) -> None:
    """The merged PR's head commit must be in the base clone: the exclusions read it. The
    feature branch is usually deleted after the merge, so fetch the commit, then the PR's
    own ref (p4-r7); refuse with the remedy when neither brings it."""
    head = gate.pinned_head()
    if gate.host.rev_parse(head):
        return
    failures: list[str] = []
    for ref in (head, f"refs/pull/{gate.target.pr}/head"):
        try:
            gate.host.fetch(ref, strict=True)
        except Exception as exc:  # noqa: BLE001 — git's own words, kept for the refusal
            failures.append(f"`git fetch origin {ref}`: {exc}")
            continue
        if gate.host.rev_parse(head):
            return
        failures.append(f"`git fetch origin {ref}`: fetched, but not the head")
    raise StageFailed(
        f"PR #{gate.target.pr}'s head {head[:12]} is not in the base clone and no fetch "
        f"brought it ({'; '.join(failures)}); fetch it by hand, then re-run",
        code=2,
    )


# ------------------------------------------------------------------------ steps


def _steps(gate: TesterGate, tree: OpsTree, instance: str) -> list[tuple[Any, str | None, bool]]:
    """`(step, kind, walk)` for each step of *instance* in Test Plan order: *kind* is the
    step's effective outcome counting the PR head's own (it decides `--supersede`), *walk*
    whether the step is walked: not when its outcome, the head's excluded, is ran or n/a, an
    owed one is walked again (R12)."""
    from fr.ops.gate import _head_exclusions
    from fr.ops.holds import gated_steps

    run = gate.target.run
    at_head, _ = _head_exclusions(gate, tree)
    every = gated_steps(tree.path, run, instance)
    mine = gated_steps(tree.path, run, instance, exclude=at_head)
    return [
        (step, kind, mine_kind != "discovery")
        for (step, kind), (_, mine_kind) in zip(every, mine, strict=True)
    ]


def _ask_step(gate: TesterGate, prompt: str) -> tuple[str, str]:
    try:
        return ask_answer(gate.prompt.ask, prompt, STEP_ANSWERS)
    except TooManyMisses as exc:
        raise StageFailed(str(exc)) from exc


def _walk_step(gate: TesterGate, tree: OpsTree, step: Any, kind: str | None) -> None:
    """R13: show the step, take its snapshots, wait for the operator, run its probes, ask
    one answer and record it. The probes are evidence the operator sees; the answer decides
    (R20)."""
    started = gate.tester.start(step.n)
    mine = gate.probes_of(step)
    gate.say(f"Test Plan step {step.n} ({gate.instance}): {strip_control(step.text)}")
    gate.say(f"  started {started}" + (f"; rows {', '.join(step.rows)}" if step.rows else ""))
    results: list[step_probes.ProbeResult] = []
    if mine and gate.may_run_probes(tree):
        for line in step_probes.take_snapshots(mine, tree.path, gate.tester, step.n, started):
            gate.say(line)
        if not gate.prompt.confirm(
            f"Do step {step.n} now. Confirm when it is done (its probes run then):"
        ):
            raise Stopped
        if gate.may_run_probes(tree):  # the operator acted meanwhile: check again
            results = step_probes.run_probes(mine, tree.path, gate.tester, step.n, started)
            step_probes.show(results, gate.say)
    prompt = (
        f"Walk step {step.n}, then answer `ran <evidence>`, `dev <deviation>`, "
        "`fail <what>`, `owed <why>`, `na <reason>`, `retry` or `stop`:"
    )
    how, text = _ask_step(gate, prompt)
    while how == "retry":  # the step's probes run again
        if mine and gate.may_run_probes(tree):
            results = step_probes.run_probes(mine, tree.path, gate.tester, step.n, started)
            step_probes.show(results, gate.say)
        else:
            gate.say("  no probe to run for this step")
        how, text = _ask_step(gate, prompt)
    if how == "stop":
        raise Stopped
    if how == "dev":
        how, text = "ran", f"deviation: {text}"
    elif how == "fail":
        how, text = "owed", f"FAILED: {text}"
    _record_outcome(gate, tree, step, kind, how, step_probes.with_probes(how, text, results))


def walk_steps(gate: TesterGate, tree: OpsTree, instance: str) -> int:
    """Walk the instance's steps that are not recorded; the number walked."""
    steps = _steps(gate, tree, instance)
    named = [s for s, _, walk in steps if walk and s.probes]
    if named and not gate.probes_granted(tree, named):
        gate.say("  the probes of steps " + ", ".join(str(s.n) for s in named) +
                 " do not run; the steps are walked without them")  # fmt: skip
    walked = 0
    for step, kind, walk in steps:
        if not walk:
            continue
        _walk_step(gate, tree, step, kind)
        walked += 1
    return walked


# --------------------------------------------------------------- pass and publish


def _pass(gate: TesterGate, tree: OpsTree, instance: str) -> bool:
    """R15: with nothing of the instance owed, show the pass, confirm it and run it; False
    when something is owed or the operator declined."""
    t = gate.target
    owed = _owed_items(gate, tree, instance)
    if owed:
        gate.say(f"the {instance} gate still owes; no pass was run:")
        for item in owed:
            gate.say(f"  {item.line}")
        return False
    if f"gate:{instance}-passed" in gate.labels(fresh=True):
        gate.say(f"gate:{instance}-passed is already on PR #{t.pr}")
        return True
    notes = (
        f"Tester gate of run {t.run.run}: steps and rows of {instance} recorded on "
        f"{gate.evidence_where}"
    )
    argv = ["gate", "pass", "--repo", t.repo, "--pr", str(t.pr), "--gate", instance, "--run",
            t.run.run, "--notes", notes]  # fmt: skip
    shown = f"fr gate pass --gate {instance} --run {t.run.run} --notes {shlex.quote(notes)}"
    gate.say(f"every step and row of {instance} is recorded: {shown}")
    if not gate.prompt.confirm(f"Pass {instance} with `{shown}`?"):
        gate.say("not confirmed; nothing passed")
        return False
    code, out = tree.fr([*argv, "--yes"])
    if out.strip():
        gate.say(out.rstrip())
    if code != 0:
        raise StageFailed(
            f"`fr gate pass --gate {instance}` exited {code}", code=2 if code == 2 else 1
        )
    gate.passed_here.add(instance)
    return True


def _publish(gate: TesterGate, tree: OpsTree, instance: str) -> GateResult:
    """R16: commit, push with the shared lease, and when this is the last held instance
    archive first and open or refresh the housekeeping PR; a walker that is not last opens
    none and names the next walker. A held archive pushes the evidence, opens no PR and
    leaves the instance unfinished, so a rerun archives again (exit 1)."""
    from fr.verification.labels import walker_command

    t = gate.target
    rerun = f"{walker_command('tester', t.run.run)} --yes"
    remaining = [i for i in held_instances(gate, fresh=True) if i != instance]
    held: list[str] = []
    message = f"chore(tester): {t.slug} {instance} outcomes"
    co = ops_placement.artifact_checkout(gate)
    try:
        if co is not None:  # spec 2026-12-01-gate-blockers-shared R14: never the product
            placement_writes.commit_evidence(gate, tree, co, message)
        else:
            tree.commit_paths(["docs"], message)
        if remaining:
            push_branch(gate, tree)
        else:
            hk = Housekeeping(
                scope="tester",
                title=f"chore: Tester gate of {t.slug} (run {t.run.run})",
                who="The Tester gate",
                what="the step outcomes and row walks",
                rerun=rerun,
            )
            held = archive_and_publish(gate, tree, hk, open_when_held=False)
    except StageFailed:
        raise
    except Exception as exc:  # noqa: BLE001 — git's or the forge's own words
        raise StageFailed(f"cannot publish {gate.branch}: {exc}") from exc
    if held and co is not None:  # spec 2026-12-03 R9: each held step and its command
        why = (
            f"{instance} passed and its evidence is on the artifact branch, but the close-out "
            "is held, nothing recorded; record what it names, then re-run "
            f"`{rerun}`:\n" + "\n".join(f"  {line}" for line in held)
        )
        gate.say(why)
        return GateResult(False, (7,), failed=7, why=why, code=1)
    if held:
        why = (
            f"{instance} passed and pushed to {gate.evidence_where}, but the archive is held "
            f"({'; '.join(held)}); no housekeeping PR was opened. Clear the hold, then re-run "
            f"`{rerun}`: it archives and opens the PR"
        )
        gate.say(why)
        return GateResult(False, (7,), failed=7, why=why, code=1)
    gate.tester.mark_finished(instance)
    if remaining:
        command = walker_command(remaining[0], t.run.run)
        gate.say(f"{instance} passed and pushed to {gate.evidence_where}; {remaining[0]} is next")
        gate.say(f"next: {command}")
        return GateResult(True, (7,), handoff=command)
    if co is not None:
        gate.say(f"{instance} passed; the artifact branch holds its evidence")
    else:
        gate.say(f"{instance} passed; {gate.branch} is the run's housekeeping PR")
    return GateResult(True, (7,))


# ---------------------------------------------------------------------- the walk


def preview(gate: TesterGate) -> list[str]:
    """What `--yes` would do; reads, and changes nothing (R9). A read that fails is the
    walk's own refusal (`StageFailed`, exit 2)."""
    try:
        return _preview(gate)
    except WALK_ERRORS as exc:
        raise StageFailed(str(exc), code=2) from exc
    except FORGE_ERRORS as exc:
        raise StageFailed(f"the forge refused: {exc}", code=2) from exc


def _outcome_words(gate: TesterGate, tree: OpsTree | None, instance: str) -> list[str]:
    """Each step of *instance* with its outcome, judged head-free as the walk judges it (R12);
    without a workspace and a head to exclude, the outcomes are said to be not yet judged."""
    from fr.ops.gate import _head_exclusions
    from fr.ops.holds import gated_steps
    from fr.triage.gitseam import GitError

    run = gate.target.run
    if tree is None:
        steps = gated_steps(gate.root, run, instance)
        return [f"  step {s.n}: {s.text}  [outcome: not judged until the workspace is up]"
                for s, _ in steps]  # fmt: skip
    try:
        at_head, _ = _head_exclusions(gate, tree)
    except (StageFailed, GitError) as exc:
        why = getattr(exc, "why", str(exc))
        return [f"  (outcomes not judged: {why})"]
    out = []
    for step, kind in gated_steps(tree.path, run, instance, exclude=at_head):
        word = {"discovery": "recorded (ran or n/a)", "owed": "owed, walked again"}.get(
            kind or "", "none"
        )
        out.append(f"  step {step.n}: {step.text}  [outcome: {word}]")
    return out


def _preview(gate: TesterGate) -> list[str]:
    from fr.gates import ordered_instances
    from fr.labels import passed_gates

    t = gate.target
    lines = [f"Tester gate of run {t.run.run}: PR #{t.pr} of {t.repo}, evidence branch "
             f"{gate.branch}"]  # fmt: skip
    labels = gate.labels(fresh=True)
    held = held_instances(gate)
    waiting = sorted(gate.tester.passed() - gate.tester.finished() - set(held))
    for inst in ordered_instances({*held, *passed_gates(labels)}, _envs(gate)):
        lines.append(f"  {inst}: {'held' if inst in held else 'passed'}")
    for inst in waiting:
        lines.append(f"  {inst}: passed here, not published yet; --yes publishes it")
    nxt = next((i for i in held if _is_tester(i)), None)
    if nxt is None:
        if not waiting:
            lines.append("no tester instance is held; there is nothing to walk")
        lines.append("nothing done; re-run with --yes to act")
        return lines
    tree = gate.host.workspace(gate.branch)
    lines.append(f"next tester instance: {nxt}")
    lines += _outcome_words(gate, tree, nxt)
    earlier = held[: held.index(nxt)]
    if earlier:
        lines.append(f"{earlier[0]} is held first: --yes would refuse until it is walked")
    lines.append(
        f"--yes would verify the merge, "
        f"{'reuse' if tree is not None else 'bring up or reuse'} {gate.branch}, walk the "
        f"steps above, ask the rows, pass {nxt} and publish {gate.branch}"
    )
    lines.append("nothing done; re-run with --yes to act")
    return lines


def _run(gate: TesterGate) -> GateResult:
    """The walk; under quiet and stealth it starts only on a clean feature root and leaves
    what it recorded committed through the placement however it ends (R14). Under stealth
    a devcontainer workspace is refused first (R13a)."""
    if (why := ops_placement.stealth_devcontainer_refusal(gate.target, gate.branch)) is not None:
        raise StageFailed(why, code=2)
    co = ops_placement.artifact_checkout(gate)
    if co is None:
        return _walk(gate)
    placement_writes.require_clean(co)
    try:
        return _walk(gate)
    finally:
        placement_writes.keep_partial(
            gate, f"chore(tester): {gate.target.slug} outcomes recorded so far"
        )


def _walk(gate: TesterGate) -> GateResult:
    t = gate.target
    code, _ = gate.host.fr(["isolation", "verify-merge", "--repo", str(t.primary), "--branch",
                            t.feature, "--default-branch", gate.default])  # fmt: skip
    if code != 0:
        raise StageFailed(
            f"`fr isolation verify-merge --branch {t.feature}` exited {code}: PR #{t.pr} is not "
            "verified merged",
            code=2,
        )
    record_pin(gate)
    gate.host.fetch(t.feature)
    _ensure_head(gate)
    instance = pick_instance(gate)
    gate.instance = instance
    tree = workspace(gate)
    if instance not in gate.tester.passed():
        walk_steps(gate, tree, instance)
        _ask_rows(gate, tree, instance, WALKED_BY)
        if not _pass(gate, tree, instance):
            return GateResult(False, (4, 5), failed=6, why="owed or not confirmed", code=1)
        gate.tester.mark_passed(instance)
    return _publish(gate, tree, instance)


def run(gate: TesterGate) -> GateResult:
    """The walk: stop at the first refusal or owed item, name it, and exit 0 done or handed
    off, 1 a stopped or unfinished walk, 2 a refusal."""
    from fr.triage.gitseam import GitError

    try:
        return _run(gate)
    except Stopped:
        gate.say("stopped; nothing more was recorded")
        return GateResult(False, (), failed=4, why="stopped", code=1)
    except StageFailed as exc:
        gate.say(exc.why)
        return GateResult(False, (), failed=4, why=exc.why, code=exc.code)
    except WALK_ERRORS as exc:
        gate.say(str(exc))
        return GateResult(False, (), failed=None, why=str(exc), code=2)
    except GitError as exc:
        why = f"git failed: {exc}"
        gate.say(why)
        return GateResult(False, (), failed=None, why=why, code=2)
    except FORGE_ERRORS as exc:  # a PR read the forge refused: named, never a traceback
        why = f"the forge refused: {exc}"
        gate.say(why)
        return GateResult(False, (), failed=None, why=why, code=2)
