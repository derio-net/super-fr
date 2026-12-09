"""The `reads_records` runtime audit (spec 2026-11-29-run-state-ci-cost R19, R20).

Every case runs its inner pytest session in a SUBPROCESS: `sys.addaudithook` cannot be
undone, so an in-process inner session would stack a second hook into this worker.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

from fr.artifacts.paths import ARTIFACT_ROOT

TESTS_DIR = Path(__file__).resolve().parent.parent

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


def _checkout(root: Path) -> Path:
    (root / ARTIFACT_ROOT).mkdir(parents=True)
    (root / ARTIFACT_ROOT / "x.md").write_text("record\n")
    (root / "docs" / "acceptance" / "features").mkdir(parents=True)
    (root / "docs" / "acceptance" / "features" / "a.yaml").write_text("rows: []\n")
    return root


def _inner(source: str) -> str:
    """A child session's source, its artifact-root placeholders filled."""
    return (
        textwrap.dedent(source)
        .replace("@ROOT@", ARTIFACT_ROOT)
        .replace("@BELOW_DOCS@", ARTIFACT_ROOT.removeprefix("docs/"))
    )


def _session(root: Path, test_source: str, *args: str) -> subprocess.CompletedProcess[str]:
    (root / "conftest.py").write_text(CONFTEST)
    (root / "pytest.ini").write_text(MARKERS_INI)
    (root / "test_inner.py").write_text(_inner(test_source))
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


def test_an_unmarked_test_that_opens_a_record_fails_naming_it(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "checkout")
    result = _session(
        root,
        """
        from pathlib import Path

        def test_reads():
            (Path(__file__).parent / "@ROOT@" / "x.md").read_text()
        """,
    )
    out = result.stdout + result.stderr
    assert result.returncode != 0, out
    assert f"{ARTIFACT_ROOT}/x.md" in out
    assert "reads_records" in out
    assert "test_reads" in out
    assert "1 passed, 1 error" in out


def test_a_marked_reader_passes(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "checkout")
    result = _session(
        root,
        """
        from pathlib import Path

        import pytest

        @pytest.mark.reads_records
        def test_reads():
            (Path(__file__).parent / "@ROOT@" / "x.md").read_text()
        """,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_listing_the_acceptance_features_counts(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "checkout")
    result = _session(
        root,
        """
        import os
        from pathlib import Path

        def test_lists():
            os.listdir(Path(__file__).parent / "docs" / "acceptance" / "features")

        def test_scans():
            list(os.scandir(Path(__file__).parent / "docs" / "acceptance" / "features"))
        """,
    )
    out = result.stdout + result.stderr
    assert result.returncode != 0, out
    assert "2 passed, 2 errors" in out
    assert "docs/acceptance/features" in out


def test_a_read_through_a_symlinked_root_counts(tmp_path: Path) -> None:
    real = _checkout(tmp_path / "real")
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)
    result = _session(
        real,
        f"""
        from pathlib import Path

        def test_reads_through_the_alias():
            Path({str(alias)!r}, "@ROOT@", "x.md").read_text()
        """,
    )
    out = result.stdout + result.stderr
    assert result.returncode != 0, out
    assert "1 passed, 1 error" in out


def test_a_module_level_read_fails_every_item_of_that_module(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "checkout")
    result = _session(
        root,
        """
        from pathlib import Path

        RECORD = (Path(__file__).parent / "@ROOT@" / "x.md").read_text()

        def test_one():
            assert RECORD

        def test_two():
            assert RECORD
        """,
    )
    out = result.stdout + result.stderr
    assert result.returncode != 0, out
    assert "passed" not in out.splitlines()[-1], out
    assert "error" in out.splitlines()[-1], out
    assert "test_one" in out and "test_two" in out
    assert "reads_records" in out


