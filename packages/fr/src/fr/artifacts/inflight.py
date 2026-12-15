"""Which feature roots are positively IN FLIGHT: unmerged, and still being worked on.

Under quiet and stealth every feature's artifacts, merged or not, sit on the one shared
artifact branch. A branch that moves a kind's `current_version` pushes files stamped past
what a released fr reads, and every other checkout reads them too. Under `repo` that file
stayed on its feature branch until merge, so the same fr never met it. A reader that gates
the WHOLE tree (`fr validate artifacts`, a test over the repo's own artifacts) therefore
reports a newer stamp of an in-flight feature apart, instead of failing every other
branch's CI, while a merged feature's file stays a failure.

The judgement takes positive evidence only, and every doubt is strict (`in_flight` returns
`Doubt`, never `InFlight`):

- the default ref and its tip resolve, and git read its history;
- the root records a `BASE` this clone holds, so the feature's own commits can be told
  apart from the default ref's;
- `merged_features` (git, no forge) lists the feature unmerged and raised no notice about
  it (a cache it disagrees with, a `BASE` it cannot place);
- its `OWNER` branch is not the default branch and still exists ON THE REMOTE (a local
  branch left behind after a merge proves nothing);
- no `merged.yaml` record exists and the file reads cleanly;
- when the caller passes a forge, the forge holds no merged PR for that head branch: a
  squash or rebase merge leaves no head on the default ref, so git alone calls it unmerged.

Without a forge (the offline tests, a CI job with no token) a squash- or rebase-merged
feature whose REMOTE branch was kept stays excused. That is the one gap, it closes once the
branch is deleted or the close-out records the merge, and `fr validate artifacts` reads the
forge whenever it can build one.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts import paths

if TYPE_CHECKING:
    from fr.placement.merged import MergedPrs


@dataclass(frozen=True)
class InFlight:
    """A feature root judged in flight: its id and the branch its `OWNER` names."""

    feature: str
    branch: str


@dataclass(frozen=True)
class Doubt:
    """Why a file of a feature root is not excused: it is strict, and this says why, so a
    reader can tell "merged" from "fr could not judge it"."""

    why: str


def feature_of(space: paths.ArtifactSpace, path: Path) -> str | None:
    """The feature id of the feature root of *space* that holds *path*, or None (the file is
    in no feature root, or the placement has none)."""
    if space.placement == paths.REPO:
        return None
    try:
        below = Path(path).resolve().relative_to((space.root / paths.FEATURES_DIR).resolve())
    except ValueError:
        return None
    return below.parts[0] if len(below.parts) > 1 else None


def in_flight(repo_root: Path, path: Path, *, forge: MergedPrs | None = None) -> InFlight | Doubt:
    """`InFlight` when *path* belongs to a feature root that is positively in flight, else
    `Doubt` naming why not (under `repo`, outside a feature root, merged, or unjudgeable)."""
    from fr.placement import merged
    from fr.placement.quiet import owner_of

    root = Path(repo_root)
    space = paths.read_space(root)
    fid = feature_of(space, path)
    if fid is None:
        return Doubt("it is in no feature root")
    feature = space.root / paths.FEATURES_DIR / fid
    branch = owner_of(space.root, fid)
    if branch is None:
        return Doubt(f"feature {fid} names no branch")
    view = merged.merged_features(space, root)
    if view.ref is None:
        return Doubt(f"no default ref ({'; '.join(view.notices) or 'none'})")
    git = merged._Git(root)
    if git.commit(view.ref) is None:
        return Doubt(f"{view.ref} names no commit")
    if fid not in view.unmerged:
        return Doubt(f"feature {fid} is merged into {view.ref}")
    said = [n for n in view.notices if fid in n or "cannot read the history" in n]
    if said:
        return Doubt(f"git cannot judge feature {fid}: {said[0]}")
    base = merged.base_of(feature)
    if base is None or git.commit(base) is None:
        return Doubt(f"feature {fid} records no BASE this clone holds")
    if branch == view.ref.removeprefix("refs/remotes/").split("/", 1)[-1]:
        return Doubt(f"feature {fid} is the default branch's own")
    records, notice = merged.read_cache(feature)
    if records or notice is not None:
        return Doubt(f"feature {fid} has a merge record")
    if not merged.has_remote_branch(root, view.ref, branch):
        return Doubt(f"{branch} no longer exists on the remote")
    if forge is not None:
        try:
            prs = forge.merged_prs(branch)
        except Exception as e:  # noqa: BLE001 - the git verdict stands, and says so
            import sys

            print(
                f"fr: the forge could not be read for {branch} ({type(e).__name__}: {e}); "
                "judging it in flight from git alone",
                file=sys.stderr,
            )
        else:
            if prs:
                return Doubt(f"{branch} has a merged PR (#{prs[0].number})")
    return InFlight(fid, branch)


__all__ = ["Doubt", "InFlight", "feature_of", "in_flight"]
