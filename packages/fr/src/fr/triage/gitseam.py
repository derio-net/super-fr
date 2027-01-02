"""The git seam of the batch verbs (spec 2026-09-25-triage-batches §3.D, §3.F, §3.I).

`batch dispatch` and `batch merge` need a local clone of the batch's repo:
herdr's `--cwd`, the version `source` read from `origin/<default>`, and
merge's scratch worktree. Every `git` process they start is started HERE, and
only here, so the §3.J tripwire can ban `subprocess` from every batch module
while this one module keeps it (review r2p-f11).

What this module may run is closed: `git`, plus the commands a repo
declares in its own `.fr/triage.yaml` (`version.set`, `version.relock` and `mirrors`, run
contained in a git-less export of the combination, not a sandbox, and
`post_merge`, run by the wave driver in the clone itself),
and the scope's `publish` argument list (`run_publish`, triage-claims R14).
It never runs a forge CLI: every forge
operation goes through the `GhClient` adapter (§3.J), and
`tests/unit/test_forge_adapter_batch_ops.py` pins that this file names none.
"""

from __future__ import annotations

import fnmatch
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal

from fr._hosts import without_url_creds
from fr.git import git_env
from fr.safe_spawn import fr_argv, safe_fr_env
from fr.triage.errors import TriageError
from fr.triage.regen import IRREGULAR

if TYPE_CHECKING:
    from fr.artifacts.view import ArtifactView


class GitError(TriageError):
    """A git command failed; the message carries git's own words.

    *output* is those words alone. The message of a failed run also echoes the command and
    its directory, so a branch's name: whoever decides what a push met reads `output`
    (gh#2233). An error raised with only a message has that message as its output."""

    def __init__(self, message: str = "", *, output: str | None = None) -> None:
        super().__init__(message)
        self.output = message if output is None else output


class HandMergeError(GitError):
    """A replay would drop what a merge commit changes itself; the message prints the way out."""


class NotAClone(GitError):  # noqa: N818 - reads as the state it names
    """The directory is in no git clone: git said "not a git repository", the one toplevel
    failure that is no refusal (a clone git cannot read is a plain `GitError`)."""


GIT_TIMEOUT_SECONDS = 300.0
"""The longest one `git` call may take (gh#921): a fetch or push that stalls on a
degraded forge raises like a failed one, so the wave driver skips that pass and
reads again, as a stalled `gh` call does since gh#909. Generous on purpose: a
clone's first fetch of a large repo is slow but finishes. A command the repo
declares (`post_merge`, `version.set`/`relock`) is the repo's own and is not bounded."""


def _run(
    argv: list[str],
    cwd: Path,
    *,
    text: bool = True,
    ok: tuple[int, ...] = (0,),
    timeout: float | None = None,
    env: dict[str, str] | None = None,
    stdin: str | bytes | None = None,
    coded: bool = False,
    passthrough: Literal["none", "stderr", "all", "discard"] = "none",
    exact_env: bool = False,
) -> Any:
    """The one place a process starts (apart from `git_ok`): stdout as text, or raw bytes with
    `text=False`; a return code outside *ok*, or a run past *timeout* seconds, raises
    `GitError` with the command's own words. *env* is laid over the process environment;
    *stdin* is fed to the command (text in text mode, bytes with `text=False`). *coded*:
    any return code is an answer, `(code, stdout + stderr)`, never a raise (text mode
    only). *passthrough* leaves streams with the operator instead of capturing them:
    `stderr` (stdout is still captured), or `all` (nothing is, for a command that asks on
    the terminal); `discard` throws both away unread. *exact_env*: *env* is the child's WHOLE
    environment, not laid over this one, so a variable can be removed
    (`fr.safe_spawn.safe_fr_env` drops a relative `PYTHONPATH`)."""
    full_env: dict[str, str] | None
    if exact_env:
        full_env = dict(env or {})
    elif argv[0] == "git":
        # untranslated: callers tell "not a git repository" and "no such remote" by git's words
        full_env = git_env({"LANGUAGE": "C", **(env or {})})
    else:
        full_env = {**os.environ, **env} if env else None
    pipe = subprocess.DEVNULL if passthrough == "discard" else subprocess.PIPE
    try:
        result = subprocess.run(
            argv,
            cwd=cwd,
            stdout=None if passthrough == "all" else pipe,
            stderr=pipe if passthrough in ("none", "discard") else None,
            text=text,
            check=False,
            timeout=timeout,
            env=full_env,
            input=stdin,
        )
    except subprocess.TimeoutExpired as exc:
        took = f"timed out after {timeout:g}s"
        said = without_url_creds(f"`{shlex.join(argv)}` {took} in {cwd}")
        raise GitError(said, output=took) from exc
    except OSError as exc:
        raise GitError(f"cannot run {argv[0]}: {exc}") from exc
    if coded:
        return result.returncode, f"{result.stdout or ''}{without_url_creds(result.stderr or '')}"
    if result.returncode not in ok:
        err, out = result.stderr, result.stdout
        words = (err.decode("utf-8", "replace") if isinstance(err, bytes) else err).strip()
        if not words:
            words = (out.decode("utf-8", "replace") if isinstance(out, bytes) else out).strip()
        words = words or f"exit {result.returncode}"
        said = f"`{shlex.join(argv)}` failed in {cwd}: {words}"
        raise GitError(without_url_creds(said), output=without_url_creds(words))
    return result.stdout


# The patch-id an approval is pinned to (spec 2026-11-19-wave-merge-queue R12, §E): porcelain
# `git diff` with every setting that shapes its output pinned on the command line, so the id
# is the same on every host. `-c` pins what has no flag; the flags override the rest.
PATCH_ID_DIFF: Final[tuple[str, ...]] = (
    "git",
    "-c", "diff.noprefix=false",
    "-c", "diff.mnemonicPrefix=false",
    "-c", "diff.relative=false",
    "-c", "diff.suppressBlankEmpty=false",
    "-c", "core.quotePath=true",
    "diff", "--binary", "--full-index", "--no-color", "--no-ext-diff", "--no-textconv",
    "--no-renames", "--diff-algorithm=myers", "--unified=3", "--inter-hunk-context=0",
    "--indent-heuristic", "--src-prefix=a/", "--dst-prefix=b/", "--no-relative",
    "--ignore-submodules=none", "--submodule=short", "-O/dev/null",
)  # fmt: skip
PATCH_ID: Final[tuple[str, ...]] = (
    "git", "-c", "patchid.stable=false", "-c", "patchid.verbatim=true", "patch-id", "--verbatim",
)  # fmt: skip
# `GIT_DIFF_OPTS` may set the context width; this pins it to the flag's own value.
PATCH_ID_ENV: Final[dict[str, str]] = {"GIT_DIFF_OPTS": "--unified=3"}


def git_bytes(args: list[str], cwd: Path, *, ok: tuple[int, ...] = (0,)) -> bytes:
    """Run `git <args>` and return stdout as raw bytes (for `-z` output whose paths and
    contents are not necessarily UTF-8); a return code outside *ok* raises `GitError`."""
    out: bytes = _run(["git", *args], cwd, text=False, ok=ok, timeout=GIT_TIMEOUT_SECONDS)
    return out


def git(args: list[str], cwd: Path) -> str:
    """Run `git <args>` in *cwd* and return its stdout; raise `GitError` on failure."""
    out: str = _run(["git", *args], cwd, timeout=GIT_TIMEOUT_SECONDS)
    return out


def show_bytes(cwd: Path, ref: str, file: str) -> bytes | None:
    """*file*'s content at *ref*, exactly as stored, or None when it does not exist there."""
    if not git_ok(["cat-file", "-e", f"{ref}:{file}"], cwd):
        return None
    return git_bytes(["show", f"{ref}:{file}"], cwd)


def show_text(cwd: Path, ref: str, file: str) -> str | None:
    """*file*'s content at *ref* as UTF-8 text, line endings untouched, or None when it
    does not exist there. A blob that is not UTF-8 (a binary file) is a `GitError` naming
    it, never a `UnicodeDecodeError` (gh#889): every text caller reads a manifest or a
    config, and a copy that must keep any file intact reads `show_bytes` instead."""
    content = show_bytes(cwd, ref, file)
    if content is None:
        return None
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise GitError(f"{file} at {ref} is not UTF-8 text ({exc.reason}); cannot read it") from exc


def _head_branch(worktree: Path) -> str | None:
    """The branch *worktree* has checked out, or None when its HEAD is detached.
    `symbolic-ref`, not `rev-parse --abbrev-ref`: the latter says `heads/main` when a
    tag `main` also exists."""
    try:
        out = git(["symbolic-ref", "-q", "HEAD"], worktree).strip()
    except GitError:  # non-zero: HEAD is detached
        return None
    return out.removeprefix("refs/heads/") or None


def git_ok(args: list[str], cwd: Path) -> bool:
    """Whether `git <args>` exits 0 (for predicates such as `merge-base --is-ancestor`)."""
    try:
        done = subprocess.run(
            ["git", *args], cwd=cwd, env=git_env(), capture_output=True, timeout=GIT_TIMEOUT_SECONDS
        )
    except subprocess.TimeoutExpired as exc:
        raise GitError(
            without_url_creds(
                f"`{shlex.join(['git', *args])}` timed out after {GIT_TIMEOUT_SECONDS:g}s in {cwd}"
            )
        ) from exc
    except OSError as exc:
        raise GitError(f"cannot run git: {exc}") from exc
    return done.returncode == 0


def toplevel(path: Path) -> Path | None:
    """The git toplevel of the clone (or linked worktree) holding *path*; None when
    *path* is in none (spec 2026-10-07-cloud-triage R4)."""
    try:
        out: str = _run(["git", "rev-parse", "--show-toplevel"], path, timeout=GIT_TIMEOUT_SECONDS)
    except GitError:
        return None
    return Path(out.strip()) if out.strip() else None


def common_dir(root: Path) -> Path:
    """`git rev-parse --git-common-dir` of the clone at *root*, absolute: the main
    repository's `.git` even from a linked worktree, where `info/exclude` lives."""
    out = git(["rev-parse", "--git-common-dir"], root).strip()
    path = Path(out)
    return path if path.is_absolute() else (root / path).resolve()


def ensure_excluded(root: Path, entry: str) -> bool:
    """Append *entry* to `<common dir>/info/exclude` unless a line already says it;
    whether it wrote. The exclude file is the repository's own and untracked, so no
    tracked file changes, on any branch (R4)."""
    exclude = common_dir(root) / "info" / "exclude"
    try:
        text = exclude.read_text(encoding="utf-8")
    except FileNotFoundError:
        text = ""
    if entry in text.splitlines():
        return False
    exclude.parent.mkdir(parents=True, exist_ok=True)
    sep = "" if not text or text.endswith("\n") else "\n"
    with exclude.open("a", encoding="utf-8") as fh:
        fh.write(f"{sep}{entry}\n")
    return True


