"""gh#1942: a test run that was killed never reads as a pass.

Three places have to say so: the command form fr documents for a long suite (its status and
a record outside the shared log), the pytest session itself, and the `tests` evidence gate.
Every killed run here is a synthetic one of a few seconds.
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fr.harness.long_commands import (
    DETACHED_FORM,
    LONG_COMMAND_RULES,
    NEUTRAL_LONG_COMMAND_RULE,
    STOP,
    SUITE_FORM,
)
from fr.run import telemetry
from fr.run.evidence import suite
from fr.run.evidence.suite import read_suite_log
from fr.run.verdict import RunRefusal

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
AGENT = REPO / "plugins" / "super-fr" / "agents" / "fr-phase-executor.md"


def _wait(ready, what: str, seconds: float = 60) -> None:  # type: ignore[no-untyped-def]
    end = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < end, f"never saw {what}"
        time.sleep(0.05)


def _form(cmd: str, form: str = SUITE_FORM) -> str:
    assert form.count("(cmd") == 1
    return form.replace("(cmd", f"({cmd}")


def _bash(script: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", "-c", script], cwd=cwd, capture_output=True, text=True)


# --- the documented command form ------------------------------------------------


@pytest.mark.parametrize(
    ("cmd", "status"),
    [("true", 0), ("exit_1() { return 1; }; exit_1", 1), ("sh -c 'kill $$'", 143)],
)
def test_the_form_ends_with_the_suites_own_status_and_records_it(
    tmp_path: Path, cmd: str, status: int
) -> None:
    (tmp_path / "log.exit").write_text("exit=0\n")

    assert _bash(_form(cmd), tmp_path).returncode == status
    assert (tmp_path / "log.exit").read_text() == f"exit={status}\n"
    assert (tmp_path / "log").read_text().endswith(f"exit={status}\n")


def test_stopping_a_detached_suite_ends_the_suite_and_records_it(tmp_path: Path) -> None:
    """`kill "$(cat log.pid)"` once named the wrapper alone: the suite ran on, unrecorded."""
    suite = "sh -c 'echo $$ > suite.pid; exec sleep 60'"
    _bash(_form(suite, DETACHED_FORM), tmp_path)
    pid = tmp_path / "suite.pid"
    _wait(lambda: pid.is_file() and pid.read_text().strip(), "the suite start")

    assert _bash(STOP, tmp_path).returncode == 0

    record = tmp_path / "log.exit"
    _wait(lambda: record.is_file() and record.read_text(), "the termination record")
    assert record.read_text() == "exit=143\n"
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)


def test_a_killed_wrapper_leaves_no_earlier_runs_record(tmp_path: Path) -> None:
    (tmp_path / "log.exit").write_text("exit=0\n")
    suite = "sh -c 'echo $PPID > wrapper.pid; exec sleep 60'"
    _bash(_form(suite, DETACHED_FORM), tmp_path)
    wrapper = tmp_path / "wrapper.pid"
    _wait(lambda: wrapper.is_file() and wrapper.read_text().strip(), "the wrapper")

    os.kill(int(wrapper.read_text()), signal.SIGKILL)
    _bash(STOP, tmp_path)

    time.sleep(0.2)
    assert not (tmp_path / "log.exit").exists()


def test_every_rule_and_the_executor_carry_the_form() -> None:
    agent = AGENT.read_text()
    assert SUITE_FORM in agent and DETACHED_FORM in agent and STOP in agent
    for name, rule in {**LONG_COMMAND_RULES, "neutral": NEUTRAL_LONG_COMMAND_RULE}.items():
        detached = name in ("opencode", "omp")
        assert (DETACHED_FORM if detached else SUITE_FORM) in rule, name
        assert (STOP in rule) is detached, name
    for text in (agent, *LONG_COMMAND_RULES.values(), NEUTRAL_LONG_COMMAND_RULE):
        assert 'echo "exit=$?"' not in text
        assert re.search(r"[Nn]ever\s+wrap\s+(it|a\s+suite)\s+in\s+`?timeout", text)


# --- the pytest session -----------------------------------------------------------


@pytest.mark.parametrize("workers", [0, 2])
def test_a_terminated_session_says_so_last(tmp_path: Path, workers: int) -> None:
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    (tmp_path / "test_slow.py").write_text(
        "import time, pytest\n"
        "@pytest.mark.parametrize('i', range(4))\n"
        "def test_slow(i):\n    time.sleep(60 if i else 0)\n"
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    env["PYTHONPATH"] = str(REPO)
    log = tmp_path / "log"
    with log.open("wb") as out:
        session = subprocess.Popen(
            [sys.executable, "-m", "pytest", "-q", "-p", "tests.killed_session"]
            + ["-p", "no:cacheprovider", "-n", str(workers)],
            cwd=tmp_path,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
        )
        try:
            _wait(lambda: re.search(rb"(?m)^\.", log.read_bytes()), "the first test end")
            session.terminate()
            assert session.wait(timeout=30) == -signal.SIGTERM
        finally:
            session.kill()
            session.wait()
    time.sleep(0.5)  # a worker that outlived the controller would write now

    last = log.read_text().rstrip().splitlines()[-1]
    assert last == "fr-suite: killed by SIGTERM after 1 of 4 tests — not a result"
    with pytest.raises(RunRefusal):
        read_suite_log("deliver", str(log), tmp_path)


def test_this_repos_own_sessions_carry_it(request: pytest.FixtureRequest) -> None:
    assert request.config.pluginmanager.has_plugin("tests.killed_session")


# --- the evidence gate ------------------------------------------------------------

DOTS = "." * 72
KILLED = "fr-suite: killed by SIGTERM after 78 of 100 tests — not a result"
HEADER = "=" * 12 + " test session starts " + "=" * 12
SUMMARY = "8500 passed, 105 skipped in 510.05s (0:08:30)\n"


@pytest.mark.parametrize(
    "text",
    [
        f"{DOTS} [100%]\n{SUMMARY}exit=1\n",
        f"{DOTS} [ 78%]\nexit=137\n",
        f"{DOTS} [ 78%]\nexit=124\nPluggyTeardownRaisedWarning\n",
        f"bringing up nodes...\n{DOTS} [ 39%]\n{DOTS} [ 78%]\n",
        "============ test session starts ============\ncollected 9 items\n",
        f"{DOTS} [ 78%]\n{KILLED}\nexit=0\n",
        f"{DOTS} [ 50%]\n[gw1] node down: Not properly terminated\n"
        f"replacing crashed worker gw1\n{DOTS} [100%]\n{SUMMARY}exit=0\n",
        f"{DOTS} [ 76%]\n......[gw0] node down: Not properly terminated\n"
        f"F{DOTS} [100%]\n{SUMMARY}exit=0\n",
        ".....",
        f".....\n{'!' * 30} KeyboardInterrupt {'!' * 30}\n5 passed in 2.97s\n",
        f"{HEADER}\ntest_a.py .... [100%]\n==== 4 passed in 0.10s ====\n{HEADER}\ntest_b.py ...",
        f"\x1b[1m{HEADER}\x1b[0m\ncollected 9 items\n",
        f"{DOTS} [100%]\n3 failed, 69 passed in 1.02s\n",
        "......exit=137\n",
        "......exit=124\n",
        "......done\n",
        f"{DOTS} [ 80%]\nexit=0\n",
        f"{HEADER}\ntest_a.py ...\n"
        f"{HEADER}\ntest_b.py . [100%]\n==== 1 passed in 0.1s ====\nexit=0\n",
        "....\n! _pytest.outcomes.Exit: the staging database is not there !\n1 passed in 0.13s\n",
        "[gw0] [ 50%] PASSED test_a.py::test_a\n",
        "......INTERNALERROR> Traceback (most recent call last):\n"
        "INTERNALERROR> OSError: No space left on device\n\n6 passed in 0.01s\n",
        '........Fatal Python error: Segmentation fault\n\n  File "test_a.py", line 4\n',
        "Fatal Python error: Aborted\n\nCurrent thread 0x01 (most recent call first):\n",
        ".......+++++++++++ Timeout +++++++++++\n~~~~ Stack of MainThread (1) ~~~~\n",
        ".......Traceback (most recent call last):\nsubprocess.TimeoutExpired: timed out\n",
        "u-y.exit=137\n",
        ".-y.\n",
    ],
    ids=[
        "failed",
        "sigkill",
        "timeout",
        "cut-off",
        "no-progress",
        "killed-line",
        "lost-worker",
        "lost-mid-line",
        "dots-only",
        "interrupted",
        "cut-off-after-a-finished-run",
        "coloured",
        "failed-summary",
        "status-on-the-dots-line",
        "timeout-on-the-dots-line",
        "text-on-the-dots-line",
        "piped-and-cut-off",
        "cut-off-before-a-finished-run",
        "long-banner",
        "verbose-xdist",
        "internal-error",
        "segfault-on-the-dots-line",
        "abort-before-any-test",
        "pytest-timeout",
        "timeout-wrapper-traceback",
        "subtests",
        "subtests-cut-off",
    ],
)
def test_a_log_of_a_run_that_did_not_finish_is_refused(tmp_path: Path, text: str) -> None:
    (tmp_path / "suite.log").write_text(text)

    with pytest.raises(RunRefusal):
        read_suite_log("deliver", "suite.log", tmp_path)


@pytest.mark.parametrize(
    "text",
    [
        f"bringing up nodes...\n{DOTS} [100%]\n{SUMMARY}",
        f"{DOTS} [100%]\n===== 72 passed in 1.02s =====\nexit=0\n",
        f"{DOTS} [100%]\nexit=0\n",
        "ok  \texample.org/pkg\t0.012s\nexit=0\n",
        "....\n------\nRan 4 tests in 0.001s\n\nOK\n",
        "bringing up nodes...\n\x1b[32m.\x1b[0m\x1b[32m.\x1b[0m [100%]\n"
        "\x1b[32m\x1b[1m2 passed\x1b[0m\x1b[32m in 0.51s\x1b[0m\n",
        f"{HEADER}\ntest_a.py . [100%]\n==== PASSES ====\n{HEADER}\ntest_inner.py F [100%]\n"
        f"==== 1 failed in 0.01s ====\n{HEADER}\n==== 1 passed in 0.02s ====\n"
        "==== 1 passed in 0.13s ====\n",
        "[ 50%] Building CXX object\n[100%] Built target tests\nexit=0\n",
        f"{HEADER}\n==== 1 passed in 0.1s ====\n{HEADER}\n==== 70 passed, 1 xfailed in 3.1s ====\n",
        "PASSED test_x - asserted 'replacing crashed worker gw1'\n72 passed in 1.02s\n",
        f"{HEADER}\n==== 1/2 tests collected (1 deselected) in 0.01s ====\n"
        f"{HEADER}\ntest_a.py . [100%]\n==== 1 passed in 0.01s ====\n",
        "..Traceback (most recent call last):\nValueError: expected\n..\n"
        "------\nRan 4 tests in 0.001s\n\nOK\n",
        f"{DOTS} [ 88%]\n.....-y.u. [100%]\n\nexit=0\n",
        "all tests are fine\n----------\nexit=0\n",
        "." * 200_000 + "\n200000 passed in 90.00s\n",  # hours, if a pattern turns quadratic
    ],
    ids=[
        "summary",
        "summary-and-exit",
        "qq-and-exit",
        "go",
        "unittest",
        "coloured",
        "quoted-sessions",
        "cmake",
        "two-runs",
        "quoted",
        "collected-first",
        "unittest-with-a-traceback",
        "subtests",
        "closing-rule",
        "one-long-line",
    ],
)
def test_a_finished_log_is_read(tmp_path: Path, text: str) -> None:
    (tmp_path / "suite.log").write_text(text)

    assert read_suite_log("deliver", "suite.log", tmp_path)[1] == text.encode()


# --- super-fr#1574 (R5): a finished log counts only when it shows a pass -------------
#
# pytest 9.0.3 and Python 3.14's unittest wrote the logs marked "captured" (host paths
# redacted); the others are what each runner prints, written out.

UNITTEST_FAIL = (
    "F\n" + "=" * 70 + "\nFAIL: test_a (test_bad.T.test_a)\n" + "-" * 70 + "\n"
    'Traceback (most recent call last):\n  File "test_bad.py", line 3, in test_a\n'
    "AssertionError: 1 != 2\n\n" + "-" * 70 + "\nRan 1 test in 0.000s\n\nFAILED (failures=1)\n"
)
FAILING_RUN = f"{DOTS}F [100%]\n==== 1 failed, 72 passed in 1.02s ====\n"
FAILING_RUN_WITH_SECTION = (
    f"{HEADER}\ntest_a.py F [100%]\n==== FAILURES ====\n____ test_a ____\n\n"
    "    def test_a(): assert 0\nE   assert 0\n\ntest_a.py:1: AssertionError\n"
)
PASSING_RUN = f"{HEADER}\ntest_a.py . [100%]\n==== 1 passed in 0.01s ====\n"
PASSING_RUN_RA = (
    f"{HEADER}\ntest_a.py . [100%]\n==== PASSES ====\n____ test_a ____\n"
    "---- Captured stdout call ----\nhello\n==== short test summary info ====\n"
    "PASSED test_a.py::test_a\n==== 1 passed in 0.01s ====\n"
)

NO_PASS = {
    "collect-only": (  # captured
        f"{HEADER}\ncollected 3 items\n\n<Dir p>\n  <Module test_a.py>\n"
        "    <Function test_one>\n\n==== 3 tests collected in 0.01s ====\n"
    ),
    "collect-only-q": (  # captured
        "test_a.py::test_one\ntest_a.py::test_skip\n\n3 tests collected in 0.00s\n"
    ),
    "no-tests-ran": f"{HEADER}\ncollected 0 items\n\n==== no tests ran in 0.01s ====\n",
    "only-skipped": "s [100%]\n1 skipped, 2 deselected in 0.00s\n",  # captured
    "only-deselected": "\n3 deselected in 0.00s\n",  # captured
    "only-xfailed": "x [100%]\n2 deselected, 1 xfailed in 0.01s\n",  # captured
    "unittest-ran-0": f"\n{'-' * 70}\nRan 0 tests in 0.000s\n\nOK\n",
    "unittest-all-skipped": (  # captured
        f"sssss\n{'-' * 70}\nRan 5 tests in 0.000s\n\nOK (skipped=5)\n"
    ),
    "unittest-no-tests-ran": f"\n{'-' * 70}\nRan 0 tests in 0.000s\n\nNO TESTS RAN\n",  # captured
    "unittest-failed": UNITTEST_FAIL,  # captured
    "unittest-failed-then-passed": (
        UNITTEST_FAIL + f"....\n{'-' * 70}\nRan 4 tests in 0.001s\n\nOK\n"
    ),
    "passed-then-collected": PASSING_RUN + "\n3 tests collected in 0.00s\n",
    "passed-then-no-tests-ran": PASSING_RUN + "\nno tests ran in 0.00s\n",
    "an-error": f"{DOTS}E [100%]\n69 passed, 1 error in 1.02s\n",
    "an-error-then-passed": f"{DOTS}E [100%]\n69 passed, 1 error in 1.02s\n" + PASSING_RUN,
    # cut off inside the report, then a run with no header: only the heading tells
    "errors-heading-then-passed": (
        f"{HEADER}\ntest_a.py E [100%]\n==== ERRORS ====\n. [100%]\n1 passed in 0.01s\n"
    ),
    "failures-heading-then-passed": (
        f"{HEADER}\ntest_a.py F [100%]\n==== FAILURES ====\n. [100%]\n1 passed in 0.01s\n"
    ),
    "ra-passed-then-q-failed": (PASSING_RUN_RA + f"F{DOTS} [100%]\n1 failed, 72 passed in 0.02s\n"),
    "failed-then-passed": FAILING_RUN + PASSING_RUN,
    "ra-passed-then-failed-then-passed": (
        PASSING_RUN_RA + FAILING_RUN_WITH_SECTION + "==== 1 failed in 0.01s ====\n" + PASSING_RUN
    ),
    "ra-no-tb-failed-then-passed": (  # captured: --tb=no prints no PASSES section
        f"{HEADER}\ntest_a.py F [100%]\n\n==== short test summary info ====\n"
        "FAILED test_a.py::test_a - assert 0\n==== 1 failed in 0.01s ====\n" + PASSING_RUN
    ),
    "failures-section-then-passed": (
        FAILING_RUN_WITH_SECTION + "==== 1 failed in 0.01s ====\n" + PASSING_RUN
    ),
}


@pytest.mark.parametrize("text", NO_PASS.values(), ids=NO_PASS)
@pytest.mark.parametrize("end", ["", "exit=0\n"], ids=["bare", "exit-0"])
def test_a_finished_log_that_shows_no_pass_is_refused(tmp_path: Path, text: str, end: str) -> None:
    (tmp_path / "suite.log").write_text(text + end)

    with pytest.raises(RunRefusal):
        read_suite_log("deliver", "suite.log", tmp_path)


def test_a_failed_run_is_refused_with_its_count(tmp_path: Path) -> None:
    """The report heading comes first, but the summary says how many failed."""
    log = FAILING_RUN_WITH_SECTION + "==== 1 failed, 72 passed in 1.02s ====\n"
    (tmp_path / "suite.log").write_text(log + PASSING_RUN)

    with pytest.raises(RunRefusal, match="1 failed, 72 passed"):
        read_suite_log("deliver", "suite.log", tmp_path)


@pytest.mark.parametrize(
    "text",
    [
        "ok  \texample.org/pkg\t0.012s\n",
        "the build is green\n",
        f"{'-' * 70}\nRan 5 tests in 0.1s\n\nPASSED (successes=5)\n",
    ],
    ids=["go", "plain-text", "twisted"],
)
def test_a_log_with_no_summary_and_no_exit_0_is_refused_naming_the_form(
    tmp_path: Path, text: str
) -> None:
    (tmp_path / "suite.log").write_text(text)

    with pytest.raises(RunRefusal) as refused:
        read_suite_log("deliver", "suite.log", tmp_path)

    shown = " ".join(" ".join(s.text for s in refused.value.lines).split())
    assert SUITE_FORM in shown


PASSES = {
    "unittest-ok": f"....\n{'-' * 70}\nRan 4 tests in 0.001s\n\nOK\n",
    "unittest-ok-skipped": (  # captured
        f"....s\n{'-' * 70}\nRan 5 tests in 0.000s\n\nOK (skipped=1)\n"
    ),
    "django": (
        "Creating test database for alias 'default'...\n....\n"
        f"{'-' * 70}\nRan 4 tests in 0.020s\n\nOK\nDestroying test database for alias "
        "'default'...\n"
    ),
    "trial": f"{'-' * 70}\nRan 5 tests in 0.1s\n\nPASSED (successes=5)\nexit=0\n",
    "go": "ok  \texample.org/pkg\t0.012s\nexit=0\n",
    "cargo": "running 3 tests\n...\ntest result: ok. 3 passed; 0 failed; 0 ignored\nexit=0\n",
    "jest": "PASS  src/a.test.js\nTests:       3 passed, 3 total\nexit=0\n",
    "collected-then-passed": "\n3 tests collected in 0.00s\n" + PASSING_RUN,
    "quoted-failing-log": (
        f"{HEADER}\ntest_a.py . [100%]\n==== PASSES ====\n____ test_a ____\n"
        "---- Captured stdout call ----\n"
        + FAILING_RUN_WITH_SECTION
        + "==== 1 failed in 0.01s ====\n==== 1 passed in 0.13s ====\n"
    ),
    "two-quoted-failing-logs": (
        f"{HEADER}\ntest_a.py .. [100%]\n==== PASSES ====\n"
        + 2 * ("____ test_x ____\n" + FAILING_RUN_WITH_SECTION + "==== 1 failed in 0.01s ====\n")
        + "==== short test summary info ====\nPASSED test_a.py::test_a\n==== 2 passed in 0.13s ===="
        "\nexit=0\n"
    ),
    "one-test-quotes-two-failing-logs": (
        f"{HEADER}\ntest_a.py . [100%]\n==== PASSES ====\n____ test_a ____\n"
        "---- Captured stdout call ----\n"
        + 2
        * (
            f"{HEADER}\ntest_i.py F [100%]\n==== FAILURES ====\nE   assert 0\n"
            "==== 1 failed in 0.01s ====\n"
        )
        + "==== 1 passed in 0.13s ====\nexit=0\n"
    ),
    "quoted-q-run-then-quoted-failing-log": (
        f"{HEADER}\ntest_a.py .. [100%]\n==== PASSES ====\n____ test_q ____\n"
        "---- Captured stdout call ----\nF [100%]\n1 failed in 0.01s\n____ test_h ____\n"
        "---- Captured stdout call ----\n"
        + FAILING_RUN_WITH_SECTION
        + "==== 1 failed in 0.01s ====\n==== 2 passed in 0.13s ====\nexit=0\n"
    ),
    "a-linters-zero-errors": "0 errors, 0 warnings in 1.2s\n" + PASSING_RUN,
    "two-ra-runs": PASSING_RUN_RA + PASSING_RUN_RA,
}


@pytest.mark.parametrize("text", PASSES.values(), ids=PASSES)
def test_a_finished_log_that_shows_a_pass_is_read(tmp_path: Path, text: str) -> None:
    (tmp_path / "suite.log").write_text(text)

    assert read_suite_log("deliver", "suite.log", tmp_path)[1] == text.encode()


@pytest.mark.parametrize("windows", [[], None], ids=["readable", "unreadable"])
def test_a_failed_return_may_name_the_log_of_a_failed_suite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, windows: list[object] | None
) -> None:
    """The suite's own status ends its command, so no session reader counts it as a write."""
    (tmp_path / "suite.log").write_text(f"{DOTS} [ 78%]\nexit=137\n")
    monkeypatch.setattr(telemetry, "orchestrator_wrote_since", lambda *_: windows)
    monkeypatch.setattr(suite, "phase_log_windows", lambda *_: windows or [])
    monkeypatch.setattr(suite, "refuse_stale_suite_log", lambda *_: None)
    opened = "2026-01-01T00:00:00+00:00"

    whole = suite.verify_tests_log("deliver", "suite.log", tmp_path, opened=opened, finished=False)
    phase = suite.verify_phase_tests_log(
        "p1", "suite.log", tmp_path, opened=opened, holder="a1", record_tree=False
    )

    assert whole.witness and phase.witness
    assert whole.warnings and phase.warnings
    for done in (
        suite.verify_tests_log("deliver", "suite.log", tmp_path, opened=opened),
        suite.verify_phase_tests_log("p1", "suite.log", tmp_path, opened=opened, holder="a1"),
    ):
        assert done.witness is None
