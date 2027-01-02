"""The CPU part of `fr hosts capacity` and `fr hosts release` (spec
2026-12-batch-compute-admission R11, R12): the budget, its holders and its waiters, and the
release of a reservation fr cannot judge. `fr.commands.hosts_capacity_cmd` calls it; it owns no
command of its own. Each holder has a line more with what it uses (spec
2027-01-batch-custom-compute-budget R12).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import typer

from fr.capacity.compute import ComputeCause, on_budget
from fr.capacity.host_compute import ComputeSnapshot, ReleaseRefused, host_compute
from fr.capacity.model import ComputeWaiter, Hold, Unread
from fr.capacity.use import describe, duration, remedy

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


def age(delta: timedelta) -> str:
    """How long *delta* is, as the holder and waiter lines say it."""
    return duration(delta.total_seconds())


def _granted(snap: ComputeSnapshot) -> int:
    return sum(h.granted for h in on_budget(snap.holds))


def _state(snap: ComputeSnapshot, hold: Hold) -> str:
    alive = snap.alive[hold.id]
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
            held_for = age(snap.taken_at - hold.granted_at)
            lines.append(
                f"  {hold.id}  {hold.command}  {hold.directory}  asked {hold.asked}, "
                f"granted {hold.granted}  {held_for}{box}  {_state(snap, hold)}"
            )
            if hold.parent is not None:
                lines.append(f"      inside {hold.parent}")
            lines.append(f"      {describe(snap.use[hold.id], hold.granted, budget.per_command)}")
            if snap.alive[hold.id].state == "unknown":
                lines.append(f"      release it: {snap.release_command(hold)}")
    if snap.queue:
        lines += ["", "CPU waiters, oldest first:"]
        for n, (waiter, cause, reason) in enumerate(snap.queue, 1):
            box = "  [container]" if waiter.container else ""
            waits_for = age(snap.taken_at - waiter.since)
            held = f"{CAUSES[cause]}: {reason}" if cause else reason
            least = f" (least {waiter.least})" if waiter.least else ""
            lines.append(
                f"  {n}. {waiter.id}  {waiter.command}  {waiter.directory}  asks "
                f"{waiter.asked}{least}  {waits_for}{box}  {held}"
            )
    if snap.freed:
        lines += ["", "CPUs freed now, nothing of their commands is left:"]
        lines += [f"  {h.id}  {h.command}  {h.granted}" for h in snap.freed]
    return lines


def _use(snap: ComputeSnapshot, hold: Hold) -> dict[str, Any]:
    use = snap.use[hold.id]
    since = None if use.over_for is None else snap.taken_at - timedelta(seconds=use.over_for)
    return {
        "state": use.state,
        "reason": use.reason or None,
        "cpus": use.used,
        "seconds": use.seconds,
        "since": None if since is None else since.isoformat(),
        "measured_in": use.measured_in,
        "ending": use.ending,
        "remedy": (
            remedy(snap.limits.budget.per_command)
            if use.state == "over" and not use.ending
            else None
        ),
    }


def _hold(snap: ComputeSnapshot, hold: Hold) -> dict[str, Any]:
    alive = snap.alive[hold.id]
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
        "state": alive.state,
        "detail": alive.reason,
        "pids": list(alive.pids),
        "release": snap.release_command(hold) if alive.state == "unknown" else None,
        "use": _use(snap, hold),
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


def release(hold_id: str, *, yes: bool) -> None:
    """`fr hosts release cpu-…`: free a reservation fr cannot judge, with `--yes`; without it
    only say what would be done. A command that still runs, or one with reservations nested in
    it, is refused."""
    cap = compute()
    try:
        if yes:
            done = cap.release(hold_id)
        else:
            snap = cap.look()
            done = snap.releasable(hold_id)
    except ReleaseRefused as exc:
        typer.echo(f"fr hosts release: {exc}", err=True)
        raise typer.Exit(1) from exc
    hold = done.hold
    if yes and done.how == "ended":
        typer.echo(f"{hold_id}: nothing of {hold.command} was left; its CPUs are freed")
    elif yes:
        typer.echo(f"released the {hold.granted} CPUs of {hold_id} ({hold.command})")
    elif done.how == "ended":
        typer.echo(
            f"{hold_id}: nothing of its command is left, so its CPUs will be freed when "
            "the host's CPUs are next asked for"
        )
    else:
        typer.echo(
            f"would release the {hold.granted} CPUs of {hold_id} ({_state(snap, hold)}); run "
            "again with --yes to release them"
        )
