"""`fr hosts capacity` and `fr hosts release`: the host's one count of agent sessions
(spec 2026-12-batch-host-capacity R9, R10), and its CPU budget beside it
(2026-12-batch-compute-admission R11, R12, in `fr.commands.hosts_compute_cmd`).

This module is a sanctioned soft point into `fr_dispatch` (`tests/unit/test_import_direction.py`
`_SOFT_POINTS`): `load_runner` and `work_item` import it inside a function, behind
`importlib.util.find_spec("fr_dispatch")`. Without it every runner is "not installed".

Exit codes: 0 shown, released or a release previewed; 1 a release refused; 2 a ledger, its
lock, `hosts.yaml` or `compute.yaml` cannot be used, one line for each count it leaves unread.
"""

from __future__ import annotations

import importlib.util
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any, NoReturn, get_args

import typer

from fr.capacity.admission import LOAD_LIMIT, MEMORY_FLOOR, busy_reason, container_limit, label
from fr.capacity.host import host_slots, sample_host
from fr.capacity.ledger import FileHostCapacity, Snapshot, ledger_dir
from fr.capacity.model import CapacityError, Container, Holder, NoSlot, Unread
from fr.capacity.sessions import RunnerAnswers, RunnerMissing, server_alive, server_place
from fr.commands import hosts_compute_cmd as cpu

DISPATCH_INSTALL_HINT = (
    "this requires fr-dispatch — install it "
    "(e.g. `uv tool install --with fr-dispatch fr`) and re-run"
)
COUNTS = (
    "It counts only sessions that were reserved: a session started without reserving "
    "is not counted."
)


def now() -> datetime:
    return datetime.now(UTC)


sleep = time.sleep


def load_runner(name: str) -> Any:
    """Build runner *name*; `RunnerMissing` when this fr has none registered under it."""
    if importlib.util.find_spec("fr_dispatch") is None:
        raise RunnerMissing(f"runner `{name}` is not installed: {DISPATCH_INSTALL_HINT}")
    from fr_dispatch.registry import available_runners
    from fr_dispatch.registry import load_runner as _load

    if name not in available_runners():
        raise RunnerMissing(f"runner `{name}` is not installed")
    return _load(name)


def work_item(item_id: str) -> Any:
    """The work item a runner matches its session by: the id, at the level its shape says."""
    if importlib.util.find_spec("fr_dispatch") is None:
        raise RunnerMissing(DISPATCH_INSTALL_HINT)
    from fr_dispatch.work_item import Unit, WorkItem, parent_id

    repo = "/".join(item_id.split("/")[:2])
    for unit in get_args(Unit):
        try:
            return WorkItem(
                id=item_id,
                unit=unit,
                workflow="",
                repo=repo,
                parent=parent_id(item_id),
                inputs=(),
            )
        except ValueError:
            continue
    raise ValueError(f"not a well-formed item id: {item_id!r}")


def _capacity() -> FileHostCapacity:
    return FileHostCapacity(
        root=ledger_dir(),
        slots=host_slots,
        sample=sample_host,
        answers=RunnerAnswers(
            load=load_runner, item=work_item, place=server_place, alive=server_alive
        ),
        clock=now,
        sleep=sleep,
    )


def _unusable(*errors: CapacityError) -> NoReturn:
    for exc in errors:
        typer.echo(f"fr hosts: {' '.join(str(exc).split())}", err=True)
    raise typer.Exit(2) from errors[0]


def _refuse(message: str) -> NoReturn:
    typer.echo(f"fr hosts release: {message}", err=True)
    raise typer.Exit(1)


def _guarded[T](call: Callable[[], T]) -> T:
    try:
        return call()
    except CapacityError as exc:
        _unusable(exc)


def _state(snap: Snapshot, holder: Holder) -> tuple[str, str]:
    answer = snap.answers.get(holder.token)
    if answer is None:
        return "changed", "changed while its runner was asked: ask again"
    if answer.state == "present":
        return answer.state, f"present ({answer.detail})"
    if answer.state == "absent":
        return answer.state, f"absent, kept until its launch is over: {answer.detail}"
    if answer.state == "silent":
        since = holder.silent_since or snap.taken_at
        return answer.state, f"silent for {cpu.age(snap.taken_at - since)}: {answer.detail}"
    if answer.state == "elsewhere":
        return answer.state, f"cannot be asked here: {answer.detail}"
    return answer.state, f"server gone: {answer.detail}"