def test_a_marked_module_level_read_passes(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "checkout")
    result = _session(
        root,
        """
        from pathlib import Path

        import pytest

        pytestmark = pytest.mark.reads_records

        RECORD = (Path(__file__).parent / "@ROOT@" / "x.md").read_text()

        def test_one():
            assert RECORD
        """,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_same_named_path_in_another_repo_passes(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "checkout")
    other = _checkout(tmp_path / "other")
    result = _session(
        root,
        f"""
        from pathlib import Path

        def test_reads_elsewhere():
            Path({str(other)!r}, "@ROOT@", "x.md").read_text()
        """,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_read_by_a_subprocess_is_not_seen(tmp_path: Path) -> None:
    """The documented limit (R20): a subprocess's reads are invisible to the hook."""
    root = _checkout(tmp_path / "checkout")
    result = _session(
        root,
        """
        import subprocess
        import sys
        from pathlib import Path

        def test_reads_in_a_child():
            record = Path(__file__).parent / "@ROOT@" / "x.md"
            subprocess.run([sys.executable, "-c", f"open({str(record)!r}).read()"], check=True)
        """,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_install_adds_one_hook_and_re_points_the_root(tmp_path: Path) -> None:
    """A second install with another root re-points it; the first root is no longer charged."""
    first = _checkout(tmp_path / "first")
    second = _checkout(tmp_path / "second")
    (first / "conftest.py").write_text(
        CONFTEST + f"\nrecords_audit.install(Path({str(second)!r}))\n"
        "assert records_audit.hooks_installed() == 1\n"
    )
    (first / "pytest.ini").write_text(MARKERS_INI)
    (first / "test_inner.py").write_text(
        _inner(
            f"""
            from pathlib import Path

            def test_reads_first():
                (Path(__file__).parent / "@ROOT@" / "x.md").read_text()

            def test_reads_second():
                Path({str(second)!r}, "@ROOT@", "x.md").read_text()
            """
        )
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(TESTS_DIR), env.get("PYTHONPATH")]))
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "-rA"],
        cwd=first,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    out = result.stdout + result.stderr
    assert "2 passed, 1 error" in out, out
    assert "ERROR test_inner.py::test_reads_second" in out, out


# Review p1-r3: a relative path after a chdir, a class-level mark over a module-level read,
# and an xdist session (the lane runs `-n 4`).


def test_a_relative_read_after_a_chdir_is_resolved_against_the_new_cwd(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "checkout")
    result = _session(
        root,
        """
        import os
        from pathlib import Path

        def test_reads_relative(monkeypatch):
            monkeypatch.chdir(Path(__file__).parent / "docs")
            Path("@BELOW_DOCS@/x.md").read_text()
        """,
    )
    out = result.stdout + result.stderr
    assert result.returncode != 0, out
    assert f"{ARTIFACT_ROOT}/x.md" in out
    assert "test_reads_relative" in out


def test_a_class_mark_covers_a_module_level_read(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "checkout")
    result = _session(
        root,
        """
        from pathlib import Path

        import pytest

        RECORD = (Path(__file__).parent / "@ROOT@" / "x.md").read_text()

        @pytest.mark.reads_records
        class TestMarked:
            def test_one(self):
                assert RECORD

        def test_unmarked():
            assert RECORD
        """,
    )
    out = result.stdout + result.stderr
    assert result.returncode != 0, out
    assert "test_unmarked" in out
    assert "TestMarked" not in out.split("short test summary")[-1].replace("PASSED", "")


def test_the_audit_holds_under_xdist_workers(tmp_path: Path) -> None:
    root = _checkout(tmp_path / "checkout")
    result = _session(
        root,
        """
        from pathlib import Path

        import pytest

        @pytest.mark.reads_records
        def test_marked():
            (Path(__file__).parent / "@ROOT@" / "x.md").read_text()

        def test_unmarked():
            (Path(__file__).parent / "docs" / "acceptance" / "features" / "a.yaml").read_text()

        def test_reads_nothing():
            pass
        """,
        "-n",
        "2",
    )
    out = result.stdout + result.stderr
    assert result.returncode != 0, out
    assert "docs/acceptance/features/a.yaml" in out
    assert "test_unmarked" in out
    assert "3 passed, 1 error" in out


# Lens review: a teardown that raised, threads, stat calls, the fast path and the lane list.