def remove_excluded(root: Path, entry: str) -> bool:
    """Drop every line that says exactly *entry* from `<common dir>/info/exclude`; whether
    it wrote. The file is rewritten atomically, so a crash leaves the old or the new one."""
    exclude = common_dir(root) / "info" / "exclude"
    try:
        text = exclude.read_text(encoding="utf-8")
    except FileNotFoundError:
        return False
    lines = text.splitlines(keepends=True)
    kept = [line for line in lines if line.rstrip("\r\n") != entry]
    if len(kept) == len(lines):
        return False
    tmp = exclude.with_name(f".{exclude.name}.{os.getpid()}.tmp")
    tmp.write_text("".join(kept), encoding="utf-8")
    os.replace(tmp, exclude)
    return True


STATE_REPO_EXCLUDE = "*\n"
"""The cache repository's whole `info/exclude` (spec 2026-11-19 R17): it ignores every file,
because the repository exists only to hold the state ref's objects."""


def init_state_repo(path: Path) -> None:
    """Make *path* a git repository of its own whose `info/exclude` ignores everything (spec
    2026-11-19 R17, §G); nothing when it already is one. No template is copied, so no hook a
    user's `init.templateDir` names ever runs in it."""
    if (path / ".git").is_dir():
        return
    path.mkdir(parents=True, exist_ok=True)
    _run(["git", "init", "--quiet", "--template=", str(path)], path, timeout=GIT_TIMEOUT_SECONDS)
    info = path / ".git" / "info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "exclude").write_text(STATE_REPO_EXCLUDE, encoding="utf-8")


def worktree_paths(root: Path) -> list[Path]:
    """Every worktree registered in the repository of the clone at *root*, the main one
    first (`git worktree list --porcelain`), as git names them."""
    out = git(["worktree", "list", "--porcelain"], root)
    return [
        Path(line[len("worktree ") :]) for line in out.splitlines() if line.startswith("worktree ")
    ]


def worktree_unsafe(path: Path) -> str | None:
    """Why the worktree at *path* may not be removed without losing work, or None: local
    changes (tracked or untracked), or commits at its HEAD that no branch, tag or
    remote-tracking ref holds (unpushed work a removal would leave to the reflog). A git
    that cannot say is a reason too: unknown is never clean."""
    try:
        if git(["status", "--porcelain", "--untracked-files=all"], path).strip():
            return "it has local changes"
        if git(["rev-parse", "--verify", "--quiet", "HEAD"], path).strip():
            ahead = git(
                ["rev-list", "--count", "HEAD", "--not", "--branches", "--tags", "--remotes"],
                path,
            ).strip()
            if ahead not in ("", "0"):
                return f"it has {ahead} commit(s) no branch, tag or remote holds"
    except GitError as exc:
        return f"git cannot say whether it is clean ({exc})"
    return None


def remove_clean_worktree(path: Path, root: Path) -> None:
    """`git worktree remove` *path* (never forced: a worktree git will not remove plainly is
    kept, consistent with `Checkout.add_worktree`, review r3-f6), run in the clone at
    *root*. Raises `GitError` when git refuses."""
    git(["worktree", "remove", str(path)], root)


def prune_worktrees(root: Path) -> None:
    """`git worktree prune` in the clone at *root*: forget worktrees whose directory is gone."""
    git_ok(["worktree", "prune"], root)


# ------------------------------------------------- the state ref (a branch, CAS-pushed)

_REF_IDENTITY = {
    "GIT_AUTHOR_NAME": "fr triage",
    "GIT_AUTHOR_EMAIL": "fr-triage@example.invalid",
    "GIT_COMMITTER_NAME": "fr triage",
    "GIT_COMMITTER_EMAIL": "fr-triage@example.invalid",
}
"""Who a state-ref commit is by: fixed, so a container with no git identity can write
one, and nothing about the operator rides along (cloud-triage §B)."""


def remote_ref(cwd: Path, remote: str, ref: str) -> str | None:
    """The sha *remote* has at the fully qualified *ref*, or None when it has none."""
    out = git(["ls-remote", "--refs", remote, ref], cwd)
    if not out:
        return None
    sha, _, name = out.removesuffix("\n").partition("\t")
    if name != ref or not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", sha):
        raise GitError(f"unreadable remote answer for {ref}")
    return sha


_NO_REMOTE_REF = "couldn't find remote ref"
"""git's own words when a fetched ref does not exist on the remote."""


FETCHED_PREFIX = "refs/fr/fetched/"
"""Where a fetched state ref is kept in the local clone: never under `refs/heads/`, so the
workspace's `git branch` never lists the state branch it fetched."""


def fetched_ref(ref: str) -> str:
    """The local ref a fetch of the remote's fully qualified *ref* is kept in:
    `refs/heads/fr-triage/x` -> `refs/fr/fetched/heads/fr-triage/x`."""
    return FETCHED_PREFIX + ref.removeprefix("refs/")


def fetch_ref(cwd: Path, remote: str, ref: str) -> str | None:
    """Fetch *ref* from *remote* into `fetched_ref(ref)` here (forced: the remote is the
    truth), then read the sha that local ref now holds (p3-r5: one round trip, no window
    between reading a sha and fetching it). None when the remote has no such ref; a local
    copy left from an earlier fetch is then dropped, so it is never mistaken for the
    remote's."""
    local = fetched_ref(ref)
    try:
        git(["fetch", "--quiet", "--no-tags", remote, f"+{ref}:{local}"], cwd)
    except GitError as exc:
        if _NO_REMOTE_REF not in str(exc):
            raise
        git_ok(["update-ref", "-d", local], cwd)
        return None
    return git(["rev-parse", "--verify", "--quiet", f"{local}^{{commit}}"], cwd).strip() or None


def has_commit(cwd: Path, sha: str) -> bool:
    """Whether *sha* names a commit this clone has."""
    return git_ok(["cat-file", "-e", f"{sha}^{{commit}}"], cwd)


def file_mode(path: Path) -> str:
    """The git mode of the regular file at *path*: `100755` when its owner may execute
    it, else `100644` (p3-r12), as `git add` decides."""
    return "100755" if path.stat().st_mode & stat.S_IXUSR else "100644"


def hash_paths(cwd: Path, root: Path, paths: list[str], *, write: bool = False) -> list[str]:
    """The blob sha of each of *paths* (POSIX, relative to *root*), in order, as `git
    hash-object` names its current bytes; with *write*, the blobs are stored too. Each path
    is an argument of its own: `--stdin-paths` reads lines, has no `-z`, and splits a name at
    its newline (gh#2035)."""
    argv = ["git", "hash-object", *(["-w"] if write else []), "--no-filters", "--"]
    shas: list[str] = []
    for at in range(0, len(paths), _HASH_BATCH):
        batch = [str(root / p) for p in paths[at : at + _HASH_BATCH]]
        out: str = _run([*argv, *batch], cwd, timeout=GIT_TIMEOUT_SECONDS)
        shas += out.split()
    return shas


_HASH_BATCH: Final = 200
"""How many paths one `git hash-object` takes: far below any host's argument limit."""


def commit_tree_from_paths(
    cwd: Path, root: Path, paths: list[str], *, parent: str | None, message: str
) -> str:
    """A commit whose tree holds exactly *paths* (POSIX, relative to *root*) with their
    current bytes and git mode (`file_mode`), built in a temporary index: the clone's own
    index, HEAD and worktree are never touched. Blobs are written with `hash-object -w`;
    the commit carries *parent* when given and a fixed identity."""
    import tempfile

    blobs = hash_paths(cwd, root, paths, write=True)
    with tempfile.TemporaryDirectory(prefix="fr-state-ref-") as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        # NUL-ended records: without `-z` git ends a name at its newline and unquotes one
        # that starts with `"` (gh#2035)
        info = b"".join(
            f"{file_mode(root / p)} {sha}\t".encode() + os.fsencode(p) + b"\0"
            for sha, p in zip(blobs, paths, strict=True)
        )
        _run(
            ["git", "update-index", "--add", "-z", "--index-info"],
            cwd,
            text=False,
            env=env,
            stdin=info,
            timeout=GIT_TIMEOUT_SECONDS,
        )
        tree = _run(["git", "write-tree"], cwd, env=env, timeout=GIT_TIMEOUT_SECONDS).strip()
    argv = ["git", "commit-tree", tree, "-m", message]
    if parent is not None:
        argv += ["-p", parent]
    out: str = _run(argv, cwd, env=_REF_IDENTITY, timeout=GIT_TIMEOUT_SECONDS)
    return out.strip()


def commit_tree_without(cwd: Path, *, parent: str, path: str, message: str) -> str:
    """A commit on *parent* whose tree is *parent*'s tree with the one entry *path* removed
    and nothing else changed, built in a temporary index (the clone's own index, HEAD and
    worktree are never touched). `TriageError` when *path* is not a blob of *parent* (nothing
    is written) or when the new tree is not exactly the parent's minus that path."""
    import tempfile

    before = {rel: (mode, blob) for mode, blob, rel in tree_files(cwd, parent)}
    if path not in before:
        raise TriageError(f"{path} is not in commit {parent}: nothing to remove")
    with tempfile.TemporaryDirectory(prefix="fr-state-ref-") as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        _run(["git", "read-tree", parent], cwd, env=env, timeout=GIT_TIMEOUT_SECONDS)
        _run(
            ["git", "update-index", "--force-remove", "--", path],
            cwd,
            env=env,
            timeout=GIT_TIMEOUT_SECONDS,
        )
        tree = _run(["git", "write-tree"], cwd, env=env, timeout=GIT_TIMEOUT_SECONDS).strip()
    after = {rel: (mode, blob) for mode, blob, rel in tree_files(cwd, tree)}
    if after != {rel: v for rel, v in before.items() if rel != path}:
        raise TriageError(f"the tree without {path} is not {parent}'s tree minus that path")
    out: str = _run(
        ["git", "commit-tree", tree, "-p", parent, "-m", message],
        cwd,
        env=_REF_IDENTITY,
        timeout=GIT_TIMEOUT_SECONDS,
    )
    return out.strip()


class PushRefusedError(GitError):  # noqa: N818 - beside StateRefConflict, a refusal
    """The remote refused a push for a reason that is not a stale lease: a permission
    (HTTP 403 through a proxy) or a hook that declined it. The remote's ref did not move,
    and nobody else moved it either."""


_STALE_LEASE = "(stale info)"
"""git's own words when `--force-with-lease` finds the remote's ref is not the expected
one: `! [rejected] <sha> -> <ref> (stale info)`. A remote that refuses the push says
`! [remote rejected] ... (pre-receive hook declined)` or `RPC failed; HTTP 403` instead;
git fails the same way for all of them."""


def push_ref_cas(cwd: Path, remote: str, sha: str, ref: str, *, expected_old: str | None) -> bool:
    """Push *sha* to *ref* on *remote* only if the remote still has *expected_old* there
    (`--force-with-lease=<ref>:<old>`; None means the ref must not exist yet). Whether
    it landed: False when the lease was stale, i.e. the remote's ref is not
    *expected_old* any more.

    The lease is told apart by git's `(stale info)` or, failing that, by reading the
    remote's ref again: a ref that is not *expected_old* is a lost race. One that still is,
    or that cannot be read, is a failed connection (`TransientPushError`) or the remote's
    refusal (`PushRefusedError`), as git's words say (gh#1959); both carry them."""
    lease = f"--force-with-lease={ref}:{expected_old or ''}"
    try:
        try:
            git(["push", "--quiet", "--no-verify", lease, remote, f"{sha}:{ref}"], cwd)
        except UnicodeDecodeError as exc:  # a server's own words: only the ref says what became
            raise GitError("the remote's words are not UTF-8") from exc
    except GitError as exc:
        if _STALE_LEASE in exc.output:
            return False
        try:
            now = remote_ref(cwd, remote, ref)
        except GitError:
            raise _push_failure(exc, read=False) from exc
        if now == sha:
            return True  # the push landed, but its acknowledgement was lost
        if now != expected_old:
            return False
        raise _push_failure(exc) from exc
    return True


