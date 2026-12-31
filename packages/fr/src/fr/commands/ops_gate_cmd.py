"""`fr ops gate --run <id>` — the DevOps stage (spec 2026-10-22-fr-ops R15, §I).

The sequencer is `fr.ops.gate`; this module resolves the run and wires the real
ports: `fr.triage.gitseam` runs git and this `fr` (on the harness host, in the base
checkout or the ops workspace), the forge is the `GhClient` adapter, and the
operator's terminal is `fr.ops.apply.TtyPrompt`. It refuses a non-interactive context
(the artifact gate's `is_interactive`: that is how a delivering agent is kept out),
previews by default and acts with `--yes`. Registered on `fr ops` by `ops_cmd`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, NoReturn

import typer

from fr.commands.common import echo
from fr.git_policy.writer import RemoteWriteGate, gate_for

if TYPE_CHECKING:
    from fr.ops.gate import Gate, GateTarget
    from fr.ops.load import LoadedOp
    from fr.ops.placement import Located
    from fr.run.model import RunState


def _refuse(message: str) -> NoReturn:
    echo(f"fr ops gate: {message}", err=True)
    raise typer.Exit(code=2)


def gate_mutation(yes: bool, artifact_pin: str | None, exception: object | None) -> bool:
    """Both walkers can preview without a terminal, never pin or change ordering/state."""
    return yes or artifact_pin is not None or exception is not None


def _interactive() -> bool:
    """An operator at a terminal (the artifact gate's predicate); a seam for tests."""
    from fr.artifacts.trigger import is_interactive

    return is_interactive()


def _forge(root: Path) -> Any:
    """The adapter for the forge the checkout at *root* declares; a seam for tests."""
    from fr.hostclient import client_for_repo

    return client_for_repo(root)


def _prompt() -> Any:
    from fr.ops.apply import TtyPrompt

    return TtyPrompt()


def _remote_gate(root: Path, prompt: Any) -> RemoteWriteGate:
    """The invocation's git.push/git.pr gate, asking through the gate's own *prompt* (spec
    2026-11-30-push-settings-gate R7); an unreadable settings file is refused (exit 2)."""
    from fr.settings import SettingsError

    try:
        return gate_for(root, prompt=prompt)
    except SettingsError as exc:
        _refuse(str(exc))


def head_files(cwd: Path, ref: str, folder: str) -> list[str]:
    """The paths of the files directly in *folder* at *ref* (`git ls-tree`), sorted; `[]`
    when *ref* has no such folder. An unknown *ref* is a `GitError`."""
    from fr.triage.gitseam import git_bytes

    out = git_bytes(["ls-tree", "-z", "--name-only", "--end-of-options", ref, "--",
                     f"{folder.rstrip('/')}/"], cwd)  # fmt: skip
    return sorted(p.decode("utf-8", "surrogateescape") for p in out.split(b"\0") if p)


class OpsWorkspace:
    """The ops workspace on the host: git through `gitseam.Worktree`, and this `fr`
    with the workspace as its checkout."""

    def __init__(self, path: Path) -> None:
        from fr.triage.gitseam import Worktree

        self.path = path
        self._tree = Worktree(path)

    def head(self) -> str:
        return self._tree.head()

    def branch(self) -> str:
        """The branch checked out here (`HEAD` when detached): the tester walker records
        only on its evidence branch (R11)."""
        from fr.triage.gitseam import git

        return git(["rev-parse", "--abbrev-ref", "HEAD"], self.path).strip()

    def show(self, ref: str, path: str) -> str | None:
        return self._tree.show(ref, path)

    def list_files(self, ref: str, folder: str) -> list[str]:
        return head_files(self.path, ref, folder)

    def fr(self, args: Sequence[str], *, terminal: bool = False) -> tuple[int, str]:
        from fr.triage.gitseam import run_this_fr

        return run_this_fr(list(args), self.path, terminal=terminal)

    def commit_paths(self, paths: list[str], message: str) -> str | None:
        return self._tree.commit_paths(paths, message)

    def rebase_onto(self, new_base: str, upstream: str) -> None:
        from fr.triage.gitseam import git

        git(["fetch", "--quiet", "origin"], self.path)
        self._tree.rebase_onto(new_base, upstream)

    def reset_to(self, ref: str) -> None:
        """Stage 3 under quiet and stealth (spec 2026-12-01-gate-blockers-shared R14): the
        ops branch to *ref*, `--keep` so an uncommitted change is refused, never lost."""
        from fr.triage.gitseam import git

        git(["fetch", "--quiet", "origin"], self.path)
        git(["reset", "--quiet", "--keep", ref], self.path)

    def take_files_of(self, ref: str, message: str) -> None:
        import os

        from fr.triage.gitseam import GitError, git, git_bytes

        def names(*args: str) -> set[str]:
            out = git_bytes([*args], self.path).split(b"\0")
            return {os.fsdecode(p).rstrip("/") for p in out if p}

        def under(path: str) -> list[str]:
            """*path* and each folder above it, in one case: a disk may ignore case."""
            parts = path.casefold().split("/")
            return ["/".join(parts[:n]) for n in range(1, len(parts) + 1)]

        tip = git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], self.path).strip()
        added = names("diff", "-z", "--name-only", "--no-renames", "--diff-filter=A", "HEAD", tip)
        # What HEAD does not hold (untracked, ignored or only staged) no commit can give back,
        # and `--keep` does not refuse over all of it: the file a new one would replace, one
        # where its folder goes, or one in a folder where it goes.
        mine = names("ls-files", "-z", "--cached", "--others")
        mine -= names("ls-tree", "-r", "-z", "--name-only", "HEAD")
        files = {p.casefold() for p in added}
        taken = {d for p in added for d in under(p)}
        lost = sorted(p for p in mine if p.casefold() in taken or files.intersection(under(p)))
        if lost:
            raise GitError(f"{lost[0]} is here, in no commit, and {ref} has files in its place")
        commit = git(["commit-tree", f"{tip}^{{tree}}", "-p", "HEAD", "-p", tip, "-m", message],
                     self.path).strip()  # fmt: skip
        git(["reset", "--quiet", "--keep", commit], self.path)

    def is_ancestor(self, sha: str) -> bool:
        from fr.ops.gate import SHA_RE
        from fr.triage.gitseam import GitError, git, git_ok

        if not SHA_RE.match(sha or ""):
            raise GitError(f"{sha!r} is not a full commit sha")
        git(["fetch", "--quiet", "origin"], self.path)  # objects only, as merge_commit
        return git_ok(["merge-base", "--is-ancestor", sha, "HEAD"], self.path)

    def here(self, shas: Sequence[str]) -> bool:
        from fr.ops.gate import SHA_RE
        from fr.triage.gitseam import git_ok

        return all(
            SHA_RE.match(s) and git_ok(["cat-file", "-e", f"{s}^{{commit}}"], self.path)
            for s in shas
        )

    def show_bytes(self, ref: str, path: str) -> bytes | None:
        from fr.triage.gitseam import show_bytes

        return show_bytes(self.path, ref, path)

    def made_on(self, branch: str) -> frozenset[str]:
        from fr.ops.own_records import made_on

        return made_on(self.path, branch)

    def follows(self, head: str, earlier: Sequence[str]) -> bool:
        from fr.triage.gitseam import git_ok

        return all(git_ok(["merge-base", "--is-ancestor", e, head], self.path) for e in earlier)

    def replay_bound(self, head: str, earlier: Sequence[str]) -> str:
        return self._tree.replay_bound(head, earlier)

    def holds(self, head: str, earlier: Sequence[str]) -> bool:
        from fr.triage.gitseam import git, git_ok

        if self.branch() == "HEAD":  # detached: a rebase is half-way
            return False
        if git_ok(["rev-parse", "--quiet", "--verify", "MERGE_HEAD"], self.path):
            return False  # a merge is
        if self.head() == head:
            return True
        if not earlier or not self.here(earlier) or not self.is_ancestor(head):
            return False

        def beyond(*args: str) -> set[str]:
            return set(git(["rev-list", *args, f"^{head}"], self.path).split())

        if beyond("HEAD") & beyond(*earlier):
            return False
        # a plain rebase copied the old commits: `=` marks one whose patch an earlier head has too
        return not any(
            line.startswith("=")
            for e in earlier
            for line in beyond("--cherry-mark", "--right-only", "--no-merges", f"{e}...HEAD")
        )

    def in_default(self, sha: str, default: str) -> bool:
        from fr.ops.gate import SHA_RE
        from fr.triage.gitseam import GitError, git, git_ok

        if not SHA_RE.match(sha or ""):
            raise GitError(f"{sha!r} is not a full commit sha")
        git(["fetch", "--quiet", "origin"], self.path)
        return git_ok(["merge-base", "--is-ancestor", sha, f"origin/{default}"], self.path)

    def merge_commit(self, sha: str, message: str) -> str:
        from fr.ops.gate import SHA_RE, MergeConflict
        from fr.triage.gitseam import GitError, git, git_ok

        if not SHA_RE.match(sha or ""):
            raise GitError(f"{sha!r} is not a full commit sha; nothing merged")
        # objects only: the merge takes the pinned sha, never whatever origin points at now
        git(["fetch", "--quiet", "origin"], self.path)
        if not git_ok(["cat-file", "-e", f"{sha}^{{commit}}"], self.path):
            raise GitError(f"{sha} is not a commit here; nothing merged")
        conflicted = self._tree.merge(sha)
        if conflicted:
            self._tree.abort_merge()
            raise MergeConflict(conflicted)
        if not git_ok(["rev-parse", "--quiet", "--verify", "MERGE_HEAD"], self.path):
            return self._tree.head()  # *ref* is already in the ops branch: nothing to merge
        git(["commit", "--no-verify", "--quiet", "--no-edit", "-m", message], self.path)
        return self._tree.head()

    def remote_head(self, branch: str) -> str | None:
        from fr.triage.gitseam import git

        out = git(["ls-remote", "origin", f"refs/heads/{branch}"], self.path).split()
        return out[0] if out else None

    def product_changes(
        self, default: str, since: str | None = None
    ) -> tuple[list[str], list[str]]:
        """R8a (spec 2026-12-03-metadata-off-product-branch): what the ops branch's own
        commits changed since *since* (the head an earlier code PR carried, p9-r4), else since
        it forked from `origin/<default>`, and that still differs from that tip (a change the
        default branch already holds is not carried again), and the
        workspace's uncommitted paths, untracked ones included. NUL-separated, quoting off,
        renames off, so a moved file names both sides."""
        from fr.triage.gitseam import git, git_bytes

        def entries(*argv: str) -> list[str]:
            out = git_bytes(["-c", "core.quotePath=false", *argv], self.path)
            return [p.decode("utf-8", "surrogateescape") for p in out.split(b"\0") if p]

        git(["fetch", "--quiet", "origin"], self.path)
        base = f"origin/{default}"
        if since is None:
            own = entries("diff", "-z", "--name-only", "--no-renames", "--merge-base",
                          "--end-of-options", base, "HEAD")  # fmt: skip
        else:
            own = entries("diff", "-z", "--name-only", "--no-renames", "--end-of-options",
                          since, "HEAD")  # fmt: skip
        differs = entries("diff", "-z", "--name-only", "--no-renames", "--end-of-options",
                          base, "HEAD")  # fmt: skip
        status = entries("status", "-z", "--porcelain", "--untracked-files=all", "--no-renames")
        return sorted(set(own) & set(differs)), sorted({e[3:] for e in status if len(e) > 3})

    def push(self, branch: str, lease: str | None = None) -> None:
        """fr owns the ops branch and stage 3 rebases it, so a later push replaces it, but
        only while the remote is still at the sha fr last pushed (`--force-with-lease`);
        the first push creates it, refusing a branch someone else already holds."""
        from fr.triage.gitseam import GitError, git, git_ok

        ref = f"refs/heads/{branch}"
        if lease is None:
            if git_ok(["ls-remote", "--exit-code", "origin", ref], self.path):
                raise GitError(f"origin already has {branch} and fr never pushed it; refusing")
            git(["push", "origin", f"HEAD:{ref}"], self.path)
            return
        git(["push", f"--force-with-lease={ref}:{lease}", "origin", f"HEAD:{ref}"], self.path)


