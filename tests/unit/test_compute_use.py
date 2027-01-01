"""Who belongs to a command, what it uses, and when that is over its grant (spec
2027-01-batch-custom-compute-budget R6-R10), with made-up readings and a made-up clock."""

from __future__ import annotations

import pytest
from fr.capacity.model import Hold
from fr.capacity.use import (
    LINE_BYTES,
    Proc,
    Reading,
    Tree,
    Usage,
    blind,
    describe,
    duration,
    limit,
    safe_name,
    window_of,
)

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
) -> Proc:
    return Proc(pid=pid, ppid=ppid, start=start, cpu=cpu, name=name, ids=ids, reaped=reaped)


def _r(*procs: Proc) -> Reading:
    return {p.pid: p for p in procs}


def _tree() -> Tree:
    return Tree(ID, ROOT, OWN)


# -- who belongs (R6) ---------------------------------------------------------------------------


def test_descendants_at_any_depth_belong_and_their_cpu_time_counts() -> None:
    tree = _tree()
    base = tree.step(_r(_p(1, 0), _p(ROOT, 50), _p(101, ROOT), _p(102, 101), _p(103, 102)), 10)
    assert base.cpu is None and base.members == 4
    seen = tree.step(
        _r(_p(1, 0, 9), _p(ROOT, 50, 1), _p(101, ROOT, 2), _p(102, 101, 3), _p(103, 102, 4)), 20
    )
    assert seen.cpu == 10 and seen.members == 4  # pid 1 and the shell above are not counted


def test_a_carrier_of_the_id_belongs_without_a_known_parent() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(300, 1, ids=(ID,))), 10)
    assert tree.step(_r(_p(ROOT, 50), _p(300, 1, 5, ids=(ID,))), 20).cpu == 5


def test_a_process_whose_environment_cannot_be_read_belongs_by_its_parent() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT), _p(500, 1)), 10)
    seen = tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 3), _p(500, 1, 7)), 20)
    assert seen.cpu == 3 and seen.members == 2


def test_one_whose_parent_ended_stays() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT), _p(102, 101)), 10)
    seen = tree.step(_r(_p(102, 1, 4)), 20)  # the command and the middle one are gone
    assert seen.cpu == 4 and seen.members == 1


def test_a_reused_pid_starts_from_zero_and_one_not_below_the_command_is_not_counted() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 50), _p(102, ROOT, 50)), 10)
    seen = tree.step(
        _r(
            _p(ROOT, 50, 0),
            _p(101, ROOT, 2, start=15),  # a new process with the same pid, below the command
            _p(102, 1, 3, start=15),  # a new process with the same pid, elsewhere
        ),
        20,
    )
    assert seen.cpu == 2 and seen.members == 2


def test_a_carrier_of_only_another_reservation_and_what_is_below_it_do_not_belong() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT), _p(102, 101)), 10)
    seen = tree.step(
        _r(_p(ROOT, 50, 1), _p(101, ROOT, 5, ids=(OTHER,)), _p(102, 101, 5), _p(103, 102, 5)), 20
    )
    assert seen.cpu == 1 and seen.members == 1  # also 102, which belonged before


def test_a_nested_reservation_is_counted_once_in_the_outer_one() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50, ids=(ID,)), _p(101, ROOT, ids=(ID, INNER))), 10)
    seen = tree.step(_r(_p(ROOT, 50, 1, ids=(ID,)), _p(101, ROOT, 3, ids=(ID, INNER))), 20)
    assert seen.cpu == 4 and seen.members == 2


def test_the_helper_and_what_it_starts_never_belong() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(OWN, ROOT), _p(OWN + 1, OWN)), 10)
    seen = tree.step(_r(_p(ROOT, 50), _p(OWN, ROOT, 1), _p(OWN + 1, OWN, 1)), 20)
    assert seen.cpu == 0 and seen.members == 1


def test_the_command_belongs_by_itself_also_while_it_carries_only_an_outer_id() -> None:
    tree = _tree()  # fr, before it becomes the command, carries the chain it was started in
    tree.step(_r(_p(ROOT, 50, ids=(OTHER,))), 10)
    assert tree.step(_r(_p(ROOT, 50, 2, ids=(OTHER, ID))), 20).cpu == 2


# -- what is counted (R7) -----------------------------------------------------------------------


def test_one_seen_late_is_a_base_line_and_one_started_since_the_last_reading_counts_whole() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, 1, 9, start=5)), 10)
    seen = tree.step(
        _r(
            _p(ROOT, 50),
            _p(101, ROOT, 9, start=5),  # older than the last reading: base line now
            _p(102, ROOT, 4, start=12),  # started since: all of its time
        ),
        20,
    )
    assert seen.cpu == 4
    assert (
        tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 10, start=5), _p(102, ROOT, 4, start=12)), 30).cpu
        == 1
    )