class LeaseLostError(GitError):  # noqa: N818 - a lost race, beside PushRefusedError
    """A leased push found a ref the remote holds at another sha than the lease named
    (git's `(stale info)`): another writer moved it. With `--atomic` no ref moved."""


class TransientPushError(GitError):  # noqa: N818 - beside PushRefusedError, a non-refusal
    """A push that failed in transport (a timeout, a hang-up, DNS, a server 5xx) and whose
    refs the remote does not hold, or could not be asked about (the words then say so):
    nobody refused it, so nothing is held for it; the caller tries again next pass
    (l-errors-r1)."""


_TRANSPORT = re.compile(
    r"unable to access 'https?:|RPC failed; curl (?!22\b)\d+|could not read from remote|"
    r"timed out|hung up|could not resolve host|failed to connect|"
    r"connection (?:reset|refused|timed out|closed)|network is unreachable|early eof|"
    r"temporary failure|HTTP (?:408|429|5\d\d)|unexpected disconnect|broken pipe",
    re.I,
)
"""A failed connection in git's words. The first three are the lines git itself wraps every
curl and ssh failure in, whatever words those programs use (gh#1959)."""

_DENIED = re.compile(
    r"remote rejected|"
    r"(?:HTTP(?: code)?|returned error:|tunnel failed, response) 4(?!08|29)\d\d|"
    r"permission denied|access denied|authentication fail|"
    r"(?<![\w./@'-])(?<!-> )(?<!merge request for )unauthorized(?![a-z0-9/@'-]|[.:]\w)|"
    r"repository not found|host key verification failed|(?-i:\bERROR: (?!Internal ))",
    re.I,
)
"""A denial, looked for first: git ends one as it ends a dead connection (`HTTP 403`, then
`the remote end hung up unexpectedly`; a forge's own `ERROR: ...` line over ssh, then `Could
not read from remote repository`). `ERROR: ` in capitals is a server's; git writes `error:`.
`unauthorized` is the one denial with no space in it, so the one a branch, host or repository
name can hold: it counts only as a word of its own (gh#2233)."""


def is_transport_failure(words: str) -> bool:
    """Whether git's *words* (`GitError.output`, never its message) read as a failed
    connection rather than a remote's refusal."""
    return _DENIED.search(words) is None and _TRANSPORT.search(words) is not None


def _push_failure(exc: GitError, *, read: bool = True) -> PushRefusedError | TransientPushError:
    """The error a push that failed with *exc* is, judged by git's own words. *read* is False
    when the remote's refs could not be read afterwards: a dead connection then leaves the
    push unknown."""
    words = str(exc)
    if not is_transport_failure(exc.output):
        return PushRefusedError(words, output=exc.output)
    if not read:
        words += "; the remote could not be read again, so whether the push landed is not known"
    return TransientPushError(words, output=exc.output)


def push_verb(exc: GitError) -> str:
    """What the remote did with a push that raised *exc*, for a message: `refused` it, or
    `did not confirm` it when the connection failed (gh#1959)."""
    return "did not confirm" if isinstance(exc, TransientPushError) else "refused"


class AtomicUnsupportedError(GitError):  # noqa: N818 - a refusal of the server's
    """The remote does not support `git push --atomic` (spec 2026-11-19-wave-merge-queue
    R10, R22): nothing was pushed, and there is no non-atomic fallback."""


_NO_ATOMIC = "does not support --atomic"
"""git's own words when the receiving end advertises no `atomic` capability."""


def tree_files(cwd: Path, sha: str) -> list[tuple[str, str, str]]:
    """`(mode, blob sha, path)` for every blob in *sha*'s tree, recursively."""
    out = git_bytes(["ls-tree", "-r", "-z", "--full-tree", sha], cwd)
    entries = []
    for record in out.split(b"\0"):
        if not record:
            continue
        meta, _, path = record.partition(b"\t")
        mode, kind, blob = meta.decode().split(" ")
        if kind == "blob":
            entries.append((mode, blob, path.decode("utf-8", "surrogateescape")))
    return entries


def blob_bytes(cwd: Path, sha: str) -> bytes:
    """The bytes of blob *sha*, exactly as stored."""
    return git_bytes(["cat-file", "blob", sha], cwd)


MIRROR_ENV_NAMES: Final[tuple[str, ...]] = (
    "PATH", "USER", "LOGNAME", "SHELL", "LANG", "TERM", "TMPDIR", "TMP", "TEMP", "SYSTEMROOT",
)  # fmt: skip
"""What a `mirrors:` command inherits by name (spec 2026-11-24-ci-economy R11, security
review), beside every `LC_*` and `MIRROR_UV_NAMES`: enough to find its programs. No forge
token, no `FR_*` setting, no `SSH_AUTH_SOCK`, and not the operator's HOME: the command runs
the queued PRs' code."""
MIRROR_UV_NAMES: Final[tuple[str, ...]] = (
    "UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR", "UV_PYTHON", "UV_NO_PROGRESS", "UV_OFFLINE",
    "UV_FROZEN",
)  # fmt: skip
"""The uv settings a mirror inherits, by name: never an index URL or a credential."""


def _uv_dirs(env: Mapping[str, str]) -> dict[str, str]:
    """uv's cache and Python install directories as the operator's environment resolves
    them (uv's own defaults: `$XDG_CACHE_HOME/uv`, `$XDG_DATA_HOME/uv/python`), so a mirror
    with an empty HOME still reuses them."""
    home = Path(env.get("HOME") or Path.home())
    cache = env.get("XDG_CACHE_HOME") or str(home / ".cache")
    data = env.get("XDG_DATA_HOME") or str(home / ".local" / "share")
    return {
        "UV_CACHE_DIR": env.get("UV_CACHE_DIR") or str(Path(cache) / "uv"),
        "UV_PYTHON_INSTALL_DIR": env.get("UV_PYTHON_INSTALL_DIR")
        or str(Path(data) / "uv" / "python"),
    }


def mirror_env(home: Path) -> dict[str, str]:
    """The WHOLE environment a mirror command runs with: `MIRROR_ENV_NAMES`, every `LC_*`,
    `MIRROR_UV_NAMES` (uv's cache and Python directories resolved from this environment
    first), an empty *home* as HOME and its XDG config and data directories (so no
    `~/.config/gh`, `~/.ssh`, `~/.netrc` or `~/.git-credentials` is reachable)."""
    env = {k: v for k, v in os.environ.items()
           if k in MIRROR_ENV_NAMES or k in MIRROR_UV_NAMES or k.startswith("LC_")}  # fmt: skip
    env.update(_uv_dirs(os.environ))
    env.update(
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / ".config"),
        XDG_DATA_HOME=str(home / ".local" / "share"),
    )
    return env


def _kill_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError, PermissionError:
        pass


def _run_isolated(argv: Sequence[str], cwd: Path, timeout: float, what: str) -> None:
    """The one body of `run_mirror` and `run_contained`: *argv* in *cwd* with `mirror_env` as
    its whole environment, in a session and process group of its own. Once it exits or times
    out the whole group is killed, so no background child it left outlives the step. A
    non-zero exit, or a run past *timeout* seconds, raises `GitError` naming the command."""
    if not argv:
        raise GitError(f"an empty {what} command was declared")
    words = shlex.join(argv)
    with (
        tempfile.TemporaryDirectory(prefix="fr-mirror-home-") as home,
        tempfile.TemporaryFile() as out,
    ):
        try:
            proc = subprocess.Popen(
                list(argv), cwd=cwd, env=mirror_env(Path(home)), stdin=subprocess.DEVNULL,
                stdout=out, stderr=subprocess.STDOUT, start_new_session=True,
            )  # fmt: skip
        except OSError as exc:
            raise GitError(f"cannot run `{words}`: {exc}") from exc
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            _kill_group(proc.pid)
            proc.wait()
            raise GitError(f"`{words}` timed out after {timeout:g}s") from exc
        finally:
            _kill_group(proc.pid)
        if code != 0:
            out.seek(0)
            tail = " ".join(out.read().decode("utf-8", "replace").split()[-40:])
            raise GitError(f"`{words}` failed (exit {code}): {tail}")


def run_mirror(argv: Sequence[str], cwd: Path, timeout: float) -> None:
    """Run one `mirrors:` argument list in *cwd*, the git-less export of a combination (spec
    2026-11-24-ci-economy R11), contained as `_run_isolated` says."""
    _run_isolated(argv, cwd, timeout, "mirrors")


def run_contained(command: str, cwd: Path, timeout: float, **fields: str) -> None:
    """Run a command the repo declares in `.fr/triage.yaml` (`version.set`, `version.relock`) in
    *cwd*, the git-less export of a combination, contained exactly like a mirror (spec
    2026-11-29-release-app-hardening-2 R4). `{name}` placeholders are filled from *fields* after
    splitting, so a value can never inject a second argument. No shell is involved. This is not
    a sandbox: the command keeps the OS user, the filesystem and the network."""
    try:
        argv = [part.format(**fields) for part in shlex.split(command)]
    except (KeyError, IndexError, ValueError) as exc:
        raise GitError(
            f"cannot fill the placeholders of `{command}`: {type(exc).__name__} {exc} "
            f"(only {', '.join('{' + k + '}' for k in fields) or 'no placeholder'} may be named)"
        ) from exc
    _run_isolated(argv, cwd, timeout, "version")


def run_program(argv: Sequence[str], cwd: Path, timeout: float) -> tuple[int, str, str]:
    """Run the repo's release program (spec 2026-12-09-gates-and-queue R56) in *cwd*, the copy
    of the repo at the tip of its default branch, with `mirror_env` as its WHOLE environment
    (no forge credential, no `FR_*`, an empty HOME), in a process group of its own that is
    killed once it exits. Returns `(exit code, stdout, the tail of stderr)`; a program that
    cannot start or runs past *timeout* seconds raises `GitError`."""
    if not argv:
        raise GitError("an empty release_program was declared")
    words = shlex.join(argv)
    with (
        tempfile.TemporaryDirectory(prefix="fr-release-home-") as home,
        tempfile.TemporaryFile() as out,
        tempfile.TemporaryFile() as err,
    ):
        try:
            proc = subprocess.Popen(
                list(argv), cwd=cwd, env=mirror_env(Path(home)), stdin=subprocess.DEVNULL,
                stdout=out, stderr=err, start_new_session=True,
            )  # fmt: skip
        except OSError as exc:
            raise GitError(f"cannot run `{words}`: {exc}") from exc
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            _kill_group(proc.pid)
            proc.wait()
            raise GitError(f"`{words}` timed out after {timeout:g}s") from exc
        finally:
            _kill_group(proc.pid)
        out.seek(0)
        err.seek(0)
        tail = " ".join(err.read().decode("utf-8", "replace").split()[-40:])
        return code, out.read().decode("utf-8", "replace"), tail


