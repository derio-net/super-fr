"""`fr triage batch` and `fr triage queue` warn that the next major release refuses them on a
`repo` repo (spec 2026-12-09-quiet-cutover R30; plan 2026-12-07-cutover phase 4, task 5)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.cli import app
from fr.triage import placement_notice
from typer.testing import CliRunner

from tests.unit.settings_repo import make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch


@pytest.fixture(autouse=True)
def _fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("FR_REPO_ROOT", raising=False)
    placement_notice.reset()
    yield
    placement_notice.reset()


def _invoke(cwd: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> str:
    monkeypatch.chdir(cwd)
    result = CliRunner().invoke(app, ["triage", *args], env={"FR_SKIP_MIGRATION": "1"})
    return result.stderr


@pytest.mark.parametrize("args", [("batch", "list", "--help"), ("queue", "remove", "--help")])
def test_every_batch_and_queue_command_on_a_repo_repo_prints_the_notice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: tuple[str, ...]
) -> None:
    root = make_repo(tmp_path)
    err = _invoke(root, monkeypatch, *args)
    assert err.count("next major release") == 1
    assert "fr placement move --to quiet" in err


def test_the_notice_prints_once_per_process(tmp_path: Path) -> None:
    import io

    root = make_repo(tmp_path)
    out = io.StringIO()
    assert placement_notice.notice(root, stream=out)
    assert not placement_notice.notice(root, stream=out)
    assert out.getvalue().count("next major release") == 1


def test_a_quiet_repo_prints_nothing(tmp_path: Path) -> None:
    import io

    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    out = io.StringIO()
    assert not placement_notice.notice(root, stream=out)
    assert out.getvalue() == ""


def test_a_placement_that_cannot_be_read_prints_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io

    from fr.artifacts import paths
    from fr.settings import SettingsError

    root = make_repo(tmp_path)

    def unreadable(_root: Path) -> str | None:
        raise SettingsError("the switch cannot be read")

    monkeypatch.setattr(paths, "outside_repo", unreadable)
    out = io.StringIO()
    assert not placement_notice.notice(root, stream=out)
    assert not placement_notice.notice(tmp_path / "home", stream=out)  # no git checkout
    assert out.getvalue() == ""


def test_other_triage_commands_print_no_notice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    err = _invoke(root, monkeypatch, "check", "--help")
    assert "next major release" not in err
