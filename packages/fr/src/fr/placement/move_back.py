"""The way out of the clean layout: where the files of a feature are in the `repo` placement
(spec 2026-12-12-fr-branch-layout R22).

`placed` is the one inverse. `fr placement move --to repo` asks it of every feature that merged,
`--run <id> --to repo` and `fr placement migrate-branch` of one. A file is called as it was
before a conversion or a move: `feature.yaml` keeps the old names (`formerly`). What never had
another name is called by the id of its feature, its plan, its run or its debug journal.

An archived artifact normally returns at its live path. Zero-based plans keep their
archive paths in `formerly.paths`: they would not be valid live plans.

What the `repo` placement has no place for is refused by name, never dropped: what was recorded
after a feature merged, a file no reader knows, and two files for one place.

Pure of the CLI: no `typer`, no console. It writes nothing.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from fr.artifacts import clean_names, paths
from fr.artifacts.clean_index import (
    AFTER,
    FORMERLY_FILE,
    LEGACY_FILE,
    MERGED_FILE,
    REPO_DIR,
    one_reading,
)
from fr.artifacts.clean_layout import CleanLayout, clean_over, file_role
from fr.artifacts.feature_kind import FeatureFile, Formerly, RepoFormerly
from fr.artifacts.layout import FEATURE_FILE, repo_rel
from fr.placement import forms, unconverted
from fr.placement.move_git import File, MoveError, _files, refuse_foreign

_LEGACY: Final = repo_rel("acceptance-fragment", "legacy")


@dataclass
class Back:
    """What goes into the product, at its path there."""

    files: dict[str, File] = field(default_factory=dict)
    of: dict[str, str] = field(default_factory=dict)
    """That path -> the file of the placement branch."""
    features: list[str] = field(default_factory=list)
    left: list[str] = field(default_factory=list)
    """The features of live branches, which stay."""

    def add(self, rel: str, content: File, source: str) -> None:
        if rel in self.files and self.files[rel] != content:
            raise MoveError(
                f"fr placement move: refused: {forms.plain(self.of[rel])} and "
                f"{forms.plain(source)} would both be {forms.plain(rel)} in the product, which "
                "has one file there; nothing was written"
            )
        self.files[rel], self.of[rel] = content, source


def placed(fid: str, kept: Formerly | None, rels: Iterable[str]) -> dict[str, str]:
    """Each file of the feature *fid*, below its directory -> its path in the product; not what
    fr keeps about a feature (`feature.yaml`, its merge records). *kept* is what it was called
    before. `MoveError` for a file that has no place there."""
    found_id = clean_names.split_id(fid)
    month = found_id[0] if found_id is not None else ""
    old = {now: was for was, now in (kept.paths if kept is not None else {}).items()}
    out: dict[str, str] = {}
    recorded: list[str] = []
    unknown: list[str] = []
    for rel in sorted(rels):
        if rel in (FEATURE_FILE, f"{AFTER}/{MERGED_FILE}"):
            continue
        if rel.startswith(f"{AFTER}/"):
            recorded.append(rel)
        elif rel in old:
            out[rel] = paths.from_old_root(old[rel]) or old[rel]
        elif (found := _named(fid, month, rel, kept)) is not None:
            out[rel] = found
        else:
            unknown.append(rel)
    if recorded:
        raise MoveError(
            f"fr placement move: refused: {forms.plain(fid)} has records made after its merge "
            f"({forms.few(recorded)}), and the repo placement has no place for them, so they "
            "would be lost. A way back is not supported once there are any; nothing was written"
        )
    if unknown:
        raise MoveError(
            f"fr placement move: refused: {forms.few(unknown)} of {forms.plain(fid)} is no "
            "artifact of fr, so it has no place in the product; remove it there and retry "
            "(nothing was written)"
        )
    return out


def _named(fid: str, month: str, rel: str, kept: Formerly | None) -> str | None:
    """The path in the product of *rel*, by the name that its artifact had or has."""
    parts = rel.split("/")
    role = file_role(fid, month, parts)
    if role is None:
        return None
    kind, name, inside = role
    folder = parts[1].removesuffix(".md") if kind == "journal-debug" else (parts + [""])[1]
    if kind == "evidence":
        return f"{paths.KIND_DIRS['acceptance']}/{rel}"
    if kind in ("spec", "journal-specs", "acceptance-fragment"):
        name = kept.spec if kept is not None and kept.spec is not None else fid
        name += "-design" if kind == "spec" else ""
    elif kind == "change":
        name = kept.features[0] if kept is not None and kept.features else fid
    elif kept is not None:
        group = kept.plans if parts[0] == "plans" else kept.runs if parts[0] == "runs" else (
            kept.debug)  # fmt: skip
        name = group.get(folder, name)
    path = repo_rel(kind, name)
    return f"{path}/{inside}" if inside else path


def _readable(layout: CleanLayout, fid: str) -> FeatureFile:
    """The `feature.yaml` of *fid*, refused by name when it cannot be read: whether the feature
    merged, and what its files were called, is told there."""
    entry = layout.index.entries.get(fid)
    if entry is None or entry.file is None:
        why = "; ".join(entry.problems) if entry is not None else "it is not there"
        where = f"{layout.name_of(layout.place(fid))}/{FEATURE_FILE}"
        raise MoveError(
            f"fr placement move: refused: {forms.plain(where)} cannot be read: "
            f"{forms.plain(why)}. Put it right on the placement branch and retry (nothing was "
            "written)"
        )
    return entry.file


def feature_files(
    layout: CleanLayout, fid: str, files: Mapping[str, File], into: Back | None = None
) -> Back:
    """*files* of the feature *fid* of *layout*, keyed below its directory, as the product has
    them. Only what is fr's to copy: whoever can push to the placement branch could otherwise
    plant a file here."""
    back = Back() if into is None else into
    kept = _readable(layout, fid)
    at = layout.name_of(layout.place(fid))
    found = placed(fid, kept.formerly, files)
    refuse_foreign(found.values(), f"{at}/")
    for rel, path in found.items():
        back.add(path, files[rel], f"{at}/{rel}")
    back.features.append(fid)
    return back


def files_at(checkout: Path, commit: str, directory: str) -> dict[str, File]:
    """The files below *directory* at *commit*: from git, never a working tree, where a link
    could lead anywhere."""
    prefix = f"{directory}/"
    return {p.removeprefix(prefix): v for p, v in _files(checkout, commit, prefix).items()}


# --- the whole branch ---------------------------------------------------------------------------


def reading(repo: Path, tip: str, base: str, product: Path, placement: str) -> CleanLayout:
    """The placement branch at the commit *tip*, refused in the old layout: the way out of that
    one is its conversion."""
    found = unconverted.forms_at(repo, tip, base)
    if found.old:
        raise MoveError(
            f"fr placement move: refused: the {placement} placement's branch holds features in "
            f"the old layout ({forms.few(found.old)}): convert it first (`fr placement convert`), "
            "then move; nothing was written"
        )
    copy = unconverted._copy(repo, tip, base, tip)
    return clean_over(copy, placement, product=product)


def whole(repo: Path, tip: str, product: Path, placement: str = paths.QUIET) -> Back:
    """Every feature of the branch at *tip* that has no branch of its own any more, as the
    product has it: one that merged as it was at its merge, a spec nobody started as it is.
    A feature that a branch is still working on stays, in `left`."""
    from fr.placement.merged import merged_features

    layout = reading(repo, tip, "", product, placement)
    back = Back()
    with one_reading():
        refuse_unmovable(layout, "repo")
        view = merged_features(layout, product)
        merged = {f.feature: f for f in view.features}
        spec = layout.frozen_commits(view.features, "spec")
        rows = layout.frozen_commits(layout.rows_merged(view).features, "acceptance-fragment")
        for fid, entry in layout.index.entries.items():
            _readable(layout, fid)
            if fid not in merged:
                if is_live(layout, fid):
                    back.left.append(fid)
                    continue
                at = stood = tip
            else:
                sha, why = spec[fid]
                if sha is None:
                    raise MoveError(f"fr placement move: {forms.plain(why or fid)}: nothing was "
                                    "written")  # fmt: skip
                at, stood = sha, rows.get(fid, (sha, None))[0] or sha
            prefix = f"{layout.name_of(layout.place(fid))}/"
            files = {p.removeprefix(prefix): v for p, v in _files(repo, at, prefix).items()}
            files |= {r: ("100644", b"") for r in layout.index.files_of(entry)
                      if r.startswith(f"{AFTER}/")}  # fmt: skip
            name = layout.rel("acceptance-fragment", fid).rpartition("/")[2]
            if stood != at:
                had = _files(repo, stood, f"{prefix}{name}")
                files |= {name: v for p, v in had.items() if p == f"{prefix}{name}"}
            feature_files(layout, fid, files, back)
        _shared(layout.index.repo_formerly, _files(repo, tip, f"{REPO_DIR}/"), back)
    return back


def _shared(kept: RepoFormerly | None, files: Mapping[str, File], back: Back) -> None:
    """What belongs to no feature, at the path it had."""
    old = {now: was for was, now in (kept.paths if kept is not None else {}).items()}
    lost: list[str] = []
    for path, content in sorted(files.items()):
        rel = path.removeprefix(f"{REPO_DIR}/")
        if rel == FORMERLY_FILE.rpartition("/")[2]:
            continue
        if rel == LEGACY_FILE:
            back.add(_LEGACY, content, path)
        elif rel in old and paths.placement_bound(old[rel]):
            back.add(paths.from_old_root(old[rel]) or old[rel], content, path)
        else:
            lost.append(path)
    refuse_foreign(back.files, f"{REPO_DIR}/")
    if lost:
        raise MoveError(
            f"fr placement move: refused: {forms.few(lost)} has no place in the product, so it "
            "would be lost; nothing was written"
        )


def is_live(layout: CleanLayout, fid: str) -> bool:
    """Whether the unmerged feature *fid* is some branch's: a spec nobody started is nobody's,
    and no branch will carry it."""
    entry = layout.index.entries[fid]
    return entry.file is None or bool(entry.file.branch or entry.file.base or entry.file.heads)


def refuse_unmovable(layout: CleanLayout, to: str) -> None:
    """Refuse while the branch holds an epic (review p2-r1 of spec 2026-12-09-epics-off-repo): a
    move out of quiet carries features, so every epic, its journal and its closed record would
    be left behind, read by no placement."""
    held = [layout.name_of(p) for kind in ("epic", "journal-epics")
            for p in layout.held(kind).values()]  # fmt: skip
    if held:
        raise MoveError(
            f"fr placement move: refused: the {layout.placement} placement's branch holds an "
            f"epic root ({forms.few(held)}); a move out of {layout.placement} carries features "
            f"only, so the {to} placement would drop it (nothing was written)"
        )


__all__ = ["Back", "feature_files", "is_live", "files_at", "placed", "reading", "refuse_unmovable",
           "whole"]  # fmt: skip
