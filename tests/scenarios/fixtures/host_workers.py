"""What the host compute and host overuse scenarios' helpers share: a worker that runs until its
release, the scenario's own ledger, and the bounded waits on both.

A worker writes `$STATE/run/<tag>.<pid>`, waits until `$STATE/release-<tag>` exists (at most
90 s, so nothing outlives the scenario), and removes its file.
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path

BOUND = 30.0
LIFE = 90.0


def state() -> Path:
    return Path(os.environ["STATE"])


def ledger() -> dict:  # type: ignore[type-arg]
    path = Path(os.environ["FR_HOST_CACHE_DIR"]) / "compute.json"
    return json.loads(path.read_text()) if path.exists() else {"holds": [], "waiters": []}


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _live(tag: str | None = None) -> list[int]:
    run = state() / "run"
    pids = []
    for entry in run.iterdir() if run.exists() else ():
        name, _, pid = entry.name.rpartition(".")
        if (tag is None or name == tag) and pid.isdigit() and _alive(int(pid)):
            pids.append(int(pid))
    return pids


def worker(tag: str) -> int:
    run = state() / "run"
    run.mkdir(exist_ok=True)  # never the scenario's directory again, once it removed it
    mine = run / f"{tag}.{os.getpid()}"
    mine.write_text("")
    release = state() / f"release-{tag}"
    deadline = time.monotonic() + LIFE
    try:
        while not release.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
    finally:
        mine.unlink(missing_ok=True)
    return 0


def sample() -> int:
    """What is granted, each nested hold within its outer one, and how many workers run."""
    holds = ledger()["holds"]
    ids = {h["id"] for h in holds}
    granted = sum(h["granted"] for h in holds if h["parent"] is None or h["parent"] not in ids)
    print(f"granted={granted} live={len(_live())}")
    return 0


def until(what: str, test: Callable[[], bool], seconds: float = BOUND) -> int:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if test():
            return 0
        time.sleep(0.05)
    print(f"not within {seconds:g} s: {what}; ledger {json.dumps(ledger())}", file=sys.stderr)
    return 1


def wait_live(tag: str, count: str) -> int:
    return until(f"{count} live {tag}", lambda: len(_live(tag)) == int(count))


def wait_none(tag: str) -> int:
    return until(f"no live {tag}", lambda: not _live(tag))


def wait_waiters(count: str) -> int:
    return until(f"{count} waiters", lambda: len(ledger()["waiters"]) == int(count))


def wait_holds(count: str) -> int:
    return until(f"{count} holds", lambda: len(ledger()["holds"]) == int(count))


VERBS: dict[str, Callable[..., int]] = {
    "sample": sample,
    "wait-live": wait_live,
    "wait-none": wait_none,
    "wait-waiters": wait_waiters,
    "wait-holds": wait_holds,
}
"""The verbs both helpers have."""
