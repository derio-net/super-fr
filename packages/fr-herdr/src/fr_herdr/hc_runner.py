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
- **Visible (spec 2026-12-batch-herdr-visible-workers).** `hc run` carries
  `herdr.space=<the driver's space>` when the Herdr window proves it shows this core
  (`hc_visible.dispatch_space`), so the tab opens at once; nothing is checked between the
  start and the return. `show_sessions` confirms, names and keeps (`hc_visible.show`), and a
  blocked worker's note says when no tab shows it.
- **Status** maps hc's own report (R6): no terminal, `not_found` or `finished` is
  `absent`; `idle`/`working`/`done`/`blocked` map to themselves, `error` is `blocked`, a
  live terminal with no status or an unknown one is `unknown`, and so is a terminal whose
  own state is missing or unknown. An answer fr cannot read raises; it is never `absent`.
"""

from __future__ import annotations

import os
import shutil
import sys
import time
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from fr_dispatch.launch import validate_model
from fr_dispatch.protocols import AdoptTarget

from fr_herdr import _hc, hc_session, hc_visible, managed, opencode
from fr_herdr.runner import FR_HARNESSES, HARNESSES, agent_name, stable_checkout

if TYPE_CHECKING:
    from collections.abc import Sequence

    from fr_dispatch.protocols import (
        AlertDelivery,
        CloseOutcome,
        ReplacementOperation,
        ReplacementRequest,
        RestartSummary,
        SessionObservation,
        SessionStatus,
        SessionView,
    )
    from fr_dispatch.work_item import WorkItem

_BUSY = frozenset({"working", "blocked"})


def _labels(info: dict[str, Any]) -> dict[str, Any]:
    labels = info.get("labels")
    return labels if isinstance(labels, dict) else {}


def where_label(item: WorkItem) -> str | None:
    """`<space> / <tab>`: the item's group, else the caller's own space; the tab is the
    item id's run segment. None when the item has no group and the caller has no space."""
    group = item.payload.get("group")
    return where_for(item.id, str(group) if group else None)


def where_for(item_id: str, group: str | None) -> str | None:
    """`where_label` from an item id and its group (None: the caller's own space)."""
    space = group
    if space is None:
        own = os.environ.get("HC_TERMINAL_ID")
        if own:
            try:
                mine = str(_labels(hc_session.get(own)).get("where") or "")
            except _hc.HcError as exc:
                if exc.kind != "not_found":
                    raise
                print(
                    f"warning: hc has no terminal {own} (HC_TERMINAL_ID), so {item_id}'s "
                    "terminal gets no `where` label",
                    file=sys.stderr,
                )
                mine = ""
            space = mine.split(" / ", 1)[0] or None
    if space is None:
        return None
    return f"{space} / {item_id.rsplit('/', 1)[-1]}"


def run_args(
    name: str, checkout: str, item_id: str, where: str | None, space: str | None = None
) -> list[str]:
    """`hc run` for an item's terminal (R3): a login shell named *name* in *checkout*, started
    `--outlive-parent --no-notify`, labelled `fr_item` and, when there is one, `where`; with
    *space*, `herdr.space`, which opens its Herdr tab at once."""
    args = ["run", "--bg", "--name", name, "--cwd", checkout, "--outlive-parent", "--no-notify"]
    args += ["--label", f"fr_item={item_id}"]
    args += ["--label", f"herdr.space={space}"] if space else []
    return args + (["--label", f"where={where}"] if where else [])


def find_terminal(item_id: str) -> dict[str, Any] | None:
    """The item's terminal (`hc get` JSON, live or finished), else None (R5): by name,
    confirmed by the `fr_item` label, else one `hc ls --label fr_item=<id>` and one `hc get`
    of each match that is not `finished`. A `finished` or `not_found` answer is no terminal by
    that name; any other error, and a listing fr cannot read, raises."""
    try:
        info = hc_session.get(agent_name(item_id))
    except _hc.HcError as exc:
        if exc.kind not in ("not_found", "finished"):
            raise
    else:
        if _labels(info).get("fr_item") == item_id:
            return info
    for entry in _hc.terminals(_hc._run_hc(["ls", "--label", f"fr_item={item_id}"])):
        if entry.get("state") == "finished":
            continue
        if not entry.get("address"):
            raise _hc.HcError(f"hc ls lists a terminal with no address: {entry!r}", "unreadable")
        try:
            info = hc_session.get(str(entry["address"]))
        except _hc.HcError as exc:
            if exc.kind in ("not_found", "finished"):
                continue
            raise
        if _labels(info).get("fr_item") == item_id:
            return info
    return None


