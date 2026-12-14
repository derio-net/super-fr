"""The feature a checkout writes, under quiet and stealth (spec 2026-12-12-fr-branch-layout R2,
R4, R6, §A).

A branch's directory is the one whose `feature.yaml` names it. When none does, the first write
makes it: `begin` writes `feature.yaml` alone, commits it and pushes that commit at once, so
that the name is the branch's before anything is filed under it. A push that loses the race is
taken back, the branch is fetched and the name picked again. Offline the directory stays in
this clone, with a notice, and a later push that meets another branch's directory of that name
is refused (`fr.git_policy.push`).

`clean_space` is the `ArtifactSpace` of a checkout; one whose branch is not in the clean
layout carries why (`ArtifactSpace.refused`), and whoever asks it for a place is refused.

Pure of the CLI: no `typer`, no console.
"""

from __future__ import annotations

import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from fr.artifacts import paths
from fr.artifacts.bookkeeping import is_full_sha
from fr.artifacts.clean_layout import CleanLayout, clean_over
from fr.settings import SettingsError

TRIES: Final = 5
"""How often a name is picked again after other branches took it first."""


def _checkout(placement: str, root: Path) -> tuple[Path, str]:
    """(the checkout of the placement branch, the directory of it that *root* is)."""
    return (root, "") if placement == paths.QUIET else (root.parent, root.name)


def pushed_name(placement: str, checkout: Path) -> str:
    """The ref that *checkout* knows the placement's pushed branch by."""
    if placement == paths.QUIET:
        return paths.MEMORY_REF
    from fr.placement.quiet import head_branch

    return f"refs/remotes/origin/{head_branch(checkout) or ''}"


def layout_at_root(
    placement: str, root: Path, product: Path | None, feature: str | None = None
) -> CleanLayout:
    """The layout over the placement root *root*, *feature* being the one its caller writes;
    where the checkout was never made (quiet alone can be asked then), over the branch as it
    was fetched."""
    checkout, _ = _checkout(placement, root)
    fetched = product is not None and placement == paths.QUIET and not (checkout / ".git").exists()
    pushed = (Path(product), paths.MEMORY_REF) if fetched and product is not None else None
    if pushed is not None and not _there(*pushed):
        pushed = None
    return clean_over(root, placement, feature, product=product, pushed=pushed)


def _there(repo: Path, ref: str) -> bool:
    from fr.placement.unconverted import commit_of

    return bool(commit_of(repo, ref))


def refusal(placement: str, root: Path, product: Path, *, move: bool = True) -> str | None:
    """Why fr writes nothing below *root*: its branch is not in the clean layout. A clone that
    is only behind a converted branch is brought up to it first, unless *move* is off: a
    reader's, which changes no worktree."""
    from fr.placement.modes import unwritable

    checkout, base = _checkout(placement, root)
    tip = pushed_name(placement, checkout)
    if not (checkout / ".git").exists():
        return unwritable(product, base, (tip,)) if placement == paths.QUIET else None
    why = unwritable(checkout, base)
    if why is None:
        return unwritable(checkout, base, (tip,))
    if move and placement == paths.QUIET and unwritable(checkout, base, (tip,)) is None:
        from fr.placement.quiet import fast_forward

        fast_forward(product)
        why = unwritable(checkout, base)
    return why


def clean_space(
    placement: str,
    root: Path,
    product: Path,
    branch: str,
    marker: Mapping[str, Any] | None = None,
    *,
    create: bool = True,
) -> paths.ArtifactSpace:
    """The space of the checkout *product* of *branch*, whose placement root is *root*. One
    whose *marker* says which branch it acts for has that branch's feature (R13 of spec
    2026-12-01-gate-blockers-shared). *create*: as `paths.space_for`'s."""
    from fr.placement.quiet import acts_for_holds

    why = refusal(placement, root, product, move=create)
    if why is not None:
        return paths.ArtifactSpace(placement, root, None, refused=why)
    branch = acts_for_holds(product, marker, placement, root) or branch
    return paths.ArtifactSpace(placement, root, _own_id(placement, root, product, branch))


