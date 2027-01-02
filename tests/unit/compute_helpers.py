"""CPUs held in a test's own scratch ledger, as another command of the host would hold them, and
the helpers that `fr hosts run` starts beside its commands there."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

from fr.capacity.alive import lock_state
from fr.capacity.host_compute import Grant, HostCompute, ask_for, host_compute
from fr.capacity.model import Hold

SLACK = 30.0
"""Time a helper may take beyond three of its own recorded intervals to end by itself."""


def a_hold(hold_id: str, parent: str | None = None, container: bool = False) -> Hold:
    """A hold of one CPU as the ledger has it."""
    return Hold(
        id=hold_id,
        parent=parent,
        command="x",
        tool=None,
        directory="/w",
        asked=1,
        least=1,
        granted=1,
        jobs=1,
        container=container,
        own=False,
        granted_at=datetime(2027, 1, 1, tzinfo=UTC),
    )


def held(cpus: int) -> tuple[HostCompute, Grant]:
    """The ledger and the grant of *cpus* CPUs; `end` it to free them."""
    cap = host_compute()
    ask = ask_for(
        ["other"], {}, "/work", command="other", tool=None, asked=cpus, lowerable=False, workers=1
    )
    grant = cap.claim(ask, 0, lambda _why: None).grant
    assert grant is not None
    return cap, grant


def _live(ledger: Path) -> list[Path]:
    return [p for p in (ledger / "compute").glob("*.use.lock") if lock_state(p) == "held"]


def _interval(lock: Path) -> float:
    """The interval the helper of *lock* last recorded: readings come that far apart."""
    try:
        return float(
            json.loads(lock.with_name(lock.name[: -len(".lock")] + ".json").read_text())["interval"]
        )
    except OSError, ValueError, KeyError, TypeError:
        return 10.0


def no_helper_left(ledger: Path) -> None:
    """Wait until every helper of *ledger* has ended by itself. It ends two readings after its
    command, the second one twenty times as far as the first took, so the bound is three of
    the intervals it records, whatever a loaded host makes them, and a little more."""
    started = time.monotonic()
    while left := _live(ledger):
        bound = SLACK + 3 * max(_interval(p) for p in left)
        if time.monotonic() - started > bound:
            raise AssertionError(
                f"a helper did not end within {bound:g} s: {[p.name for p in left]}"
            )
        time.sleep(0.1)


def end_helpers(ledger: Path) -> None:
    """End every helper of *ledger* that is still there, found by its arguments."""
    if not _live(ledger):
        return
    # `ww`: procps cuts a line at $COLUMNS even into a pipe, and the suite sets it to 200
    out = subprocess.run(
        ["ps", "-axww", "-o", "pid=,command="],
        capture_output=True,
        text=True,
        errors="replace",  # the arguments of any process of the host
    )
    for line in out.stdout.splitlines():
        words = line.split()
        if "fr.capacity.watch" in words and str(ledger) in words:
            try:
                os.kill(int(words[0]), signal.SIGKILL)
            except ProcessLookupError:
                pass
    deadline = time.monotonic() + 10
    while left := _live(ledger):
        if time.monotonic() > deadline:
            raise AssertionError(f"a helper could not be found and ended: {[p.name for p in left]}")
        time.sleep(0.05)
