"""The ONE way the `fr` package pushes a product branch (review pr1431-r1).

A product branch is any branch of the product repo other than `fr` (quiet's artifact
branch): a run's feature branch, and the side branches `fr placement move` opens for a
PR. Every such push goes through `push_product_branch`, so the placement's guards hold
on all of them, not on `fr push` alone:

- **stealth** (R24 "what reaches the target": only the code commits): every commit the
  push adds (`commits_the_push_adds`, side branches of a merge included) is scanned for a
  path only fr writes and for a message naming fr; either refuses, before anything is
  pushed.
- **quiet** (R23): the checked-out feature branch must carry no fr artifact (the
  placement-drift reading); then the branch and `fr` go in one atomic push, with the
  pushed head recorded on `fr`. A move's side branch (pushed by `rev`) is built by fr
  itself from a verified copy and is pushed plainly.
- **repo**: a plain push.

Never forced. `tests/unit/test_tripwire_product_push.py` fails when any other module
runs `git push` against a product branch.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fr.git_policy.push import (
    CarryPush,
    PushRefusedError,
    _git,
    atomic_push,
    commits_the_push_adds,
    run_git,
)


def refuse_stealth_content(root: Path, remote: str, branch: str, rev: str = "HEAD") -> None:
    """Under stealth, refuse when a commit the push of *rev* to *branch* adds carries a
    path only fr writes, or a message naming fr (R24). No-op under any other placement."""
    from fr.artifacts.paths import STEALTH, outside_repo
    from fr.placement.stealth import fr_naming, fr_paths_in

    if outside_repo(root) != STEALTH:
        return
    commits = commits_the_push_adds(root, remote, branch, rev)
    found = fr_paths_in(root, commits)
    if found:
        raise PushRefusedError(
            f"under placement stealth no fr file reaches the target (R24), and the commits to "
            f"push carry {', '.join(found[:5])}{' ...' if len(found) > 5 else ''}. Remove "
            "them from those commits (fr keeps its state in the tracking repo) and push again"
        )
    named: list[str] = []
    for sha in commits:
        done = run_git(root, ["show", "-s", "--format=%B", sha])
        if done.returncode != 0:  # fail closed: a message fr cannot read is not pushed
            raise PushRefusedError(f"cannot read the message of commit {sha[:12]}")
        lines = fr_naming(done.stdout)
        if lines:
            named.append(f"{sha[:12]} ({lines[0]})")
    if named:
        raise PushRefusedError(
            "under placement stealth only the code commits reach the target (R24), and "
            f"{len(named)} commit message(s) to push name fr: {'; '.join(named[:5])}. Reword "
            "them and push again"
        )


def _refuse_quiet_drift(root: Path) -> None:
    """R23: under quiet the checked-out feature branch carries no fr artifact."""
    from fr.placement.drift import branch_drift, refusal

    found = branch_drift(root)
    if found is not None and found.files:
        raise PushRefusedError(refusal(found))


def push_product_branch(
    root: Path,
    remote: str,
    branch: str,
    *,
    code: bool = True,
    rev: str | None = None,
    carry: CarryPush | None = None,
) -> list[str]:
    """Push the product branch *branch* to *remote*; the refs pushed, in order.

    With no *rev*, *branch* is the branch checked out at *root*: under quiet it goes with
    `fr` in one atomic push (only `fr` when *code* is False). With *rev* (a branch fr
    built without checking it out), `<rev>:refs/heads/<branch>` is pushed plainly and
    its remote-tracking ref fetched."""
    from fr.artifacts.paths import QUIET, outside_repo

    root = Path(root)
    refuse_stealth_content(root, remote, branch, rev or "HEAD")
    placement = outside_repo(root)
    if carry is not None and (placement != QUIET or not code or rev is not None):
        raise PushRefusedError("a quiet migration requires the checked-out product branch")
    if rev is not None:
        _git(root, "push", "--quiet", remote, f"{rev}:refs/heads/{branch}")
        _git(root, "fetch", "--quiet", "--no-tags", remote,
             f"+refs/heads/{branch}:refs/remotes/{remote}/{branch}")  # fmt: skip
        return [branch]
    if placement != QUIET:
        from fr.git_policy.boundaries import SENDING, protect

        sending = SENDING.get()
        tip = sending.product if sending else _git(root, "rev-parse", "HEAD").strip()
        protect(root, f"refs/remotes/{remote}/{branch}", tip, code=True)
        _git(root, "push", "-u", remote, f"{tip}:refs/heads/{branch}" if sending else branch)
        return [branch]
    from fr.artifacts.paths import space_for

    if code:
        _refuse_quiet_drift(root)
    space = space_for(root)
    record = (
        (lambda: _record_pushed_head(root, space))
        if code and not (carry and carry.paired)
        else None
    )
    if carry is not None:
        if _git(root, "rev-parse", "HEAD").strip() != carry.product:
            raise PushRefusedError("the product branch moved before recording the head")
        return atomic_push(root, space.root, remote, branch, code=code, record=record, carry=carry)
    return atomic_push(root, space.root, remote, branch, code=code, record=record)


def _record_pushed_head(repo_root: Path, space: Any) -> str | None:
    """Quiet (review p5-r3): append the head about to be pushed to the feature's `heads`
    and commit it on `fr`, so the ONE atomic push carries the code and the record of it.
    A feature's merged status then outlives its branch's refs. Only a claimed feature
    (one that names its branch) records; nothing is created for a branch with no fr work.

    Run by `atomic_push` under the fr worktree's lock, so it commits in the fr worktree
    directly (the product-root seam would take that lock again). The commit's subject,
    which `atomic_push` takes back off `fr` when the push fails (gh#1433), or None."""
    from fr.artifacts.commit import commit_paths
    from fr.artifacts.layout import layout_of
    from fr.placement.ledger import known_merged

    if space.feature is None:
        return None
    book = layout_of(space).bookkeeping(space.feature)
    if not book.claimed:
        return None
    done = run_git(repo_root, ["rev-parse", "--verify", "--quiet", "HEAD^{commit}"])
    head = done.stdout.strip() if done.returncode == 0 else ""
    if not head:
        raise PushRefusedError("cannot read the product head to record it")
    parent = _git(space.root, "rev-parse", "HEAD").strip()
    before = book.snapshot()
    rels = [str(p.relative_to(space.root)) for p in before]
    dirty = _git(space.root, "--literal-pathspecs", "status", "--porcelain", "--", *rels)
    if dirty:
        raise PushRefusedError(f"cannot record the pushed head over local changes: {dirty.strip()}")
    path = book.add_head(head, merged=known_merged(repo_root, space.feature))
    if path is None:
        return None
    subject = f"chore(fr): record pushed head {head[:12]}"
    written = path.read_bytes()
    try:
        outcome = commit_paths(space.root, [path], subject)
        if not (outcome.committed or outcome.unchanged):
            raise PushRefusedError(f"cannot record the pushed head in {path}: {outcome.reason}")
    except BaseException as exc:
        # Only undo the bytes we wrote and their matching index entry. Never restore
        # the whole snapshot: another writer may have changed the other ledger file.
        rel = str(path.relative_to(space.root))
        if (
            path.is_symlink()
            or not path.is_file()
            or path.read_bytes() != written
            or _git(space.root, "rev-parse", "HEAD").strip() != parent
        ):
            raise PushRefusedError(f"{exc}; {path} or fr HEAD changed; left in place") from exc
        literal = "--literal-pathspecs"
        staged = _git(space.root, literal, "diff", "--cached", "--name-only", parent, "--", rel)
        if staged:
            if run_git(space.root, [literal, "diff", "--quiet", "--", rel]).returncode:
                raise PushRefusedError(f"{exc}; index changed at {path}; left in place") from exc
        if staged or before[path] is not None:
            # Restore the index and file together. With optional Git writes off,
            # status cannot refresh a stale stat entry before the carry is undone.
            _git(
                space.root,
                literal,
                "restore",
                "--source",
                parent,
                "--staged",
                "--worktree",
                "--",
                rel,
            )
        else:
            book.restore({path: None})
        raise
    return subject if outcome.committed else None
