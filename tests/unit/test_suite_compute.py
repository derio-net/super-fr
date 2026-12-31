"""This repo's own parallel pytest reserves its CPUs (spec 2026-12-batch-compute-admission R14).

Each case runs a real `pytest` over a small tree whose conftest loads the hooks of
`tests/conftest.py`, with the scratch ledger and `compute.yaml` of the test and without `CI`.
Each test of the tree writes down what it sees while the suite runs."""

from __future__ import annotations

import json
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fr.capacity.host_compute import host_compute
from fr.capacity.ledger import ledger_dir
from fr.ci_env import CI_ENV_VARS

from tests.conftest import REPO_ROOT, subprocess_timeout
from tests.unit.compute_helpers import held

pytestmark = pytest.mark.own_artifacts

PYTEST = [sys.executable, "-m", "pytest"]
HOSTS_RUN = [sys.executable, "-m", "fr", "hosts", "run"]
TESTS = 6

CONFTEST = """
from tests.conftest import (
    pytest_addoption, pytest_cmdline_main, pytest_configure, pytest_configure_node,
    pytest_report_header, pytest_runtest_setup, pytest_xdist_auto_num_workers,
)
"""

PROBE = """
import json, os, pytest, shutil
from pathlib import Path

SEEN = Path(os.environ["SEEN"])

@pytest.mark.parametrize("n", range(6))
def test_probe(n, request):
    ledger = Path(os.environ["FR_HOST_CACHE_DIR"], "compute.json")
    names = ("PYTEST_XDIST_WORKER", "FR_COMPUTE_HOLD", "FR_COMPUTE_CPUS")
    (SEEN / f"{n}.json").write_text(json.dumps({
        **{name: os.environ.get(name) for name in names},
        "holds": json.loads(ledger.read_text())["holds"] if ledger.exists() else None,
        "deadline": getattr(request.config, "_fr_scope_deadline_at", None),
    }))
"""

STARTS_ONE = """
import os, subprocess, sys

def test_starts_a_pytest():
    if os.environ.get("INNER"):
        return
    env = {**os.environ, "INNER": "1"}
    argv = [sys.executable, "-m", "pytest", "-n", "4", "-p", "no:cacheprovider", __file__]
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "1 worker [1 item]" in done.stdout, done.stdout
"""


@pytest.fixture
def tree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "tree"
    root.mkdir()
    (root / "pytest.ini").write_text("[pytest]\n")
    (root / "conftest.py").write_text(CONFTEST)
    (root / "test_probe.py").write_text(PROBE)
    seen = tmp_path / "seen"
    seen.mkdir()
    monkeypatch.setenv("SEEN", str(seen))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PYTHONPATH", str(REPO_ROOT))
    for name in (
        *CI_ENV_VARS,
        "FR_HARNESS",
        "OMP_BASH_SESSION",
        "FR_PYTEST_WORKERS",
        "PYTEST_ADDOPTS",
        "PYTEST_XDIST_WORKER",
    ):
        monkeypatch.delenv(name, raising=False)
    _budget(tmp_path, 2)
    return root


def _budget(tmp_path: Path, cpus: int) -> None:
    path = tmp_path / "config" / "fr" / "compute.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"schema_version: 1\nbudget: {cpus}\nper_command: {cpus}\n")


def _run(tree: Path, *args: str, before: list[str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [*(before or []), *PYTEST, "-p", "no:cacheprovider", *args],
        cwd=tree,
        capture_output=True,
        text=True,
        timeout=subprocess_timeout(120),
    )


def _until_it_waits(proc: subprocess.Popen, err: Path) -> None:
    limit = time.monotonic() + subprocess_timeout(120)
    while "waiting: " not in err.read_text():
        assert proc.poll() is None and time.monotonic() < limit, err.read_text()
        time.sleep(0.05)


def _seen(tree: Path) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((tree.parent / "seen").glob("*.json"))]