SANDBOX_SLOT_REF: Final = "refs/heads/fr-release-slot"


def seed_sandbox(src: Path, dest: Path, sha: str, refs: Mapping[str, str]) -> None:
    """A throwaway repository at *dest* for the release program (spec 2026-12-09-gates-and-queue
    R56; security review p9): a git dir of its own, made with no template (so no hook), that
    shares no object store, ref or config with *src*. *sha* (with its history) and each of
    *refs* (ref name -> commit) are pushed into it from *src* with no hook, and *sha* is checked
    out detached with `core.symlinks=false` set in its config, so each symlink of the slot is a
    plain file holding its target and no path the program reads or writes leads out of *dest*
    (review p9-r2). Every git call here runs before the program does: nothing of fr's ever runs
    git in *dest* again, since the program may have changed its config, hooks and refs."""
    git(["init", "-q", "--template=", str(dest)], dest.parent)
    git(["config", "core.symlinks", "false"], dest)
    specs = [f"{sha}:{SANDBOX_SLOT_REF}", *(f"{commit}:{ref}" for ref, commit in refs.items())]
    for i in range(0, len(specs), 200):  # bounded argv
        git(["push", "-q", "--no-verify", str(dest), *specs[i : i + 200]], src)
    git(["-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
         "checkout", "-q", "--detach", sha], dest)  # fmt: skip


def _regular_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8", "surrogateescape")


def snapshot_export(
    root: Path,
    tracked: Sequence[str],
    ignored: Callable[[list[str]], Sequence[str]],
    *,
    own_git: bool = False,
) -> dict[str, str]:
    """Every path under *root* (an export, no `.git`) that a mirror may be judged by: each
    regular file's text, `IRREGULAR` plus a kind for anything else, symlinks never followed.
    A new path or directory the repo's ignore rules exclude (*ignored*, asked of the scratch
    worktree with paths relative to *root*) is left out, so a `.venv` or `__pycache__` the
    commands made is not a change. A path with a `.git` component is never asked and always
    kept, so the caller sees a mirror that wrote git metadata. *own_git*: *root* is a
    sandbox repository (`seed_sandbox`) whose own top-level `.git` is no file of the tree and
    is never read; a `.git` anywhere below it is still kept."""
    known = set(tracked)
    known_dirs = {str(parent) for t in known for parent in Path(t).parents}
    out: dict[str, str] = {}
    new: list[str] = []
    for top, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        rel_top = os.path.relpath(top, root)
        prefix = "" if rel_top == "." else rel_top + "/"
        if own_git and not prefix:
            dirnames[:] = [d for d in dirnames if d != ".git"]
            filenames = [f for f in filenames if f != ".git"]
        fresh = [
            d
            for d in dirnames
            if prefix + d not in known_dirs
            and not os.path.islink(os.path.join(top, d))
            and d != ".git"  # never asked of the ignore rules: always seen (review #1647)
        ]
        asked = ignored([prefix + d + "/" for d in fresh]) if fresh else ()
        dropped = {d.rstrip("/") for d in asked}
        dirnames[:] = [d for d in dirnames if prefix + d not in dropped]
        for name in [*filenames, *(d for d in dirnames if os.path.islink(os.path.join(top, d)))]:
            rel, full = prefix + name, Path(top) / name
            if full.is_symlink():
                out[rel] = f"{IRREGULAR}symlink -> {os.readlink(full)}"
            elif stat.S_ISREG(full.lstat().st_mode):
                out[rel] = _regular_text(full)
            else:
                out[rel] = f"{IRREGULAR}special"
            if rel not in known:
                new.append(rel)
    asked_new = [rel for rel in new if ".git" not in rel.split("/")]
    for rel in ignored(asked_new) if asked_new else ():
        out.pop(rel, None)
    return out


# ------------------------------------------------------------------ origin

_REMOTE = re.compile(
    r"^(?:[a-z+]+://(?:[^@/]+@)?[^/:]+(?::\d+)?/|[^@/:]+@[^:]+:)(?P<path>.+?)(?:\.git)?/?$"
)


def repo_of_url(url: str) -> str | None:
    """`OWNER/REPO` of a remote URL (https, ssh or scp-like); None for a local path."""
    m = _REMOTE.match(url.strip())
    if m is None:
        return None
    parts = m["path"].strip("/").split("/")
    return "/".join(parts[-2:]) if len(parts) >= 2 else None


@dataclass(frozen=True)
class CheckoutFacts:
    """What `adopt --list` reads of an agent's working directory: the worktree's
    toplevel, `origin`'s URL and `owner/name` (None when it has none), the branch
    checked out there (None when detached), the default branch (None when
    `origin/HEAD` is unset) and the repository's main worktree."""

    toplevel: Path
    origin_url: str | None
    repo: str | None
    branch: str | None
    default: str | None
    main_worktree: Path


