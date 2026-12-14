"""The old layout of a quiet or stealth branch, as fr 9.2 wrote it (spec
2026-12-12-fr-branch-layout R13, R19, section E).

`features/<branch slug>/docs/fr/...` with `OWNER`, `BASE`, `HEADS` and `merged.yaml` beside it,
and what was recorded after a merge in `ledger/<branch slug>/`. No reader asks for it: a branch
that still has it is read through its conversion (`fr.placement.unconverted`), and a writer
refuses it. It is here for

- `fr placement move`, `migrate-branch` and `--run`, which still make it, until they write the
  clean layout themselves;
- the plan journal that `fr ops` goes on with on a branch nobody converted yet, R19's one
  exception (`fr.ops.placement_writes`).

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from fr.artifacts import paths
from fr.artifacts.bookkeeping import MERGE_RECORDS, Bookkeeping, bookkeeping_in, shown_item
from fr.artifacts.layout import MERGED, held_in, repo_rel

LEDGER_DIR: Final = paths.LEDGER_DIR


def _checked(fid: str) -> str:
    """*fid*, refused when it is not one path segment: it may come from the placement branch,
    which others can push."""
    from fr.artifacts.view import unsafe_path
    from fr.settings import SettingsError

    if not fid or "/" in fid or "\0" in fid or unsafe_path(fid):
        raise SettingsError(f"{fid!r} is not a feature id")
    return fid


def shown_name(feature: str, name: str = "", *, recorded: bool = False) -> str:
    """How a message names a file of *feature*, or what was recorded about it."""
    top = LEDGER_DIR if recorded else paths.FEATURES_DIR
    return f"{top}/{feature}/{name}".rstrip("/")


def shown_owner(feature: str) -> str:
    """How a message names the file that says whose *feature* is."""
    return shown_name(feature, shown_item("owner"))


@dataclass(frozen=True)
class OldFeature:
    """One feature of a quiet branch in the old layout, for `fr.placement.merged` to judge."""

    id: str
    root: Path

    @property
    def _book(self) -> Bookkeeping:
        return bookkeeping_in(self.root)

    @property
    def branch(self) -> str | None:
        text = self._book.branch_text
        return text if text is not None and paths.unsafe_branch(text) is None else None

    @property
    def base(self) -> str | None:
        return self._book.base

    @property
    def heads(self) -> Sequence[str]:
        return self._book.heads

    @property
    def records(self) -> str | None:
        file = self._book.merge_records
        return file.read_text(encoding="utf-8") if file.is_file() else None

    @property
    def stamp(self) -> object:
        return self._book.stamp


@dataclass(frozen=True)
class OldLayout:
    """The places below *root*, the placement's root, in the old layout."""

    root: Path
    own: str | None = None

    @classmethod
    def of_branch(cls, root: Path, branch: str) -> OldLayout:
        return cls(root, paths.checked_feature_id(branch))

    @property
    def epic_root(self) -> Path:
        return self.root / paths.EPIC_ROOT_DIR

    def feature(self, fid: str) -> Path:
        """`features/<fid>`, refused when it resolves out of the features directory: a symlink
        pushed to the placement branch must not take a read or a write elsewhere."""
        from fr.settings import SettingsError

        features = self.root / paths.FEATURES_DIR
        found = features / _checked(fid)
        if not found.resolve().is_relative_to(features.resolve()):
            raise SettingsError(f"{fid!r} is a link outside the features directory")
        return found

    def emitted(self, rel: str, *, feature: str | None = None) -> Path:
        fid = feature if feature is not None else self.own
        return (self.feature(fid) if fid is not None else self.root) / rel

    def path(self, kind: str, name: str = "", *, feature: str | None = None) -> Path:
        rel = repo_rel(kind, name)
        if kind in paths.EPIC_KINDS:
            return self.epic_root / rel
        return self.emitted(rel, feature=feature)

    def held(self, kind: str, *, feature: str | None = None) -> dict[str, Path]:
        return held_in(self.path(kind, feature=feature), kind)

    placement = paths.QUIET
    """Where `features` is asked: a move from quiet."""

    def features(self) -> tuple[OldFeature, ...]:
        """Every feature there, by name; a link out of the features directory is refused."""
        top = self.root / paths.FEATURES_DIR
        names = sorted(p.name for p in top.iterdir() if p.is_dir()) if top.is_dir() else []
        return tuple(OldFeature(n, self.feature(n)) for n in names)

    def after_merge(self, feature: str, kind: str) -> Path:
        assert kind == MERGED  # noqa: S101 — the one kind a move asks for
        return self.bookkeeping(feature).merge_records

    def record_dir(self, feature: str) -> Path:
        return self.root / LEDGER_DIR / _checked(feature)

    def bookkeeping(self, feature: str) -> Bookkeeping:
        return bookkeeping_in(self.feature(feature))

    def feature_for_branch(self, branch: str) -> str:
        return paths.checked_feature_id(branch)

    def name_of(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()


@dataclass(frozen=True)
class OldNames:
    """Names in the tree of a placement's ref, relative to its top. *base* is the directory
    the placement's root is at there."""

    base: str = ""

    def _at(self, rel: str) -> str:
        return f"{self.base}/{rel}" if self.base else rel

    @property
    def features(self) -> str:
        return self._at(paths.FEATURES_DIR)

    @property
    def ledgers(self) -> str:
        return self._at(LEDGER_DIR)

    @property
    def epics(self) -> str:
        return self._at(paths.EPIC_ROOT_DIR)

    def feature(self, fid: str) -> str:
        return f"{self.features}/{fid}"

    def ledger(self, fid: str) -> str:
        return f"{self.ledgers}/{fid}"

    def owner_file(self, fid: str) -> str:
        """The file that names the branch of the feature *fid*."""
        return f"{self.feature(fid)}/{shown_item('owner')}"

    def merge_records(self, entry: str) -> str:
        """The file of the merge records of *entry*, a feature's own name in the tree."""
        return f"{entry}/{MERGE_RECORDS}"

    def by_branch(self, branch: str) -> str:
        return self.feature(paths.checked_feature_id(branch))


def refuse_beside_clean(checkout: Path, commit: str, base: str = "") -> None:
    """`SettingsError` when the placement's root (*base*) holds a feature in the clean layout
    at *commit*: what still writes the old one would leave the branch in both."""
    from fr.placement.forms import CLEAN, EMPTY, OLD
    from fr.placement.unconverted import commit_of, forms_at
    from fr.settings import SettingsError

    found = commit_of(checkout, commit)
    form = forms_at(checkout, found, base).form if found else EMPTY
    if form not in (EMPTY, OLD):
        held = "already in the clean layout" if form == CLEAN else "in both layouts"
        raise SettingsError(
            f"the placement branch is {held}, and this command still handles only the "
            "old one: nothing was written"
        )


__all__ = ["OldLayout", "OldNames", "refuse_beside_clean", "shown_name", "shown_owner"]