def status_of(info: dict[str, Any] | None) -> SessionStatus:
    """hc's answer as a `SessionStatus` (R6). Only no terminal or a `finished` one is
    `absent`; a terminal whose state is missing or one fr does not know is `unknown`, never
    `absent` (review t8-r2): the driver would start a second session beside it."""
    if info is None or info.get("state") == "finished":
        return "absent"
    if info.get("state") != "live":
        return "unknown"
    state = hc_session.status_state(info)
    if state == "idle":
        return "idle"
    if state == "working":
        return "working"
    if state == "done":
        return "done"
    if state in ("blocked", "error"):
        return "blocked"
    return "unknown"


_REASONS = ("question", "permission")
_WHERE_MAX = 120


def _place(where: object) -> str | None:
    """The `where` label as one short line of printable text, None when nothing is left of it.
    Any process in a terminal may set its label, and fr puts it into a notice it types into
    the orchestrator, into the driver's output and on the pages."""
    kept = "".join(ch for ch in str(where or "") if ch.isprintable() or ch.isspace())
    line = " ".join(kept.split())
    return (line if len(line) <= _WHERE_MAX else line[: _WHERE_MAX - 1] + "…") or None


def observation_of(info: dict[str, Any] | None) -> SessionObservation:
    """The one reading of hc's answer for an item (spec 2026-12-batch-operator-wait-alerts):
    the status, the reason of a block hc names `question` or `permission` (an `error` and a
    block of another or no kind have none), the time from `status_ms`, the address, the
    `where` label (`_place`) and `hc attach <address>`. `status.msg` is not read (R17)."""
    from fr_dispatch.protocols import SessionObservation

    status = status_of(info)
    if info is None or status == "absent":
        return SessionObservation(status=status)
    raw = info.get("status")
    kind = raw.get("kind") if isinstance(raw, dict) else None
    blocked = hc_session.status_state(info) == "blocked"
    ms = info.get("status_ms")
    address = str(info.get("address") or "") or None
    return SessionObservation(
        status=status,
        reason=kind if blocked and kind in _REASONS else None,
        changed_at=(
            datetime.fromtimestamp(ms / 1000, tz=UTC)
            if isinstance(ms, int) and not isinstance(ms, bool)
            else None
        ),
        handle=address,
        where=_place(_labels(info).get("where")),
        reach=f"hc attach {address}" if address else None,
        background=status in ("idle", "done") and _working_records(info),
    )


_APPS = hc_session.APPS


_working_records = hc_session.working_records


def _remove(address: str, item_id: str, exc: BaseException) -> bool:
    """Kill and remove a terminal this dispatch opened; never masks *exc*. A cleanup step hc
    refuses is attached to *exc* as a note naming the terminal, its label and the command that
    removes it, since a labelled terminal left behind reads as a live dispatch.

    True when the terminal no longer runs anything: hc killed it, removed it, or has no such
    terminal."""
    stopped = False
    for verb in ("kill", "rm"):
        try:
            _hc._run_hc([verb, address])
        except _hc.HcError as err:
            if err.kind == "not_found" or (verb == "kill" and err.kind == "finished"):
                stopped = True
                continue
            exc.add_note(
                f"cleanup: `hc {verb} {address}` failed ({err}); terminal {address} "
                f"(label fr_item={item_id}) may still be there: run `hc kill {address}` and "
                f"`hc rm {address}` before dispatching {item_id} again"
            )
        else:
            stopped = True
    return stopped


