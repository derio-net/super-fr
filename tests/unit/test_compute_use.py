"""Who belongs to a command, what it uses, and when that is over its grant (spec
2027-01-batch-custom-compute-budget R6-R10), with made-up readings and a made-up clock."""

from __future__ import annotations

import pytest
from fr.capacity.use import (
    LINE_BYTES,
    Proc,
    Reading,
    Tree,
    Usage,
    Use,
    blind,
    describe,
    duration,
    limit,
    safe_name,
    window_of,
)

from tests.unit.compute_helpers import a_hold

ID = "cpu-00000000000000a1"
OTHER = "cpu-00000000000000b2"
INNER = "cpu-00000000000000c3"
ROOT = 100
OWN = 999


def _p(
    pid: int,
    ppid: int,
    cpu: float = 0.0,
    *,
    start: float = 0.0,
    ids: tuple[str, ...] = (),
    name: str = "node",
    reaped: float = 0.0,
    ended: bool = False,
) -> Proc:
    return Proc(pid, ppid, start, cpu, name, ids, reaped, ended)


def _r(*procs: Proc) -> Reading:
    return {p.pid: p for p in procs}


def _tree() -> Tree:
    return Tree(ID, ROOT, OWN)


# -- who belongs (R6) ---------------------------------------------------------------------------


def test_descendants_at_any_depth_belong_and_their_cpu_time_counts() -> None:
    tree = _tree()
    base = tree.step(_r(_p(1, 0), _p(ROOT, 50), _p(101, ROOT), _p(102, 101), _p(103, 102)))
    assert base.cpu is None and base.running == 4
    seen = tree.step(
        _r(_p(1, 0, 9), _p(ROOT, 50, 1), _p(101, ROOT, 2), _p(102, 101, 3), _p(103, 102, 4))
    )
    assert seen.cpu == 10 and seen.running == 4  # pid 1 and the shell above are not counted


def test_a_carrier_of_the_id_belongs_without_a_known_parent() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(300, 1, ids=(ID,))))
    assert tree.step(_r(_p(ROOT, 50), _p(300, 1, 5, ids=(ID,)))).cpu == 5


def test_a_process_whose_environment_cannot_be_read_belongs_by_its_parent() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT), _p(500, 1)))
    seen = tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 3), _p(500, 1, 7)))
    assert seen.cpu == 3 and seen.running == 2


def test_one_whose_parent_ended_stays() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT), _p(102, 101)))
    seen = tree.step(_r(_p(102, 1, 4)))  # the command and the middle one are gone
    assert seen.cpu == 4 and seen.running == 1


def test_a_reused_pid_starts_from_zero_and_one_not_below_the_command_is_not_counted() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 50), _p(102, ROOT, 50)))
    seen = tree.step(
        _r(
            _p(ROOT, 50, 0),
            _p(101, ROOT, 2, start=15),  # a new process with the same pid, below the command
            _p(102, 1, 3, start=15),  # a new process with the same pid, elsewhere
        ),
    )
    assert seen.cpu == 2 and seen.running == 2


def test_a_carrier_of_only_another_reservation_and_what_is_below_it_do_not_belong() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT), _p(102, 101)))
    seen = tree.step(
        _r(_p(ROOT, 50, 1), _p(101, ROOT, 5, ids=(OTHER,)), _p(102, 101, 5), _p(103, 102, 5))
    )
    assert seen.cpu == 1 and seen.running == 1  # also 102, which belonged before


def test_a_nested_reservation_is_counted_once_in_the_outer_one() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50, ids=(ID,)), _p(101, ROOT, ids=(ID, INNER))))
    seen = tree.step(_r(_p(ROOT, 50, 1, ids=(ID,)), _p(101, ROOT, 3, ids=(ID, INNER))))
    assert seen.cpu == 4 and seen.running == 2


def test_the_helper_and_what_it_starts_never_belong() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(OWN, ROOT), _p(OWN + 1, OWN)))
    seen = tree.step(_r(_p(ROOT, 50), _p(OWN, ROOT, 1), _p(OWN + 1, OWN, 1)))
    assert seen.cpu == 0 and seen.running == 1


