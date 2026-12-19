"""Published destinations for quiet acceptance reports, not the writer's working copy."""

from __future__ import annotations

from functools import cached_property
from pathlib import Path, PurePosixPath

from fr.artifacts import paths
from fr.artifacts.layout import Layout, tree_of
from fr.placement.forms import clean_place, old_place
from fr.placement.move_paths import live_path
from fr.settings import SettingsError


def _resolve(layout: Layout, path: str) -> Path | None:
    """An exact former path first, then the root rename and the move out of the archive."""
    current = paths.from_old_root(path) or path
    for rel in dict.fromkeys((path, current, live_path(current))):
        try:
            target = layout.emitted(rel)
            if not target.is_relative_to(layout.root):
                continue
            if target.exists():
                return target
            # A placement-relative path is literal to emitted(). Re-resolve its id
            # through the layout's aliases, retaining any file inside a plan.
            role = layout.id_of(target)
            if role and role[0] in ("spec", "journal-specs", "plan", "journal-plans"):
                top = target
                while layout.id_of(top.parent) == role:
                    top = top.parent
                moved = layout.path(*role) / target.relative_to(top)
                if moved.exists():
                    return moved
        except paths.AmbiguousArtifactError:
            return None
        except SettingsError:
            continue  # no artifact by this spelling
    return None


def _old_target(layout: Layout, name: str, directory: str) -> Path | None:
    """Resolve the path inside a pre-conversion feature, epic or ledger."""
    tree = tree_of(layout.placement)
    if directory == name:  # old_place returns an epic's entire file name
        directory = tree.epics
    rel = name.removeprefix(f"{directory}/")
    if not paths.placement_bound(rel):
        return None
    target = _resolve(layout, rel)
    if target is None or directory == tree.epics or directory.startswith(f"{tree.features}/"):
        return target
    # An equal relative path in the ledger names the continuation, never the original.
    home, role = layout.home_of(target), layout.id_of(target)
    if not home or not role:
        return None
    try:
        recorded = layout.after_merge(home.feature, *role)
    except SettingsError:
        return None
    return recorded if recorded.is_file() else None


class QuietLinks:
    def __init__(self, root: Path) -> None:
        from fr.placement.view import placement_view

        self.view = placement_view(root)
        self.layout = self.view.on_disk()

    @cached_property
    def _originals(self) -> dict[Path, str] | None:
        """Only on an unconverted branch: invert the layout's lookup of the published
        files once. The conversion we read is local; none of its names are URLs."""
        from fr.artifacts.view import _ls
        from fr.placement.forms import OLD
        from fr.placement.unconverted import forms_at

        repo, tip = self.view.repo, self.view.tip()
        if forms_at(repo, tip).form != OLD:
            return None
        originals: dict[Path, str] = {}
        for name in _ls(repo, tip, ""):
            directory = old_place(name)
            if directory is None:
                continue
            target = _old_target(self.layout, name, directory)
            if target is None:
                continue
            originals[target] = name
            # Git lists files, but a logical plan names a directory.
            parent = PurePosixPath(name).parent
            while (role := self.layout.id_of(target.parent)) and role[0] == "plan":
                target = target.parent
                originals[target] = parent.as_posix()
                parent = parent.parent
        return originals

    def destination(self, path: str) -> tuple[Path, str] | None:
        """The file to probe for anchors, and its name on the fetched branch."""
        path = path.removeprefix("./").rstrip("/")
        directory = old_place(path)
        if not paths.placement_bound(path):
            if (self.view.product / path).exists():
                return None
            # A shared evidence file has a place but no feature-scoped id.
            if not directory and not clean_place(path) and self.layout.id_of(path) is None:
                return None
        target = (
            _old_target(self.layout, path, directory) if directory else _resolve(self.layout, path)
        )
        if target is None:
            return None
        if self._originals is None:
            return target, self.layout.name_of(target)
        name = self._originals.get(target)
        return (target, name) if name else None
