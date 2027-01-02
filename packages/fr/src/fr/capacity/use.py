"""What a command really uses, and when that is over its grant (spec
2027-01-batch-custom-compute-budget R6-R10). Pure: readings and times come in.

`Tree` keeps who belongs to a reservation from one reading to the next and gives the CPU time
they used between two. `Usage` keeps the last window of readings (60 seconds unless
`FR_COMPUTE_OVERUSE_SECONDS` shortens it) and says when use goes over the grant and when it is
back within, once each. The measure is a lowest value: what ends between two readings is lost,
except what a process of the tree collected of its children (Linux).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass
from typing import Literal

from fr.capacity.model import Hold

WINDOW = 60
SHORTEST = 6
"""`FR_COMPUTE_OVERUSE_SECONDS` is a whole number from this to `WINDOW`; any other is ignored."""
READINGS = 6
"""Readings per window: every 10 seconds in 60."""
SHARE = 20
"""A reading never takes more than one twentieth of the helper's time."""
GAP = 6
"""A time between two readings longer than this many intervals breaks the window."""
ABOVE = 0.75
"""The part of the window that must be above the limit too."""
AGAIN = 600.0
"""A later overuse of the same command is told only this long after the last warning."""
LINE_BYTES = 512
NAME_CHARS = 64
CONTAINER_CLIENTS = frozenset({"docker", "podman", "nerdctl"})

State = Literal["measuring", "within", "over", "unknown"]


@dataclass(frozen=True)
class Proc:
    """One process of a reading: its id, its parent's, when it started and the CPU time it used,
    in seconds; its program's name; the reservations it carries (`FR_COMPUTE_HOLD`), none when
    it carries none or its environment cannot be read; and the CPU time of its children that
    ended and were collected (Linux)."""

    pid: int
    ppid: int
    start: float
    cpu: float
    name: str
    ids: tuple[str, ...] = ()
    reaped: float = 0.0


Reading = Mapping[int, Proc]
Key = tuple[int, float]


@dataclass(frozen=True)
class Seen:
    """What one reading found of the tree: the CPU seconds used since the last reading (None
    for the first, the base line), how many processes belong, and their names."""

    cpu: float | None
    members: int
    names: frozenset[str]


@dataclass(frozen=True)
class Use:
    """What a command uses: its state, the reason when `unknown`, the CPUs used on average over
    *seconds*, how long it has been over, and the outer reservation it is measured in."""

    state: State
    reason: str = ""
    used: float | None = None
    seconds: float = 0.0
    over_for: float | None = None
    measured_in: str | None = None


def _key(proc: Proc) -> Key:
    return proc.pid, proc.start


class Tree:
    """The processes of reservation *hold*, whose command runs as *root*. *own* is the helper,
    which never belongs, nor anything it starts."""

    def __init__(self, hold: str, root: int, own: int) -> None:
        self._hold = hold
        self._root = root
        self._own = own
        self._root_key: Key | None = None
        self._members: set[Key] = set()
        self._last: Reading = {}
        self._last_at: float | None = None

    def _judge(self, reading: Reading) -> list[Proc]:
        """Who belongs now. A process that carries ids is judged by them; the command by
        itself; any other by its parent, or, when its parent is not in the tree, by whether it
        belonged at the last reading."""
        verdict: dict[int, bool | None] = {}
        for pid in reading:
            path: list[Proc] = []
            on_path: set[int] = set()
            at = pid
            while at in reading and at not in verdict and at not in on_path:
                proc = reading[at]
                mine = self._by_itself(proc)
                if mine is not None:
                    verdict[at] = mine
                    break
                path.append(proc)
                on_path.add(at)
                at = proc.ppid
            up = verdict.get(at)
            for proc in reversed(path):
                if up is None and _key(proc) in self._members:
                    up = True
                verdict[proc.pid] = up
        return [reading[pid] for pid, mine in verdict.items() if mine]

    def _by_itself(self, proc: Proc) -> bool | None:
        """Whether *proc* belongs whatever its parent: the helper never, the command always, a
        carrier of ids when they hold the reservation's; None for any other."""
        if proc.pid == self._own:
            return False
        if _key(proc) == self._root_key:
            return True
        if proc.ids:
            return self._hold in proc.ids
        return None

    def step(self, reading: Reading, at: float) -> Seen:
        """The tree in *reading*, taken at *at* (the clock of the processes' start times)."""
        if self._last_at is None and self._root in reading:
            self._root_key = _key(reading[self._root])
        members = self._judge(reading)
        cpu: float | None = None
        if self._last_at is not None:
            cpu = sum(self._used(proc, reading) for proc in members)
        self._members = {_key(p) for p in members}
        self._last, self._last_at = reading, at
        return Seen(cpu, len(members), frozenset(p.name for p in members))

    def _used(self, proc: Proc, reading: Reading) -> float:
        """What *proc* used since the last reading: all of it when it started since; nothing
        when it is new in the tree but older, as this reading is its base line."""
        before = self._last.get(proc.pid)
        if before is not None and _key(before) == _key(proc) and _key(proc) in self._members:
            used = max(0.0, proc.cpu - before.cpu)
            if proc.reaped <= before.reaped:
                return used
            gone = sum(
                c.cpu + c.reaped
                for c in self._last.values()
                if c.ppid == proc.pid and (c.pid not in reading or _key(reading[c.pid]) != _key(c))
            )
            return used + max(0.0, proc.reaped - before.reaped - gone)
        assert self._last_at is not None
        if proc.start > self._last_at:
            return proc.cpu + proc.reaped
        return 0.0


