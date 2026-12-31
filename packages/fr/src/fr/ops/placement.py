"""The DevOps and tester stages under quiet and stealth (spec 2026-12-01-gate-blockers-shared
R7, R8, R11-R13): finding the run in the artifact space, the `fr isolation up` arguments that
make the stage's workspace act for the run's feature, and the artifact pin: the artifact
branch's commit whose evidence counts for nothing inside the stages.

Kept apart from `fr.ops.gate`, which only calls in here.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts import paths
from fr.artifacts.clean_layout import feature_at, unlinked
from fr.artifacts.layout import FEATURE_FILE, Layout, id_of_rel, is_one_file, repo_rel

if TYPE_CHECKING:
    from collections.abc import Container, Mapping

    from fr.acceptance.model import Walk
    from fr.journal.model import JournalEntry
    from fr.ops.earlier_heads import EarlierHeads
    from fr.ops.gate import Gate, GateTarget, OpsTree
    from fr.placement.stealth import StealthRef
    from fr.placement.view import PlacementView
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
    feature_branch: str  # the branch the feature names (the run's branch under repo)
    stealth_ref: StealthRef | None = None
    feature_root: Path | None = None  # the feature's own directory; None under repo


def _parse(path: Path) -> RunState:
    from fr.run.cursors import RunLookupError
    from fr.run.model import RunStateError, parse_run_state

    try:
        return parse_run_state(path.read_text())
    except (RunStateError, OSError) as exc:
        raise RunLookupError(f"cannot read run {path.stem!r} ({path}): {exc}") from exc


def _held(
    product: Path, root: Path, placement: str, run_id: str, ref: StealthRef | None, where: str
) -> Located:
    """Run *run_id*, by its id or the one it had before a conversion, in the placement whose
    root is *root*. The branch may still be in the old layout: then the cursor is read from its
    conversion, and the feature's directory is the one the branch has."""
    from fr.ops.placement_writes import old_feature_root
    from fr.placement.quiet import owner_of
    from fr.placement.unconverted import reader_layout
    from fr.run.cursors import RunLookupError, RunNotFoundError, refuse_misnamed
    from fr.settings import SettingsError

    try:
        layout = reader_layout(product, placement, root)
        found = layout.find("run", run_id)
    except paths.AmbiguousArtifactError as exc:
        raise RunLookupError(f"{exc}; fr will not pick one") from exc
    except SettingsError as exc:
        raise RunLookupError(f"run {run_id!r} cannot be looked for in {where}: {exc}") from exc
    if found is None:
        hint = "" if ref is not None else _STEALTH_HINT
        raise RunNotFoundError(f"no run {run_id!r} in any feature of {where}{hint}")
    _, path = found
    home = layout.home_of(path)
    assert home is not None  # `find` gives a file of a feature
    branch = owner_of(layout.root, home.feature)
    if branch is None:
        raise RunLookupError(
            f"the feature {home.feature!r} records no branch (its `{FEATURE_FILE}` names none, "
            "or an unsafe one), so fr cannot tell which branch the stage acts for"
        )
    directory = old_feature_root(root, branch) or root / layout.name_of(
        layout.emitted("", feature=home.feature)
    )
    state = _parse(path)
    refuse_misnamed(layout, run_id, path, state.run, feature=home.feature)
    return Located(path, state, placement, home.feature, branch, ref, feature_root=directory)


def _quiet(root: Path, run_id: str) -> Located:
    """The run in the `fr` worktree, made from `origin/fr` when this clone has none yet: the
    post-merge unit runs on a host with none of the pre-merge unit's state (gates-and-queue
    R29f), and a fresh clone is that host."""
    from fr.placement.quiet import ensure_worktree, worktree_path
    from fr.run.cursors import RunLookupError
    from fr.settings import SettingsError

    fr_root = worktree_path(root)
    if not fr_root.exists():
        try:
            fr_root = ensure_worktree(root)
        except (SettingsError, OSError) as exc:
            raise RunLookupError(
                f"run {run_id!r} cannot be looked for: the `fr` worktree {fr_root} is not there "
                f"and cannot be made from origin/fr ({exc})"
            ) from exc
    return _held(root, fr_root, paths.QUIET, run_id, None, f"the `fr` worktree {fr_root}")


def _stealth(root: Path, run_id: str, ref: StealthRef) -> Located:
    from fr.placement import stealth
    from fr.run.cursors import RunLookupError
    from fr.settings import SettingsError

    try:
        top = stealth.root_in(stealth.worktree_path(root, ref), stealth.target_dir(root))
    except SettingsError as exc:
        raise RunLookupError(str(exc)) from exc
    return _held(root, top, paths.STEALTH, run_id, ref, f"the stealth ref {ref.shown}")


def _repo(root: Path, run_id: str) -> Located:
    from fr.artifacts.layout import layout_for
    from fr.run.cursors import RunNotFoundError, find_run

    try:
        state = find_run(root, run_id)
    except RunNotFoundError as exc:
        raise RunNotFoundError(f"{exc}{_STEALTH_HINT}") from exc
    found = layout_for(root, read_only=True).find("run", run_id)
    assert found is not None  # `find_run` read it
    path = found[1]
    return Located(path, state, paths.REPO, None, state.branch)