def test_a_teardown_that_raised_still_reports_the_missing_marker(tmp_path: Path) -> None:
    # Lens l-errors-r1.
    root = _checkout(tmp_path / "checkout")
    result = _session(
        root,
        """
        from pathlib import Path

        import pytest

        @pytest.fixture
        def breaks():
            yield
            raise RuntimeError("the fixture's own teardown error")

        def test_reads(breaks):
            (Path(__file__).parent / "@ROOT@" / "x.md").read_text()
        """,
    )
    out = result.stdout + result.stderr
    assert result.returncode != 0, out
    assert "the fixture's own teardown error" in out
    assert f"{ARTIFACT_ROOT}/x.md" in out
    assert "reads_records" in out


def test_a_read_from_a_tests_own_worker_thread_is_charged(tmp_path: Path) -> None:
    # Lens l-errors-r2: the target stays process-wide, so a test's thread is charged to it.
    root = _checkout(tmp_path / "checkout")
    result = _session(
        root,
        """
        import threading
        from pathlib import Path

        def test_reads_in_a_thread():
            record = Path(__file__).parent / "@ROOT@" / "x.md"
            worker = threading.Thread(target=record.read_text)
            worker.start()
            worker.join()
        """,
    )
    out = result.stdout + result.stderr
    assert result.returncode != 0, out
    assert f"{ARTIFACT_ROOT}/x.md" in out
    assert "test_reads_in_a_thread" in out
    assert "1 passed, 1 error" in out


def test_a_thread_inside_the_hook_does_not_blind_another(tmp_path: Path) -> None:
    # Lens l-errors-r2: `busy` is per thread. This thread is held inside the hook while a
    # worker reads a record; the worker's read is still charged.
    root = _checkout(tmp_path / "checkout")
    script = _inner(
        f"""
        import threading
        from pathlib import Path

        import records_audit

        root = Path({str(root)!r})
        records_audit.install(root)
        target = object()
        records_audit._State.target = target
        records_audit._local.busy = True  # this thread is inside the hook
        worker = threading.Thread(target=(root / "@ROOT@" / "x.md").read_text)
        worker.start()
        worker.join()
        assert target in records_audit._State.hits, records_audit._State.hits
        print("charged")
        """
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(TESTS_DIR), env.get("PYTHONPATH")]))
    result = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0 and "charged" in result.stdout, result.stdout + result.stderr


def test_a_stat_of_a_record_is_not_seen(tmp_path: Path) -> None:
    """The documented limit (R20, lens l-tests-r1): `os.stat` raises no audit event, so a
    test that only checks a record exists is marked by hand."""
    root = _checkout(tmp_path / "checkout")
    result = _session(
        root,
        """
        from pathlib import Path

        def test_stats_only():
            base = Path(__file__).parent / "docs"
            assert (base / "@BELOW_DOCS@" / "x.md").exists()
            assert (base / "@BELOW_DOCS@" / "x.md").is_file()
            assert (base / "acceptance" / "features").is_dir()
        """,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_a_record_reached_by_a_path_naming_neither_tree_is_not_seen(tmp_path: Path) -> None:
    """The documented limit (R20, lens l-tests-r5): the hook's fast path skips a path whose
    text names neither `superpowers` nor `acceptance`, such as a symlink of another name."""
    root = _checkout(tmp_path / "checkout")
    (root / "notes").symlink_to(root / ARTIFACT_ROOT, target_is_directory=True)
    result = _session(
        root,
        """
        from pathlib import Path

        def test_reads_through_a_neutral_link():
            (Path(__file__).parent / "notes" / "x.md").read_text()
        """,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_the_records_list_names_each_reader_and_its_timeout(tmp_path: Path) -> None:
    # Lens l-tests-r4: the budget guard's list of the lane comes from the marker itself.
    root = _checkout(tmp_path / "checkout")
    listed = tmp_path / "list.json"
    (root / "conftest.py").write_text(CONFTEST)
    (root / "pytest.ini").write_text(MARKERS_INI)
    (root / "test_inner.py").write_text(
        _inner(
            """
            import pytest

            @pytest.mark.reads_records(timeout=300)
            def test_slow():
                pass

            @pytest.mark.reads_records
            def test_fast():
                pass

            def test_other():
                pass
            """
        )
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(TESTS_DIR), env.get("PYTHONPATH")]))
    env["FR_RECORDS_LIST"] = str(listed)
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--collect-only"],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(listed.read_text()) == {
        "test_inner.py::test_fast": None,
        "test_inner.py::test_slow": 300,
    }