def limit(granted: int) -> float:
    """The CPUs above which use is over: a quarter above the grant, at least half a CPU."""
    return max(granted * 1.25, granted + 0.5)


def window_of(text: str | None) -> int:
    """The window `FR_COMPUTE_OVERUSE_SECONDS` sets: a whole number from 6 to 60, else 60."""
    if text is not None and text.isascii() and text.isdigit():
        if SHORTEST <= int(text) <= WINDOW:
            return int(text)
    return WINDOW


def duration(seconds: float) -> str:
    """*seconds* as the holder lines say a time."""
    whole = max(0, int(seconds))
    if whole < 60:
        return f"{whole}s"
    if whole < 3600:
        return f"{whole // 60}m"
    return f"{whole // 3600}h{whole % 3600 // 60:02d}m"


def safe_name(text: str) -> str:
    """A program's name as a line may hold it: every character that does not print is `?`, and
    it is cut."""
    return "".join(c if c.isprintable() else "?" for c in text[:NAME_CHARS])


def remedy(most: int) -> str:
    """What to do about use over the grant, *most* the most CPUs one command gets."""
    return (
        f"start it again with `--cpus 1-{most}` and `{{cpus}}` where it takes its worker count, "
        "or make it run fewer workers"
    )


def _over_text(used: float, granted: int, seconds: float, most: int) -> str:
    return (
        f"over its grant: uses {used:.1f} CPUs of {granted} granted, for {duration(seconds)}; "
        f"{remedy(most)}"
    )


def describe(use: Use, granted: int, most: int) -> str:
    """The line `fr hosts capacity` shows for *use* of a hold granted *granted*."""
    if use.measured_in is not None:
        return f"use: measured in {use.measured_in}, the reservation around it"
    if use.state == "unknown":
        return f"use unknown: {use.reason}"
    used = f"uses at least {use.used or 0.0:.1f} CPUs of {granted} granted"
    if use.state == "over":
        return _over_text(use.used or 0.0, granted, use.over_for or 0.0, most)
    if use.state == "within":
        return f"{used} (last {duration(use.seconds)})"
    if use.used is None:
        return "measuring: no reading yet"
    return f"measuring: {used} (last {duration(use.seconds)})"


def nested_container(hold: str, holds: Sequence[Hold]) -> str | None:
    """The first `--container` reservation nested in *hold*, at any depth."""
    parents = {h.id: h.parent for h in holds}
    for other in holds:
        if not other.container:
            continue
        at = other.parent
        while at is not None:
            if at == hold:
                return other.id
            at = parents.get(at)
    return None


