"""The artifacts that a product branch carries in its own tree, on the placement branch: what
`fr placement migrate-branch` copies there (spec 2026-11-04-repo-feature-settings R28, spec
2026-12-12-fr-branch-layout R22).

A branch that has no feature there gets one from the rules that a whole repository's move asks
(`fr.placement.join`): its files are one old directory, claimed by the branch, and its
`feature.yaml` keeps the names they had. One that has a feature already keeps it: each file goes
where its path finds it, and one that it has no name for is refused, never put beside.

`into` makes one commit on what the placement branch has, and moves nothing.

Pure of the CLI: no `typer`, no console.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Final

from fr.artifacts import paths
from fr.artifacts.clean_layout import CleanLayout, clean_over
from fr.artifacts.layout import repo_rel
from fr.placement import forms, unconverted
from fr.placement.convert import Chain, Step, Store, commit_steps
from fr.placement.join import JoinError, OldDirectory, OldFile, OldTree, Version, join
from fr.placement.move_git import File, MoveError, _git
from fr.placement.move_write import Place, _held, _pins, refuse_old_form
from fr.placement.pins import Pin
from fr.settings import SettingsError

_FILE: Final = "100644"


def into(
    place: Place,
    product: Path,
    branch: str,
    base: str | None,
    files: Mapping[str, File],
    change: bytes | None,
    message: str,
) -> str | None:
    """The commit that has *files*, keyed by their path in the product, as the feature of
    *branch*, whose work goes on from the product's commit *base*; *change* is its change
    fragment. None when the branch has all of it."""
    refuse_old_form(place)
    store = Store(place.repo, place.tip)
    layout = None
    if place.tip:
        copy = unconverted._copy(place.repo, place.tip, place.base, place.tip)
        layout = clean_over(copy, place.placement, product=product)
    fid = layout.feature_of_branch(branch) if layout is not None else None
    root, held = _held(place)
    if layout is not None and fid is not None and not layout.index.entries[fid].merged:
        puts = _own(layout, fid, files, change, store)
    else:
        puts = _new(place, branch, base, files, change, store)
        _refuse_taken(place, sorted(puts.keys() & held.keys()))
    puts = {path: entry for path, entry in puts.items() if held.get(path) != entry[1]}
    if not puts:
        return None
    step = Step(int(time.time()), message, dict(puts))
    sha = commit_steps(store, [step], root, place.at, place.tip or None)
    assert sha is not None  # noqa: S101 — there is one step
    store.write()
    _git(place.repo, "cat-file", "-e", sha)
    return sha


def _refuse_taken(place: Place, taken: list[str]) -> None:
    """A new feature changes no file that is there: what merged is written once."""
    if taken:
        raise MoveError(
            f"fr placement migrate-branch: refused: {forms.few(taken)} is on {place.name} "
            "already, and it belongs to another feature; nothing was written"
        )


def _own(
    layout: CleanLayout, fid: str, files: Mapping[str, File], change: bytes | None, store: Store
) -> dict[str, tuple[str, str]]:
    out: dict[str, tuple[str, str]] = {}
    nowhere: list[str] = []
    for rel, (mode, data) in files.items():
        try:
            out[layout.name_of(layout.emitted(rel, feature=fid))] = mode, store.add("blob", data)
        except SettingsError as e:
            nowhere.append(f"{rel} ({e})")
    if nowhere:
        raise MoveError(
            f"fr placement migrate-branch: refused: this branch has the feature "
            f"{forms.plain(fid)} on the placement branch already, and "
            f"{'; '.join(forms.plain(n) for n in nowhere[:3])} has no name there. Write it with "
            "fr's own commands, which give it one, and take it out of this branch; nothing was "
            "written"
        )
    if change is not None:
        where = layout.name_of(layout.path("change", fid))
        out[where] = _FILE, store.add("blob", change)
    return out


def _new(
    place: Place,
    branch: str,
    base: str | None,
    files: Mapping[str, File],
    change: bytes | None,
    store: Store,
) -> dict[str, tuple[str, str]]:
    old = paths.checked_feature_id(branch)
    now = int(time.time())
    asked = dict(files)
    if change is not None:
        asked[repo_rel("change", old)] = _FILE, change
    at = f"{paths.FEATURES_DIR}/{old}"
    directory = OldDirectory(
        id=old, branch=branch, base=base, heads=(), records=(), merged=None, frozen_at=None,
        frozen={}, born=now,
    )  # fmt: skip
    held = [
        OldFile(f"{at}/{rel}", (Version(now, store.add("blob", data)),),
                data.decode("utf-8", "surrogateescape"))
        for rel, (_, data) in sorted(asked.items())
    ]  # fmt: skip
    try:
        # The names that are there are taken, and nothing more: a branch that changed the plan
        # of another feature did so in its own work, never in that feature.
        names = [Pin(pin.id, (), frozenset()) for pin in _pins(place)]
        joined = join(OldTree((directory,), tuple(held), None), names)
    except JoinError as e:
        said = "; ".join(forms.plain(r.replace(f"{at}/", "")) for r in e.reasons)
        raise MoveError(
            f"fr placement migrate-branch: refused: a file has no place on the placement branch: "
            f"{said}; nothing was written"
        ) from e
    modes = {f"{at}/{rel}": mode for rel, (mode, _) in asked.items()}
    out: dict[str, tuple[str, str]] = {}
    for step in Chain(SimpleNamespace(repo=place.repo, modes=modes), store, joined).steps():
        for path, entry in step.puts.items():
            if entry is None:
                out.pop(path, None)
            else:
                out[path] = entry
    return out


__all__ = ["into"]
