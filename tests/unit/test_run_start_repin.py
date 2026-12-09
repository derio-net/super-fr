"""`fr run start` repins the consumer pipeline first (spec 2026-12-02-consumer-ci-pin R6, R7).

The repin is its own commit, before the run's; a tag that cannot be read refuses before
any workspace exists; `FR_SKIP_MIGRATION=1` skips it. `tests/conftest.py` stubs
`fr.acceptance.pin.default_ls_remote` (every tag answers one commit) and sets
`FR_SKIP_MIGRATION=1`, which the tests that need the repin remove.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import fr
import pytest
from fr.acceptance.ci import SCAFFOLD_PATHS
from fr.acceptance.pin import FrPin, FrPinError
from fr.artifacts.paths import ARTIFACT_ROOT

from tests.unit.test_consumer_pipeline_repin import SHA, _github_v2, _pinned
from tests.unit.test_run_cli import _CLI_ONLY_SHAPE, _invoke, _repo, _write_shape

pytestmark = pytest.mark.own_artifacts

REL = SCAFFOLD_PATHS["github-actions"]


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout


def _workspace(tmp_path: Path, tag: str | None) -> tuple[Path, Path]:
    repo = _repo(tmp_path, branch="feat/x")
    if tag is not None:
        _github_v2(repo, tag)
        _git(repo, "add", REL)
        _git(repo, "commit", "-qm", "pipeline")
    shipped = tmp_path / "shipped"
    _write_shape(shipped, "cli-only", _CLI_ONLY_SHAPE)
    return repo, shipped


def _start(repo: Path, shipped: Path):
    return _invoke(repo, shipped, ["run", "start", "cli-only", "--branch", "feat/x"])


def _subjects(repo: Path) -> list[str]:
    return _git(repo, "log", "--format=%s").splitlines()


def test_start_commits_the_repin_before_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0")
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    repo, shipped = _workspace(tmp_path, "v9.0.0")

    result = _start(repo, shipped)

    assert result.exit_code == 0, result.output
    subjects = _subjects(repo)
    repin = next(i for i, s in enumerate(subjects) if s.startswith("chore(fr): repin"))
    run = next(i for i, s in enumerate(subjects) if s.startswith("chore(fr): run "))
    assert subjects[repin].startswith("chore(fr): repin consumer pipeline to v9.1.0")
    assert repin > run, "the repin commit must come before the run's (log is newest first)"
    assert FrPin(SHA, "v9.1.0").install_line() in (repo / REL).read_text()
    assert _pinned("v9.0.0") not in (repo / REL).read_text()


@pytest.mark.parametrize("tag", ["v9.1.0", None])
def test_start_with_nothing_older_makes_no_repin_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tag: str | None
) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0")
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    repo, shipped = _workspace(tmp_path, tag)

    result = _start(repo, shipped)

    assert result.exit_code == 0, result.output
    assert not any(s.startswith("chore(fr): repin") for s in _subjects(repo))


def test_a_failed_tag_read_refuses_before_any_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.acceptance import pin
    from fr.commands import run_cmd

    monkeypatch.setattr(fr, "__version__", "9.1.0")
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    repo, shipped = _workspace(tmp_path, "v9.0.0")
    head = _git(repo, "rev-parse", "HEAD")
    before = (repo / REL).read_bytes()

    def boom(tag: str) -> str:
        raise FrPinError("no network")

    ensured: list[str] = []

    def ensure(*args, **kwargs):  # type: ignore[no-untyped-def]
        ensured.append("called")
        raise AssertionError("isolation ensured after a failed tag read")

    monkeypatch.setattr(pin, "default_ls_remote", boom)
    monkeypatch.setattr(run_cmd, "ensure_run_workspace", ensure)

    result = _start(repo, shipped)

    assert result.exit_code == 2, result.output
    assert "v9.1.0" in result.output
    assert "FR_SKIP_MIGRATION=1" in result.output
    assert ensured == []
    assert _git(repo, "rev-parse", "HEAD") == head
    assert (repo / REL).read_bytes() == before
    assert not (repo / ARTIFACT_ROOT / "runs").exists()


def test_skip_migration_skips_the_repin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.acceptance import pin

    monkeypatch.setattr(fr, "__version__", "9.1.0")
    monkeypatch.setenv("FR_SKIP_MIGRATION", "1")
    repo, shipped = _workspace(tmp_path, "v9.0.0")

    def boom(tag: str) -> str:
        raise AssertionError("the tag was read under FR_SKIP_MIGRATION=1")

    monkeypatch.setattr(pin, "default_ls_remote", boom)

    result = _start(repo, shipped)

    assert result.exit_code == 0, result.output
    assert not any(s.startswith("chore(fr): repin") for s in _subjects(repo))
    assert _pinned("v9.0.0") in (repo / REL).read_text()


def test_preflight_reads_the_branch_tree_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r1: an older pin only on the run's existing branch is resolved before any
    workspace exists, so a failed tag read leaves nothing behind."""
    from fr.acceptance import pin
    from fr.run import repin as run_repin

    monkeypatch.setattr(fr, "__version__", "9.1.0")
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    repo, _ = _workspace(tmp_path, "v9.1.0")  # the checkout pins this fr
    _git(repo, "checkout", "-q", "-b", "fix/old")
    _github_v2(repo, "v9.0.0")
    _git(repo, "commit", "-qam", "older pin on the branch")
    _git(repo, "checkout", "-q", "feat/x")

    def boom(tag: str) -> str:
        raise FrPinError("no network")

    monkeypatch.setattr(pin, "default_ls_remote", boom)
    with pytest.raises(FrPinError):
        run_repin.preflight(repo, "fix/old")
    assert run_repin.preflight(repo, "feat/x") is None


