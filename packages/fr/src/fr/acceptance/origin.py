"""Whether a new row's origin names something this checkout holds (gh#2264).

`fr acceptance check` judges every row's refs, but nothing between `brainstorm` and CI
runs it, so a step record that adds a row asks here first. Two answers are kept apart: an
origin that is wrong (`invalid`), which refuses the record, and one that could not be read
(`unread`), which never does.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from fr.acceptance.model import AcceptanceError, same_repo, split_ref
from fr.artifacts.layout import Layout, layout_for

_REQUIREMENT_RE = re.compile(r"^R[1-9][0-9]*[a-z]?$")


@dataclass
class OriginProblems:
    invalid: list[str] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)


def origin_problems(origins: Iterable[str], root: Path, own_repo: str) -> OriginProblems:
    """What is wrong with *origins* in the checkout at *root* (repo name *own_repo*).

    A logical ref resolves by `fr.acceptance.logical`'s rules, and a path ref of this repo
    must exist. A `spec:<slug>#R<n>` must also name a requirement the spec lists: `check`
    does not ask that, because a merged row may cite a spec that was edited since. A ref to
    another repo is not judged here."""
    from fr.acceptance.check import CheckResult, _resolve_ref
    from fr.acceptance.logical import is_logical
    from fr.settings import SettingsError

    out = OriginProblems()
    layout: Layout | None = None
    for ref in dict.fromkeys(origins):
        try:
            if not is_logical(ref):
                repo, path, _ = split_ref(ref)
                if same_repo(repo, own_repo):
                    result = CheckResult()
                    _resolve_ref("", f"{repo}:{path}", root, result)
                    if result.errors:
                        out.invalid.append(f"{ref}: no such path in this repo")
                continue
            if layout is None:
                layout = layout_for(root, read_only=True)
            _judge_logical(ref, root, layout, out)
        except (AcceptanceError, SettingsError, OSError, UnicodeDecodeError) as e:
            out.unread.append(f"{ref}: {e}")
    return out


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
        out.invalid.append(resolution_problem(ref, root, layout) or ref)
        return
    if logical.kind != "spec" or not _REQUIREMENT_RE.match(logical.anchor):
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
            f"{ref}: the spec lists no {logical.anchor} (it lists {', '.join(held) or 'none'})"
        )
