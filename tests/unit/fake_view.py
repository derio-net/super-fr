"""A stand-in for `fr.artifacts.view.ArtifactView` under `repo`, for tests that fake a
clone's files: commit (or ref) -> {repo-relative path: text}. A read at a commit the fake
holds none for raises `ViewUnreachable`, as the real view does."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fr.artifacts.paths import KIND_DIRS, REPO
from fr.artifacts.view import ViewUnreachable


class FakeView:
    placement = REPO

    def __init__(self, trees: dict[str, dict[str, str]], boom: str | None = None) -> None:
        self.trees = trees
        self.boom = boom  # a message: every read raises `ViewUnreachable` with it
        self.asked: list[tuple[str, str, str | None]] = []  # (kind, branch, commit) of each read

    def files(
        self, kind: str, *, branch: str, commit: str | None = None, below: str = ""
    ) -> dict[str, str]:
        self.asked.append((kind, branch, commit))
        if self.boom:
            raise ViewUnreachable(self.boom)
        tree = self.trees.get(commit or "")
        if tree is None:
            raise ViewUnreachable(f"commit {commit} is not a commit this repository has")
        base = f"{KIND_DIRS[kind]}/"
        return {
            p.removeprefix(base): t
            for p, t in sorted(tree.items())
            if p.startswith(base + (f"{below.strip('/')}/" if below else ""))
        }

    def names_run(
        self, served: str, field: object, *, feature: str, commit: str | None = None
    ) -> bool:
        """As `ArtifactView.names_run` under `repo`: a cursor's one name is its file's."""
        return field == served

    def feature_of(self, branch: str, *, commit: str | None = None) -> str | None:
        """As `ArtifactView.feature_of` under `repo`: the one feature, id ``""``."""
        return ""


class DriveView:
    """The view of a fake clone that keeps `(ref, path) -> text` files and run cursors on
    disk (`DriveCheckout`): a ref's files by the clone's own `list_dir` and `show`, every
    cursor of the working tree, a snapshot by the clone's `snapshot_paths`."""

    placement = REPO

    def __init__(self, clone: Any) -> None:
        self.clone = clone

    def files(
        self, kind: str, *, branch: str, commit: str | None = None, below: str = ""
    ) -> dict[str, str]:
        base = KIND_DIRS[kind]
        names = self.clone.list_dir(commit, base)
        names = [n for n in names if n.startswith(below.strip("/"))]
        texts = {n: self.clone.show(commit, f"{base}/{n}") for n in names}
        return {n: t for n, t in texts.items() if t is not None}

    def every(self, kind: str, *, commit: str | None = None) -> dict[str, dict[str, str]]:
        folder = self.clone.path / KIND_DIRS[kind]
        files = {p.name: p.read_text() for p in sorted(folder.glob("*")) if p.is_file()}
        return {"": files} if files else {}

    readable = every

    def feature_of(self, branch: str, *, commit: str | None = None) -> str | None:
        """As `ArtifactView.feature_of` under `repo`: the one feature, id ``""``."""
        return ""

    def names_run(
        self, served: str, field: object, *, feature: str, commit: str | None = None
    ) -> bool:
        """As `ArtifactView.names_run` under `repo`: a cursor's one name is its file's."""
        return field == served

    def features(self, *, commit: str | None = None) -> list[Any]:
        """As `ArtifactView.features` under `repo`, which names no feature branch here."""
        return []

    def snapshot(
        self, rels: Any, dest: Path, *, branch: str, commit: str | None = None
    ) -> Path:  # fmt: skip
        dest.mkdir(parents=True, exist_ok=True)
        self.clone.snapshot_paths(commit, tuple(rels), dest)
        return dest