class HostCheckout:
    """The base checkout `fr isolation …` runs against, on the harness host."""

    def __init__(self, primary: Path) -> None:
        self.primary = primary

    def fr(self, args: Sequence[str], *, terminal: bool = False) -> tuple[int, str]:
        from fr.triage.gitseam import run_this_fr

        return run_this_fr(list(args), self.primary, terminal=terminal)

    def fetch(self, ref: str, *, strict: bool = False) -> None:
        from fr.triage.gitseam import GitError, git

        try:
            git(["fetch", "--quiet", "origin", "--end-of-options", ref], self.primary)
        except GitError as exc:  # a deleted branch: the PR head may still be here
            if strict:
                raise
            echo(f"fr ops gate: warning: {exc}", err=True)

    def materialise(self, ref: str, paths: Sequence[str]) -> Path:
        """*paths* as *ref* carries them, in a fresh temporary directory: one `git archive
        <ref> -- <paths>` read in process. A path absent at *ref* is skipped; only regular
        files are written, each checked to land inside the directory (review p1-r4), so a
        crafted tree entry cannot escape it. Tar keeps names raw, so a non-ASCII path
        needs no unquoting (p1-r2). Any failure removes the directory and re-raises (p1-r3)."""
        import io
        import shutil
        import tarfile
        import tempfile

        from fr.triage.gitseam import GitError, git_bytes, git_ok

        present = [p for p in paths if git_ok(["cat-file", "-e", f"{ref}:{p}"], self.primary)]
        out = Path(tempfile.mkdtemp(prefix="fr-ops-gate-head-"))
        try:
            if present:
                # `git archive` takes no `--`: every word after the tree-ish is a pathspec,
                # and --end-of-options keeps a ref from reading as an option.
                blob = git_bytes(["archive", "--format=tar", "--end-of-options", ref,
                                  *present], self.primary)  # fmt: skip
                root = out.resolve()
                with tarfile.open(fileobj=io.BytesIO(blob), mode="r:") as tar:
                    for member in tar.getmembers():
                        if not member.isfile():
                            continue
                        dest = (root / member.name).resolve()
                        if not dest.is_relative_to(root):
                            raise GitError(f"{ref}: {member.name!r} would land outside the tree")
                        data = tar.extractfile(member)
                        if data is None:
                            raise GitError(f"{ref}:{member.name} could not be read")
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(data.read())
        except BaseException:
            shutil.rmtree(out, ignore_errors=True)
            raise
        return out

    def changed_paths(self, base: str, head: str, paths: Sequence[str]) -> list[str]:
        from fr.triage.gitseam import git

        # --merge-base: what *head* changed since it forked from *base* (gh#1266), not
        # what *base* gained since; the two revisions stay separate argv entries, so
        # --end-of-options still guards each one.
        out = git(["diff", "--name-only", "--merge-base", "--end-of-options", base, head,
                   "--", *paths], self.primary)  # fmt: skip
        return [line for line in out.splitlines() if line]

    def differing_paths(self, base: str, head: str, paths: Sequence[str]) -> list[str]:
        from fr.triage.gitseam import git

        out = git(["diff", "--name-only", "--end-of-options", base, head, "--", *paths],
                  self.primary)  # fmt: skip
        return [line for line in out.splitlines() if line]

    def rev_parse(self, ref: str) -> str | None:
        from fr.triage.gitseam import GitError, git

        try:
            out = git(["rev-parse", "--verify", "--quiet", "--end-of-options",
                       f"{ref}^{{commit}}"], self.primary)  # fmt: skip
        except GitError:
            return None
        return out.strip() or None

    def origin_head(self) -> str | None:
        from fr.triage.gitseam import GitError, git

        try:
            out = git(["symbolic-ref", "--short", "refs/remotes/origin/HEAD"], self.primary)
        except GitError:
            return None
        name = out.strip()
        return name.removeprefix("origin/") or None

    def patch_id(self, head: str, default: str) -> str | None:
        from fr.triage.gitseam import Checkout, GitError

        try:
            checkout = Checkout.at(self.primary)
            checkout.refresh_remote_branch(default)
            return checkout.patch_id(head, f"origin/{default}")
        except GitError:
            return None

    def clean_succession(self, verified: str, head: str) -> bool:
        from fr.triage.gitseam import Checkout, GitError

        try:
            return Checkout.at(self.primary).landed_succession(verified, head)
        except GitError:
            return False

    def proof_covers(self, proved: str, head: str, at: Path) -> bool:
        from fr.git import GitUnavailableError
        from fr.ops.gate import StageFailed
        from fr.triage.gitseam import Checkout, GitError

        try:
            return Checkout.at(at).proof_covers(proved, head)
        except (GitError, GitUnavailableError, OSError, UnicodeDecodeError) as exc:
            raise StageFailed(
                f"cannot tell whether the PR's head {head[:12]} is still the build proven at "
                f"{proved[:12]}: {exc}"
            ) from exc

    def review_covers(self, reviewed: str, tree: str, head: str) -> bool:
        from fr.git import GitUnavailableError
        from fr.ops.gate import StageFailed
        from fr.triage.gitseam import Checkout, GitError

        try:
            return Checkout.at(self.primary).review_covers(reviewed, tree, head)
        except (GitError, GitUnavailableError) as exc:
            raise StageFailed(
                f"cannot tell whether the fix's review covers the PR's head {head[:12]}: {exc}; "
                "nothing was brought up"
            ) from exc

    def queue_configured(self, default: str) -> bool:
        """Three answers (l-errors-r5): True (`queue:` declared), False (`.fr/triage.yaml` is
        absent from the freshly fetched default branch, or has no block), and a read that
        failed, which stops the stage with the error: an unreadable config is never "merge
        by hand". Under quiet and stealth the file is the configuration branch's
        (`fr.config.space.at_default`)."""
        import yaml

        from fr.config.space import config_space, rel
        from fr.ops.gate import StageFailed
        from fr.settings import SettingsError
        from fr.triage.gitseam import Checkout, GitError, git, git_ok

        at = f"origin/{default}"
        try:
            Checkout.at(self.primary).refresh_remote_branch(default)
            space = config_space(self.primary)
            if space.ref is None:
                path = space.tree_path("triage")
                if not git_ok(["cat-file", "-e", f"{at}:{path}"], self.primary):
                    return False
                text: str | None = git(["show", f"{at}:{path}"], self.primary)
            else:
                from fr.config.protection import read_checked

                at = space.ref
                space.at_default("triage")  # a missing configuration space refuses first
                text = read_checked(  # the freshly fetched tip, protected (p3-r2)
                    space, None, "triage", "release to the merge queue its `queue:` names",
                    guarded=lambda t: "queue" in (yaml.safe_load(t) or {}),
                )  # fmt: skip
            if text is None:
                return False
            data = yaml.safe_load(text)
        except (GitError, yaml.YAMLError, SettingsError) as exc:
            raise StageFailed(
                f"cannot read {rel('triage')} at {at} to tell whether the merge queue serves "
                f"this repo: {exc}; nothing released"
            ) from exc
        return isinstance(data, dict) and isinstance(data.get("queue"), dict)

    def workspace(self, branch: str) -> OpsWorkspace | None:
        from fr.isolation.types import load_state

        state = load_state(self.primary, branch)
        if state is None or not Path(state.worktree).is_dir():
            return None
        return OpsWorkspace(Path(state.worktree))


