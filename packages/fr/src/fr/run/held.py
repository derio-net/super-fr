"""Where a run's own artifacts are, read from any checkout (spec
2026-12-03-metadata-off-product-branch R1).

Under `repo` they are in the checkout. Under quiet and stealth each feature has a root of its
own, a run is read from checkouts of other features too (`fr gate pass --run` in the base
clone), and the move to quiet filed most specs and many plans apart from the run that wrote
them. So: the run's own root first, then every other one. The root of the feature the caller
works on is no special place for another feature's run.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts import paths

if TYPE_CHECKING:
    from fr.artifacts.layout import Layout
    from fr.journal.model import JournalScope


def _content(path: Path) -> object:
    if path.is_file():
        return path.read_bytes()
    files = (f for f in path.rglob("*") if f.is_file())
    return {f.relative_to(path).as_posix(): f.read_bytes() for f in files}


def held_by_run(
    repo_root: Path,
    branch: str,
    rels: Sequence[str],
    what: str,
    *,
    layout: Layout | None = None,
) -> Path | None:
    """The first of *rels* (paths below an artifact root, live then archived) that the run of
    *branch* has, or None when no root holds one. `AcceptanceError` naming *what* when its own
    root holds none and several others hold different ones: which is the run's cannot be told."""
    from fr.acceptance.model import AcceptanceError
    from fr.artifacts.layout import layout_for

    layout = layout if layout is not None else layout_for(repo_root)

    def held(feature: str | None) -> Path | None:
        each = (layout.emitted(r, feature=feature) for r in rels)
        return next((p for p in each if p.exists()), None)

    if layout.placement == paths.REPO:
        return held(None)
    ids = [f.id for f in layout.features()]
    own = layout.feature_of_branch(branch)
    if own in ids and (found := held(own)) is not None:
        return found
    others = [(fid, f) for fid in ids if (f := held(fid)) is not None]
    if others and any(_content(f) != _content(others[0][1]) for _, f in others[1:]):
        raise AcceptanceError(  # features, never paths: a PR body can carry this message
            f"{what} is held by more than one feature, with different contents: "
            + ", ".join(name for name, _ in others)
        )
    return others[0][1] if others else None


def journals_of_run(
    repo_root: Path,
    branch: str,
    scope: JournalScope,
    slug: str,
    beside: Path,
    *,
    carried_known: bool,
    in_ledger: bool,
    layout: Layout | None = None,
) -> list[Path]:
    """The journal files (the *scope* journal *slug*, live then archived) that record what
    happened to the artifact at *beside* for the run of *branch*, the frozen roots before the
    ledger: in the root that holds *beside*, in the run's own root, then, with *in_ledger*, in
    the run's own ledger. With
    *carried_known* (inside a gate's stage) the root holding *beside* is left out when it is
    another feature's: only the run's own root says which entries the PR carried."""
    from fr.artifacts.layout import layout_for
    from fr.journal.model import journal_kinds
    from fr.settings import SettingsError

    layout = layout if layout is not None else layout_for(repo_root)
    active, archived = journal_kinds(scope)
    if layout.placement == paths.REPO:
        roots, ledger = [layout.emitted("")], None
    else:
        every = [f.root for f in layout.features()]
        fid = layout.feature_of_branch(branch)
        own = [f.root for f in layout.features() if f.id == fid]
        home = [] if carried_known else [r for r in every if beside.is_relative_to(r)]
        roots = [*home, *own]  # a moved copy is the older one, and the last entry wins
        ledger = None
        if in_ledger:
            if fid is None:
                raise SettingsError(f"{branch!r} is not a feature id")
            ledger = layout.after_merge(fid, active, slug)

    def inside(root: Path, kind: str) -> Path:
        return root / layout.rel(kind, slug)

    found = [
        next((p for p in (inside(r, active), inside(r, archived)) if p.is_file()), None)
        for r in roots
    ]
    if ledger is not None:
        found.append(ledger)
    return [p for p in dict.fromkeys(found) if p is not None and p.is_file()]
