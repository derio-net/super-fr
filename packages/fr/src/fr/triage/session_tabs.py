"""A batch's sessions, their tab names, and the soft step that shows them (spec
2026-12-batch-herdr-visible-workers R4, R7-R9).

`batch_sessions` is the one builder of a batch's session items: its dispatch, each fresh
conflict and archive-conflict session, and a close-out a runner started (a collected one
included). The driver's close step reads it, and so does `show_pass`, which the wave driver
runs at the end of every `--yes` pass; `show_batch` runs after `batch dispatch`, `adopt` and
`replace` record their event. Both ask a runner that implements `SessionPresenter` and are
soft: an error is one warning and never changes the pass or the command. Each distinct reason
a worker is not visible is said once, until the worker is seen visible again.

Plain functions over `DriverPorts`: nothing here imports `fr.commands`, `fr_dispatch` or `typer`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from fr.triage.batch import (
    batch_item_id,
    batch_repo,
    batch_workflow,
    derive_batch_stage,
    effective_handle,
)
from fr.triage.batch import last_dispatch as _last_dispatch
from fr.triage.batch_drive import closeout_event, event_item_id
from fr.triage.handback_rules import fresh_sessions

if TYPE_CHECKING:
    from fr.triage.model import Batch, Facts
    from fr.triage.wave_driver_ports import DriverPorts

_GONE = frozenset({"proposed", "cancelled", "obsolete", "left-scope"})
"""Stages whose batch holds no session fr shows: never dispatched, cancelled, obsolete, or of a
repo that left the scope. An `abandoned` batch (its PR closed unmerged) keeps its live worker,
which may wait on a question; a worker that is not live is left out by the runner."""

Said = dict[str, set[str]]
"""Per item id, the reasons and warnings already said about its worker."""


@dataclass(frozen=True)
class SessionRef:
    """One session a batch's events record: its item id, the runner it was started on (None:
    the event before it names none), and the name of its tab."""

    item: str
    runner: str | None
    tab: str


def tab_title(batch: Batch) -> str:
    """`<batch id> #<n> #<m>`: the batch id and its issue numbers (R4)."""
    numbers = " ".join(f"#{ref.rsplit('#', 1)[1]}" for ref in batch.ids if "#" in ref)
    return f"{batch.id} {numbers}".rstrip()


def batch_sessions(repo: str, batch: Batch) -> list[SessionRef]:
    """Every session *batch*'s events record (R4, R8): its latest dispatch, a close-out a
    runner started (a collected close-out is named by its own run), then its fresh conflict
    and archive-conflict sessions, oldest first."""
    title = tab_title(batch)
    out: list[SessionRef] = []
    dispatch = _last_dispatch(batch)
    if dispatch is not None:
        out.append(SessionRef(batch_item_id(repo, batch.id), dispatch.runner, title))
    closeout = closeout_event(batch)
    if closeout is not None and closeout.runner != "hand":
        item = event_item_id(repo, batch.id, closeout)
        own = item.rsplit("/", 1)[-1]
        collected = own != f"closeout-{batch.id}"
        out.append(SessionRef(item, closeout.runner, own if collected else f"{title} close-out"))
    for item, runner in fresh_sessions(repo, batch):
        n = item.rsplit("-", 1)[-1]
        word = "archive conflict" if "/run/archive-conflict-" in item else "conflict"
        out.append(SessionRef(item, runner, f"{title} {word} {n}"))
    return out


def _item(ports: DriverPorts, repo: str, batch: Batch, ref: SessionRef) -> Any:
    return ports.work_item(
        id=ref.item, unit="run", workflow=batch_workflow(batch), repo=repo, parent=None,
        inputs=(), payload={"tab": ref.tab}, tracking=None,
    )  # fmt: skip


def pass_items(ports: DriverPorts, facts: Facts, batches: Iterable[Batch]) -> dict[str, list[Any]]:
    """The items R8 shows, by runner: each session of every batch that was dispatched and is
    neither let go nor archived. From the state on disk alone: no forge read."""
    out: dict[str, list[Any]] = {}
    seen: set[str] = set()
    for batch in batches:
        dispatch = _last_dispatch(batch)
        closeout = closeout_event(batch)
        repo = batch_repo(batch, facts)
        if dispatch is None or repo is None or (closeout is not None and closeout.archived):
            continue
        if derive_batch_stage(batch, facts) in _GONE:
            continue
        for ref in batch_sessions(repo, batch):
            if ref.item in seen:
                continue  # a collected close-out several batches share
            seen.add(ref.item)
            runner = ref.runner or dispatch.runner
            out.setdefault(runner, []).append(_item(ports, repo, batch, ref))
    return out


def new_lines(views: Mapping[str, Any], said: Said) -> list[str]:
    """The lines to say for *views* (`SessionView`s): each distinct reason a worker is not
    visible, and each warning, once per worker; a worker seen visible forgets its reasons."""
    out: list[str] = []
    for item, view in sorted(views.items()):
        mine = said.setdefault(item, set())
        if view.visible:
            mine.intersection_update(view.warnings)
        elif view.reason not in mine:
            mine.add(view.reason)
            out.append(f"{item} is not visible in a Herdr tab: {view.reason}")
        for warning in view.warnings:
            if warning not in mine:
                mine.add(warning)
                out.append(f"{item}: {warning}")
    return out


def failure(exc: BaseException) -> str:
    """An error as a warning says it: its type, then its words (`KeyError: 'address'` says
    nothing without the type)."""
    return f"{type(exc).__name__}: {exc}"


def show(ports: DriverPorts, runner: object, items: Sequence[Any], said: Said) -> list[str] | None:
    """Ask *runner* to show *items*; the lines to say, or None when it has no protocol for it
    (silent). Raises what the runner raised."""
    if not items or not ports.session_supports(runner, "presenter"):
        return None
    return new_lines(runner.show_sessions(items), said)


def show_pass(
    ports: DriverPorts,
    facts: Facts,
    batches: Iterable[Batch],
    load: Callable[[str], object | None],
    said: Said,
    report_once: Callable[[str, str], object],
) -> None:
    """The driver's step at the end of every `--yes` pass (R8). *load* gives a runner or None
    (it reports why itself); *report_once(key, line)* warns once per key. Soft: a runner's
    error is one warning, and a runner without the protocol is silent."""
    for name, items in sorted(pass_items(ports, facts, batches).items()):
        runner = load(name)
        if runner is None:
            continue
        try:
            lines = show(ports, runner, items, said)
        except Exception as exc:  # noqa: BLE001 - showing is upkeep, never the pass's work
            report_once(
                f"tabs\0{name}\0{exc}",
                f"runner `{name}` could not show its workers: {failure(exc)}",
            )
            continue
        for line in lines or ():
            ports.err_console(f"warning: {line}", markup=False, soft_wrap=True)


@contextmanager
def showing_after(ports: DriverPorts, runner: object, facts: Facts, batch: Batch) -> Iterator[None]:
    """Show *batch*'s recorded worker once the block (its forge writes) ends, by a return or
    by an `Exception` such as a failed member label (R9); the block's own error still comes
    out. A stop request (`KeyboardInterrupt`, `SystemExit`) shows nothing, and an interrupt
    while showing leaves the forge writes done."""
    try:
        yield
    except Exception:
        show_batch(ports, runner, facts, batch)
        raise
    show_batch(ports, runner, facts, batch)


def show_batch(ports: DriverPorts, runner: object, facts: Facts, batch: Batch) -> None:
    """Show *batch*'s worker after a command recorded its event (R9): visible, or why not.
    Soft: nothing here changes what the command did."""
    repo = batch_repo(batch, facts)
    if repo is None:
        return
    ref = SessionRef(batch_item_id(repo, batch.id), None, tab_title(batch))
    try:
        views = (
            runner.show_sessions([_item(ports, repo, batch, ref)])
            if ports.session_supports(runner, "presenter")
            else None
        )
    except Exception as exc:  # noqa: BLE001 - the command's work is done and recorded
        ports.err_console(
            f"warning: could not show batch {batch.id}'s worker: {failure(exc)}", markup=False
        )
        return
    for view in (views or {}).values():
        if view.visible:
            ports.console(
                f"shown: batch {batch.id} in tab {view.tab!r} of space {view.space!r} "
                f"(terminal {view.handle})",
                markup=False,
            )
    for line in new_lines(views or {}, {}):
        ports.err_console(f"warning: {line}", markup=False, soft_wrap=True)
    if views is not None and ref.item not in views:  # R7: the worst case, said too
        ports.err_console(
            f"warning: runner `{getattr(runner, 'name', '?')}` reports no live session for "
            f"{ref.item} (recorded handle {effective_handle(batch) or ref.item}); if it "
            f"ended, recover it with `fr triage batch replace {batch.id} --recover --harness "
            "<harness> --model <model> --reason <why>`",
            markup=False,
            soft_wrap=True,
        )
