"""Git subprocess wrappers.

Thin wrappers around git commands used by the fr toolchain. The plain wrappers
(`repo_root`, `add`, …) raise subprocess.CalledProcessError on failure.

The fail-closed half (`git_answer`, `remote_name`, `remote_default_ref`) is the
one definition of "which remote-tracking ref is the default branch", shared by
the migration commit guard (`fr.artifacts.commit._default_branch`) and the
archive merge evidence (`fr.archive.merge_evidence`). It returns a
`GitRefusal` rather than guessing, and raises `GitUnavailableError` only when
git could not be run at all.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from fr import git_cache
from fr._hosts import without_url_creds
from fr.ci_env import in_ci

# Repository selectors from `git rev-parse --local-env-vars`. Keep command
# configuration (-c, GIT_CONFIG_COUNT), identity and transport settings: a
# hook can need the same credentials or URL rewrites as its caller.
_REPO_ENV = (
    "GIT_DIR",
    "GIT_COMMON_DIR",
    "GIT_WORK_TREE",
    "GIT_IMPLICIT_WORK_TREE",
    "GIT_PREFIX",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_QUARANTINE_PATH",
    "GIT_SHALLOW_FILE",
    "GIT_GRAFT_FILE",
    "GIT_NO_REPLACE_OBJECTS",
    "GIT_REPLACE_REF_BASE",
    "GIT_CONFIG",
)


def git_env(
    *overrides: Mapping[str, str] | None, source: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Git in the requested checkout, not the one a calling hook exported.

    Start with the child's environment (which may already be restricted).
    Apply fr's own private index, object store or other overrides last. Skip
    optional writes such as status's stat-cache refresh; Git still takes
    required locks for add, commit, update-ref and other writes.
    """
    env = dict(os.environ if source is None else source)
    for name in _REPO_ENV:
        env.pop(name, None)
    env["GIT_OPTIONAL_LOCKS"] = "0"
    for extra in overrides:
        if extra:
            env.update(extra)
    return env


def _run_git(args: list[str], cwd: Path | None = None) -> str:
    """Run a git command and return stdout.

    Built by `git_argv`, like `git_answer`, so fr has ONE git seam and one
    ownership rule (#700): these wrappers once ran bare `git` and failed in a
    foreign-owned container worktree the way `git_answer` used to."""
    here = cwd if cwd is not None else Path.cwd()

    def ask() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            git_argv(here, *args), env=git_env(), capture_output=True, text=True, cwd=cwd
        )

    result = git_cache.answer(here, tuple(args), ask, "run")
    result.check_returncode()
    return str(result.stdout).strip()


def repo_root(cwd: Path | None = None) -> Path:
    """Return the root directory of the current git repository."""
    output = _run_git(["rev-parse", "--show-toplevel"], cwd=cwd)
    return Path(output.strip())


def add(paths: list[str], cwd: Path | None = None) -> None:
    """Stage files for commit."""
    _run_git(["add", *paths], cwd=cwd)


def commit(message: str, cwd: Path | None = None) -> None:
    """Create a commit with the given message."""
    _run_git(["commit", "-m", message], cwd=cwd)


def status(cwd: Path | None = None) -> str:
    """Return porcelain status output."""
    return _run_git(["status", "--porcelain", "--untracked-files=normal"], cwd=cwd)


def file_on_ref(ref: str, path: str, cwd: Path | None = None) -> bool:
    """True iff `path` exists at the given git `ref`.

    Thin wrapper around `git ls-tree`. Used by the dispatch
    reachability gate to verify plan files are reachable on
    origin/HEAD before `fr apply --yes` creates an Issue.
    Raises if the ref doesn't exist locally.
    """
    output = _run_git(["ls-tree", ref, "--", path], cwd=cwd)
    return bool(output.strip())


# --- fail-closed answers: the default remote-tracking ref -----------------

