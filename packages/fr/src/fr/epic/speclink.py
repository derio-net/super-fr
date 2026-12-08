"""The spec's one link to an epic: `epic: <slug>#S<n>` in its front matter (spec
2026-11-29-epics-architect R9).

The link is stored once, in the spec; the epic names no spec, because a spec's dated slug
does not exist when the epic is written. `specs_naming` finds a sub-feature's spec by
scanning live and archived specs for the key. An archived spec is read, never given the key.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from fr.acceptance.logical import feature_roots_of
from fr.artifacts import paths
from fr.epic.model import EpicError

KEY = "epic"
_FRONT_MATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
_VALUE_RE = re.compile(r"^(?P<slug>[^/:#\s]+)#(?P<sub>S[1-9]\d*)$")


@dataclass(frozen=True)
class SpecLink:
    """One spec that names a sub-feature of an epic."""

    path: Path
    epic: str
    sub_feature: str
    archived: bool


def spec_epic(path: Path) -> tuple[str, str] | None:
    """`(epic slug, sub-feature id)` the spec at *path* names, `None` without the key.

    Raises `EpicError` when the key is present and is not `<slug>#S<n>`."""
    m = _FRONT_MATTER_RE.match(path.read_text())
    if m is None:
        return None
    try:
        data: Any = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return None  # the spec's own validator reports its front matter
    if not isinstance(data, dict) or KEY not in data:
        return None
    value = data[KEY]
    found = _VALUE_RE.match(value) if isinstance(value, str) else None
    if found is None:
        raise EpicError(f"{path.name}: `epic: {value}` must be `<epic slug>#S<n>`")
    return found.group("slug"), found.group("sub")


def _specs(root: Path) -> list[tuple[Path, bool]]:
    found: list[tuple[Path, bool]] = []
    for feature_root in feature_roots_of(root):
        for kind, archived in (("spec", False), ("spec-archived", True)):
            directory = feature_root / paths.KIND_DIRS[kind]
            if directory.is_dir():
                found.extend((p, archived) for p in sorted(directory.glob("*.md")))
    return found


def spec_links(root: Path) -> list[SpecLink]:
    """Every live and archived spec that names an epic, whichever epic. A spec whose key is
    malformed names no epic (`malformed_keys` lists it)."""
    links: list[SpecLink] = []
    for path, archived in _specs(root):
        try:
            named = spec_epic(path)
        except EpicError:
            continue
        if named is not None:
            links.append(SpecLink(path, named[0], named[1], archived))
    return links


def specs_naming(root: Path, slug: str) -> list[SpecLink]:
    """Every live and archived spec whose key names epic *slug*."""
    return [link for link in spec_links(root) if link.epic == slug]


def malformed_keys(root: Path) -> list[tuple[Path, str]]:
    """Every spec whose `epic:` key is present and malformed, with the reason."""
    bad: list[tuple[Path, str]] = []
    for path, _ in _specs(root):
        try:
            spec_epic(path)
        except EpicError as e:
            bad.append((path, str(e)))
    return bad