def _open(item_id: str, name: str, checkout: str, where: str | None, space: str | None) -> str:
    """`hc run` the item's terminal and return its address.

    A call that fails (a timeout included) or answers no address may still have opened the
    terminal. Only a terminal THIS call created is removed: live, labelled `fr_item=<item id>`,
    named *name*, and created (`created_ms`) at or after the call began. One created before is
    another dispatch's, possibly the batch's working session, and is left alone. When hc refuses
    the name (`name_taken`: a live terminal holds it), the call opened nothing and nothing is
    removed. The SessionError names hc's answer and the label."""
    label = f"fr_item={item_id}"
    began_ms = int(time.time() * 1000)
    cause: BaseException | None = None
    try:
        reply = _hc._run_hc(run_args(name, checkout, item_id, where, space))
    except _hc.HcError as exc:
        if exc.kind == "name_taken":
            raise hc_session.SessionError(
                f"hc run refused: {exc}; a live terminal is already named {name}, possibly "
                f"{item_id}'s session: nothing was opened and nothing was removed"
            ) from exc
        reply, cause = {}, exc
    address = reply.get("address")
    if cause is None and isinstance(address, str) and address:
        return address
    what = f"hc run failed ({cause})" if cause else f"hc run answered no address ({reply!r})"
    error = hc_session.SessionError(f"{what}; the terminal it may have opened is labelled {label}")
    try:
        found = [
            str(e["address"])
            for e in _hc.terminals(_hc._run_hc(["ls", "--label", label]))
            if isinstance(e, dict)
            and e.get("state") == "live"
            and e.get("address")
            and e.get("name") == name
        ]
    except _hc.HcError as exc:
        error.add_note(f"`hc ls --label {label}` failed ({exc}): look for that terminal by hand")
        found = []
    else:
        if not found:
            error.add_note(f"no live terminal is labelled {label}: nothing was left behind")
    for candidate in found:
        created = _created_ms(candidate, error)
        if created is None:
            continue
        if created < began_ms:
            error.add_note(
                f"terminal {candidate} (label {label}) was created before this dispatch: left alone"
            )
            continue
        error.add_note(f"removed terminal {candidate}, which this dispatch opened")
        _remove(candidate, item_id, error)
    if cause is not None:
        raise error from cause
    raise error


def _created_ms(address: str, error: BaseException) -> int | None:
    """When hc created terminal *address* (`created_ms`); None, with a note on *error* naming
    the terminal, when hc cannot say: such a terminal is never removed."""
    try:
        created = hc_session.get(address).get("created_ms")
    except _hc.HcError as exc:
        error.add_note(f"`hc get {address}` failed ({exc}): terminal {address} was left alone")
        return None
    if isinstance(created, int) and not isinstance(created, bool):
        return created
    error.add_note(f"hc gives terminal {address} no creation time: it was left alone")
    return None


def _took_brief(address: str, d: managed.Descriptor) -> dict[str, Any] | None:
    """hc's answer for *address* when the harness fr launched there (*d*) has taken the brief,
    else None. For a terminal dispatch just opened only: its turn count started at 0, so no
    `after` is passed.

    An `hc get` that fails is tried once more (t8-r5); a second failure is None, and the
    caller cleans up as before. Claude blocked at turn 0 reads alike at its trust dialog
    (before the brief) and at a permission prompt inside its first turn: its transcript for
    fr's session id tells them apart (t8-r3), since Claude writes one only once a session
    started on the brief."""
    from fr_herdr import hc_restart

    for attempt in (1, 2):
        try:
            info = hc_session.get(address)
        except _hc.HcError:
            if attempt == 2:
                return None
            continue
        break
    if hc_session.took_brief(info, d.harness, d.session):
        return info
    if (
        d.harness == "claude"
        and hc_session.harness_in_foreground(info, d.harness, d.session)
        and hc_restart.has_session_file(d, d.checkout)
    ):
        return info
    return None


def _repair_commands(address: str, d: managed.Descriptor, reserved: str | None) -> str:
    """The commands that reconcile a kept, pending dispatch: `fr-herdr repair` makes the
    descriptor active, and for a batch `fr triage batch dispatch --repair` records the
    dispatch event (t8-r2), with `--reserved-version` when the repo reserves one."""
    commands = f"`fr-herdr repair {address} --yes`"
    run = d.item.rsplit("/", 1)[-1]
    if run.startswith("batch-"):
        batch = f"fr triage batch dispatch {run.removeprefix('batch-')} --repair --yes"
        batch += f" --handle {address}"
        if reserved:
            batch += f" --reserved-version {reserved}"
        commands += f", then `{batch}` to record the dispatch event,"
    return commands


