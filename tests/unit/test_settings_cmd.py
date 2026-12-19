"""`fr settings init|show|check` (spec R3)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT, OLD_ARTIFACT_ROOT
from fr.cli import app
from fr.settings.model import SCHEMA_VERSION, SCHEMAS, parse_settings
from typer.testing import CliRunner

from tests.unit.settings_repo import git, land_on_main, make_repo

runner = CliRunner()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = make_repo(tmp_path)
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    return root


def test_init_writes_every_key_commented_out_at_its_default(repo: Path) -> None:
    result = runner.invoke(app, ["settings", "init", "--repo"])
    assert result.exit_code == 0, result.output
    text = (repo / ".fr" / "settings.yaml").read_text()
    live = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    assert live == []
    assert parse_settings(yaml.safe_load(text), source="x") == parse_settings({}, source="x")
    for key in (
        "schema",
        "placement",
        "acceptance",
        "test_plan",
        "gates",
        "labels",
        "comments",
        "issues",
        "pr_body",
        "report_comment",
        "push",
        "pr",
        "history",
        "with_issue",
        "without_issue",
    ):
        assert f"{key}:" in text, key
    assert "Allowed: off, on" in text
    assert "Allowed: full, minimal" in text
    assert "Default:" in text and "Off:" in text


def test_the_commented_file_uncommented_still_parses_to_the_defaults(repo: Path) -> None:
    runner.invoke(app, ["settings", "init", "--repo"])
    text = (repo / ".fr" / "settings.yaml").read_text()
    lines = [
        ln[1:] if ln.startswith("#") and not ln.startswith("##") else ln for ln in text.splitlines()
    ]
    assert parse_settings(yaml.safe_load("\n".join(lines)), source="x") == parse_settings(
        {"schema": SCHEMA_VERSION}, source="x"
    )


def test_the_disabled_list_uncommented_parses_back_to_an_empty_list(repo: Path) -> None:
    """A list default renders as a YAML flow list (spec 2026-11-28-alacarte-settings R6)."""
    runner.invoke(app, ["settings", "init", "--repo"])
    text = (repo / ".fr" / "settings.yaml").read_text()
    (line,) = [ln for ln in text.splitlines() if ln.lstrip("#").strip().startswith("disabled:")]
    assert yaml.safe_load(line.lstrip("#")) == {"disabled": []}
    assert f"#schema: {SCHEMA_VERSION}" in text
    assert ", ".join(map(str, SCHEMAS)) in text


def test_init_repo_does_not_commit_and_refuses_to_overwrite(repo: Path) -> None:
    before = git(repo, "rev-parse", "HEAD")
    assert runner.invoke(app, ["settings", "init", "--repo"]).exit_code == 0
    again = runner.invoke(app, ["settings", "init", "--repo"])
    assert again.exit_code == 2
    assert "--force" in again.output
    forced = runner.invoke(app, ["settings", "init", "--repo", "--force"])
    assert forced.exit_code == 0
    assert git(repo, "rev-parse", "HEAD") == before
    assert git(repo.parent / "origin.git", "branch", "--list").strip() == "* main"


def test_init_defaults_to_quiet_with_origin_and_lists_the_missing_setup(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr import _hosts, hostclient

    from tests.unit.fakes import FakeGhClient

    monkeypatch.setattr("fr.placement.stealth.is_local", lambda _: False)
    monkeypatch.setattr(_hosts, "origin_slug", lambda _: "example/work")
    monkeypatch.setattr(hostclient, "client_for", lambda _: FakeGhClient())
    # This file is unrelated even though it lives under .fr.
    (repo / ".fr").mkdir()
    (repo / ".fr" / "isolation-allow").write_text("data/**\n")
    (repo / ".fr" / "extra.yaml").write_text("example: true\n")
    git(repo, "add", ".fr")
    git(repo, "commit", "-qm", "unrelated product files")
    git(repo, "push", "-q", "origin", "main")
    git(repo, "switch", "-qc", "feature")
    feature_only = repo / ARTIFACT_ROOT / "specs" / "draft.md"
    feature_only.parent.mkdir(parents=True)
    feature_only.write_text("# Unpublished draft\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "draft on another branch")
    before = git(repo, "rev-parse", "HEAD")
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0, (result.output, result.exception)
    origin = repo.parent / "origin.git"
    text = git(origin, "show", "fr-config:.fr/settings.yaml")
    assert parse_settings(yaml.safe_load(text), source="fr-config").placement == "quiet"
    assert git(origin, "rev-parse", "--verify", "refs/heads/fr").strip()
    rule, optional = [line for line in result.output.splitlines() if "setup-config-app.sh" in line]
    assert "fr-config" in rule and "missing" in rule and "--rules-only" in rule
    assert "optional" in optional.lower() and "--key" in optional
    assert git(repo, "rev-parse", "HEAD") == before and not git(repo, "status", "--porcelain")
    assert not (repo / ".fr" / "settings.yaml").exists()


def test_init_degrades_to_unknown_when_the_forge_cannot_check_setup(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr import _hosts, hostclient
    from fr.config.app import WORKFLOW_PATH
    from fr.gh import GhError

    from tests.unit.fakes import FakeGhClient

    class UnavailableForge(FakeGhClient):
        def repo_variable(self, repo: str, name: str) -> str | None:
            raise GhError("offline")

    path = repo / WORKFLOW_PATH
    path.parent.mkdir(parents=True)
    path.write_text("# existing app workflow\n")
    git(repo, "add", WORKFLOW_PATH)
    git(repo, "commit", "-qm", "app workflow")
    git(repo, "push", "-q", "origin", "main")
    client = UnavailableForge()
    client.branch_rule_replies = {("example/work", "fr-config"): GhError("offline")}
    monkeypatch.setattr("fr.placement.stealth.is_local", lambda _: False)
    monkeypatch.setattr(_hosts, "origin_slug", lambda _: "example/work")
    monkeypatch.setattr(hostclient, "client_for", lambda _: client)
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0, (result.output, result.exception)
    lines = [line for line in result.output.splitlines() if "setup-config-app.sh" in line]
    assert len(lines) == 2 and all(
        "could not verify" in line.lower() and "--check" in line for line in lines
    )


def test_init_survives_malformed_app_reply(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr import _hosts, hostclient
    from fr.config.app import WORKFLOW_PATH
    from fr.real_ghrestclient import RealGhRestClient

    path = repo / WORKFLOW_PATH
    path.parent.mkdir(parents=True)
    path.write_text("name: configure\n")
    git(repo, "add", WORKFLOW_PATH)
    git(repo, "commit", "-qm", "workflow")
    git(repo, "push", "-q", "origin", "main")

    def reply(argv: list[str]) -> str:
        return "[]" if "rules/branches" in argv[-1] else "<bad response>"

    # The fixture's origin is a local path; stand in a forge repository for it.
    monkeypatch.setattr("fr.placement.stealth.is_local", lambda _: False)
    monkeypatch.setattr(_hosts, "origin_slug", lambda _: "example/work")
    monkeypatch.setattr(hostclient, "client_for", lambda _: RealGhRestClient(run=reply))
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0 and "now quiet" in result.output, result.exception
    assert "Could not verify the optional configuration app" in result.output
    assert "<bad response>" not in result.output


@pytest.mark.parametrize("where", ["client", "variable"])
def test_a_crash_in_setup_discovery_still_reports_the_published_switch(
    repo: Path, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    from fr import _hosts, hostclient
    from fr.config.app import WORKFLOW_PATH

    from tests.unit.fakes import FakeGhClient

    # The app workflow on the default branch makes init ask for the app's variable.
    path = repo / WORKFLOW_PATH
    path.parent.mkdir(parents=True)
    path.write_text("name: configure\n")
    git(repo, "add", WORKFLOW_PATH)
    git(repo, "commit", "-qm", "workflow")
    git(repo, "push", "-q", "origin", "main")

    class Missing(FakeGhClient):
        def repo_variable(self, repo: str, name: str) -> str | None:
            raise FileNotFoundError("gh")

    def client(_: Path) -> FakeGhClient:
        if where == "client":
            raise FileNotFoundError("gh")
        return Missing()

    monkeypatch.setattr("fr.placement.stealth.is_local", lambda _: False)
    monkeypatch.setattr(_hosts, "origin_slug", lambda _: "example/work")
    monkeypatch.setattr(hostclient, "client_for", client)
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0, (result.output, result.exception)
    origin = repo.parent / "origin.git"
    for branch in ("fr-config", "fr"):
        sha = git(origin, "rev-parse", branch).strip()
        assert sha[:12] in result.output, (branch, result.output)
    assert "now quiet" in result.output and "Could not verify" in result.output


@pytest.mark.parametrize("after", ["confirmed", "unreadable"])
def test_a_lost_push_reply_is_reconciled_with_origin(
    repo: Path, monkeypatch: pytest.MonkeyPatch, after: str
) -> None:
    import subprocess

    run = subprocess.run

    def lose_reply(argv, *args, **kwargs):  # type: ignore[no-untyped-def]
        if argv[:2] == ["git", "ls-remote"] and after == "unreadable" and "HEAD" not in argv:
            return subprocess.CompletedProcess(argv, 128, "", "connection reset")
        done = run(argv, *args, **kwargs)
        if argv[:2] == ["git", "push"] and "--atomic" in argv and done.returncode == 0:
            raise subprocess.TimeoutExpired(argv, 30)
        return done

    monkeypatch.setattr(subprocess, "run", lose_reply)
    result = runner.invoke(app, ["settings", "init"])
    origin = repo.parent / "origin.git"
    out = " ".join(result.output.split())
    assert "neither was created" not in out
    shas = [git(origin, "rev-parse", b).strip()[:12] for b in ("fr-config", "fr")]
    if after == "confirmed":
        assert result.exit_code == 0 and "now quiet" in out, out
        assert all(sha in out for sha in shas)
    else:
        assert result.exit_code == 2 and "ls-remote" in out, out
        assert git(repo, "rev-parse", "fr-config").strip()[:12] == shas[0]


@pytest.mark.parametrize("undo_fails", [False, True])
def test_a_concurrent_creator_keeps_both_remote_refs_and_local_undo_is_checked(
    repo: Path, monkeypatch: pytest.MonkeyPatch, undo_fails: bool
) -> None:
    import subprocess

    from fr.settings import initialize

    origin = repo.parent / "origin.git"
    winner = git(origin, "rev-parse", "main").strip()
    run = subprocess.run

    def race(argv, *args, **kwargs):  # type: ignore[no-untyped-def]
        if argv[:2] == ["git", "push"] and "--atomic" in argv:
            for branch in ("fr-config", "fr"):
                git(origin, "update-ref", f"refs/heads/{branch}", winner)
        return run(argv, *args, **kwargs)

    real = initialize.git_answer

    def update(root: Path, *args: str):  # type: ignore[no-untyped-def]
        if undo_fails and args[:3] == ("update-ref", "-d", "refs/heads/fr-config"):
            return subprocess.CompletedProcess(args, 1, "", "locked")
        return real(root, *args)

    monkeypatch.setattr(subprocess, "run", race)
    monkeypatch.setattr(initialize, "git_answer", update)
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2, result.output
    for branch in ("fr-config", "fr"):
        assert git(origin, "rev-parse", branch).strip() == winner
    assert not git(repo, "branch", "--list", "fr").strip()
    if undo_fails:
        assert git(repo, "branch", "--list", "fr-config").strip()
        assert "could not remove local" in result.output and "refs/heads/fr-config" in result.output
    else:
        assert not git(repo, "branch", "--list", "fr-config").strip()
        assert "other than" in result.output


@pytest.mark.parametrize("branch", ["fr", "fr-config"])
def test_failed_tracking_update_says_the_switch_is_live_and_how_to_fetch_it(
    repo: Path, monkeypatch: pytest.MonkeyPatch, branch: str
) -> None:
    import subprocess

    from fr.settings import initialize

    real = initialize.git_answer

    def update(root: Path, *args: str):  # type: ignore[no-untyped-def]
        if args[:2] == ("update-ref", f"refs/remotes/origin/{branch}"):
            return subprocess.CompletedProcess(args, 1, "", "locked")
        return real(root, *args)

    monkeypatch.setattr(initialize, "git_answer", update)
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2
    assert "now quiet" in result.output and "git fetch origin" in result.output
    assert f"refs/remotes/origin/{branch}" in result.output
    for ref in ("fr-config", "fr"):
        assert git(repo.parent / "origin.git", "rev-parse", ref) == git(repo, "rev-parse", ref)


@pytest.mark.parametrize(
    "where", ["client", "rules", "missing-reader", "unsupported", "404", "malformed"]
)
def test_unknown_rule_reports_a_safe_cause_not_missing(
    repo: Path, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    from fr import _hosts, hostclient
    from fr.gh import GhError
    from fr.ghclient import UnsupportedForgeOperation
    from fr.settings import SettingsError

    detail = "service unavailable at /private/example-one token=private-value"

    class Reader:
        def branch_rules(self, **kwargs: str) -> object:
            if where == "unsupported":
                raise UnsupportedForgeOperation("branch_rules", "example")
            if where == "malformed":
                return [{"bad": True}]
            raise GhError("HTTP 404" if where == "404" else detail)

    def client(_: Path) -> object:
        if where == "client":
            raise SettingsError(detail)
        return object() if where == "missing-reader" else Reader()

    monkeypatch.setattr("fr.placement.stealth.is_local", lambda _: False)
    monkeypatch.setattr(_hosts, "origin_slug", lambda _: "example-one/work")
    monkeypatch.setattr(hostclient, "client_for", client)
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0, (result.output, result.exception)
    assert (
        "Could not verify the fr-config rule" in result.output
        and "rule missing" not in result.output
    )
    if where in {"client", "rules"}:
        assert "service unavailable" in result.output
        assert "/private" not in result.output and "private-value" not in result.output


def test_a_rule_the_forge_will_not_enforce_says_why(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr import _hosts, hostclient
    from fr.config import protection
    from fr.config.protection import NotEnforced

    from tests.unit.fakes import FakeGhClient

    why = "GitHub does not enforce rulesets on this private repository's plan"
    monkeypatch.setattr("fr.placement.stealth.is_local", lambda _: False)
    monkeypatch.setattr(_hosts, "origin_slug", lambda _: "example/work")
    monkeypatch.setattr(hostclient, "client_for", lambda _: FakeGhClient())
    monkeypatch.setattr(
        protection, "branch_protection", lambda *_: NotEnforced("example/work", "fr-config", why)
    )
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0, (result.output, result.exception)
    assert why in result.output


def test_an_empty_origin_says_push_first_or_repo(repo: Path) -> None:
    empty = repo.parent / "empty.git"
    git(repo.parent, "init", "-q", "--bare", str(empty))
    git(repo, "remote", "set-url", "origin", str(empty))
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2
    out = " ".join(result.output.split())
    assert "no commits" in out and "push" in out.lower() and "--repo" in out


def test_a_push_rewrite_names_the_way_forward(repo: Path) -> None:
    other = repo.parent / "other.git"
    git(repo.parent, "clone", "-q", "--bare", str(repo.parent / "origin.git"), str(other))
    git(repo, "config", f"url.{other}.pushInsteadOf", str(repo.parent / "origin.git"))
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2
    out = " ".join(result.output.split())
    assert "pushInsteadOf" in out and "--quiet" in out and "--repo" in out


@pytest.mark.parametrize("relative", [True, False])
def test_local_origin_does_not_name_a_forge_repo(
    repo: Path, monkeypatch: pytest.MonkeyPatch, relative: bool
) -> None:
    from fr import hostclient

    origin = repo.parent / "origin.git"
    git(repo, "remote", "set-url", "origin", "../origin.git" if relative else origin.as_uri())
    monkeypatch.setattr(hostclient, "client_for", lambda _: pytest.fail("not a forge"))
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0 and "now quiet" in result.output, result.exception
    assert str(origin.parent) not in result.output and "../origin" not in result.output


def test_init_without_origin_writes_repo_settings_and_says_why(repo: Path) -> None:
    git(repo, "remote", "remove", "origin")
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0, result.output
    assert "no `origin`" in result.output
    assert (repo / ".fr" / "settings.yaml").is_file()
    assert not git(repo, "branch", "--list", "fr", "fr-config")


@pytest.mark.parametrize(
    "rel",
    [
        f"{ARTIFACT_ROOT}/plans/example.md",
        f"{OLD_ARTIFACT_ROOT}/archived-plans/example.md",
        "docs/acceptance/features/example.yaml",
        ".fr/settings.yaml",
        ".fr/ci.yaml",
        ".fr/workflows/example.yaml",
        ".devcontainer/fr-profiles.yaml",
        f"{OLD_ARTIFACT_ROOT}/workflows/example.yaml",
    ],
)
def test_init_refuses_artifacts_or_carried_config_on_origins_default(
    repo: Path, monkeypatch: pytest.MonkeyPatch, rel: str
) -> None:
    from fr.commands import settings_cmd

    # The default branch moved on origin while our checked-out feature and remote-tracking ref
    # stayed behind. Neither stale copy can establish that origin is fresh.
    origin = repo.parent / "origin.git"
    other = repo.parent / "other"
    git(repo, "switch", "-qc", "feature")
    git(repo.parent, "clone", "-q", str(origin), str(other))
    old = git(repo, "rev-parse", "origin/main")
    path = other / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# existing\n")
    git(other, "add", rel)
    git(other, "commit", "-qm", "existing inputs")
    git(other, "push", "-q", "origin", "main")
    assert git(repo, "rev-parse", "origin/main") == old

    def unexpected_prompt() -> None:
        pytest.fail("init asked for environments despite existing inputs")

    monkeypatch.setattr(settings_cmd, "_ask_environments", unexpected_prompt)
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2, result.output
    assert rel in result.output and "fr placement move --to quiet" in result.output
    assert not git(origin, "branch", "--list", "fr", "fr-config")
    assert not git(repo, "status", "--porcelain")
    assert not git(repo, "branch", "--list", "fr", "fr-config")


def test_init_refuses_unpublished_product_settings_even_with_force(repo: Path) -> None:
    (repo / ".fr").mkdir()
    path = repo / ".fr" / "settings.yaml"
    path.write_text("git:\n  push: ask\n")
    for args in ([], ["--force"]):
        result = runner.invoke(app, ["settings", "init", *args])
        assert result.exit_code == 2, result.output
    assert path.read_text() == "git:\n  push: ask\n"
    assert not git(repo.parent / "origin.git", "branch", "--list", "fr", "fr-config")


def test_init_ignores_local_git_replace_refs_when_checking_origin(repo: Path) -> None:
    clean = git(repo, "rev-parse", "HEAD").strip()
    land_on_main(repo, "git:\n  push: ask\n")
    default = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "switch", "-qc", "feature", clean)
    git(repo, "replace", default, clean)
    assert not (repo / ".fr" / "settings.yaml").exists()
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2 and ".fr/settings.yaml" in result.output
    assert "fr placement move --to quiet" in result.output
    assert not git(repo.parent / "origin.git", "branch", "--list", "fr", "fr-config")


def test_init_rechecks_origins_default_after_the_environment_prompt(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import settings_cmd

    def change_default() -> None:
        git(repo, "commit", "-qm", "advance during prompt", "--allow-empty")
        git(repo, "push", "-q", "origin", "main")

    monkeypatch.setattr(settings_cmd, "_ask_environments", change_default)
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2 and "origin's default branch moved" in result.output
    assert not git(repo.parent / "origin.git", "branch", "--list", "fr", "fr-config")


@pytest.mark.parametrize("mode", ["split", "multiple", "changed"])
def test_init_refuses_another_push_destination(
    repo: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    from fr.commands import settings_cmd

    origin, other = repo.parent / "origin.git", repo.parent / "other.git"
    git(repo, "clone", "-q", "--bare", str(origin), str(other))
    if mode == "changed":

        def change() -> None:
            git(repo, "remote", "set-url", "origin", str(other))

        monkeypatch.setattr(settings_cmd, "_ask_environments", change)
    else:
        if mode == "multiple":
            git(repo, "remote", "set-url", "--push", "origin", str(origin))
        git(repo, "remote", "set-url", "--push", "--add", "origin", str(other))
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2 and "origin" in result.output
    for target in (origin, other, repo):
        assert not git(target, "branch", "--list", "fr", "fr-config")


@pytest.mark.parametrize("branch", ["fr", "fr-config"])
def test_init_refuses_new_local_branch_after_prompt(
    repo: Path, monkeypatch: pytest.MonkeyPatch, branch: str
) -> None:
    from fr.commands import settings_cmd

    def change() -> None:
        git(repo, "branch", branch, "HEAD")

    monkeypatch.setattr(settings_cmd, "_ask_environments", change)
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2 and branch in result.output
    assert git(repo, "rev-parse", branch) == git(repo, "rev-parse", "HEAD")
    assert not git(repo.parent / "origin.git", "branch", "--list", "fr", "fr-config")


@pytest.mark.parametrize("branch", ["fr", "fr-config"])
def test_init_never_leaves_a_partial_switch_on_ref_namespace_conflict(
    repo: Path, branch: str
) -> None:
    git(repo, "push", "-q", "origin", f"HEAD:refs/heads/{branch}/topic")
    origin = repo.parent / "origin.git"
    before = git(origin, "show-ref")
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2 and branch in result.output
    assert git(origin, "show-ref") == before
    assert not git(repo, "branch", "--list", "fr", "fr-config")


def test_init_refuses_when_origin_default_is_unreadable(repo: Path) -> None:
    origin = repo.parent / "origin.git"
    git(origin, "symbolic-ref", "HEAD", "refs/heads/not-pushed")
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2 and "origin" in result.output and "default branch" in result.output
    assert not (repo / ".fr" / "settings.yaml").exists()
    assert not git(origin, "branch", "--list", "fr", "fr-config")


@pytest.mark.parametrize("branches", [("fr-config",), ("fr",), ("fr", "fr-config")])
def test_init_leaves_an_existing_or_partial_switch_unchanged(
    repo: Path, branches: tuple[str, ...]
) -> None:
    origin = repo.parent / "origin.git"
    for branch in branches:
        git(repo, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    # No local branch of either name was created by these pushes.
    before = git(origin, "for-each-ref", "--format=%(refname) %(objectname)")
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2 and "origin already has" in result.output
    assert git(origin, "for-each-ref", "--format=%(refname) %(objectname)") == before
    assert not (repo / ".fr" / "settings.yaml").exists()


@pytest.mark.parametrize("flags", [("--repo", "--quiet"), ("--repo", "--stealth", "track@main")])
def test_init_placement_options_are_mutually_exclusive(repo: Path, flags: tuple[str, ...]) -> None:
    result = runner.invoke(app, ["settings", "init", *flags])
    assert result.exit_code == 2 and "--repo" in result.output
    assert not (repo / ".fr" / "settings.yaml").exists()
    assert not git(repo.parent / "origin.git", "branch", "--list", "fr", "fr-config")


def test_show_prints_key_value_source(repo: Path) -> None:
    land_on_main(repo, "git:\n  push: ask\n")
    result = runner.invoke(app, ["settings", "show"])
    assert result.exit_code == 0, result.output
    row = next(ln for ln in result.output.splitlines() if "git.push" in ln)
    assert "ask" in row and "repo" in row
    row = next(ln for ln in result.output.splitlines() if "git.pr " in ln or "git.pr\t" in ln)
    assert "default" in row


def test_show_json(repo: Path) -> None:
    land_on_main(repo, "git:\n  push: ask\n")
    result = runner.invoke(app, ["settings", "show", "--json"])
    data = json.loads(result.output)
    assert data["git.push"] == {"value": "ask", "source": "repo"}
    assert data["forge.labels"] == {"value": "on", "source": "default"}


def test_show_notes_a_pending_edit(repo: Path) -> None:
    (repo / ".fr").mkdir()
    (repo / ".fr" / "settings.yaml").write_text("git:\n  push: ask\n")
    result = runner.invoke(app, ["settings", "show"])
    assert "no effect until it lands" in result.output.replace("\n", " ")


def test_show_refuses_a_bad_file(repo: Path) -> None:
    land_on_main(repo, "forge:\n  nope: on\n")
    result = runner.invoke(app, ["settings", "show"])
    assert result.exit_code == 2
    assert "forge.nope" in result.output


def test_check_exits_0_when_coherent_and_2_listing_problems(repo: Path) -> None:
    assert runner.invoke(app, ["settings", "check"]).exit_code == 0
    land_on_main(repo, "forge:\n  comments: off\n  report_comment: on\n")
    result = runner.invoke(app, ["settings", "check"])
    assert result.exit_code == 2
    assert "report_comment" in result.output


def test_check_refuses_stealth_in_repo_settings(repo: Path) -> None:
    land_on_main(repo, "placement: stealth\n")
    result = runner.invoke(app, ["settings", "check"])
    assert result.exit_code == 2
    assert "chosen per run" in " ".join(result.output.split())


def test_settings_is_read_only_for_the_migration_gate() -> None:
    from fr.artifacts import trigger

    assert "settings" in trigger.READ_ONLY_COMMANDS


def test_show_does_not_truncate_long_values(repo: Path) -> None:
    long = "{type}(" + "{scope}" * 12 + "): {summary} (#{issue})"
    land_on_main(repo, f"git:\n  commit:\n    with_issue: '{long}'\n")
    result = runner.invoke(app, ["settings", "show"])
    assert result.exit_code == 0, result.output
    assert long in result.output.replace("\n", "")


def test_show_names_the_policy_source(repo: Path) -> None:
    result = runner.invoke(app, ["settings", "show"])
    assert result.exit_code == 0, result.output
    assert "policy source: remote (refs/remotes/origin/main)" in result.output


def test_init_at_a_terminal_asks_for_the_environments(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """gates-and-queue R36b: fr has no default list, so a terminal is asked."""
    from fr.commands import settings_cmd

    monkeypatch.setattr(settings_cmd, "_at_terminal", lambda: True)
    result = runner.invoke(app, ["settings", "init", "--repo"], input="staging, prod\ny\nn\n")
    assert result.exit_code == 0, result.output
    text = (repo / ".fr" / "settings.yaml").read_text()
    s = parse_settings(yaml.safe_load(text), source="x")
    assert s.schema_ == SCHEMA_VERSION and s.final_envs() == {"staging": True, "prod": False}


def test_init_at_a_terminal_with_no_environment_writes_no_list(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import settings_cmd

    monkeypatch.setattr(settings_cmd, "_at_terminal", lambda: True)
    result = runner.invoke(app, ["settings", "init", "--repo"], input="\n")
    assert result.exit_code == 0, result.output
    text = (repo / ".fr" / "settings.yaml").read_text()
    assert parse_settings(yaml.safe_load(text), source="x").final_envs() is None


def test_init_refuses_a_bad_environment_name_at_the_terminal(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import settings_cmd

    monkeypatch.setattr(settings_cmd, "_at_terminal", lambda: True)
    result = runner.invoke(app, ["settings", "init"], input="Prod!\n")
    assert result.exit_code == 2 and "Prod!" in result.output
    assert not git(repo.parent / "origin.git", "branch", "--list", "fr", "fr-config")


def test_init_off_a_terminal_asks_nothing(repo: Path) -> None:
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 0 and "nvironments" not in result.output


def test_init_refuses_a_name_answered_twice_and_writes_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p8-r3: the answers are checked as the file they make before anything is written."""
    from fr.commands import settings_cmd

    monkeypatch.setattr(settings_cmd, "_at_terminal", lambda: True)
    result = runner.invoke(app, ["settings", "init", "--repo"], input="prod, prod\ny\ny\n")
    assert result.exit_code == 2 and "prod" in result.output and "twice" in result.output
    assert not (repo / ".fr" / "settings.yaml").exists()