GIT_TIMEOUT_SECONDS = 30.0
"""Wall-clock cap on every `git_answer` subprocess (review r5-c5).

These run at CLI entry, before the command the operator typed. A
`pre-commit` hook that waits on the network, a `gpg` signing prompt with no
agent, or an NFS mount that has gone away turns "fr status" into a process
that never returns and prints nothing. A timeout converts all of those into a
refusal that names what hung.
"""

_GIT_ENV: dict[str, str] = {
    # Force the C locale: callers PARSE git's stderr to tell "not a git
    # repository" (proceed) from every other failure (refuse). Under a German
    # or Japanese locale that string is translated, the match fails, and the
    # gate flips back to fail-OPEN — the exact regression review r5-c2 closed.
    "LC_ALL": "C",
    "LANG": "C",
    "LANGUAGE": "C",
    # Never block on credentials: a repo with an http remote can otherwise sit
    # waiting for a username at CLI entry.
    "GIT_TERMINAL_PROMPT": "0",
}


NO_ORDER_FILE: tuple[str, ...] = ("-c", f"diff.orderFile={os.devnull}")
"""For a `status`, `log`, `commit` or `merge` that has to work whatever the person configured:
git looks a relative order file up in each checkout, and fails where it is not. (An empty value
is a file name to git too.)"""


class GitUnavailableError(Exception):
    """git could not answer — NOT "there is no repository here"."""


class GitMissingError(GitUnavailableError):
    """There is no git to ask, or no such directory: nothing here can hold an answer. Any
    other `GitUnavailableError` is a git that is there and did not give its answer."""


@dataclass(frozen=True)
class GitRefusal:
    """git state could not be established. Fail CLOSED: never act on this."""

    reason: str


def git_answer(
    root: Path,
    *args: str,
    timeout: float = GIT_TIMEOUT_SECONDS,
    stdin: str | None = None,
    errors: str = "strict",
) -> subprocess.CompletedProcess[str]:
    """One git call, C-locale, prompt-free, time-boxed.

    Raises `GitUnavailableError` when git could not be RUN or did not finish;
    a non-zero exit is returned normally, because "this ref does not exist" is
    an answer. *stdin*, when given, is written to git's stdin. *errors* is how bytes that
    are no UTF-8 are read: `surrogateescape` for names anyone may have pushed. A read-only
    question asked again in one command is answered from `git_cache.answer` while nothing it
    read has changed.
    """

    def ask() -> subprocess.CompletedProcess[str]:
        done = subprocess.run(
            git_argv(root, *args),
            cwd=root,
            capture_output=True,
            text=True,
            errors=errors,
            timeout=timeout,
            env=git_env(_GIT_ENV),
            input=stdin,
        )
        done.stderr = without_url_creds(done.stderr or "")
        return done

    try:
        if stdin is not None:
            return ask()
        return git_cache.answer(Path(root), args, ask, errors)  # type: ignore[no-any-return]
    except FileNotFoundError as e:
        raise GitMissingError("git is not installed or not on PATH") from e
    except subprocess.TimeoutExpired as e:
        raise GitUnavailableError(
            without_url_creds(f"`git {' '.join(args)}` did not finish within {timeout:g}s ")
            + "(a hook, a credential prompt, or a stalled filesystem?)"
        ) from e
    except OSError as e:
        raise GitUnavailableError(f"could not run git: {e}") from e


def ignored_paths(root: Path, paths: Iterable[str]) -> set[str]:
    """The *paths* git's ignore rules exclude in *root*, each spelled as given.

    The one set listing (super-fr#1154, spec `2026-11-17-batch-acceptance-edits`
    R8). The paths go NUL-separated on stdin and come back NUL-separated
    (`check-ignore -z --stdin`; git refuses `-z` without `--stdin`), so a path
    with spaces or non-ASCII bytes matches its input. Exit 0 and 1 are answers;
    any other exit, and a git that cannot run, give an empty set, so a caller
    that drops ignored paths drops nothing when git cannot say.
    """
    listed = list(paths)
    if not listed:
        return set()
    try:
        done = git_answer(
            root, "check-ignore", "-z", "--stdin", stdin="".join(f"{p}\0" for p in listed)
        )
    except GitUnavailableError:
        return set()
    if done.returncode not in (0, 1):
        return set()
    return {p for p in done.stdout.split("\0") if p}