def test_collected_childrens_time_counts_less_what_was_seen_of_those_gone() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 3, reaped=1), _p(102, 101, 4), _p(200, 1, 2)), 10)
    # 102 ended after 6 s (4 seen) and was collected by 101: 101's collected time grew by 6
    seen = tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 3, reaped=7)), 20)
    assert seen.cpu == 2


def test_collected_time_of_one_that_never_belonged_is_taken_off_too_and_never_below_0() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 0, reaped=0), _p(102, 101, 9, ids=(OTHER,))), 10)
    seen = tree.step(_r(_p(ROOT, 50), _p(101, ROOT, 0, reaped=5)), 20)
    assert seen.cpu == 0


def test_a_process_whose_time_went_back_counts_nothing() -> None:
    tree = _tree()
    tree.step(_r(_p(ROOT, 50, 5)), 10)
    assert tree.step(_r(_p(ROOT, 50, 4)), 20).cpu == 0


def test_the_names_in_the_tree_are_given() -> None:
    tree = _tree()
    seen = tree.step(_r(_p(ROOT, 50, name="sh"), _p(101, ROOT, name="docker")), 10)
    assert seen.names == frozenset({"sh", "docker"})


# -- when it is over (R8) -----------------------------------------------------------------------


def test_the_limit_is_a_quarter_above_the_grant_and_at_least_half_a_cpu() -> None:
    assert limit(1) == 1.5
    assert limit(2) == 2.5
    assert limit(8) == 10.0


class _Run:
    """A helper's readings every 10 s, with a made-up clock: *rates* in CPUs, one per reading."""

    def __init__(self, granted: int = 1, window: int = 60) -> None:
        self.usage = Usage(ID, "sweep", granted, most=5, window=window, now=0.0)
        self.now = 0.0
        self.lines: list[str] = []
        self.usage.read(0.0, None, 10.0)

    def go(self, *rates: float, every: float = 10.0, seen: str | None = None) -> None:
        for rate in rates:
            self.now += every
            line = self.usage.read(self.now, rate * every, 10.0, seen)
            if line is not None:
                self.lines.append(line)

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
    use = run.usage.use(run.now)
    assert use.state == "unknown" and "ps did not answer" in use.reason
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


def test_blind_names_a_container_client_and_a_nested_container_reservation() -> None:
    from datetime import UTC, datetime

    def hold(hold_id: str, parent: str | None, container: bool) -> Hold:
        return Hold(
            id=hold_id,
            parent=parent,
            command="x",
            tool=None,
            directory="/w",
            asked=1,
            least=1,
            granted=1,
            jobs=1,
            container=container,
            own=False,
            granted_at=datetime(2027, 1, 1, tzinfo=UTC),
        )

    assert "podman" in (blind(frozenset({"sh", "podman"}), ID, ()) or "")
    deep = (hold(ID, None, False), hold(INNER, ID, False), hold(OTHER, INNER, True))
    assert OTHER in (blind(frozenset({"sh"}), ID, deep) or "")
    assert blind(frozenset({"sh"}), ID, deep[:2]) is None
    assert blind(frozenset({"sh"}), INNER, (hold(ID, None, True), hold(INNER, ID, False))) is None


# -- what is said (R10) -------------------------------------------------------------------------


def test_one_line_when_it_starts_and_one_when_it_ends() -> None:
    run = _Run()
    run.go(4.2, 4.2, 4.2, 4.2, 4.2, 4.2)
    assert len(run.lines) == 1
    warn = run.lines[0]
    assert warn.startswith(f"fr hosts run: {ID}: sweep is over its grant: uses 4.2 CPUs of 1 ")
    assert "for 1m" in warn and "`--cpus 1-5`" in warn and "{cpus}" in warn
    run.go(0, 0, 0, 0, 0, 0)
    assert len(run.lines) == 2
    assert run.lines[1].startswith(f"fr hosts run: {ID}: sweep is back within its grant")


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
    usage = Usage(ID, "\x1b[31m" + "é" * 400, 1, most=5, window=60, now=0.0)
    usage.read(0.0, None, 10.0)
    lines = [usage.read(10.0 * n, 30.0, 10.0) for n in range(1, 8)]
    said = [line for line in lines if line is not None]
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
    assert text.startswith("over its grant: uses 3.0 CPUs of 1 granted, for 2m; start it again")
    run = _Run()
    run.go(0.5, 0.5, 0.5, 0.5, 0.5, 0.5)
    assert describe(run.usage.use(run.now), 1, 5) == "uses at least 0.5 CPUs of 1 granted (last 1m)"
    run = _Run()
    run.go(0.5)
    assert describe(run.usage.use(run.now), 1, 5).startswith("measuring: uses at least 0.5 CPUs")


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
    run.usage.read(run.now, None, 1.0)
    for _ in range(6):
        run.now += 1
        line = run.usage.read(run.now, 3.0, 1.0)
        if line is not None:
            run.lines.append(line)
    assert run.state == "over" and len(run.lines) == 1
