"""Telling a cloud user how to fix the environment (spec 2026-10-07-cloud-triage R23, §H,
decision d11, Test Plan 20)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from fr import cloud
from typer.testing import CliRunner

REMEDY = """\
This is a Claude Code cloud session, and its environment is missing: forge.api: rest, \
the super-fr plugin.
Fix it once for every future session: open the cloud environment menu in the
session's title bar → Edit → Setup script, paste the output of
`fr cloud setup-script`, and start a new session (new sessions run the script;
this one does not). Or create a new environment with that script.
Docs: https://code.claude.com/docs/en/claude-code-on-the-web"""


@pytest.fixture()
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.delenv("FR_FORGE_API", raising=False)
    monkeypatch.delenv(cloud.CLOUD_ENV, raising=False)
    return h


@pytest.fixture()
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    subprocess.run(["git", "init", "-q", str(r)], check=True)
    monkeypatch.chdir(r)
    return r


def _healthy(home: Path, repo: Path) -> None:
    from fr.agents import write_agents

    (home / ".config" / "fr").mkdir(parents=True)
    (home / ".config" / "fr" / "forge.yaml").write_text("api: rest\n")
    plugins = home / ".claude" / "plugins"
    plugins.mkdir(parents=True)
    (plugins / "installed_plugins.json").write_text(
        json.dumps({"version": 2, "plugins": {cloud.PLUGIN_ID: [{"version": "1"}]}})
    )
    write_agents(repo)


def _check(repo: Path, *, latest: str | None = None, rsync: bool = True) -> list[cloud.Check]:
    return cloud.check(
        repo_root=repo,
        latest_release=lambda: latest,
        which=lambda cmd: "/usr/bin/rsync" if rsync else None,
        installed="5.17.1",
    )


# --- detect ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [("true", True), (None, False), ("", False), ("1", False), ("false", False)],
)
def test_detect_is_true_only_with_claude_code_remote_true(
    monkeypatch: pytest.MonkeyPatch, value: str | None, expected: bool
) -> None:
    if value is None:
        monkeypatch.delenv(cloud.CLOUD_ENV, raising=False)
    else:
        monkeypatch.setenv(cloud.CLOUD_ENV, value)
    assert cloud.detect() is expected


# --- check -----------------------------------------------------------------------


def test_every_prerequisite_passes_in_a_healthy_environment(home: Path, repo: Path) -> None:
    _healthy(home, repo)
    checks = _check(repo, latest="v5.17.1")
    assert [c.name for c in checks] == list(cloud.CHECK_NAMES)
    assert all(c.ok for c in checks), [c for c in checks if not c.ok]


def test_forge_api_not_rest_fails(home: Path, repo: Path) -> None:
    _healthy(home, repo)
    (home / ".config" / "fr" / "forge.yaml").write_text("api: graphql\n")
    failed = {c.name: c for c in _check(repo) if not c.ok}
    assert set(failed) == {"forge.api"}
    assert "forge.yaml" in failed["forge.api"].fix


def test_an_unregistered_plugin_fails(home: Path, repo: Path) -> None:
    _healthy(home, repo)
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(
        json.dumps({"version": 2, "plugins": {}})
    )
    assert [c.name for c in _check(repo) if not c.ok] == ["plugin"]
    (home / ".claude" / "plugins" / "installed_plugins.json").unlink()
    assert [c.name for c in _check(repo) if not c.ok] == ["plugin"]


def test_a_missing_or_stale_agents_artifact_fails(home: Path, repo: Path) -> None:
    _healthy(home, repo)
    (repo / ".claude" / "agents" / "fr-phase-executor.md").unlink()
    failed = [c for c in _check(repo) if not c.ok]
    assert [c.name for c in failed] == ["agents"]
    assert "fr init agents" in failed[0].fix

    from fr.agents import canonical_text

    _healthy_agents = repo / ".claude" / "agents"
    (_healthy_agents / "fr-phase-executor.md").write_text(canonical_text("fr-phase-executor"))
    assert [c.name for c in _check(repo) if not c.ok] == ["agents"]


def test_an_fr_older_than_the_latest_release_fails(home: Path, repo: Path) -> None:
    _healthy(home, repo)
    failed = [c for c in _check(repo, latest="v5.18.0") if not c.ok]
    assert [c.name for c in failed] == ["fr"]
    assert "5.17.1" in failed[0].detail and "5.18.0" in failed[0].detail


