"""What the host says: how many sessions it takes, and its load, memory and container runtime.

A sample that cannot be read limits nothing (R8), so every reader returns `Unread` with its
reason instead of raising. The slot number is different: a `hosts.yaml` that cannot be used
is an error that grants nothing (R5).
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import yaml

from fr.capacity.model import CapacityError, Container, Sample, Slots, Unread
from fr.models import xdg_config_home
from fr.yamlio import StrictLoader

SYSCTL_TIMEOUT = 3.0
DOCKER_TIMEOUT = 10.0

CpuCount = Callable[[], int | None]
Run = Callable[[Sequence[str], float], str]
"""Runs a command with a timeout and returns its stdout, or raises `SampleFailed`."""


class SampleFailed(Exception):  # noqa: N818 - reads as what happened to the sample
    """A sampling command could not answer; the message is the reason shown."""


def hosts_path() -> Path:
    """`hosts.yaml` beside `models.yaml`, under `$XDG_CONFIG_HOME` when set."""
    return xdg_config_home() / "fr" / "hosts.yaml"


def host_slots(path: Path | None = None, cpus: CpuCount = os.cpu_count) -> Slots:
    """`slots:` of `hosts.yaml`, else half the host's CPUs, at least 1."""
    path = path or hosts_path()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return _half(cpus(), f"no {path}")
    except (OSError, UnicodeDecodeError) as exc:
        raise CapacityError(f"{path} cannot be read: {exc}") from exc
    try:
        doc = yaml.load(text, Loader=StrictLoader)  # noqa: S506 - a safe loader
    except (yaml.YAMLError, ValueError) as exc:  # ValueError: an impossible date
        raise CapacityError(f"{path} is not valid YAML: {' '.join(str(exc).split())}") from exc
    if doc is None:
        doc = {}
    if not isinstance(doc, dict):
        raise CapacityError(f"{path} must be a mapping, not {type(doc).__name__}")
    if "slots" not in doc:
        return _half(cpus(), f"no `slots:` in {path}")
    value = doc["slots"]
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise CapacityError(f"{path}: `slots:` must be a whole number of at least 1, not {value!r}")
    return Slots(count=value, source=f"`slots:` in {path}")


def _half(count: int | None, why: str) -> Slots:
    if not count:
        return Slots(count=1, source=f"1, as the host's CPU count is unknown ({why})")
    return Slots(count=max(1, count // 2), source=f"half of the host's {count} CPUs ({why})")


def run_bounded(argv: Sequence[str], timeout: float) -> str:
    """Run *argv* in the C locale for at most *timeout* seconds; its stdout, or `SampleFailed`."""
    return _finish(argv, timeout).stdout


def run_docker(argv: Sequence[str], timeout: float) -> str:
    """`run_bounded` for `docker info`: some docker CLIs exit 0 without reaching a daemon, print
    zeros, and say why only on stderr."""
    done = _finish(argv, timeout)
    if done.stdout.split()[:1] == ["0"]:
        raise SampleFailed(f"docker info reached no daemon: {_last_line(done.stderr)}")
    return done.stdout


def _last_line(stderr: str | None) -> str:
    said = (stderr or "").strip().splitlines()
    return said[-1] if said else "no stderr"


def _finish(argv: Sequence[str], timeout: float) -> subprocess.CompletedProcess[str]:
    name = argv[0]
    try:
        done = subprocess.run(
            list(argv),
            capture_output=True,
            text=True,
            errors="replace",  # undecodable output then fails to parse, with its reason
            timeout=timeout,
            check=False,
            env={**os.environ, "LC_ALL": "C"},
        )
    except FileNotFoundError as exc:
        raise SampleFailed(f"{name} is not installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise SampleFailed(f"`{' '.join(argv)}` did not answer within {timeout:g} s") from exc
    except OSError as exc:
        raise SampleFailed(f"{name} could not run: {exc}") from exc
    if done.returncode != 0:
        raise SampleFailed(
            f"`{' '.join(argv)}` exited {done.returncode}: {_last_line(done.stderr)}"
        )
    return done


def read_load(
    loadavg: Callable[[], tuple[float, float, float]] = os.getloadavg, cpus: CpuCount = os.cpu_count
) -> float | Unread:
    """The 5-minute load average per CPU."""
    count = cpus()
    if not count:
        return Unread(reason="the host's CPU count is unknown")
    try:
        return loadavg()[1] / count
    except OSError as exc:
        return Unread(reason=f"the load average cannot be read: {exc}")


def _proc_meminfo() -> str:
    return Path("/proc/meminfo").read_text(encoding="utf-8")


def read_memory(
    platform: str = sys.platform,
    meminfo: Callable[[], str] = _proc_meminfo,
    run: Run = run_bounded,
) -> float | Unread:
    """The fraction of memory available, as the operating system reports it."""
    if platform.startswith("linux"):
        return _linux_memory(meminfo)
    if platform == "darwin":
        return _darwin_memory(run)
    return Unread(reason=f"memory cannot be read on {platform}")


def _linux_memory(meminfo: Callable[[], str]) -> float | Unread:
    try:
        text = meminfo()
    except OSError as exc:
        return Unread(reason=f"/proc/meminfo cannot be read: {exc}")
    fields: dict[str, int] = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        parts = rest.split()
        if parts and parts[0].isdigit():
            fields[key.strip()] = int(parts[0])
    total, available = fields.get("MemTotal"), fields.get("MemAvailable")
    if not total or available is None:
        return Unread(reason="MemTotal or MemAvailable is not in /proc/meminfo")
    return available / total


def _darwin_memory(run: Run) -> float | Unread:
    try:
        level = run(["sysctl", "-n", "kern.memorystatus_level"], SYSCTL_TIMEOUT).strip()
        total = run(["sysctl", "-n", "hw.memsize"], SYSCTL_TIMEOUT).strip()
    except SampleFailed as exc:
        return Unread(reason=str(exc))
    if not level.isdigit() or not total.isdigit() or int(total) == 0 or int(level) > 100:
        return Unread(
            reason=f"sysctl said {level!r} free of {total!r} bytes, not a percentage and a size"
        )
    return int(level) / 100


def read_container(run: Run = run_docker) -> Container | Unread:
    """The container runtime's own CPUs and memory."""
    try:
        out = run(["docker", "info", "--format", "{{.NCPU}} {{.MemTotal}}"], DOCKER_TIMEOUT)
    except SampleFailed as exc:
        return Unread(reason=str(exc))
    parts = out.split()
    if len(parts) != 2 or not all(p.isdigit() for p in parts) or int(parts[0]) == 0:
        return Unread(reason=f"docker info said {out.strip()!r}, not '<cpus> <memory bytes>'")
    return Container(cpus=int(parts[0]), memory=int(parts[1]))


def sample_host() -> Sample:
    """Load, memory and the container runtime, now."""
    return Sample(load=read_load(), memory=read_memory(), container=read_container())
