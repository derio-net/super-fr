"""One reading of every process on the host: pid, parent, start, CPU time, program name and the
reservation ids it carries (spec 2027-01-batch-custom-compute-budget R6, R7).

Processes of every user are read, as a sandboxed browser process on Linux has its files in
`/proc` owned by root. On Linux each comes from `/proc/<pid>/stat` and `environ`, with the time of
its children that ended and were collected. On macOS from one `ps` in the C locale and UTC, whose
environment column is empty for macOS's own programs and for other users' processes: those carry
no id and belong by their parent. macOS has no time of collected children.
"""

from __future__ import annotations

import calendar
import os
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from fr.capacity.alive import HOLD_VARIABLE, PS_TIMEOUT
from fr.capacity.host import SampleFailed, run_bounded
from fr.capacity.model import Unread
from fr.capacity.use import Proc

PS = ("ps", "-Eww", "-axo", "pid=,ppid=,lstart=,time=,command=")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_LINE = re.compile(
    r"\s*(\d+)\s+(\d+)\s+\w{3} (\w{3})\s+(\d{1,2}) (\d\d):(\d\d):(\d\d) (\d{4})\s+"
    r"(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)\s(.*)"
)
_CARRIED = re.compile(rf"(?:^|\s){HOLD_VARIABLE}=(\S*)")

Tree = dict[int, Proc]
RunPs = Callable[[Sequence[str], float, Mapping[str, str]], str]


def _ids(chain: str) -> tuple[str, ...]:
    return tuple(i for i in chain.split(",") if i)


def _ps_line(line: str) -> Proc | None:
    found = _LINE.fullmatch(line)
    if found is None or found[3] not in MONTHS:
        return None
    pid, ppid, month, day, hh, mm, ss, year, days, hours, minutes, seconds, command = found.groups()
    start = calendar.timegm(
        (int(year), MONTHS.index(month) + 1, int(day), int(hh), int(mm), int(ss), 0, 0, 0)
    )
    cpu = ((int(days or 0) * 24 + int(hours or 0)) * 60 + int(minutes)) * 60 + float(seconds)
    carried = _CARRIED.findall(command)  # the environment follows the arguments
    return Proc(
        pid=int(pid),
        ppid=int(ppid),
        start=float(start),
        cpu=cpu,
        name=os.path.basename(command.split(" ", 1)[0]),
        ids=_ids(carried[-1]) if carried else (),
    )


def parse_ps_tree(text: str) -> Tree | Unread:
    """The processes in `ps -Eww -axo pid=,ppid=,lstart=,time=,command=` output, C locale and
    UTC. A line fr cannot read is passed over."""
    found = {p.pid: p for p in map(_ps_line, text.splitlines()) if p is not None}
    if not found:
        return Unread(reason="ps printed no process fr could read")
    return found


def _boot(proc: Path) -> float | None:
    try:
        text = (proc / "stat").read_text()
    except OSError:
        return None
    for line in text.splitlines():
        name, _, value = line.partition(" ")
        if name == "btime" and value.strip().isdigit():
            return float(value)
    return None


def _proc_entry(entry: Path, boot: float, ticks: int) -> Proc | None:
    try:
        stat = (entry / "stat").read_bytes().decode("utf-8", "replace")
    except OSError:
        return None  # gone, or not a process
    head, _, tail = stat.rpartition(")")
    fields = tail.split()
    if len(fields) < 20 or "(" not in head:
        return None
    try:
        environ = (entry / "environ").read_bytes()
    except OSError:
        environ = b""  # another user's, or gone meanwhile: it belongs by its parent
    prefix = f"{HOLD_VARIABLE}=".encode()
    chains = [e[len(prefix) :] for e in environ.split(b"\0") if e.startswith(prefix)]
    return Proc(
        pid=int(entry.name),
        ppid=int(fields[1]),
        start=boot + int(fields[19]) / ticks,
        cpu=(int(fields[11]) + int(fields[12])) / ticks,
        name=head.partition("(")[2],
        ids=_ids(chains[-1].decode("utf-8", "replace")) if chains else (),
        reaped=(int(fields[13]) + int(fields[14])) / ticks,
    )


def read_proc(proc: Path, ticks: int) -> Tree | Unread:
    """Every process in *proc* (Linux), *ticks* the clock ticks in a second."""
    try:
        names = os.listdir(proc)
    except OSError as exc:
        return Unread(reason=f"{proc} cannot be listed: {exc.strerror}")
    boot = _boot(proc)
    if boot is None:
        return Unread(reason=f"{proc}/stat holds no btime")
    found: Tree = {}
    for name in names:
        if name.isdigit() and (entry := _proc_entry(proc / name, boot, ticks)) is not None:
            found[entry.pid] = entry
    if not found:
        return Unread(reason=f"no process in {proc} could be read")
    return found


def read_tree(platform: str = sys.platform, run: RunPs = run_bounded) -> Tree | Unread:
    """One reading of every process, now."""
    if platform.startswith("linux"):
        return read_proc(Path("/proc"), os.sysconf("SC_CLK_TCK"))
    if platform == "darwin":
        env = {k: v for k, v in os.environ.items() if not k.startswith("FR_COMPUTE_")}
        try:
            return parse_ps_tree(run(PS, PS_TIMEOUT, {**env, "TZ": "UTC"}))
        except SampleFailed as exc:
            return Unread(reason=str(exc))
    return Unread(reason=f"processes cannot be read on {platform}")
