"""`fr ops publish --run <id>`: a delivered run's ops, published again on its open PR (spec
2026-12-batch-premerge-ops-coverage R17-R20).

Every check runs before the first write, and a refusal writes nothing (R18). The writes go in
the order that leaves the PR held as early as it can be. A schema-2 run's obligations marker is
first: a pass names the obligations it was given for, so a new marker voids the old pass at once.
Then a pass that no longer covers what the run owes (R19) is withdrawn: the hold goes on, unless
it is on already, and the pass comes off. A schema-1 run has no marker, so until its pass is off
the PR reads as passed, a hold beside it or not. Last come the other labels, through
`fr.verification.labels`, the one writer of the gate labels and the marker. A write that fails
says what the PR reads as then, and the same command finishes the rest. A pass label is never
added, and a hold the run still owes is never removed.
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
    from fr.verification.lifecycle import Owed, Release

NOTHING = "nothing written"
PASSED_ELSEWHERE = (
    "publish on the machine where `fr ops gate` passed the run. If that machine or its record is "
    "gone, go through the ops-pre unit of `fr ops gate` again on this one: it asks for the proofs "
    "again, and its pass can then be judged here"
)
"""What to do where the evidence or the record of a pass is not on this machine."""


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


OpenWork = Callable[[Path, "RunState", str, int, Any, str], list[str]]
"""What is open before the merge although a pass is on the PR, for `(root, run, repo, PR, forge,
the head the pass was given for)`: `fr.commands.ops_gate_cmd.recorded_open`. Raises `StageFailed`
when it cannot be read."""


def publish(
    root: Path, run_id: str, forge_of: Callable[[Path], Any], open_work: OpenWork
) -> Published:
    """Publish run *run_id*'s ops again on its open PR, from the checkout at *root* (the
    feature's workspace); *forge_of* gives the forge client for a checkout, *open_work* reads
    the gate's evidence. Raises `PublishRefused` before any write for each refusal of R18 and
    R20."""
    from fr.labels import PRE_PASS_LABELS

    state = _checked_run(root, run_id)
    branch = _on_run_branch(root, state)
    source = _checked_ops(root, state)
    if (why := unpublished(*_ops_files(source), branch)) is not None:
        raise _refuse(why)
    exit_, owed = _exit(root, state)
    gh = forge_of(root)
    pr_ref = _pr_ref(state)
    repo, number, labels = _open_pr(root, state, pr_ref, gh, owed)
    passed = any(n in PRE_PASS_LABELS for n in labels)
    on_pr = _Markers(None, None)
    if passed or owed is not None:
        on_pr = _markers(gh, repo, number, state.run, owed)
    why = None
    if passed:
        why = _stale_pass(
            source,
            exit_,
            owed,
            on_pr,
            lambda head: open_work(root, state, repo, number, gh, head),
        )
    pr = (repo, number, labels)
    return _write(root, state, pr_ref, gh, pr, exit_, why, (on_pr.owed, owed))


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
    from fr.git import GitUnavailableError
    from fr.ops.coverage import CoverageError, coverage_message, refusals_off, run_coverage
    from fr.ops.load import OpsLoadError
    from fr.ops.source import SourceError, run_source
    from fr.run.followup import is_debug
    from fr.settings import SettingsError

    try:
        source = run_source(root, state.run, state=state)
        source.load()
    except (GitUnavailableError, SettingsError) as exc:
        raise _refuse(f"run {state.run}'s ops cannot be read: {exc}") from exc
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


def _on_run_branch(root: Path, state: RunState) -> str:
    """The branch the gate reads the run's ops from, which publishing compares them with: the
    artifact branch under quiet, the run's own under `repo`. There the checkout must be on it: a
    branch stacked on it, or the ops branch, holds ops the PR does not (R18)."""
    from fr.artifacts.paths import outside_repo
    from fr.placement.quiet import QUIET_BRANCH
    from fr.triage.gitseam import GitError, git

    if outside_repo(root) is not None:
        return QUIET_BRANCH
    try:
        here = git(["symbolic-ref", "--quiet", "--short", "HEAD"], root).strip()
    except GitError:
        here = "no branch"
    if here != state.branch:
        raise _refuse(
            f"{root} is on {here}, and the PR of run {state.run} holds the ops of {state.branch}: "
            f"make the change on {state.branch} and publish from its workspace "
            f"(`fr isolation up --branch {shlex.quote(state.branch)}` finds it or brings it up)"
        )
    return state.branch


def _ops_files(source: OpsSource) -> tuple[Path, list[str]]:
    """Where the run's ops are read from, as a directory and the pathspecs in it: the plan's
    `ops.yaml` and its phase files (their `# manual-operation` blocks), or the debug run's
    declaration. Never the plan's journal, where the DevOps stage records what it did."""
    from fr.ops.load import OPS_FILE

    if source.plan_dir is not None:
        return source.plan_dir, [OPS_FILE, "[0-9][0-9].yaml"]
    assert source.carrier is not None  # a run source names its plan or its declaration
    return source.carrier.parent, [source.carrier.name]