def _profile(root: Path, named: str | None) -> str:
    from fr.ops.profile import ProfilesUnreadError, ops_profiles

    try:
        names = ops_profiles(root)
    except ProfilesUnreadError as exc:
        _refuse(f"{exc}; nothing done")
    if named is not None:
        if named not in names:
            _refuse(
                f"{named!r} is not a profile declared `ops: true` ({', '.join(names) or 'none'})"
            )
        return named
    if not names:
        _refuse(
            "no profile here is declared `ops: true`. On a new branch cut from the "
            'default branch, run `fr init scaffold --ops --profile <name> --purpose "<one line>"` '
            "(under quiet it prints the files to commit instead of writing them). "
            "Land that profile by its own pull request, then re-run"
        )
    if len(names) > 1:
        _refuse(f"several ops profiles ({', '.join(names)}): pass --profile <name>")
    return names[0]


def locate(root: Path, run: str, stealth: str | None, refuse: Callable[[str], NoReturn]) -> Located:
    """The run for `fr ops gate` / `fr tester gate` under any placement (spec
    2026-12-01-gate-blockers-shared R11, R12), or *refuse* naming why it was not found."""
    from fr.ops.placement import locate_run
    from fr.placement.stealth import parse_ref
    from fr.run.cursors import RunLookupError
    from fr.settings import SettingsError

    try:
        return locate_run(root, run, parse_ref(stealth) if stealth else None)
    except (RunLookupError, SettingsError) as exc:
        refuse(f"{exc}; run it from a checkout that holds the run")


