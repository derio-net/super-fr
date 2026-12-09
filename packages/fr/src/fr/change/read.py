"""Reading a feature's change fragment where the placement keeps it (spec
2026-12-09-quiet-cutover R54): `.changes/<branch-slug>.yaml` under `repo`, the
`change-fragment` artifact in the feature root otherwise."""

from __future__ import annotations

from pathlib import Path

from fr.artifacts import paths
from fr.change import model


def fragment_of(root: Path, branch: str) -> model.Fragment | None:
    """The fragment of *branch*, None when it has none; `ChangeError` when it is invalid."""
    space = paths.read_space(Path(root))
    if space.placement == paths.REPO:
        path = Path(root) / ".changes" / f"{branch.replace('/', '-')}.yaml"
    else:
        fid = paths.checked_feature_id(branch)
        of = paths.ArtifactSpace(space.placement, space.root, fid)
        path = paths.kind_dir("change", of) / f"{fid}.yaml"
    try:
        text = path.read_text()
    except OSError:
        return None
    return model.parse(text, path.name)
