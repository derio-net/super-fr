"""The drive activity log (spec 2026-11-19-batch-train-truth R22)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import fr.commands.triage_batch_cmd as batch
import pytest
from fr.triage.drive_log import KINDS, LOG_FILE, DriveLog

NOW = datetime(2026, 11, 19, 12, 0, 5, tzinfo=UTC)


def test_append_writes_a_timestamp_a_kind_and_the_line(tmp_path: Path) -> None:
    DriveLog(tmp_path).append("pass", "3 done", NOW)
    assert (tmp_path / LOG_FILE).read_text() == "2026-11-19T12:00:05Z pass 3 done\n"


def test_a_multi_line_message_is_one_entry(tmp_path: Path) -> None:
    DriveLog(tmp_path).append("transient", "a\n  b\nc", NOW)
    assert DriveLog(tmp_path).tail() == ["2026-11-19T12:00:05Z transient a b c"]


def test_a_write_that_would_pass_the_limit_rotates_keeping_one_previous(tmp_path: Path) -> None:
    log = DriveLog(tmp_path, limit=120)
    for i in range(12):
        log.append("action", f"line {i:02d}", NOW)
    assert (tmp_path / "drive.log.1").exists()
    assert not (tmp_path / "drive.log.2").exists()
    assert (tmp_path / LOG_FILE).stat().st_size <= 120
    # the newest line is in the live file; one previous file holds the older ones
    assert log.tail(1)[0].endswith("line 11")


def test_tail_spans_the_rotation_boundary_and_returns_the_newest_n(tmp_path: Path) -> None:
    log = DriveLog(tmp_path, limit=100)
    for i in range(8):
        log.append("action", f"n{i}", NOW)
    got = log.tail(5)
    assert [x.rsplit(" ", 1)[1] for x in got] == ["n3", "n4", "n5", "n6", "n7"]
    assert (tmp_path / "drive.log.1").exists()
    assert DriveLog(tmp_path / "none").tail() == []


def test_follow_yields_lines_appended_after_a_rotation(tmp_path: Path) -> None:
    log = DriveLog(tmp_path, limit=100)
    log.append("action", "old", NOW)
    steps = iter(["a", "b", "c", "d", "e"])
    seen: list[str] = []

    def poll(_: float) -> None:  # the fake clock: each wait appends one line
        try:
            log.append("action", next(steps) * 20, NOW)
        except StopIteration:
            raise KeyboardInterrupt from None

    with pytest.raises(KeyboardInterrupt):
        for line in log.follow(sleep=poll):
            seen.append(line)
    assert [x.rsplit(" ", 1)[1] for x in seen] == [c * 20 for c in "abcde"]
    assert (tmp_path / "drive.log.1").exists()  # it did rotate while followed


def test_follow_yields_both_lines_of_one_poll_whose_second_rotates(tmp_path: Path) -> None:
    """The first line lands in the file being followed, the second moves it to drive.log.1:
    the follower drains the old file before it reads the new one, so neither is lost."""
    log = DriveLog(tmp_path, limit=100)
    log.append("action", "old", NOW)
    rounds = iter([("a" * 20, "b" * 60)])
    seen: list[str] = []

    def poll(_: float) -> None:
        try:
            first, second = next(rounds)
        except StopIteration:
            raise KeyboardInterrupt from None
        log.append("action", first, NOW)
        assert not (tmp_path / "drive.log.1").exists()
        log.append("action", second, NOW)
        assert (tmp_path / "drive.log.1").exists()  # the second line rotated the file

    with pytest.raises(KeyboardInterrupt):
        for line in log.follow(sleep=poll):
            seen.append(line)
    assert [x.rsplit(" ", 1)[1] for x in seen] == ["a" * 20, "b" * 60]


class _Console:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def print(self, line: str, **_: object) -> None:
        self.lines.append(line)


def test_say_prints_and_appends_only_while_a_log_is_attached(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _Console()
    monkeypatch.setattr(batch, "console", out)
    monkeypatch.setattr(batch, "_now", lambda: NOW)
    batch._emit("action", "no log attached")  # plan mode and --once: unchanged output
    assert not (tmp_path / LOG_FILE).exists()
    with batch.drive_log_attached(DriveLog(tmp_path)):
        batch._emit("pass", "attached")
        batch._say("also routed")
    batch._emit("pass", "detached again")
    assert out.lines == ["no log attached", "attached", "also routed", "detached again"]
    assert DriveLog(tmp_path).tail() == [
        "2026-11-19T12:00:05Z pass attached",
        "2026-11-19T12:00:05Z action also routed",
    ]


def test_a_log_that_cannot_be_written_never_stops_the_driver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _Console()
    monkeypatch.setattr(batch, "console", out)
    blocked = tmp_path / "blocked"
    blocked.write_text("a file where the state directory should be")
    with batch.drive_log_attached(DriveLog(blocked)):
        batch._emit("pass", "still printed")
    assert out.lines == ["still printed"]


def test_the_supervisors_restart_line_lands_in_the_same_file(tmp_path: Path) -> None:
    from fr.triage.supervise import Supervisor

    sup = Supervisor(lambda pid: ["true"], tmp_path, now=lambda: NOW + timedelta(seconds=1))
    sup._say("restart", "the driver crashed (SIGKILL); restart 1 in 5s")
    log = DriveLog(tmp_path)
    log.append("pass", "from the driver", NOW)
    assert [x.split(" ", 2)[1] for x in log.tail()] == ["restart", "pass"]


def _hammer(args: tuple[str, int, int]) -> None:
    directory, worker, count = args
    log = DriveLog(Path(directory), limit=4000)
    now = datetime(2026, 11, 19, tzinfo=UTC)
    for i in range(count):
        log.append("action", f"w{worker}-{i:04d} " + "p" * 60, now)


def test_concurrent_appenders_across_the_limit_never_leave_a_near_empty_previous(
    tmp_path: Path,
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    # separate DriveLog objects and open files, as separate processes have
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(_hammer, [(str(tmp_path), w, 120) for w in range(4)]))
    previous = (tmp_path / "drive.log.1").read_text()
    current = (tmp_path / "drive.log").read_text()
    # every rotation moved a (nearly) full file: a double rotation would leave one line
    assert len(previous) > 4000 - 200
    assert len(previous.splitlines()) > 20
    for line in previous.splitlines() + current.splitlines():
        assert line.endswith("p" * 60)  # no torn line


# ------------------------------------------------ the folded log (spec 2027-01 R15)


def _at(n: int) -> str:
    return f"2027-01-01T10:{n:02d}:00Z"


def test_a_routine_kind_becomes_one_line_with_its_number_and_first_and_last_time() -> None:
    from fr.triage.drive_log import Digested, digest

    lines = [
        f"{_at(1)} action collect: 1 issue viewed, 9 carried over",
        f"{_at(2)} action dispatch b-one: started",
        f"{_at(3)} action collect: 2 issues viewed, 8 carried over",
        f"{_at(4)} pass quiet: 5 probes unchanged",
        f"{_at(5)} action collect: 1 issue viewed, 9 carried over",
    ]
    assert digest(lines) == [
        Digested("collect", 3, _at(1), _at(5)),
        Digested("quiet pass", 1, _at(4), _at(4)),
        Digested(f"{_at(2)} action dispatch b-one: started"),
    ]
    assert digest(lines)[0].words == f"collect: 3 lines, {_at(1)} to {_at(5)}"
    assert digest(lines)[2].words == f"{_at(2)} action dispatch b-one: started"


def test_each_routine_kind_folds_and_a_queue_line_only_when_it_repeats_the_one_before() -> None:
    from fr.triage.drive_log import digest

    q1 = "action queue o/r: on abc · a ready"
    q2 = "action queue o/r: on abc · a in train abc slot 1"
    lines = [
        f"{_at(1)} {q1}",
        f"{_at(2)} action adopt a: archived on the default branch already",
        f"{_at(3)} {q1}",
        f"{_at(4)} action refresh o/r#1 (a): refreshed",
        f"{_at(5)} {q2}",
        f"{_at(6)} action adopt b: archived on the default branch already",
        f"{_at(7)} {q2}",
        f"{_at(8)} {q2}",
    ]
    out = digest(lines)
    assert [(d.line, d.count) for d in out] == [
        ("queue o/r, the same line again", 3),
        ("adopt", 2),
        (f"{_at(5)} {q2}", 1),
        ("claim refresh", 1),
        (f"{_at(1)} {q1}", 1),
    ]


@pytest.mark.parametrize(
    "line",
    [
        "refusal the driver refused: a reason",
        "stop stopped: interrupted",
        "transient forge read failed: 502",
        "wait wait: b (o/r#2) waits for your answer (question) 0m",
        "action warn b: CI failing",
        "action dispatch b: started",
        "action queue-land o/r: landed b",
        "action something-new: fr lists no such kind",
        "restart the driver restarted",
        "pass in flight 4 (4 working)",
    ],
)
def test_every_line_fr_does_not_list_as_routine_is_whole(line: str) -> None:
    from fr.triage.drive_log import Digested, digest

    lines = [f"{_at(i)} {line}" for i in range(3)]
    assert digest(lines) == [Digested(f"{_at(i)} {line}") for i in (2, 1, 0)]


def test_no_whole_line_is_capped_within_the_lines_it_is_given() -> None:
    from fr.triage.drive_log import digest

    lines = [f"2027-01-01T{i // 60:02d}:{i % 60:02d}:00Z action warn b{i}: red" for i in range(400)]
    out = digest(lines)
    assert len(out) == 400 and out[0].line == lines[-1] and out[-1].line == lines[0]


def _driver_lines() -> tuple[list[str], list[str]]:
    """The lines the driver writes for each routine verb, as its own code words them: the
    success forms, and every other form of the same verbs (failures, holds, other events)."""
    from fr.triage.batch_drive import action_line
    from fr.triage.batch_drive_types import Action
    from fr.triage.wave_queue import QueuePlan, queue_line

    def refresh(outcome: str) -> str:
        return action_line(Action("refresh", "b1", "heartbeat due", key="o/r#1"), outcome)

    routine = [
        "action " + refresh("refreshed"),
        "action " + action_line(Action("adopt", "b1", "archived on the default branch already")),
        "action collect: 1 issue viewed, 11 carried over",
        "action collect: 2 issues viewed, 0 carried over",
        "pass quiet: 3 probes unchanged",
        "pass quiet: 1 probe unchanged; in flight 4 (4 working)",
    ]
    whole = [
        "action " + refresh("failed: Post https://api.github.com/graphql: unexpected EOF"),
        "action " + refresh("s-bbbbbbbb holds o/r#1 for batch theirs until 12:00"),
        "action " + refresh(""),
        "action " + action_line(Action("adopt", "b1", "close-out PR #7 merged")),
        "action " + action_line(Action("adopt", "b1", "archive PR #8 merged")),
        "action collect failed: rate limited",
        "pass quiet pass interrupted",
        "action queue comment on o/r#3 not written: HTTP 502",
        "action " + queue_line(QueuePlan("o/r", ())).replace("queue o/r: on", "queue o/r: off"),
    ]
    return [f"{_at(1)} {x}" for x in routine], [f"{_at(1)} {x}" for x in whole]


def test_only_the_drivers_success_form_of_a_routine_verb_is_folded() -> None:
    """p1-r2: a failed claim refresh, a held one and every other form of a routine verb is
    whole; each success form the driver writes folds."""
    from fr.triage.drive_log import digest

    routine, whole = _driver_lines()
    for line in routine:
        assert digest([line, line])[0].folded, line
    for line in whole:
        assert [d.line for d in digest([line, line])] == [line, line], line


def test_a_failed_refresh_between_two_successes_stays_whole() -> None:
    from fr.triage.drive_log import digest

    ok = f"{_at(1)} action refresh o/r#1 (b1): refreshed"
    bad = f"{_at(2)} action refresh o/r#1 (b1): failed: unexpected EOF"
    out = digest([ok, bad, ok.replace(_at(1), _at(3))])
    assert [(d.line, d.count) for d in out] == [("claim refresh", 2), (bad, 1)]


def test_a_repeated_queue_line_is_one_the_driver_writes_for_its_queue() -> None:
    from fr.triage.drive_log import digest
    from fr.triage.wave_queue import QueuePlan, queue_line

    line = f"{_at(1)} action {queue_line(QueuePlan('o/r', ()))}"
    assert digest([line, line])[0].line == "queue o/r, the same line again"
    comment = f"{_at(1)} action queue comment on o/r#3 not written: HTTP 502"
    assert [d.line for d in digest([comment, comment])] == [comment, comment]


def test_the_routine_verbs_are_the_ones_the_driver_writes() -> None:
    from typing import get_args

    from fr.triage.batch_drive_types import ActionKind
    from fr.triage.drive_log import ROUTINE
    from fr.triage.wave_queue import QueuePlan, queue_line

    verbs = {
        form.pattern.split(" ", 1)[0].rstrip(":") for _, kind, form in ROUTINE if kind == "action"
    }
    assert {"adopt", "refresh"} <= set(get_args(ActionKind))
    assert verbs - {"adopt", "refresh"} == {"collect"}
    assert queue_line(QueuePlan("o/r", ())).startswith("queue o/r: ")


# --------------------------------------------- a session's terminal (spec 2027-01 R19)

SCREEN = "$ export TOKEN=planted-secret\n> planted-prompt: its last lines: planted-again"


def _stalled(monkeypatch: pytest.MonkeyPatch, wait: str) -> str:
    """The message of herdr-core's own *wait* when its harness never comes up, with `SCREEN` on
    the terminal."""
    from itertools import count

    from fr_herdr import hc_session

    monkeypatch.setattr(hc_session, "get", lambda address: {"status": {"state": "idle"}})
    monkeypatch.setattr(hc_session, "read_text", lambda address: SCREEN)
    args = ("t12", "s-1") if wait == "wait_prompt_taken" else ("t12", "omp", "s-1")
    ticks = count()
    with pytest.raises(hc_session.SessionError) as stalled:
        getattr(hc_session, wait)(
            *args, timeout=1, sleep=lambda s: None, clock=lambda: float(next(ticks))
        )
    assert "planted-secret" in str(stalled.value), "the error quotes the terminal"
    return str(stalled.value)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    "wait", ["wait_ready", "wait_running", "wait_turn_started", "wait_prompt_taken"]
)
def test_no_page_quotes_the_terminal_a_stalled_session_error_holds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, wait: str, kind: str
) -> None:
    """l-security-r1: both ends of the marker, whatever the event's kind: the entry keeps its
    time, kind, subject and message up to the terminal's lines, then says where they are;
    `drive.log` itself keeps them."""
    from fr.triage.drive_log import digest
    from fr.triage.kanban_render import activity_section

    error = _stalled(monkeypatch, wait)
    log = DriveLog(tmp_path)
    log.append(kind, f"dispatch b1: {error} (dispatch-failed:herdr-core); the pass ended", NOW)
    entries = log.tail()
    assert "planted-secret" in entries[0] and "planted-again" in entries[0], "the log keeps all"
    (shown,) = digest(entries)
    said = " ".join(error.split("its last lines:")[0].split())
    stamp = entries[0].split(" ", 1)[0]
    assert shown.words == (
        f"{stamp} {kind} dispatch b1: {said} its last lines are in drive.log on this host"
    )
    section = activity_section(entries)
    assert "planted" not in section and "its last lines are in drive.log on this host" in section


def test_a_folded_line_quotes_no_terminal_either() -> None:
    """l-security-r1: a line folded into its routine kind shows the kind alone, and the queue
    line its repeats fold onto is cut like any other."""
    from fr.triage.drive_log import digest

    quiet = f"{_at(1)} pass quiet: 3 probes unchanged; in flight b1; its last lines: planted"
    queue = f"{_at(2)} action queue o/r: on abc; b1; its last lines: planted"
    shown = [d.words for d in digest([quiet, quiet, queue, queue])]
    assert shown == [
        f"queue o/r, the same line again: 1 line, {_at(2)} to {_at(2)}",
        f"{_at(2)} action queue o/r: on abc; b1; its last lines are in drive.log on this host",
        f"quiet pass: 2 lines, {_at(1)} to {_at(1)}",
    ]
