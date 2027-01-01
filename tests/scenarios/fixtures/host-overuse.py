"""The host overuse scenario's helper, run by the candidate's own interpreter.

As the stand-in `sweep` it records its arguments in `$STATE/<TAG>.argv`, starts as many
workers as its last argument says and waits for them. A worker writes `$STATE/run/<tag>.<pid>`,
waits until `$STATE/release-<tag>` exists (at most 90 s, so nothing outlives the scenario), and
removes its file.

As the stub `sysctl` it says that 60 percent of memory is free, so the host's own memory never
makes a step wait.

Its other verbs read the scenario's own ledger, each wait bounded: `sample` prints what is
granted and how many workers run, `wait-*` wait for a count.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

BOUND = 30.0
LIFE = 90.0


def _state() -> Path:
    return Path(os.environ["STATE"])


def _ledger() -> dict:  # type: ignore[type-arg]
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
    run = _state() / "run"
    pids = []
    for entry in run.iterdir() if run.exists() else ():
        name, _, pid = entry.name.rpartition(".")
        if (tag is None or name == tag) and pid.isdigit() and _alive(int(pid)):
            pids.append(int(pid))
    return pids


def worker(tag: str) -> int:
    run = _state() / "run"
    run.mkdir(exist_ok=True)
    mine = run / f"{tag}.{os.getpid()}"
    mine.write_text("")
    release = _state() / f"release-{tag}"
    deadline = time.monotonic() + LIFE
    try:
        while not release.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
    finally:
        mine.unlink(missing_ok=True)
    return 0


def sweep(args: list[str]) -> int:
    tag = os.environ.get("TAG", "sweep")
    (_state() / f"{tag}.argv").write_text(" ".join(args) + "\n")
    me = [sys.executable, __file__, "worker", tag]
    workers = [subprocess.Popen(me) for _ in range(int(args[-1]))]
    return max(w.wait() for w in workers)


def sample() -> int:
    holds = _ledger()["holds"]
    ids = {h["id"] for h in holds}
    granted = sum(h["granted"] for h in holds if h["parent"] is None or h["parent"] not in ids)
    print(f"granted={granted} live={len(_live())}")
    return 0


def _until(what: str, test: object) -> int:
    deadline = time.monotonic() + BOUND
    while time.monotonic() < deadline:
        if test():  # type: ignore[operator]
            return 0
        time.sleep(0.05)
    print(f"not within {BOUND:g} s: {what}; ledger {json.dumps(_ledger())}", file=sys.stderr)
    return 1


def wait_live(tag: str, count: str) -> int:
    return _until(f"{count} live {tag}", lambda: len(_live(tag)) == int(count))


def wait_none(tag: str) -> int:
    return _until(f"no live {tag}", lambda: not _live(tag))


def wait_waiters(count: str) -> int:
    return _until(f"{count} waiters", lambda: len(_ledger()["waiters"]) == int(count))


def wait_holds(count: str) -> int:
    return _until(f"{count} holds", lambda: len(_ledger()["holds"]) == int(count))


def main(argv: list[str]) -> int:
    verb, args = argv[0], argv[1:]
    if verb == "sweep":
        return sweep(args)
    if verb == "worker":
        return worker(args[0])
    if verb == "stub-sysctl":
        print({"kern.memorystatus_level": "60", "hw.memsize": "17179869184"}[args[-1]])
        return 0
    table = {
        "sample": sample,
        "wait-live": wait_live,
        "wait-none": wait_none,
        "wait-waiters": wait_waiters,
        "wait-holds": wait_holds,
    }
    return table[verb](*args)  # type: ignore[operator]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
