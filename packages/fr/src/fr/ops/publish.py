"""`fr ops publish --run <id>`: a delivered run's ops, published again on its open PR (spec
2026-12-batch-premerge-ops-coverage R17-R20).

Every check runs before the first write, and a refusal writes nothing (R18). Then, when the
`ops-pre` pass on the PR no longer covers what the run owes (R19), the hold goes on and the
pass comes off, in that order, so a failure between leaves the PR held. Last,
`fr.verification.labels.sync_exit_labels`, the one writer of the gate labels and the
obligations marker, brings them to the run's exit. A pass label is never added, and a hold the
run still owes is never removed.
"""

from __future__ import annotations

import shlex
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fr.ops.source import OpsSource
    from fr.run.model import RunState
    from fr.verification.exit import Exit
    from fr.verification.lifecycle import Owed

NOTHING = "nothing written"


class PublishRefused(Exception):  # noqa: N818 — a refusal, not a fault
    """`fr ops publish` refused; *why* says why and what clears it."""

    def __init__(self, why: str) -> None:
        super().__init__(why)
        self.why = why


@dataclass(frozen=True)
class Published:
    """What `publish` changed on PR *pr* of *repo*: the labels it added and removed, the
    run's obligations digest before and after (None for a run that publishes none), and why
    the `ops-pre` pass was withdrawn, when it was."""

    repo: str
    pr: int
    added: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()
    before: str | None = None
    after: str | None = None
    withdrawn: str | None = None

    def lines(self, run: str) -> list[str]:
        out = [f"fr ops publish: run {run}, PR #{self.pr} of {self.repo}"]
        if self.withdrawn is not None:
            out.append(f"  the ops-pre pass no longer covers the run: {self.withdrawn}")
        out.append(f"  labels added: {', '.join(self.added) or 'none'}")
        out.append(f"  labels removed: {', '.join(self.removed) or 'none'}")
        if self.after is None:
            out.append("  obligations: none (the run's workflow publishes no marker)")
        elif self.before == self.after:
            out.append(f"  obligations: unchanged, digest {self.after}")
        else:
            out.append(f"  obligations: digest {self.before or 'none'} -> {self.after}")
        if not (self.added or self.removed) and self.before == self.after:
            out.append(f"  nothing changed: {NOTHING}")
        return out


def _refuse(why: str) -> PublishRefused:
    return PublishRefused(f"{why}; {NOTHING}")


def publish(root: Path, run_id: str, forge_of: Callable[[Path], Any]) -> Published:
    """Publish run *run_id*'s ops again on its open PR, from the checkout at *root* (the
    feature's workspace); *forge_of* gives the forge client for a checkout. Raises
    `PublishRefused` before any write for each refusal of R18 and R20."""
    from fr.labels import PRE_PASS_LABELS

    state = _checked_run(root, run_id)
    source = _checked_ops(root, state)
    if (why := unpublished(_ops_paths(source))) is not None:
        raise _refuse(why)
    exit_, owed = _exit(root, state)
    gh = forge_of(root)
    pr_ref = _pr_ref(state)
    repo, number, labels = _open_pr(root, state, pr_ref, gh, owed)
    before = _published(gh, repo, number, state.run, owed)
    passes = [n for n in labels if n in PRE_PASS_LABELS]
    why = _stale_pass(root, state, owed, before) if passes else None
    return _write(root, state, pr_ref, gh, (repo, number), exit_, passes, why, (before, owed))


# --- the checks -----------------------------------------------------------------------


def _checked_run(root: Path, run_id: str) -> RunState:
    """The run, once the repo lets anything be published: not stealth, PR labels and gates
    on, the run's `deliver` done with a PR recorded. Nothing else is read before."""
    from fr.placement.forge_guard import in_stealth
    from fr.run.cursors import RunLookupError, find_run
    from fr.settings import SettingsError, disabled, disabled_because, ledger_block

    if in_stealth(root):
        raise _refuse(
            f"run {run_id} is under the stealth placement: its target's PR takes no fr labels "
            "and no comments, so nothing can be published there"
        )
    try:
        off = ledger_block(root, "labels")
        gates_off = disabled(root, "gates")
    except SettingsError as exc:
        raise _refuse(f"the repo's settings cannot be read: {exc}") from exc
    if off is not None:
        raise _refuse(f"{off}: fr writes no gate labels on a PR here")
    if gates_off:
        raise _refuse(disabled_because("gates", "no gate holds a PR here"))
    try:
        state = find_run(root, run_id)
    except RunLookupError as exc:
        raise _refuse(f"{exc}; run it from the feature's workspace") from exc
    deliver = state.steps.get("deliver")
    if deliver is None or deliver.state != "done":
        raise _refuse(
            f"run {run_id}'s deliver step is not done: delivering publishes the ops, and "
            "`fr ops publish` is for ops that change after that"
        )
    if _pr_ref(state) is None:
        raise _refuse(f"run {run_id} recorded no PR: deliver it first")
    return state


