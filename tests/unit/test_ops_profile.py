"""The ops profile (spec 2026-10-22-fr-ops R6, R19, Design E)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.isolation.scaffold import scaffold_profile as _scaffold_profile
from fr.ops.profile import in_ops_profile, refusal_route

pytestmark = pytest.mark.own_artifacts


def scaffold_profile(*args, **kwargs):
    kwargs.setdefault("tracking", "none")
    return _scaffold_profile(*args, **kwargs)


@pytest.fixture(autouse=True)
def _no_forge_call(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("fr.services.init.issues_enabled_for", lambda *a, **k: False)


@pytest.fixture()
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("FR_OPS_TRUST_DIR", raising=False)
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    r = tmp_path / "myrepo"
    r.mkdir()
    subprocess.run(["git", "init", "-q", str(r)], check=True)
    subprocess.run(["git", "-C", str(r), "config", "user.email", "t@t"], check=True)
    subprocess.run(["git", "-C", str(r), "config", "user.name", "t"], check=True)
    return r


def _declarations(repo: Path) -> Path:
    """Where scaffold wrote them: `.fr/profiles.yaml` (S1 R9), or the old path a test seeded."""
    new = repo / ".fr/profiles.yaml"
    return new if new.exists() else repo / ".fr/profiles.yaml"


def _profiles(repo: Path) -> dict:
    return yaml.safe_load(_declarations(repo).read_text())


def _declare(repo: Path, *, ops: bool = True) -> None:
    d = repo / ".fr"
    d.mkdir(exist_ok=True)
    (d / "profiles.yaml").write_text(
        yaml.safe_dump({"profiles": {"ops": {"purpose": "p", "ops": ops}}, "default": "ops"})
    )


def test_in_ops_profile_needs_the_declaration_and_container_evidence(repo: Path) -> None:
    _declare(repo)
    env = {"FR_PROFILE": "ops"}
    assert in_ops_profile(repo, env=env, evidence=lambda: True)
    assert not in_ops_profile(repo, env=env, evidence=lambda: False)
    assert not in_ops_profile(repo, env={}, evidence=lambda: True)
    assert not in_ops_profile(repo, env={"FR_PROFILE": "dev"}, evidence=lambda: True)


def test_a_profile_not_declared_ops_is_not_an_ops_profile(repo: Path) -> None:
    _declare(repo, ops=False)
    assert not in_ops_profile(repo, env={"FR_PROFILE": "ops"}, evidence=lambda: True)


def test_no_profiles_file_is_not_an_ops_profile(repo: Path) -> None:
    assert not in_ops_profile(repo, env={"FR_PROFILE": "ops"}, evidence=lambda: True)


def test_container_evidence_is_the_shared_helper() -> None:
    import inspect

    from fr.ops import profile

    assert "container_evidence" in inspect.getsource(profile)
    assert ".dockerenv" not in inspect.getsource(profile)


def test_refusal_route_names_the_ops_workspace(repo: Path) -> None:
    _declare(repo)
    text = refusal_route(repo, slug="my-plan", base="origin/main")
    assert "fr isolation up --profile ops --branch chore/ops-my-plan --base origin/main" in text
    assert "fr isolation exec --branch chore/ops-my-plan -- fr ops" in text


def test_scaffold_ops_writes_the_key_and_container_env(repo: Path) -> None:
    scaffold_profile(repo, "ops", "operate", [], [], ops=True)
    assert _profiles(repo)["profiles"]["ops"]["ops"] is True
    cfg = json.loads((repo / ".devcontainer/ops/devcontainer.json").read_text())
    assert cfg["containerEnv"]["FR_PROFILE"] == "ops"


def test_scaffold_ops_mounts_the_trust_store_read_only(repo: Path) -> None:
    scaffold_profile(repo, "ops", "operate", [], [], ops=True)
    cfg = json.loads((repo / ".devcontainer/ops/devcontainer.json").read_text())
    target = cfg["containerEnv"]["FR_OPS_TRUST_DIR"]
    mounts = [m for m in cfg["mounts"] if f"target={target}" in m]
    assert len(mounts) == 1
    assert "readonly" in mounts[0].split(",") and "type=bind" in mounts[0].split(",")
    assert "ops-trust" in mounts[0].split(",")[0]


def test_scaffold_ops_creates_the_store_dir_on_the_host(repo: Path, tmp_path: Path) -> None:
    scaffold_profile(repo, "ops", "operate", [], [], ops=True)
    assert (tmp_path / "home/.local/state/fr/ops-trust").is_dir()


def test_rescaffold_keeps_keys_it_does_not_own(repo: Path) -> None:
    scaffold_profile(repo, "ops", "operate", [], [], ops=True)
    path = _declarations(repo)
    data = yaml.safe_load(path.read_text())
    data["profiles"]["ops"]["custom"] = "keep me"
    path.write_text(yaml.safe_dump(data))
    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.email=t@t",
            "-c",
            "user.name=t",
            "commit",
            "-qam",
            "x",
        ],
        check=True,
    )
    scaffold_profile(repo, "ops", "operate again", [], [], ops=True, force=True)
    entry = _profiles(repo)["profiles"]["ops"]
    assert entry["custom"] == "keep me" and entry["ops"] is True
    assert entry["purpose"] == "operate again"


def test_a_non_ops_profile_has_no_ops_key_or_env(repo: Path) -> None:
    scaffold_profile(repo, "dev", "work", [], [])
    assert "ops" not in _profiles(repo)["profiles"]["dev"]
    cfg = json.loads((repo / ".devcontainer/dev/devcontainer.json").read_text())
    assert "containerEnv" not in cfg and "mounts" not in cfg


def test_ops_with_uv_keeps_the_uv_env(repo: Path) -> None:
    scaffold_profile(repo, "ops", "operate", ["uv"], [], ops=True)
    env = json.loads((repo / ".devcontainer/ops/devcontainer.json").read_text())["containerEnv"]
    assert "UV_PROJECT_ENVIRONMENT" in env and env["FR_PROFILE"] == "ops"


def test_the_cli_flag_reaches_scaffold(repo: Path) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    res = CliRunner().invoke(
        app,
        [
            "init",
            "scaffold",
            "--repo",
            str(repo),
            "--profile",
            "ops",
            "--purpose",
            "o",
            "--ops",
            "--tracking",
            "none",
        ],
    )
    assert res.exit_code == 0, res.output
    assert _profiles(repo)["profiles"]["ops"]["ops"] is True


def _cfg(repo: Path, name: str = "ops") -> dict:
    return json.loads((repo / f".devcontainer/{name}/devcontainer.json").read_text())


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({"FR_OPS_TRUST_DIR": "/Users/someone/state/ops-trust"}, "${localEnv:FR_OPS_TRUST_DIR}"),
        ({"XDG_STATE_HOME": "/home/someone/xdg"}, "${localEnv:XDG_STATE_HOME}/fr/ops-trust"),
        ({}, "${localEnv:HOME}/.local/state/fr/ops-trust"),
    ],
)
def test_p2_r10_the_mount_source_is_never_a_literal_host_path(
    repo: Path, monkeypatch, tmp_path: Path, env: dict[str, str], expected: str
) -> None:
    for k, v in env.items():
        real = tmp_path / "real" / k
        monkeypatch.setenv(k, str(real))  # a real, writable dir; the file must not carry it
    scaffold_profile(repo, "ops", "operate", [], [], ops=True)
    text = (repo / ".devcontainer/ops/devcontainer.json").read_text()
    assert f"source={expected}," in text
    assert str(tmp_path) not in text and "/Users/" not in text and "/home/" not in text


def test_p2_r11_rescaffold_without_ops_keeps_the_ops_shape(repo: Path, capfd) -> None:
    scaffold_profile(repo, "ops", "operate", [], [], ops=True)
    scaffold_profile(repo, "ops", "operate again", [], [], force=True)
    assert _profiles(repo)["profiles"]["ops"]["ops"] is True
    cfg = _cfg(repo)
    assert cfg["containerEnv"]["FR_PROFILE"] == "ops" and cfg["mounts"]
    assert "ops profile" in capfd.readouterr().err


def test_p2_r11_no_ops_removes_the_key_and_the_shape(repo: Path) -> None:
    scaffold_profile(repo, "ops", "operate", [], [], ops=True)
    scaffold_profile(repo, "ops", "operate", [], [], ops=False, force=True)
    assert "ops" not in _profiles(repo)["profiles"]["ops"]
    cfg = _cfg(repo)
    assert "containerEnv" not in cfg and "mounts" not in cfg


def test_p2_r12_the_route_names_the_plan_when_known(repo: Path) -> None:
    _declare(repo)
    text = refusal_route(repo, slug="my-plan")
    assert f"--plan {ARTIFACT_ROOT}/plans/my-plan" in text
    assert "--plan" not in refusal_route(repo)


# ----------------------------------------------------- gh#1991: git's credentials


def _post_create(repo: Path, profile: str = "ops") -> str:
    cfg = json.loads((repo / f".devcontainer/{profile}/devcontainer.json").read_text())
    return cfg["postCreateCommand"]


def test_an_ops_profile_points_git_at_the_forge_token(repo: Path) -> None:
    from fr.isolation.scaffold import POST_CREATE

    scaffold_profile(repo, "ops", "admin", [], [], ops=True)
    helper, rest = _post_create(repo).split("; ", 1)
    assert helper == "gh auth setup-git --hostname github.com --force || true"
    assert rest == POST_CREATE  # the install still decides the command's status


def test_an_enterprise_host_gets_the_helper_for_its_own_name(repo: Path) -> None:
    scaffold_profile(
        repo, "ops", "admin", [], [], ops=True, backend="github", host="gh.example.com"
    )
    assert "--hostname gh.example.com " in _post_create(repo)


def test_other_profiles_and_other_hosts_get_no_helper(repo: Path) -> None:
    scaffold_profile(repo, "dev", "work", [], [])
    assert "setup-git" not in _post_create(repo, "dev")
    scaffold_profile(
        repo, "ops", "admin", [], [], ops=True, backend="gitlab", host="gl.example.com"
    )
    assert "setup-git" not in _post_create(repo)


def test_this_repos_own_ops_profile_has_the_helper() -> None:
    root = Path(__file__).resolve().parents[2]
    assert _post_create(root).startswith(
        "gh auth setup-git --hostname github.com --force || true; "
    )


def test_a_gh_that_fails_never_fails_the_container(repo: Path, tmp_path: Path) -> None:
    import os

    scaffold_profile(repo, "ops", "admin", [], [], ops=True)
    helper = _post_create(repo).split("; ", 1)[0]
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text("#!/bin/sh\nexit 1\n")
    gh.chmod(0o755)
    env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "HOME": str(tmp_path)}
    assert subprocess.run(["sh", "-c", helper], env=env, check=False).returncode == 0
