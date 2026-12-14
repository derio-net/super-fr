"""Reading a feature's change fragment where the placement keeps it (spec
2026-12-09-quiet-cutover R54): `.changes/<branch-slug>.yaml` under `repo` (the committed
blob at HEAD, never the working tree), the `change-fragment` artifact in the feature root
otherwise (below the trusted placement root, no symlink at any component). What this reads
reaches a published PR body, so a problem names the file and the field, never the content."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.layout import layout_for
from fr.change import model
from fr.git import git_argv


class FragmentProblemError(Exception):
    """A fragment that cannot be read or is invalid: `where` is a file name and `field` a
    field or a short reason, both safe to publish."""

    def __init__(self, where: str, field: str) -> None:
        super().__init__(f"{where}: {field}")
        self.where = where
        self.field = field


def _committed(root: Path, rel: str) -> str | None:
    """The regular blob *rel* at HEAD, None when HEAD has none; a symlink (mode 120000) or
    any other non-regular entry is refused."""
    done = subprocess.run(
        git_argv(root, "ls-tree", "HEAD", "--", rel), cwd=root, capture_output=True, check=False
    )
    line = done.stdout.decode(errors="replace").strip()
    if done.returncode != 0 or not line:
        return None
    mode = line.split(" ", 1)[0]
    if mode not in ("100644", "100755"):
        raise FragmentProblemError(Path(rel).name, "a symlink or other non-regular file")
    shown = subprocess.run(
        git_argv(root, "show", f"HEAD:{rel}"), cwd=root, capture_output=True, check=False
    )
    return shown.stdout.decode(errors="replace") if shown.returncode == 0 else None


def fragment_of(root: Path, branch: str) -> model.Fragment | None:
    """The fragment of *branch*, None when it has none; `FragmentProblemError` when it cannot be
    read safely or is invalid."""
    return located(root, branch)[0]


def located(root: Path, branch: str) -> tuple[model.Fragment | None, str]:
    """`(fragment_of(root, branch), the placement it was read under)`."""
    from fr.change.write import inside
    from fr.settings import SettingsError

    root = Path(root)
    layout = layout_for(root, read_only=True)
    if layout.placement == paths.REPO:
        name = f"{branch.replace('/', '-')}.yaml"
        text = _committed(root, f".changes/{name}")
    else:
        fid = layout.feature_of_branch(branch)
        if fid is None:
            return None, layout.placement
        name = layout.shown(fid, "change.yaml")
        try:
            path = layout.path("change", fid, feature=fid)
            inside(layout.root, path)
        except SettingsError:
            raise FragmentProblemError(name, "a symlink or a path outside the root") from None
        try:
            text = path.read_text()
        except OSError:
            return None, layout.placement
    if text is None:
        return None, layout.placement
    try:
        return model.parse(text, name), layout.placement
    except model.ChangeError as e:
        raise FragmentProblemError(name, e.field) from None