@pytest.mark.parametrize(
    ("args", "workers", "asked", "granted"),
    [
        (["-n", "4"], None, 4, 2),
        (["-n", "auto"], "3", 3, 2),
        (["-n", "auto", "--maxprocesses", "1"], "3", 1, 1),
        (["-n", "1"], None, 1, 1),
    ],
)
def test_a_parallel_run_starts_as_many_workers_as_it_was_granted_and_leaves_nothing(
    tree: Path,
    monkeypatch: pytest.MonkeyPatch,
    args: list[str],
    workers: str | None,
    asked: int,
    granted: int,
) -> None:
    if workers is not None:
        monkeypatch.setenv("FR_PYTEST_WORKERS", workers)

    done = _run(tree, *args)

    assert done.returncode == 0, done.stdout + done.stderr
    assert f"{TESTS} passed" in done.stdout
    seen = _seen(tree)
    assert {s["PYTEST_XDIST_WORKER"] for s in seen} == {f"gw{n}" for n in range(granted)}
    holds = {json.dumps(s["holds"]) for s in seen}
    (hold,) = json.loads(holds.pop())
    assert not holds
    assert (hold["asked"], hold["granted"], hold["jobs"]) == (asked, granted, granted)
    # a worker carries the claim, so a killed controller's workers keep the CPUs
    assert {(s["FR_COMPUTE_HOLD"], s["FR_COMPUTE_CPUS"]) for s in seen} == {
        (hold["id"], str(granted))
    }
    assert f"-n {args[1]}: asked for {asked} workers, granted {granted}" in done.stdout
    assert f"asked {asked}" in done.stderr and f"granted {granted} of 2 CPUs" in done.stderr
    # freed by the run itself, not by the next caller
    assert json.loads((ledger_dir() / "compute.json").read_text())["holds"] == []
    assert list((ledger_dir() / "compute").iterdir()) == []


@pytest.mark.parametrize("between", [[], ["env"], ["uv", "run", "--no-project"]])
def test_a_run_under_fr_hosts_run_gets_the_whole_grant_and_is_counted_once(
    tree: Path, tmp_path: Path, between: list[str]
) -> None:
    if between[:1] == ["uv"] and shutil.which("uv") is None:
        pytest.skip("no uv on the PATH")
    _budget(tmp_path, 3)

    done = _run(tree, "-n", "4", before=[*HOSTS_RUN, "--", *between])

    assert done.returncode == 0, done.stdout + done.stderr
    seen = _seen(tree)
    assert {s["PYTEST_XDIST_WORKER"] for s in seen} == {"gw0", "gw1", "gw2"}
    for s in seen:
        outer, own = s["holds"]
        assert (outer["parent"], outer["granted"]) == (None, 3)  # the host's total: 3
        assert (own["parent"], own["granted"], own["own"]) == (outer["id"], 3, True)
    assert host_compute().settle().holds == ()


@pytest.mark.parametrize("before", [[], [*HOSTS_RUN, "--"]], ids=["bare", "fr-hosts-run"])
def test_a_pytest_that_a_test_starts_gets_one_worker(
    tree: Path, tmp_path: Path, before: list[str]
) -> None:
    _budget(tmp_path, 3)
    (tree / "test_probe.py").unlink()
    (tree / "test_starts.py").write_text(STARTS_ONE)

    done = _run(tree, "-n", "3", before=before)

    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.parametrize(
    ("args", "ci"),
    [
        (["-n", "2"], "true"),
        ([], None),
        (["-n", "0"], None),
        (["-n", "2", "--collect-only"], None),
        (["-n", "auto", "--pdb"], None),
    ],
)
def test_a_run_in_ci_without_workers_or_that_only_collects_reserves_nothing(
    tree: Path, monkeypatch: pytest.MonkeyPatch, args: list[str], ci: str | None
) -> None:
    if ci is not None:
        monkeypatch.setenv("CI", ci)

    done = _run(tree, *args)

    assert done.returncode == 0, done.stdout + done.stderr
    workers = {s["PYTEST_XDIST_WORKER"] for s in _seen(tree)}
    assert workers == (set() if "--collect-only" in args else {"gw0", "gw1"} if ci else {None})
    assert not (ledger_dir() / "compute.json").exists()


