"""What a command really uses, and when that is over its grant (spec
2027-01-batch-custom-compute-budget R6-R10). Pure: readings and times come in.

`Tree` keeps who belongs to a reservation from one reading to the next and gives the CPU time
they used between two. `Usage` keeps the last window of readings (60 seconds unless
`FR_COMPUTE_OVERUSE_SECONDS` shortens it) and says when use goes over the grant and when it is
back within, once each. The measure is a lowest value: what ends between two readings is lost,
except what a process of the tree collected of its children (Linux). No clock is read or
compared here: a reading lists every process, so one that the last reading did not list
started since.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence, Set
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
    """One process of a reading: its id, its parent's, its start (only ever compared with the
    same process's start in another reading, so any unit that stays the same will do) and the
    CPU time it used, in seconds; its program's name; the reservations it carries
    (`FR_COMPUTE_HOLD`), none when it carries none or its environment cannot be read; the CPU
    time of its children that ended and were collected (Linux); and whether it has ended and
    waits to be collected (a zombie)."""

    pid: int
    ppid: int
    start: float
    cpu: float
    name: str
    ids: tuple[str, ...] = ()
    reaped: float = 0.0
    ended: bool = False


Reading = Mapping[int, Proc]
Key = tuple[int, float]


@dataclass(frozen=True)
class Seen:
    """What one reading found of the tree: the CPU seconds used since the last reading (None
    for the first, the base line), how many processes belong, and their names."""

    cpu: float | None
    members: int
    names: frozenset[str]
    """How many processes of the tree still run (a zombie is none), and the names of all."""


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
    ending: bool = False
    """Over by R8, while the window no longer meets the conditions of going over."""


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
        self._last: Reading | None = None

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

    def step(self, reading: Reading) -> Seen:
        """The tree in *reading*; the first is the base line."""
        last = self._last
        if last is None and self._root in reading:
            self._root_key = _key(reading[self._root])
        members = self._judge(reading)
        cpu = None if last is None else sum(self._used(p, reading, last) for p in members)
        self._members = {_key(p) for p in members}
        self._last = reading
        running = sum(1 for p in members if not p.ended)
        return Seen(cpu, running, frozenset(p.name for p in members))

    def _used(self, proc: Proc, reading: Reading, last: Reading) -> float:
        """What *proc* used since the last reading: all of it when the last reading did not list
        it, so it started since; nothing when it was listed but did not belong, as this reading
        is its base line. What it collected of its children counts, less what was counted before
        of every process below it that is gone: each one's own time and what it had collected."""
        before = last.get(proc.pid)
        if before is None or _key(before) != _key(proc):
            return proc.cpu + proc.reaped
        if _key(proc) not in self._members:
            return 0.0
        used = max(0.0, proc.cpu - before.cpu)
        if proc.reaped <= before.reaped:
            return used
        return used + max(0.0, proc.reaped - before.reaped - _gone_below(proc.pid, reading, last))


def _gone_below(pid: int, reading: Reading, last: Reading) -> float:
    """The time the last reading showed of the processes below *pid* that are gone now, each
    reached through gone ones only: its own and what it had collected."""
    children: dict[int, list[Proc]] = {}
    for proc in last.values():
        children.setdefault(proc.ppid, []).append(proc)
    total, below, seen = 0.0, list(children.get(pid, ())), {pid}
    while below:
        proc = below.pop()
        now = reading.get(proc.pid)
        if proc.pid in seen or (now is not None and _key(now) == _key(proc)):
            continue  # still there: what it collects is counted on it
        seen.add(proc.pid)
        total += proc.cpu + proc.reaped
        below += children.get(proc.pid, ())
    return total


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


def _used_text(used: float, granted: int, seconds: float) -> str:
    """What was measured, which is a lowest value, and over which time."""
    return f"uses at least {used:.1f} CPUs of {granted} granted (last {duration(seconds)})"


def _over_text(use: Use, granted: int, most: int) -> str:
    return (
        f"over its grant for {duration(use.over_for or 0.0)}: "
        f"{_used_text(use.used or 0.0, granted, use.seconds)}; {remedy(most)}"
    )


def describe(use: Use, granted: int, most: int) -> str:
    """The line `fr hosts capacity` shows for *use* of a hold granted *granted*."""
    if use.measured_in is not None:
        return f"use: measured in {use.measured_in}, the reservation around it"
    if use.state == "unknown":
        return f"use unknown: {use.reason}"
    if use.state == "over" and use.ending:
        return (
            f"was over its grant for {duration(use.over_for or 0.0)}, and now "
            f"{_used_text(use.used or 0.0, granted, use.seconds)}"
        )
    if use.state == "over":
        return _over_text(use, granted, most)
    if use.used is None:
        return "measuring: no reading yet"
    used = _used_text(use.used, granted, use.seconds)
    return used if use.state == "within" else f"measuring: {used}"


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


