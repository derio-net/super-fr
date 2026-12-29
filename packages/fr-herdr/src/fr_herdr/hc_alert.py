"""A notice to the orchestrator over hc (spec 2026-12-batch-operator-wait-alerts R11-R14, R17).

`alert(scope_id, text)` finds the orchestrator, reads it, and only then calls `hc send`:

- **The target (R11)**, looked up for each notice: the one live terminal labelled
  `fr_orchestrator=<scope id>`, else the driver's own terminal (`HC_TERMINAL_ID`) when a coding
  agent runs in front there, else that terminal's `parent`. Two or more labelled terminals do
  not decide, and the outcome says so (`note`). A terminal that carries a batch item
  (`fr_item`) is never a target: fr types into no worker's terminal (R13).
- **Only into an empty box (R12)**: a coding agent fr knows runs in front, it is idle, done or
  working, and `hc_session.input_empty` sees the box empty. A draft, a form, an error, a screen
  fr cannot read or a harness it does not know types nothing.
- **Only plain lines**: a notice that holds a control character other than a newline is not
  typed, since an input box may read one as a key.
- **The guard**: `--if idle` or `--if working`, so hc refuses a status that changed in
  between; a done terminal is read again first (`hc_session.send_guard`). Never `keys`, never
  `--force`.

The reply decides the outcome: `started: true` is delivered; a refusal of hc's (`blocked`,
`status_mismatch`, `not_found`, `finished`) and everything that fails before the send are
undelivered, since nothing was typed; from the send on, a timeout, another error or another
reply is uncertain. A reason names terminals, statuses and causes in fr's own words
(`_hc.cause`) only, never what a terminal shows.
"""

from __future__ import annotations

import os
from typing import Any

from fr_dispatch.protocols import AlertDelivery, AlertOutcome

from fr_herdr import _hc, hc_session

LABEL = "fr_orchestrator"
SEND_TIMEOUT = 62.0
"""Seconds a send may take: hc holds one up to 60 s while a person types in the box."""
_REFUSALS = frozenset({"blocked", "status_mismatch", "not_found", "finished"})
"""hc's refusals of a send: nothing was typed."""


SETTINGS = {
    "omp": "omp's prediction (set `composer.predictions: false` in its settings)",
    "claude": "Claude Code's prompt suggestion (set `promptSuggestionEnabled: false`)",
}
"""What a harness may show in an empty box that plain text cannot tell from a draft, and the
setting that turns it off (R12)."""


class NotTypedError(Exception):
    """Nothing was typed into the orchestrator's terminal, and why: the notice is undelivered."""


class NoTargetError(NotTypedError):
    """No terminal to type into, and why: the notice is undelivered. *gone*: the terminal is
    finished or hc has none by that address."""

    def __init__(self, why: str, gone: bool = False) -> None:
        super().__init__(why)
        self.gone = gone
        self.note: str | None = None


def _get(address: str) -> dict[str, Any]:
    """hc's answer for *address*, live; a terminal that is gone is no target."""
    try:
        info = hc_session.get(address)
    except _hc.HcError as exc:
        if exc.kind in ("not_found", "finished"):
            raise NoTargetError(f"hc has no terminal {address}", gone=True) from exc
        why = f"hc could not read terminal {address} ({_hc.cause(exc)})"
        raise NoTargetError(why) from exc
    if info.get("state") != "live":
        raise NoTargetError(f"terminal {address} finished", gone=True)
    return info


def _item_of(info: dict[str, Any]) -> str | None:
    labels = info.get("labels")
    return str(labels.get("fr_item") or "") or None if isinstance(labels, dict) else None


def _agent(info: dict[str, Any]) -> str | None:
    """The coding agent fr knows that runs in front in the terminal, else None."""
    harness = hc_session.reported_harness(info)
    if harness is None or not hc_session.harness_in_foreground(info, harness):
        return None
    return harness


def _labelled(scope_id: str) -> tuple[list[dict[str, Any]], str | None]:
    """The live terminals labelled for *scope_id* that carry no batch item, and the note when
    two or more of them leave the label undecided."""
    try:
        listed = _hc.terminals(_hc._run_hc(["ls", "--label", f"{LABEL}={scope_id}"]))
    except _hc.HcError as exc:
        raise NoTargetError(f"hc could not list the terminals ({_hc.cause(exc)})") from exc
    found = []
    for entry in listed:
        address = str(entry.get("address") or "")
        if not address or entry.get("state") not in (None, "live"):
            continue
        try:
            info = _get(address)
        except NoTargetError as none:
            if none.gone:  # a finished or removed orchestrator: the label no longer names it
                continue
            raise  # one that cannot be read may be the orchestrator: no other decides
        if _item_of(info) is None:
            found.append(info)
    if len(found) < 2:
        return found, None
    named = ", ".join(str(i["address"]) for i in found)
    note = f"{len(found)} terminals are labelled {LABEL}={scope_id} ({named}): "
    note += "the label does not decide"
    return [], note


