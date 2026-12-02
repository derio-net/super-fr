"""`fr acceptance check` reads the committed consumer pipeline (spec 2026-12-02-consumer-ci-pin R8).

The CLI-entry gate migrates a stale pipeline in place in CI and commits nothing, so the
check judges the blob at `HEAD`: an `@main` or shallow pipeline fails the check until its
migration is committed.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.acceptance.ci import SCAFFOLD_PATHS
from fr.acceptance.pin import FrPin
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.acceptance_helpers import make_repo, row

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "consumer-pipeline"
REL = SCAFFOLD_PATHS["github-actions"]
MAIN_SPAN = (
    'uv tool install "git+https://github.com/derio-net/super-fr@main#subdirectory=packages/fr"'
)
PINNED = FrPin(sha="a" * 40, tag="v9.0.0").install_line()


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def _repo(tmp_path: Path, pipeline: str | None, *, commit: bool = True) -> Path:
    root = make_repo(tmp_path, row(), git=False)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "t")
    _git(root, "config", "commit.gpgsign", "false")
    if pipeline is not None:
        path = root / REL
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(pipeline)
    if commit:
        _git(root, "add", "-A")
        _git(root, "commit", "-qm", "seed")
    return root


def _errors(root: Path) -> list[str]:
    from fr.acceptance.check import check
    from fr.acceptance.fold import effective

    folded = effective(root)
    return check(folded.matrix, root, retired=folded.retired).errors


def _main() -> str:
    return (FIXTURES / "github-2026-main.yml").read_text()


def _shallow_pinned() -> str:
    return (FIXTURES / "github-2026-shallow.yml").read_text().replace(MAIN_SPAN, PINNED)


def _current() -> str:
    return _main().replace(MAIN_SPAN, PINNED)


def test_a_committed_main_pipeline_is_an_error(tmp_path: Path) -> None:
    root = _repo(tmp_path, _main())
    (error,) = [e for e in _errors(root) if REL in e]
    assert "installs fr unpinned" in error
    assert "fr migrate artifacts --yes" in error


def test_a_committed_shallow_pipeline_is_an_error(tmp_path: Path) -> None:
    root = _repo(tmp_path, _shallow_pinned())
    (error,) = [e for e in _errors(root) if REL in e]
    assert "checks out shallow" in error
    assert "installs fr unpinned" not in error


def test_the_committed_blob_wins_over_an_in_place_migration(tmp_path: Path) -> None:
    root = _repo(tmp_path, _main())
    (root / REL).write_text(_current())  # the CI gate migrated it in place, uncommitted
    assert [e for e in _errors(root) if REL in e]


def test_a_committed_current_pipeline_passes(tmp_path: Path) -> None:
    root = _repo(tmp_path, _current())
    assert not [e for e in _errors(root) if REL in e]


def test_with_no_head_the_working_tree_is_read(tmp_path: Path) -> None:
    root = _repo(tmp_path, _main(), commit=False)
    assert [e for e in _errors(root) if "installs fr unpinned" in e]
    (root / REL).write_text(_current())
    assert not [e for e in _errors(root) if REL in e]


def test_an_untracked_pipeline_is_read_from_the_working_tree(tmp_path: Path) -> None:
    root = _repo(tmp_path, None)
    path = root / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_main())
    assert [e for e in _errors(root) if "installs fr unpinned" in e]


def test_a_foreign_file_is_never_checked(tmp_path: Path) -> None:
    root = _repo(tmp_path, _main().replace("name: acceptance-report\n", "name: other\n"))
    assert not [e for e in _errors(root) if REL in e]


@pytest.mark.parametrize("migrated", [False, True], ids=["committed", "migrated-in-place"])
def test_the_cli_fails_with_the_gate_on_in_ci(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, migrated: bool
) -> None:
    root = _repo(tmp_path, _main())
    _git(root, "checkout", "-qb", "feat/x")
    if migrated:
        (root / REL).write_text(_current())
    monkeypatch.delenv("FR_SKIP_MIGRATION", raising=False)
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.chdir(root)

    out = CliRunner().invoke(app, ["acceptance", "check", "--no-fetch"])

    assert out.exit_code != 0, out.output
    assert REL in out.output and "installs fr unpinned" in out.output
    assert "fr migrate artifacts --yes" in out.output
