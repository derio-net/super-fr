"""`fr triage batch` and `fr triage queue` warn that the next major release refuses them on a
`repo` repo (spec 2026-12-09-quiet-cutover R30; plan 2026-12-07-cutover phase 4, task 5)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.cli import app
from fr.triage import placement_notice
from fr.triage.model import Scope
from typer.testing import CliRunner

from tests.unit.settings_repo import make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

SLUG = "derio-net/widgets"
SCOPE = Scope(kind="repo", target=SLUG)


@pytest.fixture(autouse=True)
def _fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("FR_REPO_ROOT", raising=False)
    # the fixture's origin is a local bare repo: read it as the forge repo SLUG
    monkeypatch.setattr(placement_notice, "origin_slug", lambda _root: SLUG)
    placement_notice.reset()
    yield
    placement_notice.reset()


def _invoke(cwd: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> str:
    monkeypatch.chdir(cwd)
    result = CliRunner().invoke(app, ["triage", *args], env={"FR_SKIP_MIGRATION": "1"})
    return result.stderr


@pytest.mark.parametrize(
    "args",
    [
        ("batch", "list", "--repo", SLUG),
        ("queue", "remove", "--pr", "1", "--repo", SLUG),
        ("batch", "list", "--org", "derio-net"),  # an org scope covering the checkout's repo
    ],
)
def test_every_batch_and_queue_command_on_a_repo_repo_prints_the_notice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: tuple[str, ...]
) -> None:
    root = make_repo(tmp_path)
    err = _invoke(root, monkeypatch, *args, "--dir", str(tmp_path / "state"))
    assert err.count("next major release") == 1
    assert SLUG in err and "fr placement move --to quiet" in err


def test_a_command_on_another_repo_judges_that_repo_not_the_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p4-r7: the checkout is SLUG (repo placement); the batch acts on another repo,
    whose placement this checkout cannot tell: nothing is said about it, nor about SLUG."""
    root = make_repo(tmp_path)
    err = _invoke(
        root, monkeypatch, "batch", "list", "--repo", "derio-net/other",
        "--dir", str(tmp_path / "state"),
    )  # fmt: skip
    assert "next major release" not in err


def test_the_notice_prints_once_per_process(tmp_path: Path) -> None:
    import io

    root = make_repo(tmp_path)
    out = io.StringIO()
    assert placement_notice.notice(SCOPE, root, stream=out)
    assert not placement_notice.notice(SCOPE, root, stream=out)
    assert out.getvalue().count("next major release") == 1


def test_a_notice_marked_said_prints_nothing_until_reset(tmp_path: Path) -> None:
    """What the suite's autouse fixture relies on (Release run 48598501913)."""
    import io

    root = make_repo(tmp_path)
    out = io.StringIO()
    placement_notice.mark_said()
    placement_notice.mark_said()  # idempotent
    assert not placement_notice.notice(SCOPE, root, stream=out)
    placement_notice.reset()
    assert placement_notice.notice(SCOPE, root, stream=out)
    assert out.getvalue().count("next major release") == 1


def test_a_quiet_repo_prints_nothing(tmp_path: Path) -> None:
    import io

    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    out = io.StringIO()
    assert not placement_notice.notice(SCOPE, root, stream=out)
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
    assert not placement_notice.notice(SCOPE, root, stream=out)
    assert not placement_notice.notice(SCOPE, tmp_path / "home", stream=out)  # no git checkout
    assert out.getvalue() == ""


def test_other_triage_commands_print_no_notice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    err = _invoke(root, monkeypatch, "check", "--repo", SLUG, "--dir", str(tmp_path / "state"))
    assert "next major release" not in err
