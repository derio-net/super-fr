"""One reading of every process on the host: pid, parent, start, CPU time, program name and the
reservation ids it carries (spec 2027-01-batch-custom-compute-budget R6, R7).

Processes of every user are read, as a sandboxed browser process on Linux has its files in
`/proc` owned by root. On Linux each comes from `/proc/<pid>/stat` and `environ`, with the time of
its children that ended and were collected. On macOS from one `ps` in the C locale and UTC, whose
environment column is empty for macOS's own programs and for other users' processes: those carry
no id and belong by their parent. An id on another user's line is ignored, as everyone can write
one into the arguments of a process. macOS has no time of collected children.
"""

from __future__ import annotations

import calendar
import os
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from fr.capacity.alive import CARRIED, HOLD_VARIABLE, PS_TIMEOUT, chain_ids, without_variables
from fr.capacity.host import SampleFailed, run_bounded
from fr.capacity.model import Unread
from fr.capacity.use import Proc, Reading

PS = ("ps", "-Eww", "-axo", "pid=,ppid=,uid=,lstart=,time=,command=")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_LINE = re.compile(
    r"\s*(\d+)\s+(\d+)\s+(-?\d+)\s+\w{3} (\w{3})\s+(\d{1,2}) (\d\d):(\d\d):(\d\d) (\d{4})\s+"
    r"(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)\s(.*)"
)

ENDED = "<defunct>"
"""What macOS's `ps` prints as the command of a process that ended and was not collected."""

RunPs = Callable[[Sequence[str], float, Mapping[str, str]], str]


def _ps_line(line: str, me: int) -> Proc | None:
    found = _LINE.fullmatch(line)
    if found is None or found[4] not in MONTHS:
        return None
    pid, ppid, uid, month, day, hh, mm, ss, year, *spent, command = found.groups()
    days, hours, minutes, seconds = spent
    start = calendar.timegm(
        (int(year), MONTHS.index(month) + 1, int(day), int(hh), int(mm), int(ss), 0, 0, 0)
    )
    cpu = ((int(days or 0) * 24 + int(hours or 0)) * 60 + int(minutes)) * 60 + float(seconds)
    # the environment follows the arguments
    carried = CARRIED.findall(command) if int(uid) == me else []
    return Proc(
        pid=int(pid),
        ppid=int(ppid),
        start=float(start),
        cpu=cpu,
        name=os.path.basename(command.split(" ", 1)[0]),
        ids=chain_ids(carried[-1]) if carried else (),
        ended=command.strip() == ENDED,
    )


def parse_ps_tree(text: str, me: int) -> Reading | Unread:
    """The processes in the output of `PS`, C locale and UTC, read by the user *me*. A line fr
    cannot read is passed over."""
    lines = (_ps_line(line, me) for line in text.splitlines())
    found = {p.pid: p for p in lines if p is not None}
    if not found:
        return Unread(reason="ps printed no process fr could read")
    return found


def _proc_entry(entry: Path, ticks: int) -> Proc | None:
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
        start=float(fields[19]),  # ticks since boot, as the kernel keeps it: no clock moves it
        cpu=(int(fields[11]) + int(fields[12])) / ticks,
        name=head.partition("(")[2],
        ids=chain_ids(chains[-1].decode("utf-8", "replace")) if chains else (),
        reaped=(int(fields[13]) + int(fields[14])) / ticks,
        # a process whose first thread ended shows Z too, while its other threads go on
        ended=fields[0] in ("Z", "X") and int(fields[17]) <= 1,
    )


def read_proc(proc: Path, ticks: int) -> Reading | Unread:
    """Every process in *proc* (Linux), *ticks* the clock ticks in a second."""
    try:
        names = os.listdir(proc)
    except OSError as exc:
        return Unread(reason=f"{proc} cannot be listed: {exc.strerror}")
    found: dict[int, Proc] = {}
    for name in names:
        if name.isdigit() and (entry := _proc_entry(proc / name, ticks)) is not None:
            found[entry.pid] = entry
    if not found:
        return Unread(reason=f"no process in {proc} could be read")
    return found


def read_tree(platform: str = sys.platform, run: RunPs = run_bounded) -> Reading | Unread:
    """One reading of every process, now."""
    if platform.startswith("linux"):
        return read_proc(Path("/proc"), os.sysconf("SC_CLK_TCK"))
    if platform == "darwin":
        try:
            text = run(PS, PS_TIMEOUT, {**without_variables(), "TZ": "UTC"})
            return parse_ps_tree(text, os.geteuid())
        except SampleFailed as exc:
            return Unread(reason=str(exc))
    return Unread(reason=f"processes cannot be read on {platform}")