def test_the_command_belongs_by_itself_also_while_it_carries_only_an_outer_id() -> None:
    tree = _tree()  # fr, before it becomes the command, carries the chain it was started in
    tree.step(_r(_p(ROOT, 50, ids=(OTHER,))))
    assert tree.step(_r(_p(ROOT, 50, 2, ids=(OTHER, ID)))).cpu == 2


# -- what is counted (R7) -----------------------------------------------------------------------


def test_one_seen_late_is_a_base_line_and_one_the_last_reading_missed_counts_whole() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, 1, 9, start=5)))
    seen = tree.step(
        _r(
            _p(ROOT, 50),
            _p(101, ROOT, 9, start=5),  # listed last time, not in the tree: base line now
            _p(102, ROOT, 4, start=12),  # not listed last time, so started since: all of it
        ),
    )
    assert seen.cpu == 4
    assert (
        tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 10, start=5), _p(102, ROOT, 4, start=12))).cpu == 1
    )


def test_no_clock_decides_what_started_since() -> None:
    """p2-r2: a start that reads earlier than the last reading (start times are rounded down,
    a clock may step) still counts whole when the last reading did not list the process."""
    tree = _tree()
    tree.step(_r(_p(ROOT, 50, start=1000.0)))
    assert tree.step(_r(_p(ROOT, 50, start=1000.0), _p(102, ROOT, 4, start=3.0))).cpu == 4


def test_collected_time_of_processes_gone_at_every_depth_is_counted_once() -> None:
    """p2-r1: make -> gcc -> cc1; cc1 was seen at 15 s, then ended at 20 s, and gcc with it;
    make collected gcc with all of cc1: 5 s were used since, not 20."""
    tree = _tree()
    tree.step(_r(_p(ROOT, 50, name="make"), _p(101, ROOT, name="gcc"), _p(102, 101, 15)))
    assert tree.step(_r(_p(ROOT, 50, 0, reaped=20, name="make"))).cpu == 5


def test_a_steady_make_j4_uses_exactly_4_cpus_and_is_never_over() -> None:
    """p2-r1: compiles of 20 s (make -> gcc -> cc1) start every 5 s, so 4 run at once; each
    ends and is collected between two readings 10 s apart."""

    def at(t: float) -> dict[int, Proc]:
        procs = [_p(ROOT, 50, reaped=20.0 * len([k for k in range(40) if 5 * k + 20 <= t]))]
        for k in range(40):
            begin = 5.0 * k
            if begin <= t < begin + 20:
                procs += [
                    _p(2000 + k, ROOT, start=begin),
                    _p(3000 + k, 2000 + k, t - begin, start=begin),
                ]
        return _r(*procs)

    tree = _tree()
    usage = Usage(ID, "make", 4, most=5, window=60)
    lines: list[str] = []
    tree.step(at(32.0))
    usage.read(32.0, None, 10.0, lines.append)  # type: ignore[arg-type]
    for t in range(42, 190, 10):
        seen = tree.step(at(float(t)))
        assert seen.cpu == pytest.approx(40.0)
        usage.read(float(t), seen.cpu, 10.0, lambda line: lines.append(line) or True)
    assert usage.use(190.0).state == "within" and lines == []


def test_a_zombie_counts_its_time_but_is_no_process_left() -> None:
    """p2-r4: a command that ended and was never collected, and its child the same."""
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT)))
    seen = tree.step(_r(_p(ROOT, 50, 1, ended=True), _p(101, ROOT, 2, ended=True)))
    assert seen.cpu == 3 and seen.running == 0


def test_collected_childrens_time_counts_less_what_was_seen_of_those_gone() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 3, reaped=1), _p(102, 101, 4), _p(200, 1, 2)))
    # 102 ended after 6 s (4 seen) and was collected by 101: 101's collected time grew by 6
    seen = tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 3, reaped=7)))
    assert seen.cpu == 2


