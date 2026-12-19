"""Writing a change fragment where the placement keeps it (spec 2026-12-09-quiet-cutover R54).

`repo`: `.changes/<branch-slug>.yaml`, a plain file the author commits. quiet: the
`change-fragment` artifact in the feature's root on the `fr` branch, committed on the fr
worktree and pushed (`fr` alone). stealth: the same file in the tracking repo's feature
root, through the one commit seam. A fragment for ANOTHER branch (a fork's PR, whose head
has no feature root) is quiet-only: a maintainer writes it from any workspace, naming a fork's
head `<owner>:<branch>` (`fragment_id`), so it is never filed as a branch of this repository.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.layout import layout_for, layout_of
from fr.change import model
from fr.settings import SettingsError

COMMAND = "fr change add"

_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")


def split_head(head: str) -> tuple[str | None, str]:
    """(the fork's owner, the branch) of *head*: a branch of this repository, or a fork's
    `<owner>:<branch>`, which only a maintainer names, with `--branch`."""
    owner, sep, branch = head.rpartition(":")
    if sep and not _OWNER.fullmatch(owner):
        raise SettingsError(f"{COMMAND}: head {head!r}: {owner!r} is not a forge account name")
    why = paths.unsafe_branch(branch)
    if why is not None:
        raise SettingsError(f"{COMMAND}: {branch!r} can be no branch: {why}")
    return (owner if sep else None), branch


@dataclass(frozen=True)
class Written:
    where: str
    """The repo-relative path (`repo`) or the path below the placement root."""
    replaced: bool
    changed: bool
    committed: bool
    pushed: bool = False


def changes_slug(branch: str) -> str:
    """`.changes/<slug>.yaml`'s stem under `repo`: the branch with `/` as `-`."""
    return branch.replace("/", "-")


def inside(base: Path, target: Path) -> Path:
    """*target*, refused unless it lies below *base* with no component from *base* down a
    symlink (lstat) and resolving below *base*: the check every fragment write takes before
    it creates a directory or a file, so no write follows a link out of the root."""
    base = Path(base)
    try:
        parts = Path(target).relative_to(base).parts
    except ValueError:
        raise SettingsError(f"{COMMAND}: {target} is not below {base}") from None
    walk = base
    for part in parts:
        walk = walk / part
        if walk.is_symlink():
            raise SettingsError(
                f"{COMMAND}: refused: {walk} is a symlink; fr writes nothing through a link"
            )
    if not Path(target).resolve().is_relative_to(base.resolve()):
        raise SettingsError(f"{COMMAND}: refused: {target} leaves {base}")
    return Path(target)


_inside = inside


def _head(root: Path) -> str:
    from fr.placement.quiet import head_branch

    branch = head_branch(root)
    if branch is None:
        raise SettingsError(f"{COMMAND}: HEAD is detached; name the branch with --branch")
    return branch


def add(root: Path, fragment: model.Fragment, branch: str | None) -> Written:
    """Write *fragment* for *branch* (default: this checkout's), as the placement keeps it."""
    root = Path(root)
    target_branch = branch if branch is not None else _head(root)
    owner, named = split_head(target_branch)  # refuses a name no path may hold
    from fr.placement import quiet

    own = branch is None or branch == quiet.head_branch(root)
    space = paths.space_for(root)
    text = model.dump(fragment)
    if space.placement == paths.REPO:
        if owner is not None:
            raise SettingsError(
                f"{COMMAND}: under `repo` a fork's PR adds its own `.changes/` file in its diff"
            )
        return _repo(root, changes_slug(target_branch), fragment)
    if space.placement == paths.STEALTH:
        if not own:
            raise SettingsError(
                f"{COMMAND}: under stealth a fragment is written for this run's own branch only"
            )
        return _stealth(root, text)
    return _quiet(root, space.usable(), named, owner, text)


def _repo(root: Path, slug: str, fragment: model.Fragment) -> Written:
    directory = root / ".changes"
    directory.mkdir(exist_ok=True)
    path = _inside(root, directory / f"{slug}.yaml")
    text = f"bump: {fragment.bump}\nsummary: {_scalar(fragment.summary)}\n"
    replaced = path.is_file()
    changed = not replaced or path.read_text() != text
    if changed:
        path.write_text(text)
    return Written(f".changes/{slug}.yaml", replaced, changed, committed=False)


def _scalar(summary: str) -> str:
    """*summary* as one `scripts/changes.py`-readable scalar: plain when that is safe."""
    import yaml

    plain = summary
    try:
        ok = yaml.safe_load(f"k: {plain}") == {"k": summary} and ": " not in plain
    except yaml.YAMLError:
        ok = False
    if ok and "#" not in plain and plain[:1] not in "'\"|>&*!%@`[]{},-?:":
        return plain
    return "'" + summary.replace("'", "''") + "'"


def _quiet(
    root: Path, space: paths.ArtifactSpace, branch: str, fork: str | None, text: str
) -> Written:
    from fr.artifacts.atomic import write_text_atomic
    from fr.git import git_answer
    from fr.git_policy.push import PushRefusedError, atomic_push
    from fr.placement import frozen, quiet
    from fr.placement.own import begin

    frwt = space.root
    fid = begin(root, paths.QUIET, frwt, branch, fork)
    target = layout_of(space, root).path("change", fid, feature=fid)
    where = target.relative_to(frwt).as_posix()
    from fr.commands.push_cmd import remote_of

    try:
        remote = remote_of(root)
    except PushRefusedError as e:
        raise SettingsError(f"{COMMAND}: {e}") from e
    _inside(frwt, target)
    frozen.refuse(root, [target])
    from fr.git_policy.vouch import fr_head, made_since

    with quiet.fr_worktree_lock(frwt):
        if not quiet.placement_checkout(frwt, quiet.QUIET_BRANCH):
            raise SettingsError(f"{COMMAND}: {frwt} is not the quiet fr worktree")
        replaced = target.is_file()
        changed = not replaced or target.read_text() != text
        committed = False
        if changed:
            _inside(frwt, target)
            target.parent.mkdir(parents=True, exist_ok=True)
            write_text_atomic(target, text)
            fr_tip = fr_head(frwt)
            for args in (("add", "--", where),
                         (*quiet.PLACEMENT_COMMIT, "-q", "-m",
                          f"chore(fr): change fragment of {branch}", "--", where)):  # fmt: skip
                done = git_answer(frwt, *args)
                if done.returncode != 0:
                    raise SettingsError(
                        f"{COMMAND}: `git {args[0]}` failed on the fr worktree: "
                        f"{(done.stderr or done.stdout).strip()}"
                    )
            made_since(frwt, fr_tip)  # the push vouches for fr's own commit (gh#2057)
            committed = True
    try:
        pushed = bool(atomic_push(root, frwt, remote, branch, code=False))
    except PushRefusedError as e:
        raise SettingsError(f"{COMMAND}: the fragment is committed on `fr`; push it: {e}") from e
    return Written(where, replaced, changed, committed, pushed)


def _stealth(root: Path, text: str) -> Written:
    from fr.artifacts.atomic import write_text_atomic
    from fr.artifacts.commit import commit_paths
    from fr.placement import frozen

    layout = layout_for(root)
    fid = layout.start()
    target = layout.path("change", fid)
    _inside(layout.root, target)  # before the read, the mkdir and the write
    frozen.refuse(root, [target])
    replaced = target.is_file()
    changed = not replaced or target.read_text() != text
    committed = False
    if changed:
        target.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(target, text)
        outcome = commit_paths(root, [target], f"chore(fr): change fragment of {fid}")
        if not (outcome.committed or outcome.unchanged):
            raise SettingsError(f"{COMMAND}: {outcome.reason}")
        committed = outcome.committed
    return Written(layout.name_of(target), replaced, changed, committed)
