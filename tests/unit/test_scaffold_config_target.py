"""`fr init scaffold` never reports success for a declaration nobody reads (gh#2147).

Under quiet and stealth the profile declarations are read from the configuration branch
only, and scaffold proposes no change there: it refuses, before it writes a file, whether
or not that branch already holds `.fr/profiles.yaml`. Under quiet it prints the files it
would have written. Under `repo` it writes the file fr reads back. Local bare repos only.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest
import yaml
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.types import profiles_config
from fr.placement import stealth
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo
from tests.unit.stealth_repo import stealth_home, stealth_pair
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

__all__ = ["stealth_home"]

DECLARED = """\
schema_version: 3
# the operator's comment
default: dev
profiles:
  dev:
    purpose: work
    secrets: []
  admin:
    purpose: old
    secrets: []
    ops: true
    gates: [ops-post]
"""


def _declare_on_fr_config(repo: Path, text: str) -> None:
    """`.fr/profiles.yaml` lands on origin's `fr-config`, as a merged pull request leaves it."""
    _merge_on_fr_config(repo, text)
    git(repo, "fetch", "-q", "origin")


def _merge_on_fr_config(repo: Path, text: str) -> None:
    """The merge alone: this clone has not fetched it."""
    clone = Path(tempfile.mkdtemp(dir=repo.parent)) / "config"
    url = git(repo, "config", "--get", "remote.origin.url").strip()
    git(repo.parent, "clone", "-q", "--branch", "fr-config", url, str(clone))
    git(clone, "config", "user.name", "t")
    git(clone, "config", "user.email", "t@example.com")
    (clone / ".fr" / "profiles.yaml").write_bytes(text.encode("utf-8", "surrogateescape"))
    git(clone, "add", "-A")
    git(clone, "commit", "-qm", "profiles")
    git(clone, "push", "-q", "origin", "fr-config")


def _scaffold(repo: Path, *extra: str):
    argv = ["init", "scaffold", "--repo", str(repo), "--profile", "admin", "--purpose", "deploys",
            "--secret", "TOKEN", "--ci", "none", "--tracking", "none", *extra]  # fmt: skip
    return CliRunner().invoke(app, argv, env={**os.environ, "FR_REPO_ROOT": str(repo)})


def _host_state() -> list[Path]:
    """The host files a `repo` scaffold makes: the secrets placeholders, the trust store."""
    home = Path(os.environ["HOME"])
    made = (home / ".config" / "fr" / "secrets", home / ".local" / "state" / "fr" / "ops-trust")
    return [path for path in made if path.exists()]


def _printed(output: str) -> tuple[str, dict]:
    """The declarations and the devcontainer.json a quiet refusal prints."""
    declared = output.split(".fr/profiles.yaml read:\n", 1)[1].split("\n2. Commit", 1)[0]
    config = output.split("devcontainer.json to the product with:\n", 1)[1].lstrip()
    return declared.strip() + "\n", json.JSONDecoder().raw_decode(config)[0]


@pytest.mark.parametrize("declared", [False, True], ids=["file-missing", "file-present"])
@pytest.mark.parametrize("extra", [(), ("--no-commit",), ("--ops",)], ids=["commit", "no", "ops"])
def test_quiet_scaffold_refuses_before_it_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, declared: bool, extra: tuple[str, ...]
) -> None:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    if declared:
        _declare_on_fr_config(repo, DECLARED)
    monkeypatch.chdir(repo)
    head = git(repo, "rev-parse", "HEAD")
    refs = git(repo, "ls-remote", "origin")

    result = _scaffold(repo, *extra)

    said = " ".join(result.output.split())
    assert result.exit_code == 2, result.output
    assert "scaffolded" not in said
    assert "pull request into fr-config" in said and "Nothing was written" in said
    text, config = _printed(result.output)
    entry = yaml.safe_load(text)["profiles"]["admin"]
    assert entry["purpose"] == "deploys" and entry["secrets"] == ["TOKEN"]
    ops = declared or "--ops" in extra  # an existing ops profile stays one
    assert entry.get("ops", False) is ops
    assert config["customizations"]["fr"]["profile"] == "admin"
    assert ("FR_PROFILE" in config.get("containerEnv", {})) is ops
    if declared:  # merged into the branch's own file, not beside it
        assert entry["gates"] == ["ops-post"] and "# the operator's comment" in text
    assert git(repo, "status", "--porcelain", "--untracked-files=all") == ""
    assert git(repo, "rev-parse", "HEAD") == head
    assert git(repo, "ls-remote", "origin") == refs
    assert _host_state() == []


def test_the_quiet_files_carry_every_option_and_are_what_fr_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    _declare_on_fr_config(repo, DECLARED)
    monkeypatch.chdir(repo)

    result = _scaffold(repo, "--backend", "gitlab", "--host", "git.example.com", "--default",
                       "--no-ops")  # fmt: skip

    text, config = _printed(result.output)
    data = yaml.safe_load(text)
    assert data["schema_version"] == 3 and data["default"] == "admin"
    assert data["forge"] == {"type": "gitlab", "host": "git.example.com"}
    assert data["ci"] == {"type": "none"} and data["tracking"] == {"type": "none"}
    assert "ops" not in data["profiles"]["admin"]
    assert "glab" in config["postCreateCommand"]
    _declare_on_fr_config(repo, text)
    assert profiles_config(repo)["default"] == "admin"


@pytest.fixture
def quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    monkeypatch.chdir(repo)
    return repo


