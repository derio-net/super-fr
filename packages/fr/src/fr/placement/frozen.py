"""What a merged feature's directory holds stays as it was at its merge, but below
`after-merge/` (spec 2026-12-12-fr-branch-layout R5). `refuse` is the one guard of whoever
writes, asked where fr commits (`fr.artifacts.commit`) and, so that nothing is done first, where
a run's cursor is loaded to be written; `changed` finds what got past it.

Pure of the CLI: no `typer`, no console, no `fr.commands`.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Final

from fr.artifacts.clean_index import AFTER
from fr.artifacts.clean_layout import CleanLayout
from fr.artifacts.view import ViewUnreachable, _Trees
from fr.settings import SettingsError

ROWS: Final = "acceptance.yaml"


class MergedFeatureError(SettingsError):
    """A write to the frozen part of a merged feature: nothing was written."""


def refuse(product: Path, files: Iterable[Path]) -> None:
    """`MergedFeatureError` when one of *files*, which the checkout *product* is about to write
    or commit, is of a feature known to have merged and not below its `after-merge/`. What git
    and the records alone can tell decides, as for a journal."""
    from fr.artifacts.layout import layout_for
    from fr.artifacts.paths import outside_repo
    from fr.placement.ledger import known_merged

    if outside_repo(product) is None:
        return
    layout = layout_for(product, read_only=True)
    if not isinstance(layout, CleanLayout):
        return
    asked: dict[str, Path] = {}
    for file in files:
        home = layout.home_of(file)
        if home is not None and not home.after_merge and home.feature in layout.index.entries:
            asked.setdefault(home.feature, file)
    for fid, file in asked.items():
        if known_merged(product, fid):
            raise MergedFeatureError(
                f"{fid} has merged, and {layout.name_of(file)} is part of what merged: nothing was "
                "written. Only what is recorded after a merge (a Test Plan outcome, an op, a walk, "
                "usage, a journal entry) goes in, in after-merge/; new work is a feature of its "
                "own, on a branch that starts from the merge"
            )


def changed(layout: CleanLayout, product: Path) -> dict[str, tuple[list[str], bool]]:
    """Feature id -> the files of each merged feature that are not as they were at its merge
    (changed, gone or new since) and False, or why that cannot be told and True; only features
    with something to say. The files are the placement branch's, read in as many processes for
    one feature as for all. The rows froze where they merged, which is not always the feature's
    own merge."""
    from fr.placement.merged import merged_features

    features = [f for f in merged_features(layout, product).features if f.sha]
    features = [f for f in features if f.feature in layout.index.entries]
    if not features:
        return {}
    repo, tip, base = layout._commit()
    at = layout.frozen_commits(features, "spec")
    rows = layout.frozen_commits(features, "acceptance-fragment")
    trees = _Trees(repo)
    rel = {
        f.feature: f"{base}/{layout.name_of(layout.place(f.feature))}".lstrip("/") for f in features
    }
    roots = {
        fid: tuple(f"{sha}:{path}" for sha in (tip, at[fid][0], rows[fid][0] or at[fid][0]) if sha)
        for fid, path in rel.items()
    }
    trees.load(name for names in roots.values() for name in names)
    out: dict[str, tuple[list[str], bool]] = {}
    late: list[str] = []
    for fid, names in roots.items():
        sha, why = at[fid]
        if sha is None:
            out[fid] = [why or "its files at its merge are not known"], True
            continue
        now, then, stood = names
        try:
            found = _differ(trees, now, then)
            if ROWS in found or now != stood:
                found.discard(ROWS)
                if _blob(trees, now, ROWS) != _blob(trees, stood, ROWS):
                    found.add(ROWS)
        except ViewUnreachable as e:
            out[fid] = [str(e)], True
            continue
        if found:
            out[fid] = sorted(found), False
        if ROWS in found and _blob(trees, stood, ROWS) is None:
            late.append(fid)
    for fid in _as_converted(layout, late):
        out[fid][0].remove(ROWS)
        if not out[fid][0]:
            del out[fid]
    return out


def _as_converted(layout: CleanLayout, features: list[str]) -> list[str]:
    """Those of *features* that a conversion made and whose rows came after the merge, in the
    one version there has been since: an old branch may hold rows written down for a feature
    long after it merged."""
    entries = layout.index.entries
    asked = [f for f in features if (file := entries[f].file) is not None and file.formerly]
    if not asked:
        return []
    held = layout.versions(asked, "acceptance-fragment")
    return [f for f in asked if all(len(texts) == 1 for texts in held.get(f, {}).values())]


def _blob(trees: _Trees, root: str, name: str) -> str | None:
    return next((oid for n, oid, _ in trees.entries(root) if n == name), None)


def _differ(trees: _Trees, now: str, then: str) -> set[str]:
    """The files that the trees *now* and *then* do not both hold with the same content, less
    what was recorded after the merge."""
    out: set[str] = set()
    level = [("", now, then)]
    while level:
        trees.load(name for _, a, b in level for name in (a, b) if name)
        below: list[tuple[str, str, str]] = []
        for prefix, a, b in level:
            one, two = (
                {n: (oid, d) for n, oid, d in trees.entries(t)} if t else {} for t in (a, b)
            )
            for name in one.keys() | two.keys():
                if one.get(name) == two.get(name) or (not prefix and name == AFTER):
                    continue
                sides = [s.get(name) for s in (one, two)]
                if any(side is not None and not side[1] for side in sides):
                    out.add(f"{prefix}{name}")
                dirs = [side[0] if side is not None and side[1] else "" for side in sides]
                if any(dirs):
                    below.append((f"{prefix}{name}/", dirs[0], dirs[1]))
        level = below
    return out


__all__ = ["MergedFeatureError", "changed", "refuse"]
