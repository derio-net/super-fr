"""`scripts/workflows/fr-config-change.yml`: the workflow that opens a configuration
change's pull request as the configuration app (spec 2026-12-09-quiet-cutover R21-R23).

It runs with the app's token, so what these tests pin is what it must never do: run or
check out anything from the proposal branch, interpolate an input into a shell, widen the
token, or use an action by a movable tag. Its validation and tree steps are executed here
against throwaway repositories; its network steps are read, never run.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "scripts" / "workflows" / "fr-config-change.yml"
INSTALLED = REPO / ".github" / "workflows" / "fr-config-change.yml"
SHA = re.compile(r"^[^@\s]+@[0-9a-f]{40}( #.*)?$")
GOOD = "fr-config-proposal/settings-0123456789"


def _workflow() -> dict[Any, Any]:
    data = yaml.safe_load(SOURCE.read_text())
    assert isinstance(data, dict)
    return data


def _steps() -> list[dict[str, Any]]:
    jobs = _workflow()["jobs"]
    assert len(jobs) == 1
    (job,) = jobs.values()
    return list(job["steps"])


def _step(step_id: str) -> dict[str, Any]:
    (found,) = [s for s in _steps() if s.get("id") == step_id]
    return found


def _run(step_id: str, env: dict[str, str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-eo", "pipefail", "-c", _step(step_id)["run"]],
        cwd=cwd,
        env={"PATH": os.environ["PATH"], "HOME": str(cwd), **env},
        capture_output=True,
        text=True,
        check=False,
    )


def _git(cwd: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }
    done = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def test_its_only_trigger_is_a_dispatch_with_the_proposal_and_its_commit() -> None:
    data = _workflow()
    on = data.get("on", data.get(True))
    assert list(on) == ["workflow_dispatch"]
    inputs = on["workflow_dispatch"]["inputs"]
    assert list(inputs) == ["proposal", "commit"]
    assert all(i["required"] is True for i in inputs.values())


def test_the_workflow_token_holds_no_permission() -> None:
    data = _workflow()
    assert data["permissions"] == {}
    (job,) = data["jobs"].values()
    assert job.get("permissions", {}) == {}  # the app's token does the writing, nothing else


def test_every_action_is_pinned_by_full_sha() -> None:
    used = [s["uses"] for s in _steps() if "uses" in s]
    assert used, "the token step is an action"
    for uses in used:
        assert SHA.match(uses), uses


def test_the_token_step_is_the_app_token_for_this_repository_only() -> None:
    (token,) = [
        s for s in _steps() if str(s.get("uses", "")).startswith("actions/create-github-app-token@")
    ]
    with_ = token["with"]
    assert with_["repositories"] == "${{ github.event.repository.name }}"
    assert with_["owner"] == "${{ github.repository_owner }}"
    assert {k: v for k, v in with_.items() if k.startswith("permission-")} == {
        "permission-contents": "write",
        "permission-pull-requests": "write",
    }
    assert with_["app-id"] == "${{ vars.FR_CONFIG_APP_ID }}"
    assert with_["private-key"] == "${{ secrets.FR_CONFIG_APP_KEY }}"


def test_no_step_checks_out_a_ref_or_runs_a_file_of_the_proposal() -> None:
    forbidden = (
        "git checkout", "git switch", "git worktree", "git restore", "git merge ",
        "git rebase", "git cherry-pick", "git reset", "git read-tree", "git archive",
        "actions/checkout", "source ", "bash <(", "sh -c", "eval ", "uv ", "python", "npm ",
        "make ", "./", "xargs",
    )  # fmt: skip
    for step in _steps():
        assert "actions/checkout" not in str(step.get("uses", "")), step
        run = str(step.get("run", ""))
        for word in forbidden:
            assert word not in run, (step.get("id"), word)
        assert "working-directory" not in step


def test_no_run_body_interpolates_an_expression() -> None:
    for step in _steps():
        assert "${{" not in str(step.get("run", "")), step.get("id")
    # an input reaches a script only as an environment variable
    (validate,) = [s for s in _steps() if s.get("id") == "validate"]
    assert validate["env"]["PROPOSAL"] == "${{ inputs.proposal }}"
    assert validate["env"]["COMMIT"] == "${{ inputs.commit }}"
    others = yaml.safe_dump([s for s in _steps() if s.get("id") != "validate"])
    assert "inputs.proposal" not in others and "inputs.commit" not in others


def test_the_steps_run_in_the_order_that_keeps_the_token_away_from_unchecked_input() -> None:
    ids = [s.get("id") for s in _steps()]
    assert ids == [
        "validate",
        "app",
        "identity",
        "fetch",
        "tree",
        "commit",
        "push",
        "pr",
        "cleanup",
    ]


def test_it_runs_only_from_the_default_branch() -> None:
    (job,) = _workflow()["jobs"].values()
    assert (
        job["if"]
        == "github.ref == format('refs/heads/{0}', github.event.repository.default_branch)"
    )


def test_it_pushes_the_change_branch_opens_the_pr_into_fr_config_and_deletes_the_proposal() -> None:
    assert re.search(r"refs/heads/fr-config-change/\$\{SUFFIX\}", _step("push")["run"])
    pr = _step("pr")["run"]
    assert "--base fr-config" in pr and "--head" in pr and "gh pr create" in pr
    assert re.search(r"--delete|:refs/heads/\$\{PROPOSAL\}", _step("cleanup")["run"])
    assert re.search(r"commit-tree .*-p .*fr-config", _step("commit")["run"])


@pytest.mark.parametrize(
    "value",
    [
        "fr-config-proposal/",
        "fr-config-proposal/Settings-0123456789",
        "fr-config-proposal/settings_0123456789",
        "fr-config-proposal/settings-0123456789/x",
        "fr-config-proposal/../main",
        "fr-config-proposal/settings-0123456789\nx",
        "fr-config-proposal/settings-012345678",
        "fr-config-proposal/settings-0123456789 ",
        "fr-config-proposal/$(id)-0123456789",
        "fr-config-change/settings-0123456789",
        "main",
        "refs/heads/fr-config-proposal/settings-0123456789",
        "-fr-config-proposal/settings-0123456789",
        "",
    ],
)
def test_the_validation_refuses_a_malformed_proposal(value: str, tmp_path: Path) -> None:
    out = tmp_path / "out"
    env = {"PROPOSAL": value, "COMMIT": "a" * 40, "GITHUB_OUTPUT": str(out)}
    done = _run("validate", env, tmp_path)
    assert done.returncode != 0, done.stdout
    assert not out.exists() or out.read_text() == ""


@pytest.mark.parametrize(
    "commit", ["", "a" * 39, "a" * 41, "A" * 40, "HEAD", "main", "a" * 39 + "\n", "--" + "a" * 38]
)
def test_the_validation_refuses_a_commit_that_is_not_a_full_sha(
    commit: str, tmp_path: Path
) -> None:
    env = {"PROPOSAL": GOOD, "COMMIT": commit, "GITHUB_OUTPUT": str(tmp_path / "out")}
    assert _run("validate", env, tmp_path).returncode != 0


def test_the_validation_accepts_fr_s_own_names_and_hands_on_the_suffix(tmp_path: Path) -> None:
    out = tmp_path / "out"
    env = {"PROPOSAL": GOOD, "COMMIT": "a" * 40, "GITHUB_OUTPUT": str(out)}
    done = _run("validate", env, tmp_path)
    assert done.returncode == 0, done.stderr
    assert out.read_text() == f"suffix=settings-0123456789\ncommit={'a' * 40}\n"


def _clone_with_proposal(tmp_path: Path, files: dict[str, str], *, advance: bool = False) -> Path:
    """The state the `fetch` step leaves in `$RUNNER_TEMP/cfg`: fr-config's tip and the
    proposal as remote-tracking refs of a repository the test made itself."""
    cfg = tmp_path / "runner" / "cfg"
    cfg.mkdir(parents=True)
    _git(cfg, "init", "-q", "-b", "scratch")
    (cfg / ".fr").mkdir()
    (cfg / ".fr" / "settings.yaml").write_text("base\n")
    (cfg / ".fr" / "models.yaml").write_text("m1\n")
    _git(cfg, "add", "-A")
    _git(cfg, "commit", "-q", "-m", "base")
    base = _git(cfg, "rev-parse", "HEAD")
    for rel, text in files.items():
        path = cfg / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if text == "@symlink":
            path.symlink_to("/etc/passwd")
        else:
            path.write_text(text)
    _git(cfg, "add", "-A", "-f")
    _git(cfg, "commit", "-q", "-m", "chore(fr): change settings\n\nbody line")
    _git(cfg, "update-ref", "refs/remotes/origin/proposal", "HEAD")
    tip = base
    if advance:  # fr-config moved on after the proposal was cut
        _git(cfg, "checkout", "-q", base)
        (cfg / ".fr" / "models.yaml").write_text("m2\n")
        _git(cfg, "commit", "-q", "-am", "models moved")
        tip = _git(cfg, "rev-parse", "HEAD")
    _git(cfg, "update-ref", "refs/remotes/origin/fr-config", tip)
    return cfg


def _env(tmp_path: Path) -> dict[str, str]:
    cfg = tmp_path / "runner" / "cfg"
    return {
        "COMMIT": _git(cfg, "rev-parse", "refs/remotes/origin/proposal"),
        "RUNNER_TEMP": str(tmp_path / "runner"),
        "GITHUB_OUTPUT": str(tmp_path / "out"),
        "SUFFIX": "settings-0123456789",
        "AUTHOR_NAME": "fr-config[bot]",
        "AUTHOR_EMAIL": "1+fr-config[bot]@users.noreply.example.invalid",
    }


def test_a_proposal_branch_that_moved_off_the_named_commit_is_refused(tmp_path: Path) -> None:
    """Finding p6-sec-1: the workflow copies the commit fr named, never whatever the branch
    holds when it runs (someone may have pushed to it in between)."""
    cfg = _clone_with_proposal(tmp_path, {".fr/settings.yaml": "new\n"})
    env = _env(tmp_path)
    (cfg / ".fr" / "models.yaml").write_text("evil\n")
    _git(cfg, "commit", "-q", "-am", "pushed after fr dispatched")
    _git(cfg, "update-ref", "refs/remotes/origin/proposal", "HEAD")
    for step in ("tree", "commit"):
        done = _run(step, env, tmp_path)
        assert done.returncode != 0 and "named" in done.stderr + done.stdout, step


def test_a_tree_inside_dot_fr_is_accepted(tmp_path: Path) -> None:
    _clone_with_proposal(tmp_path, {".fr/settings.yaml": "new\n", "t/.fr/x.yaml": "x\n"})
    done = _run("tree", _env(tmp_path), tmp_path)
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize(
    "files",
    [
        {".github/workflows/x.yml": "on: push\n"},
        {"scripts/run.sh": "id\n"},
        {".fr/../x": "x\n"} if False else {"README.md": "x\n"},
        {".github/.fr/x": "x\n"},
        {".fr/link": "@symlink"},
        {"x/.git/config": "x\n"} if False else {"hooks/pre-commit": "x\n"},
    ],
)
def test_a_tree_holding_a_path_outside_dot_fr_or_a_link_is_refused(
    tmp_path: Path, files: dict[str, str]
) -> None:
    _clone_with_proposal(tmp_path, files)
    done = _run("tree", _env(tmp_path), tmp_path)
    assert done.returncode != 0 and "outside" in done.stderr + done.stdout


def test_the_commit_has_the_proposals_tree_and_the_configuration_tip_as_its_parent(
    tmp_path: Path,
) -> None:
    cfg = _clone_with_proposal(tmp_path, {".fr/settings.yaml": "new\n"})
    env = _env(tmp_path)
    done = _run("commit", env, tmp_path)
    assert done.returncode == 0, done.stderr
    commit = (tmp_path / "out").read_text().strip().removeprefix("commit=")
    assert _git(cfg, "rev-parse", f"{commit}^") == _git(
        cfg, "rev-parse", "origin/fr-config" if False else "refs/remotes/origin/fr-config"
    )
    assert _git(cfg, "rev-parse", f"{commit}^{{tree}}") == _git(
        cfg, "rev-parse", "refs/remotes/origin/proposal^{tree}"
    )
    assert _git(cfg, "log", "-1", "--format=%an", commit) == "fr-config[bot]"
    assert _git(cfg, "log", "-1", "--format=%s", commit) == "chore(fr): change settings"


def test_a_configuration_branch_that_moved_keeps_its_own_change(tmp_path: Path) -> None:
    cfg = _clone_with_proposal(tmp_path, {".fr/settings.yaml": "new\n"}, advance=True)
    done = _run("commit", _env(tmp_path), tmp_path)
    assert done.returncode == 0, done.stderr
    commit = (tmp_path / "out").read_text().strip().removeprefix("commit=")
    assert _git(cfg, "show", f"{commit}:.fr/settings.yaml") == "new"
    assert _git(cfg, "show", f"{commit}:.fr/models.yaml") == "m2"  # not reverted to the proposal's


def test_the_installed_copy_equals_the_source_and_is_outside_the_budget_watch() -> None:
    assert INSTALLED.read_bytes() == SOURCE.read_bytes()
    budget = yaml.safe_load((REPO / ".github" / "ci-budget.yaml").read_text())
    assert budget["workflows"]["fr-config-change.yml"] == {"exclude": True}