def unpublished(folder: Path, specs: Sequence[str], branch: str) -> str | None:
    """Why the ops that *specs* name in *folder* are not where the gate reads them, or None: a
    change not committed in that checkout, a checkout that is not on *branch*, or one whose ops
    differ from *branch* at `origin` (read afresh). The gate reads the pushed branch, and the
    marker names the digest of what it will read."""
    from fr.triage.gitseam import GitError, git, git_ok

    ref, remote = f"refs/heads/{branch}", f"refs/remotes/origin/{branch}"
    try:
        top = Path(git(["rev-parse", "--show-toplevel"], folder).strip())
        here = git(["rev-parse", "--abbrev-ref", "HEAD"], folder).strip()
        # an ignored file is in no commit, and a plain status is silent about it
        changed = git(["status", "--porcelain", "--untracked-files=all", "--ignored", "--",
                       *specs], folder)  # fmt: skip
    except (GitError, OSError) as exc:
        return f"cannot tell whether the ops in {folder} are committed: {exc}"
    if here != branch:
        return f"{top}, which holds the ops, is on {here}, not on {branch}: check {branch} out"
    if changed.strip():
        files = ", ".join(line.split(maxsplit=1)[-1] for line in changed.splitlines())
        return f"{files}: not committed in {top}; commit, then push"
    push, merge = _remote_commands(top, branch)
    try:
        if not git(["ls-remote", "origin", ref], top).strip():
            return f"{branch} is not on origin, so the gate cannot read the ops: push it ({push})"
        git(["fetch", "--quiet", "origin", f"+{ref}:{remote}"], top)
        if git_ok(["diff", "--quiet", remote, "--", *specs], folder):
            return None
        counts = git(["rev-list", "--left-right", "--count", f"{remote}...HEAD"], top).split()
    except GitError as exc:
        return f"cannot compare the ops with origin/{branch}: {exc}"
    behind, ahead = (int(n) for n in counts)
    if not behind:
        return f"the ops are committed but not pushed to origin/{branch}: push ({push})"
    if not ahead:
        pull = f"git -C {shlex.quote(str(top))} pull --ff-only origin {shlex.quote(branch)}"
        return f"{top} is behind origin/{branch}, whose ops are others: pull (`{pull}`)"
    return (
        f"{top} and origin/{branch} each hold commits the other lacks, and their ops differ: "
        f"bring them together ({merge}), then push ({push})"
    )


def _remote_commands(top: Path, branch: str) -> tuple[str, str]:
    """The push that publishes *branch*, and the pull that joins it with what others pushed: `fr
    push` and a merge for a run's feature branch, which keep the repo's git policy and the
    branch's own merges; a plain push and a rebase for the artifact branch, which fr's records
    go to."""
    from fr.artifacts.paths import outside_repo

    at, name = f"git -C {shlex.quote(str(top))}", shlex.quote(branch)
    if outside_repo(top) is None:
        return f"`fr push` in {top}", f"`{at} pull --no-rebase --no-edit origin {name}`"
    return f"`{at} push origin {name}`", f"`{at} pull --rebase origin {name}`"


