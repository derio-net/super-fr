"""Show batch workers in Herdr tabs and confirm it (spec 2026-12-batch-herdr-visible-workers).

The Herdr window shows an hc terminal when the terminal carries `herdr.space=<space id>`.
fr sets that label on a batch worker that has no pane, then believes only the window: a
worker is visible once `herdr-app ls` lists its terminal in a pane, by address and by hc name
(R3). A label, a launch or a rename is never taken for a tab.

- **The driver's space (R1).** The space of the pane that holds the terminal fr runs in
  (`HC_TERMINAL_ID`), else of its nearest ancestor by hc `parent` that is in a pane. A terminal
  is in a pane only when the window lists it once, by address and by hc name, and also lists
  the space its own `herdr.space` label names: that proves the window shows this hc core. The
  space is the one that lists the pane, so a tab a person moved counts where it is now. No
  space: no label is written (R2).
- **Identity (R13, R14).** A worker is the one live terminal labelled `fr_item=<item id>`;
  two or more are left alone and reported (R10). No other terminal is ever labelled.
- **Keep (R6a).** Herdr turns hc's `keep` on for a terminal it shows; fr turns it off for each
  worker in a pane, so a worker whose shell dies ends as a hidden one does.
- **Names (R4).** A tab is named only while its name is its position (nobody named it), it
  holds only the worker, and fr put the worker there in this call or never named it (no
  `fr_tab` label). A confirmed name is recorded as the label `fr_tab=<name>`.

Nothing here sends input to a terminal, starts, stops or restarts one, or changes focus (R5).
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from fr_dispatch.protocols import SessionView

from fr_herdr import _app, _hc, hc_session

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from fr_herdr._app import Space, Tab

WAIT_SECONDS = 10.0
"""How long one call waits, in total, for the window to list the workers it may wait for."""
YOUNG_MS = 60_000
"""A worker younger than this (hc's `created_ms`) is waited for without a label this call."""
POLL_SECONDS = 0.25

_clock = time.monotonic
_sleep = time.sleep


def _now_ms() -> int:
    return int(time.time() * 1000)


def _labels(info: dict[str, Any]) -> dict[str, Any]:
    labels = info.get("labels")
    return labels if isinstance(labels, dict) else {}


def placement(spaces: Sequence[Space], address: str, name: object) -> tuple[Space, Tab] | None:
    """The space and tab of the pane that holds terminal *address*: the window lists it once,
    by that address and by hc name *name* together; else None. The same address under another
    name (another core's terminal) is not this one."""
    hits: list[tuple[Space, Tab]] = [
        (space, tab)
        for space in spaces
        for tab in space.tabs
        for pane in tab.panes
        if pane.terminal == address and pane.name == name
    ]
    return hits[0] if len(hits) == 1 else None


def _pane_space(spaces: Sequence[Space], info: dict[str, Any]) -> tuple[Space | None, str]:
    """R1's test for one terminal (`hc get` JSON): the space whose pane holds it, when the
    window also lists the space its own `herdr.space` label names; else None and why not."""
    address = info.get("address")
    where = placement(spaces, str(address), info.get("name"))
    if where is None:
        return None, "no pane"
    label = _labels(info).get("herdr.space")
    if not label:
        return None, f"terminal {address} is in a pane but has no herdr.space label"
    if not any(s.id == label for s in spaces):
        return None, (
            f"terminal {address} is in a pane, but its label herdr.space={label} names a space "
            "this Herdr window does not list"
        )
    return where[0], ""


def driver_space(spaces: Sequence[Space]) -> tuple[str | None, str]:
    """The id of the space that shows the driver (R1), else None and the reason."""
    own = os.environ.get("HC_TERMINAL_ID")
    if not own:
        return None, "fr does not run in an hc terminal (HC_TERMINAL_ID is unset)"
    seen: list[str] = []
    address = own
    refused = ""  # why the nearest terminal that is in a pane did not count
    while True:
        if address in seen:
            return None, f"the parents of terminal {own} loop ({' > '.join([*seen, address])})"
        seen.append(address)
        try:
            info = hc_session.get(address)
        except _hc.HcError as exc:
            if exc.kind not in ("not_found", "finished"):
                raise
            return None, f"hc has no live terminal {address}, the parent fr looked for"
        space, why = _pane_space(spaces, info)
        if space is not None:
            return space.id, ""
        refused = refused or ("" if why == "no pane" else why)
        parent = info.get("parent")
        if not parent:
            return None, refused or (
                f"neither terminal {own} nor a terminal it was started from is in a pane of "
                "this Herdr window"
            )
        address = str(parent)


def dispatch_space() -> str | None:
    """The space a new worker's `hc run` is labelled with, or None (R1, R2). It never raises
    on hc or the window: showing a worker cannot fail its dispatch (R6)."""
    if not os.environ.get("HC_TERMINAL_ID"):
        return None
    try:
        return driver_space(_app.window())[0]
    except _app.WindowError, _hc.HcError:
        return None


def tab_name(item_id: str, payload: Mapping[str, object]) -> str:
    """The name fr gives the item's tab: its payload's `tab`, else the run part of its id."""
    return str(payload.get("tab") or item_id.rsplit("/", 1)[-1])


def live_terminals(item_id: str) -> list[str]:
    """The addresses of the live terminals labelled `fr_item=<item id>` (one hc ls). A
    terminal that is not finished and has no address is unreadable, as `find_terminal` reads
    it: never "no session"."""
    found = []
    for entry in _hc.terminals(_hc._run_hc(["ls", "--label", f"fr_item={item_id}"])):
        if entry.get("state") == "finished":
            continue
        if not entry.get("address"):
            raise _hc.HcError(f"hc ls lists a terminal with no address: {entry!r}", "unreadable")
        found.append(str(entry["address"]))
    return found


def _read(address: str) -> dict[str, Any]:
    """`hc get` of *address*; an answer that names no address is unreadable."""
    info = hc_session.get(address)
    if not info.get("address"):
        raise _hc.HcError(f"hc get {address} answered no address: {info!r}", "unreadable")
    return info


@dataclass
class _Worker:
    item: str
    tab: str
    info: dict[str, Any]
    labelled: bool = False  # fr set `herdr.space` in this call
    waited: bool = False  # the window listed no pane for it at the call's first read
    where: tuple[Space, Tab] | None = None
    reason: str = ""
    warnings: list[str] = field(default_factory=list)

    @property
    def address(self) -> str:
        return str(self.info["address"])


def show(wants: Sequence[tuple[str, str]]) -> dict[str, SessionView]:
    """Show each `(item id, tab name)`'s worker and say whether the window lists it (R3).

    One window read and one hc listing per item; an item with no live terminal is left out.
    A worker without a pane and without `herdr.space` gets the driver's space; one that has
    the label keeps it. The window is then polled for the workers fr labelled now, or that are
    younger than a minute, against one deadline for all of them."""
    views: dict[str, SessionView] = {}
    try:
        spaces: tuple[Space, ...] | None = _app.window()
        unseen = ""
    except _app.WindowError as exc:
        spaces, unseen = None, str(exc)
    target: list[tuple[str | None, str]] = []  # the driver's space, read once
    workers: list[_Worker] = []
    for item, tab in wants:
        address: str | None = None
        try:
            live = live_terminals(item)
            if not live:
                continue
            if len(live) > 1:
                views[item] = SessionView(
                    item, None, False,
                    reason=f"{len(live)} live terminals carry fr_item={item} "
                    f"({', '.join(live)}): fr changed none of them",
                )  # fmt: skip
                continue
            address = live[0]
            worker = _Worker(item, tab, _read(address))
            if spaces is None:
                worker.reason = unseen
            elif (where := placement(spaces, address, worker.info.get("name"))) is not None:
                worker.where = where
            elif label := _labels(worker.info).get("herdr.space"):
                if _now_ms() - int(worker.info.get("created_ms") or 0) >= YOUNG_MS:
                    worker.reason = (
                        f"it carries herdr.space={label}, but the Herdr window lists no pane for it"
                    )
            else:
                if not target:
                    target.append(driver_space(spaces))
                space, why = target[0]
                if space is None:
                    worker.reason = f"no space to show it in: {why}"
                else:
                    # A new tab: the old tab's `fr_tab` goes with it (`key=` removes a label,
                    # measured on hc 0.1.23), so a later call still names this one.
                    _hc._run_hc(["label", address, f"herdr.space={space}", "fr_tab="])
                    worker.labelled = True
            workers.append(worker)
        except (_hc.HcError, _app.WindowError) as exc:
            views[item] = SessionView(item, address, False, reason=_reach(str(exc), address))
    _wait(spaces, [w for w in workers if w.where is None and not w.reason])
    _keep_off([w for w in workers if w.where is not None])
    _name([w for w in workers if w.where is not None])
    for w in workers:
        shown_in, shown_as = w.where if w.where is not None else (None, None)
        views[w.item] = SessionView(
            w.item, w.address, w.where is not None,
            tab=shown_as.name if shown_as else None, space=shown_in.name if shown_in else None,
            reason=_reach(w.reason, w.address) if w.reason else "", warnings=tuple(w.warnings),
        )  # fmt: skip
    return views


def _reach(reason: str, address: str | None) -> str:
    """*reason*, and how the operator reaches the worker without a tab (R7)."""
    return f"{reason}; reach terminal {address} with `hc attach {address}`" if address else reason


def _wait(spaces: tuple[Space, ...] | None, waiting: list[_Worker]) -> None:
    """Poll the window until it lists each of *waiting* in a pane, or the deadline."""
    if spaces is None:
        return
    deadline = _clock() + WAIT_SECONDS
    while waiting and _clock() < deadline:
        _sleep(POLL_SECONDS)
        try:
            spaces = _app.window()
        except _app.WindowError as exc:
            for w in waiting:
                w.reason = str(exc)
            return
        for w in waiting:
            w.waited = True
            w.where = placement(spaces, w.address, w.info.get("name"))
        waiting = [w for w in waiting if w.where is None]
    for w in waiting:
        w.reason = f"the Herdr window listed no pane for it within {WAIT_SECONDS:g} seconds"


def _keep_off(shown: list[_Worker]) -> None:
    """Turn hc's `keep` off for each worker in a pane (R6a): one that got its pane in this call
    always, since Herdr turns it on after fr read it; another when it reads on."""
    for w in shown:
        if not w.waited and w.info.get("keep") is False:
            continue
        try:
            reply = _hc._run_hc(["keep", w.address, "--off"])
        except _hc.HcError as exc:
            reply = {"error": str(exc)}
        if reply.get("keep") is not False:
            w.warnings.append(
                f"fr could not turn hc's keep off for terminal {w.address} "
                f"({reply.get('error') or 'hc did not say it is off'}): if its shell dies, hc "
                "brings it back as a shell and the driver cannot see that the worker ended"
            )


def _unnamed(w: _Worker) -> bool:
    assert w.where is not None
    _, tab = w.where
    mine = [p.terminal for p in tab.panes] == [w.address]
    never_named = not _labels(w.info).get("fr_tab")  # an empty `fr_tab` is none
    return (w.labelled or never_named) and tab.name == str(tab.position) and mine


_GONE_WHILE_NAMING = "its pane went away while fr checked its tab"


def _name(shown: list[_Worker]) -> None:
    """Name the tab of each worker R4 allows, confirm it in the window, record `fr_tab`.

    The rule is checked again on a listing read just before the renames: a person may have
    named the tab while fr waited for another worker. With no such read, nothing is renamed."""
    candidates = [w for w in shown if _unnamed(w)]
    if not candidates:
        return
    try:
        now = _app.window()
    except _app.WindowError as exc:
        for w in candidates:
            w.warnings.append(f"fr did not name its tab {w.tab!r}: {exc}")
        return
    renamed: list[_Worker] = []
    for w in candidates:
        fresh = placement(now, w.address, w.info.get("name"))
        if fresh is None:  # R3: the newest listing decides
            w.where, w.reason = None, _GONE_WHILE_NAMING
            continue
        w.where = fresh
        if not _unnamed(w):
            continue
        try:
            _app.name_tab(w.where[1].id, w.tab)
        except _app.WindowError as exc:
            w.warnings.append(f"fr could not name its tab {w.tab!r}: {exc}")
            continue
        renamed.append(w)
    if not renamed:
        return
    try:
        spaces = _app.window()
    except _app.WindowError as exc:
        for w in renamed:
            w.warnings.append(f"fr could not confirm the name of its tab {w.tab!r}: {exc}")
        return
    for w in renamed:
        where = placement(spaces, w.address, w.info.get("name"))
        if where is None:
            w.where, w.reason = None, _GONE_WHILE_NAMING
            continue
        if where[1].name != w.tab:
            w.warnings.append(f"fr could not confirm the name of its tab {w.tab!r}")
            continue
        w.where = where
        try:
            _hc._run_hc(["label", w.address, f"fr_tab={w.tab}"])
        except _hc.HcError as exc:
            w.warnings.append(f"fr named its tab but could not label it fr_tab: {exc}")


def hidden_notes(infos: Sequence[dict[str, Any]]) -> dict[str, str]:
    """For each terminal (`hc get` JSON) the window lists in no pane, or when fr cannot tell,
    the words the board adds to its note, by address (R11). One window read; reads only."""
    if not infos:
        return {}
    try:
        spaces = _app.window()
    except _app.WindowError as exc:
        return {
            str(i["address"]): f"fr cannot tell whether a Herdr tab shows it ({exc}); reach it "
            f"with `hc attach {i['address']}`"
            for i in infos
        }
    return {
        str(i["address"]): f"hidden, in no Herdr tab; reach it with `hc attach {i['address']}`"
        for i in infos
        if placement(spaces, str(i["address"]), i.get("name")) is None
    }
