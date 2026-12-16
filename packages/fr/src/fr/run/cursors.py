"""Every run cursor a checkout holds: the one reader `fr gate` and `fr gate backfill` share."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fr.artifacts.layout import Layout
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
    field = doc.get("run") if isinstance(doc, dict) else None
    return checked_run_id(served, field, lambda f: view.names_run(served, f, feature=fid))


def checked_run_id(served: str, field: object, names: Callable[[object], bool]) -> str:
    """The id of a run cursor served as *served* whose `run:` is *field*: the field when *names*
    says the layout files that id at the same path and it is a run id (the layout also reads
    `<month>/<name>`, which names the file and is no run id), else *served*: a cursor that names
    another run is never that run (#2046). `every_cursor`, `find_run`, the quiet gates' lookup
    (`fr.ops.placement`), the isolation preserve listing, `fr.archive.find_run_for_plan` and the
    triage cursor readers (`check_cursor_run`) apply it (#2052)."""
    if not isinstance(field, str) or not names(field):
        return served
    from fr.run.model import RunStateError, validate_run_id

    try:
        return validate_run_id(field)
    except RunStateError:
        return served


def check_cursor_run(
    view: ArtifactView, fid: str | None, name: str, doc: dict[str, object], *, commit: str | None
) -> None:
    """Replace the parsed cursor *doc*'s `run` with the checked id (`checked_run_id`) of the
    cursor *view* serves as *name* in the feature *fid* (None: not known, so only its served
    name counts). For readers that hand parsed documents on (#2052); a `run` that is not a
    string, and a file below a run's directory, are left as they are."""
    field = doc.get("run")
    if not isinstance(field, str) or "/" in name:
        return
    served = name.removesuffix(".yaml")

    def names(f: object) -> bool:
        if fid is None:
            return f == served
        return view.names_run(served, f, feature=fid, commit=commit)

    doc["run"] = checked_run_id(served, field, names)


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
    absent, `RunLookupError` naming why when it cannot be read, or when its `run:` names another
    run than *run* (`refuse_misnamed`, #2046). `fr gate pass` reads it, and under `repo` `fr ops
    gate` and `fr tester gate` too; under quiet and stealth those two find the run through
    `fr.ops.placement.locate_run`, which applies the same check."""
    from fr.artifacts.layout import layout_for
    from fr.run.model import RunStateError, parse_run_state

    for path in _named(root, run):
        if path.is_file():
            try:
                state = parse_run_state(path.read_text())
            except (RunStateError, OSError) as exc:
                raise RunLookupError(f"cannot read run {run!r} ({path}): {exc}") from exc
            refuse_misnamed(layout_for(root, read_only=True), run, path, state.run, feature=None)
            return state
    raise RunNotFoundError(f"no run {run!r} in this checkout (live or archived)")


def refuse_misnamed(
    layout: Layout, run: str, path: Path, field: str, *, feature: str | None
) -> None:
    """`RunLookupError` when the cursor at *path*, which *layout* found as run *run* (in
    *feature*, or wherever it holds it), carries a `run:` *field* that is no name of that file
    (`fr.artifacts.layout.names_run`; under `repo`, the same name): a cursor that names another
    run is no run to a lookup (#2046). The file is named as the placement branch has it, never by
    the temporary directory a reader may have built."""
    from fr.artifacts.layout import names_run

    if field == run:
        return
    if checked_run_id(run, field, lambda f: names_run(layout, run, f, feature=feature)) == field:
        return
    try:
        shown = layout.name_of(path)
    except ValueError:
        shown = str(path)
    raise RunLookupError(
        f"the cursor of run {run!r} ({shown}) says it is run {field!r}, which is not a name of "
        "that file: fr reads it as neither run"
    )