def test_init_quiet_refuses_a_name_answered_twice_and_pushes_nothing(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import settings_cmd

    monkeypatch.setattr(settings_cmd, "_at_terminal", lambda: True)
    result = runner.invoke(app, ["settings", "init", "--quiet"], input="qa, qa\n")
    assert result.exit_code == 2 and "twice" in result.output
    assert git(tmp_path / "origin.git", "branch", "--list", "fr-config", "fr").strip() == ""


def test_init_quiet_refuses_an_existing_switch_before_asking(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import settings_cmd

    from tests.unit.test_placement_quiet import push_config_branch, push_fr_branch

    asked: list[str] = []
    monkeypatch.setattr(settings_cmd, "_at_terminal", lambda: True)
    monkeypatch.setattr(settings_cmd, "_ask_environments", lambda: asked.append("x"))
    push_config_branch(repo, "placement: quiet\n")
    push_fr_branch(repo, "placement: quiet\n")
    result = runner.invoke(app, ["settings", "init", "--quiet"])
    assert result.exit_code == 2 and "fr-config" in result.output
    assert asked == []


def test_init_writes_the_environments_mapping_that_settings_reads(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import settings_cmd

    monkeypatch.setattr(settings_cmd, "_at_terminal", lambda: True)
    result = runner.invoke(app, ["settings", "init"], input="staging, prod\ny\nn\n")
    assert result.exit_code == 0, result.output
    text = git(repo.parent / "origin.git", "show", "fr-config:.fr/settings.yaml")
    assert parse_settings(yaml.safe_load(text), source="fr-config").final_envs() == {
        "staging": True,
        "prod": False,
    }


def test_init_checks_the_rendered_file_itself_for_a_repeated_name(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p8-r3: YAML keeps the last of two equal keys without a word, so the written file is
    read back with the strict loader, whatever the asking let through."""
    from fr.commands import settings_cmd

    monkeypatch.setattr(settings_cmd, "_ask_environments", lambda: [("qa", True), ("qa", False)])
    result = runner.invoke(app, ["settings", "init"])
    assert result.exit_code == 2 and "qa" in result.output
    assert not git(repo.parent / "origin.git", "branch", "--list", "fr", "fr-config")