def _keep_taken(
    address: str,
    d: managed.Descriptor,
    info: dict[str, Any],
    exc: BaseException,
    reserved: str | None = None,
) -> str:
    """The dispatch failed after the session took the brief (gh#2072): keep the terminal, which
    is doing the batch's work. A failure records the dispatch (descriptor `active`, address
    returned) and warns; an interrupt (anything not an `Exception`) keeps the descriptor at its
    pending checkpoint, notes it and goes on."""
    seen = f"status {hc_session.status_state(info) or 'none'}, turn {hc_session.turn_count(info)}"
    kept = (
        f"{d.harness} in terminal {address} (label fr_item={d.item}) already took the brief "
        f"({seen}): the terminal was kept and its descriptor stays at {d.checkpoint}; "
        f"{_repair_commands(address, d, reserved)} once you have looked at the terminal"
    )
    if not isinstance(exc, Exception):
        exc.add_note(kept)
        raise exc
    try:
        with managed.pane_lock(address, "hc"):
            managed.save(d.model_copy(update={"checkpoint": "active"}))
    except Exception as err:  # noqa: BLE001 - the dispatch's own error is the one to report
        exc.add_note(f"recording the dispatch failed ({err}); {kept}")
        raise exc from err
    print(
        f"warning: dispatch of {d.item} hit an error after {d.harness} in terminal {address} "
        f"took the brief ({seen}): {exc}; the session was kept and recorded as dispatched",
        file=sys.stderr,
    )
    return address


_OPERATOR_SKIPS = ("unreadable:", "pending managed operation")
"""Skips that are no judgement on an idle session: the terminal could not be read, or a failed
operation left its checkpoint. The driver reports each by address (review l-errors-r4)."""


def _needs_operator(address: str, detail: str) -> str:
    if detail.startswith("pending managed operation"):
        return (
            f"{detail}: `fr-herdr repair {address} --yes` for a restart, "
            "`fr triage batch replace <id> --repair` for a replacement"
        )
    return detail


