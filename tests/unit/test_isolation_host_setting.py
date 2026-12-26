"""gh#2069: `isolation:` in the host's `hosts.yaml` picks the mode of a new workspace, for a
session that inherits no `FR_ISOLATION_TARGET`; it never answers a named access profile."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from fr.commands import isolation_cmd
from fr.isolation import adopt
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.local import LocalWorktreeDevcontainerTarget
from fr.isolation.types import (
    IsolationError,
    IsolationState,
    carried_state,
    load_state,
    save_state,
)
from fr.ops import placement as ops_placement
from fr.run import workspace
from fr.stations.resolve import default_host_path
from typer.testing import CliRunner


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    for name in ("FR_ISOLATION_TARGET", "CLAUDE_CODE_REMOTE", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(isolation_cmd, "_gc_spawner", lambda _root, _mode: None)


def _host(text: str) -> Path:
    path = default_host_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"schema_version: 1\n{text}\n")
    return path


def _repo(tmp_path: Path, *profiles: str) -> Path:
    """A committed repo with these devcontainer profiles, as real repos carry them."""
    root = tmp_path / "repo"
    root.mkdir()
    (root / "x").write_text("x")
    for profile in profiles:
        config = root / ".devcontainer" / profile / "devcontainer.json"
        config.parent.mkdir(parents=True)
        config.write_text('{"image": "x"}')
    who = ("-c", "user.email=t@t", "-c", "user.name=t")
    for args in (("init", "-q", "-b", "main"), ("add", "-A"), (*who, "commit", "-qm", "i")):
        subprocess.run(["git", "-C", str(root), *args], check=True)
    return root


def _up(repo: Path, *args: str):  # noqa: ANN202 - click's Result
    argv = ["up", "--repo", str(repo), "--branch", "fix/a", *args]
    return CliRunner().invoke(isolation_cmd.isolation_app, argv)


def test_a_run_starts_in_a_host_worktree_with_no_variable_set(tmp_path: Path) -> None:
    """What a dispatched session does (`fr run start`): no profile, no docker, no env."""
    _host("isolation: worktree")
    root = workspace.ensure_run_workspace(_repo(tmp_path), "fix/a")
    assert (root / ".fr-isolation").is_file() and root != tmp_path / "repo"


def test_the_variable_wins_over_the_host_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _host("isolation: worktree")
    monkeypatch.setenv("FR_ISOLATION_TARGET", "devcontainer")
    assert type(isolation_cmd._target(tmp_path)) is LocalWorktreeDevcontainerTarget
    _host("isolation: devcontainer")
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    assert type(isolation_cmd._target(tmp_path)) is HostWorktreeTarget


def test_the_host_file_wins_over_the_cloud_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
    _host("isolation: devcontainer")
    assert type(isolation_cmd._target(tmp_path)) is LocalWorktreeDevcontainerTarget


def test_a_host_file_without_the_key_changes_nothing(tmp_path: Path) -> None:
    _host("slots: 2")
    assert type(isolation_cmd._target(tmp_path)) is LocalWorktreeDevcontainerTarget


@pytest.mark.parametrize("text", ["isolation: docker", "isolatoin: worktree"])
def test_a_host_file_fr_cannot_use_stops_and_names_the_file(tmp_path: Path, text: str) -> None:
    path = _host(text)
    res = _up(_repo(tmp_path, "dev"))
    assert res.exit_code == 2 and str(path) in res.output.replace("\n", "")


def test_a_named_profile_is_refused_and_creates_nothing(tmp_path: Path) -> None:
    _host("isolation: worktree")
    repo = _repo(tmp_path, "dev", "ops")
    res = _up(repo, "--profile", "ops")
    assert res.exit_code == 2
    assert "`ops`" in res.output and "FR_ISOLATION_TARGET" in res.output
    assert not (tmp_path / "home" / ".cache" / "fr" / "worktrees").exists()


def test_a_named_profile_is_refused_on_a_workspace_the_host_default_made(tmp_path: Path) -> None:
    _host("isolation: worktree")
    repo = _repo(tmp_path, "dev", "ops")
    assert _up(repo).exit_code == 0
    assert _up(repo, "--profile", "ops").exit_code == 2


def test_asking_for_a_devcontainer_never_resumes_a_host_worktree_as_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The refusal's own advice, followed on a workspace that is already a host worktree."""
    _host("isolation: worktree")
    repo = _repo(tmp_path, "dev", "ops")
    assert _up(repo).exit_code == 0
    monkeypatch.setenv("FR_ISOLATION_TARGET", "devcontainer")
    res = _up(repo, "--profile", "ops")
    assert res.exit_code == 2 and "fr isolation down --branch fix/a" in res.output.replace(
        "\n", " "
    )
    assert _up(repo).exit_code == 0  # no profile named: a resume of what is there


