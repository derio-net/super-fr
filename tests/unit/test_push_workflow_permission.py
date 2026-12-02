"""`fr push` names GitHub's workflow-permission refusal and its fix (spec
2026-12-02-consumer-ci-pin R11).

A migration or a repin commits under `.github/workflows/`; GitHub refuses that push from
an OAuth token without the `workflow` scope, or an app token without workflows
permission. git's stderr is driven through `fr.git_policy.push.run_git`, the one runner
`fr push` uses, against a real clone of a real local bare origin.
"""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
from fr.cli import app
from fr.git_policy import push as push_mod
from fr.git_policy.push import workflow_permission_hint
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo

BRANCH = "feat/x"
OAUTH = (
    "To https://github.com/example-org/demo.git\n"
    " ! [remote rejected] feat/x -> feat/x (refusing to allow an OAuth App to create or "
    "update workflow `.github/workflows/acceptance-report.yml` without `workflow` scope)\n"
    "error: failed to push some refs to 'https://github.com/example-org/demo.git'"
)
APP = (
    " ! [remote rejected] feat/x -> feat/x (refusing to allow a GitHub App to create or "
    "update workflow `.github/workflows/acceptance-report.yml` without `workflows` permission)"
)
OTHER = " ! [rejected] feat/x -> feat/x (non-fast-forward)"


@pytest.mark.parametrize("stderr", [OAUTH, APP, OAUTH.upper()])
def test_the_hint_names_the_cause_and_the_fix(stderr: str) -> None:
    hint = workflow_permission_hint(stderr)
    assert hint is not None
    assert "this branch changes a workflow file" in hint
    assert "gh auth refresh -s workflow" in hint
    assert "workflows permission" in hint


@pytest.mark.parametrize(
    "stderr",
    [
        OTHER,
        "",
        "fatal: unable to access remote",
        # p2-r5: an unrelated refusal on a branch whose name says workflow
        " ! [remote rejected] feat/workflow -> feat/workflow (refusing to allow a push "
        "to a protected branch)",
    ],
)
def test_any_other_failure_has_no_hint(stderr: str) -> None:
    assert workflow_permission_hint(stderr) is None


def _refusing_push(monkeypatch: pytest.MonkeyPatch, stderr: str) -> None:
    real = push_mod.run_git

    def runner(
        cwd: Path,
        args: Sequence[str],
        env: dict[str, str] | None = None,
        stdin: str | None = None,
    ):
        if list(args)[:1] == ["push"]:
            return subprocess.CompletedProcess(["git", *args], 1, "", stderr)
        return real(cwd, args, env, stdin)

    monkeypatch.setattr(push_mod, "run_git", runner)


def _push(tmp_path: Path):
    repo = make_repo(tmp_path)
    git(repo, "switch", "-q", "-c", BRANCH)
    (repo / "a").write_text("a\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat(x): a")
    return CliRunner().invoke(app, ["push"], env={"FR_REPO_ROOT": str(repo)})


def test_fr_push_names_the_workflow_permission_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _refusing_push(monkeypatch, OAUTH)
    result = _push(tmp_path)
    assert result.exit_code == 2, result.output
    flat = " ".join(result.output.split())
    assert "this branch changes a workflow file" in flat
    assert "gh auth refresh -s workflow" in flat


def test_fr_push_prints_no_hint_for_another_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _refusing_push(monkeypatch, OTHER)
    result = _push(tmp_path)
    assert result.exit_code == 2, result.output
    assert "workflow" not in result.output