def record_artifact_pin(g: Any, sha: str, refuse: Callable[[str], NoReturn]) -> None:
    """`--artifact-pin` for both gate commands (spec 2026-12-01-gate-blockers-shared R8): the
    host state only, never a stage; a refusal is *refuse*'s exit 2."""
    from fr.ops.gate import StageFailed
    from fr.ops.placement import record_pin

    try:
        record_pin(g, sha)
    except StageFailed as exc:
        refuse(exc.why)


def gate(
    run: Annotated[
        str, typer.Option("--run", help="The delivered run whose DevOps stage this is.")
    ],
    yes: Annotated[bool, typer.Option("--yes", help="Act; without it, preview.")] = False,
    profile: Annotated[
        str | None, typer.Option("--profile", help="The ops profile (default: the only one).")
    ] = None,
    stealth: Annotated[
        str | None,
        typer.Option(
            "--stealth",
            help="Find the run in this stealth tracking repo, as <repo>@<branch> "
            "(default: this workspace's own stealth tracking ref).",
        ),
    ] = None,
    artifact_pin: Annotated[
        str | None,
        typer.Option(
            "--artifact-pin",
            help="Under quiet or stealth, record this commit of the artifact branch as the "
            "run's artifact pin and exit; for a run whose stage 1 ran before it had one.",
        ),
    ] = None,
    gate_unit: Annotated[
        str | None,
        typer.Option(
            "--gate",
            help="Run one unit: ops-pre (stages 1-2, before the merge) or ops-post\\[@<env>] "
            "(stage 3 and that instance's stages 4-6, after it). Default: every stage.",
        ),
    ] = None,
    before: Annotated[
        int | None,
        typer.Option(
            "--before",
            help="With --gate ops-post\\[@<env>]: go ahead of this earlier PR's open post-merge "
            "ops, recorded in this feature's after-merge records. Needs --why.",
        ),
    ] = None,
    why: Annotated[
        str | None, typer.Option("--why", help="The reason for --before, recorded with it.")
    ] = None,
) -> None:
    """The DevOps stage, in 8 recorded stages.

    The stages are pre-merge ops, the release to the merge queue, post-merge ops, the devops
    Test Plan steps, the gate pass, the tester hand-off and the archive. The post-merge ops,
    the ops-post steps and the gate pass run once per ops-post gate instance, the hand-off once
    per tester instance; a held tester instance before the next ops-post instance stops the
    stage with exit 0, naming `fr tester gate --run <id>`.

    Runs on the harness host at a terminal; previews without --yes. The release asks its
    own confirmation even with --yes, and the merge queue lands the PR: re-run once it has.
    A rerun resumes at the first unrecorded stage. Under quiet or stealth, --artifact-pin
    <sha> records the artifact pin of a run whose stage 1 already ran, and exits."""
    from fr.commands.gate_cmd import resolve_target
    from fr.git import repo_root as git_repo_root
    from fr.ops import gate as engine

    if before is not None and (not why or not why.strip()):
        _refuse("--before needs --why: a skip of the landing order is recorded with its reason")
    if gate_mutation(yes, artifact_pin, before) and not _interactive():
        _refuse(
            "the DevOps stage runs only at a terminal (no terminal on stdin and stdout, or "
            "CI is set); nothing done"
        )
    try:
        root = git_repo_root(Path.cwd())
    except Exception:  # noqa: BLE001 — any git failure means "not in a repo"
        _refuse("not inside a git repository")
    located = locate(root, run, stealth, _refuse)
    if artifact_pin is not None and yes:
        _refuse("--artifact-pin records the pin and exits; it takes no --yes")
    unit = _gate_unit(gate_unit) if gate_unit is not None else None
    if before is not None and (unit is None or unit == "ops-pre"):
        _refuse("--before goes with --gate ops-post[@<env>]: only post-merge ops have an order")
    state = located.state
    emitted = {k: v for r in state.steps.values() for k, v in (r.emitted or {}).items()}
    pr = engine.pr_number(emitted.get("pr"))
    if pr is None:
        _refuse(f"run {run} recorded no PR: deliver it first")
    plan_rel = emitted.get("plan")
    debug_journal = (
        None
        if plan_rel
        else _planless_journal(
            root, state, unit, artifact_pin is not None, placement=located.placement, pr=pr
        )
    )
    repo, host = resolve_target(None, None, root)
    chosen = _profile(root, profile)
    if unit is not None:
        _refuse_unserved(root, chosen, unit)
    profiles = _ops_profiles(root)
    target = _target(root, located, repo, pr, plan_rel, debug_journal, chosen)
    prompt = _prompt()
    g = engine.Gate(
        target,
        HostCheckout(target.primary),
        _forge(root),
        prompt,
        echo,
        engine.HostGateState(engine.gate_state_path(target.primary, state.run)),
        _remote_gate(target.primary, prompt),
    )
    if artifact_pin is not None:
        record_artifact_pin(g, artifact_pin, _refuse)
        return
    if yes and (why_not := engine.unsupported_refusal(g.forge)) is not None:
        _refuse(why_not)
    if unit != "ops-pre":  # the post-merge unit and the whole-stage run (review p3-r1)
        g.order = _landing_order(g)
        g.skip = (before, why or "") if before is not None else None
    if unit is None:  # every unit the whole-stage run reaches is one the profile serves
        g.serves = _served_by(profiles, chosen)
    if not yes:
        from fr.ghclient import UnsupportedForgeOperation
        from fr.hostclient import FORGE_ERRORS

        unread: tuple[type[Exception], ...] = (*FORGE_ERRORS, UnsupportedForgeOperation)
        try:
            lines = engine.preview(g)
        except engine.StageFailed as exc:  # an unread label set, a refused read: named
            _refuse(exc.why)
        except unread as exc:  # the forge could not be read: named, never a traceback
            _refuse(f"cannot read PR #{pr} of {repo} on {host}: {exc}; nothing done")
        for line in lines:
            echo(line)
        return
    result = engine.run(g) if unit is None else engine.run(g, unit)
    raise typer.Exit(code=result.code)


