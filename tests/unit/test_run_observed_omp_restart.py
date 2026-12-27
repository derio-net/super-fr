"""A child that outlived an omp restart: the parent records its `job_result` as `aborted`,
then a `custom` `subagent_reactivation` naming it, and at its real end a `custom_message`
`async-result` whose `details.jobs[]` names it `completed`. Over omp 19.8.14's CAPTURED
records (`tests/fixtures/omp/restart/main.jsonl`); each variant moves, drops or renames
a captured record, never builds one."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fr.run import omp_store as omp

pytestmark = pytest.mark.own_artifacts

CAPTURE = (
    Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "omp" / "restart" / "main.jsonl"
)
STEM = "2026-12-26T16-29-56-668Z_862cf75c-824b-47da-b547-90cc9c9e469e"
CHILD = "Phase1Finisher"


def _rows() -> list[dict[str, Any]]:
    return [json.loads(line) for line in CAPTURE.read_text().splitlines()]


def _is(row: dict[str, Any], kind: str) -> bool:
    return row.get("customType") == kind


def _dispatch(tmp_path: Path, rows: list[dict[str, Any]]) -> omp.Dispatch:
    path = tmp_path / f"{STEM}.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    file = omp.load(path)
    assert file is not None
    found = file.dispatches()
    assert [d.child for d in found] == [CHILD]
    return found[0]


def _spawned_task() -> dict[str, Any]:
    for row in _rows():
        for block in (row.get("message") or {}).get("content") or []:
            if block.get("type") == "toolCall" and block.get("name") == "task":
                return block["arguments"]["tasks"][0]
    raise AssertionError("the capture holds no task call")


def test_a_child_reactivated_after_a_restart_finishes_at_its_completed_async_result(
    tmp_path: Path,
) -> None:
    found = _dispatch(tmp_path, _rows())

    assert found.finished
    task = _spawned_task()
    assert (found.agent, found.prompt) == (task["agent"], task["task"])
    assert found.agent == "fr-phase-executor"


def test_an_aborted_child_never_reactivated_stays_unfinished(tmp_path: Path) -> None:
    rows = [r for r in _rows() if not _is(r, "subagent_reactivation")]

    assert not _dispatch(tmp_path, rows).finished


def test_a_reactivated_child_with_no_later_completion_stays_unfinished(tmp_path: Path) -> None:
    rows = [r for r in _rows() if not _is(r, "async-result")]

    assert not _dispatch(tmp_path, rows).finished


def test_a_completion_recorded_before_the_reactivation_does_not_count(tmp_path: Path) -> None:
    rows = _rows()
    done = next(r for r in rows if _is(r, "async-result"))
    rows.remove(done)
    at = next(i for i, r in enumerate(rows) if _is(r, "subagent_reactivation"))
    rows.insert(at, done)

    assert not _dispatch(tmp_path, rows).finished


def test_a_completion_naming_another_child_does_not_count(tmp_path: Path) -> None:
    rows = _rows()
    done = next(r for r in rows if _is(r, "async-result"))
    for job in done["details"]["jobs"]:
        job["agentId"] = job["jobId"] = "SomeoneElse"

    assert not _dispatch(tmp_path, rows).finished
