"""Is a merge queue candidate's red CI a confirmed job timeout? (spec
2026-12-batch-ci-reliability R10, R16, R17)

`fr.triage.ci_timeout.judge` is pure over `commit_checks` records and an annotation reader.
The records and the annotations are the forge's own answers for queue runs 52734142137 and
52742169137 (`tests/fixtures/ci_timeout/`), cut to the fields fr reads; each case below
changes one thing of them.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
from fr.gh import GhError
from fr.ghclient import UnsupportedForgeOperation
from fr.triage.ci_timeout import TimedOutRun, judge

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "ci_timeout"
GATES = ("ci-ok",)
EXCEEDED = "The job has exceeded the maximum execution time of 20m0s"
CANCELED = "The operation was canceled."


def _run(run: int, attempt: int) -> tuple[list[dict[str, Any]], dict[int, list[dict[str, Any]]]]:
    doc = json.loads((FIXTURES / f"run-{run}.json").read_text())
    (got,) = [a for a in doc["attempts"] if a["attempt"] == attempt]
    notes = {int(k): v for k, v in got["annotations"].items()}
    return copy.deepcopy(got["checks"]), notes


def _reader(
    notes: dict[int, list[dict[str, Any]]], asked: list[int] | None = None
) -> Callable[[int], Sequence[dict[str, Any]]]:
    def read(check_run_id: int) -> Sequence[dict[str, Any]]:
        if asked is not None:
            asked.append(check_run_id)
        return notes.get(check_run_id, [])

    return read


def _named(checks: list[dict[str, Any]], name: str) -> dict[str, Any]:
    (got,) = [c for c in checks if c["name"] == name]
    return got


@pytest.mark.parametrize(
    ("run", "attempt", "jobs"),
    [
        (52734142137, 1, ("test (3)",)),
        (52734142137, 2, ("test (3)",)),
        (52742169137, 1, ("test (1)", "test (3)", "test (4)")),
        (52742169137, 2, ("test (4)",)),
    ],
)
def test_the_runs_of_the_issue_are_confirmed_timeouts_naming_run_attempt_and_shards(
    run: int, attempt: int, jobs: tuple[str, ...]
) -> None:
    checks, notes = _run(run, attempt)
    got = judge(checks, GATES, _reader(notes))
    assert got.kind == "timed-out"
    assert got.runs == (TimedOutRun(run, attempt, jobs),)
    assert got.jobs == jobs


def test_a_cancelled_job_with_only_the_cancel_note_is_not_a_timeout() -> None:
    checks, notes = _run(52734142137, 2)
    shard = _named(checks, "test (3)")
    notes[shard["check_run_id"]] = [n for n in notes[shard["check_run_id"]]
                                    if n["message"] == CANCELED]  # fmt: skip
    assert judge(checks, GATES, _reader(notes)).kind == "not"


def test_one_timed_out_job_beside_one_plainly_cancelled_is_not_a_timeout() -> None:
    checks, notes = _run(52742169137, 1)
    plain = _named(checks, "test (1)")
    notes[plain["check_run_id"]] = [{"annotation_level": "failure", "message": CANCELED}]
    assert judge(checks, GATES, _reader(notes)).kind == "not"


def test_a_timed_out_job_beside_a_failed_shard_is_not_a_timeout() -> None:
    checks, notes = _run(52734142137, 2)
    _named(checks, "test (5)")["conclusion"] = "failure"
    asked: list[int] = []
    assert judge(checks, GATES, _reader(notes, asked)).kind == "not"
    assert asked == []  # nothing is read for a run that does not qualify


def test_a_job_that_failed_with_the_timeout_text_in_its_own_note_is_not_a_timeout() -> None:
    checks, notes = _run(52734142137, 2)
    shard = _named(checks, "test (3)")
    shard["conclusion"] = "failure"
    assert notes[shard["check_run_id"]][0]["message"] == EXCEEDED
    assert judge(checks, GATES, _reader(notes)).kind == "not"


def test_a_failed_gate_with_no_cancelled_job_is_not_a_timeout() -> None:
    checks, notes = _run(52734142137, 2)
    _named(checks, "test (3)")["conclusion"] = "success"
    assert judge(checks, GATES, _reader(notes)).kind == "not"


def test_a_run_still_going_is_not_a_timeout() -> None:
    checks, notes = _run(52734142137, 2)
    for c in checks:
        c["run_status"] = "in_progress"
    assert judge(checks, GATES, _reader(notes)).kind == "not"
    checks, notes = _run(52734142137, 2)
    _named(checks, "coverage")["status"] = "queued"
    assert judge(checks, GATES, _reader(notes)).kind == "not"


@pytest.mark.parametrize(
    ("field", "value"),
    [("run_path", ".github/workflows/other.yml"), ("run_event", "pull_request")],
)
def test_a_check_of_another_workflow_or_event_is_not_a_timeout(field: str, value: str) -> None:
    checks, notes = _run(52734142137, 2)
    for c in checks:
        c[field] = value
    assert judge(checks, GATES, _reader(notes)).kind == "not"


def test_a_replaced_check_is_not_judged() -> None:
    """R16: a newer run of the same workflow and name replaced the timed-out shard."""
    checks, notes = _run(52734142137, 2)
    newer = {**_named(checks, "test (3)"), "conclusion": "success", "run_id": 99,
             "check_run_id": 99}  # fmt: skip
    assert judge([*checks, newer], GATES, _reader(notes)).kind == "not"


def test_a_job_concluded_timed_out_counts_without_an_annotation() -> None:
    checks, notes = _run(52734142137, 2)
    shard = _named(checks, "test (3)")
    shard["conclusion"] = "timed_out"
    del notes[shard["check_run_id"]]
    got = judge(checks, GATES, _reader(notes))
    assert (got.kind, got.jobs) == ("timed-out", ("test (3)",))


def test_an_annotation_read_that_fails_is_unread_with_its_cause() -> None:
    checks, _ = _run(52734142137, 2)

    def broken(check_run_id: int) -> Sequence[dict[str, Any]]:
        raise GhError("HTTP 502: Bad Gateway")

    got = judge(checks, GATES, broken)
    assert got.kind == "unread"
    assert "HTTP 502" in got.why and "test (3)" in got.why


def test_a_forge_without_annotations_is_not_a_timeout() -> None:
    checks, _ = _run(52734142137, 2)

    def none(check_run_id: int) -> Sequence[dict[str, Any]]:
        raise UnsupportedForgeOperation("check_annotations", "tea")

    assert judge(checks, GATES, none).kind == "not"


def _with_note(message: str) -> Any:
    checks, notes = _run(52734142137, 2)
    shard = _named(checks, "test (3)")
    notes[shard["check_run_id"]] = [
        {"annotation_level": "failure", "message": message},
        {"annotation_level": "failure", "message": CANCELED},
    ]
    return judge(checks, GATES, _reader(notes))


def test_the_captured_wording_is_a_timeout() -> None:
    """The wording the forge gave for runs 52734142137 and 52742169137."""
    assert _with_note(EXCEEDED).kind == "timed-out"


def test_the_runner_wording_is_a_timeout() -> None:
    """GitHub's documented form naming the runner; not captured here (no run of this repo
    has carried it), so it is written out by hand."""
    note = ("The job running on runner GitHub Actions 1000123 has exceeded the maximum "
            "execution time of 360 minutes.")  # fmt: skip
    assert _with_note(note).kind == "timed-out"


@pytest.mark.parametrize(
    "note",
    [
        f"{EXCEEDED} (printed by a test)",
        f"echo {EXCEEDED}",
        "The job running on runner x has exceeded the maximum execution time of 360 minutes. "
        "and more",
    ],
)
def test_either_wording_must_match_whole(note: str) -> None:
    assert _with_note(note).kind == "not"


def test_annotations_are_read_only_for_the_cancelled_jobs_of_a_qualifying_run() -> None:
    checks, notes = _run(52742169137, 1)
    asked: list[int] = []
    judge(checks, GATES, _reader(notes, asked))
    cancelled = sorted(c["check_run_id"] for c in checks if c["conclusion"] == "cancelled")
    assert sorted(asked) == cancelled