def is_ignored(root: Path, path: str | Path) -> bool:
    """Whether git ignores *path* in *root*; False on any error, git missing included."""
    try:
        done = git_answer(root, "check-ignore", "-q", "--", str(path))
    except GitUnavailableError:
        return False
    return done.returncode == 0


def ref_exists(root: Path, ref: str) -> bool:
    return git_answer(root, "rev-parse", "--verify", "--quiet", ref).returncode == 0


WELL_KNOWN_DEFAULTS = ("main", "master", "trunk", "develop")
"""Candidate trunk names, remote-tracking first, then local. Last resort."""


def _through_cache(
    root: Path,
    question: tuple[str, ...],
    remote: str | None,
    compute: Callable[[], tuple[str | None | GitRefusal, tuple[str, ...]]],
    extra_watch: Callable[[], str | None | GitRefusal] | None = None,
) -> str | None | GitRefusal:
    """Answer *question* about *root* from `fr.git_cache`'s open scope, else ask git.

    *compute* returns the answer and the remote-tracking ref names (under
    *remote*) it consulted. An answer is stored with the fingerprint of what it
    read, and only when the fingerprint taken before git ran (over the
    well-known names and the branch the remote's loose `HEAD` names) still
    holds after it: a write racing the question is never cached. A
    `GitRefusal` is never stored; a `GitUnavailableError` propagates and
    stores nothing. The repository is located again after *compute*, and an
    answer whose config list moved meanwhile is not stored. Outside a scope,
    or for a repository `git_cache.locate` will not fingerprint, *compute*
    runs every time.
    """
    cache = git_cache.active()
    located = git_cache.locate(root) if cache is not None else None
    if cache is None or located is None:
        return compute()[0]
    key = (located.git_dir, Path(root).resolve(), *question)
    hit = cache.get(key)
    if hit is not None:
        answer, names, stamp = hit
        if git_cache.fingerprint(located, remote, names) == stamp:
            return answer  # type: ignore[no-any-return]
        del cache[key]
    named = git_cache.head_target(located, remote) if remote is not None else None
    extra = extra_watch() if extra_watch is not None else None
    # A refusal is no name to watch: *compute* returns the same refusal, never cached.
    ci_named = extra if isinstance(extra, str) else None
    watched = (
        *WELL_KNOWN_DEFAULTS,
        *((named,) if named else ()),
        *((ci_named,) if ci_named else ()),
    )
    before = git_cache.fingerprint(located, remote, watched)
    answer, consulted = compute()
    if isinstance(answer, GitRefusal):
        return answer
    # The config list is read again: an include added after `locate` read the list
    # but before `before` was taken is in git's answer and missing from the list
    # the stamp watches, so the answer is not stored (l-errors-r9).
    if git_cache.locate(root) != located:
        git_cache.decline(root, "its config include list changed while git answered")
    elif git_cache.fingerprint(located, remote, watched) == before:
        names = tuple(dict.fromkeys((*watched, *consulted)))
        cache[key] = (answer, names, git_cache.fingerprint(located, remote, names))
    return answer


def remote_name(root: Path) -> str | None | GitRefusal:
    """Which remote speaks for "the default branch" (review r5-c3 / r5-e6).

    `origin` is a convention, not a rule. `checkout.defaultRemote` is git's own
    answer when there are several; a single remote of any name is unambiguous;
    two unnamed-by-config remotes are a genuine ambiguity and this refuses
    rather than picking one — callers decide whether an automatic commit is
    allowed, or whether a plan counts as merged, on the answer.

    Inside a `fr.git_cache.scope()` (every CLI command) a repeated question is
    answered from the cache while nothing it read has changed (spec
    `2026-11-19-local-suite-cost` R1).
    """
    return _through_cache(root, ("remote_name",), None, lambda: (_remote_name(root), ()))