def _target(
    root: Path,
    located: Located,
    repo: str,
    pr: int,
    plan_rel: str | None,
    debug_journal: str | None,
    profile: str,
) -> GateTarget:
    from fr.ops.gate import GateTarget
    from fr.run.closeout import primary_checkout

    return GateTarget(
        run=located.state,
        repo=repo,
        pr=pr,
        plan_rel=plan_rel,
        profile=profile,
        primary=primary_checkout(root),
        placement=located.placement,
        owner_branch=located.feature_branch,
        stealth_ref=located.stealth_ref,
        feature_root=located.feature_root,
        debug_journal=debug_journal,
    )


def recorded_open(
    root: Path, state: RunState, repo: str, pr: int, forge: Any, passed: str
) -> list[str]:
    """What is open before the merge although the `ops-pre` pass given for PR head *passed* is on
    the PR, for `fr ops publish`, judged on the PR's live head. First what any machine can tell:
    the product code moved since *passed*, so no proof the pass stood on counts. Then the gate's
    own evidence (`fr.ops.gate.recorded_open`), read where the ops-pre unit left it, and only
    with this host's record of the unit behind that pass. Asks nothing and runs no op.
    `StageFailed` says why it cannot be read."""
    from fr.acceptance.model import AcceptanceError
    from fr.git import GitUnavailableError
    from fr.hostclient import FORGE_ERRORS
    from fr.ops import gate as engine
    from fr.ops.load import OpsLoadError
    from fr.ops.placement import locate_run
    from fr.ops.source import run_source
    from fr.run.cursors import RunLookupError
    from fr.scratch import ScratchError
    from fr.settings import SettingsError
    from fr.triage.gitseam import GitError

    unread: tuple[type[Exception], ...] = (
        AcceptanceError, GitError, GitUnavailableError, OpsLoadError, RunLookupError, ScratchError,
        SettingsError, OSError, ValueError, *FORGE_ERRORS,
    )  # fmt: skip
    emitted = {k: v for r in state.steps.values() for k, v in (r.emitted or {}).items()}
    plan_rel = emitted.get("plan")
    prompt = _prompt()
    try:
        source = run_source(root, state.run, state=state)
        journal = None if plan_rel else source.journal_name
        located = locate_run(root, state.run, None)
        target = _target(root, located, repo, pr, plan_rel, journal, "")
        gate = engine.Gate(
            target, HostCheckout(target.primary), forge, prompt, lambda _line: None,
            engine.HostGateState(engine.gate_state_path(target.primary, state.run)),
            RemoteWriteGate("ask", "ask", prompt),
        )  # fmt: skip
        live = _live_head(gate)
        proven = _proven_ops(source.load().ops)
        moved = engine.build_moved(gate, OpsWorkspace(root), passed, live) if proven else None
        if moved is not None:
            return [f"op {', '.join(proven)}: the pass was given for {passed[:12]}, and {moved}"]
        if (changed := _ops_moved_here(gate, root, passed)) is not None:
            return [changed]
        with _evidence_checkout(gate, root) as tree:
            return engine.recorded_open(gate, tree, live)
    except unread as exc:
        raise engine.StageFailed(str(exc), code=2) from exc


