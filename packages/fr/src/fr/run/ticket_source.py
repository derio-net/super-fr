"""Where one decision reads its inputs: a checkout, or one published commit of each branch."""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fr.artifacts import paths
from fr.config.space import SPACE_DIR
from fr.git import GitUnavailableError, git_answer
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.artifacts.layout import Layout
    from fr.artifacts.view import ArtifactView
    from fr.placement.view import PlacementView
    from fr.run.model import RunState
    from fr.workflow.model import WorkflowManifest

_REPO_COPIED = (paths.ARTIFACT_ROOT, paths.OLD_ARTIFACT_ROOT, SPACE_DIR)
"""What a published source copies of a `repo` branch: its artifact roots and its configuration."""
COPIED_FILES = 20_000
"""Files and the directories that hold them."""
COPIED_BYTES = 200_000_000
"""What one copy may hold: anyone may push the branch, and a few kilobytes name one blob many
thousand times. This repository's whole placement branch has 4,300 files and 30 MB (2026-12-23)."""

_DEPTH = 100
"""How many folders deep a copied file may be: Python makes each of them one call deeper."""
_LISTED = 10_000_000
"""How many bytes the list of so many files may have: their paths are read before their count."""


@dataclass(frozen=True)
class TicketSource:
    """*root*: the product repository git objects are read from; *layout*: the artifacts;
    *head* and *branch*: the product commit and the branch it stands on (an empty head is
    unreadable); *config_root*: where the workflow shape and the settings are read; *published*:
    the placement commit a published source was copied from, None for a checkout; *origin*: the
    origin's branches, when they were asked for; *view*: what is published of a checkout's
    placement branch, when the caller read it already."""

    root: Path
    layout: Layout
    head: str
    branch: str
    config_root: Path
    published: str | None = None
    origin: frozenset[str] | None = None
    view: ArtifactView | None = None
    failed: list[Exception] = field(default_factory=list, compare=False)
    """What kept `Inputs.publication` from an answer: the unit says it in words alone."""

    def load(self, run: str) -> RunState:
        from fr.run.model import load_run_state

        return load_run_state(self.root, run, read_only=True, layout=self.layout)

    def manifest(self, state: RunState) -> WorkflowManifest:
        from fr.run.steps import resolve_manifest_for_state

        return resolve_manifest_for_state(self.config_root, state)

    def on_origin(self, branch: str) -> bool | None:
        """Whether the origin has *branch*; None when its branches were not asked for."""
        return None if self.origin is None else branch in self.origin


def checkout(root: Path) -> TicketSource:
    """The checkout at *root* as it stands: today's reads. `RunStateError` when it cannot be
    read, as every read of a run refuses."""
    from fr.artifacts.layout import layout_for
    from fr.run.model import RunStateError
    from fr.run.ticket_inputs import cause

    root = Path(root)
    try:
        layout = layout_for(root, read_only=True)
        head = git_answer(root, "rev-parse", "--verify", "HEAD").stdout.strip()
        branch = git_answer(root, "branch", "--show-current").stdout.removesuffix("\n")
    except (GitUnavailableError, SettingsError, OSError) as exc:
        raise RunStateError(f"unreadable checkout or placement: {cause(exc, root)}") from exc
    return TicketSource(root, layout, head, branch, root)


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
    view: PlacementView | None = None,
) -> Iterator[TicketSource]:
    """The run as published: the placement commit *commit* (under `repo`, the branch's own,
    which is *product*) and the product commit *product* of *branch*, copied as bytes into a
    temporary directory that is gone, with all this process remembers of it, after the block.
    Outside `repo` the copy is every part of *feature* and `repo/`, from *view* (quiet's own
    when none is given), and the workflow is read where the checkout *root* reads it; under
    `repo` it is the branch's artifact roots and `.fr/`, which the workflow is read from too. A
    link or a submodule in what is copied refuses, naming it."""
    from fr.artifacts.layout import layout_over
    from fr.placement.view import PlacementView

    root = Path(root)
    with tempfile.TemporaryDirectory(prefix="fr-published-") as tmp:
        top = Path(tmp).resolve()
        try:
            if placement == paths.REPO:
                _copy(root, product, _REPO_COPIED, top)
                layout: Layout = layout_over(top, placement)
                config = top
            else:
                view = view or PlacementView(placement, root, paths.MEMORY_REF, "", root)
                layout = _clean_copy(root, view, commit, feature or "", top)
                config = root
            yield TicketSource(root, layout, product, branch, config, commit, origin)
        finally:
            forget(top)