def test_collected_time_of_one_that_never_belonged_is_taken_off_too_and_never_below_0() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 0, reaped=0), _p(102, 101, 9, ids=(OTHER,))))
    seen = tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 0, reaped=5)))
    assert seen.cpu == 0


def test_a_process_whose_time_went_back_counts_nothing() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50, 5)))
    assert tree.step(_r(_p(ROOT, 50, 4))).cpu == 0


def test_the_names_in_the_tree_are_given() -> None:
    tree = _tree()
    seen = tree.step(_r(_p(ROOT, 50, name="sh"), _p(101, ROOT, name="docker")))
    assert seen.names == frozenset({"sh", "docker"})


# -- when it is over (R8) -----------------------------------------------------------------------


def test_the_limit_is_a_quarter_above_the_grant_and_at_least_half_a_cpu() -> None:
    assert limit(1) == 1.5
    assert limit(2) == 2.5
    assert limit(8) == 10.0


class _Run:
    """A helper's readings every 10 s, with a made-up clock: *rates* in CPUs, one per reading."""

    def __init__(self, granted: int = 1, window: int = 60, name: str = "sweep") -> None:
        self.usage = Usage(ID, name, granted, most=5, window=window)
        self.now = 0.0
        self.lines: list[str] = []
        self.times: list[float] = []
        self.dropped: list[str] = []
        self.writes = True
        self.usage.read(0.0, None, 10.0, self.say)

    def say(self, line: str) -> bool:
        (self.lines if self.writes else self.dropped).append(line)
        if self.writes:
            self.times.append(self.now)
        return self.writes

    def go(
        self, *rates: float, every: float = 10.0, interval: float = 10.0, seen: str | None = None
    ) -> None:
        for rate in rates:
            self.now += every
            self.usage.read(self.now, rate * every, interval, self.say, seen)

    def fail(self, reason: str = "ps did not answer") -> None:
        self.now += 10
        self.usage.failed(self.now, reason)

    @property
    def state(self) -> str:
        return self.usage.use(self.now).state


def test_under_60_seconds_it_is_measuring() -> None:
    run = _Run()
    run.go(3, 3, 3, 3, 3)
    assert run.state == "measuring" and run.lines == []
    run.go(3)
    assert run.state == "over"


def test_over_needs_the_average_above_the_limit_and_three_quarters_of_the_time() -> None:
    run = _Run()
    run.go(1.4, 1.4, 1.4, 1.4, 1.4, 1.4)  # under 1.5: within
    assert run.state == "within"
    run = _Run()
    run.go(9, 0, 0, 0, 0, 0)  # average 1.5, not above
    assert run.state == "within"
    run = _Run()
    run.go(4, 4, 4, 0, 0, 0)  # average 2, but only half the time above
    assert run.state == "within"
    run = _Run()
    run.go(2, 2, 2, 2, 2, 0)  # five sixths above, average 1.67
    assert run.state == "over"


def test_the_limit_of_a_grant_of_8_is_10() -> None:
    run = _Run(granted=8)
    run.go(10, 10, 10, 10, 10, 10)
    assert run.state == "within"
    run.go(11, 11, 11, 11, 11, 11)
    assert run.state == "over"


def test_a_burst_of_10_or_20_seconds_and_many_idle_processes_are_not_over() -> None:
    run = _Run(granted=8)
    run.go(12, 0, 0, 0, 0, 0, 0, 12, 12, 0, 0, 0, 0)
    assert run.state == "within" and run.lines == []
    run = _Run(granted=1)
    run.go(*[0.01 * 40] * 12)  # forty processes that each wake a little
    assert run.state == "within"


def test_over_ends_after_60_seconds_at_or_under_the_limit_without_a_break() -> None:
    run = _Run()
    run.go(3, 3, 3, 3, 3, 3)
    run.go(1, 1, 1, 1, 1)
    assert run.state == "over"
    run.go(2)  # one reading above starts the 60 seconds again
    run.go(1, 1, 1, 1, 1)
    assert run.state == "over"
    run.go(1.5)
    assert run.state == "within"
    assert len(run.lines) == 2