_OWN: dict[tuple[Path, str], tuple[str, object]] = {}
"""(a placement root, a branch) -> (its feature, the stamp of that one's bookkeeping): a
command asks for its space at every place it looks up, and there may be hundreds of features."""


def _own_id(placement: str, root: Path, product: Path, branch: str) -> str:
    """*branch*'s feature: the one that has not merged, else the newest, else the name that a
    first write would take."""
    key = (root, branch)
    known = _OWN.get(key)
    if known is not None and known[1] == _stamp(root, known[0]):
        return known[0]
    layout = layout_at_root(placement, root, product)
    found = layout.feature_of_branch(branch)
    if found is None:
        return layout.feature_for_branch(branch)
    if not layout.index.entries[found].merged:
        _OWN[key] = (found, _stamp(root, found))
    return found


def _stamp(root: Path, fid: str) -> object:
    return clean_over(root, paths.QUIET).bookkeeping(fid).stamp


def writer_layout(space: paths.ArtifactSpace, product: Path) -> CleanLayout:
    """The layout of a checkout that writes. Its feature's directory is made at the first place
    it names there, or when `start` asks."""
    from fr.isolation.marker import marker_at
    from fr.placement.quiet import branch_of

    layout = layout_at_root(space.placement, space.root, product, space.feature)
    branch = branch_of(product)
    acts = (marker_at(product) or {}).get("acts_for")
    if space.feature is not None and branch is not None and acts is None:
        layout.starter = lambda: begin(product, space.placement, space.root, branch)
    return layout


# --- the first write --------------------------------------------------------------------------


def begin(product: Path, placement: str, root: Path, branch: str, fork: str | None = None) -> str:
    """The id of *branch*'s feature, whose directory is there when this returns. Nothing is
    written when it has one that has not merged, or whose merge this checkout does not hold
    (then it is the merged feature's own, and not the branch used again). The default branch
    starts no feature: refused."""
    layout = clean_over(root, placement, product=product)
    found = layout.feature_of_branch(branch, fork=fork)
    if found is not None and (fork is not None or not _used_again(layout, found, product)):
        return found
    if fork is None and _is_default(product, branch):
        raise SettingsError(
            f"{branch!r} is the default branch, which is no feature's: nothing was written. "
            "Work on a branch of its own (`fr isolation up --branch <branch>`)"
        )
    _OWN.pop((root, branch), None)
    if placement == paths.STEALTH:
        return _begin_stealth(product, root, branch)
    return _begin_quiet(product, root, branch, fork)


def _used_again(layout: CleanLayout, fid: str, product: Path) -> bool:
    """Whether *fid* has merged and the checkout's HEAD holds that merge: the branch was made
    again since, for something new (§A)."""
    from fr.git import GitUnavailableError, git_answer
    from fr.placement.merged import read_records

    if not layout.index.entries[fid].merged:
        return False
    records, _ = read_records(layout.bookkeeping(fid).merge_records)
    try:
        return any(
            is_full_sha(r.merged)
            and git_answer(product, "merge-base", "--is-ancestor", r.merged, "HEAD").returncode == 0
            for r in records
        )
    except GitUnavailableError as e:
        raise SettingsError(f"whether {fid} has merged here cannot be told: {e}") from e


def writes_none(product: Path) -> bool:
    """Whether the checkout *product* is of no feature's branch: the default branch, or none."""
    from fr.placement.quiet import branch_of

    branch = branch_of(product)
    return branch is None or _is_default(product, branch)


def _is_default(product: Path, branch: str) -> bool:
    from fr.placement.merged import default_ref

    ref, _ = default_ref(product)
    return ref is not None and ref.removeprefix("refs/remotes/").partition("/")[2] == branch