def _clean_copy(root: Path, view: PlacementView, commit: str, feature: str, top: Path) -> Layout:
    from fr.artifacts.clean_index import REPO_DIR
    from fr.artifacts.clean_layout import clean_over

    there = view.layout(commit)
    dirs = [there.name_of(there.place(part)) for part in there.parts_of(feature)]
    _copy(view.repo, commit, (*dirs, REPO_DIR), top, view.prefix)
    paths.register_source(paths.SnapshotSource(top, view.repo, view.ref or "", view.prefix, commit))
    return clean_over(
        top, view.placement, feature, product=root, pushed=(view.repo, commit),
        pushed_base=view.prefix,
    )  # fmt: skip


def _copy(repo: Path, commit: str, rels: tuple[str, ...], top: Path, base: str = "") -> None:
    """The files below *rels* of the directory *base* at *commit*, byte for byte, at their
    paths below *top*."""
    from fr.artifacts.view import ViewUnreachable, _git_upto, _objects, _sizes, unsafe_path

    prefix = f"{base}/" if base else ""
    listing = _git_upto(repo, ["ls-tree", "-r", "-z", "--end-of-options", commit, "--",
                               *(prefix + rel for rel in rels)], _LISTED)  # fmt: skip
    past = ViewUnreachable(
        f"what {commit[:12]} holds is not copied: it is more than {COPIED_FILES} files and "
        f"directories or {COPIED_BYTES} bytes"
    )
    if listing is None or listing.count(b"\0") > COPIED_FILES:
        raise past
    blobs: dict[str, str] = {}
    folders: set[str] = set()
    for entry in listing.split(b"\0"):
        if not entry:
            continue
        meta, _, raw = entry.partition(b"\t")
        name = raw.decode("utf-8", "surrogateescape")
        mode, kind, sha = meta.decode().split()
        if kind != "blob" or mode not in ("100644", "100755") or unsafe_path(name):
            what = "a submodule" if kind == "commit" else "a link" if mode == "120000" else kind
            raise ViewUnreachable(f"{name} at {commit[:12]} is {what}, not a file")
        if name.count("/") > _DEPTH:
            raise ViewUnreachable(f"a file at {commit[:12]} is more than {_DEPTH} folders deep")
        blobs[name] = sha
        while name := name.rpartition("/")[0]:
            if name in folders:
                break
            folders.add(name)
            if len(folders) + len(blobs) > COPIED_FILES:
                raise past
    sizes = _sizes(repo, sorted(set(blobs.values())))
    if sum(sizes.get(sha, 0) for sha in blobs.values()) > COPIED_BYTES:
        raise past
    found = _objects(repo, list(blobs.values()))
    for (name, sha), got in zip(blobs.items(), found, strict=True):
        if got is None:
            raise ViewUnreachable(f"{name} at {commit[:12]} cannot be read ({sha[:12]})")
        target = top / name.removeprefix(prefix)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(got[2])


@contextmanager
def leaving_no_copy() -> Iterator[None]:
    """Every copy of a placement branch that a layout read in this block makes
    (`fr.placement.unconverted`) is gone after it, with what the process remembers of it. A copy
    that was there before stays."""
    from fr.placement import unconverted

    made: list[Path] = []
    token = unconverted.MADE.set(made)
    try:
        yield
    finally:
        unconverted.MADE.reset(token)
        for top in made:
            unconverted.forget_copy(top)
            forget(top)


def forget(top: Path) -> None:
    """Drop what this process remembers of the copy at *top*: where it came from, the cursors
    read there, and what was read from its features."""
    from fr.artifacts import clean_index
    from fr.placement import merged, own
    from fr.run import model

    paths._SOURCES.pop(top, None)
    for ids in paths._SOURCE_IDS.values():
        for key in [k for k, source in ids.items() if source.root == top]:
            del ids[key]
    _drop(model._OBSERVED, top)
    _drop(clean_index._WRITES, top)
    _drop(clean_index._READ, top)
    _drop(clean_index._SHARED.get() or {}, top)
    _drop(merged._VIEWS, top)
    _drop(own._OWN, top)


def _drop(cache: dict[Any, Any], top: Path) -> None:
    """Every key of *cache* that is a path below *top*, or a tuple that begins with one."""
    for key in [
        k for k in cache if Path(str(k[0] if isinstance(k, tuple) else k)).is_relative_to(top)
    ]:
        del cache[key]
