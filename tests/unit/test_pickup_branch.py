"""`fr pickup --branch <b>` — spec 2026-09-28-closeout-always §D.

A third `fr pickup` mode, mutually exclusive with `<plan-dir> --phase N` and
`--run <id>`: given a branch name (no run cursor required), it prints the
same close-out brief `--run` prints for a finished run, minus the run-only
extras (PR/spec/plan lines, the Test Plan line). Under `repo` it lists the out-of-scope
findings of the branch's runs that this checkout holds.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from fr.cli import app
from typer.testing import CliRunner

from tests.fixture_loader import unit_fixture
from tests.unit.review_flows import git, held

FIXTURE = unit_fixture("v2_plan_minimal")

runner = CliRunner()

GIT = ["git", "-c", "user.email=t@example.com", "-c", "user.name=t"]


def _invoke(repo: Path, argv: list[str]):
    env = {**os.environ, "FR_REPO_ROOT": str(repo)}
    return runner.invoke(app, argv, env=env)


def _repo_with_branch(tmp_path: Path, branch: str) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run([*GIT, "init", "-q", "-b", "main", str(repo)], check=True)
    (repo / "README.md").write_text("x\n")
    subprocess.run([*GIT, "-C", str(repo), "add", "-A"], check=True)
    subprocess.run([*GIT, "-C", str(repo), "commit", "-q", "-m", "init"], check=True)
    subprocess.run([*GIT, "-C", str(repo), "branch", branch], check=True)
    return repo


def test_pickup_branch_prints_the_brief_with_no_run_cursor(tmp_path: Path) -> None:
    repo = _repo_with_branch(tmp_path, "feat/x")

    result = _invoke(repo, ["pickup", "--branch", "feat/x"])

    assert result.exit_code == 0, result.output
    out = result.output
    assert "branch: feat/x" in out
    assert str(repo.resolve()) in out
    i_verify = out.index("fr isolation verify-merge --branch feat/x")
    i_stop = out.index("STOP", i_verify)
    # closeout-across-release R5: the housekeeping workspace comes up right after STOP.
    i_up = out.index("fr isolation up --branch chore/closeout-feat-x", i_stop)
    i_status = out.index("fr status", i_up)
    i_archive = out.index("fr archive --branch feat/x", i_status)
    i_commit = out.index(
        "git add -A && git commit -m 'chore: close out feat/x' "
        "&& git push -u origin chore/closeout-feat-x",
        i_archive,
    )
    i_down = out.index("fr isolation down --branch feat/x", i_commit)
    assert i_verify < i_stop < i_up < i_status < i_archive < i_commit < i_down
    # Branch mode never prints run-only content.
    assert "PR:" not in out
    assert "spec:" not in out
    assert "Test Plan" not in out


@pytest.mark.parametrize("cursor", ["there", "damaged", "of another branch", "not pulled"])
def test_pickup_branch_names_the_findings_of_the_branchs_run(
    tmp_path: Path, monkeypatch, cursor: str
) -> None:
    """A debug fix hands off this brief: under `repo` a finding the operator marked, or the
    reviewer called out of scope, is filed only when `--issues` names it."""
    from fr.run.model import run_path

    flow = held("debug", tmp_path, monkeypatch)
    flow.review("reviewer-1", f"{flow.first} | out | the log is noisy")
    out = flow.resolve(findings=((flow.first, "out", "out-of-scope"),))
    assert out.exit_code == 0, out.output
    path = run_path(flow.repo, flow.run)
    if cursor == "damaged":
        path.write_text(path.read_text() + "steps: [\n")
    elif cursor == "of another branch":
        path.write_text(path.read_text().replace("\nbranch: b\n", "\nbranch: other\n"))
        git(flow.repo, "commit", "-qam", "chore: another branch's", "--no-verify")
    elif cursor == "not pulled":
        path.unlink()

    out = flow.cli("pickup", "--branch", "b")

    assert out.exit_code == 0, out.output
    named = f"fr archive --branch b --issues debug/bug/{flow.first} "
    assert (named in out.output) is (cursor == "there"), out.output
    assert (f"WARNING: run {flow.run}" in out.output) is (cursor == "damaged"), out.output
    assert ("pull the default branch" in out.output) is (cursor == "not pulled"), out.output


def test_pickup_branch_refuses_an_unresolvable_branch(tmp_path: Path) -> None:
    repo = _repo_with_branch(tmp_path, "feat/x")

    result = _invoke(repo, ["pickup", "--branch", "does-not-exist"])

    assert result.exit_code == 2
    output = " ".join((result.output or "").split()) + " ".join((result.stderr or "").split())
    assert "does-not-exist" in output


def test_pickup_branch_names_the_remote_ambiguity_instead_of_claiming_origin(
    tmp_path: Path,
) -> None:
    """Two remotes, neither `origin`: fr cannot tell which remote-tracking ref
    to consult, so the refusal says why rather than claiming it checked a
    nonexistent `origin/<b>` (review p4-r1)."""
    repo = _repo_with_branch(tmp_path, "feat/x")
    for name in ("upstream", "fork"):
        subprocess.run(
            [*GIT, "-C", str(repo), "remote", "add", name, f"https://example.invalid/{name}.git"],
            check=True,
        )

    result = _invoke(repo, ["pickup", "--branch", "gone"])

    assert result.exit_code == 2
    output = " ".join((result.output or "").split()) + " ".join((result.stderr or "").split())
    assert "origin/gone" not in output
    assert "remote" in output and "gone" in output


def test_pickup_branch_refuses_combination_with_plan_dir(tmp_path: Path) -> None:
    repo = _repo_with_branch(tmp_path, "feat/x")

    result = _invoke(repo, ["pickup", str(FIXTURE), "--branch", "feat/x"])

    assert result.exit_code == 2


def test_pickup_branch_refuses_combination_with_phase(tmp_path: Path) -> None:
    repo = _repo_with_branch(tmp_path, "feat/x")

    result = _invoke(repo, ["pickup", "--branch", "feat/x", "--phase", "1"])

    assert result.exit_code == 2


def test_pickup_branch_refuses_combination_with_run(tmp_path: Path) -> None:
    repo = _repo_with_branch(tmp_path, "feat/x")

    result = _invoke(repo, ["pickup", "--branch", "feat/x", "--run", "r1"])

    assert result.exit_code == 2


def test_pickup_phase_mode_still_works_with_no_branch_flag(tmp_path: Path) -> None:
    result = _invoke(tmp_path, ["pickup", str(FIXTURE), "--phase", "1"])

    assert result.exit_code == 0, result.output
    assert "Phase 1/1" in result.output