def locate_run(root: Path, run_id: str, stealth_ref: StealthRef | None) -> Located:
    """Run *run_id*'s cursor for the gate stages (R11, R12): under stealth (*stealth_ref*,
    else the stealth marker of the checkout at *root*) in the tracking clone; under quiet in
    the one feature of the `fr` worktree that holds it; under repo in this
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


def plan_dir(target: GateTarget, workspace: Path) -> Path:
    """The run's plan directory as the stages read it: in the ops *workspace* under repo,
    in the run's feature root under quiet and stealth, where the product checkout holds no
    plan (a plan read from the product there would be no ops at all, R16). Under quiet and
    stealth a product workspace whose copy of the plan path differs from the feature root's
    refuses (exit 2): the ops the stage trusts and the ops an `fr ops` call loads must be
    one plan. A byte-equal copy is that plan: the default branch still holds it between the
    move to quiet and the removal of its artifacts, an op of the cut-over's own stage."""
    plan_rel = target.plan
    if target.placement == paths.REPO:
        here = Path(workspace) / plan_rel
        if not here.resolve().is_relative_to(Path(workspace).resolve()):
            raise _refusal(f"the run's plan {plan_rel} leads out of the ops workspace "
                           f"{workspace} through a link; nothing was read")  # fmt: skip
        return here
    if target.feature_root is None:
        raise _refusal(f"run {target.run.run}'s feature root under placement "
                       f"{target.placement} is unknown")  # fmt: skip
    mine = _plan_there(target)
    copy = Path(workspace) / plan_rel
    if copy.exists() and (why := _differs(copy, mine)) is not None:
        raise _refusal(
            f"the ops workspace {workspace} holds {plan_rel} too, and its copy differs "
            f"from the artifact branch's ({mine}) under placement {target.placement}: {why}; "
            "remove it from the product branch, or make it equal, so one plan is read and "
            "trusted. Nothing was done"
        )
    return mine


def feature_directory(target: GateTarget) -> Path:
    """The run's feature directory as it is now: an op of the stage may have converted the
    branch since the run was looked up, which moves it."""
    root = Path(target.feature_root or "")
    if root.is_dir() or target.feature_root is None:
        return root
    from fr.placement.unconverted import reader_layout
    from fr.settings import SettingsError

    top = placement_root(root)
    try:
        layout = reader_layout(target.primary, target.placement, top)
        found = layout.feature_of_branch(target.feature_branch)
    except SettingsError as exc:
        raise _refusal(f"the feature root {root} is gone, and {top} cannot be read: {exc}") from exc
    if found is None:
        raise _refusal(f"the feature root {root} is gone, and no feature of {top} is "
                       f"{target.feature_branch!r}'s")  # fmt: skip
    return top / layout.name_of(layout.emitted("", feature=found))


def placement_root(feature_root: Path) -> Path:
    """The placement's root, above the feature's directory *feature_root*, in either layout."""
    found = feature_at(feature_root)
    return found[0] if found is not None else feature_root.parent.parent


def _plan_there(target: GateTarget) -> Path:
    """The plan directory in the checkout of the placement branch."""
    from fr.ops.placement_writes import old_plan_dir

    root = feature_directory(target)
    top = placement_root(root)
    if (old := old_plan_dir(root, target.run, target.plan)) is not None:
        return unlinked(top, old)
    return _clean(target, top).emitted(target.plan)


def _clean(target: GateTarget, top: Path) -> Layout:
    from fr.placement.own import layout_at_root

    found = feature_at(feature_directory(target))
    return layout_at_root(target.placement, top, target.primary, found[1] if found else None)


def _differs(copy: Path, mine: Path) -> str | None:
    """Why the product's *copy* of a plan directory is not the feature root's *mine*: the
    first file only one holds, or the first whose bytes differ; None when they are equal."""

    def files(top: Path) -> dict[str, Path]:
        if not top.is_dir():
            return {}
        return {p.relative_to(top).as_posix(): p for p in top.rglob("*") if p.is_file()}

    a, b = files(copy), files(mine)
    for name in sorted(a.keys() | b.keys()):
        if name not in b:
            return f"{name} is only in the product's copy"
        if name not in a:
            return f"{name} is missing from the product's copy"
        if a[name].read_bytes() != b[name].read_bytes():
            return f"{name} differs"
    return None


def _creation_mode(primary: Path) -> str:
    """The isolation mode `fr isolation up` would create a new workspace in, read as it
    reads it: an adopted external marker, else `fr.isolation.mode.creation_mode`."""
    from fr.isolation.external import ExternalTarget
    from fr.isolation.mode import creation_mode

    try:
        external = ExternalTarget.detect(Path(primary))
    except OSError:  # a base checkout that is not there adopts no marker
        external = None
    if external is not None:
        return "external"
    return creation_mode().mode


def stealth_devcontainer_refusal(target: GateTarget, branch: str) -> str | None:
    """Why the stage may not run its workspace *branch* as a devcontainer under stealth, or
    None (spec R13a, review p5b-r2): every stealth commit pushes to the tracking repo at
    once, which inside a container would need that repo's credentials there. A reused
    workspace is judged by the mode it was created in, a new one by the mode `fr isolation
    up` would choose. None under repo and quiet (a quiet devcontainer mounts the `fr`
    worktree)."""
    from fr.isolation import types

    if target.placement != paths.STEALTH:
        return None
    try:
        state = types.load_state(target.primary, branch)
    except ValueError, OSError:
        state = None
    try:
        mode = types.recorded_mode(state) if state is not None else _creation_mode(target.primary)
    except types.IsolationError as exc:
        return f"{exc}. Nothing was done"
    if mode != "devcontainer":
        return None
    fix = (
        f"remove it with `fr isolation down --repo {target.primary} --branch {branch}`, then "
        if state is not None
        else ""
    )
    return (
        "under placement stealth a gate workspace is never a devcontainer (each stealth commit "
        f"pushes to the tracking repo at once); {fix}re-run with FR_ISOLATION_TARGET=worktree "
        "(the host worktree) or from an external workspace. Nothing was done"
    )


