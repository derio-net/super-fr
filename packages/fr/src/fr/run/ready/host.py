"""What this host has of each run: its workspaces, and the placement branch's checkouts."""

from __future__ import annotations

from collections.abc import Callable, Container, Iterable
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from fr.artifacts import paths
from fr.artifacts.layout import Layout, held_here, layout_for, names_run
from fr.artifacts.root_rename import only_old_root
from fr.git import git_answer
from fr.run.model import (
    EMITTED_PATHS,
    RunState,
    RunStateError,
    parse_run_state,
    validate_run_id,
)
from fr.run.ready.model import READ_ERRORS, Reader, Run, Space, Workspace
from fr.run.ready.refresh import records, tracking_of
from fr.run.ticket_source import TicketSource
from fr.run.tickets import sound_terms
from fr.run.units import attempts, unit_keys
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.isolation.types import IsolationState


OLD_ROOT = (
    f"its artifacts are still below {paths.OLD_ARTIFACT_ROOT}/; run `fr migrate artifacts --yes` "
    "on its branch"
)


_ATTEMPTS = 1_000_000
"""No unit is attempted so often: a number past it is no count, and may be too long to print."""


def workspaces(reader: Reader) -> None:
    """Each workspace of the repo as a source of decisions, and each workspace or record that
    cannot be read, named. One that acts for a gate stage is no run's."""
    states, unread = records(reader.main)
    for record in unread:
        why = "a workspace record this fr cannot read (written by a newer fr?)"
        reader.refuse(f"workspace record {record}", why)
    heads = _heads(reader.main)
    found: list[tuple[Path, str, IsolationState | None]] = [
        (s.worktree, s.branch, s) for s in states if not s.acts_for
    ]
    here = reader.root.resolve()
    if here not in {reader.main.resolve(), *(s.worktree.resolve() for s in states)}:
        found.append((here, heads.get(here, ("", ""))[1], None))
    for worktree, branch, state in found:
        try:
            if state is not None:
                tracking_of(state)  # one that names no tracking branch is never fetched
            place = _workspace(reader, worktree, branch, heads)
            reader.workspaces.append(place)
            if state is not None and (away := moved_away(place.source.branch, branch)):
                reader.lose(branch, away)
        except READ_ERRORS as exc:
            reader.lose(branch or worktree.name, exc)


def moved_away(checked_out: str, branch: str | None) -> str | None:
    """How a workspace that has *checked_out* is not at *branch*, if it is not."""
    if not checked_out:
        return "it has no branch checked out"
    return f"it has {checked_out} checked out" if checked_out != branch else None


def _heads(main: Path) -> dict[Path, tuple[str, str]]:
    """Each worktree of the repository -> its commit and its branch, empty when detached."""
    listed = git_answer(main, "worktree", "list", "--porcelain", errors="surrogateescape")
    if listed.returncode:
        raise SettingsError(f"cannot list the worktrees of {main}: {listed.stderr.strip()}")
    out: dict[Path, tuple[str, str]] = {}
    for entry in listed.stdout.split("\n\n"):
        said = dict(line.partition(" ")[::2] for line in entry.split("\n"))
        if "worktree" in said:
            branch = said.get("branch", "").removeprefix("refs/heads/")
            out[Path(said["worktree"]).resolve()] = said.get("HEAD", ""), branch
    return out


def _workspace(
    reader: Reader, worktree: Path, branch: str, heads: dict[Path, tuple[str, str]]
) -> Workspace:
    from fr.placement.drift import COMMAND, marker_drift

    if not worktree.is_dir():
        raise RunStateError("its directory is gone")
    if (drift := marker_drift(worktree)) is not None:
        raise RunStateError(
            f"it was set up under placement {drift.recorded} and the repo is now "
            f"{drift.current}; run `{COMMAND}` in it"
        )
    if worktree.resolve() not in heads:
        raise RunStateError("it is no worktree of this repository")
    head, checked_out = heads[worktree.resolve()]
    layout = layout_for(worktree, read_only=True)
    if layout.archives and only_old_root(worktree) is not None:
        raise RunStateError(OLD_ROOT)
    view = reader.quiet.view if layout.placement == paths.QUIET else None
    source = TicketSource(
        worktree, layout, head, checked_out, worktree, origin=reader.got.branches, view=view
    )
    return Workspace(source, tuple(dict.fromkeys(b for b in (branch, checked_out) if b)))


