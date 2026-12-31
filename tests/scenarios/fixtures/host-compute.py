"""The host compute scenario's helper, run by the candidate's own interpreter.

As the stand-in `pytest` it starts as many workers as its `-n` says (one when it says none)
and waits for them; as a `job` or a `hold` it is one worker. A worker writes
`$STATE/run/<tag>.<pid>`, waits until `$STATE/release-<tag>` exists (at most 90 s, so nothing
outlives the scenario), and removes its file. `STUB_SPLIT=1` makes the stand-in start two
workers that outlive it: one keeps every descriptor it inherited, the lock among them, the
other closes them and starts a session of its own.

As the stub `sysctl` it says `$STUB_MEMORY` percent of memory is free, 60 unless set, so
the host's own memory never makes a step wait.

Its other verbs read the scenario's own ledger, each wait bounded: `sample` prints what is
granted and how many workers run, `wait-*` wait for a count, `race` releases callers together
for the last CPU, `reserve-session` reserves a session slot as `fr hosts` would.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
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
    run.mkdir(exist_ok=True)  # never the scenario's directory again, once it removed it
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


def _count(args: list[str]) -> int:
    for n, arg in enumerate(args):
        if arg in ("-n", "--numprocesses") and n + 1 < len(args):
            return int(args[n + 1])
        for flag in ("-n=", "--numprocesses=", "-n"):
            if arg.startswith(flag) and arg[len(flag) :].isdigit():
                return int(arg[len(flag) :])
    return 1


def stub_pytest(args: list[str]) -> int:
    tag = os.environ.get("TAG", "pytest")
    (_state() / f"{tag}.argv").write_text(" ".join(args) + "\n")
    me = [sys.executable, __file__, "worker", tag]
    if os.environ.get("STUB_SPLIT") == "1":
        # the lock among what it keeps; a session of its own, so no shell that ends the
        # launcher's process group ends it too
        keeper = subprocess.Popen(me, close_fds=False, start_new_session=True)
        closed = subprocess.Popen(
            [
                sys.executable,
                "-c",
                "import os, sys; os.closerange(3, 4096); os.execv(sys.argv[1], sys.argv[1:])",
                sys.executable,
                *me[1:],
            ],
            close_fds=True,
            start_new_session=True,
        )
        (_state() / f"{tag}.split").write_text(f"{keeper.pid} {closed.pid}\n")
        return worker(f"{tag}-launcher")
    workers = [subprocess.Popen(me) for _ in range(max(1, _count(args)))]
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


def _queue() -> list[dict]:  # type: ignore[type-arg]
    return sorted(_ledger()["waiters"], key=lambda w: w["since"])


def waiters() -> int:
    for w in _queue():
        print(w["id"], w["since"])
    return 0


def wait_took_back(gone: str, since: str) -> int:
    """Until the waiter *gone* left and the command asked again took its place first."""

    def back() -> bool:
        queue = _queue()
        return (
            len(queue) == 2 and gone not in [w["id"] for w in queue] and queue[0]["since"] == since
        )

    return _until(f"the place of {gone} taken back", back)


def race(count: str) -> int:
    """`count` callers, held at one door and released together, each asking for one CPU with
    no wait: the codes of those that ended, once all but the winner did."""
    door = _state() / "door"
    callers = [
        subprocess.Popen(
            [
                sys.executable,
                "-c",
                "import os, sys, time\n"
                "while not os.path.exists(sys.argv[1]): time.sleep(0.01)\n"
                "os.execvp('fr', ['fr', 'hosts', 'run', '--wait', '0', '--cpus', '1', '--',"
                " sys.argv[2], sys.argv[3], 'hold', 'race'])\n",
                str(door),
                sys.executable,
                __file__,
            ],
            stdout=subprocess.DEVNULL,  # the winner outlives this verb: it must not hold its pipe
            stderr=subprocess.DEVNULL,
        )
        for _ in range(int(count))
    ]
    door.write_text("")
    deadline = time.monotonic() + BOUND
    while sum(c.poll() is not None for c in callers) < len(callers) - 1:
        if time.monotonic() > deadline:
            break
        time.sleep(0.05)
    codes = sorted(str(c.returncode) for c in callers if c.returncode is not None)
    print(f"ended {' '.join(codes)}; running {sum(c.poll() is None for c in callers)}")
    return 0


def reserve_session(item: str) -> int:
    from fr.capacity.ledger import FileHostCapacity, ledger_dir
    from fr.capacity.model import Container, Request, Sample, SessionRef, Slots
    from fr.capacity.sessions import Answer

    cap = FileHostCapacity(
        root=ledger_dir(),
        slots=lambda: Slots(count=2, source="scenario"),
        sample=lambda: Sample(load=0.1, memory=0.6, container=Container(cpus=4, memory=8 << 30)),
        answers=lambda holders: {h.token: Answer("present") for h in holders},
        clock=lambda: datetime.now(UTC),
        sleep=time.sleep,
    )
    request = Request(
        session=SessionRef(runner="none-installed", item=f"derio-net/demo/run/{item}"),
        container=False,
        owner="scenario",
        place=None,
    )
    print(cap.reserve(request).state)
    return 0


def main(argv: list[str]) -> int:
    verb, args = argv[0], argv[1:]
    if verb == "stub-pytest":
        return stub_pytest(args)
    if verb in ("worker", "hold", "job"):
        return worker(args[0])
    if verb == "stub-docker":
        if args[:1] == ["info"]:
            print("8 8589934592")
            return 0
        return worker("container")
    if verb == "stub-sysctl":
        level = os.environ.get("STUB_MEMORY", "60")
        print({"kern.memorystatus_level": level, "hw.memsize": "17179869184"}[args[-1]])
        return 0
    table = {
        "sample": sample,
        "wait-live": wait_live,
        "wait-none": wait_none,
        "wait-waiters": wait_waiters,
        "wait-holds": wait_holds,
        "waiters": waiters,
        "wait-took-back": wait_took_back,
        "race": race,
        "reserve-session": reserve_session,
    }
    return table[verb](*args)  # type: ignore[operator]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