def _claim(product: Path, placement: str, root: Path, branch: str, fork: str | None) -> tuple[
    str, list[Path]
]:  # fmt: skip
    """A free name for *branch*, taken by its `feature.yaml`; nothing is committed."""
    from fr.artifacts.commit import claim_base

    layout = clean_over(root, placement, product=product)
    fid = layout.new_feature(branch, fork=fork)
    book = layout.bookkeeping(fid)
    return fid, list(book.claim(branch, claim_base(product), fork=fork))


def subject(fid: str, branch: str) -> str:
    return f"chore(fr): start {fid} for {branch}"


def _begin_quiet(product: Path, root: Path, branch: str, fork: str | None) -> str:
    from fr.artifacts.commit import commit_paths
    from fr.git_policy.push import PushRefusedError, atomic_push
    from fr.placement.quiet import (
        QUIET_BRANCH,
        fast_forward,
        fr_worktree_lock,
        fr_worktree_problem,
    )

    made: list[str] = []

    def record() -> str | None:
        problem = fr_worktree_problem(root, dirty=False)
        if problem is not None:
            raise SettingsError(problem)
        fid, files = _claim(product, paths.QUIET, root, branch, fork)
        made[:] = [fid]
        message = subject(fid, branch)
        outcome = commit_paths(root, files, message)
        if not outcome.committed:
            _drop(files)
            raise SettingsError(f"cannot start {fid} for {branch!r}: {outcome.reason}")
        return message

    why = ""
    for _ in range(TRIES):
        try:
            atomic_push(product, root, "origin", QUIET_BRANCH, code=False, record=record)
            return made[0]
        except PushRefusedError as e:
            why = str(e)
            if not made:  # nothing was recorded: the worktree itself cannot take a commit
                raise SettingsError(why) from e
        with fr_worktree_lock(root):
            fast_forward(product)
        taken = clean_over(root, paths.QUIET, product=product, pushed=(root, paths.MEMORY_REF))
        if made[0] not in taken.index.entries:
            break  # it was no race for the name: the push cannot be made now
    with fr_worktree_lock(root):
        record()
    _notice(made[0], branch, why)
    return made[0]


def _drop(files: list[Path]) -> None:
    for path in files:
        path.unlink(missing_ok=True)
        if path.parent.is_dir() and not any(path.parent.iterdir()):
            path.parent.rmdir()


def _notice(fid: str, branch: str, why: str) -> None:
    first = next(iter(why.strip().splitlines()), "its push failed")
    print(
        f"fr: {fid} is {branch!r}'s feature in this clone alone, because it could not be pushed "
        f"({first}). The next `fr push` sends it; if another branch takes the name meanwhile, "
        "that push is refused",
        file=sys.stderr,
    )


def _begin_stealth(product: Path, root: Path, branch: str) -> str:
    """Under stealth nothing is recorded that the tracking repository did not take (R24 of
    spec 2026-11-04-repo-feature-settings), so there is no local directory to keep: a push
    that cannot be made refuses the command."""
    from fr.artifacts.commit import StealthPushError, commit_paths

    for left in reversed(range(TRIES)):
        fid, files = _claim(product, paths.STEALTH, root, branch, None)
        try:
            outcome = commit_paths(product, files, subject(fid, branch))
        except StealthPushError:
            again = clean_over(root, paths.STEALTH, product=product)
            if left and fid in again.index.entries:
                continue  # another branch took the name first
            raise
        if not (outcome.committed or outcome.unchanged):
            raise SettingsError(f"cannot start {fid} for {branch!r}: {outcome.reason}")
        return fid
    raise AssertionError("unreachable")  # pragma: no cover


__all__ = [
    "begin",
    "clean_space",
    "layout_at_root",
    "pushed_name",
    "refusal",
    "subject",
    "writer_layout",
    "writes_none",
]