def test_quiet_builds_on_the_branch_as_origin_has_it(quiet: Path) -> None:
    _merge_on_fr_config(quiet, DECLARED)
    text, _ = _printed(_scaffold(quiet).output)
    assert set(yaml.safe_load(text)["profiles"]) == {"dev", "admin"}


def test_quiet_merges_into_a_multi_line_flow_mapping(quiet: Path) -> None:
    flow = "schema_version: 3\ndefault: dev\nprofiles: {\n  dev: {purpose: w, secrets: []}\n}\n"
    _declare_on_fr_config(quiet, flow)
    text, _ = _printed(_scaffold(quiet).output)
    assert set(yaml.safe_load(text)["profiles"]) == {"dev", "admin"}


def test_quiet_keeps_the_comments_of_an_anchored_block(quiet: Path) -> None:
    _declare_on_fr_config(quiet, DECLARED.replace("profiles:", "profiles: &all  # anchored"))
    text, _ = _printed(_scaffold(quiet).output)
    assert "# the operator's comment" in text and "&all  # anchored" in text


def test_quiet_refuses_when_origin_cannot_be_read(quiet: Path) -> None:
    git(quiet, "remote", "set-url", "origin", str(quiet.parent / "gone.git"))
    result = _scaffold(quiet)
    assert result.exit_code == 2
    assert "unreachable" in result.output and "1. Open" not in result.output


@pytest.mark.parametrize(
    ("held", "remedy"),
    [
        (".devcontainer/fr-profiles.yaml", "fr migrate artifacts --yes"),
        (".fr/profiles.yaml", "Propose that file as .fr/profiles.yaml on fr-config"),
    ],
)
def test_quiet_never_drops_the_products_own_declarations(
    quiet: Path, held: str, remedy: str
) -> None:
    old = quiet / held
    old.parent.mkdir()
    old.write_text("schema_version: 2\ndefault: dev\nprofiles:\n  dev: {purpose: w}\n")
    before = old.read_text()
    result = _scaffold(quiet)
    assert result.exit_code == 2 and remedy in result.output
    assert "1. Open" not in result.output and old.read_text() == before


@pytest.mark.parametrize(
    "text",
    [
        DECLARED.replace("schema_version: 3", "schema_version: 9"),
        DECLARED.replace("schema_version: 3", "schema_version: abc"),
        "profiles: {dev: [\n",
        "- dev\n",
        "schema_version: 3\nprofiles: [dev]\n",
        DECLARED + "x: 2026-13-45\n",
        DECLARED.replace("work", "caf\udce9"),
    ],
    ids=["newer", "bad-stamp", "malformed", "list", "list-profiles", "bad-date", "latin-1"],
)
def test_quiet_errors_name_the_branch_file(quiet: Path, text: str) -> None:
    _declare_on_fr_config(quiet, text)
    result = _scaffold(quiet)
    assert result.exit_code == 2, result.output
    assert "origin/fr-config:.fr/profiles.yaml" in result.output
    assert "1. Open" not in result.output


def test_quiet_prints_over_an_existing_devcontainer_without_force(quiet: Path) -> None:
    config = quiet / ".devcontainer" / "admin" / "devcontainer.json"
    config.parent.mkdir(parents=True)
    config.write_text("{}\n")
    result = _scaffold(quiet)
    assert "--force" not in result.output and _printed(result.output)[1]["name"]
    assert config.read_text() == "{}\n"


def test_stealth_scaffold_refuses_before_it_writes(
    tmp_path: Path, stealth_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No fr file reaches a stealth target (R24), so nothing is offered to commit there."""
    target, track = stealth_pair(tmp_path)
    work = (
        HostWorktreeTarget(target)
        .up(profile=None, branch="feat/s", stealth=stealth.parse_ref(f"{track}@main"))
        .worktree
    )
    refs = git(track, "show-ref")

    monkeypatch.chdir(work)

    result = _scaffold(work, "--ops")

    said = " ".join(result.output.split())
    assert result.exit_code == 2, result.output
    assert "not available under placement stealth" in said and "Nothing was written" in said
    assert "devcontainer.json" not in said
    assert not (work / ".devcontainer").exists()
    assert not (work / ".claude").exists()
    assert _host_state() == []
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


@pytest.mark.parametrize("link", [".fr", ".fr/profiles.yaml"])
@pytest.mark.parametrize("exists", [False, True], ids=["target-missing", "target-present"])
def test_repo_scaffold_never_writes_through_a_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, link: str, exists: bool
) -> None:
    """The refusal that guarded quiet also kept a linked `repo` path inside the checkout."""
    repo = make_repo(tmp_path)
    monkeypatch.chdir(repo)
    outside = tmp_path / "outside"
    outside.mkdir()
    held = outside / "profiles.yaml"
    if exists:
        held.write_text(DECLARED)
    (repo / link).parent.mkdir(exist_ok=True)
    (repo / link).symlink_to(outside if link == ".fr" else held)

    result = _scaffold(repo)

    assert result.exit_code == 2 and "symlink" in result.output, result.output
    assert held.exists() is exists and (not exists or held.read_text() == DECLARED)
    assert not (repo / ".devcontainer").exists()
    assert _host_state() == []


def test_an_empty_profiles_key_on_the_branch_gives_the_proposal(quiet: Path) -> None:
    """#2166: an empty key is no profiles, not a file to fix first."""
    _declare_on_fr_config(quiet, "schema_version: 3\n# kept\nprofiles:\n")
    result = _scaffold(quiet)
    assert result.exit_code == 2, result.output
    assert "pull request into fr-config" in " ".join(result.output.split())
    text, _ = _printed(result.output)
    assert list(yaml.safe_load(text)["profiles"]) == ["admin"] and "# kept" in text
