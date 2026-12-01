"""The DevOps and tester stages under quiet and stealth (spec 2026-12-01-gate-blockers-shared
R7, R8, R11-R13): finding the run in the artifact space, the `fr isolation up` arguments that
make the stage's workspace act for the run's feature, and the artifact pin: the artifact
branch's commit whose evidence counts for nothing inside the stages.

Kept apart from `fr.ops.gate`, which only calls in here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn

from fr.artifacts import paths

if TYPE_CHECKING:
    from collections.abc import Callable

    from fr.ops.gate import Gate, GateTarget
    from fr.placement.stealth import StealthRef
    from fr.run.model import RunState

_STEALTH_HINT = (
    "; a run kept under placement stealth is found with --stealth <repo>@<branch> "
    "(its tracking repo and branch)"
)


@dataclass(frozen=True)
class Located:
    """Where a run's cursor was found, and the feature the stage works for."""

    path: Path
    state: RunState
    placement: str  # repo | quiet | stealth
    feature_id: str | None  # None under repo
    feature_branch: str  # the branch the feature's OWNER names (the run's branch under repo)
    stealth_ref: StealthRef | None = None
    feature_root: Path | None = None  # `<space>/features/<id>`; None under repo


def _parse(path: Path) -> RunState:
    from fr.run.cursors import RunLookupError
    from fr.run.model import RunStateError, parse_run_state

    try:
        return parse_run_state(path.read_text())
    except (RunStateError, OSError) as exc:
        raise RunLookupError(f"cannot read run {path.stem!r} ({path}): {exc}") from exc


def _owner(space_root: Path, fid: str) -> str:
    from fr.placement.quiet import owner_of
    from fr.run.cursors import RunLookupError

    owner = owner_of(space_root, fid)
    if owner is None:
        raise RunLookupError(
            f"the feature {fid!r} records no owner branch "
            f"({space_root / paths.FEATURES_DIR / fid / paths.FEATURE_OWNER} is missing or "
            "unsafe), so fr cannot tell which branch the stage acts for"
        )
    return owner


def _quiet(root: Path, run_id: str) -> Located:
    from fr.placement.quiet import worktree_path
    from fr.run.cursors import RunLookupError, RunNotFoundError
    from fr.run.model import IMPLEMENTED_RUNS_REL, RUNS_REL

    fr_root = worktree_path(root)
    space = paths.ArtifactSpace(paths.QUIET, fr_root, None)
    hits = [
        (feature, feature / rel / f"{run_id}.yaml")
        for feature in paths.feature_roots(space)
        for rel in (RUNS_REL, IMPLEMENTED_RUNS_REL)
        if (feature / rel / f"{run_id}.yaml").is_file()
    ]
    if not hits:
        raise RunNotFoundError(
            f"no run {run_id!r} in any feature of the `fr` worktree {fr_root} (live or "
            f"archived){_STEALTH_HINT}"
        )
    if len(hits) > 1:
        raise RunLookupError(
            f"run {run_id!r} is held by more than one feature of the `fr` worktree "
            f"({', '.join(sorted(f.name for f, _ in hits))}); fr will not pick one"
        )
    feature, path = hits[0]
    return Located(
        path,
        _parse(path),
        paths.QUIET,
        feature.name,
        _owner(fr_root, feature.name),
        feature_root=feature,
    )


def _stealth(root: Path, run_id: str, ref: StealthRef) -> Located:
    from fr.placement import stealth
    from fr.run.cursors import RunLookupError
    from fr.run.model import RUNS_REL
    from fr.settings import SettingsError

    try:
        placement_file = stealth.find_run(root, ref, run_id)
    except SettingsError as exc:
        raise RunLookupError(str(exc)) from exc
    path = placement_file.with_name(f"{run_id}.yaml")
    feature = path.parents[len(RUNS_REL.parts)]  # <space root>/features/<fid>
    return Located(
        path,
        _parse(path),
        paths.STEALTH,
        feature.name,
        _owner(feature.parent.parent, feature.name),
        ref,
        feature,
    )


def _repo(root: Path, run_id: str) -> Located:
    from fr.run.cursors import RunNotFoundError, all_cursors, find_run

    try:
        state = find_run(root, run_id)
    except RunNotFoundError as exc:
        raise RunNotFoundError(f"{exc}{_STEALTH_HINT}") from exc
    path = next(p for p in all_cursors(root) if p.stem == run_id)
    return Located(path, state, paths.REPO, None, state.branch)


