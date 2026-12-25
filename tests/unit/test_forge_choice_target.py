"""The gate, release and Definition of Done commands ask the forge the checkout declares
(gh#2243): a self-hosted GitLab's bare `https://host/repo` names no forge, so rebuilding one
read it as GitHub."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr import glab as _glab
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.config_paths import profiles_file
from tests.unit.test_ops_cli import _git, _repo

HOST = "gitlab.example.invalid"
SLUG = "group/project"


@pytest.fixture
def asked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A checkout of a self-hosted GitLab project, as the working directory; the CLIs that
    were asked, each answering with a failure."""
    root = _repo(tmp_path / "r")
    _git(root, "remote", "add", "origin", f"git@{HOST}:{SLUG}.git")
    profiles_file(root).parent.mkdir(exist_ok=True)
    profiles_file(root).write_text("forge:\n  type: gitlab\nprofiles: {}\n")
    config = tmp_path / "glab-config"
    config.mkdir()
    (config / "config.yml").write_text(f"hosts:\n    {HOST}: {{}}\n")
    monkeypatch.setenv("GLAB_CONFIG_DIR", str(config))
    called: list[str] = []

    def glab(args: list[str], *, host: str | None = None, **_: object) -> str:
        called.append(f"glab {host}")
        raise _glab.GlabError("HTTP 502")

    def gh(*a: object, **k: object) -> str:
        from fr.gh import GhError

        called.append("gh")
        raise GhError("HTTP 502")

    monkeypatch.setattr(_glab, "_run_glab", glab)
    monkeypatch.setattr("fr.gh._run_gh", gh)
    monkeypatch.chdir(root)
    return called


PASS = ["gate", "pass", "--pr", "5", "--gate", "tester", "--notes", "n"]


@pytest.mark.parametrize(
    "args",
    [
        PASS,
        [*PASS, "--repo", SLUG, "--host", HOST],
        ["gate", "backfill"],
        ["release", "status"],
    ],
    ids=["pass", "pass-named", "backfill", "release"],
)
def test_the_command_asks_the_forge_the_checkout_declares(
    asked: list[str], args: list[str]
) -> None:
    result = CliRunner().invoke(app, args)
    assert result.exit_code != 0 and isinstance(result.exception, SystemExit), result.output
    assert "gh" not in asked, result.output
    assert f"glab {HOST}" in asked or "gitlab" in result.output.replace(HOST, "")


@pytest.mark.parametrize(
    "named",
    [["--repo", "o/other"], ["--repo", SLUG, "--host", "github.com"]],
    ids=["other-repo", "other-host"],
)
def test_a_named_target_elsewhere_is_not_asked_of_the_checkouts_forge(
    asked: list[str], named: list[str]
) -> None:
    assert CliRunner().invoke(app, [*PASS, *named]).exit_code == 2
    assert asked == ["gh"]


def test_the_definition_of_done_asks_the_forge_the_checkout_declares(asked: list[str]) -> None:
    from fr.commands.dod_cmd import _landing
    from fr.run.dod import DodError
    from fr.run.model import RunState, StepRecord

    state = RunState(
        run="r1",
        workflow="fr-debugging@2",
        branch="fix/x",
        started="2026-12-25T00:00:00Z",
        cursor="deliver",
        steps={
            "debug": StepRecord(state="done", emitted={"debug": "debug/x.md"}),
            "deliver": StepRecord(state="done", emitted={"pr": "5"}),
        },
    )
    with pytest.raises(DodError):
        _landing(Path.cwd(), state)
    assert asked == [f"glab {HOST}"]