@pytest.mark.parametrize("host", ["slots: 2", "isolation: devcontainer", "isolation: worktree"])
def test_a_record_whose_worktree_is_gone_is_refused_for_what_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, host: str
) -> None:
    """The refusal never blames a host file that did not choose the mode, and its advice works:
    after `down` git has forgotten the worktree and `up` picks the devcontainer backend."""
    repo = _repo(tmp_path, "ops")
    _host("isolation: worktree")
    assert _up(repo).exit_code == 0
    made = load_state(repo, "fix/a")
    assert made is not None
    shutil.rmtree(made.worktree)  # git still has it registered
    _host(host)
    res = _up(repo, "--profile", "ops")
    said = res.output.replace("\n", " ")
    assert res.exit_code == 2 and "hosts.yaml" not in said and "None" not in said
    assert "fr isolation down --branch fix/a" in said and "Omit" not in said
    down = ["down", "--repo", str(repo), "--branch", "fix/a"]
    assert CliRunner().invoke(isolation_cmd.isolation_app, down).exit_code == 0
    listed = subprocess.run(
        ["git", "-C", str(repo), "worktree", "list"], capture_output=True, text=True, check=True
    )
    assert str(made.worktree) not in listed.stdout  # else the next `up` cannot add it
    monkeypatch.setenv("FR_ISOLATION_TARGET", "devcontainer")
    assert type(isolation_cmd._up_target(repo, "fix/a")) is LocalWorktreeDevcontainerTarget


def test_a_host_that_says_devcontainer_is_not_said_to_leave_profiles_out(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "ops")
    save_state(carried_state(repo, "fix/a", tmp_path / "gone", "host", "worktree"))
    _host("isolation: devcontainer")
    result = _up(repo)
    assert result.exit_code == 0, result.output
    assert "no profile applies" not in result.output  # the runner takes stderr in


def test_adopt_resumes_a_workspace_in_the_mode_it_was_made_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, worktree = _repo(tmp_path, "dev"), tmp_path / "wt"
    worktree.mkdir()
    save_state(carried_state(repo, "fix/a", worktree, "dev", "devcontainer"))
    _host("isolation: worktree")
    resumed: list[str] = []

    def up(self: LocalWorktreeDevcontainerTarget, **_: object) -> IsolationState | None:
        resumed.append(type(self).__name__)
        return load_state(repo, "fix/a")

    monkeypatch.setattr(LocalWorktreeDevcontainerTarget, "up", up)
    monkeypatch.setattr(HostWorktreeTarget, "up", up)
    assert adopt.enter_workspace(repo, "fix/a") == worktree
    assert resumed == ["LocalWorktreeDevcontainerTarget"]


def test_the_variable_is_an_explicit_choice_and_keeps_its_meaning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stealth gates pass `--profile` with `FR_ISOLATION_TARGET=worktree`."""
    _host("isolation: worktree")
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    res = _up(_repo(tmp_path, "ops"), "--profile", "ops")
    assert res.exit_code == 0 and "profile=host" in res.output


def test_an_unnamed_profile_is_said_not_silently_dropped(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _host("isolation: worktree")
    workspace.ensure_run_workspace(_repo(tmp_path, "dev", "ops"), "fix/a")
    err = capfd.readouterr().err
    assert "dev, ops" in err and "hosts.yaml" in err


def test_no_profile_refusal_points_at_the_setting(tmp_path: Path) -> None:
    res = _up(_repo(tmp_path))
    assert res.exit_code == 2 and "isolation: worktree" in res.output.replace("\n", " ")


def test_the_gates_read_the_same_choice(tmp_path: Path) -> None:
    assert ops_placement._creation_mode(tmp_path) == "devcontainer"
    _host("isolation: worktree")
    assert ops_placement._creation_mode(tmp_path) == "worktree"


def test_a_bad_variable_is_still_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FR_ISOLATION_TARGET", "bogus")
    with pytest.raises(IsolationError, match="unknown FR_ISOLATION_TARGET 'bogus'"):
        isolation_cmd._target(tmp_path)