def locate_run(root: Path, run_id: str, stealth_ref: StealthRef | None) -> Located:
    """Run *run_id*'s cursor for the gate stages (R11, R12): under stealth (*stealth_ref*,
    else the stealth marker of the checkout at *root*) in the tracking clone; under quiet in
    exactly one feature root of the `fr` worktree, live or archived; under repo in this
    checkout (`fr.run.cursors.find_run`). A `RunNotFoundError` names `--stealth`; any other
    `RunLookupError` says why the run could not be read."""
    from fr.placement.stealth import marker_tracking

    root = Path(root)
    if stealth_ref is None:
        marked = marker_tracking(root)
        stealth_ref = marked[0] if marked is not None else None
    if stealth_ref is not None:
        return _stealth(root, run_id, stealth_ref)
    if paths.outside_repo(root) == paths.QUIET:
        return _quiet(root, run_id)
    return _repo(root, run_id)


def publishing_refusal(placement: str, command: str) -> str | None:
    """Why *command* may not run a stage under *placement*, or None under repo.

    FAIL-CLOSED GUARD, removed by phase 5 of plan 2026-12-01-gate-blockers-shared (spec
    R14): until the stages publish into the artifact space (their finish commits docs/ on
    the product ops branch, pushes it, and stage 8 opens a housekeeping PR), a stage run
    under quiet or stealth would put fr artifacts on a product branch. The commands call it
    before `--yes` does anything, and both engines' `run` call it again as a backstop."""
    if placement == paths.REPO:
        return None
    return f"`{command}` does not yet publish under placement {placement}: preview only"


def refuse_publishing(located: Located, command: str, refuse: Callable[[str], NoReturn]) -> None:
    """The commands' half of `publishing_refusal`: *refuse* before `--yes` writes anything
    under quiet or stealth. Removed with it by phase 5 (spec R14)."""
    if (why := publishing_refusal(located.placement, command)) is not None:
        refuse(why)


def isolation_up_args(
    placement: str, owner_branch: str, stealth_ref: StealthRef | None
) -> list[str]:
    """The `fr isolation up` arguments a stage adds for its workspace (R13): under quiet and
    stealth it acts for the feature's OWNER branch, and under stealth it names the ref."""
    if placement == paths.REPO:
        return []
    args = ["--acts-for", owner_branch]
    if placement == paths.STEALTH and stealth_ref is not None:
        args += ["--stealth", stealth_ref.text]
    return args


def reuse_problem(target: GateTarget, branch: str) -> str | None:
    """Why the existing workspace of *branch* may not serve the stage (R13: a reused
    workspace is checked like a new one), or None; always None under repo.

    A workspace brought up before `--acts-for` existed, or by hand, carries no key, and
    would otherwise write the artifacts of its own feature. The check reads the isolation
    record and then resolves the workspace's artifact space, which applies every R13
    condition again (`fr.placement.quiet.acts_for_holds`)."""
    from fr.isolation.types import load_state
    from fr.settings import SettingsError

    if target.placement == paths.REPO:
        return None
    wanted = target.feature_branch
    fix = (
        f"bring it up acting for the feature with `fr isolation up --repo {target.primary} "
        f"--branch {branch} --acts-for {wanted}`, or remove it with `fr isolation down "
        f"--branch {branch}` and re-run the stage"
    )
    try:
        state = load_state(target.primary, branch)
    except (ValueError, OSError) as exc:
        return f"the workspace {branch}'s isolation record cannot be read ({exc}); {fix}"
    if state is None:
        return f"the workspace {branch} has no isolation record here; {fix}"
    if state.acts_for is None:
        return f"the workspace {branch} acts for nothing, so it would write its own feature; {fix}"
    if state.acts_for != wanted:
        return f"the workspace {branch} acts for {state.acts_for!r}, not {wanted!r}; {fix}"
    try:
        space = paths.space_for(state.worktree, create=False)
    except SettingsError as exc:
        return f"{exc}; {fix}"
    if space.feature != paths.feature_id(wanted):
        return (
            f"the workspace {branch} resolves to the feature {space.feature!r}, not "
            f"{paths.feature_id(wanted)!r}; {fix}"
        )
    return None


# ------------------------------------------------------------- the artifact pin (R7, R8)


def _refusal(why: str) -> Exception:
    from fr.ops.gate import StageFailed

    return StageFailed(why, code=2)


