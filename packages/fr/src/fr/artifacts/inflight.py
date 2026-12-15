"""Which feature roots are positively IN FLIGHT: unmerged, and still being worked on.

Under quiet and stealth every feature's artifacts, merged or not, sit on the one shared
artifact branch. A branch that moves a kind's `current_version` pushes files stamped past
what a released fr reads, and every other checkout reads them too. Under `repo` that file
stayed on its feature branch until merge, so the same fr never met it. A reader that gates
the WHOLE tree (`fr validate artifacts`, a test over the repo's own cursors) therefore
reports a newer stamp of an in-flight feature apart, instead of failing every other
branch's CI, while a merged feature's file stays a failure.

The judgement is deliberately narrow, and every doubt is strict:

- git must say the feature is unmerged (`merged_features`, no forge read), against a
  default ref it could read;
- its `OWNER` branch must still exist, locally or on the remote (a squash merge leaves no
  head on the default ref, and once the forge deletes the branch nothing tells it from an
  abandoned one, so that file keeps failing);
- no `merged.yaml` record may exist: a record says it merged.

A squash-merged feature whose branch was kept stays "in flight" until its branch goes or
its close-out records the merge. That is the one gap, and it only ever excuses a file this
fr cannot read in any case.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fr.artifacts import paths


@dataclass(frozen=True)
class InFlight:
    """A feature root judged in flight: its id and the branch its `OWNER` names."""

    feature: str
    branch: str


def feature_of(space: paths.ArtifactSpace, path: Path) -> str | None:
    """The feature id of the feature root of *space* that holds *path*, or None (the file is
    in no feature root, or the placement has none)."""
    if space.placement == paths.REPO:
        return None
    try:
        below = Path(path).resolve().relative_to((space.root / paths.FEATURES_DIR).resolve())
    except ValueError:
        return None
    return below.parts[0] if below.parts else None


def in_flight(repo_root: Path, path: Path) -> InFlight | None:
    """The feature *path* belongs to when it is positively in flight, else None (strict:
    under `repo`, a merged, unplaceable or unknown feature, an unreadable default ref)."""
    from fr.placement import merged
    from fr.placement.quiet import owner_of

    root = Path(repo_root)
    space = paths.read_space(root)
    fid = feature_of(space, path)
    if fid is None:
        return None
    branch = owner_of(space.root, fid)
    if branch is None:
        return None
    view = merged.merged_features(space, root)
    if view.ref is None or fid not in view.unmerged:
        return None
    if branch == view.ref.removeprefix("refs/remotes/").split("/", 1)[-1]:
        return None  # the default branch's own root is never in flight
    feature = space.root / paths.FEATURES_DIR / fid
    records, notice = merged.read_cache(feature)
    if records or notice is not None:
        return None  # a merge was recorded, or the record cannot be read: not unmerged
    if not merged.has_live_branch(root, view.ref, branch):
        return None
    return InFlight(fid, branch)


__all__ = ["InFlight", "feature_of", "in_flight"]
