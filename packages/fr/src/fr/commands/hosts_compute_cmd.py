"""The CPU part of `fr hosts capacity` and `fr hosts release` (spec
2026-12-batch-compute-admission R11, R12): the budget, its holders and its waiters, and the
release of a reservation fr cannot judge. `fr.commands.hosts_capacity_cmd` calls it; it owns no
command of its own.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import typer

from fr.capacity.compute import ComputeCause, on_budget
from fr.capacity.host_compute import ComputeSnapshot, ReleaseRefused, host_compute
from fr.capacity.model import ComputeWaiter, Hold, Unread

COUNTS = (
    "This count of CPUs is apart from the session slots, from a drive's limits and from open "
    "pull requests. It counts only commands started with `fr hosts run` (and fr's own runs that "
    "reserve): a command started without it is not counted."
)
CAUSES: dict[ComputeCause, str] = {
    "budget": "the CPU budget",
    "container": "the container runtime",
    "memory": "memory",
    "outer": "the outer grant",
    "earlier": "an earlier waiter",
}

compute = host_compute
"""The host's CPU ledger; a test builds its own."""


def is_cpu_id(text: str) -> bool:
    """A CPU reservation's id: it starts with `cpu-` and holds no `/`, as every work item id
    does."""
    return text.startswith("cpu-") and "/" not in text