def cursor(run_id: str, text: str, names: Callable[[object], bool]) -> RunState:
    """The cursor *text* of the run *run_id*; one whose `run:` is no name of its file (#2055)
    refuses (`fr.run.cursors.checked_run_id`). Anyone who can push writes one, so what a
    decision takes for granted of a cursor fr wrote is held here (`_refuse_unsound`)."""
    from fr.run.cursors import checked_run_id

    state = parse_run_state(text)
    _refuse_unsound(state)
    if checked_run_id(run_id, state.run, names) != state.run:
        raise RunStateError(f"{run_id}: its cursor names the run {state.run!r}")
    return state


def _refuse_unsound(state: RunState) -> None:
    """Its id is a run id, its cursor is at one of its steps, its workflow is a name and its
    artifacts are paths inside a checkout, and each issued ticket has the terms and the number
    of one fr issued."""
    validate_run_id(state.run)
    if state.cursor not in state.steps:
        raise RunStateError(f"its cursor is at {state.cursor!r}, which is no step of it")
    if "/" in state.workflow:
        raise RunStateError(f"its workflow {state.workflow!r} is no name of one")
    for record in state.steps.values():
        for key in EMITTED_PATHS:
            path = PurePosixPath((record.emitted or {}).get(key, ""))
            if path.is_absolute() or ".." in path.parts:
                raise RunStateError(f"its {key} is outside the checkout")
        for unit in unit_keys(record):
            for ticket in (a.ticket for a in attempts(record, unit) if a.ticket is not None):
                if not sound_terms(ticket.terms):
                    raise RunStateError(f"the ticket of {unit} has no terms fr wrote")
                if not 0 < ticket.number <= _ATTEMPTS:
                    raise RunStateError(f"the ticket of {unit} has no number fr gave")


def named_in(layout: Layout, run_id: str, feature: str | None) -> Callable[[object], bool]:
    """Whether *layout* files *feature*'s run served as *run_id* under the id a field gives."""
    return lambda value: names_run(layout, run_id, value, feature=feature)


def hold(reader: Reader, space: Space, feature: str, run_id: str, path: Path, by: Layout) -> Run:
    """The run whose cursor a checkout here has at *path*, as the layout *by* names it."""
    run = run_of(reader, space, run_id, feature)
    if run.here is None and run.unread is None:
        try:
            run.here = cursor(run_id, path.read_text(), named_in(by, run_id, feature))
        except READ_ERRORS as exc:
            run.unread = exc
    return run


def run_of(reader: Reader, space: Space, run_id: str, feature: str) -> Run:
    key = (f"{space.view.repo}:{space.view.ref}:{space.view.prefix}", run_id, feature)
    return reader.runs.setdefault(key, Run(run_id, space.view.placement, space, feature))


def in_workspaces(
    reader: Reader, space: Space, places: list[Workspace], landed: Container[str]
) -> set[str]:
    """The runs of the features the workspaces *places* write, but those of *landed*; the
    features of each workspace whose runs cannot be listed, which is named."""
    unread: set[str] = set()
    for place in places:
        layout = place.source.layout
        if layout.own in landed:
            continue
        try:
            found = [(run_id, path, layout.home_of(path))
                     for run_id, path in held_here(layout, "run").items()]  # fmt: skip
        except READ_ERRORS as exc:
            reader.lose(place.name, exc)
            unread.update(layout.own_parts)
            continue
        for run_id, path, home in found:
            feature = home.feature if home is not None else layout.own or ""
            hold(reader, space, feature, run_id, path, layout).source = place.source
    return unread


def in_fr_checkout(reader: Reader, skipped: Container[str]) -> None:
    """The runs that sit in this host's quiet `fr` checkout, pushed or not, but those of the
    features of *skipped*."""
    from fr.artifacts.clean_layout import clean_over

    space = reader.quiet
    if not (space.checkout / ".git").exists():
        return
    layout = clean_over(space.checkout, paths.QUIET, product=reader.main)
    for feature in layout.index.entries:
        if feature in skipped:
            continue
        try:
            for run_id, path in layout.held("run", feature=feature).items():
                hold(reader, space, feature, run_id, path, layout)
        except READ_ERRORS as exc:
            reader.refuse(feature, exc)


def attach(runs: Iterable[Run], places: list[Workspace]) -> None:
    """Give each run the workspace of its branch, when it was found in none."""
    for run in runs:
        if run.source is None:
            run.source = next((p.source for p in places if run.branch in p.branches), None)