def _remote_name(root: Path) -> str | None | GitRefusal:
    configured = git_answer(root, "config", "--get", "checkout.defaultRemote")
    if configured.returncode == 0 and configured.stdout.strip():
        return configured.stdout.strip()
    listed = git_answer(root, "remote")
    if listed.returncode != 0:
        return GitRefusal(reason=f"git could not list remotes: {listed.stderr.strip()}")
    names = [n for n in listed.stdout.split() if n]
    if not names:
        return None
    if len(names) == 1:
        return names[0]
    if "origin" in names:
        return "origin"
    return GitRefusal(
        reason=(
            f"{root} has {len(names)} remotes ({', '.join(sorted(names))}) and no "
            "`checkout.defaultRemote`, so fr cannot tell which one names the default "
            "branch. Set `git config checkout.defaultRemote <name>`."
        )
    )


def remote_default_ref(root: Path) -> str | None | GitRefusal:
    """The default branch as a REMOTE-TRACKING ref (`origin/main`), or why not.

    Only remote-tracking refs count: a local `main` shows nothing merged. Three
    sources, in order:

    1. `refs/remotes/<remote>/HEAD` — what the HOST says, and the only
       authority. Ignored when it points at a ref that no longer exists (a
       deleted branch leaves a dangling symbolic-ref behind).
    2. In CI, the default branch the CI itself names (`CI_DEFAULT_BRANCH`, or the
       event's `repository.default_branch`), when this checkout is the CI's own
       and the remote-tracking ref exists: a runner's clone has no `origin/HEAD`.
    3. `refs/remotes/<remote>/{main,master,trunk,develop}` — a remote WITHOUT
       a HEAD (a plain `git fetch` never writes one).

    `None` when there is no remote, or neither source resolves; the remote's
    `GitRefusal` (e.g. two remotes, no `checkout.defaultRemote`) passes
    through. A branch with a `/` in it (`origin/release/main`) survives.

    Cached inside a `fr.git_cache.scope()`, like `remote_name`.
    """
    remote = remote_name(root)
    if remote is None or isinstance(remote, GitRefusal):
        return remote
    memo: list[str | None | GitRefusal] = []

    def ci_named() -> str | None | GitRefusal:
        # One answer per question: the cache's watch list and the git work share it,
        # so a miss in CI asks git about the CI's name once (review p1-r4).
        if not memo:
            memo.append(ci_default_branch(root))
        return memo[0]

    return _through_cache(
        root,
        ("remote_default_ref", remote),
        remote,
        lambda: _default_ref_of(root, remote, ci_named),
        ci_named,
    )


