"""Whether a new row's origin names something this checkout holds (gh#2264).

`fr acceptance check` judges every row's refs, but nothing between `brainstorm` and CI
runs it, so a step record that adds a row asks here first. Two answers are kept apart: an
origin that is wrong (`invalid`), which refuses the record, and one that could not be read
(`unread`), which never does. The resolvers answer "not found" for both, so a miss counts
as wrong only after `_require_searchable` found every place readable and `_require_pulled`
found nothing on the fetched branch that this checkout lacks.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from fr.acceptance.logical import LogicalRef
from fr.acceptance.model import AcceptanceError
from fr.artifacts.clean_layout import CleanLayout
from fr.artifacts.layout import Layout, layout_for
from fr.requirements import requirement_order
from fr.settings import SettingsError

_REQUIREMENT_LIKE = re.compile(r"^[Rr]\d")
"""An anchor meant as a requirement, however it is misspelled (`r9`, `R09`, `R1,R2`)."""


@dataclass
class OriginProblems:
    invalid: list[str] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)


def origin_problems(origins: Iterable[str], root: Path) -> OriginProblems:
    """What is wrong with the logical refs (`spec:`, `plan:`, `epic:`) of *origins* in the
    checkout at *root*, by `fr.acceptance.logical`'s rules. A `spec:<slug>#R<n>` must also
    name a requirement the spec lists: `check` does not ask that, because a merged row may
    cite a spec that was edited since. A path ref is left to `check`: a writer already stores
    a spec's or a plan's path as a logical ref, and any other file may be one that this step
    writes, or one kept outside the checkout."""
    from fr.acceptance.logical import is_logical

    out = OriginProblems()
    layout: Layout | None = None
    for ref in dict.fromkeys(origins):
        if not is_logical(ref):
            continue
        try:
            if layout is None:
                layout = layout_for(root, read_only=True)
            _judge_logical(ref, root, layout, out)
        except (AcceptanceError, SettingsError, OSError, UnicodeDecodeError) as e:
            out.unread.append(f"{ref}: {e}")
    return out


def _require_absent(path: Path) -> None:
    """Raise the `OSError` that hides *path*; return when it is there or truly is not."""
    try:
        os.stat(path)
    except FileNotFoundError, NotADirectoryError:
        return


def _raise(error: OSError) -> None:
    raise error


def _require_searchable(ref: str, layout: Layout) -> None:
    """Raise when a place *ref* could be in cannot be read, so "not found" is not known."""
    from fr.acceptance.logical import candidates, parse_logical

    if layout.archives:
        for rel in candidates(parse_logical(ref)):
            _require_absent(layout.root / rel)
        return
    for top in {layout.features_dir, layout.epic_root}:
        if top.is_dir():
            for _ in os.walk(top, onerror=_raise):
                pass
    if isinstance(layout, CleanLayout) and (broken := layout.problems()):
        # A feature whose own file is broken may be the one *ref* names by an old id.
        first = next(iter(broken.values()))
        raise SettingsError(f"it may be in a feature fr cannot read ({first[0]})")


def _anchors(kind: str, text: str) -> set[str]:
    """The ids an origin may name inside the artifact *text*. Raises `SettingsError` when they
    cannot be read, or when a spec lists none to compare with."""
    from fr.epic.model import EpicError, parse_epic
    from fr.requirements import RequirementsError, parse_requirements

    try:
        if kind == "epic":
            epic = parse_epic(text)
            return {d.id for d in epic.decisions} | {s.id for s in epic.sub_features}
        return {r.id for r in parse_requirements(text).items}
    except (EpicError, RequirementsError) as e:
        raise SettingsError(f"the {kind} cannot be read for it ({e})") from e


def _fetched_texts(logical: LogicalRef, root: Path, layout: Layout) -> list[str]:
    """The files of what *logical* names on the branch last fetched: the placement's, or the
    default branch under `repo`, where a repo with no remote has none."""
    from fr.acceptance.logical import candidate_ids
    from fr.artifacts.view import ViewUnreachable, view_for
    from fr.placement.own import fetched

    view = view_for(root)
    if logical.kind == "epic" and not layout.archives:
        return [t for slug, t in view.epics().items() if slug == logical.slug]
    if layout.archives:
        try:
            return [
                text
                for kind, name in candidate_ids(logical)
                for key, text in view.every(kind, problems=[]).get("", {}).items()
                if key == f"{name}.md" or key.startswith(f"{name}/")
            ]
        except ViewUnreachable:
            return []
    assert isinstance(layout, CleanLayout)  # noqa: S101 — the only layout outside `repo`
    there = fetched(root, layout.placement, layout.top)
    if there is None:
        return []
    try:
        path = there.path(logical.kind, logical.slug)
    except SettingsError:
        return []  # no feature there has it either
    home, named = there.home_of(path), there.id_of(path)
    if home is None or named is None:
        return []
    files = view.every(logical.kind, problems=[]).get(home.feature, {})
    return [t for k, t in files.items() if k == f"{named[1]}.md" or k.startswith(f"{named[1]}/")]


def _require_pulled(logical: LogicalRef, root: Path, layout: Layout, *, anchored: bool) -> None:
    """Raise when the fetched branch holds what this checkout does not: the origin is right,
    and the checkout is behind."""
    texts = _fetched_texts(logical, root, layout)
    if texts and (not anchored or logical.anchor in _anchors(logical.kind, texts[0])):
        how = "merge the default branch" if layout.archives else "run `fr push`, which takes it up"
        raise SettingsError(f"it is on the fetched branch and not in this checkout: {how}")


def _judge_logical(ref: str, root: Path, layout: Layout, out: OriginProblems) -> None:
    from fr.acceptance.logical import (
        epic_file,
        parse_logical,
        resolution_problem,
        resolve_logical_at,
    )

    logical = parse_logical(ref)
    anchored = logical.kind == "spec" and bool(_REQUIREMENT_LIKE.match(logical.anchor))
    if logical.kind == "epic":
        anchored = bool(logical.anchor)
        if (epic := epic_file(layout, logical.slug)) is not None:
            _anchors("epic", epic.read_text())
    found = resolve_logical_at(ref, root, layout)
    if found is None:
        problem = resolution_problem(ref, root, layout) or ref
        _require_searchable(ref, layout)
    else:
        if not anchored or logical.anchor in (held := _anchors("spec", found.path.read_text())):
            return
        listed = ", ".join(sorted(held, key=requirement_order))
        problem = f"{ref}: the spec lists no {logical.anchor} (it lists {listed})"
    _require_pulled(logical, root, layout, anchored=anchored)
    out.invalid.append(problem)
