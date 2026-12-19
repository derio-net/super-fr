"""What a push of quiet's `fr` branch may carry (gh#2057).

Every session on a host shares one `fr` worktree, and a push of `fr` carries every commit there
that `origin/fr` lacks, whoever made it. fr's own committers guard what they commit
(`fr.artifacts.commit.commit_paths`: one feature's path, never what a merged feature froze), but a
commit made by hand in that worktree passes no guard, and the branch has no review: the push is
the only gate. So before it pushes, `vet` vouches for each commit above `origin/fr` (fetched):

- a commit fr made: its committer recorded its sha (`made`, a ref below `MADE`); a message, a
  trailer or a subject proves nothing, since an amend or a cherry-pick keeps them. A committer
  that runs `git commit` reads the head first (`fr_head`) and records the new head only when its
  one parent is that head (`made_since`): a hand commit landing just before or just after fr's
  own is never recorded as fr's, since hand commits take no lock;
- any other commit must not be a merge, must change the files of exactly one feature, which
  holds a valid `feature.yaml` at the pushed tip and claims no merged feature's branch, and must
  leave every merged feature as it merged: no change to a merge record, no deletion of anything a
  merged feature holds, and no change outside its `after-merge/`. What has merged is read from
  git objects alone, the merge records at `origin/fr` and at the local tip, never from the shared
  worktree's files, which any session may have changed.

Anything else refuses the push before a byte leaves, naming each commit and `fr push --set-aside
<sha>` (`set_aside`), which parks it below `QUARANTINE` and rebuilds the branch without it. The
push sends the sha that was vetted, never the branch by name (`fr.git_policy.push`), and without
force: the remote takes it only as a fast-forward of what it holds. That is what a lease on the
fetched `origin/fr` would add, except when the remote's `fr` was force-moved backwards or deleted
since the fetch, where an unforced push of a descendant still lands and a lease would refuse;
fr refuses every force flag, a lease included. Nothing here
rebases, resets or drops a commit on its own: `rebuild` and `move` only run for a replay onto a
moved `origin/fr` of commits that were vetted first, or for a set-aside the operator asked for.

The protection holds once every fr on the host has it: an older fr pushes the branch unvetted.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from fr.git_policy.push import QUIET_BRANCH, PushRefusedError, run_git

if TYPE_CHECKING:
    from fr.artifacts.clean_index import Index
    from fr.artifacts.layout import Tree

MADE: Final = "refs/fr/made/"
"""One ref per commit fr made on `fr` and has not published yet, named by and pointing at it."""
QUARANTINE: Final = "refs/fr/quarantine/"
"""A commit set aside (`set_aside`), named by and pointing at it."""
QUARANTINE_WAS: Final = "refs/fr/quarantine-was/"
"""The tip of `fr` before that commit was set aside, so nothing becomes unreachable."""


@dataclass(frozen=True)
class Unvouched:
    """A commit above `origin/fr` that fr will not publish, and why."""

    sha: str
    subject: str
    why: str


def made(root: Path, sha: str) -> None:
    """Record that fr made the commit *sha*: for a caller that holds the exact commit it made
    (one it built with `commit-tree`, or a replay of one). A record that cannot be written
    leaves the commit to be vetted as a hand commit."""
    run_git(root, ["update-ref", f"{MADE}{sha}", sha])


def fr_head(root: Path) -> str | None:
    """The commit at HEAD of *root* when HEAD is the `fr` branch; None elsewhere, or when the
    branch has no commit yet. A committer reads it just before `git commit` (`made_since`)."""
    head = run_git(root, ["rev-parse", "--symbolic-full-name", "HEAD"])
    if head.returncode != 0 or head.stdout.strip() != f"refs/heads/{QUIET_BRANCH}":
        return None
    return _sha(root, "HEAD")


def made_since(root: Path, before: str | None) -> None:
    """Record the commit at HEAD of *root* as fr's, once fr committed there: only when HEAD is
    the `fr` branch and that commit's one parent is *before*, the head `fr_head` read just
    before the commit (None: the branch had none, so the commit has no parent). Anything else
    records nothing: a hand commit that landed after fr's sits at HEAD, and one that landed
    before it is fr's commit's parent. fr's commit is then vetted as a hand commit, and no
    other commit is ever taken for fr's (t8 F1)."""
    if fr_head(root) is None:
        return
    found = run_git(root, ["rev-list", "--parents", "-n", "1", "HEAD"])
    if found.returncode != 0:
        return
    sha, *parents = found.stdout.split()
    if parents == ([before] if before else []):
        made(root, sha)