def _default_ref_of(
    root: Path, remote: str, ci_named: Callable[[], str | None | GitRefusal]
) -> tuple[str | None | GitRefusal, tuple[str, ...]]:
    """`remote_default_ref`'s git work for *remote*, and the ref names it consulted.

    `symbolic-ref --quiet` and `rev-parse --verify --quiet` say "not there" with
    exit 1. Any other non-zero exit (128: git itself failed) is a `GitRefusal`,
    never read as an absent ref, and so never cached (l-errors-r3). It says exit 1 for a
    broken ref too, so one it passed over is looked for on disk before another branch is
    taken for the default (super-fr#2253)."""
    head = git_answer(root, "symbolic-ref", "--quiet", "--short", f"refs/remotes/{remote}/HEAD")
    if head.returncode not in (0, _GIT_NOT_FOUND):
        # it exits 128 when the branch it names is broken, blaming HEAD itself
        broken = broken_tracking_refs(root, remote)
        if isinstance(broken, list) and broken:
            return broken_refs_refusal(remote, broken), ()
        return _git_failed(head, f"symbolic-ref refs/remotes/{remote}/HEAD"), ()
    consulted: tuple[str, ...] = ()
    if head.returncode == 0 and head.stdout.strip():
        named = head.stdout.strip().removeprefix(f"{remote}/")
        if named:
            consulted = (named,)
            found = _verified(root, f"refs/remotes/{remote}/{named}")
            if isinstance(found, GitRefusal):
                return found, ()
            if found:
                return f"{remote}/{named}", consulted
    ci_name = ci_named()
    if isinstance(ci_name, GitRefusal):
        return ci_name, ()
    if ci_name:
        consulted = (*consulted, ci_name)
        found = _verified(root, f"refs/remotes/{remote}/{ci_name}")
        if isinstance(found, GitRefusal):
            return found, ()
        if found:
            return f"{remote}/{ci_name}", consulted
    default: str | None = None
    passed_over = list(consulted)
    for name in WELL_KNOWN_DEFAULTS:
        found = _verified(root, f"refs/remotes/{remote}/{name}")
        if isinstance(found, GitRefusal):
            return found, ()
        if found:
            default = f"{remote}/{name}"
            break
        passed_over.append(name)
    if passed_over:
        broken = broken_tracking_refs(root, remote)
        if isinstance(broken, GitRefusal):
            return broken, ()
        ends = tuple(f"/refs/remotes/{remote}/{name}" for name in passed_over)
        if any(f.as_posix().endswith(ends) for f in broken):
            return broken_refs_refusal(remote, broken), ()
    return default, consulted


def broken_tracking_refs(root: Path, remote: str) -> list[Path] | GitRefusal:
    """The files below *remote*'s tracking refs that git reads as no ref at all: empty,
    garbage, or not readable. git lists none of them and says nothing in its exit code."""
    common = git_answer(root, "rev-parse", "--git-common-dir")
    if common.returncode != 0:
        return _git_failed(common, "rev-parse --git-common-dir")
    prefix = f"refs/remotes/{remote}/"
    listed = git_answer(  # names anyone may have pushed, decoded as the directory walk does
        root, "for-each-ref", "--format=%(refname)", prefix, errors="surrogateescape"
    )
    if listed.returncode != 0:
        return _git_failed(listed, f"for-each-ref {prefix}")
    base = (root / common.stdout.strip()).resolve()
    known = {base / ref for ref in listed.stdout.splitlines()}
    failed: list[OSError] = []
    files = [
        Path(where) / name
        for where, _dirs, names in os.walk(base / prefix, onerror=failed.append)
        for name in names
        # not refs: the symbolic HEAD, git's locks, what a file manager leaves
        if name != "HEAD" and not name.endswith(".lock") and not name.startswith(".")
    ]
    if unread := [e for e in failed if not isinstance(e, FileNotFoundError | NotADirectoryError)]:
        return GitRefusal(f"cannot list {prefix}* in {root}: {unread[0]}")
    return sorted(f for f in files if f not in known)


def broken_refs_refusal(remote: str, files: Iterable[Path]) -> GitRefusal:
    """What to do about *remote*'s broken tracking ref *files*: every one of them, since a
    fetch fails while any is there and would then restore none that was deleted."""
    named = " ".join(shlex.quote(str(f)) for f in files)
    return GitRefusal(
        f"git cannot read {named}: delete what is named (`rm -f {named}`), "
        f"then run `git fetch {remote}`"
    )


def _event_default_branch(path: str) -> str:
    """`repository.default_branch` of the Actions event file at *path*, or "" (R5)."""
    try:
        data = json.loads(Path(path).read_text())
        name = data["repository"]["default_branch"]
    except OSError, ValueError, KeyError, TypeError, RecursionError:
        # RecursionError: a deeply nested file must not escape a resolver every
        # caller shares (review l-errors-r2).
        return ""
    return name if isinstance(name, str) else ""


