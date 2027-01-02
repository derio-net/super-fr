"""The host overuse scenario's helper, run by the candidate's own interpreter.

As the stand-in `sweep` it records its arguments in `$STATE/<TAG>.argv`, starts as many
workers as its last argument says and waits for them. A worker writes `$STATE/run/<tag>.<pid>`,
waits until `$STATE/release-<tag>` exists (at most 90 s, so nothing outlives the scenario), and
removes its file.

As the stub `sysctl` it says that 60 percent of memory is free, so the host's own memory never
makes a step wait.

As `busy-job` it starts one child, which starts 3 workers that keep a CPU busy each until
`$STATE/idle-<TAG>` exists, then wait idle for their release. Each writes its own CPU time and
when it started to `$STATE/cpu/<tag>.<pid>`, which `rate` adds up. As `idle-job` it starts as many
`sleep`s as its last argument says and ends them at its release; as `spin` it keeps one CPU busy
until its release, reserving nothing. As `own-reserve` it reserves CPUs for itself, as this
repo's pytest does, and runs the rest of its arguments inside that reservation.

Its other verbs read the scenario's own ledger, each wait bounded: `sample` prints what is
granted and how many workers run, `wait-*` wait for a count or a text, `use` prints the use of a
hold from `fr hosts capacity --json`, `helper-of` names the helper of a hold.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import signal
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


def _released(tag: str, deadline: float) -> bool:
    return (_state() / f"release-{tag}").exists() or time.monotonic() >= deadline


def busy_worker(tag: str) -> int:
    reports = _state() / "cpu"
    reports.mkdir(exist_ok=True)
    mine = reports / f"{tag}.{os.getpid()}"
    started = time.time()
    deadline = time.monotonic() + LIFE
    idle = _state() / f"idle-{tag}"
    n, said = 0, 0.0
    while not idle.exists() and not _released(tag, deadline):
        n += sum(range(20000))
        if time.time() - said >= 0.2:
            said = time.time()
            mine.write_text(f"{started} {time.process_time()} {said}\n")
    while not _released(tag, deadline):
        time.sleep(0.05)
    return 0


def busy_middle(tag: str) -> int:
    me = [sys.executable, __file__, "busy-worker", tag]
    workers = [subprocess.Popen(me) for _ in range(3)]
    return max(w.wait() for w in workers)


def busy_job(_args: list[str]) -> int:
    tag = os.environ.get("TAG", "busy")
    return subprocess.call([sys.executable, __file__, "busy-middle", tag])


def rate(tag: str) -> int:
    total = 0.0
    for report in (_state() / "cpu").glob(f"{tag}.*"):
        started, cpu, now = map(float, report.read_text().split())
        total += cpu / max(now - started, 0.001)
    print(f"{total:.2f}")
    return 0


def idle_job(args: list[str]) -> int:
    tag = os.environ.get("TAG", "idle")
    sleeps = [subprocess.Popen(["sleep", str(int(LIFE))]) for _ in range(int(args[-1]))]
    deadline = time.monotonic() + LIFE
    try:
        while not _released(tag, deadline):
            time.sleep(0.05)
    finally:
        for child in sleeps:
            child.kill()
            child.wait()
    return 0


def spin(tag: str) -> int:
    deadline = time.monotonic() + LIFE
    n = 0
    while not _released(tag, deadline):
        n += sum(range(20000))
    return 0


def own_reserve(args: list[str]) -> int:
    from fr.capacity.host_compute import ask_for, granted_env, host_compute

    cap = host_compute()
    ask = ask_for(
        args,
        os.environ,
        os.getcwd(),
        command="own",
        tool=None,
        asked=2,
        lowerable=False,
        workers=2,
        own=True,
    )
    claimed = cap.claim(ask, 30, lambda _why: None)
    assert claimed.grant is not None, claimed.reason
    try:
        return subprocess.call(args, env=granted_env(os.environ, claimed.grant))
    finally:
        cap.end(claimed.grant)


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


def _until(what: str, test: object, seconds: float = BOUND) -> int:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if test():  # type: ignore[operator]
            return 0
        time.sleep(0.05)
    print(f"not within {seconds:g} s: {what}; ledger {json.dumps(_ledger())}", file=sys.stderr)
    return 1


def wait_live(tag: str, count: str) -> int:
    return _until(f"{count} live {tag}", lambda: len(_live(tag)) == int(count))


def wait_none(tag: str) -> int:
    return _until(f"no live {tag}", lambda: not _live(tag))


def wait_waiters(count: str) -> int:
    return _until(f"{count} waiters", lambda: len(_ledger()["waiters"]) == int(count))


def wait_holds(count: str) -> int:
    return _until(f"{count} holds", lambda: len(_ledger()["holds"]) == int(count))


def wait_text(path: str, pattern: str, seconds: str = "60") -> int:
    """Wait until the file at *path* holds a line that matches *pattern*."""
    found = re.compile(pattern)

    def seen() -> bool:
        text = Path(path).read_text() if Path(path).exists() else ""
        return any(found.search(line) for line in text.splitlines())

    deadline = time.monotonic() + float(seconds)
    while time.monotonic() < deadline:
        if seen():
            return 0
        time.sleep(0.1)
    print(f"not within {seconds} s: {pattern} in {path}", file=sys.stderr)
    return 1


def _use(hold: str) -> dict:  # type: ignore[type-arg]
    out = subprocess.run(
        ["fr", "hosts", "capacity", "--json"], capture_output=True, text=True, timeout=BOUND
    ).stdout
    holds = json.loads(out)["compute"]["holds"]
    return next(h["use"] for h in holds if h["id"] == hold)


def _said(got: dict) -> int:  # type: ignore[type-arg]
    print(got["state"], got["cpus"], got["measured_in"], got["reason"])
    return 0


def use(hold: str) -> int:
    """The use of *hold* in `fr hosts capacity --json`: state, CPUs, measured in, reason."""
    return _said(_use(hold))


def use_in(hold: str) -> int:
    """`use`, from the `fr hosts capacity --json` on stdin."""
    holds = json.loads(sys.stdin.read())["compute"]["holds"]
    return _said(next(h["use"] for h in holds if h["id"] == hold))


def wait_use(hold: str, state: str, reason: str = "") -> int:
    """Wait until `fr hosts capacity --json` shows *hold* in *state*, its reason with *reason*.
    Its helper's file is watched first, as each `fr` takes about a second to start; fr is asked
    once it agrees."""
    written = Path(os.environ["FR_HOST_CACHE_DIR"]) / "compute" / f"{hold}.use.json"

    def in_file() -> bool:
        try:
            got = json.loads(written.read_text())
        except OSError, ValueError:
            return False
        return got["state"] == state and reason in got["reason"]

    def shown() -> bool:
        if written.exists() and not in_file():
            return False
        got = _use(hold)
        return got["state"] == state and reason in (got["reason"] or "")

    return _until(f"{hold} {state} {reason}", shown, seconds=60)


def parent(hold: str) -> int:
    print(next(h["parent"] for h in _ledger()["holds"] if h["id"] == hold))
    return 0


def _use_locks() -> list[Path]:
    return list((Path(os.environ["FR_HOST_CACHE_DIR"]) / "compute").glob("*.use.lock"))


def _held(path: Path) -> bool:
    try:
        fd = os.open(path, os.O_RDWR)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(fd)
    return False


def _helpers() -> dict[str, int]:
    """The helpers of this scenario's ledger, by hold; not a child a helper forked."""
    out = subprocess.run(
        ["ps", "-axww", "-o", "pid=,ppid=,command="], capture_output=True, text=True
    ).stdout
    root = os.environ["FR_HOST_CACHE_DIR"]
    seen: dict[int, tuple[int, str]] = {}
    for line in out.splitlines():
        words = line.split()
        if "fr.capacity.watch" in words and root in words:
            at = words.index("fr.capacity.watch")
            seen[int(words[0])] = (int(words[1]), words[at + 1])
    return {hold: pid for pid, (ppid, hold) in seen.items() if ppid not in seen}