class Checkout:
    """A local clone of a batch's repo (spec §3.I), driven through git only."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._line_counts: dict[str, dict[str, int]] = {}  # commit -> path -> lines

    @classmethod
    def at(cls, path: Path | None) -> Checkout:
        """The clone at *path*, or the current directory's git toplevel."""
        start = path if path is not None else Path.cwd()
        if not start.is_dir():
            raise GitError(f"--checkout {start} is not a directory")
        try:
            top = git(["rev-parse", "--show-toplevel"], start).strip()
        except GitError as exc:
            if "not a git repository" not in str(exc).lower():
                raise GitError(f"git could not read the clone at {start}: {exc}") from exc
            raise NotAClone(
                f"{start} is not inside a git clone; give --checkout PATH to a clone "
                "of the batch's repo"
            ) from exc
        return cls(Path(top))

    @classmethod
    def facts(cls, cwd: Path) -> CheckoutFacts | None:
        """The facts of the checkout *cwd* sits in; None when it is no checkout. Only
        a missing toplevel is None: an `origin` or default branch that cannot be read
        is that field alone None."""
        if not cwd.is_dir():
            return None
        try:
            top = Path(git(["rev-parse", "--show-toplevel"], cwd).strip())
        except GitError:
            return None
        checkout = cls(top)
        try:
            url: str | None = checkout.origin_url()
        except GitError:
            url = None
        try:
            default: str | None = checkout.default_branch()
        except GitError:
            default = None
        try:
            main = checkout.main_worktree()
        except GitError:
            main = top.resolve()
        return CheckoutFacts(
            toplevel=top.resolve(),
            origin_url=url,
            repo=repo_of_url(url) if url else None,
            branch=checkout.head_branch(),
            default=default,
            main_worktree=main,
        )

    def origin_url(self) -> str:
        return git(["remote", "get-url", "origin"], self.path).strip()

    def view(self) -> ArtifactView:
        """Where this clone's features' artifacts are read (`fr.artifacts.view`): the default
        ref under `repo`, the placement's own ref under quiet and stealth."""
        from fr.artifacts.view import view_for

        return view_for(self.path)

    def origin_repo(self) -> str | None:
        return repo_of_url(self.origin_url())

    @classmethod
    def here(cls, repos: Iterable[str]) -> tuple[str, Checkout] | None:
        """The repo of *repos* whose clone this command runs in (its `origin`), with that
        clone; None when its origin is none of them, or it has no `origin`. `NotAClone` outside
        a clone, `GitError` when git cannot read it."""
        try:
            checkout = cls.at(None)
            origin = (checkout.origin_repo() or "").lower()
        except GitError as exc:
            if "no such remote" in str(exc).lower():
                return None
            raise
        repo = next((r for r in repos if r.lower() == origin), None)
        return (repo, checkout) if repo is not None else None

    def remote_urls(self, remote: str) -> list[str]:
        """Every URL a write to *remote* could reach: its fetch URLs, then its push URLs
        (`get-url --push --all` differs from the fetch URL when `pushurl` is set)."""
        out: list[str] = []
        for flags in (["--all"], ["--push", "--all"]):
            text = git(["remote", "get-url", *flags, remote], self.path)
            out += [line.strip() for line in text.splitlines() if line.strip()]
        return out

    def default_branch(self) -> str:
        """`origin/HEAD`'s branch, which `git clone` records. A clone without it (a
        cloud session's, gh#1100) asks origin once and records the answer."""
        head = ["symbolic-ref", "--short", "refs/remotes/origin/HEAD"]
        try:
            ref = git(head, self.path)
        except GitError:
            try:
                git(["remote", "set-head", "origin", "--auto"], self.path)
                ref = git(head, self.path)
            except GitError as exc:
                raise GitError(
                    f"cannot tell {self.path}'s default branch (origin/HEAD is unset, and "
                    f"origin did not say: {exc}); run `git remote set-head origin --auto` "
                    "there"
                ) from exc
        return ref.strip().removeprefix("origin/")

    def fetch(self) -> None:
        git(["fetch", "--quiet", "--prune", "origin"], self.path)

    def show(self, ref: str, file: str) -> str | None:
        """*file*'s UTF-8 text at *ref*, or None when it does not exist there (`show_text`:
        a non-UTF-8 blob is a `GitError`)."""
        return show_text(self.path, ref, file)

    def show_bytes(self, ref: str, file: str) -> bytes | None:
        """*file*'s exact content at *ref*, or None when it does not exist there."""
        return show_bytes(self.path, ref, file)

    def remote_branch_exists(self, branch: str) -> bool:
        out = git(["ls-remote", "--heads", "origin", f"refs/heads/{branch}"], self.path)
        return bool(out.strip())

    def has_branch(self, branch: str) -> bool:
        """A local branch *branch* exists."""
        return git_ok(["show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], self.path)

    def make_branch(self, branch: str, commit: str) -> None:
        """Make local *branch* at *commit*, tracking nothing; a branch of that name that
        appeared meanwhile makes it fail, never move (2026-12-batch-prerequisite-ancestry R2)."""
        git(["branch", "--no-track", branch, commit], self.path)

    def worktree_of(self, branch: str) -> Path | None:
        """The worktree *branch* is checked out in (`git worktree list`), or None."""
        out = git(["worktree", "list", "--porcelain"], self.path)
        where: Path | None = None
        for line in out.splitlines():
            if line.startswith("worktree "):
                where = Path(line.removeprefix("worktree ")).resolve()
            elif line == f"branch refs/heads/{branch}" and where is not None:
                return where
        return None

    def main_worktree(self) -> Path:
        """The repository's main (non-linked) worktree, wherever this checkout is: the
        first entry of `git worktree list`."""
        for line in git(["worktree", "list", "--porcelain"], self.path).splitlines():
            if line.startswith("worktree "):
                return Path(line.removeprefix("worktree ")).resolve()
        return self.path.resolve()

    def current_branch(self) -> str | None:
        """The branch checked out in the MAIN worktree, or None when HEAD is detached."""
        return _head_branch(self.main_worktree())

    def head_branch(self) -> str | None:
        """The branch checked out in THIS checkout's worktree, or None when detached."""
        return _head_branch(self.path)

    def dirty_paths(self) -> tuple[str, ...]:
        """The paths `git status --porcelain` reports in the MAIN worktree, tracked or
        untracked; empty when it is clean (default-branch adopt, R7)."""
        raw = git_bytes(
            ["status", "--porcelain", "--untracked-files=normal", "-z"], self.main_worktree()
        ).split(b"\0")
        paths: list[str] = []
        skip = False
        for entry in raw:
            if skip:  # the source path of a rename or copy
                skip = False
                continue
            if len(entry) < 4:
                continue
            paths.append(os.fsdecode(entry[3:]))
            skip = entry[0] in b"RC"
        return tuple(paths)

    def unpushed(self, branch: str) -> tuple[str, ...]:
        """`<sha> <subject>` for each commit on local *branch* that `origin/<branch>`
        lacks, newest first, read in the main worktree (R7). Fetch first."""
        out = git(
            ["log", "--format=%h %s", f"origin/{branch}..refs/heads/{branch}"],
            self.main_worktree(),
        )
        return tuple(line for line in out.splitlines() if line)

    def ahead(self, ref: str, base: str) -> int:
        """How many commits *ref* has that *base* lacks (`base..ref`)."""
        out = git(["rev-list", "--count", f"{base}..{ref}"], self.main_worktree())
        return int(out.strip() or "0")

    def publish_branch(self, branch: str) -> None:
        """Push local *branch* to origin and make that its upstream (batch adopt, §C)."""
        git(
            ["push", "--quiet", "-u", "origin", f"refs/heads/{branch}:refs/heads/{branch}"],
            self.path,
        )

    def rev_parse(self, ref: str) -> str:
        return git(["rev-parse", ref], self.path).strip()

    def short_rev(self, ref: str) -> str | None:
        """*ref*'s abbreviated commit, or None when it names no commit here."""
        try:
            return (
                git(
                    ["rev-parse", "--verify", "--quiet", "--short", f"{ref}^{{commit}}"], self.path
                ).strip()
                or None
            )
        except GitError:
            return None

    def line_counts_at(self, commit: str) -> dict[str, int]:
        """Path -> line count of every regular text file in the tree at *commit*, an
        abbreviated or full commit id (never a ref name, whose commit can move).

        Two processes per commit, cached by it: `git ls-tree -r -l -z` (modes and sizes,
        paths unquoted) and `git grep -I -c '' -z` (one exact newline-based count per text
        file). Symlinks (mode 120000) and submodules (160000) are left out, binary files
        are skipped by `-I`, and an empty regular file counts 0 lines (its size is 0)."""
        cached = self._line_counts.get(commit)
        if cached is not None:
            return cached
        listing = git_bytes(["ls-tree", "-r", "-l", "-z", commit], self.path)
        regular: dict[str, int] = {}  # path -> size
        for entry in listing.split(b"\0"):
            meta, _, raw = entry.partition(b"\t")
            fields = meta.split()
            if len(fields) == 4 and fields[0] in (b"100644", b"100755"):
                regular[os.fsdecode(raw)] = int(fields[3]) if fields[3].isdigit() else -1
        counted = git_bytes(["grep", "-I", "-c", "-z", "", commit], self.path, ok=(0, 1))
        counts = {name: 0 for name, size in regular.items() if size == 0}
        prefix = f"{commit}:"
        for match in re.finditer(rb"([^\0]*)\0(\d+)\n", counted):
            path = os.fsdecode(match[1]).removeprefix(prefix)
            if path in regular:
                counts[path] = int(match[2])
        self._line_counts[commit] = counts
        return counts

    def is_ancestor(self, ancestor: str, descendant: str) -> bool:
        return git_ok(["merge-base", "--is-ancestor", ancestor, descendant], self.path)

    def leads(self, onto: str, target: str) -> bool:
        """Whether *onto* is an ancestor of (or is) *target* (spec 2026-11-24-wave-queue-gaps
        R2). Unlike `is_ancestor`, a missing object raises `GitError` (R5), never False."""
        return not git(["rev-list", "-n", "1", onto, f"^{target}"], self.path).strip()

    def carried(self, head: str, target: str, built: Iterable[str]) -> tuple[str, ...]:
        """The shas of *built* that *head* reaches and *target* does not (R4), newest first,
        less any that was rebuilt fresh into *target*'s history (a commit there with its
        tree and parents, R13 of 2026-11-19-wave-merge-queue). A missing object raises."""
        wanted = set(built)
        out: list[str] = []
        for sha in git(["rev-list", head, f"^{target}"], self.path).split():
            if sha not in wanted:
                continue
            line = git(["log", "-1", "--format=%T %P", sha], self.path).strip()
            parents = line.split()[1:]
            since = [target, f"^{parents[0]}"] if parents else [target]
            twins = git(["log", "--format=%H %T %P", *since], self.path).splitlines()
            if not any(t.split(" ", 1)[1] == line for t in twins if t.split()[0] != sha):
                out.append(sha)
        return tuple(out)

    def changed_paths(self, ref: str, head: str) -> frozenset[str]:
        """The paths *head* changed since it forked from *ref* (`ref...head`)."""
        out = git(["diff", "--name-only", "--no-renames", "-z", f"{ref}...{head}"], self.path)
        return frozenset(p for p in out.split("\0") if p)

    def patch_id(self, head: str, ref: str) -> str:
        """*head*'s patch-id against its merge base with *ref* (spec 2026-11-19-wave-merge-queue
        R12): `PATCH_ID_DIFF` from the merge base to *head*, piped to `PATCH_ID`, so
        whitespace and binary content count and no host configuration (prefixes, renames,
        context, algorithm, order, textconv, an external diff) moves it. The first field of
        the output; "" for an empty diff, which `git patch-id` answers with nothing."""
        base = git(["merge-base", head, ref], self.path).strip()
        diff: bytes = _run(
            [*PATCH_ID_DIFF, base, head], self.path, text=False, timeout=GIT_TIMEOUT_SECONDS,
            env=PATCH_ID_ENV,
        )  # fmt: skip
        if not diff:
            return ""
        out: bytes = _run(
            list(PATCH_ID), self.path, text=False, stdin=diff, timeout=GIT_TIMEOUT_SECONDS,
            env=PATCH_ID_ENV,
        )  # fmt: skip
        fields = out.decode("ascii", "replace").split()
        return fields[0] if fields else ""

    def clean_succession(self, approved: str, head: str, *, base: Callable[[], str]) -> bool:
        """Whether *head* follows *approved* only by moves that cannot change the PR's diff
        (spec 2026-11-19-wave-merge-queue R12, l-security-r1): *approved* is an ancestor of
        *head*, and every commit on the first-parent chain between them is either an empty
        non-merge commit or a two-parent merge whose tree equals the automatic merge of its
        parents (`git merge-tree --write-tree`, clean). A hand-edited merge resolution, a
        commit that changes a tree, or a head that does not descend from *approved* is not.
        `git patch-id` ignores hunk positions, so this is what keeps a moved hunk from
        passing for the approved one. A merge brings in the default branch only: its second
        parent must be an ancestor of *base*, the caller's answer to "main as it stood" (gates-
        and-queue l-security-r2), or a clean merge of any other branch would change the diff.
        For a PR not merged yet that is `default_ref`; for a merged one `landing_base`, since
        every commit of a merged PR is reachable from main through its own landing. *base* is
        asked only when the chain holds a merge. Raises `GitError` when git cannot run or
        *base* cannot be told."""
        if approved == head:
            return True
        if not git_ok(["merge-base", "--is-ancestor", approved, head], self.path):
            return False
        chain = git(
            ["rev-list", "--first-parent", "--parents", "--topo-order", f"{approved}..{head}"],
            self.path,
        ).splitlines()
        if not chain:
            return False
        oldest = chain[-1].split()
        if len(oldest) < 2 or oldest[1] != approved:
            return False  # approved is reached only through a merge's second parent
        for line in chain:
            commit, *parents = line.split()
            tree = git(["rev-parse", f"{commit}^{{tree}}"], self.path).strip()
            if len(parents) == 1:
                if tree != git(["rev-parse", f"{parents[0]}^{{tree}}"], self.path).strip():
                    return False
            elif len(parents) == 2:
                code, out = _run(
                    ["git", "merge-tree", "--write-tree", "--no-messages", *parents],
                    self.path, coded=True, timeout=GIT_TIMEOUT_SECONDS,
                )  # fmt: skip
                if code != 0 or out.split() == [] or out.split()[0] != tree:
                    return False
                if not git_ok(["merge-base", "--is-ancestor", parents[1], base()], self.path):
                    return False
            else:
                return False
        return True

    def proof_covers(self, proved: str, head: str) -> bool:
        """Whether an open PR's *head* still is the build that was proven at *proved* (spec
        2026-12-batch-premerge-ops-coverage R15), judged along the first-parent chain from
        *head* back to *proved*: every merge is a clean one of the default branch
        (`clean_succession`), and between two merges the code tree (`fr.run.code_tree`, fr's own
        files left out) ends as it began, so commits of fr's files and a change with its revert
        count for nothing. Equal code trees across a merge say too little: the merge may have
        dropped the default branch's side. False when the chain does not reach *proved*. Raises
        `GitError` or `GitUnavailableError` when git cannot tell."""
        from fr.run.code_tree import code_tree

        chain = git(
            ["rev-list", "--first-parent", "--parents", "--topo-order", "--reverse",
             "--end-of-options", f"{proved}..{head}"],
            self.path,
        ).splitlines()  # fmt: skip
        if not chain:
            found = ["rev-parse", "--verify", "--end-of-options", f"{head}^{{commit}}"]
            return git(found, self.path).strip() == proved
        if chain[0].split()[1:2] != [proved]:
            return False
        start = proved  # where the stretch without a merge begins
        for line in chain:
            commit, *parents = line.split()
            if len(parents) < 2:
                continue
            if code_tree(self.path, start) != code_tree(self.path, parents[0]):
                return False
            if not self.clean_succession(parents[0], commit, base=self.default_ref):
                return False
            start = commit
        return code_tree(self.path, start) == code_tree(self.path, head)

    def review_covers(self, reviewed: str, tree: str, head: str) -> bool:
        """Whether the review of the code *tree* at *reviewed* covers *head*: the code is
        *tree* again up to the first merge, whatever commits lie between (fr's own records
        under `repo`, a change and its revert), and from there only clean merges of the
        default branch follow (`clean_succession`). The same code after a merge is another
        diff: the branch's side may have been kept (d-r7). Raises `GitError` or
        `GitUnavailableError` when git cannot tell."""
        from fr.run.code_tree import code_tree

        merges = git(
            ["rev-list", "--first-parent", "--merges", "--reverse", f"{reviewed}..{head}"],
            self.path,
        ).split()
        start = f"{merges[0]}^1" if merges else head
        start = git(["rev-parse", "--verify", start], self.path).strip()
        if not self.leads(reviewed, start) or code_tree(self.path, start) != tree:
            return False
        return self.clean_succession(start, head, base=self.default_ref)

    def default_ref(self) -> str:
        """`origin/<default>`'s commit; raises `GitError` when it cannot be read."""
        ref = f"refs/remotes/origin/{self.default_branch()}"
        return git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], self.path).strip()

    def landing_base(self, approved: str) -> str:
        """Main as it stood before the PR whose head descends from *approved* landed (gates-
        and-queue l-security-r2): on `origin/<default>`'s first-parent line, the commit before
        the first one that holds *approved*. For a merge landing that is the landing's first
        parent; for a fast-forward one, *approved*'s own first parent, which lets no merge
        after *approved* bring anything in. Raises `GitError` when *approved* is not on main
        or the line has no commit before it."""
        main = self.default_ref()
        line = git(["rev-list", "--first-parent", main], self.path).split()
        lo, hi = 0, len(line)  # line[:k] holds approved, line[k:] does not (monotone)
        while lo < hi:
            mid = (lo + hi) // 2
            if git_ok(["merge-base", "--is-ancestor", approved, line[mid]], self.path):
                lo = mid + 1
            else:
                hi = mid
        if lo == 0:
            raise GitError(f"{approved[:12]} is not on origin/{self.default_branch()}: the main "
                           "it landed on cannot be told")  # fmt: skip
        if lo >= len(line):
            raise GitError(f"origin/{self.default_branch()} has no commit before {approved[:12]} "
                           "landed")  # fmt: skip
        return line[lo]

    def landed_succession(self, approved: str, head: str) -> bool:
        """`clean_succession` for a merged PR: judged against `landing_base`."""
        return self.clean_succession(approved, head, base=lambda: self.landing_base(approved))

    def refresh_remote_branch(self, branch: str) -> None:
        """Fetch origin's *branch* into `origin/<branch>` now (forced: the remote is the
        truth), for a read that must not use a stale copy (wave-merge-queue R12)."""
        git(["fetch", "--quiet", "--no-tags", "origin",
             f"+refs/heads/{branch}:refs/remotes/origin/{branch}"], self.path)  # fmt: skip

    # ------------------------------------------------------ the wave driver

    def fast_forward(self) -> None:
        """Fetch, then fast-forward the checked-out default branch to origin's
        (wave-driver §B). A clone on any other branch is refused by name: the
        driver never switches an operator's branch for them."""
        self.fetch()
        default = self.default_branch()
        current = git(["rev-parse", "--abbrev-ref", "HEAD"], self.path).strip()
        if current != default:
            raise GitError(
                f"{self.path} is on {current}, not {default}; the driver fast-forwards "
                f"the default branch only — check out {default} there"
            )
        git(["merge", "--ff-only", "--quiet", f"origin/{default}"], self.path)

    def released_after(self, merge_commit: str) -> bool:
        """Whether `origin/<default>` carries a `release: ...` commit that descends
        from *merge_commit* — the release that follows THIS merge (wave-driver §B
        step 2). A release cut before the merge, or from a side line the merge is
        not on, does not count (review rg-9); an unknown merge commit is never
        released, so the caller falls back to the ten-minute rule."""
        if not merge_commit:
            return False
        tip = f"origin/{self.default_branch()}"
        if not self.is_ancestor(merge_commit, tip):
            return False
        out = git(["log", f"{merge_commit}..{tip}", "--format=%H %s"], self.path)
        for line in out.splitlines():
            sha, _, subject = line.partition(" ")
            if subject.startswith("release: ") and self.is_ancestor(merge_commit, sha):
                return True
        return False

    def added_paths(self, merge_commit: str) -> tuple[str, ...]:
        """The paths *merge_commit* added against its first parent: what a batch's
        merge brought in, read for the driver's "already archived" check. An unknown
        or root commit added nothing knowable, so it returns ()."""
        if not merge_commit or not git_ok(
            ["cat-file", "-e", f"{merge_commit}^1^{{commit}}"], self.path
        ):
            return ()
        out = git(
            ["diff", "--name-only", "--no-renames", "--diff-filter=A", "-z",
             f"{merge_commit}^1", merge_commit],
            self.path,
        )  # fmt: skip
        return tuple(p for p in out.split("\0") if p)

    def exists_at(self, ref: str, path: str) -> bool:
        return git_ok(["cat-file", "-e", f"{ref}:{path}"], self.path)

    def reach_commit(self, sha: str, branch: str) -> bool:
        """Whether this clone has commit *sha*, fetching origin's *branch* once when it
        does not (a PR head the clone never saw). A failed fetch is no commit."""
        return not self.reach_failure(sha, branch)

    def reach_failure(self, sha: str, branch: str) -> str:
        """Why `reach_commit` would be False ("" when the clone has *sha*): no head, the
        fetch of *branch* failing (its error), origin having no such branch, or the fetched
        branch not holding *sha* (batch-merge-readiness R1: a cause is never dropped)."""
        if not sha:
            return "the PR has no head sha"
        if has_commit(self.path, sha):
            return ""
        try:
            fetched = fetch_ref(self.path, "origin", f"refs/heads/{branch}")
        except GitError as exc:
            return f"fetch of {branch} failed: {exc}"
        if fetched is None:
            return f"origin has no branch {branch}"
        return "" if has_commit(self.path, sha) else f"{sha[:12]} is not on origin's {branch}"

    def list_dir(self, ref: str, directory: str) -> list[str]:
        """The names of the entries directly under *directory* at *ref*; empty when it
        is absent there."""
        if not self.exists_at(ref, directory):
            return []
        out = git_bytes(["ls-tree", "-z", "--name-only", f"{ref}:{directory}"], self.path)
        return sorted(os.fsdecode(n) for n in out.split(b"\0") if n)

    def snapshot_paths(self, ref: str, paths: tuple[str, ...], dest: Path) -> None:
        """Write *paths* (files or directories) as they are at *ref* into *dest*, a
        fresh git repo with this clone's origin, so a reader that resolves a repo's
        declarations reads the default branch's, never this working tree's (review
        rg-5). Nothing in this clone changes."""
        git(["init", "--quiet", str(dest)], self.path)
        git(["remote", "add", "origin", self.origin_url()], dest)
        # `-z`: names unquoted, so a non-ASCII path is copied, not skipped as unknown. The
        # mode is kept: an executable at *ref* (a repo's `.fr/candidate-install`) is
        # executable in the copy, so a reader that asks whether it can run it is answered
        # as on the branch (p4-r7).
        listed = git_bytes(["ls-tree", "-r", "-z", ref, "--", *paths], self.path) if paths else b""
        for record in (r for r in listed.split(b"\0") if r):
            meta, _, raw = record.partition(b"\t")
            name = os.fsdecode(raw)
            content = self.show_bytes(ref, name)  # any file, binary included (gh#889)
            if content is None:
                continue
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            if meta.split(b" ")[0] == b"100755":
                target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        # Make the copy a coherent repo whose default branch IS the snapshot: the settings
        # loader reads policy from the default ref's commit and refuses a remote whose
        # default it cannot resolve (spec 2026-11-04-repo-feature-settings R2).
        git(["add", "-A", "--force"], dest)
        git(
            [
                "-c", "user.name=fr", "-c", "user.email=fr@fr.invalid",
                "-c", "commit.gpgsign=false",
                "commit", "--quiet", "--allow-empty", "--no-verify", "-m", f"snapshot of {ref}",
            ],
            dest,
        )  # fmt: skip
        git(["update-ref", "refs/remotes/origin/main", "HEAD"], dest)
        git(["symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"], dest)

    # ------------------------------------------------ the wave merge queue

    def push_leased(
        self,
        refspecs: Sequence[tuple[str, str]],
        leases: Mapping[str, str | None],
        *,
        atomic: bool,
    ) -> None:
        """Push each `(sha, ref)` of *refspecs* to origin, every ref leased on the sha
        *leases* names for it (None: the ref must not exist yet), as ONE push; *atomic*
        makes it all or nothing (spec 2026-11-19-wave-merge-queue R4, R10).

        A lease the remote's ref no longer matches raises `LeaseLostError`; a remote that
        cannot push atomically `AtomicUnsupportedError`; any other refusal (a protection
        rule, a hook, a permission) `PushRefusedError` with git's own words, which carry
        the remote's (a GitHub `GH006` or `GH013`, say). Any other failure reads the remote's
        refs again: they hold exactly the pushed shas, the push landed (no error); they do
        not and git's words read as a failed connection, `TransientPushError`."""
        if not refspecs:
            return
        argv = ["push", "--quiet", "--no-verify", *(["--atomic"] if atomic else [])]
        for _sha, ref in refspecs:
            argv.append(f"--force-with-lease={ref}:{leases.get(ref) or ''}")
        argv += ["origin", *(f"{sha}:{ref}" for sha, ref in refspecs)]
        try:
            git(argv, self.path)
        except GitError as exc:
            if _NO_ATOMIC in exc.output:
                raise AtomicUnsupportedError(str(exc), output=exc.output) from exc
            if _STALE_LEASE in exc.output:
                raise LeaseLostError(str(exc), output=exc.output) from exc
            # l-errors-r1: a refusal is told from a transport failure by the remote's refs
            try:
                held = {ref: remote_ref(self.path, "origin", ref) for _sha, ref in refspecs}
            except GitError:
                raise _push_failure(exc, read=False) from exc
            if all(held[ref] == sha for sha, ref in refspecs):
                return  # the push landed and the connection died on the way back
            raise _push_failure(exc) from exc

    def remote_sha(self, ref: str) -> str | None:
        """The sha origin holds at the fully qualified *ref* now, None when none."""
        return remote_ref(self.path, "origin", ref)

    def fetch_remote_ref(self, ref: str) -> str | None:
        """Fetch origin's fully qualified *ref* (forced: the remote is the truth) and return
        the sha it holds, None when origin has none: the hold's read (R17)."""
        return fetch_ref(self.path, "origin", ref)

    def ref_commit(self, parent: str, message: str, *, previous: str | None = None) -> str:
        """A commit of *parent*'s tree on *parent* with *message* and fr's fixed identity,
        written without touching HEAD or any ref: a hold (R17). With *previous* (the hold
        commit the ref holds now) it is a merge commit whose SECOND parent is *previous*, so
        the push that replaces the hold is a fast-forward and a remote that refuses
        non-fast-forward pushes accepts it; the first parent keeps its meaning."""
        argv = ["git", "commit-tree", f"{parent}^{{tree}}", "-p", parent]
        if previous is not None and previous != parent:
            argv += ["-p", previous]
        out: str = _run(argv + ["-m", message], self.path, env=_REF_IDENTITY,
                        timeout=GIT_TIMEOUT_SECONDS)  # fmt: skip
        return out.strip()

    def release_commits(self, base: str, head: str) -> tuple[tuple[str, str], ...]:
        """`(sha, subject)` of every `release: v...` commit in *base*..*head*, oldest first:
        the releases cut while a queue was open (R27)."""
        out = git(["log", "--reverse", "--format=%H\t%s", "--grep=^release: v", f"{base}..{head}"],
                  self.path)  # fmt: skip
        rows = (line.partition("\t") for line in out.splitlines() if line)
        return tuple((sha, subject) for sha, _, subject in rows)

    def seed_sandbox(
        self, dest: Path, sha: str, refs: Mapping[str, str]
    ) -> tuple[list[str], frozenset[str]]:
        """`seed_sandbox` from this clone into *dest*: the paths *sha* tracks, and those of them
        that are symlinks in it (checked out there as plain files)."""
        seed_sandbox(self.path, dest, sha, refs)
        files = tree_files(self.path, sha)
        return [path for _m, _b, path in files], frozenset(p for m, _b, p in files if m == "120000")

    def run_release_program(
        self, argv: Sequence[str], cwd: Path, timeout: float
    ) -> tuple[int, str, str]:
        """`run_program` in *cwd*, the git-less copy of the program at the tip of `main`."""
        return run_program(argv, cwd, timeout)

    def tree_of(self, rev: str) -> str:
        """The tree *rev* holds (`<rev>^{tree}`)."""
        return git(["rev-parse", f"{rev}^{{tree}}"], self.path).strip()

    def has_commit(self, sha: str) -> bool:
        return has_commit(self.path, sha)

    def merge_base(self, one: str, two: str) -> str:
        return git(["merge-base", one, two], self.path).strip()

    def committed_at(self, sha: str) -> str:
        """*sha*'s committer date, strict ISO 8601 with its offset (`%cI`)."""
        return git(["show", "-s", "--format=%cI", sha], self.path).strip()

    def parents(self, sha: str) -> tuple[str, ...]:
        """*sha*'s parents, first parent first."""
        return tuple(git(["rev-list", "--parents", "-1", sha], self.path).split()[1:])

    def message(self, sha: str) -> str:
        """*sha*'s full commit message."""
        return git(["log", "-1", "--format=%B", sha], self.path).rstrip("\n")

    def replayed(self, base: str, head: str) -> tuple[str, ...]:
        """The non-merge commits of *base*..*head*, oldest first: what a rebase replays."""
        return tuple(git(["rev-list", "--reverse", "--no-merges", f"{base}..{head}"],
                         self.path).split())  # fmt: skip

    def has_merges(self, base: str, head: str) -> bool:
        """*base*..*head* holds a merge commit: what `rebase` would not replay (p3-r9)."""
        return bool(git(["rev-list", "--merges", "-1", f"{base}..{head}"], self.path).strip())

    def diff_paths(self, one: str, two: str) -> tuple[str, ...]:
        """The paths whose content differs between commits (or trees) *one* and *two*."""
        out = git(["diff", "--name-only", "--no-renames", "-z", one, two], self.path)
        return tuple(p for p in out.split("\0") if p)

    def run_command(self, argv: list[str]) -> str:
        """Run the repo's declared `post_merge` argument list in this clone (R14).

        An argument list, never a shell string: nothing here reaches a shell."""
        if not argv:
            raise GitError("an empty post_merge command was declared")
        out: str = _run(list(argv), self.path)
        return out

    # ------------------------------------------------------- scratch worktree

    def add_worktree(self, where: Path, ref: str) -> Worktree:
        """A detached worktree of *ref* at *where*, replacing a CLEAN one there.

        A worktree merge kept for inspection may hold an operator's manual fix,
        so one with any local change (tracked or untracked) is refused by name
        rather than force-removed (review r3-f6); so is a directory there that
        is not a git worktree at all.
        """
        if where.exists():
            discard = f"`git worktree remove --force {where}`"
            if not (where / ".git").exists():
                raise GitError(
                    f"{where} exists and is not a git worktree; move it aside or delete it, "
                    "then re-run"
                )
            if git(["status", "--porcelain", "--untracked-files=all"], where).strip():
                raise GitError(
                    f"the scratch worktree kept at {where} has local changes, so it is not "
                    f"replaced. Keep what you need, then discard it with {discard} "
                    f"(run in {self.path}) and re-run"
                )
            self.remove_worktree(where)
        where.parent.mkdir(parents=True, exist_ok=True)
        git(["worktree", "add", "--detach", str(where), ref], self.path)
        return Worktree(where)

    def remove_worktree(self, where: Path) -> None:
        git(["worktree", "remove", "--force", str(where)], self.path)
        self.prune_worktrees()

    def prune_worktrees(self) -> None:
        """Forget every worktree whose directory is gone (`git worktree prune`)."""
        git(["worktree", "prune"], self.path)