class HerdrCoreRunner:
    """The herdr-core runner: takes `unit="run"` items for claude, opencode and omp."""

    name = "herdr-core"
    capabilities: frozenset[str] = frozenset({"git", "tests", "scm", "devcontainer"})
    units: frozenset[str] = frozenset({"run"})
    harnesses: frozenset[str] = FR_HARNESSES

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
            if status_of(info) != "absent":  # live, or a state fr cannot tell
                found.add(item.id)
        return found

    def dispatch(self, item: WorkItem) -> str:
        """Open the terminal, start the harness on a session fr chose with the brief as its
        first prompt (R3). The brief is read by the shell from a private file (0600) that is
        removed once the harness took it; the line sent holds only the file's path, so the
        brief never reaches the shell's history.

        Returns the terminal's address once hc reports the turn started. A failure after
        the terminal exists kills and removes it before the error is raised: a labelled
        terminal left behind would read as a live dispatch to `existing_dispatches`.

        Except when the session already took the brief (gh#2072): a failure after the launch
        line was sent reads the terminal once more, and a harness fr launched that is working
        on the brief (`hc_session.took_brief`) is the batch's session, doing its work. It is
        never killed: the dispatch is recorded (with a warning naming the failure), and an
        interrupt keeps it pending for `fr-herdr repair`.
        """
        payload = item.payload
        harness = str(payload["harness"])
        model = str(payload["model"])
        hc_session.check_launch_text(harness, model, str(payload["brief"]))
        try:
            validate_model(harness, model)
        except ValueError as exc:
            raise hc_session.SessionError(str(exc)) from exc
        checkout = stable_checkout(str(payload.get("checkout") or os.getcwd()))
        name = agent_name(item.id)
        server = managed.server_identity("hc")
        space = hc_visible.dispatch_space()  # never raises: showing cannot fail a dispatch
        address = _open(item.id, name, checkout, where_label(item), space)
        sent = False
        d: managed.Descriptor | None = None
        session = ""
        try:
            refused = hc_session.wrong_shell(hc_session.get(address), address)
            if refused:
                raise hc_session.SessionError(refused)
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
            brief = str(payload["brief"])
            with managed.pane_lock(address, "hc"):
                managed.save(d)
                # The launch send carries the brief, so the intent is saved before it.
                d = d.model_copy(update={"checkpoint": "submission-started"})
                managed.save(d)
                # The brief is read from a private file, never sent on the line (history).
                line = hc_session.launch_line(address, harness, session, model, brief)
                sent = True  # from here the harness may run the brief, even if the send fails
                _hc._run_hc(["send", address, line])
                if harness == "opencode":
                    # --prompt runs at launch (OpenCode v2.4.4); an OpenCode that only fills
                    # its box gets enter, once the box shows the brief (gh#2072).
                    hc_session.wait_prompt_taken(
                        address, session, on_enter=lambda: hc_session.drop_brief(address)
                    )
                else:
                    hc_session.wait_turn_started(address, harness, session)
                hc_session.drop_brief(address)
                managed.save(d.model_copy(update={"checkpoint": "active"}))
        except BaseException as exc:
            taken = _took_brief(address, d) if sent and d is not None else None
            if taken is not None and d is not None:
                reserved = payload.get("reserved_version")
                return _keep_taken(address, d, taken, exc, str(reserved) if reserved else None)
            if _remove(address, item.id, exc):
                # The terminal no longer runs the harness: a descriptor left at a pending
                # checkpoint would read as an operation to repair (review t8-r6).
                managed.path_for(address, "hc").unlink(missing_ok=True)
            elif managed.path_for(address, "hc").exists():
                exc.add_note(
                    f"the descriptor {managed.path_for(address, 'hc')} is kept, since terminal "
                    f"{address} may still run the harness; `fr-herdr repair {address} --yes` "
                    "reconciles it once you have looked at the terminal"
                )
            raise
        finally:
            hc_session.drop_brief(address)
        return address

    def restart_idle(self, *, exclude: Sequence[str] = ()) -> RestartSummary:
        """The driver's restart: no hc session is restarted (R7). hc cannot show a draft in an
        input box and every exit key discards one, so each eligible session is counted in
        `drafts_unknown` for the driver to report; `fr-herdr restart-idle --discard-drafts`
        and `batch replace --discard-drafts` carry the operator's acknowledgement.

        A terminal fr could not read, and one a failed operation left pending, is reported
        in `failed` with its address and reason, never folded into a count: each needs the
        operator. A listing hc refuses is one `failed` entry naming `hc ls`."""
        from fr_dispatch.protocols import RestartSummary

        from fr_herdr import hc_restart

        try:
            lines = hc_restart.restart_idle(yes=True, exclude=exclude).lines
        except _hc.HcError as exc:
            return RestartSummary(ok=0, skipped=0, failed=(("hc ls", f"unreadable: {exc}"),))
        failed = tuple(
            (ln.pane_id, _needs_operator(ln.pane_id, ln.detail))
            for ln in lines
            if ln.verdict == "fail" or ln.detail.startswith(_OPERATOR_SKIPS)
        )
        skipped = [ln for ln in lines if ln.verdict == "skip" and ln.pane_id not in dict(failed)]
        return RestartSummary(
            ok=0,
            skipped=len(skipped),
            failed=failed,
            age_unreadable=sum(1 for ln in skipped if ln.detail == "age unreadable"),
            drafts_unknown=sum(
                1 for ln in skipped if ln.detail.startswith(hc_restart.DRAFTS_UNKNOWN)
            ),
        )

    def session_statuses(self, items: Sequence[WorkItem]) -> dict[str, SessionStatus]:
        """Each item's status, from hc's own report for its terminal (R6)."""
        return {item.id: observation_of(find_terminal(item.id)).status for item in items}

    def session_notes(self, items: Sequence[WorkItem]) -> dict[str, str]:
        """What a blocked session needs: the kind alone (or its state) for a block, since its
        `status.msg` may be a question's or a prompt's text, which never leaves the session
        (spec 2026-12-batch-operator-wait-alerts R17); an `error` with hc's message. Then,
        after `; `, when no Herdr tab shows it or fr cannot tell, that it is hidden and `hc
        attach <address>` (spec 2026-12-batch-herdr-visible-workers R11). The window is read
        once, only when a session is blocked, and nothing is written."""
        notes: dict[str, str] = {}
        blocked: dict[str, dict[str, Any]] = {}
        for item in items:
            info = find_terminal(item.id)
            seen = observation_of(info)
            if seen.status != "blocked" or info is None:
                continue
            status = info.get("status") or {}
            kind = status.get("kind") or status.get("state")
            msg = status.get("msg") if status.get("state") == "error" else None
            notes[item.id] = f"{kind}: {msg}" if msg else str(kind)
            blocked[item.id] = info
        hidden = hc_visible.hidden_notes(list(blocked.values()))
        for item_id, info in blocked.items():
            if note := hidden.get(str(info["address"])):
                notes[item_id] = f"{notes[item_id]}; {note}"
        return notes

    def show_sessions(self, items: Sequence[WorkItem]) -> dict[str, SessionView]:
        """Show each item's worker in a Herdr tab, named by its payload's `tab` (else its
        run), and say whether the window lists it (`hc_visible.show`). It never sends input,
        starts, stops or kills a terminal, or touches a descriptor (R5, R6)."""
        return hc_visible.show([(i.id, hc_visible.tab_name(i.id, i.payload)) for i in items])

    def session_background(self, items: Sequence[WorkItem]) -> frozenset[str]:
        """The items idle (or done) while a `records` entry (a Claude subagent) works."""
        return frozenset(
            item.id for item in items if observation_of(find_terminal(item.id)).background
        )

    def observe_sessions(self, items: Sequence[WorkItem]) -> dict[str, SessionObservation | str]:
        """One `hc get` per item, read by `observation_of`; an item hc could not be asked
        about has its cause instead, so the others stay (spec
        2026-12-batch-operator-wait-alerts). None read at all is a failed read: it raises."""
        out: dict[str, SessionObservation | str] = {}
        for item in items:
            try:
                info = find_terminal(item.id)
            except _hc.HcError as exc:
                out[item.id] = _hc.cause(exc)
                continue
            out[item.id] = observation_of(info)
        causes = {v for v in out.values() if isinstance(v, str)}
        if causes and all(isinstance(v, str) for v in out.values()):
            raise _hc.HcError("; ".join(sorted(causes)))
        return out

    def alert_orchestrator(self, scope_id: str, text: str) -> AlertDelivery:
        """Give *text* to scope *scope_id*'s orchestrator (`hc_alert`, spec
        2026-12-batch-operator-wait-alerts R11-R14)."""
        from fr_herdr import hc_alert

        return hc_alert.alert(scope_id, text)

    def message(self, item: WorkItem, text: str) -> None:
        """Submit *text* to the item's session, only while it is idle or done (R6); a
        conflict hand-back is saved on the descriptor first, as under classic herdr.

        An idle session is sent to with `--if idle`, so hc itself refuses when it started
        working meanwhile. hc has no such guard for `done`: the status is read again just
        before the send and the send goes only if it is still done with the harness in front (a
        harness that exited while hc still says done would leave the text to its shell). The
        race that remains
        is the instant between that read and hc's own typing; a message landing in a turn
        that began in it is queued by the harness, as any send to a working one is.
        """
        info = find_terminal(item.id)
        if info is None:
            raise hc_session.SessionError(f"no hc terminal is labelled {item.id}")
        address = str(info["address"])
        status = status_of(info)
        if status not in ("idle", "done"):
            raise hc_session.SessionError(
                f"{item.id} is {status}: a message goes only to an idle or done session"
            )
        with managed.pane_lock(address, "hc"):
            d = managed.load(address, "hc")
            if d is not None and d.item == item.id:
                if d.checkpoint != "active":
                    raise hc_session.SessionError("managed message has an unresolved operation")
            # A done one must still have the harness in front too: hc has no `--if done` (t8 R2).
            ours = d is not None and d.item == item.id
            harness = d.harness if ours and d else hc_session.reported_harness(info)
            guard, why = hc_session.send_guard(
                address, status, harness, d.session if ours and d else None
            )
            if why:
                raise hc_session.SessionError(
                    f"{item.id} {why}: a message goes only to an idle or done session"
                )
            if d is not None and d.item == item.id and managed.is_handback(text):
                managed.save(managed.handback(d, text))
            hc_session.submit(address, text, if_status=guard)

    def close(self, item: WorkItem) -> CloseOutcome:
        """Kill and remove the item's terminal, unless it is working or blocked (R6).

        A terminal that finished or was removed between the read and the kill or rm is closed
        (review t8-r7). One whose own state fr cannot tell (neither live nor finished) raises:
        it is neither closed nor absent."""
        info = find_terminal(item.id)
        if info is None:
            return "absent"
        state = info.get("state")
        if state not in ("live", "finished"):
            raise hc_session.SessionError(
                f"terminal {info.get('address')} of {item.id} reports state {state!r}, neither "
                "live nor finished: nothing was closed; inspect it with `hc get`"
            )
        if state == "live" and (
            status_of(info) in _BUSY or hc_session.status_state(info) == "error"
        ):
            return "busy"
        address = str(info["address"])
        for verb in ("kill", "rm") if state == "live" else ("rm",):
            try:
                _hc._run_hc([verb, address])
            except _hc.HcError as exc:
                if exc.kind not in ("finished", "not_found"):
                    raise
        return "closed"

    def replacement_session(self, request: ReplacementRequest) -> ReplacementOperation:
        """The hc operation for *request*: in place (R9), recovery into a new terminal (R10),
        or recovery of a classic herdr batch onto hc (R11)."""
        from fr_herdr import hc_replacement

        return hc_replacement.operation(request)

    def replacement_pending(self, item: str, pane: str) -> ReplacementRequest | None:
        from fr_herdr import hc_replacement

        return hc_replacement.pending(item, pane)

    def describe(self, tab: str) -> AdoptTarget | None:
        """The session in terminal *tab*, or None when hc has no live terminal by it."""
        try:
            info = hc_session.get(tab)
        except _hc.HcError as exc:
            if exc.kind in ("not_found", "finished"):
                return None
            raise
        return self._target(info) if info.get("state") == "live" else None

    def list_sessions(self) -> list[AdoptTarget]:
        out = []
        for entry in _hc.terminals(_hc._run_hc(["ls"])):
            if entry.get("state") == "live" and entry.get("address"):
                target = self.describe(str(entry["address"]))
                if target is not None:
                    out.append(target)
        return out

    @staticmethod
    def _target(info: dict[str, Any]) -> AdoptTarget:
        status = info.get("status")
        harness = _APPS.get(str(status.get("app"))) if isinstance(status, dict) else None
        labels = _labels(info)
        where = str(labels.get("where") or "")
        d = None
        try:
            d = managed.load(str(info["address"]), "hc") if harness else None
        except managed.ManagedError:
            d = None
        fg = hc_session.foreground(info)
        return AdoptTarget(
            tab=str(info["address"]),
            label=str(labels.get("fr_item") or ""),
            group=where.split(" / ", 1)[0] or None,
            agent=str(info.get("name")) if harness else None,
            status=str(hc_session.status_state(info) or "unknown"),
            cwd=str(fg.get("cwd")) if fg and fg.get("cwd") else None,
            session=d.session if d else None,
            harness=harness,
        )

    def adopt(self, item: WorkItem, tab: str) -> str:
        """Label *tab* `fr_item=<item id>` (skipped when already so); the address is the handle."""
        target = self.describe(tab)
        if target is None:
            raise hc_session.SessionError(f"hc has no live terminal {tab}")
        if target.agent is None:
            raise hc_session.SessionError(f"terminal {tab} does not run a reporting harness")
        if target.label != item.id:
            _hc._run_hc(["label", tab, f"fr_item={item.id}"])
        return tab


if TYPE_CHECKING:
    from fr_dispatch.protocols import (
        OrchestratorAlerter,
        Runner,
        SessionActivity,
        SessionAdopter,
        SessionCloser,
        SessionInspector,
        SessionMessenger,
        SessionNotes,
        SessionObserver,
        SessionPresenter,
        SessionReplacer,
        SessionRestarter,
    )

    # Conformance check, as runner.py does: `Runner` is not runtime-checkable, so this
    # assignment is what makes CI's mypy fail when a signature drifts from the protocol.
    _conforms: Runner = HerdrCoreRunner()
    _closes: SessionCloser = HerdrCoreRunner()
    _inspects: SessionInspector = HerdrCoreRunner()
    _notes: SessionNotes = HerdrCoreRunner()
    _activity: SessionActivity = HerdrCoreRunner()
    _messages: SessionMessenger = HerdrCoreRunner()
    _observes: SessionObserver = HerdrCoreRunner()
    _alerts: OrchestratorAlerter = HerdrCoreRunner()
    _adopts: SessionAdopter = HerdrCoreRunner()
    _restarts: SessionRestarter = HerdrCoreRunner()
    _replaces: SessionReplacer = HerdrCoreRunner()
    _presents: SessionPresenter = HerdrCoreRunner()
