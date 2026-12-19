"""The dormant repo-placement notice is advisory and never moves a repository."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_quiet import push_config_branch

runner = CliRunner()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = make_repo(tmp_path)
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.delenv("FR_NO_PLACEMENT_NOTICE", raising=False)
    return root


@pytest.fixture
def enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.placement import notice

    monkeypatch.setattr(notice, "SHIPS", True)
    monkeypatch.setattr(notice, "_NOTICED", False)


def test_notice_is_unshipped_until_both_release_conditions_hold(repo: Path) -> None:
    from fr.placement import notice

    assert notice.SHIPS is False
    source = Path(notice.__file__).read_text()
    activation = " ".join(line.lstrip("# ") for line in source.splitlines() if line.startswith("#"))
    assert "three consecutive waves" in activation
    assert "placement-defect" in activation
    assert "runner dispatch works under quiet" in activation
    result = runner.invoke(app, ["settings", "show", "--json"])
    assert result.exit_code == 0 and result.stderr == ""
    assert json.loads(result.stdout)["placement"]["value"] == "repo"


def test_enabled_notice_names_the_commands_once_on_stderr_without_writing(
    repo: Path, enabled: None
) -> None:
    origin = repo.parent / "origin.git"
    before = (
        git(origin, "show-ref"),
        git(repo, "show-ref"),
        git(repo, "worktree", "list", "--porcelain"),
        git(repo, "status", "--porcelain"),
    )
    one = runner.invoke(app, ["settings", "show", "--json"])
    assert one.exit_code == 0 and json.loads(one.stdout)["placement"]["value"] == "repo"
    assert len(one.stderr.splitlines()) == 1
    assert "scripts/setup-config-app.sh" in one.stderr
    assert "fr placement move --to quiet" in one.stderr
    two = runner.invoke(app, ["settings", "check"])
    assert two.exit_code == 0 and two.stderr == ""
    assert before == (
        git(origin, "show-ref"),
        git(repo, "show-ref"),
        git(repo, "worktree", "list", "--porcelain"),
        git(repo, "status", "--porcelain"),
    )


@pytest.mark.parametrize(
    ("argv", "reason"),
    [
        (["settings", "paths", "--shell", "--no-create"], "paths"),
        (["settings", "init", "--help"], "help"),
        (["--help"], "help"),
        (["settings", "show", "--json"], "opt-out"),
        (["settings", "show", "--json"], "no-origin"),
        (["settings", "show", "--json"], "quiet"),
        (["skills"], "stealth"),
    ],
)
def test_skipped_notice_does_not_consume_the_process_notice(
    repo: Path, enabled: None, monkeypatch: pytest.MonkeyPatch, argv: list[str], reason: str
) -> None:
    if reason == "opt-out":
        monkeypatch.setenv("FR_NO_PLACEMENT_NOTICE", "1")
    elif reason == "no-origin":
        git(repo, "remote", "remove", "origin")
    elif reason == "quiet":
        push_config_branch(repo, "placement: quiet\n")
    elif reason == "stealth":
        marker = {"toplevel": str(repo), "placement": "stealth"}
        (repo / ".fr-isolation").write_text(json.dumps(marker))

    skipped = runner.invoke(app, argv)
    assert skipped.exit_code == 0, (skipped.output, skipped.exception)
    assert skipped.stderr == ""
    if reason == "paths":
        assert "FR_PLACEMENT=repo" in skipped.stdout

    if reason == "opt-out":
        monkeypatch.delenv("FR_NO_PLACEMENT_NOTICE")
    if reason in ("no-origin", "quiet", "stealth"):
        elsewhere = repo.parent / "another"
        elsewhere.mkdir()
        monkeypatch.setenv("FR_REPO_ROOT", str(make_repo(elsewhere)))
    eligible = runner.invoke(app, ["settings", "check"])
    assert eligible.exit_code == 0 and "fr placement move --to quiet" in eligible.stderr