def ci_default_branch(root: Path) -> str | None | GitRefusal:
    """The default branch the CI names for THIS checkout, or None (spec R3-R5).

    None outside CI (no git call runs). `CI_DEFAULT_BRANCH` counts for the checkout at
    `CI_PROJECT_DIR`; failing that, the Actions event's `repository.default_branch`
    counts for the checkout at `GITHUB_WORKSPACE` (the event file is read only then).
    A name counts only when git accepts it as a branch name exactly as written. A git
    that fails to name this checkout's toplevel is a `GitRefusal` and a git that cannot
    run raises `GitUnavailableError`, as for every other source: a lost CI name must
    not read as "the CI named none" (review l-errors-r1)."""
    if not in_ci():
        return None
    env = os.environ
    gitlab_dir = env.get("CI_PROJECT_DIR", "")
    if gitlab_dir and (name := env.get("CI_DEFAULT_BRANCH", "")):
        return _named_for(root, name, gitlab_dir)
    actions_dir = env.get("GITHUB_WORKSPACE", "")
    if actions_dir and (name := _event_default_branch(env.get("GITHUB_EVENT_PATH", ""))):
        return _named_for(root, name, actions_dir)
    return None


PULL_REQUEST_EVENTS = frozenset(
    {"pull_request", "pull_request_target", "pull_request_review", "pull_request_review_comment"}
)
"""The Actions events whose run is a pull request's: one of them with no event file refuses."""


class CiHeadUnknownError(Exception):
    """The Actions checkout's contributing heads cannot be established."""


def ci_head_event(root: Path, prefix: str) -> str | tuple[str, str | None] | None:
    """This checkout's PR (branch, fork owner), or the pushed commit on *prefix*.

    Other workspaces and events read merged features only. A matching event with
    unreadable identity must never be treated as one of those (#2042, #2054).
    """
    if not in_ci():
        return None
    env = os.environ
    directory, path = env.get("GITHUB_WORKSPACE", ""), env.get("GITHUB_EVENT_PATH", "")
    event = env.get("GITHUB_EVENT_NAME", "")
    event_ref = env.get("GITHUB_REF", "")
    slot = event == "push" and event_ref.startswith(prefix)
    if not directory:
        if slot:
            raise CiHeadUnknownError("queue push names no GITHUB_WORKSPACE")
        return None
    done = git_answer(root, "rev-parse", "--show-toplevel")
    if done.returncode != 0:
        raise CiHeadUnknownError(f"git cannot name this checkout's toplevel: {done.stderr.strip()}")
    if Path(directory).resolve() != Path(done.stdout.strip()).resolve():
        return None
    if not path:
        if event in PULL_REQUEST_EVENTS or slot:
            raise CiHeadUnknownError(f"a {event} run names no event file (GITHUB_EVENT_PATH)")
        return None
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError, RecursionError) as e:
        raise CiHeadUnknownError(f"the Actions event file {path} cannot be read: {e}") from None
    pushed = data.get("ref") if isinstance(data, dict) else None
    if slot or (event == "push" and isinstance(pushed, str) and pushed.startswith(prefix)):
        tip = env.get("GITHUB_SHA", "")
        if event_ref != pushed or not tip or data.get("after") != tip:
            raise CiHeadUnknownError("queue push ref or commit is inconsistent")
        head_commit = git_answer(root, "rev-parse", "--verify", "HEAD")
        if head_commit.returncode or head_commit.stdout.strip() != tip:
            raise CiHeadUnknownError("queue push commit does not match the checkout")
        return tip
    pr = data.get("pull_request") if isinstance(data, dict) else None
    if pr is None:
        return None
    head = pr.get("head") if isinstance(pr, dict) else None
    ref = head.get("ref") if isinstance(head, dict) else None
    if not isinstance(head, dict) or not isinstance(ref, str) or not ref:
        raise CiHeadUnknownError(f"the Actions event {path} names a pull request but not its head")
    base = pr.get("base")
    head_repo = head.get("repo")
    base_repo = base.get("repo") if isinstance(base, dict) else None
    if (
        isinstance(head_repo, dict)
        and isinstance(base_repo, dict)
        and isinstance(head_repo.get("full_name"), str)
        and head_repo.get("full_name") == base_repo.get("full_name")
    ):
        return ref, None
    user = head.get("user")
    login = user.get("login") if isinstance(user, dict) else None
    if not isinstance(login, str) or not login:
        raise CiHeadUnknownError(
            f"the Actions event {path} names a fork's pull request head {ref!r} but not the "
            "fork's owner"
        )
    return ref, login


