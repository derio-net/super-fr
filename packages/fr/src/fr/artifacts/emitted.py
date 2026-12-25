"""What a run cursor's `emitted` says of an artifact, in the file and as it is read (spec
2026-12-12-fr-branch-layout R10).

In the clean layout the file keeps a path below the feature's own directory, so that nothing in
it names where the feature is. A reader is given the artifact's id instead, spelled as the path
it would have in a `repo` checkout: the spelling every reader of a cursor takes ids from, and one
`Layout.emitted` finds under each placement.

`file_of_run` is the file such a name stands for.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from fr.artifacts.clean_names import RUN_SEPARATOR, split_id
from fr.artifacts.layout import id_of_rel, layout_for, repo_rel
from fr.artifacts.paths import AmbiguousArtifactError
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.artifacts.layout import Layout


def _feature_of(run: str) -> str | None:
    """The feature of the run *run*, in the clean layout (its id says it); None for a run of
    another."""
    fid = run.partition(RUN_SEPARATOR)[0]
    return fid if split_id(fid) is not None else None


def named(key: str, value: str, run: str) -> str:
    """An `emitted` path of the clean layout, which the file keeps relative to the feature's
    directory (`spec.md`, `plans/<name>`), as every reader is given it: where a `repo` checkout
    would keep the artifact of that id. So an id is all a reader takes from it, and
    `Layout.emitted` finds the file (spec 2026-12-12-fr-branch-layout R10). `kept` undoes it."""
    fid = _feature_of(run)
    folder, _, name = value.rstrip("/").partition("/")
    if fid is None:
        return value
    if key == "spec" and value == "spec.md":
        return repo_rel("spec", fid)
    if key == "plan" and folder == "plans" and name and "/" not in name:
        return repo_rel("plan", f"{fid}{RUN_SEPARATOR}{name}")
    if key == "debug" and folder == "debug" and name.endswith(".md"):
        return repo_rel("journal-debug", f"{fid}{RUN_SEPARATOR}{name.removesuffix('.md')}")
    return value


def kept(key: str, value: str, run: str) -> str:
    """What the file keeps for an `emitted` path that `named` gave."""
    fid, found = _feature_of(run), id_of_rel(value.rstrip("/"))
    if fid is None or found is None:
        return value
    name = found[1].removeprefix(f"{fid}{RUN_SEPARATOR}")
    if key == "spec" and found == ("spec", fid):
        return "spec.md"
    if name == found[1]:
        return value
    if key == "plan" and found[0] == "plan":
        return f"plans/{name}"
    return f"debug/{name}.md" if key == "debug" and found[0] == "journal-debug" else value


def emitted_in(doc: object, key: str) -> list[str]:
    """What the steps of the cursor *doc*, as its file has it, emitted under *key*, as `named`
    gives it. A document that is no cursor emitted nothing."""
    steps = doc.get("steps") if isinstance(doc, Mapping) else None
    out: list[str] = []
    for record in steps.values() if isinstance(steps, Mapping) else ():
        emitted = record.get("emitted") if isinstance(record, Mapping) else None
        value = emitted.get(key) if isinstance(emitted, Mapping) else None
        if isinstance(doc, Mapping) and isinstance(value, str) and value:
            out.append(named(key, value, str(doc.get("run") or "")))
    return out


def place_of(repo_root: Path, rel: str) -> str:
    """Where a message tells the operator to look for what the run emitted as *rel*: its path in
    the checkout under `repo`, and below the placement's root under quiet and stealth, where
    *rel* only says its id."""
    layout = layout_for(repo_root, read_only=True)
    if layout.archives:
        return rel
    try:
        return layout.name_of(layout.emitted(rel))
    except SettingsError:
        return rel


def inside(layout: Layout, rel: str, what: str) -> Path:
    """The file or directory *rel* that a run cursor names, refused (`AcceptanceError` naming
    *what*) when it is not in the checkout: a cursor is input, and what is read there may be
    offered to the operator to run (gh#1829). Under quiet and stealth the layout judges it."""
    from fr.acceptance.model import AcceptanceError
    from fr.artifacts.view import unsafe_path

    if not layout.archives:
        return layout.emitted(rel)
    path = layout.emitted(rel)
    if unsafe_path(rel.rstrip("/")) or not path.resolve().is_relative_to(layout.root.resolve()):
        raise AcceptanceError(f"{what} is not a path inside the checkout; it is not read")
    return path


def file_of_run(layout: Layout, rels: Sequence[str], what: str) -> Path | None:
    """The run's artifact that the first of *rels* names (the others are its archived places
    under `repo`), from any checkout; None when there is none. Under quiet and stealth the name
    has the id, and the id says which feature holds it: never searched for elsewhere. One that
    several features hold is an `AcceptanceError` naming *what* and them."""
    from fr.acceptance.model import AcceptanceError

    if layout.archives:
        return next((p for rel in rels if (p := inside(layout, rel, what)).exists()), None)
    try:
        path = layout.emitted(rels[0])
    except AmbiguousArtifactError as e:
        raise AcceptanceError(f"{what}: {e}") from e
    except SettingsError:
        return None
    return path if path.exists() else None


__all__ = ["emitted_in", "file_of_run", "inside", "kept", "named", "place_of"]