def _proven_ops(ops: Sequence[LoadedOp]) -> list[str]:
    """The pre-merge ops that a pass stood on by a proof or an attestation, which is bound to the
    build (R15): those that name a row which no op closes by a check."""
    pre = [lo.op for lo in ops if lo.op.phase == "pre-merge"]
    checked = {r for op in pre if op.check is not None and not op.is_proof for r in op.rows}
    return [op.id for op in pre if set(op.rows) - checked]


def _ops_moved_here(gate: Gate, root: Path, passed: str) -> str | None:
    """Hold this host's record of the ops-pre unit to the pass given for PR head *passed*: its
    evidence tells nothing of a pass that another machine gave, whether later or with other ops,
    and `StageFailed` says so. The unit must be finished here (`GateState.finished`) for that head
    and for the ops as they are now. Under quiet the ops can move while the head does not. A
    schema-2 pass names the ops it was given for, which are the ones now, so a record of others
    is not the one behind it; a schema-1 pass names none, and the returned line says that they
    moved since this machine passed them."""
    from fr.ops.gate import StageFailed
    from fr.ops.placement import artifact_checkout
    from fr.ops.publish import PASSED_ELSEWHERE
    from fr.ops.refresh import _artifact_drift
    from fr.run.model import workflow_schema

    t, own = gate.target, gate.state.finished()
    given = f"the pass on PR #{t.pr} was given for {passed[:12]}, and this machine"
    if own is None:
        raise StageFailed(f"{given} has no finished record of that unit: {PASSED_ELSEWHERE}")
    if own != passed:
        raise StageFailed(f"{given}'s record of that unit is for {own[:12]}: {PASSED_ELSEWHERE}")
    if (co := artifact_checkout(gate)) is None:
        return None
    if t.planless:  # its ops are the declaration the run pinned; a changed one is delivered again
        return None
    seen = gate.state.artifact_seen() or gate.state.artifact_pin()
    assert seen is not None  # stage 1 pins before anything else, and a pass reads the pin
    d = _artifact_drift(co, OpsWorkspace(root), t.plan, None, seen, co.head(), "pre-merge")
    moved = ", ".join([*d.added, *d.removed, *d.changed])
    if not moved:
        return None
    if workflow_schema(t.run) == 2:
        raise StageFailed(f"{given}'s record of that unit is of other ops: {PASSED_ELSEWHERE}")
    return f"the ops changed since this machine passed them ({moved})"