def _container_held(snap: Snapshot) -> int:
    return sum(h.container for h in snap.holders)


def _warning(snap: Snapshot) -> str | None:
    if not isinstance(snap.sample.container, Container):
        return None
    limit, held = container_limit(snap.sample.container), _container_held(snap)
    if held <= limit:
        return None
    return f"{held} container sessions hold slots, above the container runtime's limit of {limit}"


def _reading(value: object, shown: str) -> str:
    return f"unreadable ({value.reason}); it limits nothing" if isinstance(value, Unread) else shown


def _text(snap: Snapshot) -> list[str]:
    sample = snap.sample
    lines = [
        f"{len(snap.holders)} of {snap.slots.count} slots held ({snap.slots.source})",
        "load "
        + _reading(
            sample.load,
            f"{sample.load:.2f} per CPU (a new session waits above {LOAD_LIMIT})"
            if not isinstance(sample.load, Unread)
            else "",
        ),
        "memory "
        + _reading(
            sample.memory,
            f"{sample.memory:.0%} available (a new session waits under {MEMORY_FLOOR:.0%})"
            if not isinstance(sample.memory, Unread)
            else "",
        ),
    ]
    if isinstance(sample.container, Container):
        limit = container_limit(sample.container)
        lines.append(
            f"container runtime {sample.container.cpus} CPUs, "
            f"{sample.container.memory / 1024**3:.1f} GiB: {limit} container session"
            f"{'s' if limit != 1 else ''} at a time ({_container_held(snap)} held)"
        )
    else:
        lines.append("container runtime " + _reading(sample.container, ""))
    busy = busy_reason(sample)
    if busy:
        lines.append(f"no new session starts now: {busy}")
    lines.append(COUNTS)
    if snap.holders:
        lines += ["", "Holders:"]
        for holder in snap.holders:
            _, shown = _state(snap, holder)
            box = "  [container]" if holder.container else ""
            age = cpu.age(snap.taken_at - holder.reserved_at)
            lines.append(f"  {holder.session.runner}  {holder.session.item}  {shown}  {age}{box}")
            if snap.proposes_release(holder):
                lines.append(f"      release it: {snap.release_command(holder)}")
    if snap.queue:
        lines += ["", "Waiting, oldest first:"]
        for n, (waiter, reason) in enumerate(snap.queue, 1):
            box = "  [container]" if waiter.container else ""
            age = cpu.age(snap.taken_at - waiter.since)
            lines.append(f"  {n}. {label(waiter.session)}  {age}{box}  {reason}")
    if snap.freed:
        lines += ["", "Freed now, their runner says they are absent:"]
        lines += [f"  {label(h.session)}" for h in snap.freed]
    warning = _warning(snap)
    if warning:
        lines += ["", f"Warning: {warning}."]
    return lines


