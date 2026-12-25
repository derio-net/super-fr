"""Whose feature a spec or a plan is, and giving an unowned one to the branch that builds it
(spec 2026-12-12-fr-branch-layout R6, R7).

One feature directory is one branch, one PR and one merge. A command that builds a spec asks
`refuse_anothers` first; `fr run adopt` asks `claim`, which records this checkout's branch in
the `feature.yaml` of a spec nobody has started, or, with *take_over*, in place of a branch
that was given up. The directory keeps its month and its name.

A taken-over feature must not have merged. A squash merge is known to the forge alone, so the
forge is asked; when it cannot be, the answer is not known and the claim is refused.

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Final

from fr.artifacts import paths
from fr.artifacts.clean_layout import CleanLayout, clean_over
from fr.settings import SettingsError

EPICS_HINT: Final = (
    "one feature is one branch, one pull request and one merge; to deliver one design through "
    "several branches, make an epic whose slices have a spec each (`fr epic create`, "
    "docs/epics.md)"
)


class OwnedElsewhereError(SettingsError):
    """The feature is another branch's."""


def feature_of(layout: CleanLayout, target: Path | str, *kinds: str) -> str | None:
    """The feature that holds *target*: a path below the placement's root, or the id (new, old
    or with a slash) of an artifact of one of *kinds*. None when it names nothing that is
    there; an id more than one feature holds is refused."""
    if isinstance(target, Path) and target.is_absolute():
        home = layout.home_of(target)
        return home.feature if home is not None and home.feature in layout.index.entries else None
    for kind in kinds:
        try:
            path = layout.path(kind, str(target))
        except paths.AmbiguousArtifactError:
            raise
        except SettingsError:
            continue
        if path.exists() and (home := layout.home_of(path)) is not None:
            return home.feature
    return None


def catch_up(repo_root: Path) -> None:
    """Bring this checkout of the placement branch up to the one last fetched, where it is only
    behind it: a feature that another host pushed is then here to be found."""
    from fr.placement.quiet import behind, fast_forward, fr_worktree_lock

    space = paths.space_for(repo_root)
    if space.placement == paths.QUIET and behind(space.root):
        with fr_worktree_lock(space.root):
            fast_forward(repo_root)


def take_up(repo_root: Path) -> None:
    """`catch_up`, also where this checkout has commits of its own: they go on top of the pushed
    ones. Refused when it still lacks something that was pushed, so that whoever reads it next
    never decides from a part."""
    from fr.git_policy.push import PushRefusedError, replay
    from fr.placement.quiet import behind, fr_worktree_lock

    catch_up(repo_root)
    root = paths.space_for(repo_root).root
    if not behind(root):
        return
    try:
        with fr_worktree_lock(root):
            replay(root, "origin")
    except PushRefusedError as e:
        raise SettingsError(f"{root} lacks what others pushed, and cannot take it up: {e}") from e


def refuse_unseen(repo_root: Path, layout: CleanLayout, target: Path | str, *kinds: str) -> None:
    """Refuse an id that names nothing here and something on the pushed branch: this checkout
    of the placement branch has commits of its own, so it was not brought up to it."""
    from fr.placement.own import fetched

    if isinstance(target, Path):
        return
    there = fetched(repo_root, layout.placement, layout.top)
    if there is None:
        return
    found = None
    for kind in kinds:
        try:
            path = there.path(kind, target)
        except SettingsError:
            continue
        home = there.home_of(path)
        entry = there.index.entries.get(home.feature) if home is not None else None
        if home is None or entry is None:
            continue
        below = path.relative_to(there.place(home.feature)).as_posix()
        if any(f == below or f.startswith(f"{below}/") for f in there.index.files_of(entry)):
            found = home.feature
            break
    if found is not None:
        raise SettingsError(
            f"{target} is on the pushed placement branch, in {found}, and not in this clone, "
            "whose own commits there are not pushed yet: run `fr push`, then this command again"
        )


def _owner(layout: CleanLayout, fid: str) -> tuple[str | None, str | None]:
    entry = layout.index.entries[fid]
    if entry.problems or entry.file is None:
        why = "; ".join(entry.problems) or "it has no feature.yaml"
        raise SettingsError(f"whose feature {fid} is cannot be told: {why}")
    return entry.claims


def another(layout: CleanLayout, fid: str, branch: str) -> str:
    owner, fork = _owner(layout, fid)
    named = f"{owner!r}" + (f" of {fork}" if fork else "")
    return f"{fid} belongs to branch {named}, not {branch!r}: {EPICS_HINT}"


def refuse_anothers(repo_root: Path, target: Path | str, *kinds: str, what: str) -> None:
    """Refuse *what* when *target* is of a feature that is not this checkout's own."""
    from fr.artifacts.layout import layout_for
    from fr.placement.quiet import branch_of

    if paths.outside_repo(repo_root) is None:
        return
    catch_up(repo_root)
    layout = layout_for(repo_root, read_only=True)
    assert isinstance(layout, CleanLayout)  # noqa: S101 — the only layout outside `repo`
    fid = feature_of(layout, target, *kinds)
    if fid is None:
        refuse_unseen(repo_root, layout, target, *kinds)
    if fid is None or fid in layout.own_parts:
        return
    if _owner(layout, fid)[0] is None:
        raise OwnedElsewhereError(
            f"{what}: {fid} is no branch's yet. Start it here first: `fr run adopt {fid}`"
        )
    raise OwnedElsewhereError(
        f"{what}: {another(layout, fid, branch_of(repo_root) or '(no branch)')}. If that branch "
        f"was given up, `fr run adopt {fid} --take-over` gives the feature to this one"
    )