def test_a_failed_reading_is_unknown_until_60_seconds_are_full_again() -> None:
    run = _Run()
    run.go(1, 1, 1, 1, 1, 1)
    run.fail()
    assert run.usage.use(run.now) == Use("unknown", "ps did not answer; measuring again")
    run.go(1, 1, 1, 1, 1, 1)  # the first is the base line again
    assert run.state == "unknown"
    run.go(1)
    assert run.state == "within"


def test_a_gap_of_more_than_six_intervals_is_unknown_and_starts_again() -> None:
    run = _Run()
    run.go(1, 1, 1, 1, 1, 1)
    run.go(1, every=61)
    use = run.usage.use(run.now)
    assert use.state == "unknown" and "1m" in use.reason
    run.go(1, 1, 1, 1, 1, 1)
    assert run.state == "within"


def test_use_that_was_over_on_both_sides_of_unknown_is_one_overuse() -> None:
    run = _Run()
    run.go(3, 3, 3, 3, 3, 3)
    run.fail()
    assert run.state == "unknown"
    run.go(3, 3, 3, 3, 3, 3, 3)
    assert run.state == "over"
    assert len(run.lines) == 1


def test_a_container_client_in_the_tree_is_unknown_unless_use_is_over() -> None:
    run = _Run()
    run.go(1, 1, 1, 1, 1, 1, seen="docker runs in it")
    use = run.usage.use(run.now)
    assert use.state == "unknown" and use.reason == "docker runs in it"
    run.go(3, 3, 3, 3, 3, 3, seen="docker runs in it")
    assert run.state == "over"


def test_a_young_command_with_a_container_client_is_unknown_and_not_measuring() -> None:
    """l-simplicity-r1: what fr cannot see comes before how long it has measured."""
    run = _Run()
    run.usage = Usage(ID, "sweep", 1, most=5, window=60)
    run.usage.read(0.0, None, 10.0, run.say, "docker runs in it")
    assert run.usage.use(0.0) == Use("unknown", "docker runs in it")
    run.go(0.5, 0.5, seen="docker runs in it")
    use = run.usage.use(run.now)
    assert use.state == "unknown" and use.reason == "docker runs in it"


def test_a_window_in_which_a_container_client_ran_is_never_within() -> None:
    """p2-r3: docker ran for the first 50 s of the window and ended before the last reading."""
    run = _Run()
    run.go(0.2, 0.2, 0.2, 0.2, 0.2, seen="docker runs in it")
    run.go(0.2)
    use = run.usage.use(run.now)
    assert use.state == "unknown" and use.reason == "docker runs in it"
    run.go(0.2, 0.2, 0.2, 0.2, 0.2)
    assert run.state == "unknown"  # 50-60 s: the reading at 50 s saw docker
    run.go(0.2)
    assert run.state == "within"  # the last time docker may have run left the window


def test_a_container_client_seen_by_one_reading_marks_the_time_on_both_sides_of_it() -> None:
    """p2-r10: docker runs from 12 s to 29 s, and only the reading at 20 s sees it."""
    run = _Run()
    run.go(0.2)
    run.go(0.2, seen="docker runs in it")
    run.go(0.2, 0.2, 0.2, 0.2, 0.2, 0.2)  # at 80 s the window is 20-80 s
    assert run.state == "unknown"
    run.go(0.2)
    assert run.state == "within"


def test_a_container_client_seen_by_the_base_line_or_after_a_failure_marks_what_follows() -> None:
    """p2-r10: the base line, and the first reading after a failed one, see docker."""
    run = _Run()
    run.usage = Usage(ID, "sweep", 1, most=5, window=60)
    run.usage.read(0.0, None, 10.0, run.say, "docker runs in it")
    run.go(0.2, 0.2, 0.2, 0.2, 0.2, 0.2)
    assert run.state == "unknown"
    run = _Run()
    run.fail()
    run.now += 10
    run.usage.read(run.now, 0.0, 10.0, run.say, "docker runs in it")  # the base line again
    run.go(0.2, 0.2, 0.2, 0.2, 0.2, 0.2)
    assert run.state == "unknown"


