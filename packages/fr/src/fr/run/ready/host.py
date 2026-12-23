"""What this host has of each run: its workspaces, and the placement branch's checkouts."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from fr.artifacts import paths
from fr.artifacts.layout import Layout, held_here, layout_for, names_run
from fr.git import git_answer
from fr.run.model import RunState, RunStateError, parse_run_state
from fr.run.ready.model import READ_ERRORS, Reader, Run, Space, Workspace
from fr.run.ticket_source import TicketSource
from fr.settings import SettingsError


def workspaces(reader: Reader) -> None:
    """Each workspace of the repo as a source of decisions, and each workspace or record that
    cannot be read, named. One that acts for a gate stage is no run's."""
    from fr.isolation.types import branch_slug, list_states, state_dir

    states = list_states(reader.main)
    known = {branch_slug(s.branch) for s in states}
    for record in sorted(state_dir(reader.main).glob("*.json")):
        if record.stem not in known:
            why = "a workspace record this fr cannot read (written by a newer fr?)"
            reader.refuse(f"workspace record {record.name}", why)
    heads = _heads(reader.main)
    found = [(Path(s.worktree), s.branch) for s in states if not s.acts_for]
    here = reader.root.resolve()
    recorded = {reader.main.resolve(), *(Path(s.worktree).resolve() for s in states)}
    if here not in recorded:
        found.append((here, ""))
    for worktree, branch in found:
        what = f"workspace {branch or worktree.name}"
        try:
            reader.workspaces.append(_workspace(reader, worktree, branch, heads))
        except READ_ERRORS as exc:
            reader.refuse(what, exc)
            reader.unread_branches.add(branch)


def _heads(main: Path) -> dict[Path, tuple[str, str]]:
    """Each worktree of the repository -> its commit and its branch, empty when detached."""
    out: dict[Path, tuple[str, str]] = {}
    for entry in git_answer(main, "worktree", "list", "--porcelain").stdout.split("\n\n"):
        said = dict(line.partition(" ")[::2] for line in entry.splitlines())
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
    view = reader.quiet.view if layout.placement == paths.QUIET else None
    source = TicketSource(
        worktree, layout, head, checked_out, worktree, origin=reader.got.branches, view=view
    )
    return Workspace(source, tuple(dict.fromkeys(b for b in (branch, checked_out) if b)))


def cursor(run_id: str, text: str, names: Callable[[object], bool]) -> RunState:
    """The cursor *text* of the run *run_id*; one whose `run:` is no name of its file (#2055)
    refuses (`fr.run.cursors.checked_run_id`)."""
    from fr.run.cursors import checked_run_id

    state = parse_run_state(text)
    if checked_run_id(run_id, state.run, names) != state.run:
        raise RunStateError(f"{run_id}: its cursor names the run {state.run!r}")
    return state


def named_in(layout: Layout, run_id: str, feature: str | None) -> Callable[[object], bool]:
    """Whether *layout* files *feature*'s run served as *run_id* under the id a field gives."""
    return lambda value: names_run(layout, run_id, value, feature=feature)


def hold(reader: Reader, space: Space, feature: str, run_id: str, path: Path, by: Layout) -> Run:
    """The run whose cursor a checkout here has at *path*, as the layout *by* names it."""
    run = run_of(reader, space, run_id, feature)
    if run.here is None and run.problem is None:
        try:
            run.here = cursor(run_id, path.read_text(), named_in(by, run_id, feature))
        except READ_ERRORS as exc:
            run.problem = reader.refusal(run_id, exc)
    return run


def run_of(reader: Reader, space: Space, run_id: str, feature: str) -> Run:
    key = (f"{space.view.repo}:{space.view.ref}:{space.view.prefix}", run_id, feature)
    return reader.runs.setdefault(key, Run(run_id, space.view.placement, space, feature))


def in_workspaces(reader: Reader, space: Space, places: list[Workspace]) -> None:
    """The runs of the features the workspaces *places* write."""
    for place in places:
        layout = place.source.layout
        for run_id, path in held_here(layout, "run").items():
            home = layout.home_of(path)
            feature = home.feature if home is not None else layout.own or ""
            hold(reader, space, feature, run_id, path, layout).source = place.source


def in_fr_checkout(reader: Reader, landed: set[str]) -> None:
    """The runs that sit in this host's quiet `fr` checkout, pushed or not, but those of the
    features of *landed*."""
    from fr.artifacts.clean_layout import clean_over

    space = reader.quiet
    if not (space.checkout / ".git").exists():
        return
    layout = clean_over(space.checkout, paths.QUIET, product=reader.main)
    for feature in layout.index.entries:
        if feature in landed:
            continue
        try:
            for run_id, path in layout.held("run", feature=feature).items():
                hold(reader, space, feature, run_id, path, layout)
        except SettingsError as exc:
            reader.refuse(feature, exc)
