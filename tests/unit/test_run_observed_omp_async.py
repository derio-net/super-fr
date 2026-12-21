"""A non-PTY omp `bash` call backgrounded after 60 s (super-fr#2155): its `toolResult` is only
the launch acknowledgement, and the command ends at its own `job_result`. Over omp 19.8.6's
CAPTURED records (`tests/fixtures/omp/sessions/async-bash.jsonl`), laid into the captured main
session (`tests.unit.omp_fixture`), read by the real session reader through `deliver`'s walk
witness.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from click.exceptions import Exit
from fr.run import omp_store as omp
from fr.run.telemetry import orchestrator_ran_since

from tests.unit.omp_fixture import FIXTURES, lay_out
from tests.unit.test_run_evidence_walk import _forged, _gate, _owed_good
from tests.unit.test_verification_walk import _home

pytestmark = pytest.mark.own_artifacts

__all__ = ["_home"]

LONG = "toolu_01XSRSeGUzNQTGSBr2yT2CfH"
"""The backgrounded call: started 13:53:02.700Z, acknowledged 13:54:02.709Z, its
`job_result` at 13:54:08.712Z (status 0)."""
PTY = "toolu_01WgrurLB7Nzk5iVDkN9w9Ef"
"""A foreground PTY call: started 13:56:29.045Z, its result at 13:56:29.148Z, no status."""
PIN = "export FR_HARNESS_FR='11.0.0rc4 /opt/fr' FR_HARNESS=omp; "
OPENED = "2026-12-21T13:50:00+00:00"
"""Before the captured calls: the unit the walk is witnessed for opened then."""

Edit = Callable[[list[dict[str, Any]]], None]


def _captured(call: str) -> list[dict[str, Any]]:
    """The captured records of `call`: its assistant message, start, result(s)."""
    found = []
    for line in (FIXTURES / "async-bash.jsonl").read_text().splitlines():
        record = json.loads(line)
        message, data = record.get("message") or {}, record.get("data") or {}
        if (
            any(b.get("id") == call for b in message.get("content") or [])
            or message.get("toolCallId") == call
            or data.get("toolCallId") == call
        ):
            found.append(record)
    return found


def _ack(records: list[dict[str, Any]]) -> dict[str, Any]:
    return next(
        r["message"] for r in records if (r.get("message") or {}).get("role") == "toolResult"
    )


def _job(records: list[dict[str, Any]]) -> dict[str, Any]:
    return next(r for r in records if r.get("customType") == "job_result")


def _job_details(records: list[dict[str, Any]]) -> dict[str, Any]:
    return _job(records)["data"]["result"]["details"]


def _run_as(records: list[dict[str, Any]], command: str) -> None:
    """Re-point the captured command (stored with the pin prefix) at `command`."""
    for record in records:
        message, data = record.get("message") or {}, record.get("data") or {}
        for block in message.get("content") or []:
            if block.get("type") == "toolCall":
                block["arguments"]["command"] = PIN + command
        if record.get("customType") == "tool_execution_start":
            data["args"]["command"] = PIN + command


def _session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    command: str,
    *,
    call: str = LONG,
    edit: Edit | None = None,
    into_sub: bool = False,
) -> Path:
    """The captured main session with `call`'s records appended (its command re-pointed,
    then `edit` applied); this process is that omp session. `into_sub` moves the
    `job_result` into the subagent's own file instead."""
    records = _captured(call)
    _run_as(records, command)
    if edit is not None:
        edit(records)
    moved = [r for r in records if into_sub and r.get("customType") == "job_result"]
    kept = [r for r in records if r not in moved]
    layout = lay_out(
        tmp_path / "omp",
        edit_main=lambda main: main.extend(kept),
        edit_sub=lambda sub: sub.extend(moved),
    )
    for name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "OPENCODE", "PI_SESSION_FILE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in layout.env().items():
        monkeypatch.setenv(name, value)
    return layout.main


def _stamp(log: Path, at: str) -> None:
    moment = _dt.datetime.fromisoformat(at).timestamp()
    os.utime(log, (moment, moment))


def _walk(root: Path) -> str:
    return f"cd {root} && uv run fr verification walk --run w1 --model m"


# --- the store: the call ends at its own job_result --------------------------------


def test_a_backgrounded_call_ends_at_its_job_result_with_its_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    main = _session(tmp_path, monkeypatch, "sleep 66; echo shape-probe-done")

    item = next(i for i in omp.load(main).tool_items() if i.call_id == LONG)  # type: ignore[union-attr]

    assert item.began == _dt.datetime.fromisoformat("2026-12-21T13:53:02.700+00:00")
    assert item.ended == _dt.datetime.fromisoformat("2026-12-21T13:54:08.712+00:00")
    assert (item.status, item.exit_code) == ("completed", 0)
    assert item.output is not None and item.output.startswith("shape-probe-done")


def test_an_acknowledgement_with_no_job_result_is_still_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    main = _session(
        tmp_path,
        monkeypatch,
        "sleep 66",
        edit=lambda records: records.remove(_job(records)),
    )

    item = next(i for i in omp.load(main).tool_items() if i.call_id == LONG)  # type: ignore[union-attr]

    assert (item.status, item.ended, item.exit_code) == ("running", None, None)


# --- the delivery witness: the walk log against the call's real window -------------


