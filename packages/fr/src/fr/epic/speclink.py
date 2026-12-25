"""The spec's one link to an epic: `epic: <slug>#S<n>` in its front matter (spec
2026-11-29-epics-architect R9).

The link is stored once, in the spec; the epic names no spec, because a spec's dated slug
does not exist when the epic is written. `specs_naming` finds a sub-feature's spec by
scanning live and archived specs for the key. An archived spec is read, never given the key.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from fr.artifacts.layout import Layout, layout_for
from fr.artifacts.view import ArtifactView, FileProblem
from fr.epic.model import EpicError
from fr.placement.view import PlacementView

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


class SpecUnreadError(EpicError):
    """The spec's front matter cannot be read, so whether it names an epic is not known."""


@dataclass(frozen=True)
class UnreadSpec:
    name: str
    why: str
    archived: bool
    path: Path


@dataclass(frozen=True)
class Specs:
    """What every spec says of an epic, each read once."""

    links: list[SpecLink]
    malformed: list[UnreadSpec]
    """Each spec whose `epic:` key is present and malformed."""
    unread: list[UnreadSpec]
    """Each spec whose front matter cannot be read."""
    names: set[str]
    """What every one of them is called, whether it names an epic or not."""


def spec_epic(path: Path, text: str | None = None) -> tuple[str, str] | None:
    """`(epic slug, sub-feature id)` the spec at *path* (or its *text*, already read) names,
    `None` without the key.

    Raises `EpicError` when the key is present and is not `<slug>#S<n>`, and `SpecUnreadError`
    when the front matter cannot be read."""
    try:
        m = _FRONT_MATTER_RE.match(path.read_text() if text is None else text)
        data: Any = yaml.safe_load(m.group(1)) if m is not None else None
    except Exception as e:  # YAML's constructors raise whatever they meet: a date that is none
        raise SpecUnreadError(" ".join(str(e).split())) from e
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


def _sorted_out(specs: Iterable[tuple[Path, str, str | None, bool]]) -> Specs:
    """Each of *specs*: its path, what it is called, its text when already read, archived?"""
    out = Specs([], [], [], set())
    for path, name, text, archived in specs:
        out.names.add(name)
        try:
            named = spec_epic(path, text)
        except SpecUnreadError as e:
            out.unread.append(UnreadSpec(name, str(e), archived, path))
        except EpicError as e:
            out.malformed.append(UnreadSpec(name, str(e), archived, path))
        else:
            if named is not None:
                out.links.append(SpecLink(path, named[0], named[1], archived))
    return out


def read_specs(root: Path) -> Specs:
    """Every live and archived spec of the checkout."""
    layout = layout_for(root, read_only=True)
    return _sorted_out((p, spec_name(layout, p), None, done) for p, done in _specs(root))


def _is_spec(key: str) -> bool:
    """Whether the file *key* of the specs directory is a spec, not something kept beside one."""
    return key.endswith(".md") and "/" not in key


def landed_specs(view: ArtifactView) -> Specs:
    """Every live and archived spec at the ref of *view*, whatever the checkout holds; a link's
    path is then only the spec's name. `ViewUnreachable` when the ref cannot be read."""
    problems: list[FileProblem] = []
    found: list[tuple[Path, str, str | None, bool]] = []
    done: dict[str, bool] = {}
    if isinstance(view, PlacementView):
        texts = view.every("spec", problems=problems)
        wanted = {*texts, *(p.feature for p in problems)}
        for f in view.layout().features():
            if f.id in wanted:
                done[f.id] = _closed_out(f.id, (f.records,))
            for text in texts.get(f.id, {}).values():
                found.append((Path(f.id), f.id, text, done[f.id]))
    else:
        for kind in ("spec", "spec-archived"):
            for files in view.every(kind, problems=problems).values():
                found += [
                    (Path(key), key, text, kind != "spec")
                    for key, text in files.items()
                    if _is_spec(key)
                ]
        problems = [p for p in problems if _is_spec(p.key)]
    out = _sorted_out(found)
    for p in problems:
        name = p.feature or p.key
        out.names.add(name)
        out.unread.append(UnreadSpec(name, p.why, done.get(name, False), Path(name)))
    return out


def spec_links(root: Path) -> list[SpecLink]:
    """Every live and archived spec that names an epic, whichever epic."""
    return read_specs(root).links


def specs_naming(root: Path, slug: str) -> list[SpecLink]:
    """Every live and archived spec whose key names epic *slug*."""
    return [link for link in spec_links(root) if link.epic == slug]


def malformed_keys(root: Path) -> list[tuple[Path, str]]:
    """Every spec whose `epic:` key is present and malformed, with the reason."""
    return [(u.path, u.why) for u in read_specs(root).malformed]