def fetch(root: Path, remote: str) -> None:
    """Bring `<remote>/fr` up to the remote's branch, so the push is vetted against what it is
    now. A remote with no `fr` yet is no failure: the push creates it."""
    tracking = f"+refs/heads/{QUIET_BRANCH}:{_tracking(remote)}"
    done = run_git(root, ["fetch", "--quiet", "--no-tags", remote, tracking])
    if done.returncode == 0:
        return
    listed = run_git(root, ["ls-remote", "--heads", remote, f"refs/heads/{QUIET_BRANCH}"])
    if listed.returncode == 0 and not listed.stdout.strip():
        return
    detail = (done.stderr or done.stdout).strip()
    raise PushRefusedError(
        f"cannot fetch {remote}/{QUIET_BRANCH} to see what the push would carry ({detail}); "
        "nothing was pushed"
    )


def vet(fr_root: Path, remote: str, tip: str | None = None) -> str | None:
    """The tip of local `fr` (or *tip*), once every commit between it and `<remote>/fr` is
    vouched for; `PushRefusedError` (nothing pushed, nothing moved) when one is not. None when
    there is no local `fr`. The caller fetched first (`fetch`) and pushes exactly this sha."""
    tip = tip or _sha(fr_root, f"refs/heads/{QUIET_BRANCH}")
    if tip is None:
        return None
    found = unvouched(fr_root, remote, tip)
    if found:
        raise PushRefusedError(refusal(fr_root, found))
    return tip


def unvouched(fr_root: Path, remote: str, tip: str) -> list[Unvouched]:
    """The commits between `<remote>/fr` and *tip*, oldest first, that fr cannot vouch for."""
    from fr.artifacts.layout import tree_of
    from fr.artifacts.paths import QUIET

    tracking = _tracking(remote)
    have = _sha(fr_root, tracking) is not None
    listed = _ok(fr_root, ["rev-list", "--reverse", "--parents", tip, "--not",
                           tracking if have else f"--remotes={remote}"]).splitlines()  # fmt: skip
    if not listed:
        return []
    mades = set(_ok(fr_root, ["for-each-ref", "--format=%(objectname)", MADE]).split())
    asked = [line.split() for line in listed if line.split()[0] not in mades]
    if not asked:
        return []
    seen = _seen(fr_root, [*([tracking] if have else []), tip], tip)
    tree = tree_of(QUIET)
    out: list[Unvouched] = []
    for sha, *parents in asked:
        why = (
            "a merge commit fr did not make" if len(parents) > 1 else _why(fr_root, tree, seen, sha)
        )
        if why is not None:
            out.append(Unvouched(sha, _subject(fr_root, sha), why))
    return out


@dataclass(frozen=True)
class _Seen:
    """What the vetting reads once per push, from git objects alone."""

    merged: frozenset[str]
    """The features that hold a merge record at `origin/fr` or at the tip."""
    claims: dict[tuple[str | None, str | None], str]
    """The (branch, fork) each of them claims, and which feature claims it."""
    at_tip: Index
    """The features as the pushed tip holds them."""


def _seen(fr_root: Path, refs: Iterable[str], tip: str) -> _Seen:
    """Read the features at each of *refs* (the tip among them): one index per ref, cached per
    commit by `read_git`, never one per vetted commit."""
    from fr.artifacts.clean_index import read_git

    merged: set[str] = set()
    claims: dict[tuple[str | None, str | None], str] = {}
    indexes: dict[str, Index] = {}
    for ref in refs:
        try:
            index = indexes[ref] = read_git(fr_root, ref)
        except Exception as e:  # noqa: BLE001 — unknown is never "not merged"
            raise PushRefusedError(
                f"cannot read the merge records at {ref} ({e}); nothing was pushed"
            ) from e
        for fid, entry in index.entries.items():
            if entry.merged:
                merged.add(fid)
                if entry.claims[0] is not None:
                    claims.setdefault(entry.claims, fid)
    return _Seen(frozenset(merged), claims, indexes[tip])