def _pr_ref(state: RunState) -> str | None:
    emitted = {k: v for r in state.steps.values() for k, v in (r.emitted or {}).items()}
    return emitted.get("pr") or state.pr


def _checked_ops(root: Path, state: RunState) -> OpsSource:
    """The run's op source, once its ops read and pass what self-review asks of them: the
    rows a person walks before the merge (R3, R6, R12) and the plan's op checks. A debug
    run's declaration must be the one its review covered (R20)."""
    from fr.ops.coverage import CoverageError, coverage_message, refusals_off, run_coverage
    from fr.ops.load import OpsLoadError
    from fr.ops.source import SourceError, run_source
    from fr.run.followup import is_debug

    try:
        source = run_source(root, state.run, state=state)
        source.load()
    except (SourceError, OpsLoadError, ValueError, OSError) as exc:
        if is_debug(state):
            raise _refuse(
                f"run {state.run}'s ops cannot be published: {exc}. A debug run's changed "
                f"declaration is reviewed again: run `fr run reshape {state.run} --reopen-debug "
                "--yes`, then review and deliver it again"
            ) from exc
        raise _refuse(f"run {state.run}'s ops cannot be read: {exc}") from exc
    if not refusals_off(root):
        try:
            found = run_coverage(root, state)
            message = coverage_message(found) if found is not None else None
        except CoverageError as exc:
            message = f"the pre-merge rows cannot be checked: {exc}"
        if message is not None:
            raise _refuse(message)
    if source.plan_dir is not None:
        errors = _plan_errors(source.plan_dir)
        if errors:
            shown = source.selector.removeprefix("--plan ")
            raise _refuse(
                f"the ops do not pass `fr plan self-review {shlex.quote(shown)}`: "
                + "; ".join(errors)
            )
    return source


def _plan_errors(plan_dir: Path) -> list[str]:
    """The errors self-review gives the plan's ops themselves: they load at a floored
    `fr_version`, no Test Plan step points at a missing op, no op keeps the stub's `check:
    TODO`, each op's environment is declared, no `apply:` only prints. The rows they cover
    are `fr.ops.coverage`'s, read once before."""
    from fr import parse
    from fr.parser import PlanSchemaError
    from fr.plan_review.checks import (
        _ops_env_issues,
        _ops_floor_issues,
        _ops_gap_issues,
        _ops_print_only_issues,
    )
    from fr.settings import SettingsError

    try:
        plan = parse(plan_dir)
    except (PlanSchemaError, SettingsError, ValueError, OSError) as exc:
        return [f"the plan cannot be read: {exc}"]
    checks = (_ops_floor_issues, _ops_gap_issues, _ops_env_issues, _ops_print_only_issues)
    return [i.message for check in checks for i in check(plan) if i.severity == "error"]


def _ops_paths(source: OpsSource) -> list[Path]:
    """The files the run's ops are read from: the plan's `ops.yaml` and its phase files (their
    `# manual-operation` blocks), or the debug run's declaration. Never the plan's journal,
    where the DevOps stage records what it did."""
    from fr.ops.load import OPS_FILE, _phase_files

    if source.plan_dir is not None:
        return [source.plan_dir / OPS_FILE, *_phase_files(source.plan_dir)]
    assert source.carrier is not None  # a run source names its plan or its declaration
    return [source.carrier]