@dataclass(frozen=True)
class ArtifactCheckout:
    """The git checkout holding the run's feature root under quiet (the `fr` worktree) or
    stealth (the tracking clone): *toplevel*, and the feature root relative to it."""

    toplevel: Path
    feature_rel: str

    @property
    def features_rel(self) -> str:
        """The directory every feature root of the space sits in, relative to *toplevel*."""
        return Path(self.feature_rel).parent.as_posix()

    def _git(self, args: list[str]) -> str:
        from fr.triage.gitseam import git

        return git(args, self.toplevel)

    def head(self) -> str:
        return self._git(["rev-parse", "--verify", "HEAD^{commit}"]).strip()

    def is_commit(self, sha: str) -> bool:
        from fr.ops.gate import SHA_RE
        from fr.triage.gitseam import git_ok

        return bool(SHA_RE.match(sha or "")) and git_ok(
            ["cat-file", "-e", f"{sha}^{{commit}}"], self.toplevel
        )

    def is_ancestor(self, sha: str, of: str) -> bool:
        """Whether commit *sha* is *of* or an ancestor of it (both full shas)."""
        from fr.triage.gitseam import git_ok

        if not (self.is_commit(sha) and self.is_commit(of)):
            return False
        return git_ok(["merge-base", "--is-ancestor", sha, of], self.toplevel)

    def show(self, ref: str, rel: str) -> str | None:
        """*rel* (relative to *toplevel*) at commit *ref*, or None when absent there."""
        from fr.triage.gitseam import show_bytes

        data = show_bytes(self.toplevel, ref, rel)
        return None if data is None else data.decode("utf-8", "surrogateescape")

    def list_files(self, ref: str, folder: str) -> list[str]:
        """The entries directly in *folder* at *ref* (files and directories), sorted; `[]`
        when *ref* has no such folder."""
        from fr.triage.gitseam import git_bytes

        out = git_bytes(["ls-tree", "-z", "--name-only", "--end-of-options", ref, "--",
                         f"{folder.rstrip('/')}/"], self.toplevel)  # fmt: skip
        return sorted(p.decode("utf-8", "surrogateescape") for p in out.split(b"\0") if p)

    def fetch_and_fast_forward(self) -> str:
        """Fetch the checked-out artifact branch and fast-forward to it; the new head. A
        local commit the remote lacks, or a branch that cannot fast-forward, refuses (exit
        2): the pin must be a commit everyone sees (R7)."""
        from fr.triage.gitseam import GitError

        try:
            branch = self._git(["symbolic-ref", "--quiet", "--short", "HEAD"]).strip()
        except GitError as exc:
            raise _refusal(
                f"the artifact checkout {self.toplevel} has no branch checked out ({exc}); "
                "nothing read"
            ) from exc
        upstream = f"refs/remotes/origin/{branch}"
        try:
            self._git(["fetch", "--quiet", "origin", "--end-of-options",
                       f"+refs/heads/{branch}:{upstream}"])  # fmt: skip
            ahead = self._git(["rev-list", "--count", f"{upstream}..HEAD"]).strip()
        except GitError as exc:
            raise _refusal(
                f"cannot fetch the artifact branch {branch} into {self.toplevel}: {exc}"
            ) from exc
        if ahead != "0":
            raise _refusal(
                f"the artifact checkout {self.toplevel} has {ahead} commit(s) on {branch} that "
                f"origin/{branch} lacks; push them first, then re-run. Nothing was recorded"
            )
        try:
            self._git(["merge", "--ff-only", "--quiet", upstream])
        except GitError as exc:
            raise _refusal(
                f"cannot fast-forward the artifact checkout {self.toplevel} to origin/{branch}: "
                f"{exc}"
            ) from exc
        return self.head()


def artifact_checkout(gate: Gate) -> ArtifactCheckout | None:
    """The artifact checkout of *gate*'s run, None under repo. A quiet or stealth target
    whose feature root is unknown, or not in a git checkout, refuses (exit 2)."""
    from fr.triage.gitseam import GitError

    t = gate.target
    if t.placement == paths.REPO:
        return None
    if t.feature_root is None:
        raise _refusal(f"run {t.run.run}'s feature root under placement {t.placement} is unknown")
    root = Path(t.feature_root)
    try:
        top = Path(_toplevel(root))
        rel = root.resolve().relative_to(top.resolve())
    except (GitError, OSError, ValueError) as exc:
        raise _refusal(f"the feature root {root} is not in a git checkout: {exc}") from exc
    return ArtifactCheckout(top, rel.as_posix())


def _toplevel(path: Path) -> str:
    from fr.triage.gitseam import git

    return git(["rev-parse", "--show-toplevel"], path).strip()


def ensure_pin(gate: Gate, *, fresh: bool) -> None:
    """Record the artifact pin before the stage reads any evidence (R7): under quiet and
    stealth, when none is recorded and the stage has recorded nothing yet (*fresh*), fetch
    and fast-forward the artifact branch and pin its tip. A recorded pin never moves; a
    stage that ran before any pin existed gets none here, so every read refuses (R8)
    naming `--artifact-pin`."""
    from fr.ops.gate import valid_sha

    co = artifact_checkout(gate)
    if co is None or not fresh or gate.state.artifact_pin() is not None:
        return
    tip = valid_sha(co.fetch_and_fast_forward(), "the artifact branch's tip")
    gate.state.set_artifact_pin(tip)
    gate.state.set_artifact_seen(tip)
    gate.say(f"artifact pin: {tip[:12]} (evidence there counts for nothing inside the stage)")