def _age(delta: timedelta) -> str:
    seconds = max(0, int(delta.total_seconds()))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h{seconds % 3600 // 60:02d}m"


def _granted(snap: ComputeSnapshot) -> int:
    return sum(h.granted for h in on_budget(snap.holds))


def _state(snap: ComputeSnapshot, hold: Hold) -> str:
    alive = snap.alive.get(hold.id)
    if alive is None:
        return "changed while it was read: ask again"
    pids = f" (processes {', '.join(map(str, alive.pids))})" if alive.pids else ""
    return f"{alive.state}: {alive.reason}{pids}"


def text(snap: ComputeSnapshot) -> list[str]:
    """The CPU lines of `fr hosts capacity`."""
    budget = snap.limits.budget
    granted = _granted(snap)
    lines = [
        "",
        f"CPUs: {granted} of {budget.budget} granted, {max(0, budget.budget - granted)} free "
        f"(budget: {budget.budget_source})",
        f"one command gets at most {budget.per_command} CPUs ({budget.per_command_source})",
        *snap.notes,
        COUNTS,
    ]
    if snap.holds:
        lines += ["", "CPU holders:"]
        for hold in snap.holds:
            box = "  [container]" if hold.container else ""
            age = _age(snap.taken_at - hold.granted_at)
            lines.append(
                f"  {hold.id}  {hold.command}  {hold.directory}  asked {hold.asked}, "
                f"granted {hold.granted}  {age}{box}  {_state(snap, hold)}"
            )
            if hold.parent is not None:
                lines.append(f"      inside {hold.parent}")
            alive = snap.alive.get(hold.id)
            if alive is not None and alive.state == "unknown":
                lines.append(f"      release it: {snap.release_command(hold)}")
    if snap.queue:
        lines += ["", "CPU waiters, oldest first:"]
        for n, (waiter, cause, reason) in enumerate(snap.queue, 1):
            box = "  [container]" if waiter.container else ""
            age = _age(snap.taken_at - waiter.since)
            held = f"{CAUSES[cause]}: {reason}" if cause else reason
            least = f" (least {waiter.least})" if waiter.least else ""
            lines.append(
                f"  {n}. {waiter.id}  {waiter.command}  {waiter.directory}  asks "
                f"{waiter.asked}{least}  {age}{box}  {held}"
            )
    if snap.freed:
        lines += ["", "CPUs freed now, nothing of their commands is left:"]
        lines += [f"  {h.id}  {h.command}  {h.granted}" for h in snap.freed]
    return lines


def _hold(snap: ComputeSnapshot, hold: Hold) -> dict[str, Any]:
    alive = snap.alive.get(hold.id)
    return {
        "id": hold.id,
        "parent": hold.parent,
        "command": hold.command,
        "tool": hold.tool,
        "directory": hold.directory,
        "asked": hold.asked,
        "least": hold.least,
        "granted": hold.granted,
        "jobs": hold.jobs,
        "container": hold.container,
        "own": hold.own,
        "granted_at": hold.granted_at.isoformat(),
        "age_seconds": int((snap.taken_at - hold.granted_at).total_seconds()),
        "state": alive.state if alive else "changed",
        "detail": alive.reason if alive else None,
        "pids": list(alive.pids) if alive else [],
        "release": snap.release_command(hold) if alive and alive.state == "unknown" else None,
    }


def _waiter(
    snap: ComputeSnapshot, n: int, waiter: ComputeWaiter, cause: ComputeCause | None, why: str
) -> dict[str, Any]:
    return {
        "position": n,
        "id": waiter.id,
        "chain": list(waiter.chain),
        "command": waiter.command,
        "tool": waiter.tool,
        "directory": waiter.directory,
        "asked": waiter.asked,
        "least": waiter.least,
        "container": waiter.container,
        "since": waiter.since.isoformat(),
        "age_seconds": int((snap.taken_at - waiter.since).total_seconds()),
        "cause": cause,
        "reason": why,
    }


def data(snap: ComputeSnapshot) -> dict[str, Any]:
    """The CPU part of `fr hosts capacity --json`, under `compute`."""
    budget = snap.limits.budget
    granted = _granted(snap)
    container = snap.limits.container
    return {
        "budget": {"cpus": budget.budget, "source": budget.budget_source},
        "per_command": {"cpus": budget.per_command, "source": budget.per_command_source},
        "config": str(budget.path),
        "granted": granted,
        "free": max(0, budget.budget - granted),
        "memory": (
            {"unreadable": snap.memory.reason}
            if isinstance(snap.memory, Unread)
            else {"available": snap.memory}
        ),
        "container_cpus": (
            {"unreadable": container.reason} if isinstance(container, Unread) else container
        ),
        "notes": list(snap.notes),
        "counts": COUNTS,
        "holds": [_hold(snap, h) for h in snap.holds],
        "waiters": [_waiter(snap, n, *w) for n, w in enumerate(snap.queue, 1)],
        "freed": [{"id": h.id, "command": h.command, "granted": h.granted} for h in snap.freed],
    }


def _refuse(message: str) -> None:
    typer.echo(f"fr hosts release: {message}", err=True)
    raise typer.Exit(1)


def release(hold_id: str, *, yes: bool) -> None:
    """`fr hosts release cpu-…`: free a reservation fr cannot judge, with `--yes`; without it
    only say what would be done. A command that still runs, or one with reservations nested in
    it, is refused."""
    cap = compute()
    if yes:
        try:
            done = cap.release(hold_id)
        except ReleaseRefused as exc:
            _refuse(str(exc))
            return
        if done.how == "ended":
            typer.echo(f"{hold_id}: nothing of {done.hold.command} was left; its CPUs are freed")
        else:
            typer.echo(f"released the {done.hold.granted} CPUs of {hold_id} ({done.hold.command})")
        return
    snap = cap.look()
    hold = next((h for h in snap.holds if h.id == hold_id), None)
    if hold is None:
        if any(h.id == hold_id for h in snap.freed):
            typer.echo(
                f"{hold_id}: nothing of its command is left, so its CPUs will be freed when "
                "the host's CPUs are next asked for"
            )
            return
        _refuse(f"no CPU reservation {hold_id} is held")
        return
    nested = [h.id for h in snap.holds if h.parent == hold_id]
    if nested:
        _refuse(f"{hold_id} holds reservations nested in it: release {', '.join(nested)} first")
    alive = snap.alive[hold_id]
    if alive.state == "running":
        _refuse(f"{hold_id} still runs: {_state(snap, hold)}")
    typer.echo(
        f"would release the {hold.granted} CPUs of {hold_id} ({_state(snap, hold)}); run again "
        "with --yes to release them"
    )