def helper_of(hold: str) -> int:
    def named() -> bool:
        return hold in _helpers()

    if _until(f"a helper of {hold}", named):
        return 1
    print(_helpers()[hold])
    return 0


def _interval(lock: Path) -> float:
    """The interval the helper of *lock* last recorded."""
    try:
        used = json.loads(lock.with_name(lock.name.removesuffix(".lock") + ".json").read_text())
        return float(used["interval"])
    except OSError, ValueError, KeyError, TypeError:
        return 10.0


def wait_no_helper() -> int:
    """Wait until every helper of this ledger ended by itself: two readings after its command,
    so within three of the intervals it records, however slow this host makes them."""
    started = time.monotonic()
    while True:
        live = [p for p in _use_locks() if _held(p)]
        if not live and not _helpers():
            return 0
        bound = BOUND + 3 * max((_interval(p) for p in live), default=10.0)
        if time.monotonic() - started > bound:
            print(f"a helper did not end within {bound:g} s: {_helpers()}", file=sys.stderr)
            return 1
        time.sleep(0.1)


def kill_helpers() -> int:
    for pid in _helpers().values():
        os.kill(pid, signal.SIGKILL)
    return 0


def main(argv: list[str]) -> int:
    verb, args = argv[0], argv[1:]
    if verb == "sweep":
        return sweep(args)
    if verb == "worker":
        return worker(args[0])
    if verb in ("busy-job", "idle-job", "own-reserve"):
        return {"busy-job": busy_job, "idle-job": idle_job, "own-reserve": own_reserve}[verb](args)
    if verb == "stub-sysctl":
        print({"kern.memorystatus_level": "60", "hw.memsize": "17179869184"}[args[-1]])
        return 0
    table = {
        "sample": sample,
        "wait-live": wait_live,
        "wait-none": wait_none,
        "wait-waiters": wait_waiters,
        "wait-holds": wait_holds,
        "wait-text": wait_text,
        "busy-middle": busy_middle,
        "busy-worker": busy_worker,
        "rate": rate,
        "spin": spin,
        "use": use,
        "wait-use": wait_use,
        "use-in": use_in,
        "parent": parent,
        "helper-of": helper_of,
        "wait-no-helper": wait_no_helper,
        "kill-helpers": kill_helpers,
    }
    return table[verb](*args)  # type: ignore[operator]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
