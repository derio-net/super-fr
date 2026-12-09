"""`fr change add` (spec 2026-12-09-quiet-cutover R54): the fragment of a feature.

Under quiet it is the `change-fragment` artifact in the feature's root on the `fr` branch;
under `repo` it is the `.changes/<branch-slug>.yaml` an author writes today. Every repo is a
local sandbox with a bare origin.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import KIND_DIRS
from fr.cli import app
from fr.placement import quiet
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

runner = CliRunner()
REL = KIND_DIRS["change"]


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("FR_SKIP_MIGRATION", "1")
    return home


def _add(root: Path, monkeypatch: pytest.MonkeyPatch, *args: str):
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.chdir(root)
    return runner.invoke(app, ["change", "add", *args])


@pytest.fixture
def quiet_repo(tmp_path: Path) -> Path:
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    git(root, "checkout", "-q", "-b", "feat/a")
    return root


def _origin_fr(root: Path, rel: str) -> str:
    origin = Path(git(root, "remote", "get-url", "origin").strip())
    return git(origin, "show", f"fr:{rel}")


def test_quiet_writes_commits_and_pushes_the_fragment_in_the_feature_root(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    res = _add(quiet_repo, monkeypatch, "--bump", "minor", "--summary", "one line")
    assert res.exit_code == 0, res.output
    rel = f"features/feat__a/{REL}/feat__a.yaml"
    frwt = quiet.worktree_path(quiet_repo)
    assert yaml.safe_load((frwt / rel).read_text()) == {
        "schema_version": 1,
        "bump": "minor",
        "summary": "one line",
    }
    assert rel in git(frwt, "show", "--name-only", "--format=", "HEAD")
    assert yaml.safe_load(_origin_fr(quiet_repo, rel))["summary"] == "one line"
    assert not (quiet_repo / ".changes").exists()
    assert git(quiet_repo, "status", "--porcelain").strip() == ""


def test_a_second_add_replaces_the_fragment_and_says_so(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _add(quiet_repo, monkeypatch, "--bump", "patch", "--summary", "first").exit_code == 0
    res = _add(quiet_repo, monkeypatch, "--bump", "major", "--summary", "second")
    assert res.exit_code == 0, res.output
    assert "replaced" in res.output
    rel = f"features/feat__a/{REL}/feat__a.yaml"
    assert yaml.safe_load(_origin_fr(quiet_repo, rel)) == {
        "schema_version": 1, "bump": "major", "summary": "second",
    }  # fmt: skip


def test_branch_writes_another_branchs_fragment_for_a_fork(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    res = _add(
        quiet_repo, monkeypatch, "--bump", "patch", "--summary", "from a fork",
        "--branch", "contrib/fix-x",
    )  # fmt: skip
    assert res.exit_code == 0, res.output
    rel = f"features/contrib__fix-x/{REL}/contrib__fix-x.yaml"
    assert yaml.safe_load(_origin_fr(quiet_repo, rel))["summary"] == "from a fork"


@pytest.mark.parametrize("branch", ["../evil", "a b", "-x", "a/../b", "x.lock"])
def test_an_unsafe_branch_name_is_refused(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch, branch: str
) -> None:
    res = _add(quiet_repo, monkeypatch, "--bump", "patch", "--summary", "x", "--branch", branch)
    assert res.exit_code == 2, res.output
    assert "cannot name a feature root" in res.output
    assert not (quiet.worktree_path(quiet_repo) / "features" / "evil").exists()


@pytest.mark.parametrize(
    ("bump", "summary"),
    [("huge", "x"), ("patch", ""), ("patch", "   "), ("patch", "two\nlines")],
)
def test_a_bad_bump_or_summary_is_refused(
    quiet_repo: Path, monkeypatch: pytest.MonkeyPatch, bump: str, summary: str
) -> None:
    res = _add(quiet_repo, monkeypatch, "--bump", bump, "--summary", summary)
    assert res.exit_code == 2, res.output
    assert not (quiet.worktree_path(quiet_repo) / "features" / "feat__a" / REL).exists()


def test_repo_placement_writes_the_changes_file_an_author_writes_today(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    git(root, "checkout", "-q", "-b", "feat/a-b")
    res = _add(root, monkeypatch, "--bump", "patch", "--summary", "fix it")
    assert res.exit_code == 0, res.output
    assert (root / ".changes" / "feat-a-b.yaml").read_text() == "bump: patch\nsummary: fix it\n"
    again = _add(root, monkeypatch, "--bump", "minor", "--summary", "now more")
    assert "replaced" in again.output
    assert (root / ".changes" / "feat-a-b.yaml").read_text() == "bump: minor\nsummary: now more\n"
    assert git(root, "log", "-1", "--format=%s").strip() == "seed"  # no commit made
