"""`HerdrCoreRunner` — run-unit work in herdr-core (hc) terminals (spec
2026-12-herdr-core-runner).

The `herdr` runner's counterpart for a host that runs hc. A batch is one login shell
named `agent_name(item id)`, labelled `fr_item=<item id>`, in the item's stable primary
checkout and started `--outlive-parent`; the harness runs inside that shell, on a session
id fr chose, so the terminal's address survives a restart and a replacement (spec
"Shell-hosted terminals"). Dispatch returns the address once hc reports the brief's turn
started.

- **One subprocess seam.** Every hc call goes through `fr_herdr._hc._run_hc`; tests
  replace it with the captures under `tests/fixtures/hc/`.
- **Identity.** The terminal is found by name and confirmed by its `fr_item` label; an
  adopted terminal with another name is found by a scan for that label. A terminal whose
  label is another item's is never this item's (R5).
- **Placement.** `where=<space> / <tab>`: the item's `group` (else the caller's own space)
  and the item id's run segment. hc rewrites `where` when the terminal moves, so it is
  placement, never identity.
- **Status** maps hc's own report (R6): no terminal, `not_found` or `finished` is
  `absent`; `idle`/`working`/`done`/`blocked` map to themselves, `error` is `blocked`, a
  live terminal with no status or an unknown one is `unknown`.
"""

from __future__ import annotations

import os
import shutil
import uuid
from typing import TYPE_CHECKING, Any

from fr_dispatch.launch import validate_model

from fr_herdr import _hc, hc_session, managed, opencode
from fr_herdr.runner import HARNESSES, agent_name, stable_checkout

if TYPE_CHECKING:
    from collections.abc import Sequence

    from fr_dispatch.work_item import WorkItem

_BUSY = frozenset({"working", "blocked"})


def _labels(info: dict[str, Any]) -> dict[str, Any]:
    labels = info.get("labels")
    return labels if isinstance(labels, dict) else {}


def where_label(item: WorkItem) -> str | None:
    """`<space> / <tab>`: the item's group, else the caller's own space; the tab is the
    item id's run segment. None when the item has no group and the caller has no space."""
    group = item.payload.get("group")
    space = str(group) if group else None
    if space is None:
        own = os.environ.get("HC_TERMINAL_ID")
        if own:
            try:
                mine = str(_labels(hc_session.get(own)).get("where") or "")
            except _hc.HcError:
                mine = ""
            space = mine.split(" / ", 1)[0] or None
    if space is None:
        return None
    return f"{space} / {item.id.rsplit('/', 1)[-1]}"


def find_terminal(item_id: str) -> dict[str, Any] | None:
    """The item's terminal (`hc get` JSON, live or finished), else None (R5): by name,
    confirmed by the `fr_item` label, else a scan of every live terminal for the label."""
    try:
        info = hc_session.get(agent_name(item_id))
    except _hc.HcError as exc:
        if exc.kind != "not_found":
            raise
    else:
        if _labels(info).get("fr_item") == item_id:
            return info
    for entry in _hc._run_hc(["ls"]).get("terminals", []):
        if not isinstance(entry, dict) or entry.get("state") != "live" or not entry.get("address"):
            continue
        try:
            info = hc_session.get(str(entry["address"]))
        except _hc.HcError as exc:
            if exc.kind in ("not_found", "finished"):
                continue
            raise
        if _labels(info).get("fr_item") == item_id:
            return info
    return None


def _remove(address: str) -> None:
    """Best-effort kill and remove of a terminal this dispatch opened; never masks the error."""
    for verb in ("kill", "rm"):
        try:
            _hc._run_hc([verb, address])
        except _hc.HcError:
            pass


class HerdrCoreRunner:
    """The herdr-core runner: takes `unit="run"` items for claude, opencode and omp."""

    name = "herdr-core"
    capabilities: frozenset[str] = frozenset({"git", "tests", "scm", "devcontainer"})
    units: frozenset[str] = frozenset({"run"})

    @classmethod
    def from_env(cls) -> HerdrCoreRunner:
        """Built from the environment alone (`fr_dispatch.registry.load_runner`)."""
        return cls()

    def preflight(self, items: Sequence[WorkItem]) -> str | None:
        if shutil.which("hc") is None:
            return "hc is not on PATH: herdr-core needs the hc CLI"
        if not os.environ.get("HC_TERMINAL_ID"):
            return (
                "not inside an hc terminal (HC_TERMINAL_ID is unset): run `fr triage batch "
                "drive` / `dispatch` from a terminal of herdr-core"
            )
        return None

    def refresh(self) -> None:
        return None  # no cache

    def slot_budget(self) -> int:
        return 1

    def can_dispatch(self, item: WorkItem) -> bool:
        return item.unit in self.units and item.payload.get("harness") in HARNESSES

    def existing_dispatches(self, items: Sequence[WorkItem]) -> set[str]:
        found = set()
        for item in items:
            info = find_terminal(item.id)
            if info is not None and info.get("state") == "live":
                found.add(item.id)
        return found

    def dispatch(self, item: WorkItem) -> str:
        """Open the terminal, start the harness on a session fr chose, submit the brief.

        Returns the terminal's address once hc reports the turn started. A failure after
        the terminal exists kills and removes it before the error is raised: a labelled
        terminal left behind would read as a live dispatch to `existing_dispatches`.
        """
        payload = item.payload
        harness = str(payload["harness"])
        model = str(payload["model"])
        try:
            validate_model(harness, model)
        except ValueError as exc:
            raise hc_session.SessionError(str(exc)) from exc
        checkout = stable_checkout(str(payload.get("checkout") or os.getcwd()))
        name = agent_name(item.id)
        server = managed.server_identity("hc")
        args = [
            "run",
            "--bg",
            "--name",
            name,
            "--cwd",
            checkout,
            "--outlive-parent",
            "--no-notify",
            "--label",
            f"fr_item={item.id}",
        ]
        where = where_label(item)
        if where:
            args += ["--label", f"where={where}"]
        address = str(_hc._run_hc(args)["address"])
        try:
            session = (
                opencode.create_session(model, checkout)
                if harness == "opencode"
                else str(uuid.uuid4())
            )
            d = managed.Descriptor.model_validate(
                {
                    "server": server,
                    "host": "hc",
                    "pane": address,
                    "name": name,
                    "item": item.id,
                    "role": payload.get("kind", "batch"),
                    "branch": str(payload["branch"]),
                    "checkout": checkout,
                    "model": model,
                    "brief": str(payload["brief"]),
                    "harness": harness,
                    "session": session,
                    "checkpoint": "prepared",
                }
            )
            d = managed.handback(d, d.brief)
            with managed.pane_lock(address, "hc"):
                managed.save(d)
                _hc._run_hc(
                    [
                        "send",
                        address,
                        hc_session.quote(hc_session.launch_argv(harness, session, model)),
                    ]
                )
                hc_session.wait_ready(address, harness, session)
                d = d.model_copy(update={"checkpoint": "submission-started"})
                managed.save(d)
                hc_session.submit(address, str(payload["brief"]))
                managed.save(d.model_copy(update={"checkpoint": "active"}))
        except BaseException:
            _remove(address)
            raise
        return address
