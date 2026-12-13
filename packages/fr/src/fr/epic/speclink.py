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

from fr.artifacts import paths
from fr.artifacts.layout import layout_for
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
    """Every live and archived spec, with whether it is archived. Under quiet and stealth
    a live spec whose feature root is closed out is archived too (R9)."""
    found: list[tuple[Path, bool]] = []
    closed_out = _ClosedOut(root) if paths.outside_repo(root) is not None else None
    layout = layout_for(Path(root), read_only=True)
    for feature in layout.features():
        for kind, archived in (("spec", False), ("spec-archived", True)):
            directory = layout.path(kind, feature=feature.id)
            if not directory.is_dir():
                continue
            specs = sorted(directory.glob("*.md"))
            if specs and not archived and closed_out is not None:
                archived = closed_out(feature.root, feature.id)
            found.extend((p, archived) for p in specs)
    return found


class _ClosedOut:
    """Whether a feature root under quiet or stealth is closed out (spec
    2026-12-09-epics-off-repo R9): its `merged.yaml` holds a record with `closeout: true`,
    read at the placement branch's fetched ref and in the placement worktree. A copy that
    does not parse, or a ref that cannot be read, raises `EpicError` naming it: unreadable
    is never "not closed out"."""

    def __init__(self, root: Path) -> None:
        from fr.artifacts.view import view_for

        self._view = view_for(root)

    def __call__(self, feature_root: Path, fid: str) -> bool:
        from fr.artifacts.bookkeeping import shown_item
        from fr.placement.merged import parse_cache, read_cache
        from fr.settings import SettingsError

        if not fid:
            return False
        try:
            text = self._view.merge_records(branch=fid)
        except SettingsError as e:
            raise EpicError(f"cannot tell whether {fid} is closed out: {e}") from e
        at_ref, bad = parse_cache(text or "", f"{fid}/{shown_item('merged')} at {self._view.ref}")
        local, bad_local = read_cache(feature_root)
        if bad or bad_local:
            raise EpicError(
                f"cannot tell whether {fid} is closed out: {bad or bad_local}; fix its "
                f"{shown_item('merged')} on the placement branch"
            )
        return any(r.closeout for r in (*at_ref, *local))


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
