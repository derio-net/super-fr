"""Whether a new row's origin names something this checkout holds (gh#2264).

`fr acceptance check` judges every row's refs, but nothing between `brainstorm` and CI
runs it, so a step record that adds a row asks here first. Two answers are kept apart: an
origin that is wrong (`invalid`), which refuses the record, and one that could not be read
(`unread`), which never does. The resolvers answer "not found" for both, so a miss counts
as wrong only after `_require_searchable` found every place readable.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from fr.acceptance.model import AcceptanceError
from fr.artifacts.layout import Layout, layout_for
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
    from fr.artifacts.clean_layout import CleanLayout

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


def _judge_logical(ref: str, root: Path, layout: Layout, out: OriginProblems) -> None:
    from fr.acceptance.logical import (
        epic_file,
        parse_logical,
        resolution_problem,
        resolve_logical_at,
    )
    from fr.epic.model import EpicError, parse_epic
    from fr.requirements import RequirementsError, has_requirements, parse_requirements

    logical = parse_logical(ref)
    if logical.kind == "epic" and (epic := epic_file(layout, logical.slug)) is not None:
        try:
            parse_epic(epic.read_text())
        except EpicError as e:
            out.unread.append(f"{ref}: the epic cannot be read ({e})")
            return
    found = resolve_logical_at(ref, root, layout)
    if found is None:
        _require_searchable(ref, layout)
        out.invalid.append(resolution_problem(ref, root, layout) or ref)
        return
    if logical.kind != "spec" or not _REQUIREMENT_LIKE.match(logical.anchor):
        return
    text = found.path.read_text()
    if not has_requirements(text):
        out.unread.append(f"{ref}: the spec has no `## Requirements` list to check it against")
        return
    try:
        held = [r.id for r in parse_requirements(text).items]
    except RequirementsError as e:
        out.unread.append(f"{ref}: the spec's requirements cannot be read ({e})")
        return
    if logical.anchor not in held:
        out.invalid.append(
            f"{ref}: the spec lists no {logical.anchor} (it lists {', '.join(held)})"
        )