def test_a_walk_log_written_after_the_acknowledgement_before_completion_is_accepted(
    tmp_path: Path, _home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _owed_good(tmp_path)
    log = _forged(root, _home)
    _stamp(log, "2026-12-21T13:54:05+00:00")
    _session(tmp_path, monkeypatch, _walk(root))

    assert _gate(root, log, opened=OPENED).startswith("forged.log@")


@pytest.mark.parametrize(
    "at",
    [
        "2026-12-21T13:53:00+00:00",  # before the walk started
        "2026-12-21T13:54:10+00:00",  # after its completion, past the slack
    ],
)
def test_a_walk_log_outside_the_completed_window_is_refused(
    tmp_path: Path,
    _home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    at: str,
) -> None:
    root = _owed_good(tmp_path)
    log = _forged(root, _home)
    _stamp(log, at)
    _session(tmp_path, monkeypatch, _walk(root))

    with pytest.raises(Exit):
        _gate(root, log, opened=OPENED)

    assert "not written by the command of yours" in capsys.readouterr().err.replace("\n", " ")


def test_a_status_less_pty_walk_is_not_credited(
    tmp_path: Path,
    _home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = _owed_good(tmp_path)
    log = _forged(root, _home)
    _stamp(log, "2026-12-21T13:56:29.100000+00:00")
    _session(tmp_path, monkeypatch, _walk(root), call=PTY)

    with pytest.raises(Exit):
        _gate(root, log, opened=OPENED)

    assert "no command of yours ran it" in capsys.readouterr().err.replace("\n", " ")


def test_a_job_result_in_another_sessions_file_does_not_end_the_call(
    tmp_path: Path,
    _home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = _owed_good(tmp_path)
    log = _forged(root, _home)
    _stamp(log, "2026-12-21T13:54:05+00:00")
    _session(tmp_path, monkeypatch, _walk(root), into_sub=True)

    with pytest.raises(Exit):
        _gate(root, log, opened=OPENED)

    assert "no command of yours ran it" in capsys.readouterr().err.replace("\n", " ")


# --- fail closed: anything short of a proven end credits nothing ------------------


def _set(path: tuple[str, ...], value: object) -> Edit:
    """Set (or, for `...`, delete) `path` below the job_result's `data.result.details`;
    a path starting `ack` edits the acknowledgement's `details` instead, `job` the
    job_result record itself."""

    def edit(records: list[dict[str, Any]]) -> None:
        if path[0] == "ack":
            target, keys = _ack(records), path[1:]
        elif path[0] == "job":
            target, keys = _job(records), path[1:]
        else:
            target, keys = _job_details(records), path
        for key in keys[:-1]:
            target = target[key]
        if value is ...:
            del target[keys[-1]]
        else:
            target[keys[-1]] = value

    return edit


def _twice(records: list[dict[str, Any]]) -> None:
    records.append(json.loads(json.dumps(_job(records))))


def _job_first(records: list[dict[str, Any]]) -> None:
    job = _job(records)
    records.remove(job)
    records.insert(0, job)


UNPROVEN: dict[str, Edit] = {
    "another call id": _set(("job", "data", "toolCallId"), "toolu_other"),
    "another tool": _set(("job", "data", "toolName"), "eval"),
    "another job id": _set(("async", "jobId"), "sleep-2"),
    "another async type": _set(("async", "type"), "eval"),
    "no async block on the result": _set(("async",), ...),
    "a failed job": _set(("async", "state"), "failed"),
    "a cancelled job": _set(("async", "state"), "cancelled"),
    "a job still running": _set(("async", "state"), "running"),
    "no state": _set(("async", "state"), ...),
    "no status": _set(("trace", "status"), ...),
    "a string status": _set(("trace", "status"), "0"),
    "a boolean status": _set(("trace", "status"), False),
    "a float status": _set(("trace", "status"), 0.0),
    "a nonzero exit": _set(("trace", "status"), 1),
    "a result that is an error with status 0": _set(("job", "data", "result", "isError"), True),
    "an acknowledgement that is an error": _set(("ack", "isError"), True),
    "an acknowledgement that is not running": _set(("ack", "details", "async", "state"), "done"),
    "an acknowledgement with no job id": _set(("ack", "details", "async", "jobId"), ...),
    "an acknowledgement of another type": _set(("ack", "details", "async", "type"), "task"),
    "two job_results for the call": _twice,
    "a job_result before the acknowledgement": _job_first,
    "a completion before the acknowledgement": _set(("job", "timestamp"), "2026-12-21T13:54:00Z"),
    "a completion before the start": _set(("job", "timestamp"), "2026-12-21T13:50:00Z"),
    "an unreadable completion time": _set(("job", "timestamp"), "soon"),
    "no completion time": _set(("job", "timestamp"), ...),
    "a naive completion time": _set(("job", "timestamp"), "2026-12-21T13:54:08"),
}


@pytest.mark.parametrize("label", sorted(UNPROVEN))
def test_an_unproven_end_is_no_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, label: str
) -> None:
    _session(tmp_path, monkeypatch, "sleep 66; echo walk-marker", edit=UNPROVEN[label])

    windows = orchestrator_ran_since(os.environ, lambda c: "walk-marker" in c, OPENED)

    assert windows == [], label


def test_the_captured_completion_is_a_window_from_start_to_job_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control for `test_an_unproven_end_is_no_window`: the same layout unedited."""
    _session(tmp_path, monkeypatch, "sleep 66; echo walk-marker")

    windows = orchestrator_ran_since(os.environ, lambda c: "walk-marker" in c, OPENED)

    assert windows == [
        (
            _dt.datetime.fromisoformat("2026-12-21T13:53:02.700+00:00"),
            _dt.datetime.fromisoformat("2026-12-21T13:54:08.712+00:00"),
        )
    ]