def isolation_up_args(
    placement: str, owner_branch: str, stealth_ref: StealthRef | None
) -> list[str]:
    """The `fr isolation up` arguments a stage adds for its workspace (R13): under quiet and
    stealth it acts for the feature's branch, and under stealth it names the ref."""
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
    if space.refused is not None:  # not converted yet: only `fr ops` records there (R19)
        return None
    mine = _clean(target, space.root).feature_of_branch(wanted)
    if space.feature != mine:
        return (
            f"the workspace {branch} resolves to the feature {space.feature!r}, not {mine!r}; {fix}"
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
    placement: str = paths.QUIET
    product: Path | None = None
    branch: str = ""
    """The branch whose feature it is."""

    @property
    def base(self) -> str:
        """The directory of the tree that the placement's root is (empty under quiet)."""
        top = placement_root(Path(self.feature_rel)).as_posix()
        return "" if top == "." else top

    @property
    def root(self) -> Path:
        return self.toplevel / self.base if self.base else self.toplevel

    @property
    def layout(self) -> Layout:
        """The placement as it is checked out, which is in the clean layout."""
        from fr.placement.own import layout_at_root

        found = feature_at(self.toplevel / self.feature_rel)
        return layout_at_root(self.placement, self.root, self.product, found[1] if found else None)

    def view(self, ref: str) -> PlacementView:
        """What commit *ref* of the branch holds, read through its conversion when it was in
        the old layout then."""
        from fr.placement.view import PlacementView

        return PlacementView(
            self.placement, self.toplevel, ref, self.base, self.product or self.toplevel
        )

    def old_at(self, ref: str) -> bool:
        """Whether the branch was in the old layout at commit *ref*."""
        from fr.placement.forms import OLD
        from fr.placement.unconverted import forms_at

        return forms_at(self.toplevel, ref, self.base).form == OLD

    def names_of(self, kind: str, name: str) -> list[str]:
        """Every name the run's artifact *name* has or had, itself first. A name more than one
        feature holds refuses (exit 2, R29h): fr will not pick one."""
        from fr.placement import unconverted
        from fr.settings import SettingsError

        try:
            layout = unconverted.reader_layout(
                self.product or self.toplevel, self.placement, self.root
            )
            known = layout.known_as(kind, name)
        except paths.AmbiguousArtifactError as exc:
            raise _refusal(f"{exc}; fr will not pick one. Nothing was brought up") from exc
        except SettingsError:  # nothing holds it yet
            return [name]
        return [name, *sorted(known - {name})]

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

    def tips(self) -> list[str]:
        """The checkout's head, then the fetched `origin/<branch>` when it differs: a pin
        `--artifact-pin` judged on the fetched tip is an ancestor of the latter."""
        from fr.triage.gitseam import GitError

        out = [self.head()]
        try:
            _, upstream = self._upstream()
            fetched = self._git(["rev-parse", "--verify", "--quiet", f"{upstream}^{{commit}}"])
        except GitError:
            return out
        if fetched.strip() and fetched.strip() not in out:
            out.append(fetched.strip())
        return out

    def log(self, tip: str, rels: list[str]) -> list[str]:
        """The commits of *tip*'s history that touch *rels*, oldest first, those of a path that
        is gone by *tip* (a conversion moved it) included."""
        out = self._git(["log", "--full-history", "--reverse", "--topo-order", "--format=%H",
                         "--end-of-options", tip, "--", *rels])  # fmt: skip
        return [line for line in out.splitlines() if line]

    def parent(self, commit: str) -> str | None:
        """*commit*'s first parent, None for a root commit."""
        words = self._git(["rev-list", "--parents", "-n", "1", commit]).split()
        return words[1] if len(words) > 1 else None

    def show(self, ref: str, rel: str) -> str | None:
        """*rel* (relative to *toplevel*) at commit *ref*, or None when absent there."""
        from fr.artifacts.view import _cat
        from fr.settings import SettingsError
        from fr.triage.gitseam import GitError

        try:
            return _cat(self.toplevel, ref, [rel]).get(rel)
        except SettingsError as e:  # the view's refusal: the stages catch `GitError`
            raise GitError(str(e)) from e

    def list_files(self, ref: str, folder: str) -> list[str]:
        """The entries directly in *folder* at *ref* (files and directories), sorted; `[]`
        when *ref* has no such folder."""
        from fr.artifacts.view import _ls
        from fr.settings import SettingsError
        from fr.triage.gitseam import GitError

        try:
            return sorted(_ls(self.toplevel, ref, folder, recursive=False))
        except SettingsError as e:
            raise GitError(str(e)) from e

    def names(self, ref: str, folder: str) -> list[str]:
        """Every file below *folder* at *ref*, at any depth, sorted."""
        from fr.artifacts.view import _ls
        from fr.settings import SettingsError
        from fr.triage.gitseam import GitError

        try:
            return sorted(_ls(self.toplevel, ref, folder))
        except SettingsError as e:
            raise GitError(str(e)) from e

    def uncommitted(self, folder: str) -> list[str]:
        """The files below *folder* (relative to *toplevel*) with uncommitted changes:
        modified, staged, deleted or untracked (not ignored), sorted."""
        from fr.triage.gitseam import git_bytes

        out = git_bytes(["status", "--porcelain=v1", "-z", "--no-renames",
                         "--untracked-files=all", "--", f"{folder.rstrip('/')}/"],
                        self.toplevel)  # fmt: skip
        entries = (e.decode("utf-8", "surrogateescape") for e in out.split(b"\0"))
        return sorted({e[3:] for e in entries if len(e) > 3})

    def materialise(self, ref: str, rels: list[str]) -> Path:
        """The artifacts *rels* names (as a `repo` checkout would name them) as commit *ref*
        carries them, in a fresh temporary directory laid out as such a checkout: what the
        refresh compares (R15). One absent at *ref* is skipped. Any failure removes the
        directory and re-raises."""
        import shutil
        import tempfile

        from fr.artifacts.view import write_below
        from fr.settings import SettingsError
        from fr.triage.gitseam import GitError

        out = Path(tempfile.mkdtemp(prefix="fr-ops-artifact-"))
        try:
            wanted: dict[str, str] = {}
            try:
                view = self.view(ref)
                for rel in rels:
                    found = id_of_rel(rel)
                    if found is not None:
                        kind, name = found
                        asked = self.names_of(kind, name)
                        for inside, text in view.artifact(kind, *asked).items():
                            wanted[f"{rel}/{inside}" if not is_one_file(kind) else rel] = text
                        continue
                    kind = next((k for k in paths.KIND_DIRS if repo_rel(k) == rel), "")
                    if kind and kind not in paths.CONFIG_KINDS:
                        for key, text in view.files(kind, branch=self.branch).items():
                            wanted[f"{rel}/{key}"] = text
                write_below(out, wanted)
            except SettingsError as e:
                raise GitError(str(e)) from e
        except BaseException:
            shutil.rmtree(out, ignore_errors=True)
            raise
        return out

    def fetch(self) -> str:
        """Fetch the checked-out artifact branch into `refs/remotes/origin/<branch>` and
        return that ref's commit; the checkout does not move. A failed fetch refuses (exit
        2)."""
        from fr.triage.gitseam import GitError

        branch, upstream = self._upstream()
        try:
            self._git(["fetch", "--quiet", "origin", "--end-of-options",
                       f"+refs/heads/{branch}:{upstream}"])  # fmt: skip
            return self._git(["rev-parse", "--verify", f"{upstream}^{{commit}}"]).strip()
        except GitError as exc:
            raise _refusal(
                f"cannot fetch the artifact branch {branch} into {self.toplevel}: {exc}"
            ) from exc

    def _upstream(self) -> tuple[str, str]:
        from fr.triage.gitseam import GitError

        try:
            branch = self._git(["symbolic-ref", "--quiet", "--short", "HEAD"]).strip()
        except GitError as exc:
            raise _refusal(
                f"the artifact checkout {self.toplevel} has no branch checked out ({exc}); "
                "nothing read"
            ) from exc
        return branch, f"refs/remotes/origin/{branch}"

    def fetch_and_fast_forward(self) -> str:
        """Fetch the checked-out artifact branch and fast-forward to it; the new head. The
        checkout is shared (the quiet `fr` worktree, the stealth clone), so this holds its
        lock (`fr.placement.quiet.fr_worktree_lock`, review p4-r1). A rebase or merge left
        in progress there, a local commit the remote lacks, or a branch that cannot
        fast-forward refuses (exit 2): the pin must be a commit everyone sees (R7)."""
        from fr.placement.quiet import fr_worktree_lock, fr_worktree_problem
        from fr.settings import SettingsError

        try:
            with fr_worktree_lock(self.toplevel):
                if (why := fr_worktree_problem(self.toplevel, dirty=False)) is not None:
                    raise _refusal(f"{why}; nothing was recorded")
                return self._fast_forward()
        except SettingsError as exc:
            raise _refusal(f"{exc}; nothing was recorded") from exc

    def fast_forward_to(self, sha: str) -> str:
        """Fast-forward the checkout to exactly commit *sha* (review p5-r3), under its lock,
        and return its head: *sha*, or a later head when another fr command already moved the
        checkout past it (an ancestor check, nothing changed). A rebase or merge left in
        progress, or a head that is neither an ancestor nor a descendant of *sha*, refuses
        (exit 2)."""
        from fr.placement.quiet import fr_worktree_lock, fr_worktree_problem
        from fr.settings import SettingsError
        from fr.triage.gitseam import GitError

        try:
            with fr_worktree_lock(self.toplevel):
                if (why := fr_worktree_problem(self.toplevel, dirty=False)) is not None:
                    raise _refusal(f"{why}; nothing was updated")
                head = self.head()
                if head == sha or self.is_ancestor(sha, head):
                    return head
                if not self.is_ancestor(head, sha):
                    raise _refusal(
                        f"the artifact checkout {self.toplevel} is at {head[:12]}, which is not "
                        f"on the history of {sha[:12]}; nothing was updated"
                    )
                self._git(["merge", "--ff-only", "--quiet", sha])
                return self.head()
        except GitError as exc:
            raise _refusal(f"cannot fast-forward {self.toplevel} to {sha[:12]}: {exc}") from exc
        except SettingsError as exc:
            raise _refusal(f"{exc}; nothing was updated") from exc

    def _fast_forward(self) -> str:
        from fr.triage.gitseam import GitError

        self.fetch()
        branch, upstream = self._upstream()
        try:
            ahead = self._git(["rev-list", "--count", f"{upstream}..HEAD"]).strip()
        except GitError as exc:
            raise _refusal(f"cannot compare {branch} with origin/{branch}: {exc}") from exc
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
    root = feature_directory(t)
    try:
        top = Path(_toplevel(root))
        rel = root.resolve().relative_to(top.resolve())
    except (GitError, OSError, ValueError) as exc:
        raise _refusal(f"the feature root {root} is not in a git checkout: {exc}") from exc
    return ArtifactCheckout(top, rel.as_posix(), t.placement, t.primary, t.feature_branch)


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


@dataclass(frozen=True)
class _AtPin:
    """The evidence the artifact pin carries in the run's feature root, read once."""

    entries_spec: frozenset[str]
    entries_plan: frozenset[str]
    walks: Mapping[str, frozenset[Walk]]
    manual_ticks: frozenset[int]


class Exclusions:
    """The evidence that counts for nothing inside a stage: what the pinned PR head carries
    (ops-gate-truth R12) and, under quiet and stealth, what the artifact pin carries (spec
    2026-12-01-gate-blockers-shared R7). Under repo also what an earlier head of the PR carried,
    which a merge may have left in the workspace: step outcomes, walks and ticks of every head
    the host state knows (`fr.ops.earlier_heads`), and every op record and walk of a pre-merge
    row that `fr ops` did not note as its own (`fr.ops.own_records`, spec
    2026-12-batch-premerge-ops-coverage R14). Built only by `exclusions`; each set is read when
    first asked for."""

    def __init__(self, gate: Gate, tree: OpsTree, pin: _AtPin | None) -> None:
        self._gate = gate
        self._tree = tree
        self._pin = pin

    @cached_property
    def _head(self) -> str:
        return self._gate.pinned_head()

    @cached_property
    def _earlier(self) -> EarlierHeads:
        """The other heads of the PR the host state knows. None under quiet and stealth: no PR
        head is ever merged into the artifact branch, which holds the evidence there."""
        from fr.ops.earlier_heads import EarlierHeads

        known = self._gate.state.heads() if self._pin is None else []
        return EarlierHeads(self._gate, self._tree, [h for h in known if h != self._head])

    @cached_property
    def _made_here(self) -> Container[str]:
        """The digests of the records `fr ops` wrote on the walker's branch."""
        try:
            return self._tree.made_on(self._gate.branch)
        except OSError as exc:
            raise _refusal(
                f"which records `fr ops` made on {self._gate.branch} cannot be read ({exc}), so "
                "none can be told from the PR's own"
            ) from exc

    @cached_property
    def entries_not_made_here(self) -> set[str]:
        """Under repo, the ids of the op records in the workspace that `fr ops` did not write on
        this branch. A journal that does not parse refuses (exit 2): no reader sees its records,
        so a proof would be asked for with no end. A merge that kept the PR's record beside one
        made here under the same id leaves such a journal."""
        from fr.journal.model import journal_file_problem
        from fr.ops.gate import _evidence
        from fr.ops.own_records import entry_digest

        if self._pin is not None:
            return set()
        evidence = _evidence(self._gate, self._tree)
        for path in evidence.files():
            if (why := journal_file_problem(self._tree.path, path)) is not None:
                raise _refusal(
                    f"the evidence in the ops workspace cannot be read: {why}. Take out of {path} "
                    f"what the PR carries (`git -C {shlex.quote(str(self._tree.path))} show "
                    f"{self._head}:{shlex.quote(path.relative_to(self._tree.path).as_posix())}` "
                    "prints it), keep the records made here, commit, then run this again"
                )
        return {e.id for e in evidence.entries() if entry_digest(e) not in self._made_here}

    def shares_its_id(self, entry_id: str) -> bool:
        """Whether `fr ops` made a record *entry_id* here and the PR carries another of that id."""
        from fr.ops.gate import _evidence
        from fr.ops.own_records import entry_digest

        return self._pin is None and any(
            e.id == entry_id and entry_digest(e) in self._made_here
            for e in _evidence(self._gate, self._tree).entries()
        )

    @cached_property
    def pre_merge_walks(self) -> dict[str, set[Walk]]:
        """The walks that do not count for a row the pre-merge ops name: under repo every one
        that `fr ops` did not write on this branch, which needs no read of any PR head
        (l-errors-r6); under quiet and stealth `walks`."""
        from fr.acceptance.fold import effective
        from fr.ops.own_records import walk_digest

        if self._pin is not None:
            return self.walks
        return {
            row.id: {w for w in row.walks if walk_digest(row.id, w) not in self._made_here}
            for row in effective(self._tree.path).matrix.rows
        }

    @cached_property
    def entries_spec(self) -> set[str]:
        """Spec-journal entry ids: Test Plan outcomes among them."""
        from fr.ops.gate import _spec_slug, head_entry_ids

        slug = _spec_slug(self._gate.target.run)
        if not slug:
            return set()
        ids = head_entry_ids(self._tree, self._head, "spec", slug) | self._earlier.step_outcomes()
        return ids | (set(self._pin.entries_spec) if self._pin else set())

    @cached_property
    def entries_plan(self) -> set[str]:
        """Entry ids of the journal op evidence is in: the plan's, or a planless run's debug
        journal (`GateTarget.evidence`)."""
        from fr.ops.gate import head_entry_ids

        ids = head_entry_ids(self._tree, self._head, *self._gate.target.evidence)
        return ids | (set(self._pin.entries_plan) if self._pin else set())

    @cached_property
    def walks(self) -> dict[str, set[Walk]]:
        """Row id -> the walks, from every acceptance fragment."""
        from fr.ops.gate import head_walks

        out: dict[str, set[Walk]] = {}
        pinned = self._pin.walks if self._pin else {}
        for each in (head_walks(self._tree, self._head), self._earlier.walks(), pinned):
            for row, walks in each.items():
                out.setdefault(row, set()).update(walks)
        return out

    @cached_property
    def manual_ticks(self) -> set[int]:
        """The `[manual]` phases whose tick is carried with the same state as here."""
        from fr.ops.gate import head_manual_ticks

        t = self._gate.target
        if t.plan_rel is None:  # a planless run has no phase to tick
            return set()
        ticks = head_manual_ticks(self._tree, self._head, t.run, t.plan_rel)
        ticks |= self._earlier.manual_ticks()
        return ticks | (set(self._pin.manual_ticks) if self._pin else set())


@dataclass(frozen=True)
class _PinTree:
    """The ops workspace's own files, with `show` reading an artifact of the run at a commit of
    the artifact checkout: what `head_manual_ticks` compares. A path names the artifact as a
    `repo` checkout would."""

    path: Path
    checkout: ArtifactCheckout

    def show(self, ref: str, rel: str) -> str | None:
        from fr.settings import SettingsError
        from fr.triage.gitseam import GitError

        folder, _, name = rel.rpartition("/")
        found = id_of_rel(folder)
        if found is None:
            return None
        try:
            names = self.checkout.names_of(*found)
            return self.checkout.view(ref).artifact(found[0], *names).get(name)
        except SettingsError as exc:
            raise GitError(str(exc)) from exc


def exclusions(gate: Gate, tree: OpsTree) -> Exclusions:
    """THE read every head reader goes through (R7, R8). Under repo, the PR head's sets.
    Under quiet and stealth, also the artifact pin's: the walks in every feature's
    acceptance fragments there, the run's spec- and plan-journal entries and the `[manual]`
    ticks in its feature root. Every R8 failure refuses (exit 2), never an empty exclusion:
    no pin, a pin that is not a commit of the artifact checkout or not an ancestor of its
    tip, a fragment, journal or phase file there that does not parse."""
    co = artifact_checkout(gate)
    return Exclusions(gate, tree, None if co is None else _at_pin(gate, tree, co))


def _at_pin(gate: Gate, tree: OpsTree, co: ArtifactCheckout) -> _AtPin:
    from fr.acceptance.model import AcceptanceError
    from fr.ops.gate import StageFailed, _spec_slug, head_manual_ticks
    from fr.triage.gitseam import GitError

    t = gate.target
    pin = _checked_pin(gate, co)
    try:
        slug = _spec_slug(t.run)
        ticks = (
            head_manual_ticks(
                _PinTree(tree.path, co), pin, t.run, t.plan_rel, where="the artifact pin's"
            )
            if t.plan_rel is not None
            else set()
        )
        return _AtPin(
            frozenset(_pin_entries(co, pin, "spec", slug) if slug else ()),
            frozenset(_pin_entries(co, pin, *t.evidence)),
            {r: frozenset(w) for r, w in _pin_walks(co, pin).items()},
            frozenset(ticks),
        )
    except StageFailed:
        raise
    except (GitError, AcceptanceError, OSError) as exc:
        raise _refusal(
            f"the evidence at the artifact pin {pin[:12]} cannot be read ({exc}); nothing it "
            "carries can be told apart from the stage's own"
        ) from exc


def _known_pin(gate: Gate) -> str | None:
    """The one pin `--artifact-pin` would accept, read from the artifact checkout's local
    and already-fetched tips (no network in a refusal), or None when no stage has written
    there yet or it cannot be read (lens l-docs-accuracy-r2)."""
    try:
        co = artifact_checkout(gate)
        if co is None:
            return None
        for tip in reversed(co.tips()):  # the fetched tip first, when it differs
            if (found := required_pin(gate, co, tip)) is not None:
                return found
    except Exception:  # noqa: BLE001 — a hint only: the refusal stands without it
        return None
    return None


def _fix(gate: Gate) -> str:
    run = gate.target.run.run
    if (sha := _known_pin(gate)) is None:
        return (
            f"no stage has written on the artifact branch yet, so stage 1 records it itself "
            f"(`fr ops gate {gate.target.rerun}`); if a stage wrote on another clone, fetch "
            "the artifact branch and re-run"
        )
    return (
        f"record it with `{gate.COMMAND} --run {run} --artifact-pin {sha}`: the commit of the "
        "artifact branch before the stage's first ledger entry"
    )


def _own_walk(gate: Gate) -> bool:
    """A tester walk on its own evidence branch (a run with no ops-post gate)."""
    return getattr(gate, "ops_post", True) is False


def _own_walk_fix(gate: Gate) -> str:
    """The remedy for a tester-only run with no pin (lens l-docs-accuracy-r1): such a walk
    records the pin itself whenever it starts with nothing recorded, and only the DevOps
    stage writes the ledger `--artifact-pin` is judged by, so a walk that started before
    the pin existed starts again."""
    run = gate.target.run.run
    path = getattr(getattr(gate, "tester", None), "path", "its host state")
    return (
        "a run with no ops-post gate records the pin when its tester walk starts with nothing "
        f"recorded, and this walk started before; remove the walk's host state ({path}), then "
        f"run `fr tester gate --run {run} --yes`: it pins the artifact branch's tip and walks "
        "again (outcomes recorded before that pin count for nothing)"
    )


def _no_pin_fix(gate: Gate) -> str:
    """What records a missing pin. On the ops branch the tester walk reads the DevOps
    stage's evidence, so DevOps stage 1 records it (review p4-r5); a tester-only walk
    records its own."""
    run = gate.target.run.run
    if getattr(gate, "ops_post", False):
        sha = _known_pin(gate)
        when = (
            f" (stage 1 already ran: `fr ops gate --run {run} --artifact-pin {sha}`)"
            if sha is not None
            else ""
        )
        return f"DevOps stage 1 records it: run `fr ops gate --run {run} --yes`{when}"
    if _own_walk(gate):
        return _own_walk_fix(gate)
    return _fix(gate)


def missing_pin(gate: Gate) -> Exception:
    """The R8 refusal for a run with no recorded artifact pin (exit 2)."""
    return _refusal(
        f"no artifact pin is recorded for run {gate.target.run.run}, so the evidence the "
        f"artifact branch already carried cannot be told apart from the stage's own; "
        f"{_no_pin_fix(gate)}"
    )


def _checked_pin(gate: Gate, co: ArtifactCheckout) -> str:
    """The recorded pin, once it is a commit of *co* and an ancestor of its tip (R8)."""
    from fr.triage.gitseam import GitError

    pin = gate.state.artifact_pin()
    if pin is None:
        raise missing_pin(gate)
    if not co.is_commit(pin):
        raise _refusal(f"the artifact pin {pin!r} is not a commit of {co.toplevel}; {_fix(gate)}")
    try:
        tips = co.tips()
    except GitError as exc:
        raise _refusal(f"the artifact checkout {co.toplevel} has no readable tip: {exc}") from exc
    if not any(co.is_ancestor(pin, tip) for tip in tips):
        raise _refusal(
            f"the artifact pin {pin[:12]} is not an ancestor of the artifact checkout's tip "
            f"{tips[0][:12]}; {_fix(gate)}"
        )
    return pin


def journal_rels(co: ArtifactCheckout, scope: str, slug: str) -> list[str]:
    """Every place of the run's *scope* journal, relative to *co*'s toplevel: where it is, and
    where it was before its plan was renamed or the branch converted."""
    from fr.journal.model import journal_kinds
    from fr.ops.placement_writes import old_journal_rels

    names = co.names_of(journal_kinds(scope)[0], slug)
    rels = old_journal_rels(co, scope, names)
    if feature_at(co.toplevel / co.feature_rel) is not None:
        layout, kind = co.layout, journal_kinds(scope)[0]
        parts = [*layout.journal_parts(kind, slug), *layout.renamed_from(kind, slug)]
        rels = [*(p.relative_to(co.toplevel).as_posix() for p in parts), *rels]
    return rels


def _pin_journal(co: ArtifactCheckout, ref: str, scope: str, slug: str) -> list[JournalEntry]:
    """The run's *scope* journal entries at *ref*, what was recorded after the merge among
    them; one that does not parse refuses (exit 2)."""
    from fr.journal.model import JournalParseError, parse_journal

    entries: list[JournalEntry] = []
    for path in journal_rels(co, scope, slug):
        text = co.show(ref, path)
        if not text:
            continue
        try:
            entries += parse_journal(text)
        except JournalParseError as exc:
            raise _refusal(
                f"the journal {path} at {ref[:12]} of the artifact branch cannot be read "
                f"({exc}); nothing it carries can be told apart from the stage's own evidence"
            ) from exc
    return entries


def _pin_entries(co: ArtifactCheckout, pin: str, scope: str, slug: str) -> set[str]:
    """The ids of the run's *scope* journal entries at *pin*, live and archived."""
    return {e.id for e in _pin_journal(co, pin, scope, slug)}


def journal_entry_ids(co: ArtifactCheckout, ref: str, scope: str, slug: str) -> set[str]:
    """The ids of the run's *scope* journal entries at commit *ref* of the artifact branch,
    live and archived (the refresh's pending update, review p4-r7); one that does not parse
    refuses (exit 2)."""
    return _pin_entries(co, ref, scope, slug)


def working_entry_ids(co: ArtifactCheckout, scope: str, slug: str) -> set[str]:
    """The ids of the run's *scope* journal entries in the artifact checkout's working tree,
    live and archived: what the stage reads now. One that does not parse refuses (exit 2)."""
    from fr.journal.model import JournalParseError, parse_journal

    ids: set[str] = set()
    for rel in journal_rels(co, scope, slug):
        path = co.toplevel / rel
        try:
            if path.is_file():
                ids |= {e.id for e in parse_journal(path.read_text())}
        except (OSError, JournalParseError) as exc:
            raise _refusal(f"the journal {path} cannot be read: {exc}") from exc
    return ids


def _pin_walks(co: ArtifactCheckout, pin: str) -> dict[str, set[Walk]]:
    """Row id -> the walks every feature's acceptance fragments carry at *pin*
    (`fr.acceptance.walks.view_walks`); a fragment there that does not parse refuses."""
    from fr.acceptance.model import AcceptanceError
    from fr.acceptance.walks import view_walks

    try:
        return view_walks(co.view(pin))
    except AcceptanceError as exc:
        raise _refusal(
            f"the acceptance fragments at the artifact pin {pin[:12]} cannot be read ({exc}); "
            "their walks cannot be told apart from the stage's own"
        ) from exc


STAGE_WRITTEN_PREFIXES = ("gate-stage-",)
"""The journal entry ids that mark a stage's first write (R8): the DevOps stage's audit
ledger, `gate-stage-<n>[-<k>]` (`fr.ops.gate.STAGE_PREFIX`), which only a stage's finish
writes. Test Plan outcomes (`test-plan-step-<n>`), op evidence (`op-<op>-<n>`, kind `op`) and
trust grants (`op-trust-<n>`) are NOT counted: a feature run writes entries of the same shape
before the stage begins, and counting one would move the pin earlier, so evidence the feature
wrote after it would count inside the stage. The limit, stated: under quiet and stealth the
artifact branch has no author separation, so a writer who forges a ledger entry is not
stopped here."""


def stage_written(entry: JournalEntry) -> bool:
    """Whether *entry* is a stage's ledger entry, or a resolution record of one."""
    resolved = entry.resolves or ""
    return entry.id.startswith(STAGE_WRITTEN_PREFIXES) or resolved.startswith(
        STAGE_WRITTEN_PREFIXES
    )


def required_pin(gate: Gate, co: ArtifactCheckout, tip: str) -> str | None:
    """The one pin `--artifact-pin` accepts (R8, review p4-r3): the parent of the commit,
    on *tip*'s history, that introduced the run's earliest `gate-stage-<n>` ledger entry in
    its spec or plan journal (live or archived; `stage_written`); None while no stage has
    finished there.

    Only a stage 1 that ran before fr recorded pins needs one by hand, and it committed its
    op records with that entry. One that runs now records its pin before anything else, so
    its separately committed records (`fr.ops.record_commit`) sit below a pin chosen here
    only when the host state was lost; they then stop counting, which fails closed (review
    d-r5). An op record's commit is not stepped over: the feature run writes the same
    commits, and its evidence must stay excluded."""
    from fr.ops.gate import _spec_slug

    t = gate.target
    slug = _spec_slug(t.run)
    scopes = [t.evidence, *([("spec", slug)] if slug else [])]
    rels = [r for scope, name in scopes for r in journal_rels(co, scope, name)]
    commits = co.log(tip, rels)
    for commit in commits:
        if any(
            stage_written(e)
            for scope, name in scopes
            for e in _pin_journal(co, commit, scope, name)
        ):
            parent = co.parent(commit)
            if parent is None:
                raise _refusal(
                    f"the stage's first write {commit[:12]} is the artifact branch's first "
                    "commit, so no commit before it can be the pin"
                )
            return parent
    return None


def record_pin(gate: Gate, sha: str) -> None:
    """`--artifact-pin <sha>` (R8): record the pin for a run whose stage 1 already ran,
    after the merge too. Fetches the artifact branch into its remote-tracking ref (the
    checkout does not move) and writes the host state only. It accepts exactly one sha,
    `required_pin` at the fetched tip, and refuses (exit 2), naming the right sha or the
    remedy: under repo placement, a pin already recorded as another commit, a failed
    fetch, any other sha, and a run no stage has written for yet (stage 1 records the pin
    itself)."""
    from fr.ops.gate import valid_sha

    t = gate.target
    if t.placement == paths.REPO:
        raise _refusal(
            f"run {t.run.run} is kept under placement repo: the PR head is its only exclusion, "
            "and there is no artifact pin to record"
        )
    if _own_walk(gate):  # l-docs-accuracy-r1: no ledger entry to judge a hand-given pin by
        raise _refusal(
            f"`--artifact-pin` applies to a run with an ops-post gate only; {_own_walk_fix(gate)}"
        )
    sha = valid_sha(sha, "the artifact pin")
    recorded = gate.state.artifact_pin()
    if recorded == sha:
        gate.say(f"artifact pin {sha[:12]} is already recorded; nothing changed")
        return
    if recorded is not None:
        raise _refusal(
            f"an artifact pin is already recorded for run {t.run.run} ({recorded[:12]}); a "
            "recorded pin never moves"
        )
    co = artifact_checkout(gate)
    assert co is not None  # not repo placement
    from fr.triage.gitseam import GitError

    tip = co.fetch()
    try:
        wanted = required_pin(gate, co, tip)
    except GitError as exc:
        raise _refusal(f"cannot read the artifact branch's history at {tip[:12]}: {exc}") from exc
    if wanted is None:
        raise _refusal(
            f"no stage has recorded a gate-stage entry for run {t.run.run} on the artifact branch "
            "yet, so "
            f"there is no pin to record by hand: stage 1 records it itself (`fr ops gate "
            f"{t.rerun}`)"
        )
    if sha != wanted:
        raise _refusal(
            f"{sha[:12]} is not the artifact pin of run {t.run.run}: the only one is {wanted}, "
            "the commit before the stage's first ledger entry"
        )
    gate.state.set_artifact_pin(sha)
    if gate.state.artifact_seen() is None:
        gate.state.set_artifact_seen(sha)
    gate.say(f"artifact pin {sha[:12]} recorded for run {t.run.run}")


def outcome_pin_args(gate: Gate) -> list[str]:
    """The `fr closeout outcome --ran` arguments that exclude the artifact pin's walks too
    (review p4-r4): `--artifact-pin <pin>` under quiet and stealth, once the pin is checked
    (R8 refuses here otherwise); none under repo."""
    co = artifact_checkout(gate)
    return [] if co is None else ["--artifact-pin", _checked_pin(gate, co)]


def pin_walks(root: Path, sha: str) -> dict[str, set[Walk]]:
    """Row id -> the walks every feature's acceptance fragments carry at artifact pin *sha*,
    for the checkout at *root* (`fr closeout outcome --artifact-pin`, review p4-r4): its
    artifact space's checkout, under quiet or stealth. Refuses (exit 2) under repo, and for
    a *sha* that is not a commit there or not an ancestor of its tip, or whose fragments
    do not parse: never an empty exclusion."""
    from fr.ops.gate import valid_sha
    from fr.settings import SettingsError
    from fr.triage.gitseam import GitError

    sha = valid_sha(sha, "--artifact-pin")
    try:
        space = paths.space_for(Path(root), create=False)
        if space.placement == paths.REPO:
            raise _refusal("--artifact-pin applies under placement quiet or stealth only")
        feature = paths.feature_root(space)
        top = Path(_toplevel(feature if feature.is_dir() else space.root))
        rel = feature.resolve().relative_to(top.resolve()).as_posix()
        co = ArtifactCheckout(top, rel, space.placement, Path(root))
        if not co.is_commit(sha) or not any(co.is_ancestor(sha, t) for t in co.tips()):
            raise _refusal(
                f"the artifact pin {sha[:12]} is not a commit of {top} on its tip's history"
            )
        return _pin_walks(co, sha)
    except (SettingsError, GitError, OSError, ValueError) as exc:
        raise _refusal(f"the artifact pin {sha[:12]} cannot be read: {exc}") from exc