@pytest.mark.parametrize(
    ("installed", "latest", "ok"),
    [
        ("7.0.0rc7", "v7.0.0", False),  # an RC of the latest final is older than it
        ("7.0.0rc7", "v7.0.0-rc.8", False),
        ("7.0.0rc7", "v7.0.0-rc.7", True),  # the two spellings of one RC
        ("7.0.0rc7", "v6.9.0", True),
        ("7.0.0", "v7.0.0-rc.7", True),
    ],
)
def test_an_rc_install_is_compared_not_waved_through(installed: str, latest: str, ok: bool) -> None:
    """gh#1201: `X.Y.ZrcN` used to parse as None, and None passed the check."""
    assert cloud._check_fr(installed, latest).ok is ok


def test_an_unparseable_installed_version_is_not_ok() -> None:
    assert cloud._check_fr("not-a-version", "v7.0.0").ok is False


def test_an_unknown_latest_release_is_not_a_failure(home: Path, repo: Path) -> None:
    _healthy(home, repo)
    assert all(c.ok for c in _check(repo, latest=None))


def test_absent_rsync_fails(home: Path, repo: Path) -> None:
    _healthy(home, repo)
    assert [c.name for c in _check(repo, rsync=False) if not c.ok] == ["rsync"]


def _methods(
    repo: Path, allowed: list[str], configured: str | None, queue: str | None = None
) -> list[cloud.Check]:
    lines = [f"merge_method: {configured}"] if configured else []
    if queue is not None:
        lines.append(f"queue:\n{queue}")
    if lines:
        (repo / ".fr").mkdir(exist_ok=True)
        (repo / ".fr" / "triage.yaml").write_text("\n".join(lines) + "\n")
    return cloud.check(
        repo_root=repo,
        latest_release=lambda: None,
        which=lambda cmd: "/usr/bin/rsync",
        installed="5.17.1",
        merge_methods=lambda: {"default": "squash", "allowed": allowed},
    )


def test_several_merge_methods_and_none_configured_fails(home: Path, repo: Path) -> None:
    """gh#1100: under `forge.api: rest` the driver sees no default merge method (REST names
    none, even where GraphQL would), so a repo allowing several with no `merge_method`
    refuses every merge. The doctor says so before the first one."""
    _healthy(home, repo)
    failed = [c for c in _methods(repo, ["merge", "squash"], None) if not c.ok]
    assert [c.name for c in failed] == ["merge_method"]
    assert "merge_method" in failed[0].fix and ".fr/triage.yaml" in failed[0].fix


@pytest.mark.parametrize(
    ("allowed", "configured"), [(["merge", "squash"], "squash"), (["squash"], None)]
)
def test_a_configured_or_single_merge_method_passes(
    home: Path, repo: Path, allowed: list[str], configured: str | None
) -> None:
    _healthy(home, repo)
    assert all(c.ok for c in _methods(repo, allowed, configured))


def test_a_configured_merge_method_the_repo_disallows_fails(home: Path, repo: Path) -> None:
    _healthy(home, repo)
    failed = [c for c in _methods(repo, ["merge"], "squash") if not c.ok]
    assert [c.name for c in failed] == ["merge_method"]


@pytest.mark.parametrize("queue", ["  ci: push\n  land: push", "  ci: push"])
def test_a_squash_method_under_a_push_queue_fails_with_the_landing_refusal(
    home: Path, repo: Path, queue: str
) -> None:
    """R5, gh#1705: `land` defaults to push, and GitHub closes a squash-pushed PR unmerged."""
    _healthy(home, repo)
    failed = [c for c in _methods(repo, ["merge", "squash"], "squash", queue) if not c.ok]
    assert [c.name for c in failed] == ["merge_method"]
    assert "unmerged" in failed[0].detail and "queue.land: merge" in failed[0].detail


@pytest.mark.parametrize(
    ("configured", "queue"),
    [("merge", "  ci: push"), ("squash", "  ci: push\n  land: merge"), ("squash", None)],
)
def test_merge_commits_or_a_merge_landing_or_no_queue_block_pass(
    home: Path, repo: Path, configured: str, queue: str | None
) -> None:
    _healthy(home, repo)
    assert all(c.ok for c in _methods(repo, ["merge", "squash"], configured, queue))


def test_unknown_merge_methods_are_not_a_failure(home: Path, repo: Path) -> None:
    _healthy(home, repo)
    checks = cloud.check(
        repo_root=repo, latest_release=lambda: None, which=lambda cmd: "/usr/bin/rsync",
        installed="5.17.1", merge_methods=lambda: None,
    )  # fmt: skip
    assert all(c.ok for c in checks)


# --- remedy_block ------------------------------------------------------------------


def test_the_remedy_block_is_the_spec_text() -> None:
    assert cloud.remedy_block(["forge.api: rest", "the super-fr plugin"]) == REMEDY