def blind(names: Set[str], hold: str, holds: Sequence[Hold]) -> str | None:
    """Why fr cannot see all that *hold* uses: a container runtime's client in its tree, or a
    `--container` reservation nested in it. None when it can."""
    clients = sorted(names & CONTAINER_CLIENTS)
    if clients:
        return f"{clients[0]} runs in it, and fr does not measure a container"
    nested = nested_container(hold, holds)
    if nested is not None:
        return f"{nested} runs in a container inside it, and fr does not measure a container"
    return None


def _line(text: str) -> str:
    """*text* as one line of stderr: at most `LINE_BYTES` in UTF-8 with its newline."""
    data = f"fr hosts run: {text}".encode()[: LINE_BYTES - 1]
    return data.decode("utf-8", "ignore") + "\n"


class Usage:
    """The readings of the last window of one command, and what they say. *name* is its program
    and tool, *most* the most CPUs one command gets, *now* when it started."""

    def __init__(
        self, hold: str, name: str, granted: int, *, most: int, window: int, now: float
    ) -> None:
        self._hold = hold
        self._name = safe_name(name)
        self._granted = granted
        self._most = most
        self._window = window
        self._start = now
        self._prev: float | None = None
        self._samples: list[tuple[float, float]] = []  # (seconds, CPUs) since the last break
        self._broken: str | None = None
        self._failing: str | None = None
        self._blind: str | None = None
        self._over_since: float | None = None
        self._warned_at: float | None = None
        self._told = False

    def _covered(self) -> float:
        return sum(s for s, _ in self._samples)

    def _break(self, reason: str) -> None:
        self._samples.clear()
        self._broken = reason

    def failed(self, now: float, reason: str) -> None:
        """A reading at *now* failed: the window starts again with the next one."""
        self._failing = reason
        self._break(reason)
        self._prev = None

    def read(
        self, now: float, cpu: float | None, interval: float, blind: str | None = None
    ) -> str | None:
        """A reading at *now*: *cpu* the CPU seconds used since the last (None: the base line),
        *interval* the time meant between two, *blind* why fr cannot see all of the use. The
        line to write, if any."""
        self._failing = None
        self._blind = blind
        prev, self._prev = self._prev, now
        if prev is None or cpu is None:
            return None
        if now - prev > GAP * interval:
            self._break(f"no reading for {duration(now - prev)}")
            return None
        if now <= prev:
            return None
        self._samples.append((now - prev, cpu / (now - prev)))
        while self._samples and self._covered() - self._samples[0][0] >= self._window:
            self._samples.pop(0)
        if self._covered() < self._window:
            return None
        self._broken = None
        return self._judge(now)

    def _average(self) -> float:
        covered = self._covered()
        return sum(s * c for s, c in self._samples) / covered if covered else 0.0

    def _judge(self, now: float) -> str | None:
        top = limit(self._granted)
        used = self._average()
        if self._over_since is None:
            above = sum(s for s, c in self._samples if c > top)
            if used <= top or above < ABOVE * self._covered():
                return None
            self._over_since = now - self._covered()
            if self._warned_at is not None and now - self._warned_at < AGAIN:
                self._told = False
                return None
            self._warned_at, self._told = now, True
            return _line(
                f"{self._hold}: {self._name} is "
                f"{_over_text(used, self._granted, now - self._over_since, self._most)}"
            )
        calm = 0.0
        for seconds, cpus in reversed(self._samples):
            if cpus > top:
                break
            calm += seconds
        if calm < self._window:
            return None
        self._over_since = None
        if not self._told:
            return None
        self._told = False
        return _line(
            f"{self._hold}: {self._name} is back within its grant: uses {used:.1f} CPUs of "
            f"{self._granted} granted (last {duration(self._covered())})"
        )

    def use(self, now: float) -> Use:
        """The state at *now*."""
        if self._failing is not None:
            return Use("unknown", self._failing)
        covered = self._covered()
        used = self._average() if self._samples else None
        if covered < self._window:
            if self._broken is not None:
                return Use("unknown", f"{self._broken}; measuring again")
            return Use("measuring", used=used, seconds=covered)
        if self._over_since is not None:
            return Use("over", used=used, seconds=covered, over_for=now - self._over_since)
        if self._blind is not None:
            return Use("unknown", self._blind, used=used, seconds=covered)
        return Use("within", used=used, seconds=covered)
