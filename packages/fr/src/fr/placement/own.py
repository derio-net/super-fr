"""The feature a checkout writes, under quiet and stealth (spec 2026-12-12-fr-branch-layout R2,
R4, R6, §A).

A branch's directory is the one whose `feature.yaml` names it. When none does, the first write
makes it: `begin` writes `feature.yaml` alone, commits it and pushes that commit at once, so
that the name is the branch's before anything is filed under it. A push that loses the race is
taken back, the branch is fetched and the name picked again. A name is free when neither this
checkout nor the branch as it was last fetched has it, for a local `fr` with commits that are not
pushed stays beside the fetched one. Offline the directory stays in this clone, with a notice,
and a later push that meets another branch's directory of that name is refused
(`fr.git_policy.push`).

`clean_space` is the `ArtifactSpace` of a checkout; one whose branch is not in the clean
layout carries why (`ArtifactSpace.refused`), and whoever asks it for a place is refused.

Pure of the CLI: no `typer`, no console.
"""

from __future__ import annotations

import sys
from collections.abc import Mapping
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Final

from fr.artifacts import paths
from fr.artifacts.bookkeeping import is_full_sha
from fr.artifacts.clean_index import stamp_of, stamp_of_all
from fr.artifacts.clean_layout import CleanLayout, clean_over, month_of_today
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
    if (moved := paths.moved_holding(checkout)) is not None:
        return moved.ref
    from fr.placement.quiet import head_branch

    return f"refs/remotes/origin/{head_branch(checkout) or ''}"


def pushed_ref(placement: str, root: Path) -> tuple[Path, str]:
    """(the checkout *root* is in, the ref that it knows the placement's pushed branch by)."""
    checkout, _ = _checkout(placement, root)
    return checkout, pushed_name(placement, checkout)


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
        why = unwritable(checkout, base, (tip,))
        if why is not None and _holds(checkout, base, tip):
            return None  # what an older fr pushed there is folded in here (R21), for the next push
        return why
    if move and placement == paths.QUIET and unwritable(checkout, base, (tip,)) is None:
        from fr.placement.quiet import fast_forward

        fast_forward(product)
        why = unwritable(checkout, base)
    return why


def _holds(checkout: Path, base: str, tip: str) -> bool:
    """Whether HEAD goes on from *tip* and is in the clean layout."""
    from fr.git import GitUnavailableError, git_answer
    from fr.placement.forms import CLEAN
    from fr.placement.unconverted import commit_of, forms_at

    try:
        inside = git_answer(checkout, "merge-base", "--is-ancestor", tip, "HEAD").returncode == 0
    except GitUnavailableError:
        return False
    return inside and forms_at(checkout, commit_of(checkout, "HEAD"), base).form == CLEAN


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


_OWN: dict[tuple[Path, str], tuple[str, object, bool]] = {}
"""(a placement root, a branch) -> (its feature, a stamp, whether that is of this feature alone):
a command asks for its space at every place it looks up, and there may be hundreds of features.
Only a feature that has not merged answers as long as its own files stay: any other answer ends
when the branch gets one, so that stamp is of all of it."""


def _own_id(placement: str, root: Path, product: Path, branch: str) -> str:
    """*branch*'s feature: the one that has not merged, else the newest, else the name that a
    first write would take."""
    key = (root, branch)
    checkout, _ = _checkout(placement, root)
    known = _OWN.get(key)
    if known is not None:
        fid, stamp, alone = known
        if stamp == (stamp_of(root, fid) if alone else _stamp_of_all(root, checkout)):
            return fid
    before = _stamp_of_all(root, checkout)
    layout = layout_at_root(placement, root, product)
    found = layout.feature_of_branch(branch)
    if found is not None and layout.pushed is None and not layout.index.entries[found].merged:
        _OWN[key] = (found, stamp_of(root, found), True)
        return found
    answer = found if found is not None else layout.feature_for_branch(branch)
    if before is not None:
        _OWN[key] = (answer, before, False)
    return answer


def _stamp_of_all(root: Path, checkout: Path) -> object | None:
    """`stamp_of_all`, and the month, which a new feature's id begins with."""
    stamp = stamp_of_all(root, checkout)
    return None if stamp is None else (stamp, month_of_today())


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
    from fr.placement.quiet import quiet_writer

    # A writer starting another run in an existing feature must not leave a
    # cursor on disk when the shared tip is reserved. The first-claim callback
    # and its offline fallback take the guarded lock again at commit time.
    with quiet_writer(root) if placement == paths.QUIET else nullcontext():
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


