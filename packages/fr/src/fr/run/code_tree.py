"""The code tree a suite log covers — spec 2026-09-29-fr-goal-light-path §D (R6).

A phase unit may record the full-suite log its holder ran; `deliver` may then
say `tests: reuse` instead of running the suite again, but only while HEAD's
CODE tree still equals the tree that log covered. "Code" is everything except
fr's own artifact trees (`FR_ARTIFACT_PREFIXES`), because `fr run resolve`
itself commits runs, records, journals and the matrix between the suite run
and `deliver` — counting those would make reuse impossible by construction.

Pure git plumbing, no fr state: every function takes the repo root and shells
out to `git` through `fr.git.git_answer` (C-locale, prompt-free, time-boxed).
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
from collections.abc import Iterable, Iterator
from pathlib import Path
from threading import Event, Timer
from typing import IO, Final

from fr.artifacts.paths import KIND_DIRS, OLD_ARTIFACT_ROOT
from fr.git import (
    _GIT_ENV,
    GIT_TIMEOUT_SECONDS,
    GitUnavailableError,
    git_answer,
    git_argv,
    git_env,
    remote_default_ref,
)

MAX_LISTING: Final = 256 * 1024 * 1024
"""The longest `git ls-tree` listing `code_tree` reads, in bytes: some two million files.
Anyone who can push a branch chooses how long its listing is (gh#2210)."""

FR_ARTIFACT_PREFIXES: tuple[str, ...] = (
    f"{KIND_DIRS['superpowers']}/",
    f"{KIND_DIRS['acceptance']}/",
    f"{OLD_ARTIFACT_ROOT}/",
)
"""The repo-relative prefixes that are fr's artifact trees, not code.

Runs, step records, journals, plans and specs live under `docs/fr/`;
the acceptance fragments under `docs/acceptance/features/`. The old root
(`OLD_ARTIFACT_ROOT`, spec 2026-12-09-quiet-cutover R47) stays fr's too: an
unmigrated repo, an old branch or the byte-identical root rename (R48) holds
artifacts there, and moving the canonical root must not turn them into code.
`resolve` writes them after a suite has run, so they are left out of the code
tree.

THE STATED LIMIT (spec §D): a change under these prefixes that breaks a test —
`test_validate_artifacts` over the repo's own artifacts, say — is not seen as a
tree change, so a reused log can vouch for it. The queue's full run on the
combination is what runs the whole suite before a landing, so such a break
cannot land red, though the PR's own checks can pass.
`scripts/ci_lane.py` mirrors these prefixes, `ISOLATION_MARKER` and
`code_tree`'s hash; `tests/unit/test_ci_lane_reused.py` keeps them equal.
"""


ISOLATION_MARKER = ".fr-isolation"
"""The workspace marker `fr isolation up` writes at the toplevel. It is
excluded through `info/exclude` in a real workspace, but it is fr's, never
code, so it is not counted even where that exclusion is missing."""


def is_code_path(path: str, prefixes: tuple[str, ...] = FR_ARTIFACT_PREFIXES) -> bool:
    """`path` (repo-relative, `/`-separated) is code — not an fr artifact."""
    return path != ISOLATION_MARKER and not path.startswith(prefixes)


def _artifact_prefixes(repo: Path) -> tuple[str, ...]:
    """The artifact prefixes to leave out of *repo*'s code tree: none under quiet, where
    fr's artifacts live on the `fr` branch, so every product path is code (R23)."""
    from fr.artifacts.paths import outside_repo

    return () if outside_repo(repo) is not None else FR_ARTIFACT_PREFIXES


def _out(repo: Path, *args: str) -> str:
    res = git_answer(repo, *args)
    if res.returncode != 0:
        raise GitUnavailableError(f"`git {' '.join(args)}` failed: {res.stderr.strip()}")
    return res.stdout


def _nul_split(raw: str) -> list[str]:
    return [p for p in raw.split("\0") if p]


def code_tree(repo: Path, rev: str = "HEAD") -> str:
    """sha256 over `git ls-tree -r <rev>`, fr's artifact trees removed.

    Committed content only: an uncommitted edit does not move it, which is why
    `deliver`'s reuse also demands `dirty_code_paths` be empty. The listing is hashed as
    it arrives, never held; one over `MAX_LISTING` is a `GitUnavailableError`."""
    prefixes = _artifact_prefixes(repo)
    found = hashlib.sha256()
    between = b""
    for entry in _tree_entries(repo, rev):
        # Read as text, newlines translated, as every tree recorded so far was hashed.
        text = entry.decode().replace("\r\n", "\n").replace("\r", "\n")
        if is_code_path(text.partition("\t")[2], prefixes):
            found.update(between + text.encode())
            between = b"\0"
    return found.hexdigest()


def _tree_entries(repo: Path, rev: str) -> Iterator[bytes]:
    """The entries of `git ls-tree -r -z --full-tree <rev>`, one at a time, time-boxed as
    `git_answer` is."""
    args = ("ls-tree", "-r", "-z", "--full-tree", rev)
    what = f"`git {' '.join(args)}`"
    try:
        with (
            tempfile.TemporaryFile() as said,
            subprocess.Popen(
                git_argv(repo, *args),
                cwd=repo,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=said,
                env=git_env(_GIT_ENV),
            ) as git,
        ):
            overran = Event()

            def stop() -> None:
                overran.set()
                git.kill()

            late = Timer(GIT_TIMEOUT_SECONDS, stop)
            late.start()
            try:
                assert git.stdout is not None
                yield from _split_stream(git.stdout, what)
                code = git.wait()
            finally:
                late.cancel()
                git.kill()  # a reader that stopped early leaves nothing running
            if overran.is_set():
                raise GitUnavailableError(f"{what} did not finish within {GIT_TIMEOUT_SECONDS:g}s")
            if code < 0:
                raise GitUnavailableError(f"{what} was ended by signal {-code}")
            if code:
                said.seek(0)
                why = said.read().decode("utf-8", "replace").strip()
                raise GitUnavailableError(f"{what} failed: {why}")
    except OSError as e:
        raise GitUnavailableError(f"could not run {what}: {e}") from e


def _split_stream(stream: IO[bytes], what: str) -> Iterator[bytes]:
    """The NUL-terminated entries of *stream*, refused once it is over `MAX_LISTING`."""
    size, rest = 0, bytearray()
    while chunk := stream.read(1 << 16):
        size += len(chunk)
        if size > MAX_LISTING:
            raise GitUnavailableError(
                f"{what} lists more than {MAX_LISTING} bytes, which fr does not read"
            )
        *whole, last = chunk.split(b"\0")
        for entry in whole:
            rest += entry
            if rest:
                yield bytes(rest)
            rest.clear()
        rest += last
    if rest:
        yield bytes(rest)


def dirty_code_paths(repo: Path) -> list[str]:
    """Uncommitted code paths — modified, staged, deleted or untracked (not
    ignored), sorted."""
    raw = _out(repo, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all")
    paths = {entry[3:] for entry in _nul_split(raw) if len(entry) > 3}
    prefixes = _artifact_prefixes(repo)
    return sorted(p for p in paths if is_code_path(p, prefixes))


def default_merge_base(repo: Path) -> str | None:
    """The merge-base of HEAD and the remote default branch, or `None` when no
    remote default branch resolves (a repo with no remote, two remotes and no
    `checkout.defaultRemote`, ...) or the two share no history."""
    found = remote_default_ref(repo)
    if not isinstance(found, str):
        return None
    res = git_answer(repo, "merge-base", "HEAD", found)
    if res.returncode != 0:
        return None
    return res.stdout.strip() or None


def changed_code_paths(repo: Path, since: str | None, end: str | None = None) -> list[str]:
    """Code paths that differ from commit `since` — committed on HEAD or still
    uncommitted — sorted. `since=None` (no merge-base could be found) counts
    every tracked code path: failing toward stricter, never toward "nothing
    changed".

    With an `end` commit, only the two commits are compared, and nothing uncommitted is
    added (the path set of a fix check, spec 2026-12-batch-review-convergence R4): without
    rename detection, so a rename names both paths, and with a deleted or mode-only path
    listed as any other change; only what the placement calls bookkeeping is left out."""
    if end is not None:
        assert since is not None, "an end commit is compared with a start commit"
        committed = _nul_split(
            _out(
                repo, "diff", "-z", "--no-renames", "--ignore-submodules=none", "--name-only",
                since, end,
            )
        )  # fmt: skip
        prefixes = _artifact_prefixes(repo)
        return sorted({p for p in committed if is_code_path(p, prefixes)})
    if since is None:
        committed = _nul_split(_out(repo, "ls-files", "-z"))
    else:
        committed = _nul_split(
            _out(repo, "diff", "-z", "--no-renames", "--name-only", since, "HEAD")
        )
    prefixes = _artifact_prefixes(repo)
    return sorted({p for p in committed if is_code_path(p, prefixes)} | set(dirty_code_paths(repo)))


def merges_between(repo: Path, since: str, end: str) -> list[str]:
    """The merge commits in `since..end`: each brings in code no single change of the
    branch made (a merge from the default branch, say)."""
    return _out(repo, "rev-list", "--merges", f"{since}..{end}").split()


def has_commit(repo: Path, rev: str) -> bool:
    """Whether `rev` names a commit this repository still holds."""
    return git_answer(repo, "cat-file", "-e", f"{rev}^{{commit}}").returncode == 0


def commits_after(repo: Path, since: str, end: str) -> list[str]:
    """The first-parent commits of `since..end`, newest first; none when `since` is no
    ancestor of `end` (its commit was amended or reset away)."""
    if git_answer(repo, "merge-base", "--is-ancestor", since, end).returncode != 0:
        return []
    return _out(repo, "rev-list", "--first-parent", f"{since}..{end}").split()


def _deleted_code_paths(repo: Path, since: str | None) -> list[str]:
    """Code paths deleted or renamed away, committed or not: present at `since` (HEAD
    when `None`) or at HEAD and absent from the working tree now, or deleted by a
    commit in `since..HEAD` — a file the branch added and later deleted is in neither
    the base nor HEAD, and only the branch's history names it."""
    found: set[str] = set()
    for rev in dict.fromkeys([since or "HEAD", "HEAD"]):
        raw = _out(repo, "diff", "-z", "--no-renames", "--name-only", "--diff-filter=D", rev)
        found.update(_nul_split(raw))
    if since is not None:
        raw = _out(
            repo,
            "log",
            "-z",
            "--no-renames",
            "--first-parent",
            "-m",  # a merge's own deletions, against the branch's side (d-r3)
            "--diff-filter=D",
            "--name-only",
            "--format=",
            f"{since}..HEAD",
        )
        found.update(_nul_split(raw))
    prefixes = _artifact_prefixes(repo)
    return sorted(p for p in found if is_code_path(p, prefixes) and not (repo / p).exists())


def _index_written(repo: Path) -> float | None:
    """When this checkout's index was last written, or None when nothing says so. Git
    writes it whenever it takes a tracked path out of the checkout (a commit, merge,
    fast-forward, reset, switch, stash, `git rm`), so a path the index lacks left the disk
    by then, or was untracked when it did."""
    res = git_answer(repo, "rev-parse", "--path-format=absolute", "--git-path", "index")
    if res.returncode != 0:
        return None
    try:
        st = os.stat(res.stdout.rstrip("\n"))
    except OSError:
        return None
    return max(st.st_mtime, st.st_ctime)


def _dirs_holding_ignored(repo: Path) -> set[Path]:
    """The directories that directly hold an ignored entry right now (a file, or a
    whole ignored directory). Such a directory's mtime is ambiguous: an ignored
    cache's create or unlink moves it as a code file's would."""
    root = repo.resolve()
    raw = _out(repo, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory")
    return {(root / rel.rstrip("/")).parent for rel in _nul_split(raw)}


def _dir_label(root: Path, directory: Path) -> str:
    rel = directory.relative_to(root).as_posix()
    return "./" if rel == "." else f"{rel}/"


def newest_code_mtime(
    repo: Path, base: str | None, *, ignore: Iterable[Path] = ()
) -> tuple[float, str] | None:
    """`(mtime, label)` of the newest thing a suite log must postdate, or
    `None` when the checkout tracks no code at all (review r2-2).

    Counted:

    - every TRACKED code path, by its `lstat` mtime — not only those that
      differ from `base`, so an edit restored to the base's bytes after the
      suite ran is still seen;
    - every directory that directly holds a tracked code path, by its mtime —
      a create, unlink or rename inside it moves the directory's mtime even
      where the file's own does not (a rename keeps it);
    - the nearest surviving ancestor directory of every code path deleted or
      renamed away (`_deleted_code_paths`), by its mtime, which is where that
      unlink shows once the file, and perhaps its directory, is gone.

    **A directory that holds an ignored entry** (`_dirs_holding_ignored`) is
    the one exception, and only when `base` is known. Its mtime also moves when
    an ignored cache writes or removes a file (a SQLite WAL beside its
    database), so it says nothing about code there. The events it would have
    shown are attributed to the entries instead: each tracked code file and
    each untracked, not-ignored file in it counts by the later of its mtime
    and ctime (a rename, a recreate and a backdating `utime` all move the
    ctime, which no process can set back), and a code path deleted from it is
    counted through its deletion, above: by the directory's mtime while the index still
    holds the path, else by the earlier of that and the index's last write
    (`_index_written`), since the directory may have moved for a cache ever since
    (gh#1980). A git command that writes the index after the log leaves the directory's
    mtime to decide: stricter, never looser. Every untracked, not-ignored code
    file then counts the same way, wherever it sits, since a new directory
    below an ambiguous one holds nothing tracked. Without a base the branch's
    deletions cannot all be named, so every such directory counts by its
    mtime: stricter, never looser.

    THE STATED LIMITS of that exception. A change that moves only a file's
    ctime (`chmod`, an extended attribute) reads as a change there. And a file
    that left an ambiguous directory after the log is MISSED, so the log still
    counts as fresh, when neither the branch's log nor `git diff <base or HEAD>`
    names it:

    - an untracked file (never part of the code being delivered; so one that
      `git rm --cached` had taken out of the index before the log);
    - a file only ever staged, then removed, unstaged first or not: no commit
      holds it;
    - a file the branch added in a commit that `git reset --hard HEAD~` or
      `git commit --amend` then dropped: only the reflog still names it, and
      reading that would count ignored churn beside every file a dropped
      commit ever held (gh#1980's false refusal);
    - a tracked file marked assume-unchanged, or taken out by a sparse
      checkout: git reports neither as deleted (gh#2229).

    `git ls-files` (tracked, then ignored and untracked), `git diff` and
    `git log` over the branch, then stats: O(tracked files). fr's artifact
    trees are not code (`is_code_path`); `ignore` names files that are not
    code the suite tested (the suite's own log, when it sits in the
    worktree). A directory is labelled `<dir>/`, the repo root `./`.
    """
    root = repo.resolve()
    skipped = {p.resolve() for p in ignore}
    candidates: dict[Path, tuple[str, bool]] = {}  # path -> (label, read the ctime too)
    prefixes = _artifact_prefixes(repo)
    ambiguous = _dirs_holding_ignored(repo) if base is not None else set()

    def _file(rel: str) -> None:
        path = root / rel
        parent = path.parent
        if path not in skipped:
            candidates[path] = (rel, parent in ambiguous)
        if parent not in ambiguous:
            candidates.setdefault(parent, (_dir_label(root, parent), False))

    listed = _nul_split(_out(repo, "ls-files", "-z"))
    indexed = set(listed)
    for rel in listed:
        if is_code_path(rel, prefixes):
            _file(rel)
    if ambiguous:
        # Every untracked, not-ignored file, not only those directly in an ambiguous
        # directory: a new package below one (`src/newpkg/mod.py` beside an ignored
        # `src/__pycache__`) holds nothing tracked, so no directory carries it (d-r1).
        raw = _out(repo, "ls-files", "-z", "--others", "--exclude-standard")
        for rel in _nul_split(raw):
            if is_code_path(rel, prefixes):
                path = root / rel
                if path not in skipped:
                    candidates[path] = (rel, True)
    left: set[Path] = set()  # what the index lost, out of a directory whose mtime says little
    for rel in _deleted_code_paths(repo, base):
        parent = (root / rel).parent
        while parent != root and not parent.is_dir():
            parent = parent.parent
        if parent in ambiguous and rel not in indexed:
            left.add(parent)
        else:
            candidates[parent] = (_dir_label(root, parent), False)
    newest: tuple[float, str] | None = None
    written = _index_written(repo) if left else None
    for parent in left:
        try:
            moved = os.lstat(parent).st_mtime
        except OSError:
            continue
        at = moved if written is None else min(moved, written)
        if newest is None or at > newest[0]:
            newest = (at, _dir_label(root, parent))
    for path, (label, with_ctime) in candidates.items():
        try:
            st = os.lstat(path)
        except OSError:
            continue  # deleted in the working tree: its directory carries it
        mtime = max(st.st_mtime, st.st_ctime) if with_ctime else st.st_mtime
        if newest is None or mtime > newest[0]:
            newest = (mtime, label)
    return newest


def code_paths_since_tree(repo: Path, tree: str, *, limit: int = 200) -> list[str] | None:
    """The code paths that differ between the newest commit (of HEAD's last
    `limit`) whose code tree is `tree` and the working tree — committed since
    or uncommitted — sorted. `None` when no such commit is found: the tree is
    only a hash, so the paths can be named only through a commit that has it.
    """
    revs = _out(repo, "rev-list", f"--max-count={limit}", "HEAD").split()
    for rev in revs:
        if code_tree(repo, rev) == tree:
            return changed_code_paths(repo, rev)
    return None