def claim(repo_root: Path, fid: str, *, take_over: bool = False) -> Callable[[], None] | None:
    """What gives feature *fid* to the branch of the checkout at *repo_root*, once every other
    refusal of the caller passed; None when it is that branch's already. Refuses here, before
    anything is written, when the feature is another branch's, here or on the branch as it
    was last fetched."""
    from fr.artifacts.layout import layout_for
    from fr.placement.own import fetched
    from fr.placement.quiet import branch_of

    layout = layout_for(repo_root, read_only=True)
    assert isinstance(layout, CleanLayout)  # noqa: S101
    branch = branch_of(repo_root)
    if branch is None:
        raise SettingsError(f"a detached checkout takes no feature: {fid} stays as it is")
    owner, fork = _owner(layout, fid)
    if (owner, fork) == (branch, None):
        return None
    there = fetched(repo_root, layout.placement, layout.top)
    if there is not None and fid in there.index.entries and _owner(there, fid)[0] is not None:
        layout_now = there
        owner = _owner(there, fid)[0]
    else:
        layout_now = layout
    if owner is not None and not take_over:
        raise OwnedElsewhereError(
            f"{another(layout_now, fid, branch)}. If that branch was given up, `--take-over` gives "
            "the feature to this one"
        )
    mine = layout.feature_of_branch(branch)
    if mine is not None and not layout.index.entries[mine].merged:
        raise SettingsError(
            f"{branch!r} has the feature {mine} already, and one branch is one feature: take "
            f"{fid} from a branch of its own (`fr isolation up --branch <branch>`)"
        )
    if owner is not None:
        _refuse_merged(repo_root, fid, owner)
    elif layout.index.entries[fid].merged:
        raise SettingsError(f"{fid} has merged, and a merged feature is started by no branch")
    space = paths.space_for(repo_root)
    return lambda: _record(repo_root, space, fid, branch, owner)


def _refuse_merged(repo_root: Path, fid: str, owner: str) -> None:
    from fr.placement.ledger import merged_or_unknown

    space = paths.read_space(repo_root)
    if merged_or_unknown(repo_root, space, [fid], fid, branch=owner):
        raise SettingsError(
            f"{fid} has merged (branch {owner!r}), so it is not taken over: what comes after a "
            "merge is a feature of its own"
        )


def _record(
    repo_root: Path, space: paths.ArtifactSpace, fid: str, branch: str, owner: str | None
) -> None:
    """Write *branch* into the feature's `feature.yaml`, in one commit that is pushed at once.
    One that cannot be pushed is taken back: until the branch is recorded where everyone sees
    it, another may claim the same feature."""
    from fr.artifacts.commit import claim_base, commit_paths
    from fr.git_policy.push import PushRefusedError, atomic_push, replay
    from fr.placement.own import fetched
    from fr.placement.quiet import (
        QUIET_BRANCH,
        behind,
        fast_forward,
        fr_worktree_lock,
        fr_worktree_problem,
    )

    root, base = space.root, claim_base(repo_root)
    message = f"chore(fr): {fid} is {branch}'s" + (f", taken over from {owner}" if owner else "")

    def write() -> list[Path]:
        layout = clean_over(root, space.placement, product=repo_root)
        now = _owner(layout, fid)[0]
        if now != owner:
            raise OwnedElsewhereError(f"{another(layout, fid, branch)}: it was taken meanwhile")
        book = layout.bookkeeping(fid)
        if owner is None:
            return list(book.claim(branch, base))
        assert hasattr(book, "take_over")  # noqa: S101 — the clean layout's
        return list(book.take_over(branch, base))

    if space.placement == paths.STEALTH:
        outcome = commit_paths(repo_root, write(), message)
        if not (outcome.committed or outcome.unchanged):
            raise SettingsError(f"{fid} was not given to {branch!r}: {outcome.reason}")
        return

    def record() -> str | None:
        problem = fr_worktree_problem(root, dirty=False)
        if problem is not None:
            raise SettingsError(problem)
        files = write()
        done = commit_paths(root, files, message)
        if not done.committed:
            raise SettingsError(f"{fid} was not given to {branch!r}: {done.reason}")
        return message

    try:
        with fr_worktree_lock(root):
            fast_forward(repo_root)
            if behind(root):  # it has commits of its own: they go on top of the pushed ones
                replay(root, "origin")
        atomic_push(repo_root, root, "origin", QUIET_BRANCH, code=False, record=record)
    except PushRefusedError as e:
        there = fetched(repo_root, space.placement, root)
        if there is not None and fid in there.index.entries:
            now = _owner(there, fid)[0]
            if now is not None and now != owner:
                raise OwnedElsewhereError(
                    f"{another(there, fid, branch)}: it was taken meanwhile"
                ) from e
        raise SettingsError(f"{fid} was not given to {branch!r}: {e}") from e


__all__ = [
    "OwnedElsewhereError",
    "catch_up",
    "claim",
    "feature_of",
    "refuse_anothers",
    "refuse_unseen",
    "take_up",
]