def test_an_overuse_that_ends_while_a_container_client_ran_is_not_said_to_be_within() -> None:
    """p2-r3: use was over, then the command starts `docker run` and its own processes idle."""
    run = _Run()
    run.go(3, 3, 3, 3, 3, 3)
    run.go(0, 0, 0, 0, 0, 0, seen="docker runs in it")
    assert len(run.lines) == 2
    assert "back within" not in run.lines[1]
    assert run.lines[1] == (
        f"fr hosts run: {ID}: sweep is no longer seen over its grant, but fr cannot see all it "
        "uses: docker runs in it\n"
    )
    assert run.usage.use(run.now).state == "unknown"


def test_blind_names_a_container_client_and_a_nested_container_reservation() -> None:
    assert "podman" in (blind(frozenset({"sh", "podman"}), ID, ()) or "")
    deep = (a_hold(ID), a_hold(INNER, ID), a_hold(OTHER, INNER, container=True))
    assert OTHER in (blind(frozenset({"sh"}), ID, deep) or "")
    assert blind(frozenset({"sh"}), ID, deep[:2]) is None
    around = (a_hold(ID, container=True), a_hold(INNER, ID))
    assert blind(frozenset({"sh"}), INNER, around) is None


# -- what is said (R10) -------------------------------------------------------------------------


def test_one_line_when_it_starts_and_one_when_it_ends() -> None:
    run = _Run()
    run.go(4.2, 4.2, 4.2, 4.2, 4.2, 4.2)
    assert run.lines == [
        f"fr hosts run: {ID}: sweep is over its grant for 1m: uses at least 4.2 CPUs of 1 "
        "granted (last 1m); start it again with `--cpus 1-5` and `{cpus}` where it takes its "
        "worker count, or make it run fewer workers\n"
    ]
    run.go(0, 0, 0, 0, 0, 0)
    assert run.lines[1:] == [
        f"fr hosts run: {ID}: sweep is back within its grant: uses at least 0.0 CPUs of 1 "
        "granted (last 1m)\n"
    ]


def test_it_is_over_since_the_first_time_above_the_limit_in_the_window() -> None:
    run = _Run()
    run.go(1, 3, 3, 3, 3, 3)  # the first 10 s were under the limit
    assert run.usage.use(run.now).over_for == 50
    assert "over its grant for 50s" in run.lines[0]


def test_an_overuse_that_began_within_10_minutes_is_told_once_they_have_passed() -> None:
    """p2-r5: a warning at 1m, back at 2m, over again from 4m on, for an hour."""
    run = _Run()
    run.go(*[3] * 6, *[0] * 6)
    assert len(run.lines) == 2
    run.go(*[0] * 6)
    run.go(*[3] * 360)
    assert run.times == [60, 120, 660]  # 10 minutes after the first warning
    assert "is over its grant for 8m" in run.lines[2]


def test_a_dropped_warning_is_tried_again_and_its_end_is_only_said_when_it_was_told() -> None:
    """p2-r6: the pipe is full when use goes over."""
    run = _Run()
    run.writes = False
    run.go(3, 3, 3, 3, 3, 3)
    assert run.lines == [] and len(run.dropped) == 1
    run.writes = True
    run.go(3)
    assert len(run.lines) == 1 and "is over its grant" in run.lines[0]
    run = _Run()
    run.writes = False
    run.go(*[3] * 12, *[0] * 6)  # every try dropped, until its end
    assert run.dropped and all("is over its grant" in line for line in run.dropped)
    run.writes = True
    run.go(0)
    assert run.lines == []  # no end of a warning nobody saw


def test_a_late_warning_is_written_only_while_the_window_still_shows_the_overuse() -> None:
    """p2-r11: the pipe was full when use went over, and then the workers went idle."""
    run = _Run()
    run.writes = False
    run.go(3, 3, 3, 3, 3, 3, 0, 0)  # at 80 s two thirds of the window were above: not enough
    run.writes = True
    run.go(0, 0, 0)  # still over by R8, but the window no longer shows it
    assert run.lines == [] and run.state == "over"
    run.go(0)  # over ends, and nothing was told
    assert run.lines == [] and run.state == "within"