def _exit(root: Path, state: RunState) -> tuple[Exit, Owed | None]:
    """The run's exit and the obligations it publishes; either unread refuses (R18)."""
    from fr.acceptance.model import AcceptanceError
    from fr.git import GitUnavailableError
    from fr.settings import SettingsError
    from fr.verification.exit import run_exit
    from fr.verification.lifecycle import run_owed
    from fr.verification.spec_section import SectionError

    try:
        exit_ = run_exit(root, state)
    except (SectionError, AcceptanceError, GitUnavailableError, SettingsError, OSError,
            ValueError) as exc:  # fmt: skip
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
    from fr.artifacts.paths import outside_repo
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
    if outside_repo(root) is None and view.get("head_ref") != state.branch:
        raise _refuse(
            f"PR #{number} is of the branch {view.get('head_ref') or 'unknown'}, not of "
            f"{state.branch}, where the ops of run {state.run} are"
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


@dataclass(frozen=True)
class _Markers:
    """What the PR's trusted comments say of the run now: the obligations published for it, and
    the `ops-pre` pass marker that counts for it (a schema-2 run's own, else the last one)."""

    owed: Owed | None
    release: Release | None


def _markers(gh: Any, repo: str, number: int, run: str, owed: Owed | None) -> _Markers:
    """The run's markers on the PR (*owed* None for a schema-1 run, which publishes none).
    A comment whose author's permission cannot be read is unknown, never "no marker": refused,
    as every failed read is."""
    from fr.hostclient import FORGE_ERRORS
    from fr.triage.approval import read_lifecycle_markers, read_release_marker
    from fr.triage.label_trust import Trust, TrustReader, Unread, author_trusted
    from fr.verification.lifecycle import ObligationsUnknownError, Release

    reader = TrustReader(gh, repo)

    def writer(login: str) -> Trust:
        verdict = author_trusted(reader, login)
        if isinstance(verdict, Unread):
            raise _refuse(f"PR #{number}: who wrote its markers is not known: {verdict.why}")
        return verdict

    try:
        comments = gh.list_issue_comments(repo, number)
        if owed is None:
            found = read_release_marker(comments, writer)
            return _Markers(None, Release(*found) if found is not None else None)
        life = read_lifecycle_markers(comments, writer, lambda name: owed if name == run else None)
    except ObligationsUnknownError as exc:
        raise _refuse(f"PR #{number}: {exc}") from exc
    except FORGE_ERRORS as exc:
        raise _refuse(f"cannot read the comments of PR #{number}: {exc}") from exc
    mine = [r for r in life.releases if r.run == run]
    return _Markers(life.owed.get(run), mine[-1] if mine else None)


def _stale_pass(
    source: OpsSource,
    exit_: Exit,
    owed: Owed | None,
    on_pr: _Markers,
    open_work: Callable[[str], list[str]],
) -> str | None:
    """Why the `ops-pre` pass on the PR no longer covers what the run owes (R19), or None. First
    what the PR tells on any machine: a schema-2 pass names the obligations it was given for; a
    schema-1 pass names only a head, and under `repo` that head holds its ops. Then *open_work*
    says what is open since the head the pass names. A pass with no marker names none, and what
    is not known refuses: the pass may be good."""
    from fr.gates import PRE_MERGE_GATE
    from fr.ops.gate import StageFailed

    if owed is not None and on_pr.owed is not None and on_pr.owed != owed:
        return f"its obligations changed (digest {on_pr.owed.digest} -> {owed.digest})"
    if PRE_MERGE_GATE not in exit_.gates:
        return None
    given = on_pr.release
    if given is None:
        raise _refuse(
            "the PR has the ops-pre pass label and no marker of that pass by an account with write "
            f"access, so what it was given for is not known: {PASSED_ELSEWHERE}"
        )
    if owed is not None:
        if given.digest != owed.digest:
            return f"it was not given for these obligations (digest {owed.digest})"
    elif not _same_ops_at(source, given.head):
        return f"the ops changed since the head it was given for ({given.head[:12]})"
    try:
        left = open_work(given.head)
    except StageFailed as exc:
        raise _refuse(f"whether the pre-merge ops are closed cannot be read: {exc.why}") from exc
    return f"pre-merge work is open: {'; '.join(left)}" if left else None


def _same_ops_at(source: OpsSource, head: str) -> bool:
    """Whether the ops at the PR head *head* are the ones here: under `repo` they are files of
    the PR. Under quiet no PR head holds them, so it tells no difference: the record of the
    machine that passed the run does (`fr.commands.ops_gate_cmd.recorded_open`). A head that is
    not here refuses."""
    from fr.artifacts.paths import outside_repo
    from fr.triage.gitseam import GitError, git, git_ok

    folder, specs = _ops_files(source)
    if outside_repo(source.root) is not None:
        return True
    try:
        found = ["rev-parse", "--verify", "--quiet", "--end-of-options", f"{head}^{{commit}}"]
        sha = git(found, folder).strip()
        return git_ok(["diff", "--quiet", "--end-of-options", sha, "--", *specs], folder)
    except GitError as exc:
        raise _refuse(
            f"the PR head {head[:12]} that the pass was given for cannot be read here: "
            f"{PASSED_ELSEWHERE}"
        ) from exc


# --- the writes -----------------------------------------------------------------------


def _write(
    root: Path,
    state: RunState,
    pr_ref: str | None,
    gh: Any,
    pr: tuple[str, int, list[str]],
    exit_: Exit,
    withdrawn: str | None,
    digests: tuple[Owed | None, Owed | None],
) -> Published:
    """The marker, the stale pass withdrawn (R19), then the labels of the run's exit, in the
    order the module names."""
    from fr.gates import PRE_MERGE_GATE
    from fr.ghclient import HostRefusedError
    from fr.hostclient import FORGE_ERRORS
    from fr.labels import PRE_PASS_LABELS, gate_label
    from fr.verification.labels import LabelSyncError, publish_obligations, sync_exit_labels

    failed: tuple[type[Exception], ...] = (LabelSyncError, HostRefusedError, *FORGE_ERRORS)

    repo, number, labels = pr
    before, owed = digests
    added: list[str] = []
    removed: list[str] = []
    try:
        if owed is not None:
            publish_obligations(root, state, exit_.gates, gh, repo, number)
        if withdrawn is not None:
            hold = gate_label(PRE_MERGE_GATE)
            if PRE_MERGE_GATE in exit_.gates and hold.name not in labels:
                gh.ensure_labels(repo, [hold])
                gh.edit_pr_labels(repo, number, add=frozenset({hold.name}), remove=frozenset())
                added.append(hold.name)
            passes = [n for n in labels if n in PRE_PASS_LABELS]
            gh.edit_pr_labels(repo, number, add=frozenset(), remove=frozenset(passes))
            removed += passes
        outcome = sync_exit_labels(root, state, pr_ref, client=gh, keep_passed=True)
        unsynced = outcome.warning or outcome.off or (outcome.unknown and "unknown exit")
    except failed as exc:
        raise _half_done(gh, repo, number, state.run, owed, str(exc)) from exc
    if unsynced:
        raise _half_done(gh, repo, number, state.run, owed, str(unsynced))
    return Published(
        repo,
        number,
        tuple(dict.fromkeys([*added, *outcome.added])),
        tuple(dict.fromkeys([*removed, *outcome.removed])),
        before.digest if before is not None else None,
        owed.digest if owed is not None else None,
        withdrawn,
    )


def _half_done(
    gh: Any, repo: str, number: int, run: str, owed: Owed | None, why: str
) -> PublishRefused:
    """A write that failed: what the PR reads as now, by the readers of its labels and markers,
    and that the same command finishes it."""
    from fr.labels import pre_merge_held

    try:
        labels = gh.pr_view(repo, number)["labels"]
        if labels is None:
            raise ValueError("no labels read")
        held = bool(pre_merge_held(labels))
        if not held and owed is not None:
            now = _markers(gh, repo, number, run, owed)
            held = (
                now.owed is not None
                and now.owed.pre
                and (now.release is None or now.release.digest != now.owed.digest)
            )
        reads = "held before its merge" if held else "passed: nothing holds its merge"
    except Exception:  # noqa: BLE001 — the forge just failed; what it holds is then unknown
        reads = "unknown: it cannot be read"
    return PublishRefused(
        f"the PR's labels or marker could not all be written: {why}. PR #{number} now reads as "
        f"{reads}. Run `fr ops publish --run {run}` again to finish"
    )
