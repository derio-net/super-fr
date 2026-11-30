"""The bookkeeping lane's budget guard (spec 2026-11-29-run-state-ci-cost R21).

The lane's cost is a sum over a list the repo already keeps: `.test_durations` gives every
`reads_records` test's recorded duration, and the sum must stay within half of
`artifact-tests`' job limit on four workers. The half allows for runner speed and
contention: the two slowest readers ran 2.8 to 4 times their recorded durations on a busy
shard.
"""

from __future__ import annotations

import json
import statistics
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
CI = REPO / ".github" / "workflows" / "ci.yml"
DURATIONS = REPO / ".test_durations"
WORKERS = 4
JOB = "artifact-tests"


def budget_seconds(workflow: Mapping[str, Any]) -> int:
    """Half of the job's worker-seconds: `timeout-minutes × 60 × 4 // 2`."""
    minutes = workflow["jobs"][JOB]["timeout-minutes"]
    return int(minutes) * 60 * WORKERS // 2


def lane_tests(root: Path) -> list[str]:
    """The lane's tests, selected the way the lane selects them. `addopts` is replaced so the
    repo's `-m 'not scenario'` does not hide a `scenario`-marked reader."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "-o",
            "addopts=--strict-markers",
            "-m",
            "reads_records",
            "-p",
            "no:cacheprovider",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
    )
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    # `-q` prints one node id per line, then a blank line and the summary.
    ids: list[str] = []
    for line in result.stdout.splitlines():
        if not line.strip():
            break
        if "::" in line:
            ids.append(line.strip())
    return ids


def lane_cost(ids: Sequence[str], durations: Mapping[str, float]) -> tuple[float, list[str]]:
    """The summed recorded duration of *ids* (a test missing from *durations* counts at the
    file's median) and the five slowest ids, slowest first."""
    median = statistics.median(durations.values()) if durations else 0.0
    cost = {node: float(durations.get(node, median)) for node in ids}
    top = sorted(cost, key=lambda node: (-cost[node], node))[:5]
    return sum(cost.values()), top


def check_budget(ids: Sequence[str], durations: Mapping[str, float], budget: int) -> None:
    total, top = lane_cost(ids, durations)
    assert total <= budget, (
        f"the bookkeeping lane's {len(ids)} reads_records tests cost {total:.0f} "
        f"worker-seconds by .test_durations, above the budget of {budget} (half of "
        f"{JOB}'s timeout-minutes x 60 x {WORKERS}); the five slowest: {', '.join(top)}"
    )


# ── the arithmetic, over fixture dicts ────────────────────────────────────


def test_budget_is_half_the_jobs_worker_seconds() -> None:
    assert budget_seconds({"jobs": {JOB: {"timeout-minutes": 10}}}) == 1200
    assert budget_seconds({"jobs": {JOB: {"timeout-minutes": 20}}}) == 2400


def test_lane_cost_sums_the_recorded_durations() -> None:
    durations = {"a.py::t1": 1.5, "a.py::t2": 2.5, "b.py::t3": 10.0}
    total, top = lane_cost(["a.py::t1", "b.py::t3"], durations)
    assert total == 11.5
    assert top == ["b.py::t3", "a.py::t1"]


def test_a_test_missing_from_the_file_counts_at_its_median() -> None:
    durations = {"a.py::t1": 1.0, "a.py::t2": 3.0, "a.py::t3": 100.0}
    total, _ = lane_cost(["a.py::t1", "new.py::t9"], durations)
    assert total == 1.0 + 3.0


def test_the_five_slowest_are_named_slowest_first() -> None:
    durations = {f"m.py::t{i}": float(i) for i in range(10)}
    _, top = lane_cost(list(durations), durations)
    assert top == ["m.py::t9", "m.py::t8", "m.py::t7", "m.py::t6", "m.py::t5"]


def test_a_lane_over_budget_fails_naming_the_sum_the_budget_and_the_slowest() -> None:
    durations = {f"m.py::t{i}": 100.0 + i for i in range(7)}
    with pytest.raises(AssertionError) as caught:
        check_budget(list(durations), durations, 600)
    message = str(caught.value)
    assert "cost 721 worker-seconds" in message
    assert "budget of 600" in message
    assert "m.py::t6, m.py::t5, m.py::t4, m.py::t3, m.py::t2" in message
    assert "m.py::t1" not in message.split("slowest:")[1]


def test_a_lane_within_budget_passes() -> None:
    check_budget(["m.py::t1"], {"m.py::t1": 600.0}, 600)


# ── the real files ────────────────────────────────────────────────────────


def test_the_bookkeeping_lane_fits_its_budget() -> None:
    workflow = yaml.safe_load(CI.read_text("utf-8"))
    durations = json.loads(DURATIONS.read_text("utf-8"))
    ids = lane_tests(REPO)
    assert ids, "no test carries reads_records: the lane would run nothing"
    check_budget(ids, durations, budget_seconds(workflow))
