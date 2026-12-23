"""The host capacity scenario's helper, run by the candidate's own interpreter.

As the stub `herdr` it replays tests/fixtures/herdr's captures: `tab list` is
`tab-list-all.json` with the tabs replaced by the ones `$STUB_DIR/tabs` names (the shape
unchanged), and a failing herdr is `server-not-running.json`. As the stub `docker` it prints
`2 2055487488`, the `docker info` answer of the 2-CPU, 2 GiB runtime the spec was written
about, or fails as docker does when its daemon is down. `$STUB_DIR/herdr` and
`$STUB_DIR/docker` select the answer.

Its other verbs drive the installed fr's own capacity port, wired as `fr hosts` wires it
(the real herdr runner through fr_dispatch, the real docker sample), with load and memory
held calm so the host the suite runs on cannot make a step wait.
"""

from __future__ import annotations

import json
import multiprocessing
import os
import socket
import sys
import time
from pathlib import Path

HERDR = Path(__file__).resolve().parents[2] / "fixtures" / "herdr"
REPO = "derio-net/demo"


def _stub(name: str) -> str:
    path = Path(os.environ["STUB_DIR"]) / name
    return path.read_text().strip() if path.exists() else "ok"


def stub_herdr(args: list[str]) -> int:
    if _stub("herdr") == "fails":
        sys.stdout.write((HERDR / "server-not-running.json").read_text())
        return 1
    if args[:2] != ["tab", "list"]:
        print("{}")
        return 0
    capture = json.loads((HERDR / "tab-list-all.json").read_text())
    shape = capture["result"]["tabs"][0]
    tabs_file = Path(os.environ["STUB_DIR"]) / "tabs"
    wanted = json.loads(tabs_file.read_text()) if tabs_file.exists() else {}
    capture["result"]["tabs"] = [
        {**shape, "label": f"{REPO}/run/{item}", "agent_status": status, "tab_id": f"w2:t{n}"}
        for n, (item, status) in enumerate(sorted(wanted.items()))
    ]
    print(json.dumps(capture))
    return 0


def stub_docker(args: list[str]) -> int:
    if _stub("docker") == "fails":
        sys.stderr.write(
            "Cannot connect to the Docker daemon at unix:///var/run/docker.sock. "
            "Is the docker daemon running?\n"
        )
        return 1
    print("2 2055487488")
    return 0


def serve(path: str) -> int:
    """A terminal server's socket: listens until killed."""
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(path)
    listener.listen(8)
    while True:
        conn, _ = listener.accept()
        conn.close()


def _capacity():  # noqa: ANN202
    from fr.capacity.host import host_slots, read_container
    from fr.capacity.ledger import FileHostCapacity, ledger_dir
    from fr.capacity.model import Sample
    from fr.capacity.sessions import RunnerAnswers
    from fr.commands import hosts_capacity_cmd as cmd

    return FileHostCapacity(
        root=ledger_dir(),
        slots=host_slots,
        sample=lambda: Sample(load=0.1, memory=0.5, container=read_container()),
        answers=RunnerAnswers(load=cmd.load_runner, item=cmd.work_item),
        clock=cmd.now,
        sleep=time.sleep,
    )


def _request(item: str, container: bool):  # noqa: ANN202
    from fr.capacity.model import Request, SessionRef
    from fr.capacity.sessions import server_place

    return Request(
        session=SessionRef(runner="herdr", item=f"{REPO}/run/{item}"),
        container=container,
        owner="scenario",
        place=server_place("herdr"),
    )


def _held(item: str):  # noqa: ANN202
    full = f"{REPO}/run/{item}"
    return next(h for h in _capacity().settle().holders if h.session.item == full)


def reserve(item: str, *flags: str) -> int:
    """Ask for a slot; with `launch` report the launch attempt over at once."""
    cap = _capacity()
    admission = cap.reserve(_request(item, "container" in flags))
    print(f"{admission.state}: {admission.reason}")
    if admission.holder is not None and "launch" in flags:
        done = cap.launch_over(admission.holder)
        if done.note:
            print(f"note: {done.note}")
    return 0


def _race_one(item: str, barrier, out) -> None:  # noqa: ANN001
    cap = _capacity()
    barrier.wait()
    out.put((item, cap.reserve(_request(item, False)).state))


def race(count: str) -> int:
    """`count` processes ask for a slot at once; print each state."""
    ctx = multiprocessing.get_context("spawn")
    barrier, out = ctx.Barrier(int(count)), ctx.Queue()
    procs = [
        ctx.Process(target=_race_one, args=(f"racer-{n}", barrier, out)) for n in range(int(count))
    ]
    for proc in procs:
        proc.start()
    for proc in procs:
        proc.join(120)
    for item, state in sorted(out.get(timeout=10) for _ in procs):
        print(f"{item} {state}")
    return 0 if all(p.exitcode == 0 for p in procs) else 1


def waiters() -> int:
    """The queue, oldest first."""
    for waiter, _reason in _capacity().settle().queue:
        print(waiter.session.item.rsplit("/", 1)[-1])
    return 0


def release(item: str) -> int:
    """Drop a slot through the port, as a caller whose session ended would see it freed."""
    holder = _held(item)
    _capacity().release(holder.session, holder.token)
    return 0


def reset() -> int:
    from fr.capacity.ledger import ledger_dir

    (ledger_dir() / "capacity.json").unlink(missing_ok=True)
    return 0


VERBS = {
    "stub-herdr": lambda args: stub_herdr(args),
    "stub-docker": lambda args: stub_docker(args),
    "serve": lambda args: serve(*args),
    "reserve": lambda args: reserve(*args),
    "race": lambda args: race(*args),
    "waiters": lambda args: waiters(),
    "release": lambda args: release(*args),
    "reset": lambda args: reset(),
}

if __name__ == "__main__":
    sys.exit(VERBS[sys.argv[1]](sys.argv[2:]))
