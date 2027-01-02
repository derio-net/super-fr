"""CPUs held in a test's own scratch ledger, as another command of the host would hold them."""

from __future__ import annotations

import time
from pathlib import Path

from fr.capacity.alive import lock_state
from fr.capacity.host_compute import Grant, HostCompute, ask_for, host_compute

HELPER_LIFE = 30.0
"""How long a helper may live on after the test: its command's end, then two readings."""


def held(cpus: int) -> tuple[HostCompute, Grant]:
    """The ledger and the grant of *cpus* CPUs; `end` it to free them."""
    cap = host_compute()
    ask = ask_for(
        ["other"], {}, "/work", command="other", tool=None, asked=cpus, lowerable=False, workers=1
    )
    grant = cap.claim(ask, 0, lambda _why: None).grant
    assert grant is not None
    return cap, grant


def no_helper_left(ledger: Path, seconds: float = HELPER_LIFE) -> None:
    """Wait until no helper of the ledger in *ledger* holds its lock; fail after *seconds*."""
    deadline = time.monotonic() + seconds
    while True:
        left = [p.name for p in (ledger / "compute").glob("*.use.lock") if lock_state(p) == "held"]
        if not left:
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"a helper is left {seconds:g} s after the test: {left}")
        time.sleep(0.1)