def _named_for(root: Path, name: str, directory: str) -> str | None | GitRefusal:
    """*name* when *directory* is *root*'s toplevel and *name* is a branch name, else None."""
    done = git_answer(root, "rev-parse", "--show-toplevel")
    if done.returncode != 0:
        return _git_failed(done, "rev-parse --show-toplevel")
    if Path(directory).resolve() != Path(done.stdout.strip()).resolve():
        return None
    return name if _is_branch_name(root, name) else None


def _is_branch_name(root: Path, name: str) -> bool:
    """`git check-ref-format --branch` accepts *name* and prints it back unchanged, so
    `@{-1}` (which git expands) and `-x` (which git refuses) are not branch names."""
    checked = git_answer(root, "check-ref-format", "--branch", name)
    return checked.returncode == 0 and checked.stdout.strip() == name


_GIT_NOT_FOUND = 1
"""The exit `symbolic-ref --quiet` / `rev-parse --verify --quiet` give for "no such ref"."""


def _verified(root: Path, ref: str) -> bool | GitRefusal:
    """`ref_exists`, but a git failure (exit other than 0 or 1) is a `GitRefusal`."""
    done = git_answer(root, "rev-parse", "--verify", "--quiet", ref)
    if done.returncode in (0, _GIT_NOT_FOUND):
        return done.returncode == 0
    return _git_failed(done, f"rev-parse --verify {ref}")


def _git_failed(done: subprocess.CompletedProcess[str], what: str) -> GitRefusal:
    detail = done.stderr.strip() or f"exit {done.returncode}"
    return GitRefusal(f"`git {what}` failed (exit {done.returncode}): {detail}")