def _live_head(gate: Gate) -> str:
    """The PR's head as the forge names it now, once the run's branch and the default branch,
    which a merge in it is judged against, were read from `origin` and the commit is here."""
    from fr.ops.gate import StageFailed, valid_sha
    from fr.triage.gitseam import Checkout

    t = gate.target
    head = valid_sha(str(gate.view().get("head_oid") or ""), f"PR #{t.pr}'s head")
    checkout = Checkout.at(t.primary)
    for branch in (t.feature, gate.default):
        checkout.refresh_remote_branch(branch)
    if gate.host.rev_parse(head) is None:
        raise StageFailed(
            f"PR #{t.pr}'s head {head[:12]} cannot be read: it is not on origin/{t.feature}"
        )
    return head


@contextmanager
def _evidence_checkout(gate: Gate, root: Path) -> Iterator[OpsWorkspace]:
    """A checkout that holds what the ops-pre unit recorded: under `repo` the ops branch, in its
    workspace or, without one, in a temporary checkout of it; under quiet the artifact branch,
    which the feature's own checkout *root* reads too."""
    from fr.ops.gate import StageFailed
    from fr.ops.publish import PASSED_ELSEWHERE
    from fr.scratch import detached_worktree

    t = gate.target
    if t.placement != "repo":
        yield OpsWorkspace(root)
        return
    if (up := gate.host.workspace(t.ops_branch)) is not None:
        tree = OpsWorkspace(up.path)
        if (here := tree.branch()) != t.ops_branch:  # a rebase half-way holds only some of it
            raise StageFailed(f"the ops workspace {up.path} is on {here}, not on {t.ops_branch}")
        yield tree
        return
    tip = gate.host.rev_parse(f"refs/heads/{t.ops_branch}")
    if tip is None:
        raise StageFailed(
            f"the evidence is on the branch {t.ops_branch}, which is not here: {PASSED_ELSEWHERE}"
        )
    with detached_worktree(t.primary, tip, "fr-ops-publish-") as path:
        yield OpsWorkspace(path)


