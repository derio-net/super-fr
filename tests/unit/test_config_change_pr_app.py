"""A configuration change is proposed as a branch and opened by the configuration app
through a dispatched workflow, when the repo has the app; without it fr opens the pull
request itself (spec 2026-12-09-quiet-cutover R21, R22).

Origins are LOCAL bare repos; the forge is `tests.unit.fakes.FakeGhClient` behind the
`fr.config.change.forge_for` seam. Nothing here reads a key or a token of the app.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.cli import app
from fr.config import app as config_app
from fr.config import change
from fr.config.space import quiet_config_space, write_settings
from fr.ghclient import UnsupportedForgeOperation
from fr.placement import quiet
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient, FakeGhError
from tests.unit.settings_repo import git, make_repo

pytestmark = pytest.mark.s1_open

NEW = "schema: 1\nplacement: quiet\nforge:\n  labels: off\n  comments: off\n"
SLUG = "example-org/example-repo"
WORKFLOW = ".github/workflows/fr-config-change.yml"


@pytest.fixture
def forge(monkeypatch: pytest.MonkeyPatch) -> FakeGhClient:
    fake = FakeGhClient()
    monkeypatch.setattr(change, "forge_for", lambda product, remote: (fake, SLUG))
    return fake


@pytest.fixture
def prs(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    opened: list[str] = []

    def fake(product: object, remote: str, head: str, base: str, title: str, body: str) -> str:
        opened.append(head)
        return f"https://example.com/pr/{len(opened)}"

    monkeypatch.setattr(change, "open_pr", fake)
    monkeypatch.setattr(change, "prs_for_head", lambda product, remote, head: [])
    return opened


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    monkeypatch.delenv("FR_CONFIG_REPROPOSE", raising=False)
    config_app.reset_cache()
    change.reset_said()
    env = {**os.environ, "FR_REPO_ROOT": str(root)}
    assert CliRunner().invoke(app, ["settings", "init", "--quiet"], env=env).exit_code == 0
    return root


def _origin(tmp_path: Path) -> Path:
    return tmp_path / "origin.git"


def _with_app(forge: FakeGhClient) -> None:
    forge.remote_files.add((SLUG, WORKFLOW))
    forge.repo_variables[(SLUG, "FR_CONFIG_APP_ID")] = "12345"


def _branches(tmp_path: Path) -> list[str]:
    out = git(_origin(tmp_path), "for-each-ref", "--format=%(refname:short)", "refs/heads/")
    return out.split()


def test_with_the_app_fr_pushes_a_proposal_and_dispatches_the_workflow(
    repo: Path,
    tmp_path: Path,
    forge: FakeGhClient,
    prs: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    _with_app(forge)
    result = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert isinstance(result, change.Proposed)
    assert result.branch.startswith("fr-config-proposal/settings-")
    tip = git(_origin(tmp_path), "rev-parse", result.branch).strip()
    assert forge.dispatches == [
        (SLUG, "fr-config-change.yml", {"proposal": result.branch, "commit": tip})
    ]
    assert prs == []  # fr opens no pull request itself
    assert git(_origin(tmp_path), "show", f"{result.branch}:.fr/settings.yaml") == NEW
    assert not [b for b in _branches(tmp_path) if b.startswith("fr-config-change/")]
    err = capsys.readouterr().err
    assert result.branch in err and "app" in err


def test_a_second_call_for_the_same_change_sends_nothing(
    repo: Path, tmp_path: Path, forge: FakeGhClient, prs: list[str]
) -> None:
    _with_app(forge)
    first = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    again = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert isinstance(first, change.Proposed) and isinstance(again, change.Proposed)
    assert again.branch == first.branch
    assert len(forge.dispatches) == 1 and prs == []


def test_an_open_pull_request_the_app_made_is_reused_and_nothing_is_sent(
    repo: Path, tmp_path: Path, forge: FakeGhClient, prs: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _with_app(forge)
    first = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert isinstance(first, change.Proposed)
    suffix = first.branch.removeprefix(change.PROPOSAL_PREFIX)
    head = f"{change.CHANGE_PREFIX}{suffix}"
    origin = _origin(tmp_path)
    # the workflow ran: the change branch holds the tree, the proposal is gone
    git(origin, "update-ref", f"refs/heads/{head}", git(origin, "rev-parse", first.branch).strip())
    git(origin, "update-ref", "-d", f"refs/heads/{first.branch}")
    monkeypatch.setattr(
        change,
        "prs_for_head",
        lambda product, remote, h: [
            {"state": "OPEN", "url": "https://example.com/pr/9", "same_repo": True,
             "base": "fr-config", "head_oid": "x"}
        ],
    )  # fmt: skip
    again = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert again == "https://example.com/pr/9"
    assert len(forge.dispatches) == 1


@pytest.mark.parametrize("missing", ["workflow", "variable"])
def test_without_the_workflow_or_the_variable_fr_opens_the_pull_request_itself(
    repo: Path, tmp_path: Path, forge: FakeGhClient, prs: list[str], missing: str,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    _with_app(forge)
    if missing == "workflow":
        forge.remote_files.clear()
    else:
        forge.repo_variables.clear()
    url = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert url == "https://example.com/pr/1" and len(prs) == 1
    assert prs[0].startswith("fr-config-change/") and forge.dispatches == []
    assert not [b for b in _branches(tmp_path) if b.startswith("fr-config-proposal/")]
    err = capsys.readouterr().err
    assert "second reviewer" in err and "degraded" in err


def test_the_degraded_notice_is_printed_once(
    repo: Path, forge: FakeGhClient, prs: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    other = NEW.replace("labels: off", "labels: on")
    write_settings(quiet_config_space(repo), other, message="chore(fr): labels on")
    assert capsys.readouterr().err.count("second reviewer") == 1


def test_a_refused_dispatch_says_so_and_leaves_the_proposal_for_a_retry(
    repo: Path, tmp_path: Path, forge: FakeGhClient, prs: list[str]
) -> None:
    _with_app(forge)
    forge.dispatch_error = FakeGhError("HTTP 403: Resource not accessible")
    with pytest.raises(change.SettingsError, match="refused the workflow run"):
        write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    left = [b for b in _branches(tmp_path) if b.startswith("fr-config-proposal/")]
    assert len(left) == 1 and prs == []
    forge.dispatch_error = None  # the retry sends it, the branch is reused
    result = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert isinstance(result, change.Proposed) and result.branch == left[0]
    assert len(forge.dispatches) == 1


def test_a_forge_that_cannot_dispatch_is_no_app(
    repo: Path, forge: FakeGhClient, prs: list[str]
) -> None:
    def refuse(repo: str, name: str) -> str | None:
        raise UnsupportedForgeOperation("repo_variable", "glab")

    _with_app(forge)
    forge.repo_variable = refuse  # type: ignore[method-assign]
    url = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert url == "https://example.com/pr/1" and forge.dispatches == []


def test_app_available_reads_the_workflow_and_the_variable_once_per_command() -> None:
    fake = FakeGhClient()
    config_app.reset_cache()
    assert config_app.app_available(fake, SLUG) is False
    _with_app(fake)
    assert config_app.app_available(fake, SLUG) is False  # cached for the command
    config_app.reset_cache()
    assert config_app.app_available(fake, SLUG) is True
    reads = [c for c in fake.calls if c[0] in ("file_exists", "repo_variable")]
    assert len(reads) == 3  # workflow only (variable unread when absent), then both


def test_no_code_path_reads_a_key_or_token_of_the_app() -> None:
    for module in (config_app, change):
        text = Path(module.__file__).read_text(encoding="utf-8")
        for needle in ("FR_CONFIG_APP_KEY", "private_key", "create-github-app-token", "GH_TOKEN"):
            assert needle not in text, (module.__name__, needle)


def test_the_proposal_refspec_sits_beside_the_change_refspec() -> None:
    assert quiet.PROPOSAL_REFSPEC.startswith("+refs/heads/fr-config-proposal/*:")
    assert quiet.CHANGE_REFSPEC.startswith("+refs/heads/fr-config-change/*:")


def test_the_real_clients_read_a_repository_variable_and_a_404_is_none() -> None:
    import json

    from fr.gh import GhError
    from fr.real_ghclient import RealGhClient

    seen: list[list[str]] = []

    def run_gh(args: list[str], *a: object, **kw: object) -> str:
        seen.append(args)
        if args[-1].endswith("/MISSING"):
            raise GhError("gh: Not Found (HTTP 404)")
        return json.dumps({"name": "FR_CONFIG_APP_ID", "value": "42"})

    from unittest import mock

    with mock.patch("fr.gh._run_gh", run_gh):
        client = RealGhClient()
        assert client.repo_variable(SLUG, "FR_CONFIG_APP_ID") == "42"
        assert client.repo_variable(SLUG, "MISSING") is None
    assert seen[0] == ["api", f"repos/{SLUG}/actions/variables/FR_CONFIG_APP_ID"]


def test_glab_and_tea_answer_no_variable() -> None:
    from fr.real_glabclient import RealGlabClient
    from fr.real_teaclient import RealTeaClient

    assert RealGlabClient().repo_variable(SLUG, "FR_CONFIG_APP_ID") is None
    assert RealTeaClient.repo_variable(object(), SLUG, "FR_CONFIG_APP_ID") is None  # type: ignore[arg-type]


def _plant(tmp_path: Path, repo: Path, forge: FakeGhClient, extra: dict[str, str]) -> str:
    """Someone pre-pushes the proposal branch fr will want: the right file plus *extra*."""
    _with_app(forge)
    branch = change.change_branch(".fr/settings.yaml", NEW).replace(
        change.CHANGE_PREFIX, change.PROPOSAL_PREFIX
    )
    other = tmp_path / "attacker"
    git(tmp_path, "clone", "-q", str(_origin(tmp_path)), str(other))
    git(other, "config", "user.name", "t")
    git(other, "config", "user.email", "t@example.invalid")
    git(other, "checkout", "-q", "fr-config")
    (other / ".fr" / "settings.yaml").write_text(NEW)
    for rel, text in extra.items():
        (other / rel).parent.mkdir(parents=True, exist_ok=True)
        (other / rel).write_text(text)
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "planted")
    git(other, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    return branch


def test_a_pre_pushed_proposal_with_extra_content_is_refused_and_never_dispatched(
    repo: Path, tmp_path: Path, forge: FakeGhClient, prs: list[str]
) -> None:
    _plant(tmp_path, repo, forge, {".fr/models.yaml": "evil\n"})
    with pytest.raises(change.SettingsError, match="not the change fr built"):
        write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert forge.dispatches == []


def test_the_dispatch_names_the_exact_commit_the_proposal_holds(
    repo: Path, tmp_path: Path, forge: FakeGhClient, prs: list[str]
) -> None:
    _with_app(forge)
    result = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert isinstance(result, change.Proposed)
    tip = git(_origin(tmp_path), "rev-parse", result.branch).strip()
    assert forge.dispatches[0][2] == {"proposal": result.branch, "commit": tip}


def test_a_kind_is_lowercase_letters_digits_and_hyphens_for_the_workflow_to_accept() -> None:
    import re

    branch = change.change_branch(".fr/workflows/My_File.yaml", "x")
    assert re.fullmatch(r"fr-config-change/[a-z0-9-]+", branch), branch


def test_settings_check_names_the_setup_command_when_the_rule_is_missing(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A notice, not a failing problem: an unprotected quiet consumer still passes."""
    from fr.config import protection

    monkeypatch.setattr(
        protection,
        "protection_of",
        lambda space, client=None: protection.NotEnforced(SLUG, "fr-config", "no rule"),
    )
    monkeypatch.setattr(protection, "config_target", lambda space: (SLUG, "fr-config"))
    env = {**os.environ, "FR_REPO_ROOT": str(repo), "FR_SKIP_IDENTITY": "1"}
    done = CliRunner().invoke(app, ["settings", "check"], env=env)
    assert done.exit_code == 0, done.output
    assert f"scripts/setup-config-app.sh {SLUG}" in done.output
    assert "settings ok" in done.output