def test_use_that_is_ending_is_said_so_and_not_over_its_grant() -> None:
    """p2-r11: over by R8 until 60 s without a break at or under the limit."""
    run = _Run()
    run.go(3, 3, 3, 3, 3, 3, 0, 0, 0, 0)
    use = run.usage.use(run.now)
    assert use.state == "over" and use.ending
    assert describe(use, 1, 5) == (
        "was over its grant for 1m, and now uses at least 1.0 CPUs of 1 granted (last 1m)"
    )
    run.go(3, 3, 3, 3, 3)
    assert not run.usage.use(run.now).ending  # the window shows it again


def test_a_second_overuse_within_10_minutes_is_not_told_nor_its_end_but_one_after_it_is() -> None:
    run = _Run()
    run.go(*[3] * 6, *[0] * 6)  # told, and its end told
    run.go(*[3] * 6, *[0] * 6)  # within 10 minutes of the first warning: nothing
    assert len(run.lines) == 2
    run.go(*[0] * 40)  # past 10 minutes
    run.go(*[3] * 6)
    assert len(run.lines) == 3


def test_unknown_writes_nothing() -> None:
    run = _Run()
    for _ in range(12):
        run.fail()
    assert run.lines == [] and run.state == "unknown"


def test_a_line_is_at_most_512_bytes_and_its_name_has_no_control_character() -> None:
    run = _Run(name="\x1b[31m" + "é" * 400)
    run.go(3, 3, 3, 3, 3, 3, 3)
    said = run.lines
    assert len(said) == 1
    assert len(said[0].encode()) <= LINE_BYTES and said[0].endswith("\n")
    assert "\x1b" not in said[0]
    assert safe_name("a\tb\nc\x7f") == "a?b?c?"


def test_the_shown_text_of_each_state() -> None:
    run = _Run()
    run.go(3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3, 3)
    over = run.usage.use(run.now)
    assert over.state == "over" and over.over_for == 120
    text = describe(over, 1, 5)
    assert text.startswith(
        "over its grant for 2m: uses at least 3.0 CPUs of 1 granted (last 1m); start it again"
    )
    run = _Run()
    run.go(0.5, 0.5, 0.5, 0.5, 0.5, 0.5)
    assert describe(run.usage.use(run.now), 1, 5) == "uses at least 0.5 CPUs of 1 granted (last 1m)"
    run = _Run()
    assert describe(run.usage.use(run.now), 1, 5) == "measuring: no reading yet"
    run.go(0.5)
    assert describe(run.usage.use(run.now), 1, 5) == (
        "measuring: uses at least 0.5 CPUs of 1 granted (last 10s)"
    )
    assert describe(Use("unknown", "ps did not answer"), 1, 5) == "use unknown: ps did not answer"
    nested = Use("unknown", "it is measured in x", measured_in=OTHER)
    assert describe(nested, 1, 5) == f"use: measured in {OTHER}, the reservation around it"


def test_duration_reads_as_the_holder_lines_do() -> None:
    assert [duration(s) for s in (5, 60, 185, 3600, 3725)] == ["5s", "1m", "3m", "1h00m", "1h02m"]


# -- the window (FR_COMPUTE_OVERUSE_SECONDS) ----------------------------------------------------


@pytest.mark.parametrize(
    ("text", "window"),
    [(None, 60), ("6", 6), ("60", 60), ("30", 30), ("5", 60), ("61", 60), ("x", 60), ("6.5", 60)],
)
def test_the_window_is_a_whole_number_from_6_to_60_else_60(text: str | None, window: int) -> None:
    assert window_of(text) == window


def test_a_shorter_window_judges_sooner() -> None:
    run = _Run(window=6)
    run.go(3, 3, 3, 3, 3, 3, every=1.0, interval=1.0)
    assert run.state == "over" and len(run.lines) == 1