def _why(fr_root: Path, tree: Tree, seen: _Seen, sha: str) -> str | None:
    """Why fr will not publish the commit *sha* it did not make, or None."""
    raw = _ok(fr_root, ["diff-tree", "--root", "--no-commit-id", "--name-status", "-r",
                        "--no-renames", "-z", sha]).split("\0")  # fmt: skip
    changes = list(zip(raw[0::2], raw[1::2], strict=False))
    merged = seen.merged
    features: set[str] = set()
    for status, name in changes:
        if not name:
            continue
        if not name.startswith(f"{tree.features}/") or not tree.holds(name):
            return f"it changes files of no feature ({name})"
        fid, rest = tree.split(name)
        features.add(fid)
        if name == tree.merge_records(tree.feature(fid)):
            return f"it changes the merge record of {fid}, which only fr writes"
        if fid in merged and status.startswith("D"):
            return f"it deletes part of {fid}, which has merged ({rest})"
        if fid in merged and not tree.recorded_after_merge(name):
            return f"it changes what {fid} merged ({rest}); only after-merge/ takes more"
    if len(features) > 1:
        return f"it changes files of {len(features)} features ({', '.join(sorted(features))})"
    for fid in features:
        entry = seen.at_tip.entries.get(fid)
        if entry is None or entry.file is None:
            return f"{fid} has no valid feature.yaml at the pushed tip (t8 F4)"
        owner = seen.claims.get(entry.claims)
        if owner is not None and owner != fid:
            return f"{fid} claims the branch of {owner}, which has merged"
    return None


def refusal(fr_root: Path, found: list[Unvouched]) -> str:
    """The refusal naming every commit fr will not publish, and what to do with each."""
    listed = "; ".join(f"{u.sha[:12]} {u.subject!r} ({u.why})" for u in found)
    commands = " then ".join(f"`fr push --set-aside {u.sha}`" for u in found)
    return (
        f"the `{QUIET_BRANCH}` worktree {fr_root} holds {len(found)} commit(s) above "
        f"origin/{QUIET_BRANCH} that fr did not make and will not publish: {listed}; nothing "
        "was pushed, and no commit of anyone else's was moved. Whoever made each commit "
        "publishes it the way fr writes (one feature's files; after a merge, only below that "
        "feature's after-merge/), or sets it aside, which keeps it below "
        f"{QUARANTINE}<sha> and rebuilds the local `{QUIET_BRANCH}` without it: {commands}"
    )


def prune(fr_root: Path, remote: str) -> None:
    """Drop the `MADE` records that are no longer needed: of commits `<remote>/fr` holds, and of
    commits no longer on local `fr` that no `QUARANTINE_WAS` tip reaches either. The caller holds
    the fr worktree's lock."""
    names: list[str] = []
    tracking = _tracking(remote)
    if _sha(fr_root, tracking) is not None:
        names += _ok(fr_root, ["for-each-ref", "--format=%(refname)", f"--merged={tracking}",
                               MADE]).split()  # fmt: skip
    if _sha(fr_root, f"refs/heads/{QUIET_BRANCH}") is not None:
        off = f"--no-merged=refs/heads/{QUIET_BRANCH}"
        gone = set(_ok(fr_root, ["for-each-ref", "--format=%(refname)", off, MADE]).split())
        # a set-aside's earlier tip may be brought back: what it reaches stays fr's (t8 F3)
        for was in _ok(fr_root, ["for-each-ref", "--format=%(refname)", QUARANTINE_WAS]).split():
            gone -= set(_ok(fr_root, ["for-each-ref", "--format=%(refname)", f"--merged={was}",
                                      MADE]).split())  # fmt: skip
        names += sorted(gone)
    if names:
        run_git(fr_root, ["update-ref", "--stdin"],
                stdin="".join(f"delete {n}\n" for n in sorted(set(names))))  # fmt: skip