def _planless_journal(
    root: Path, state: Any, unit: str | None, pin_only: bool, *, placement: str, pr: int
) -> str:
    """The debug journal of a run that recorded no plan, for its `ops-pre` unit (spec
    2026-12-batch-workflow-solo §D: the existing pre unit serves a planless fix's pinned
    operations). Refuses (exit 2) a run that is no planless fix, a pin that does not hold,
    and every other unit: stages 3-8 read a plan, and a planless run's post-merge ops run
    through `fr ops apply --run` and pass through `fr gate pass`."""
    from fr.ops.source import SourceError, run_source
    from fr.run.followup import after_merge_route, is_debug
    from fr.verification.lifecycle import stealth_unpublished

    if not is_debug(state):
        _refuse(f"run {state.run} recorded no plan")
    if unit != "ops-pre" and not pin_only:
        if placement == "stealth":
            _refuse(stealth_unpublished(state.run, pr))
        _refuse(
            f"run {state.run} has no plan: `fr ops gate` serves only its pre-merge unit "
            f"(`fr ops gate --run {state.run} --gate ops-pre`). After the merge, do its "
            f"post-merge work {after_merge_route(state.run)}"
        )
    try:
        source = run_source(root, state.run, state=state)
    except SourceError as exc:
        _refuse(str(exc))
    assert source.journal_name is not None  # a planless source names its debug journal
    return source.journal_name


def _landing_order(g: Any) -> Callable[[str], list[tuple[int, tuple[str, ...]]]]:
    """The post-merge unit's order read (gates-and-queue R29d): the default branch's
    first-parent log in the base checkout and the forge's gate-labelled merged PRs."""
    from fr.ops.order import earlier_open, order_window
    from fr.triage.gitseam import git

    t = g.target

    def subjects() -> list[str]:
        # the whole log (review p3-r2): a cap would cut off a held PR further back
        out = git(["log", "--first-parent", "--format=%s", f"origin/{g.default}"], t.primary)
        return out.splitlines()

    def read(instance: str) -> list[tuple[int, tuple[str, ...]]]:
        return earlier_open(
            t.repo, t.pr, instance, forge=g.forge, git=subjects,
            window=lambda: order_window(t.primary),
        )  # fmt: skip

    return read


def _ops_profiles(root: Path) -> dict[str, Any]:
    """The declared profiles; unreadable refuses, never "serves every gate"."""
    from fr.ops.profile import ProfilesUnreadError, declared_profiles

    try:
        return declared_profiles(root)
    except ProfilesUnreadError as exc:
        _refuse(f"{exc}; nothing done")


def _refuse_unserved(root: Path, profile: str, unit: str) -> None:
    """Refuse a unit the ops profile's `gates:` does not name (gates-and-queue R29f)."""
    from fr.ops.profile import unserved

    if (why := unserved(_ops_profiles(root), profile, unit)) is not None:
        _refuse(f"{why}; nothing done")


def _served_by(profiles: dict[str, Any], profile: str) -> Callable[[str, bool], str | None]:
    """The whole-stage run's per-unit question (R29f, review p3-r1)."""
    from fr.ops.profile import unserved

    return lambda unit, any_env: unserved(profiles, profile, unit, any_env=any_env)


def _gate_unit(text: str) -> str:
    """`--gate`'s value: `ops-pre`, or an `ops-post[@<env>]` instance (gates-and-queue R29c,
    R29f). An old `devops[@<env>]` is read as `ops-post` (R29b); anything else is refused."""
    from fr.gates import POST_MERGE_OPS_GATE, PRE_MERGE_GATE, GateInstance, gate_of, read_old_gate

    name = read_old_gate(text.strip())
    if name == PRE_MERGE_GATE:
        return name
    try:
        GateInstance.parse(name)
    except ValueError:
        _refuse(f"--gate {text}: not ops-pre or ops-post[@<env>]")
    if gate_of(name) != POST_MERGE_OPS_GATE:
        _refuse(f"--gate {text}: not ops-pre or ops-post[@<env>]")
    return name