def fetched(product: Path, placement: str, root: Path) -> CleanLayout | None:
    """The layout over the placement branch as this clone last fetched it, when it knows one: it
    may hold what another host pushed and this checkout, with commits of its own, does not."""
    checkout, base = _checkout(placement, root)
    ref = pushed_name(placement, checkout)
    if not _there(checkout, ref):
        return None
    return clean_over(root, placement, product=product, pushed=(checkout, ref), pushed_base=base)


def _held_elsewhere(product: Path, root: Path, branch: str, fork: str | None) -> str | None:
    """*branch*'s feature where another clone of it pushed one and this checkout does not hold
    it: the checkout is brought up to the pushed branch, its own commits on top, so that the
    branch never has a second directory."""
    from fr.git_policy.push import PushRefusedError, replay
    from fr.placement.quiet import fast_forward, fr_worktree_lock

    there = fetched(product, paths.QUIET, root)
    found = there.feature_of_branch(branch, fork=fork) if there is not None else None
    if there is None or found is None or (fork is None and _used_again(there, found, product)):
        return None
    if found in clean_over(root, paths.QUIET).index.entries:
        return None  # as this checkout has it, it is the branch's no more
    with fr_worktree_lock(root):
        fast_forward(product)
        if found not in clean_over(root, paths.QUIET).index.entries:
            try:
                replay(root, "origin")
            except PushRefusedError as e:
                raise SettingsError(
                    f"{branch!r} has the feature {found} on the pushed branch, and this clone "
                    f"cannot take it up: {e}"
                ) from e
    return found


def _used_again(layout: CleanLayout, fid: str, product: Path) -> bool:
    """Whether *fid* has merged and the checkout's HEAD holds that merge: the branch was made
    again since, for something new (§A). A merge nobody recorded yet is asked of git, as
    `fr.placement.ledger.known_merged` asks it: what it knows is merged takes no more writes."""
    from fr.git import GitUnavailableError, git_answer
    from fr.placement.merged import merged_features, parse_cache

    records, _ = parse_cache(layout.index.entries[fid].records or "")
    merges = [r.merged for r in records]
    if not merges:
        found = merged_features(layout, product).get(fid)
        merges = [found.sha] if found is not None and found.sha else []
    try:
        return any(
            is_full_sha(sha)
            and git_answer(product, "merge-base", "--is-ancestor", sha, "HEAD").returncode == 0
            for sha in merges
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
    there = fetched(product, placement, root)
    fid = layout.new_feature(branch, fork=fork, also=there.index if there is not None else None)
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
        held = _held_elsewhere(product, root, branch, fork)
        if held is not None:
            return held
        try:
            atomic_push(product, root, "origin", QUIET_BRANCH, code=False, record=record)
            return made[0]
        except PushRefusedError as e:
            why = str(e)
            if not made:  # nothing was recorded: the worktree itself cannot take a commit
                raise SettingsError(why) from e
        with fr_worktree_lock(root):
            fast_forward(product)
        taken = fetched(product, paths.QUIET, root)
        if taken is None or made[0] not in taken.index.entries:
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
            there = fetched(product, paths.STEALTH, root)
            if left and there is not None and fid in there.index.entries:
                held = _synced(product, root, branch)
                if held is None:
                    continue  # another branch took the name first
                return held
            raise
        if not (outcome.committed or outcome.unchanged):
            raise SettingsError(f"cannot start {fid} for {branch!r}: {outcome.reason}")
        return fid
    raise AssertionError("unreachable")  # pragma: no cover


def _synced(product: Path, root: Path, branch: str) -> str | None:
    """*branch*'s feature once the tracking clone is at the pushed tip, which moved; None when
    it has none there, or has one to start."""
    from fr.placement import stealth
    from fr.placement.quiet import fr_worktree_lock

    found = stealth.marker_tracking(product)
    assert found is not None  # noqa: S101 — a stealth workspace's marker names its ref
    with fr_worktree_lock(root.parent):
        stealth.sync(root.parent, found[0])
    layout = clean_over(root, paths.STEALTH, product=product)
    held = layout.feature_of_branch(branch)
    return held if held is not None and not _used_again(layout, held, product) else None


__all__ = [
    "begin",
    "clean_space",
    "fetched",
    "layout_at_root",
    "pushed_name",
    "refusal",
    "subject",
    "writer_layout",
    "writes_none",
]