def set_aside(fr_root: Path, remote: str, sha: str) -> str:
    """`fr push --set-aside <sha>`: park the commit *sha* (above `<remote>/fr` on local `fr`)
    below `QUARANTINE`, and rebuild local `fr` above `<remote>/fr` without it, the commits after
    it replayed in order (a commit fr made stays vouched for). The tip before is kept below
    `QUARANTINE_WAS`, so nothing is destroyed. Refused, with nothing changed, when a commit after
    it does not apply without it, or when the worktree has uncommitted changes in a path the
    rebuild would change. Under the fr worktree's lock. The new tip."""
    from fr.placement.quiet import fr_worktree_lock

    with fr_worktree_lock(fr_root):
        fetch(fr_root, remote)
        full = _sha(fr_root, sha)
        tip = _sha(fr_root, f"refs/heads/{QUIET_BRANCH}")
        if full is None or tip is None:
            raise PushRefusedError(f"fr push --set-aside: {sha!r} names no commit on local fr")
        tracking = _tracking(remote)
        have = _sha(fr_root, tracking) is not None
        above = _ok(fr_root, ["rev-list", "--reverse", tip, "--not",
                              tracking if have else f"--remotes={remote}"]).split()  # fmt: skip
        if full not in above:
            raise PushRefusedError(
                f"fr push --set-aside: {full[:12]} is not a commit of local `{QUIET_BRANCH}` "
                f"above {remote}/{QUIET_BRANCH}: nothing to set aside"
            )
        parents = _ok(fr_root, ["rev-list", "--parents", "-n", "1", full]).split()[1:]
        if len(parents) != 1:
            raise PushRefusedError(
                f"fr push --set-aside: {full[:12]} has {len(parents)} parents; set aside only "
                "a commit with one"
            )
        rest = above[above.index(full) + 1 :]
        new_tip, mapping = rebuild(fr_root, parents[0], rest)
        dirty = _dirty(fr_root, tip, new_tip)
        if dirty:
            raise PushRefusedError(
                f"fr push --set-aside: the fr worktree has uncommitted changes in "
                f"{', '.join(dirty)}, which setting {full[:12]} aside would change; nothing "
                "was changed: commit or drop them, then run it again"
            )
        writes, undo = _quarantine(fr_root, full, tip)
        _transaction(fr_root, writes, f"cannot set {full[:12]} aside")
        try:
            move(fr_root, tip, new_tip)
        except PushRefusedError:
            _transaction(fr_root, undo, f"cannot undo setting {full[:12]} aside")
            raise
        carry_made(fr_root, mapping)
        return new_tip


def _quarantine(fr_root: Path, full: str, tip: str) -> tuple[list[str], list[str]]:
    """The ref writes that park *full* and keep *tip*, and the writes that undo exactly them
    (t8 F2): what an earlier set-aside of the same commit wrote is never deleted or moved
    away from what it kept. Its `QUARANTINE_WAS` ref moves on to *tip* only when *tip* still
    reaches its old tip; otherwise *tip* is kept under the first free `<sha>-<n>`."""
    writes: list[str] = []
    undo: list[str] = []
    parked = f"{QUARANTINE}{full}"
    if _sha(fr_root, parked) is None:
        writes.append(f"create {parked} {full}")
        undo.append(f"delete {parked} {full}")
    base = f"{QUARANTINE_WAS}{full}"
    for n in range(1, 1000):
        name = base if n == 1 else f"{base}-{n}"
        old = _sha(fr_root, name)
        if old == tip:
            return writes, undo
        if old is None:
            writes.append(f"create {name} {tip}")
            undo.append(f"delete {name} {tip}")
            return writes, undo
        if n == 1 and run_git(fr_root, ["merge-base", "--is-ancestor", old, tip]).returncode == 0:
            writes.append(f"update {name} {tip} {old}")
            undo.append(f"update {name} {old} {tip}")
            return writes, undo
    raise PushRefusedError(f"fr push --set-aside: {full[:12]} was set aside too often")


def _transaction(fr_root: Path, lines: Sequence[str], what: str) -> None:
    """Apply ref writes all or none, each checked against the value it expects."""
    if not lines:
        return
    done = run_git(fr_root, ["update-ref", "--stdin"], stdin="".join(f"{ln}\n" for ln in lines))
    if done.returncode != 0:
        raise PushRefusedError(f"{what}: {(done.stderr or done.stdout).strip()}; nothing moved")