def test_remedy_for_is_empty_on_a_host(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(cloud.CLOUD_ENV, raising=False)
    assert cloud.remedy_for(["forge.api: rest"]) == ""
    monkeypatch.setenv(cloud.CLOUD_ENV, "true")
    assert cloud.remedy_for(["forge.api: rest"]) == "\n\n" + cloud.remedy_block(["forge.api: rest"])


# --- the CLI ------------------------------------------------------------------------


def _doctor(monkeypatch: pytest.MonkeyPatch, latest: str | None = "v5.17.1") -> tuple[int, str]:
    from fr.cli import app

    monkeypatch.setattr(cloud, "_latest_release", lambda: latest)
    monkeypatch.setattr(cloud, "_installed_fr", lambda: "5.17.1")
    result = CliRunner().invoke(app, ["cloud", "doctor"])
    return result.exit_code, result.output


def test_doctor_prints_every_check_and_exits_0_when_all_pass(
    home: Path, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _healthy(home, repo)
    monkeypatch.setattr(cloud.shutil, "which", lambda cmd: f"/usr/bin/{cmd}")
    code, out = _doctor(monkeypatch)
    assert code == 0, out
    for name in cloud.CHECK_NAMES:
        assert name in out


def test_doctor_exits_1_naming_each_failure(
    home: Path, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cloud.shutil, "which", lambda cmd: f"/usr/bin/{cmd}")
    code, out = _doctor(monkeypatch)
    assert code == 1, out
    assert "forge.api" in out and "plugin" in out and "agents" in out


def test_doctor_with_repo_checks_that_repo_from_another_directory(
    home: Path, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 2026-12-batch-cloud-worker-adoption R15: the worker runs the doctor from /tmp,
    which the shell guard allows during a pipeline; `--repo` keeps the repo's own checks."""
    from fr.cli import app

    _healthy(home, repo)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    monkeypatch.setattr(cloud.shutil, "which", lambda cmd: f"/usr/bin/{cmd}")
    monkeypatch.setattr(cloud, "_latest_release", lambda: "v5.17.1")
    monkeypatch.setattr(cloud, "_installed_fr", lambda: "5.17.1")
    seen: list[Path | None] = []
    monkeypatch.setattr(cloud, "_merge_methods", lambda root: seen.append(root) or None)
    result = CliRunner().invoke(app, ["cloud", "doctor", "--repo", str(repo)])
    assert result.exit_code == 0, result.output
    assert "ok   agents: both agents at version" in result.output
    assert "ok   merge_method" in result.output
    assert [Path(p).resolve() for p in seen if p is not None] == [repo.resolve()]
    # Without --repo, from elsewhere, both pass unread.
    bare = CliRunner().invoke(app, ["cloud", "doctor"])
    assert "agents: not in a git repository" in bare.output


def test_doctor_with_a_repo_that_is_no_repository_exits_2(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.cli import app

    plain = tmp_path / "plain"
    plain.mkdir()
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ["cloud", "doctor", "--repo", str(plain)])
    assert result.exit_code == 2, result.output
    assert "not a git repository" in result.output


def test_the_setup_script_installs_ssh_keygen_when_it_is_absent() -> None:
    """A worker grant is checked with ssh-keygen (spec R1): openssh-client provides it."""
    body = cloud.setup_script()
    assert "command -v ssh-keygen" in body and "openssh-client" in body


def test_setup_script_prints_the_template(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.cli import app

    result = CliRunner().invoke(app, ["cloud", "setup-script"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert out.startswith("#!/usr/bin/env bash")
    for needle in (
        "rsync",
        "installed_plugins.json",
        "settings.json",
        "derio-net--super-fr",
        "scripts/bootstrap.sh",
        "api: rest",
    ):
        assert needle in out, needle
    here = cloud.repo_root_of()
    assert out == cloud.setup_script(here.name if here is not None else None)
    assert "{source}" not in out and "{for_repo}" not in out


def test_cloud_is_exempt_from_the_migration_gate() -> None:
    from fr.artifacts.trigger import READ_ONLY_COMMANDS

    assert "cloud" in READ_ONLY_COMMANDS


# --- the failures the block explains (P7.T4.S3) ------------------------------------


def _gh_403(monkeypatch: pytest.MonkeyPatch, stderr: str) -> None:
    from fr import gh

    def boom(*args: object, **kwargs: object) -> object:
        raise subprocess.CalledProcessError(1, ["gh"], output="", stderr=stderr)

    monkeypatch.setattr(gh.subprocess, "run", boom)


GRAPHQL_403 = "gh: HTTP 403: Forbidden (https://api.github.com/graphql)"


def test_a_graphql_403_names_the_cloud_items_in_a_cloud_session_only(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p7-r3: the error keeps gh's own text; the block is the CLI boundary's, once."""
    from fr import gh

    _gh_403(monkeypatch, GRAPHQL_403)
    monkeypatch.setenv(cloud.CLOUD_ENV, "true")
    with pytest.raises(gh.GhError) as err:
        gh._run_gh(["issue", "list"])
    assert "cloud session" not in str(err.value)
    assert err.value.cloud_items == (cloud.FORGE_API_ITEM,)
    assert cloud.take_remedy() == cloud.remedy_block([cloud.FORGE_API_ITEM])
    assert cloud.take_remedy() is None, "taken once per process"

    monkeypatch.delenv(cloud.CLOUD_ENV)
    with pytest.raises(gh.GhError) as err:
        gh._run_gh(["issue", "list"])
    assert "cloud session" not in str(err.value)
    assert err.value.cloud_items == ()
    assert cloud.take_remedy() is None


def test_a_403_under_rest_is_not_explained_by_forge_api(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr import gh

    _gh_403(monkeypatch, "HTTP 403")
    monkeypatch.setenv(cloud.CLOUD_ENV, "true")
    monkeypatch.setenv("FR_FORGE_API", "rest")
    with pytest.raises(gh.GhError) as err:
        gh._run_gh(["api", "repos/x/y"])
    assert err.value.cloud_items == ()
    assert cloud.take_remedy() is None


@pytest.mark.parametrize(
    "stderr",
    [
        "GraphQL: Could not resolve to an issue with the number of 403. (repository.issue)",
        "HTTP 4031: weird",
        "HTTP 403: Forbidden (https://api.github.com/repos/x/y/issues)",
    ],
)
def test_a_403_that_is_not_a_graphql_http_403_is_not_explained(
    home: Path, monkeypatch: pytest.MonkeyPatch, stderr: str
) -> None:
    """p7-r4: an issue numbered 403, or a REST 403, is not the proxy refusing GraphQL."""
    from fr import gh

    _gh_403(monkeypatch, stderr)
    monkeypatch.setenv(cloud.CLOUD_ENV, "true")
    monkeypatch.setenv("FR_FORGE_API", "graphql")
    with pytest.raises(gh.GhError) as err:
        gh._run_gh(["issue", "view", "403"])
    assert err.value.cloud_items == ()
    assert cloud.take_remedy() is None


def test_two_graphql_403s_print_the_block_once_after_the_error(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p7-r3: collect joins two repos' 403s into one error; the block follows it once,
    and only on stderr. A host prints none."""
    from fr.cli import app

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(
        '#!/bin/sh\n[ "$1 $2" = "api user" ] && { echo derio-net; exit 0; }\n'
        f"echo '{GRAPHQL_403}' >&2\nexit 1\n"
    )
    (bin_dir / "gh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    monkeypatch.setenv("FR_FORGE_API", "graphql")
    monkeypatch.setenv("FR_SKIP_MIGRATION", "1")
    monkeypatch.setenv(cloud.CLOUD_ENV, "true")
    argv = ["triage", "collect", "--repo", "derio-net/a,derio-net/b", "--dir", str(tmp_path / "s")]

    result = CliRunner().invoke(app, argv)

    assert result.exit_code != 0
    assert "derio-net/a" in result.stderr and "derio-net/b" in result.stderr
    assert result.stderr.count("This is a Claude Code cloud session") == 1
    assert result.stderr.rstrip().endswith(cloud.DOCS_URL)
    assert "cloud session" not in result.stdout

    monkeypatch.delenv(cloud.CLOUD_ENV)
    result = CliRunner().invoke(app, argv)
    assert result.exit_code != 0
    assert "cloud session" not in result.output + result.stderr


def test_the_worker_brief_carries_the_block_in_a_cloud_session_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.triage.batch_dispatch import worker_remedy

    monkeypatch.setenv(cloud.CLOUD_ENV, "true")
    assert worker_remedy() == cloud.remedy_block([cloud.AGENTS_ITEM])
    monkeypatch.delenv(cloud.CLOUD_ENV)
    assert worker_remedy() is None


def test_a_run_from_a_newer_fr_names_the_fr_item_in_a_cloud_session_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """p7-r3: several newer cursors parsed in one command leave one block to print."""
    from fr.run.model import RunStateError, current_run_schema_version, parse_run_state

    newer = f"schema_version: {current_run_schema_version() + 1}\nrun: r\n"
    monkeypatch.setenv(cloud.CLOUD_ENV, "true")
    for _ in range(2):
        with pytest.raises(RunStateError) as err:
            parse_run_state(newer)
        assert "upgrade fr" in str(err.value)
        assert "cloud session" not in str(err.value)
    assert cloud.take_remedy() == cloud.remedy_block([cloud.FR_ITEM])
    assert cloud.take_remedy() is None

    monkeypatch.delenv(cloud.CLOUD_ENV)
    with pytest.raises(RunStateError) as err:
        parse_run_state(newer)
    assert "upgrade fr" in str(err.value)
    assert "cloud session" not in str(err.value)
    assert cloud.take_remedy() is None
