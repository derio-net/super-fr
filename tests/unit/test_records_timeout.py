"""The bookkeeping lane's per-test timeout (spec 2026-11-29-run-state-ci-cost R22).

The inner sessions run in a subprocess, like the audit's own tests, so no case stacks a
second audit hook into this worker.
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

TESTS_DIR = Path(__file__).resolve().parent.parent
REPO = TESTS_DIR.parent

CONFTEST = """\
from pathlib import Path

import records_audit

records_audit.install(Path(__file__).resolve().parent)


def pytest_configure(config):
    records_audit.register(config)
"""

MARKERS_INI = """\
[pytest]
markers =
    reads_records: reads this checkout's records
"""


def _session(root: Path, test_source: str, *args: str) -> subprocess.CompletedProcess[str]:
    root.mkdir(parents=True, exist_ok=True)
    (root / "conftest.py").write_text(CONFTEST)
    (root / "pytest.ini").write_text(MARKERS_INI)
    (root / "test_inner.py").write_text(textwrap.dedent(test_source))
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(TESTS_DIR), env.get("PYTHONPATH")]))
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "-rA", *args],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def test_a_test_past_the_timeout_fails_naming_itself(tmp_path: Path) -> None:
    result = _session(
        tmp_path / "s",
        """
        import time

        def test_sleeps_too_long():
            time.sleep(5)
        """,
        "--timeout=2",
    )
    out = result.stdout + result.stderr
    assert result.returncode != 0, out
    assert "Timeout" in out
    assert "test_sleeps_too_long" in out


def test_a_reader_marked_with_a_longer_timeout_gets_it_under_timeout(tmp_path: Path) -> None:
    result = _session(
        tmp_path / "s",
        """
        import time

        import pytest

        @pytest.mark.reads_records(timeout=10)
        def test_slow_reader(request):
            marker = request.node.get_closest_marker("timeout")
            assert marker is not None and marker.args == (10,)
            time.sleep(5)
        """,
        "--timeout=2",
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_without_timeout_a_reader_gets_no_timeout_mark(tmp_path: Path) -> None:
    result = _session(
        tmp_path / "s",
        """
        import pytest

        @pytest.mark.reads_records(timeout=10)
        def test_slow_reader(request):
            assert request.node.get_closest_marker("timeout") is None
        """,
    )
    assert result.returncode == 0, result.stdout + result.stderr


# The two slow readers carry timeout=300, inside the job's 10 minutes (R22).
@pytest.mark.parametrize(
    "node",
    [
        "tests/unit/test_validate_artifacts.py::test_this_repos_own_artifacts_are_structurally_valid",
        "tests/unit/test_dispatch_lint_corpus.py::test_the_dispatch_gate_scores_zero_on_this_repos_own_plans",
    ],
)
def test_the_two_slow_readers_ask_for_three_hundred_seconds(node: str) -> None:
    probe = (
        "import sys, pytest\n"
        "class P:\n"
        "    def pytest_collection_finish(self, session):\n"
        "        for item in session.items:\n"
        "            m = item.get_closest_marker('reads_records')\n"
        "            print('MARK', item.nodeid, m.kwargs if m else None)\n"
        f"sys.exit(pytest.main(['--collect-only', '-q', '-o', 'addopts=--strict-markers',"
        f" '-p', 'no:cacheprovider', {node!r}], plugins=[P()]))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    out = result.stdout + result.stderr
    assert result.returncode == 0, out
    assert f"MARK {node} {{'timeout': 300}}" in out, out
