"""Where one decision reads its inputs: a checkout, or one published commit of each branch."""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr.artifacts import paths
from fr.git import git_answer

if TYPE_CHECKING:
    from fr.artifacts.layout import Layout
    from fr.run.model import RunState
    from fr.workflow.model import WorkflowManifest

_REPO_COPIED = (paths.ARTIFACT_ROOT, paths.OLD_ARTIFACT_ROOT, ".fr")
"""What a published source copies of a `repo` branch: its artifact roots and its configuration."""


@dataclass(frozen=True)
class TicketSource:
    """*root*: the product repository git objects are read from; *layout*: the artifacts;
    *head* and *branch*: the product commit and the branch it stands on (an empty head is
    unreadable); *config_root*: where the workflow shape and the settings are read; *published*:
    the placement commit a published source was copied from, None for a checkout; *origin*: the
    origin's branches, when they were asked for."""

    root: Path
    layout: Layout
    head: str
    branch: str
    config_root: Path
    published: str | None = None
    origin: frozenset[str] | None = None

    def load(self, run: str) -> RunState:
        from fr.run.model import load_run_state

        return load_run_state(self.root, run, read_only=True, layout=self.layout)

    def manifest(self, state: RunState) -> WorkflowManifest:
        from fr.run.steps import resolve_manifest_for_state

        return resolve_manifest_for_state(self.config_root, state)

    def on_origin(self, branch: str) -> bool | None:
        """Whether the origin has *branch*; None when its branches were not asked for."""
        return None if self.origin is None else branch in self.origin


def checkout(root: Path, *, origin: frozenset[str] | None = None) -> TicketSource:
    """The checkout at *root* as it stands: today's reads."""
    from fr.artifacts.layout import layout_for

    root = Path(root)
    layout = layout_for(root, read_only=True)
    head = git_answer(root, "rev-parse", "--verify", "HEAD").stdout.strip()
    branch = git_answer(root, "branch", "--show-current").stdout.strip()
    return TicketSource(root, layout, head, branch, root, origin=origin)


@contextmanager
def published(
    root: Path,
    placement: str,
    *,
    commit: str,
    branch: str,
    product: str,
    feature: str | None = None,
    origin: frozenset[str] | None = None,
) -> Iterator[TicketSource]:
    """The run as published: the placement commit *commit* (under `repo`, the branch's own,
    which is *product*) and the product commit *product* of *branch*, copied as bytes into a
    temporary directory that is gone, with all this process remembers of it, after the block.
    Under quiet the copy is every part of *feature* and `repo/`, and the workflow is read where a
    checkout reads it; under `repo` it is the branch's artifact roots and `.fr/`, which the
    workflow is read from too. A link or a submodule in what is copied refuses, naming it."""
    from fr.artifacts.layout import layout_at

    root = Path(root)
    with tempfile.TemporaryDirectory(prefix="fr-published-") as tmp:
        top = Path(tmp).resolve()
        try:
            if placement == paths.REPO:
                _copy(root, product, _REPO_COPIED, top)
                layout: Layout = layout_at(top)
                config = top
            else:
                layout = _clean_copy(root, placement, commit, feature or "", top)
                config = root
            yield TicketSource(root, layout, product, branch, config, commit, origin)
        finally:
            forget(top)


def feature_dirs(root: Path, placement: str, commit: str, feature: str) -> tuple[str, ...]:
    """The directory of every part of *feature* at the placement commit *commit*."""
    from fr.artifacts.clean_layout import clean_over
    from fr.artifacts.clean_names import split_id
    from fr.settings import SettingsError

    view = root / ".fr-view"  # read from the commit: nothing is on disk there
    parts = clean_over(view, placement, feature, product=root, pushed=(root, commit)).own_parts
    dirs = []
    for part in parts:
        found = split_id(part)
        if found is None:
            raise SettingsError(f"{part!r} is not a feature id")
        dirs.append(f"{paths.FEATURES_DIR}/{found[0]}/{found[1]}")
    return tuple(dirs)


def _clean_copy(root: Path, placement: str, commit: str, feature: str, top: Path) -> Layout:
    from fr.artifacts.clean_index import REPO_DIR
    from fr.artifacts.clean_layout import clean_over

    dirs = feature_dirs(root, placement, commit, feature)
    _copy(root, commit, (*dirs, REPO_DIR), top)
    paths.register_source(paths.SnapshotSource(top, root, paths.MEMORY_REF, "", commit))
    return clean_over(top, placement, feature, product=root, pushed=(root, commit))


def _copy(repo: Path, commit: str, rels: tuple[str, ...], top: Path) -> None:
    """The files below *rels* at *commit*, byte for byte, at their paths below *top*."""
    from fr.artifacts.view import ViewUnreachable, _git, _objects, unsafe_path

    listing = _git(repo, ["ls-tree", "-r", "-z", "--end-of-options", commit, "--", *rels])
    blobs: dict[str, str] = {}
    for entry in listing.split(b"\0"):
        if not entry:
            continue
        meta, _, raw = entry.partition(b"\t")
        name = raw.decode("utf-8", "surrogateescape")
        mode, kind, sha = meta.decode().split()
        if kind != "blob" or mode not in ("100644", "100755") or unsafe_path(name):
            what = "a submodule" if kind == "commit" else "a link" if mode == "120000" else kind
            raise ViewUnreachable(f"{name} at {commit[:12]} is {what}, not a file")
        blobs[name] = sha
    found = _objects(repo, list(blobs.values()))
    for (name, sha), got in zip(blobs.items(), found, strict=True):
        if got is None:
            raise ViewUnreachable(f"{name} at {commit[:12]} cannot be read ({sha[:12]})")
        target = top / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(got[2])


def forget(top: Path) -> None:
    """Drop what this process remembers of the copy at *top*: where it came from, the cursors
    read there, and the indexes read from it."""
    from fr.artifacts import clean_index
    from fr.run import model

    paths._SOURCES.pop(top, None)
    for ids in paths._SOURCE_IDS.values():
        for key in [k for k, source in ids.items() if source.root == top]:
            del ids[key]
    _drop(model._OBSERVED, top)
    _drop(clean_index._WRITES, top)
    _drop(clean_index._READ, top)


def _drop(cache: dict[Any, Any], top: Path) -> None:
    """Every key of *cache* that is a path below *top*."""
    for key in [k for k in cache if Path(str(k)).is_relative_to(top)]:
        del cache[key]