def unpublished(paths: Sequence[Path]) -> str | None:
    """Why the ops in *paths* (files of one checkout) are not where the gate reads them, or
    None: a change not committed in that checkout, or a commit that is not on its branch at
    `origin` (fetched first). The gate reads the pushed branch, and the marker names the
    digest of what it will read."""
    from fr.triage.gitseam import GitError, git, git_ok

    try:
        top = Path(git(["rev-parse", "--show-toplevel"], paths[0].parent).strip())
        rels = [p.parent.resolve().relative_to(top.resolve()).joinpath(p.name).as_posix()
                for p in paths]  # fmt: skip
        changed = git(["status", "--porcelain", "--untracked-files=all", "--", *rels], top)
        branch = git(["symbolic-ref", "--quiet", "--short", "HEAD"], top).strip()
    except (GitError, ValueError, OSError) as exc:
        return f"cannot tell whether the ops in {paths[0].parent} are committed: {exc}"
    if changed.strip():
        files = ", ".join(line.split(maxsplit=1)[-1] for line in changed.splitlines())
        return f"{files}: not committed in {top}; commit, then push"
    push = _push_command(top, branch)
    try:
        git(["fetch", "--quiet", "origin", "--end-of-options", branch], top)
    except GitError:
        return f"{branch} is not on origin, so the gate cannot read the ops: push it ({push})"
    if not git_ok(["diff", "--quiet", f"refs/remotes/origin/{branch}", "--", *rels], top):
        return f"the ops are committed but not pushed to origin/{branch}: push ({push})"
    return None


def _push_command(top: Path, branch: str) -> str:
    """The push that publishes *branch*: `fr push` for a run's feature branch, which keeps the
    repo's git policy; a plain push of the artifact branch, which fr's records go to."""
    from fr.artifacts.paths import outside_repo

    if outside_repo(top) is None:
        return f"`fr push` in {top}"
    return f"`git -C {shlex.quote(str(top))} push origin {shlex.quote(branch)}`"


def _exit(root: Path, state: RunState) -> tuple[Exit, Owed | None]:
    """The run's exit and the obligations it publishes; either unread refuses (R18)."""
    from fr.acceptance.model import AcceptanceError
    from fr.settings import SettingsError
    from fr.verification.exit import run_exit
    from fr.verification.lifecycle import run_owed
    from fr.verification.spec_section import SectionError

    try:
        exit_ = run_exit(root, state)
    except (SectionError, AcceptanceError, OSError, ValueError) as exc:
        raise _refuse(f"the exit of run {state.run} cannot be read: {exc}") from exc
    if exit_.remap_problem:
        raise _refuse(
            f"the gate remap is unreadable, so the exit is not known: {exit_.remap_problem}"
        )
    try:
        owed = run_owed(root, state, exit_.gates)
    except (ValueError, OSError, SettingsError) as exc:
        raise _refuse(f"the obligations of run {state.run} cannot be read: {exc}") from exc
    return exit_, owed


def _open_pr(
    root: Path, state: RunState, pr_ref: str | None, gh: Any, owed: Owed | None
) -> tuple[str, int, list[str]]:
    """`(repo, number, labels)` of the run's PR, once it is open, its labels read and the forge
    can label it, and the marker can be written where the run owes something."""
    from fr.ghclient import UnsupportedForgeOperation, require_supported
    from fr.hostclient import FORGE_ERRORS
    from fr.settings import ledger_block
    from fr.verification.labels import LabelSyncError, pr_target

    unread: tuple[type[Exception], ...] = (LabelSyncError, *FORGE_ERRORS)
    try:
        repo, number = pr_target(root, state, pr_ref, gh)
        require_supported(gh, "edit_pr_labels")
        view = gh.pr_view(repo, number)
    except UnsupportedForgeOperation as exc:
        raise _refuse(f"this forge cannot label a PR ({exc})") from exc
    except unread as exc:
        raise _refuse(f"cannot read the PR of run {state.run}: {exc}") from exc
    status = str(view.get("state") or "")
    if status != "OPEN":
        raise _refuse(
            f"PR #{number} is {status or 'UNKNOWN'}, not open: ops change on an open PR only"
        )
    labels = view.get("labels")
    if labels is None:
        raise _refuse(f"the labels of PR #{number} cannot be read")
    if owed is not None and (owed.pre or owed.post) and (off := ledger_block(root, "comments")):
        raise _refuse(
            f"run {state.run} owes {_owes(owed)}, and {off}: its marker cannot be written"
        )
    return repo, number, [str(n) for n in labels]