def test_a_refused_commit_with_a_failed_restore_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r1: apply never claims the pipeline was put back when git could not."""
    import subprocess as sp

    from fr import records_commit
    from fr.artifacts.commit import CommitOutcome
    from fr.run import repin as run_repin

    monkeypatch.setattr(fr, "__version__", "9.1.0")
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    repo, _ = _workspace(tmp_path, "v9.0.0")
    monkeypatch.setattr(
        records_commit,
        "commit_records",
        lambda *a, **k: CommitOutcome(committed=False, reason="hook refused"),
    )
    real_run = sp.run

    def run(argv, *a, **k):  # type: ignore[no-untyped-def]
        if "checkout" in argv:
            return sp.CompletedProcess(argv, 1, b"", b"fatal: index.lock exists")
        return real_run(argv, *a, **k)

    monkeypatch.setattr(sp, "run", run)
    with pytest.raises(FrPinError) as err:
        run_repin.apply(repo, None)
    msg = str(err.value)
    assert "hook refused" in msg
    assert "put back" not in msg or "could not be put back" in msg
    assert "index.lock" in msg
    assert REL in msg


def test_a_refused_repin_commit_restores_the_pipeline_and_refuses_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-tests-r1: a refused repin commit puts the pipeline back byte for byte, and
    `fr run start` refuses rather than sweep the move into the run's commit."""
    from fr.acceptance import pin

    monkeypatch.setattr(fr, "__version__", "9.1.0")
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    repo, shipped = _workspace(tmp_path, "v9.0.0")
    monkeypatch.setattr(pin, "default_ls_remote", lambda tag: f"{SHA}\trefs/tags/{tag}\n")
    before = (repo / REL).read_bytes()
    from fr import records_commit
    from fr.artifacts.commit import CommitOutcome

    # commit_records never runs hooks, so the refusal is its answer (a lock, a rejected path).
    monkeypatch.setattr(
        records_commit,
        "commit_records",
        lambda *a, **k: CommitOutcome(committed=False, reason="index.lock held"),
    )

    result = _start(repo, shipped)

    assert result.exit_code == 2, result.output
    assert "did not land" in result.output
    assert (repo / REL).read_bytes() == before
    assert not any(s.startswith("chore(fr): repin") for s in _subjects(repo))
    assert _git(repo, "status", "--porcelain", "--", REL) == ""