def _when(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _json(snap: Snapshot) -> dict[str, Any]:
    sample = snap.sample

    def reading(value: object, shown: dict[str, Any]) -> dict[str, Any]:
        return {"unreadable": value.reason} if isinstance(value, Unread) else shown

    container: dict[str, Any] = (
        {
            "cpus": sample.container.cpus,
            "memory": sample.container.memory,
            "limit": container_limit(sample.container),
            "held": _container_held(snap),
        }
        if isinstance(sample.container, Container)
        else {"unreadable": sample.container.reason}
    )
    return {
        "slots": {"count": snap.slots.count, "source": snap.slots.source},
        "held": len(snap.holders),
        "load": reading(sample.load, {"per_cpu": sample.load, "limit": LOAD_LIMIT}),
        "memory": reading(sample.memory, {"available": sample.memory, "floor": MEMORY_FLOOR}),
        "container": container,
        "busy": busy_reason(sample),
        "counts": COUNTS,
        "holders": [
            {
                "runner": h.session.runner,
                "item": h.session.item,
                "owner": h.owner,
                "container": h.container,
                "place": h.place,
                "reserved_at": _when(h.reserved_at),
                "launched_at": _when(h.launched_at),
                "age_seconds": int((snap.taken_at - h.reserved_at).total_seconds()),
                "state": _state(snap, h)[0],
                "detail": snap.answers[h.token].detail if h.token in snap.answers else None,
                "silent_since": _when(h.silent_since),
                "release": snap.release_command(h) if snap.proposes_release(h) else None,
            }
            for h in snap.holders
        ],
        "waiters": [
            {
                "runner": w.session.runner,
                "item": w.session.item,
                "owner": w.owner,
                "container": w.container,
                "since": _when(w.since),
                "age_seconds": int((snap.taken_at - w.since).total_seconds()),
                "reason": reason,
            }
            for w, reason in snap.queue
        ],
        "freed": [{"runner": h.session.runner, "item": h.session.item} for h in snap.freed],
        "warning": _warning(snap),
    }


def capacity_cmd(
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
) -> None:
    """Ask the runners, free the slots of absent sessions, then show slots, load, memory,
    the container runtime, holders and waiters; then free the CPUs of ended commands and show
    the CPU budget, its holders and its waiters. When one of the two cannot be read, the other
    is shown, then why (exit 2)."""
    errors: list[CapacityError] = []
    lines: list[str] = []
    try:
        slots = _capacity().settle()
        data = _json(slots)
        lines += _text(slots)
    except CapacityError as exc:
        errors.append(exc)
        data = {"unreadable": str(exc)}
    try:
        cpus = cpu.compute().settle()
        data["compute"] = cpu.data(cpus)
        lines += cpu.text(cpus)
    except CapacityError as exc:
        errors.append(exc)
        data["compute"] = {"unreadable": str(exc)}
    if as_json:
        typer.echo(json.dumps(data, indent=2))
    elif lines:
        typer.echo("\n".join(lines).lstrip("\n"))
    if errors:
        _unusable(*errors)


def release_cmd(
    item: Annotated[
        str, typer.Argument(help="The work item id of the session, or a CPU reservation's id.")
    ],
    runner: Annotated[
        str | None, typer.Option("--runner", help="The runner, when two hold the item.")
    ] = None,
    yes: Annotated[
        bool, typer.Option("--yes", help="Release; without it nothing changes.")
    ] = False,
) -> None:
    """Release a stuck slot after asking its runner again, or a CPU reservation fr cannot
    judge (an id that starts with `cpu-`). Refuses a session that is present or that cannot be
    asked from here, and a command that still runs or holds reservations nested in it."""
    if cpu.is_cpu_id(item):
        _guarded(lambda: cpu.release(item, yes=yes))
        return
    cap = _capacity()
    snap = _guarded(cap.settle if yes else cap.look)
    mine = [
        h for h in snap.holders if h.session.item == item and runner in (None, h.session.runner)
    ]
    if not mine:
        if any(h.session.item == item and runner in (None, h.session.runner) for h in snap.freed):
            done = "is freed" if yes else "will be freed when the host's sessions are next asked"
            typer.echo(f"{item}: its runner says it is absent, so its slot {done}")
            return
        _refuse(f"no slot is held for {item}" + (f" by runner `{runner}`" if runner else ""))
    if len(mine) > 1:
        runners = ", ".join(sorted(h.session.runner for h in mine))
        _refuse(f"{item} is held by runners {runners}: name one with --runner")
    holder = mine[0]
    state, shown = _state(snap, holder)
    if state == "present":
        _refuse(
            f"{label(holder.session)} is {shown}; only a slot whose session is gone is released"
        )
    if state in ("elsewhere", "changed"):
        _refuse(f"{label(holder.session)} {shown}")
    if not yes:
        typer.echo(
            f"would release the slot of {label(holder.session)} ({shown}); "
            "run again with --yes to release it"
        )
        return
    try:
        cap.release(holder)
    except NoSlot as exc:
        _refuse(str(exc))
    except CapacityError as exc:
        _unusable(exc)
    typer.echo(f"released the slot of {label(holder.session)} ({shown})")