class Worktree:
    """merge's scratch worktree of one PR branch (spec §3.F step 3)."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def merge(self, ref: str) -> list[str]:
        """Start merging *ref* without committing; the conflicted paths ([] if none).

        `rerere` is off for this merge whatever the operator's config says: a
        replayed resolution would make a non-version conflict look clean, and
        only merge decides what may be resolved (review r3-f12).

        Directory-rename detection is off too (gh#800): fr's artifact
        directories are never renamed as a whole, but a close-out that moves
        the LAST file out of `runs/` or `journals/plans/` looks like one to
        git, which then moves the PR's new file after it and reports a
        conflict on a path that exists on neither side.
        """
        argv = [
            "-c",
            "rerere.enabled=false",
            "-c",
            "merge.directoryRenames=false",
            "merge",
            "--no-ff",
            "--no-commit",
            ref,
        ]
        clean = git_ok(argv, self.path)
        conflicted = git(["diff", "--name-only", "--diff-filter=U"], self.path).split()
        if not clean and not conflicted:
            raise GitError(f"`git merge {ref}` failed in {self.path} without a conflict")
        return conflicted

    def merge_base(self, ref: str) -> str:
        """The merge base of HEAD (the PR side) and *ref*."""
        return git(["merge-base", "HEAD", ref], self.path).strip()

    def show(self, ref: str, file: str) -> str | None:
        """*file*'s UTF-8 text at *ref*, or None when it does not exist there (`show_text`)."""
        return show_text(self.path, ref, file)

    def abort_merge(self) -> None:
        git(["merge", "--abort"], self.path)

    def read(self, file: str) -> str | None:
        target = self.path / file
        # newline="": a CRLF file keeps its line endings through a hunk resolution.
        return target.read_text(encoding="utf-8", newline="") if target.is_file() else None

    def stage(self, version_files: Sequence[str]) -> None:
        """Stage tracked changes plus untracked files matching the declared
        *version_files* globs, never anything else (review r3-f7)."""
        git(["add", "--update"], self.path)
        untracked = git(["ls-files", "-z", "--others", "--exclude-standard"], self.path)
        declared = [
            p
            for p in untracked.split("\0")
            if p and any(fnmatch.fnmatch(p, g) for g in version_files)
        ]
        if declared:
            git(["add", "--", *declared], self.path)

    # ------------------------------------ the wave merge queue's combinations

    def take_ours(self, paths: list[str]) -> None:
        """Resolve *paths* to the side being built on (HEAD), so no file keeps conflict
        markers: the combination's, when a queue entry is merged into it."""
        git(["checkout", "--ours", "--", *paths], self.path)
        git(["add", "--", *paths], self.path)

    def write_resolved(self, path: str, text: str) -> None:
        """Write *path*'s resolved *text* (no conflict markers left) and stage it."""
        (self.path / path).write_text(text, encoding="utf-8", newline="")
        git(["add", "--", path], self.path)

    def export_tracked(self, dest: Path) -> list[str]:
        """Copy this worktree's tracked files into *dest*, a fresh directory with no `.git`
        and no link to any git dir (spec 2026-11-24-ci-economy R11, the mirrors' copy):
        regular files with their mode, symlinks recreated as symlinks and never followed.
        The tracked paths, in `git ls-files` order."""
        paths = [p for p in git(["ls-files", "-z"], self.path).split("\0") if p]
        for rel in paths:
            src, dst = self.path / rel, dest / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_symlink():
                os.symlink(os.readlink(src), dst)
            elif stat.S_ISREG(src.lstat().st_mode):
                shutil.copyfile(src, dst, follow_symlinks=False)
                os.chmod(dst, src.lstat().st_mode & 0o777)
        return paths

    def _safe_parent(self, rel: str) -> Path:
        """*rel*'s directory in this worktree, every component lstat-checked not to be a
        symlink (and made when missing); a symlinked component raises `GitError`."""
        here = self.path
        for part in Path(rel).parts[:-1]:
            here = here / part
            if here.is_symlink():
                raise GitError(f"{rel}: {here.relative_to(self.path)} is a symlink")
            if not here.exists():
                here.mkdir()
            elif not here.is_dir():
                raise GitError(f"{rel}: {here.relative_to(self.path)} is not a directory")
        return here

    def take_generated(self, export: Path, paths: Sequence[str]) -> None:
        """Copy each of *paths* back from *export* (a regular file there) or delete it (gone
        there), never through a symlink: each parent component is lstat-checked and the file
        is opened with `O_NOFOLLOW`. A path the copy may not take raises `GitError`."""
        for rel in paths:
            parent = self._safe_parent(rel)
            dst, src = parent / Path(rel).name, export / rel
            if not os.path.lexists(src):
                if dst.is_symlink() or dst.is_file():
                    dst.unlink()
                continue
            if src.is_symlink() or not stat.S_ISREG(src.lstat().st_mode):
                raise GitError(f"{rel} is not a regular file after the mirrors ran")
            mode = src.lstat().st_mode & 0o777
            flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
            try:
                fd = os.open(dst, flags, mode)
            except OSError as exc:
                raise GitError(f"{rel}: cannot write it in the worktree: {exc}") from exc
            with os.fdopen(fd, "wb") as handle:
                handle.write(src.read_bytes())
            os.chmod(dst, mode)

    def run_mirror(self, argv: Sequence[str], export: Path, timeout: float) -> None:
        """`run_mirror` in *export*, the git-less copy this worktree's `export_tracked` made."""
        run_mirror(argv, export, timeout)

    def run_contained(self, command: str, export: Path, timeout: float, **fields: str) -> None:
        """`run_contained` in *export*, the git-less copy this worktree's `export_tracked` made."""
        run_contained(command, export, timeout, **fields)

    def snapshot_export(
        self, export: Path, tracked: Sequence[str], *, own_git: bool = False
    ) -> dict[str, str]:
        """`snapshot_export` of *export*, judged by this worktree's ignore rules."""
        return snapshot_export(export, tracked, self.ignored, own_git=own_git)

    def unmerged_stages(self) -> dict[str, dict[int, str]]:
        """Each conflicted path's index stages, stage number to mode (`git ls-files -u`)."""
        out: dict[str, dict[int, str]] = {}
        for entry in git(["ls-files", "-u", "-z"], self.path).split("\0"):
            if not entry:
                continue
            meta, _, path = entry.partition("\t")
            mode, _sha, stage = meta.split()
            out.setdefault(path, {})[int(stage)] = mode
        return out

    def stage_paths(self, paths: Sequence[str]) -> None:
        """Stage exactly *paths* (a change, an addition or a removal each)."""
        if paths:
            git(["add", "--all", "--", *paths], self.path)

    def stage_all(self) -> None:
        """Stage every change and every new file git does not ignore (what a mirror wrote)."""
        git(["add", "--all"], self.path)

    def write_tree(self) -> str:
        """The tree the index holds now."""
        return git(["write-tree"], self.path).strip()

    def commit_tree(
        self,
        tree: str,
        parents: Sequence[str],
        message: str,
        *,
        date: str | None = None,
        github_actions_bot: bool = False,
    ) -> str:
        """Write without touching HEAD. Only a release program can request the fixed
        bot identity; neither names nor addresses come from the sandbox."""
        argv = ["commit-tree", tree, "-m", message]
        for parent in parents:
            argv += ["-p", parent]
        env = {"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date} if date else {}
        if github_actions_bot:
            for role in ("AUTHOR", "COMMITTER"):
                env[f"GIT_{role}_NAME"] = "github-actions[bot]"
                env[f"GIT_{role}_EMAIL"] = "41898282+github-actions[bot]@users.noreply.github.com"
        out: str = _run(["git", *argv], self.path, env=env, timeout=GIT_TIMEOUT_SECONDS)
        return out.strip()

    def commit_date(self, sha: str) -> int:
        """*sha*'s committer time, in seconds since the epoch."""
        return int(git(["log", "-1", "--format=%ct", sha], self.path).strip())

    def cherry_pick(self, sha: str) -> list[str]:
        """Replay *sha* onto HEAD, committing it; the conflicted paths ([] if none), with
        the pick left in progress for `continue_pick` or `abort_pick`. rerere is off, as
        for `merge`."""
        argv = ["-c", "rerere.enabled=false", "-c", "merge.directoryRenames=false",
                "cherry-pick", "--allow-empty", "--keep-redundant-commits", sha]  # fmt: skip
        clean = git_ok(argv, self.path)
        conflicted = git(["diff", "--name-only", "--diff-filter=U"], self.path).split()
        if not clean and not conflicted:
            raise GitError(f"`git cherry-pick {sha}` failed in {self.path} without a conflict")
        return conflicted

    def continue_pick(self) -> None:
        git(["-c", "core.editor=true", "cherry-pick", "--continue"], self.path)

    def abort_pick(self) -> None:
        git_ok(["cherry-pick", "--abort"], self.path)

    def mark_replay(self, message: str, avoid: set[str]) -> str:
        """Keep the cherry-pick's author, tree and signing policy. R13 requires a fresh tip."""
        argv = ["git", "commit", "--amend", "--quiet", "--no-verify", "--allow-empty",
                "--cleanup=verbatim", "-m", message]  # fmt: skip
        when = self.commit_date(self.head())
        while True:
            _run(argv, self.path, env={"GIT_COMMITTER_DATE": f"@{when} +0000"},
                 timeout=GIT_TIMEOUT_SECONDS)  # fmt: skip
            tip = self.head()
            if tip not in avoid:
                return tip
            when += 1

    def amend(self, version_files: Sequence[str]) -> str:
        """Fold the staged and tracked changes (and *version_files*) into HEAD, keeping its
        message; the new HEAD."""
        self.stage(version_files)
        git(["commit", "--no-verify", "--quiet", "--amend", "--no-edit", "--allow-empty"],
            self.path)  # fmt: skip
        return self.head()

    def commit_paths(self, paths: list[str], message: str) -> str | None:
        """Stage exactly *paths* (directories included, untracked files under them too)
        and commit only them; the new head, or None when nothing under them changed.

        The driver's state export (pages-goal §I): unlike `commit_all`, untracked files
        are what it commits, and nothing outside *paths* rides along. Never `--force`:
        a repo's `.gitignore` says what must never be committed (p4-r9); `ignored`
        names what it kept out."""
        if not paths:
            raise GitError("commit_paths needs at least one path")
        git(["add", "--all", "--", *paths], self.path)
        if git_ok(["diff", "--cached", "--quiet", "--", *paths], self.path):
            return None
        git(["commit", "--no-verify", "-m", message, "--", *paths], self.path)
        return git(["rev-parse", "HEAD"], self.path).strip()

    def ignored(self, paths: list[str]) -> tuple[str, ...]:
        """The *paths* this repo's ignore rules exclude (`git check-ignore`), sorted;
        a tracked path is never ignored."""
        out: set[str] = set()
        for i in range(0, len(paths), 200):  # bounded argv
            chunk = paths[i : i + 200]
            raw = git_bytes(
                ["-c", "core.quotePath=false", "check-ignore", "--", *chunk], self.path, ok=(0, 1)
            )
            out.update(line for line in os.fsdecode(raw).splitlines() if line)
        return tuple(sorted(out))

    # ------------------------------------ a scratch worktree's own commits

    def head(self) -> str:
        return git(["rev-parse", "HEAD"], self.path).strip()

    def reset_hard(self, sha: str) -> None:
        """Back to *sha*, every change and untracked file since gone."""
        git(["reset", "--hard", "--quiet", sha], self.path)
        git(["clean", "-fdq"], self.path)

    def rebase_onto(self, new_base: str, upstream: str) -> None:
        """Replay onto *new_base* only the commits that neither *upstream* nor *new_base*
        holds: the DevOps stage's ops branch, cut from the PR head *upstream*, keeps only its
        own evidence commits (spec 2026-10-22-fr-ops R15). A conflict aborts the rebase and
        raises, leaving the branch where it was.

        Neither history bounds them alone. After a squash merge *new_base* does not hold the
        PR's commits (review d-r2), and *upstream* does not hold *new_base*'s own, which the
        branch has after a hand merge or an earlier run of this rebase (gh#1978): replayed,
        one that *new_base* has since reverted would come back (gh#2012). `git rebase` takes
        one bound, so it gets a commit whose parents are both. Two of git's own rules are
        off: it would skip, silently, evidence whose patch *new_base* once had (d-r1), and
        under `rebase.rebaseMerges` replay what a hand merge brought in (d-r2). A linear
        replay drops merge commits, so one that holds content of its own is refused first."""

        def commit(rev: str) -> str:
            spec = f"{rev}^{{commit}}"
            return git(["rev-parse", "--verify", "--end-of-options", spec], self.path).strip()

        base, cut = commit(new_base), commit(upstream)
        bound = self.replay_bound(base, [cut])
        self._refuse_hand_merges(bound, base)
        argv = ["rebase", "--reapply-cherry-picks", "--no-rebase-merges", f"--onto={base}",
                "--end-of-options", bound]  # fmt: skip
        if git_ok(argv, self.path):
            return
        git_ok(["rebase", "--abort"], self.path)
        raise GitError(f"`git rebase --onto {new_base} {upstream}` failed in {self.path}")

    def replay_bound(self, new_base: str, upstreams: Sequence[str]) -> str:
        """A commit whose history is that of *new_base* and of every one of *upstreams*, with
        *new_base*'s files: the one bound `git rebase` takes for a replay onto *new_base* of
        what none of them holds."""
        parents = [a for sha in (*upstreams, new_base) for a in ("-p", sha)]
        return git(
            ["-c", "user.name=fr", "-c", "user.email=fr@example.invalid", "commit-tree",
             *parents, "-m", "fr: the bound of a replay", f"{new_base}^{{tree}}"],
            self.path,
        ).strip()  # fmt: skip

    def _refuse_hand_merges(self, bound: str, base: str) -> None:
        """Refuse a merge commit in `bound..HEAD` whose files differ from what git merges by
        itself (gh#2225): that change is in no other commit, so the replay would lose it and
        report success.

        The way out it prints replays nothing, so it holds for any shape of history: merge
        *bound* (the default branch's files, and a history that holds the PR's commits, so what
        the default branch has since reverted stays reverted), then make the difference one
        commit on *base*. Git itself refuses that merge over an uncommitted change."""
        listed = git(["rev-list", "--merges", "--parents", f"{bound}..HEAD"], self.path)
        for line in listed.splitlines():
            merge, *parents = line.split()
            if len(parents) > 2:  # noqa: PLR2004 — git compares no octopus with its own merge
                what = f"has {len(parents)} parents, so git cannot tell what it changes itself"
            else:
                out = git_bytes(
                    ["show", "--no-show-signature", "--format=", "--remerge-diff",
                     "--no-renames", "--name-only", "-z", merge],
                    self.path,
                )  # fmt: skip
                own = sorted({p.decode("utf-8", "surrogateescape") for p in out.split(b"\0") if p})
                if not own:
                    continue
                what = f"changes {', '.join(map(repr, own[:5]))}"
                if len(own) > 5:  # noqa: PLR2004 — the first few name the merge's change
                    what += f" and {len(own) - 5} more"
                what += " beyond what the merge itself brings in"
            at = f"git -C {shlex.quote(str(self.path))}"
            raise HandMergeError(
                f"merge commit {merge[:12]} {what}, and the replay drops merge commits, so its "
                "own changes would be lost. Make the branch's evidence one ordinary commit "
                "(commit any other change first; resolve and commit a conflict in the merge "
                "before you go on), then re-run:\n"
                # chained: over a merge git refused, the reset and commit would undo main
                f"  {at} merge --no-ff --no-edit {bound} \\\n"
                f"  && {at} reset --soft {base} \\\n"
                f'  && {at} commit -m "chore(ops): the evidence of this branch"'
            )

    def push(self, branch: str, *, force: bool = False) -> None:
        """Push HEAD to *branch*; *force* overwrites it, for a branch fr owns (the
        driver's export branch, which a pass that died may have left behind)."""
        argv = ["push", *(["--force"] if force else []), "origin", f"HEAD:refs/heads/{branch}"]
        git(argv, self.path)


def run_this_fr(args: list[str], cwd: Path, *, terminal: bool = False) -> tuple[int, str]:
    """THIS `fr` (`python -m fr` of the running interpreter) in *cwd*: `(exit, stdout)`,
    its stderr passed through to the operator. *terminal*: every stream stays the
    operator's and nothing is captured (`(exit, "")`), for a command that asks there.
    The DevOps stage's host commands (spec 2026-10-22-fr-ops R15)."""
    code, out = _run(
        fr_argv(*args),
        cwd,
        coded=True,
        passthrough="all" if terminal else "stderr",
        env=safe_fr_env(),
        exact_env=True,
    )
    return code, "" if terminal else out


def run_alert_command(argv: list[str], cwd: Path, timeout: float) -> str | None:
    """Run the scope's `alert` argument list as `run_publish` does (spec
    2026-12-batch-operator-wait-alerts R15). None when it exited 0, else its cause naming the
    program and its exit code, or that it timed out or could not start and the system's reason:
    never an argument, which may hold a secret, nor the command's output, which is not read,
    since the cause reaches `drive.log` and the Batches page. Never raises."""
    name = Path(argv[0]).name
    try:
        code, _ = _run(argv, cwd, timeout=timeout, coded=True, passthrough="discard")
    except GitError as exc:
        if exc.output and exc.output.startswith("timed out"):
            return f"{name} timed out after {timeout:g}s"
        why = exc.__cause__.strerror if isinstance(exc.__cause__, OSError) else None
        return f"{name} could not be started" + (f" ({why})" if why else "")
    return None if code == 0 else f"{name} exited {code}"


def run_publish(argv: list[str], cwd: Path, timeout: float) -> str | None:
    """Run the scope's `publish` argument list as is, with no shell (triage-claims R14), in
    *cwd* (the scope's state directory), inheriting the caller's full environment. None
    when it exited 0, else the cause on one line (`_run`'s words). Never raises."""
    try:
        _run(argv, cwd, timeout=timeout)
    except GitError as exc:
        return " ".join(str(exc).split())
    return None
