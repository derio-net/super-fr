"""The bookkeeping lane's budget guard (spec 2026-11-29-run-state-ci-cost R21).

The lane's cost is a sum over a list the repo already keeps: `.test_durations` gives every
`reads_records` test's recorded duration, and the sum must stay within half of
`artifact-tests`' job limit on four workers. The half allows for runner speed and
contention: the two slowest readers ran 2.8 to 4 times their recorded durations on a busy
shard. The sum leaves out the lane's own collection time.

The same list carries each reader's `reads_records(timeout=N)`, and R22's per-test timeout is
a rule over it: a reader whose recorded duration times that contention factor is above the
job's `--timeout` asks for a timeout at least that large and below the job's own limit.
"""

from __future__ import annotations

import json
import os
import re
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
CONTENTION = 4
"""The measured slowdown of a reader on a busy shard (2.8 to 4 times its recorded time)."""


def budget_seconds(workflow: Mapping[str, Any]) -> int:
    """Half of the job's worker-seconds: `timeout-minutes × 60 × 4 // 2`."""
    minutes = workflow["jobs"][JOB]["timeout-minutes"]
    return int(minutes) * 60 * WORKERS // 2


def per_test_timeout(workflow: Mapping[str, Any]) -> int:
    """The `--timeout=<seconds>` the job's pytest step passes (R22)."""
    for step in workflow["jobs"][JOB]["steps"]:
        found = re.search(r"--timeout=(\d+)", str(step.get("run") or ""))
        if found:
            return int(found.group(1))
    raise AssertionError(f"{JOB} passes no --timeout")


def job_seconds(workflow: Mapping[str, Any]) -> int:
    return int(workflow["jobs"][JOB]["timeout-minutes"]) * 60


def lane_tests(root: Path, scratch: Path) -> dict[str, float | None]:
    """The lane's tests and each one's `reads_records(timeout=…)`, selected the way the lane
    selects them, as `tests/records_audit.py` lists them under `FR_RECORDS_LIST`. `addopts`
    is replaced so the repo's `-m 'not scenario'` does not hide a `scenario`-marked reader."""
    listed = scratch / "records-list.json"
    env = dict(os.environ, FR_RECORDS_LIST=str(listed))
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
        env=env,
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
    )
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    loaded = json.loads(listed.read_text("utf-8"))
    assert isinstance(loaded, dict)
    return loaded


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


def check_timeouts(
    lane: Mapping[str, float | None],
    durations: Mapping[str, float],
    per_test: int,
    job_limit: int,
) -> None:
    """R22 as a rule: every reader whose recorded duration x `CONTENTION` is above
    *per_test* carries a timeout at least that large and below *job_limit*."""
    wrong: list[str] = []
    for node, timeout in sorted(lane.items()):
        need = float(durations.get(node, 0.0)) * CONTENTION
        if need <= per_test:
            continue
        if timeout is None or not need <= timeout < job_limit:
            wrong.append(f"{node} (recorded x {CONTENTION} = {need:.0f} s, timeout={timeout})")
    assert not wrong, (
        f"these reads_records tests may run past {JOB}'s --timeout={per_test} on a busy "
        f"shard: give each @pytest.mark.reads_records(timeout=<seconds>), at least its "
        f"recorded duration x {CONTENTION} and below the job's {job_limit} s: " + "; ".join(wrong)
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


def test_the_per_test_timeout_is_read_from_the_jobs_pytest_step() -> None:
    workflow = {"jobs": {JOB: {"steps": [{"run": "uv sync"}, {"run": "pytest --timeout=90"}]}}}
    assert per_test_timeout(workflow) == 90


def test_a_slow_reader_without_a_timeout_fails_naming_it() -> None:
    durations = {"m.py::slow": 40.0, "m.py::fast": 29.0}
    with pytest.raises(AssertionError) as caught:
        check_timeouts({"m.py::slow": None, "m.py::fast": None}, durations, 120, 600)
    assert "m.py::slow (recorded x 4 = 160 s, timeout=None)" in str(caught.value)
    assert "m.py::fast" not in str(caught.value)


@pytest.mark.parametrize("timeout", [150, 600, 900])
def test_a_slow_readers_timeout_must_cover_it_and_stay_under_the_job(timeout: int) -> None:
    with pytest.raises(AssertionError):
        check_timeouts({"m.py::slow": timeout}, {"m.py::slow": 40.0}, 120, 600)


def test_a_slow_reader_with_a_fitting_timeout_passes() -> None:
    check_timeouts({"m.py::slow": 300, "m.py::new": None}, {"m.py::slow": 40.0}, 120, 600)


# ── the real files ────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def lane(tmp_path_factory: pytest.TempPathFactory) -> dict[str, float | None]:
    listed = lane_tests(REPO, tmp_path_factory.mktemp("lane"))
    assert listed, "no test carries reads_records: the lane would run nothing"
    return listed


def test_the_bookkeeping_lane_fits_its_budget(lane: dict[str, float | None]) -> None:
    workflow = yaml.safe_load(CI.read_text("utf-8"))
    durations = json.loads(DURATIONS.read_text("utf-8"))
    ids = sorted(lane)
    total, _ = lane_cost(ids, durations)
    # The sum, for the docs' figure (merge-protection.md); shown with -s or on a failure.
    print(f"bookkeeping lane: {len(ids)} tests, {total:.0f} worker-seconds by .test_durations")
    check_budget(ids, durations, budget_seconds(workflow))


def test_every_slow_reader_asks_for_a_timeout_that_covers_it(
    lane: dict[str, float | None],
) -> None:
    # Lens l-tests-r4: R22's per-test timeout, as a rule over every reader.
    workflow = yaml.safe_load(CI.read_text("utf-8"))
    durations = json.loads(DURATIONS.read_text("utf-8"))
    check_timeouts(lane, durations, per_test_timeout(workflow), job_seconds(workflow))