@dataclass(frozen=True)
class _Sample:
    """The time between two readings, the CPUs used on average in it, and why fr could not see
    all of it (a container took part), if so."""

    seconds: float
    cpus: float
    blind: str | None


class Usage:
    """The readings of the last window of one command, and what they say. *name* is its program
    and tool, *most* the most CPUs one command gets."""

    def __init__(self, hold: str, name: str, granted: int, *, most: int, window: int) -> None:
        self._hold = hold
        self._name = safe_name(name)
        self._granted = granted
        self._most = most
        self._window = window
        self._prev: float | None = None
        self._prev_blind: str | None = None  # what the last reading could not see
        self._samples: list[_Sample] = []  # since the last break
        self._broken: str | None = None
        self._failing: str | None = None
        self._over_since: float | None = None
        self._warned_at: float | None = None
        self._told = False

    def _covered(self) -> float:
        return sum(s.seconds for s in self._samples)

    def _blind(self) -> str | None:
        """Why fr could not see all of the use in the window: the latest reason, if any."""
        return next((s.blind for s in reversed(self._samples) if s.blind), None)

    def failed(self, now: float, reason: str) -> None:
        """A reading at *now* failed: the window starts again with the next one."""
        self._failing = reason
        self._samples.clear()
        self._broken = reason
        self._prev = self._prev_blind = None

    def read(
        self,
        now: float,
        cpu: float | None,
        interval: float,
        say: Callable[[str], bool],
        blind: str | None = None,
    ) -> None:
        """A reading at *now*: *cpu* the CPU seconds used since the last (None: the base line),
        *interval* the time meant between two, *blind* why fr cannot see all of what the
        command uses now. The time since the last reading is marked with it, or with the last
        reading's: a container client seen at either end may have run for all of it. A line to
        write goes to *say*, which says whether it was written."""
        self._failing = None
        prev, self._prev = self._prev, now
        mark, self._prev_blind = blind or self._prev_blind, blind
        if prev is None or cpu is None or now <= prev:
            return
        if now - prev > GAP * interval:
            self._samples.clear()
            self._broken = f"no reading for {duration(now - prev)}"
            return
        self._samples.append(_Sample(now - prev, cpu / (now - prev), mark))
        while self._samples and self._covered() - self._samples[0].seconds >= self._window:
            self._samples.pop(0)
        if self._covered() >= self._window:
            self._broken = None
            self._judge(now, say)

    def _average(self) -> float:
        covered = self._covered()
        return sum(s.seconds * s.cpus for s in self._samples) / covered if covered else 0.0

    def _shows_over(self) -> bool:
        """Whether the window meets both conditions of going over (R8)."""
        top = limit(self._granted)
        above = sum(s.seconds for s in self._samples if s.cpus > top)
        return self._average() > top and above >= ABOVE * self._covered()

    def _judge(self, now: float, say: Callable[[str], bool]) -> None:
        top = limit(self._granted)
        if self._over_since is None:
            if not self._shows_over():
                return
            # over since the start of the first time above the limit in the window
            at = now
            for sample in reversed(self._samples):
                at -= sample.seconds
                if sample.cpus > top:
                    self._over_since = at
        else:
            calm = 0.0
            for sample in reversed(self._samples):
                if sample.cpus > top:
                    break
                calm += sample.seconds
            if calm >= self._window:
                self._over_since = None
                if self._told:
                    self._told = False
                    say(self._end_line())
                return
        if self._told or (self._warned_at is not None and now - self._warned_at < AGAIN):
            return
        if not self._shows_over():  # a late warning only about what the window still shows
            return
        over = _over_text(self.use(now), self._granted, self._most)
        if say(_line(f"{self._hold}: {self._name} is {over}")):
            self._warned_at, self._told = now, True

    def _end_line(self) -> str:
        blind = self._blind()
        if blind is not None:
            return _line(
                f"{self._hold}: {self._name} is no longer seen over its grant, but fr cannot "
                f"see all it uses: {blind}"
            )
        used = _used_text(self._average(), self._granted, self._covered())
        return _line(f"{self._hold}: {self._name} is back within its grant: {used}")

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
            over_for = now - self._over_since
            ending = not self._shows_over()
            return Use("over", used=used, seconds=covered, over_for=over_for, ending=ending)
        blind = self._blind()
        if blind is not None:
            return Use("unknown", blind, used=used, seconds=covered)
        return Use("within", used=used, seconds=covered)