def test_the_ci_flag_of_an_omp_shell_is_no_ci_a_providers_marker_is(
    tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """omp sets `CI=true` for every command an agent runs on the operator's own host."""
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("OMP_BASH_SESSION", "1")
    done = _run(tree, "-n", "3")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "2 workers [" in done.stdout and "granted 2 of 2 CPUs" in done.stderr

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    done = _run(tree, "-n", "3")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "3 workers [" in done.stdout and "granted" not in done.stderr


def test_a_run_that_gets_no_cpus_stops_with_the_reason_and_runs_nothing(
    tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cap, grant = held(2)
    monkeypatch.setenv("FR_COMPUTE_WAIT", "0")

    waited = _run(tree, "-n", "2")

    assert waited.returncode == 75, waited.stdout + waited.stderr
    assert "waited 0 s" in waited.stderr  # the reason depends on the host's memory
    cap.end(grant)
    (ledger_dir() / "compute.json").write_text("no ledger")
    broken = _run(tree, "-n", "2")
    assert broken.returncode == pytest.ExitCode.USAGE_ERROR, broken.stdout + broken.stderr
    assert "compute.json" in broken.stderr
    assert _seen(tree) == []


def test_the_wait_does_not_count_against_the_fast_tiers_deadline(
    tree: Path, tmp_path: Path
) -> None:
    cap, grant = held(2)
    err = tmp_path / "stderr"
    with err.open("w") as sink:
        proc = subprocess.Popen(
            [*PYTEST, "-n", "2", "--fr-scope=HEAD", "--fr-scope-deadline", "600"],
            cwd=tree,
            stdout=subprocess.DEVNULL,
            stderr=sink,
        )
        _until_it_waits(proc, err)
        freed_at = time.time()
        cap.end(grant)
        assert proc.wait(timeout=subprocess_timeout(120)) == 0, err.read_text()
    assert len(_seen(tree)) == TESTS
    assert all(s["deadline"] >= freed_at + 600 for s in _seen(tree))


@pytest.mark.parametrize(
    ("option", "shown"),
    [
        ("--help", "--numprocesses"),
        ("--version", "pytest 9"),
        ("--markers", "@pytest.mark.skip"),
        ("--fixtures", "tmp_path"),
        ("--fixtures-per-test", "fixtures used by test_probe"),
        ("--cache-show", "cachedir"),
        ("--setup-plan", "test_probe"),
    ],
)
def test_a_run_that_only_prints_starts_no_worker_and_reserves_nothing(
    tree: Path, option: str, shown: str
) -> None:
    """Review p2-r3."""
    argv = [*PYTEST, "-n", "2", "-v", option]
    done = subprocess.run(
        argv, cwd=tree, capture_output=True, text=True, timeout=subprocess_timeout(120)
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert shown in done.stdout
    assert "2 workers" not in done.stdout and "2/2" not in done.stdout and "[gw" not in done.stdout
    assert _seen(tree) == [] and not (ledger_dir() / "compute.json").exists()


def test_behind_fr_hosts_run_its_cpus_option_sets_what_auto_gets(
    tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p2-r4: the wrapper puts a number for `auto`, so FR_PYTEST_WORKERS is not asked."""
    monkeypatch.setenv("FR_PYTEST_WORKERS", "2")
    done = _run(tree, "-n", "auto", before=[*HOSTS_RUN, "--cpus", "1", "--"])
    assert done.returncode == 0, done.stdout + done.stderr
    assert {s["PYTEST_XDIST_WORKER"] for s in _seen(tree)} == {"gw0"}
    assert "behind `fr hosts run`, its --cpus does" in done.stdout


def test_ctrl_c_during_the_wait_says_that_nothing_ran(tree: Path, tmp_path: Path) -> None:
    """Review p2-r7."""
    cap, grant = held(2)
    err = tmp_path / "stderr"
    with err.open("w") as sink:
        proc = subprocess.Popen(
            [*PYTEST, "-n", "2"],
            cwd=tree,
            stdout=subprocess.DEVNULL,
            stderr=sink,
            # a suite started in the background ignores SIGINT, and a child would inherit that
            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
        )
        _until_it_waits(proc, err)
        proc.send_signal(signal.SIGINT)
        assert proc.wait(timeout=subprocess_timeout(120)) == pytest.ExitCode.INTERRUPTED
    said = err.read_text()
    assert "interrupted" in said and "nothing ran" in said and "Traceback" not in said, said
    assert _seen(tree) == [] and cap.settle().queue == ()
    cap.end(grant)
