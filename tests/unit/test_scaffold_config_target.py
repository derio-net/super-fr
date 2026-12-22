"""`fr init scaffold` never reports success for a declaration nobody reads (gh#2147).

Under quiet and stealth the profile declarations are read from the configuration branch
only, and scaffold proposes no change there: it refuses, before it writes a file, whether
or not that branch already holds `.fr/profiles.yaml`. Under `repo` it writes the file fr
reads back. Local bare repos only.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.scaffold import scaffold_profile
from fr.isolation.types import IsolationError, profiles_config
from fr.placement import stealth
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo
from tests.unit.stealth_repo import stealth_home, stealth_pair
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

__all__ = ["stealth_home"]

DECLARED = "schema_version: 3\ndefault: dev\nprofiles:\n  dev: {purpose: work, secrets: []}\n"


def _declare_on_fr_config(repo: Path) -> None:
    """`.fr/profiles.yaml` lands on origin's `fr-config`, as a merged pull request leaves it."""
    clone = repo.parent / "config-clone"
    url = git(repo, "config", "--get", "remote.origin.url").strip()
    git(repo.parent, "clone", "-q", "--branch", "fr-config", url, str(clone))
    git(clone, "config", "user.name", "t")
    git(clone, "config", "user.email", "t@example.com")
    (clone / ".fr" / "profiles.yaml").write_text(DECLARED)
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", "profiles")
    git(clone, "push", "-q", "origin", "fr-config")
    git(repo, "fetch", "-q", "origin")


def _scaffold(repo: Path, *extra: str):
    argv = ["init", "scaffold", "--repo", str(repo), "--profile", "admin", "--purpose", "deploys",
            "--secret", "TOKEN", "--ci", "none", "--tracking", "none", *extra]  # fmt: skip
    return CliRunner().invoke(app, argv, env={**os.environ, "FR_REPO_ROOT": str(repo)})


def _secrets() -> Path:
    return Path(os.environ["HOME"]) / ".config" / "fr" / "secrets"


@pytest.mark.parametrize("declared", [False, True], ids=["file-missing", "file-present"])
@pytest.mark.parametrize("extra", [(), ("--no-commit",), ("--ops",)], ids=["commit", "no", "ops"])
def test_quiet_scaffold_refuses_before_it_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, declared: bool, extra: tuple[str, ...]
) -> None:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    if declared:
        _declare_on_fr_config(repo)
    monkeypatch.chdir(repo)
    head = git(repo, "rev-parse", "HEAD")
    refs = git(repo, "ls-remote", "origin")

    result = _scaffold(repo, *extra)

    said = " ".join(result.output.split())
    assert result.exit_code == 2, result.output
    assert "scaffolded" not in said
    assert "fr-config" in said and ".fr/profiles.yaml" in said and "pull request" in said
    assert "Nothing was written" in said
    ops = ', "ops": true' if "--ops" in extra else ""
    assert f'"admin": {{"purpose": "deploys", "secrets": ["TOKEN"]{ops}}}' in said
    assert git(repo, "status", "--porcelain", "--untracked-files=all") == ""
    assert git(repo, "rev-parse", "HEAD") == head
    assert git(repo, "ls-remote", "origin") == refs
    assert not _secrets().exists()


def test_stealth_scaffold_profile_refuses_before_it_writes(
    tmp_path: Path, stealth_home: Path
) -> None:
    """The CLI refuses a stealth target first (R24); the writer itself holds the line too."""
    target, track = stealth_pair(tmp_path)
    work = (
        HostWorktreeTarget(target)
        .up(profile=None, branch="feat/s", stealth=stealth.parse_ref(f"{track}@main"))
        .worktree
    )
    refs = git(track, "show-ref")

    with pytest.raises(IsolationError, match="main-config") as caught:
        scaffold_profile(work, "admin", "deploys", [], ["TOKEN"], ci="none", tracking="none")

    assert "/.fr/profiles.yaml" in str(caught.value)
    assert not (work / ".devcontainer").exists()
    assert not (work / ".claude").exists()
    assert not _secrets().exists()
    assert git(track, "show-ref") == refs


def test_repo_scaffold_writes_the_declaration_fr_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    monkeypatch.chdir(repo)

    result = _scaffold(repo)

    assert result.exit_code == 0, result.output
    committed = yaml.safe_load(git(repo, "show", "HEAD:.fr/profiles.yaml"))
    assert committed["profiles"]["admin"] == {"purpose": "deploys", "secrets": ["TOKEN"]}
    assert profiles_config(repo)["profiles"]["admin"]["purpose"] == "deploys"
    assert not (repo / ".devcontainer" / "fr-profiles.yaml").exists()