def on_default_branch(root: Path, default_ref: str) -> bool:
    """Whether HEAD is the local branch of `default_ref` (`origin/main` -> `main`).

    True there even with commits the remote does not have yet. A detached HEAD
    is on no branch. Raises `GitUnavailableError` when git cannot run.
    """
    done = git_answer(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    branch = done.stdout.strip() if done.returncode == 0 else ""
    return bool(branch) and branch == default_ref.partition("/")[2]


_PINNED_ON_DEFAULT: dict[Path, bool | None] = {}
"""Checkouts whose default-branch answer is pinned (`pinned_head_on_default_branch`).
A pinned None is "cannot tell" (`default_branch_answer`), not "not pinned"."""


@contextmanager
def pinned_head_on_default_branch(root: Path, answer: bool | None) -> Iterator[None]:
    """While active, `default_branch_answer(root)` answers *answer* for the checkout at
    *root* (and `head_on_default_branch` its folded `answer is True`). `fr archive
    --dry-run` runs in a detached scratch copy of the checkout, which must answer as the
    real checkout does (review p3-r4), "cannot tell" included (super-fr#1486)."""
    key = Path(root).resolve()
    had, previous = key in _PINNED_ON_DEFAULT, _PINNED_ON_DEFAULT.get(key)
    _PINNED_ON_DEFAULT[key] = answer
    try:
        yield
    finally:
        if had:
            _PINNED_ON_DEFAULT[key] = previous
        else:
            _PINNED_ON_DEFAULT.pop(key, None)


def head_on_default_branch(root: Path) -> bool:
    """Whether HEAD is the local branch of the remote's default ref.

    False when the default ref cannot be read (no remote, a refusal, no ref) or
    HEAD is detached: the caller then behaves as off the default branch. A checkout
    `pinned_head_on_default_branch` names answers what it was pinned to.
    """
    key = Path(root).resolve() if _PINNED_ON_DEFAULT else None
    if key is not None and key in _PINNED_ON_DEFAULT:
        return _PINNED_ON_DEFAULT[key] is True
    found = remote_default_ref(root)
    if found is None or isinstance(found, GitRefusal):
        return False
    return on_default_branch(root, found)


def default_branch_answer(root: Path) -> bool | None:
    """Whether HEAD is the local branch of the remote's default ref, or None when fr
    cannot tell: the default ref cannot be read (no remote, a refusal, no ref) or git
    cannot run. A detached HEAD is a readable False. A checkout
    `pinned_head_on_default_branch` names answers what it was pinned to.

    `head_on_default_branch` folds None into False, which is safe only where "off the
    default branch" does nothing (resolve closes no issue, R3). A caller whose "off"
    writes (`fr archive` recording owed entries, R8) reads this and treats None as the
    default branch (super-fr#1486)."""
    key = Path(root).resolve() if _PINNED_ON_DEFAULT else None
    if key is not None and key in _PINNED_ON_DEFAULT:
        return _PINNED_ON_DEFAULT[key]
    try:
        found = remote_default_ref(root)
        if found is None or isinstance(found, GitRefusal):
            return None
        return on_default_branch(root, found)
    except GitUnavailableError:
        return None


def safe_directory_args(root: Path) -> list[str]:
    """`-c safe.directory=<repo>` for the repository enclosing `root`, else [].

    A bind-mounted worktree is foreign-owned inside a container, and git then
    refuses every call ("dubious ownership"). `safe.directory` is honoured only
    from system/global/command-line config, so a per-process `-c` naming exactly
    the enclosing worktree is valid, never persisted, and never a wildcard.
    Walks UP to the nearest `.git` entry (a file for a linked worktree, a
    directory otherwise) because git matches the repository toplevel, not the
    caller's cwd. Returns [] outside any repository, leaving the refusal loud.

    The walk stops where git's own discovery stops: it never climbs INTO a
    `GIT_CEILING_DIRECTORIES` entry (#700), so the one path named is always the
    repository git itself would open from `root`, never an unrelated ancestor.

    The trust contract, decided in #700: every caller of `git_answer`,
    `git_argv` and `_run_git` passes the repository fr was invoked on or
    created (its own checkout, worktree, or isolation workspace), so none opts
    out. A future caller that reads a tree fr did not create (a third-party
    clone) must not use this seam: it would switch git's ownership check off
    for that tree.
    """
    try:
        here = Path(root).resolve()
    except OSError:
        return []
    ceilings = _ceiling_directories()
    for candidate in (here, *here.parents):
        if candidate != here and candidate in ceilings:
            return []
        if (candidate / ".git").exists():
            return ["-c", f"safe.directory={candidate}"]
    return []


def _ceiling_directories() -> set[Path]:
    """`GIT_CEILING_DIRECTORIES`, resolved; empty entries (git's own
    "do not resolve the rest" marker) are skipped."""
    found: set[Path] = set()
    for entry in os.environ.get("GIT_CEILING_DIRECTORIES", "").split(os.pathsep):
        if entry:
            try:
                found.add(Path(entry).resolve())
            except OSError:
                continue
    return found


def git_argv(root: Path, *args: str) -> list[str]:
    """The one construction of a git argument vector that trusts `root`'s repo."""
    return ["git", *safe_directory_args(root), *args]
