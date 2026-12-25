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

from fr.artifacts.layout import Layout, layout_for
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
    except yaml.YAMLError, ValueError:  # a ValueError: a date that is none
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
    a spec whose feature is closed out is archived too (R9)."""
    layout = layout_for(root, read_only=True)
    if layout.archives:
        return [
            (path, kind != "spec")
            for kind in ("spec", "spec-archived")
            for _, path in sorted(layout.held(kind).items())
        ]
    at_ref = _records_at_ref(root)
    return [
        (path, _closed_out(feature.id, (*at_ref.get(feature.id, ()), feature.records)))
        for feature in layout.features()
        for path in layout.held("spec", feature=feature.id).values()
    ]


def _records_at_ref(root: Path) -> dict[str, tuple[str | None]]:
    """Feature id -> its merge records at the placement branch's fetched ref. `EpicError`
    when that cannot be read: unreadable is never "not closed out"."""
    from fr.placement.view import placement_view
    from fr.settings import SettingsError

    try:
        return {f.id: (f.records,) for f in placement_view(root).layout().features()}
    except SettingsError as e:
        raise EpicError(f"cannot tell which features are closed out: {e}") from e


def _closed_out(fid: str, copies: tuple[str | None, ...]) -> bool:
    """Whether the feature *fid* is closed out (spec 2026-12-09-epics-off-repo R9): one of the
    *copies* of its merge records, the pushed one and the checked-out one, holds a record with
    `closeout: true`. A copy that does not parse raises `EpicError` naming it."""
    from fr.artifacts.bookkeeping import shown_item
    from fr.placement.merged import parse_cache

    done = False
    for text in copies:
        records, bad = parse_cache(text or "", f"{fid}/{shown_item('merged')}")
        if bad:
            raise EpicError(
                f"cannot tell whether {fid} is closed out: {bad}; fix its "
                f"{shown_item('merged')} on the placement branch"
            )
        done = done or any(r.closeout for r in records)
    return done


def spec_name(layout: Layout, path: Path) -> str:
    """What the spec at *path* is called: its file's name, or its id where every spec's file
    has the same one."""
    found = None if layout.archives else layout.id_of(path)
    return path.name if found is None else found[1]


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