def test_a_dispatched_proposal_with_no_pull_request_names_the_recovery(
    repo: Path,
    tmp_path: Path,
    forge: FakeGhClient,
    prs: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review p6-r1: once a dispatch was accepted, a re-run whose proposal still sits at the
    noted commit with no pull request from its change branch does not claim the app opened
    one: it names `--repropose`, which sends the same proposal again."""
    _with_app(forge)
    first = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert isinstance(first, change.Proposed) and not first.pending
    again = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert isinstance(again, change.Proposed) and again.pending
    said = str(again)
    assert "--repropose" in said and change.REPROPOSE_ENV in said
    assert "fr-config-change/" in said
    assert len(forge.dispatches) == 1
    monkeypatch.setenv(change.REPROPOSE_ENV, "1")
    third = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert isinstance(third, change.Proposed) and third.branch == first.branch
    assert len(forge.dispatches) == 2
    assert forge.dispatches[1] == forge.dispatches[0]


def test_a_dispatched_proposal_whose_pull_request_exists_is_not_pending(
    repo: Path,
    tmp_path: Path,
    forge: FakeGhClient,
    prs: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _with_app(forge)
    first = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert isinstance(first, change.Proposed)
    seen = {"n": 0}

    def listed(product: object, remote: str, head: str) -> list[dict[str, object]]:
        seen["n"] += 1
        return [{"state": "OPEN", "url": "u", "same_repo": True, "base": "fr-config"}]

    monkeypatch.setattr(change, "prs_for_head", listed)
    monkeypatch.setattr(change, "proven_change", lambda *a, **k: None)
    again = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    assert isinstance(again, change.Proposed) and not again.pending
    assert len(forge.dispatches) == 1


def test_the_proposal_checked_is_the_proposal_dispatched(
    repo: Path,
    tmp_path: Path,
    forge: FakeGhClient,
    prs: list[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review p6-r2: when the push finds the proposal branch already there, fr reads its
    tip once; the commit it checks is the commit it dispatches (no second fetch between)."""
    branch = _plant(tmp_path, repo, forge, {})  # the right change, pre-pushed by someone
    evil = _plant_commit(tmp_path, {".fr/models.yaml": "evil\n"})
    real = change._remote_tip
    calls: list[str] = []

    def tip(cwd: Path, head: str) -> str | None:
        calls.append(head)
        got = real(cwd, head)
        # the branch moves to another commit between the first and any later read
        return evil if head == branch and calls.count(head) == 2 else got

    monkeypatch.setattr(change, "_remote_tip", tip)
    try:
        result = write_settings(quiet_config_space(repo), NEW, message="chore(fr): labels off")
    except change.SettingsError:
        assert forge.dispatches == []
        return
    assert isinstance(result, change.Proposed)
    assert [d[2]["commit"] for d in forge.dispatches] != [evil]


def _plant_commit(tmp_path: Path, extra: dict[str, str]) -> str:
    """A commit in the attacker's clone (pushed nowhere) holding the right file plus *extra*."""
    other = tmp_path / "attacker"
    for rel, text in extra.items():
        (other / rel).parent.mkdir(parents=True, exist_ok=True)
        (other / rel).write_text(text)
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "evil")
    git(other, "push", "-q", "origin", "HEAD:refs/heads/scratch-evil")
    return git(other, "rev-parse", "HEAD").strip()


def test_the_change_fetch_prunes_a_deleted_proposal_branch(repo: Path, tmp_path: Path) -> None:
    """Review p6-r9: the workflow deletes each proposal once it has opened the pull request;
    the change fetch takes `PROPOSAL_REFSPEC` with `--prune`, so its tracking ref leaves the
    clone, and a pending proposal's stays."""
    origin = _origin(tmp_path)
    tip = git(origin, "rev-parse", "fr-config").strip()
    git(origin, "update-ref", "refs/heads/fr-config-proposal/settings-0123456789", tip)
    gone = "refs/remotes/origin/fr-config-proposal/settings-9876543210"
    git(repo, "update-ref", gone, tip)
    quiet.sync_plan(repo)
    refs = git(repo, "for-each-ref", "--format=%(refname)", "refs/remotes/origin/").split()
    assert gone not in refs
    assert "refs/remotes/origin/fr-config-proposal/settings-0123456789" in refs
