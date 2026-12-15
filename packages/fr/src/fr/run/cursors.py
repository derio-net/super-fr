"""Every run cursor a checkout holds: the one reader `fr gate` and `fr gate backfill` share."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fr.artifacts.view import ArtifactView
    from fr.run.model import RunState


def all_cursors(root: Path) -> list[Path]:
    """Every run cursor this checkout holds, live then archived (archived runs count)."""
    from fr.artifacts.layout import held_here, layout_for

    layout = layout_for(root, read_only=True)
    live = list(held_here(layout, "run").values())
    return live + (list(layout.held("run-archived").values()) if layout.archives else [])


def every_cursor(root: Path) -> list[tuple[str, str, str | None]]:
    """`(feature id, run id, cursor text)` of every run cursor of every feature, live then
    archived: the reader of "any run", where `all_cursors` and `find_run` mean this
    checkout's. The run id is the cursor's own where the layout files it there, else the
    name the layout serves the file by. Under `repo` the one feature has id `""` and an
    unreadable file has text `None`; outside it, the cursors come from the view
    (`ViewUnreachable` when its ref cannot be read, never an empty answer), and a file it
    cannot read, or one written by a newer fr, is named on stderr and has text `None` too."""
    from fr.artifacts.paths import outside_repo

    if outside_repo(root) is None:
        found: list[tuple[str, str, str | None]] = []
        for path in all_cursors(root):
            try:
                text: str | None = path.read_text()
            except OSError:
                text = None
            found.append(("", path.stem, text))
        return found
    from fr.artifacts.view import FileProblem, say_skipped, view_for

    view = view_for(root)
    out: list[tuple[str, str, str | None]] = []
    for kind in ("run",):
        problems: list[FileProblem] = []
        for fid, texts in view.every(kind, problems=problems).items():
            out += [
                (fid, _run_id(view, fid, name.removesuffix(".yaml"), text), text)
                for name, text in texts.items()
                if name.endswith(".yaml") and "/" not in name
            ]
        say_skipped(problems)  # named, and kept as unreadable (text None), as under `repo`
        out += [
            (p.feature, p.key.removesuffix(".yaml"), None)
            for p in problems
            if p.key.endswith(".yaml") and "/" not in p.key
        ]
    return out


def _run_id(view: ArtifactView, fid: str, served: str, text: str) -> str:
    """The id of the run whose cursor *view* serves as *served*: its own `run:` field where the
    layout files that id there (a run #2000's conversion filed under its feature's name keeps its
    old id), else the served name, so a cursor whose field names another run is never reached by
    that run's id (`fr.artifacts.layout.names_run`)."""
    import yaml

    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError:
        return served
    from fr.run.model import RunStateError, validate_run_id

    field = doc.get("run") if isinstance(doc, dict) else None
    if not isinstance(field, str) or not view.names_run(served, field, feature=fid):
        return served
    try:  # the layout reads `<month>/<name>` too, which names the file and is no run id
        return validate_run_id(field)
    except RunStateError:
        return served


class RunLookupError(Exception):
    """A named run this checkout does not hold, or cannot read."""


class RunNotFoundError(RunLookupError):
    """No cursor of the named run, live or archived: the one lookup failure another
    placement (`--stealth`) may answer."""


def _named(root: Path, run: str) -> list[Path]:
    """Where a cursor of the run *run* may be."""
    from fr.artifacts.layout import layout_for
    from fr.artifacts.paths import AmbiguousArtifactError
    from fr.settings import SettingsError

    layout = layout_for(root, read_only=True)
    if layout.archives:
        return [p for p in all_cursors(root) if p.stem == run]
    try:
        return [layout.path("run", run)]
    except AmbiguousArtifactError as exc:
        raise RunLookupError(str(exc)) from exc
    except SettingsError:  # no feature has a run of that name
        return []


def find_run(root: Path, run: str) -> RunState:
    """Run *run*'s cursor, live or archived (archived runs count), under quiet and stealth
    whichever feature holds it and whatever it was called before; `RunNotFoundError` when it is
    absent, `RunLookupError` naming why when it cannot be read. `fr gate pass`, `fr ops
    gate` and `fr tester gate` read it."""
    from fr.run.model import RunStateError, parse_run_state

    for path in _named(root, run):
        if path.is_file():
            try:
                return parse_run_state(path.read_text())
            except (RunStateError, OSError) as exc:
                raise RunLookupError(f"cannot read run {run!r} ({path}): {exc}") from exc
    raise RunNotFoundError(f"no run {run!r} in this checkout (live or archived)")