def _owes(owed: Owed) -> str:
    return ", ".join(("ops-pre",) * owed.pre + owed.post) or "nothing"


def _published(gh: Any, repo: str, number: int, run: str, owed: Owed | None) -> Owed | None:
    """The run's obligations as the PR publishes them now, from a trusted marker; None for a
    run that publishes none, or a PR with no marker of it. Unknown refuses."""
    from fr.hostclient import FORGE_ERRORS
    from fr.triage.approval import marker_writer, read_lifecycle_markers
    from fr.triage.label_trust import TrustReader
    from fr.verification.lifecycle import ObligationsUnknownError

    if owed is None:
        return None
    try:
        comments = gh.list_issue_comments(repo, number)
        life = read_lifecycle_markers(
            comments,
            marker_writer(TrustReader(gh, repo)),
            lambda name: owed if name == run else None,
        )
    except ObligationsUnknownError as exc:
        raise _refuse(f"PR #{number}: {exc}") from exc
    except FORGE_ERRORS as exc:
        raise _refuse(f"cannot read the comments of PR #{number}: {exc}") from exc
    return life.owed.get(run)


def _stale_pass(root: Path, state: RunState, owed: Owed | None, before: Owed | None) -> str | None:
    """Why the `ops-pre` pass on the PR no longer covers what the run owes (R19), or None:
    the published obligations differ from the run's, or a pre-merge op or a row it names is
    open. Unknown refuses."""
    from fr.acceptance.model import AcceptanceError
    from fr.ops.holds import pre_merge_op_items, pre_merge_row_items
    from fr.ops.load import OpsLoadError
    from fr.settings import SettingsError

    if owed is not None and before is not None and before != owed:
        return f"its obligations changed (digest {before.digest} -> {owed.digest})"
    try:
        items = [*pre_merge_op_items(root, state), *pre_merge_row_items(root, state)]
    except (AcceptanceError, OpsLoadError, SettingsError, OSError) as exc:
        raise _refuse(f"whether the pre-merge ops are closed cannot be read: {exc}") from exc
    left = [i.line for i in items if not i.discharged]
    return f"pre-merge work is open: {'; '.join(left)}" if left else None


# --- the writes -----------------------------------------------------------------------


def _write(
    root: Path,
    state: RunState,
    pr_ref: str | None,
    gh: Any,
    target: tuple[str, int],
    exit_: Exit,
    passes: Sequence[str],
    withdrawn: str | None,
    digests: tuple[Owed | None, Owed | None],
) -> Published:
    """The hold, then the pass off (R19), then the labels and marker of the run's exit."""
    from fr.gates import PRE_MERGE_GATE
    from fr.ghclient import HostRefusedError
    from fr.hostclient import FORGE_ERRORS
    from fr.labels import gate_label
    from fr.verification.labels import LabelSyncError, sync_exit_labels

    failed: tuple[type[Exception], ...] = (LabelSyncError, HostRefusedError, *FORGE_ERRORS)

    repo, number = target
    added: list[str] = []
    removed: list[str] = []
    try:
        if withdrawn is not None:
            hold = gate_label(PRE_MERGE_GATE)
            if PRE_MERGE_GATE in exit_.gates:  # first, so a failure after leaves it held
                gh.ensure_labels(repo, [hold])
                gh.edit_pr_labels(repo, number, add=frozenset({hold.name}), remove=frozenset())
                added.append(hold.name)
            gh.edit_pr_labels(repo, number, add=frozenset(), remove=frozenset(passes))
            removed += passes
        outcome = sync_exit_labels(root, state, pr_ref, client=gh, keep_passed=True)
    except failed as exc:
        done = f" after it removed {', '.join(removed)}, so the PR stays held" if removed else ""
        raise PublishRefused(
            f"the PR's labels or marker could not be written{done}: {exc}"
        ) from exc
    if outcome.unknown or outcome.warning or outcome.off:
        raise PublishRefused(
            f"the PR's labels were not synced: {outcome.warning or outcome.off or 'unknown exit'}"
        )
    before, owed = digests
    return Published(
        repo,
        number,
        tuple(dict.fromkeys([*added, *(n for n in outcome.added if n not in added)])),
        tuple(dict.fromkeys([*removed, *outcome.removed])),
        before.digest if before is not None else None,
        owed.digest if owed is not None else None,
        withdrawn,
    )