def target(scope_id: str) -> tuple[dict[str, Any], str | None]:
    """The orchestrator's terminal (hc's answer for it) and the note to give with the notice;
    raises `NoTargetError` when there is none, with that note."""
    found, note = _labelled(scope_id)
    if found:
        return found[0], None
    try:
        return _fallback(scope_id), note
    except NoTargetError as none:
        none.note = note
        raise


def _fallback(scope_id: str) -> dict[str, Any]:
    """The driver's own terminal when a coding agent runs in front there, else its parent."""
    own = os.environ.get("HC_TERMINAL_ID")
    if not own:
        raise NoTargetError(
            f"no live terminal is labelled {LABEL}={scope_id} and the driver runs in no hc "
            "terminal (HC_TERMINAL_ID is unset)"
        )
    info = _get(own)
    if _agent(info) is None or _item_of(info) is not None:
        parent = str(info.get("parent") or "")
        if not parent:
            why = f"the driver's terminal {own} has no coding agent in front, and no parent"
            raise NoTargetError(why)
        info = _get(parent)
    if _item_of(info) is not None:
        why = f"terminal {info['address']} carries a batch item: no notice goes there"
        raise NoTargetError(why)
    return info


def _guarded(info: dict[str, Any], text: str) -> list[str]:
    """R12: the guarded send's arguments once every check passed; raises `NotTypedError`."""
    address = str(info["address"])
    if bad := hc_session.control(text, allowed="\n"):
        raise NotTypedError(f"the notice holds the control character {bad}: nothing is typed")
    harness = _agent(info)
    if harness is None:
        raise NoTargetError(f"no coding agent fr knows runs in front in terminal {address}")
    status = hc_session.status_state(info)
    if status not in ("idle", "working", "done"):
        kind = (info.get("status") or {}).get("kind") if status == "blocked" else None
        said = f"{status} ({kind})" if kind else str(status)
        raise NotTypedError(f"terminal {address} is {said}: nothing is typed there")
    try:
        empty = hc_session.input_empty(harness, hc_session.read_text(address))
    except _hc.HcError as exc:
        why = f"the screen of terminal {address} could not be read ({_hc.cause(exc)})"
        raise NotTypedError(why) from exc
    shown = f": a draft, or {SETTINGS[harness]}" if harness in SETTINGS else ""
    if empty is False:
        raise NotTypedError(f"the input box of terminal {address} holds text{shown}")
    if empty is None:
        why = f"fr cannot see that the input box of terminal {address} is empty{shown}"
        raise NotTypedError(why)
    try:
        guard, refusal = hc_session.send_guard(address, status, harness)
    except _hc.HcError as exc:
        why = f"terminal {address} could not be read again ({_hc.cause(exc)})"
        raise NotTypedError(why) from exc
    if refusal:
        raise NotTypedError(f"terminal {address} {refusal}")
    return ["send", address, text] + (["--if", guard] if guard else [])


def _send(address: str, args: list[str]) -> tuple[AlertOutcome, str | None]:
    """The send: the outcome and, unless delivered, why. Only a refusal of hc's says that
    nothing was typed."""
    try:
        reply = _hc._run_hc(args, timeout=SEND_TIMEOUT)
    except Exception as exc:  # noqa: BLE001 - it may have typed: never sent again
        if isinstance(exc, _hc.HcError) and exc.kind in _REFUSALS:
            return "undelivered", f"hc refused the send to terminal {address} ({exc.kind})"
        return "uncertain", f"hc send to terminal {address} failed ({_hc.cause(exc)})"
    if reply.get("started") is not True:
        return "uncertain", f"hc send to terminal {address} started no turn"
    return "delivered", None


def alert(scope_id: str, text: str) -> AlertDelivery:
    """Give *text* to scope *scope_id*'s orchestrator; never raises for a failure."""
    address: str | None = None
    note: str | None = None
    try:
        info, note = target(scope_id)
        address = str(info["address"])
        args = _guarded(info, text)
    except NoTargetError as none:  # no valid orchestrator: no terminal is named as one (R14)
        return AlertDelivery("undelivered", str(none), None, none.note or note)
    except NotTypedError as held:
        return AlertDelivery("undelivered", str(held), address, note)
    except Exception as exc:  # noqa: BLE001 - nothing was typed yet, so it is tried again
        why = f"the notice was not sent ({_hc.cause(exc)})"
        return AlertDelivery("undelivered", why, address, note)
    outcome, failure = _send(address, args)
    return AlertDelivery(outcome, failure, address, note)