def rebuild(fr_root: Path, onto: str, commits: Sequence[str]) -> tuple[str, dict[str, str]]:
    """Replay *commits* (oldest first, one parent each) onto *onto* as git objects only: each
    keeps its message, author and committer; the branch, the index and the worktree are not
    touched. (The new tip, old sha -> new sha.) `PushRefusedError` naming the paths when one
    does not apply."""
    mapping: dict[str, str] = {}
    parent = onto
    for sha in commits:
        meta = _ok(fr_root, ["log", "-1", "--format=%P%x00%an%x00%ae%x00%ad%x00%cn%x00%ce%x00%cd",
                             "--date=raw", sha]).rstrip("\n").split("\0")  # fmt: skip
        own = meta[0].split()
        if len(own) != 1:
            raise PushRefusedError(f"cannot replay {sha[:12]}: it is a merge commit")
        done = run_git(fr_root, ["merge-tree", "--write-tree", "--name-only",
                                 f"--merge-base={own[0]}", parent, sha])  # fmt: skip
        if done.returncode != 0:
            lines = done.stdout.split("\n")
            end = lines.index("") if "" in lines else len(lines)
            names = [n for n in lines[1:end] if n]
            where = ", ".join(dict.fromkeys(names)) or (done.stderr or done.stdout).strip()
            raise PushRefusedError(
                f"cannot replay {sha[:12]} onto {parent[:12]}: another push changed the same "
                f"path ({where}). Each feature writes only its own path"
            )
        tree = done.stdout.split("\n")[0].strip()
        message = _ok(fr_root, ["log", "-1", "--format=%B", sha])
        env = dict(zip(("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_AUTHOR_DATE",
                        "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "GIT_COMMITTER_DATE"),
                       meta[1:], strict=True))  # fmt: skip
        made_now = run_git(fr_root, ["commit-tree", tree, "-p", parent, "-F", "-"], env=env,
                           stdin=message)  # fmt: skip
        if made_now.returncode != 0:
            raise PushRefusedError(f"cannot replay {sha[:12]}: {made_now.stderr.strip()}")
        parent = mapping[sha] = made_now.stdout.strip()
    return parent, mapping


def move(fr_root: Path, old: str, new: str, *, name: str = QUIET_BRANCH) -> None:
    """Move the checked-out branch from *old* to *new* (also for migration rollback): the
    ref only if it is still *old*, then the index and the files that differ between the two,
    keeping every other change; put back as it was when that fails."""
    if old == new:
        return
    branch = f"refs/heads/{name}"
    if _ok(fr_root, ["symbolic-ref", "-q", "HEAD"]).strip() != branch:
        raise PushRefusedError(f"{fr_root} no longer has {branch} checked out")
    dirty = _dirty(fr_root, old, new)
    if dirty:
        raise PushRefusedError(
            f"uncommitted changes in {', '.join(dirty)} would be overwritten by moving "
            f"`{name}`; nothing was moved"
        )
    done = run_git(fr_root, ["update-ref", branch, new, old])
    if done.returncode != 0:
        raise PushRefusedError(
            f"`{name}` moved while it was being rebuilt ({done.stderr.strip()}); "
            "nothing was moved: run it again"
        )
    read = run_git(fr_root, ["read-tree", "-m", "-u", old, new])
    if read.returncode != 0:
        run_git(fr_root, ["update-ref", branch, old, new])
        raise PushRefusedError(
            f"cannot bring the worktree's files to the rebuilt `{name}` "
            f"({read.stderr.strip()}); nothing was moved"
        )


def carry_made(fr_root: Path, mapping: dict[str, str]) -> None:
    """A commit fr made stays vouched for once it is replayed."""
    if not mapping:
        return
    mades = set(_ok(fr_root, ["for-each-ref", "--format=%(objectname)", MADE]).split())
    for old, new in mapping.items():
        if old in mades:
            made(fr_root, new)


def _dirty(fr_root: Path, old: str, new: str) -> list[str]:
    """The paths that differ between *old* and *new* and have uncommitted changes (staged,
    unstaged or untracked) in the fr worktree."""
    changed = _ok(fr_root, ["diff", "--no-renames", "--name-only", "-z", old, new])
    touched = [n for n in changed.split("\0") if n]
    if not touched:
        return []
    status = _ok(fr_root, ["--literal-pathspecs", "status", "--porcelain", "-z",
                           "--untracked-files=all", "--ignored", "--",
                           *touched]).split("\0")  # fmt: skip
    return sorted({entry[3:] for entry in status if len(entry) > 3})  # noqa: PLR2004


def _subject(fr_root: Path, sha: str) -> str:
    return _ok(fr_root, ["log", "-1", "--format=%s", sha]).strip()


def _tracking(remote: str) -> str:
    return f"refs/remotes/{remote}/{QUIET_BRANCH}"


def _sha(root: Path, ref: str) -> str | None:
    done = run_git(root, ["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"])
    return (done.stdout.strip() or None) if done.returncode == 0 else None


def _ok(cwd: Path, args: list[str]) -> str:
    done = run_git(cwd, args)
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip()
        raise PushRefusedError(f"cannot read what the push would carry: git {args[0]}: {detail}")
    return done.stdout
