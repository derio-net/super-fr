"""The ops gate on a self-hosted forge, and what its commands say when they cannot act
(gh#2094, gh#1899, gh#2195, gh#2204)."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any

import pytest
from fr import glab as _glab
from fr import hostclient
from fr.cli import app
from fr.commands import ops_cmd, ops_gate_cmd, tester_cmd
from fr.ops import profile as ops_profile
from fr.ops.gate import Gate
from fr.real_ghclient import RealGhClient
from fr.real_glabclient import RealGlabClient
from fr.run.model import RunState, StepRecord
from typer.testing import CliRunner

from tests.unit.config_paths import profiles_file
from tests.unit.test_ops_cli import PLAN_REL, _git, _repo
from tests.unit.test_ops_devops_brief import _run as _planned
from tests.unit.test_ops_gate_cmd import _with_run
from tests.unit.test_ops_run_source import _commit

runner = CliRunner()
HOST = "gitlab.example.invalid"
SLUG = "group/sub/project"
MR = "projects/group%2Fsub%2Fproject/merge_requests/5"
HEAD = "a" * 40


def _mr(**over: Any) -> dict[str, Any]:
    return {
        "iid": 5, "state": "opened", "draft": True, "sha": HEAD, "source_branch": "feat/x",
        "target_branch": "main", "source_project_id": 7, "target_project_id": 7,
        "has_conflicts": False, "merge_status": "can_be_merged",
        "detailed_merge_status": "draft_status", "merge_commit_sha": None,
        "squash_commit_sha": None, "title": "Draft: t", "description": "b",
        "labels": ["gate:ops-pre"], **over,
    }  # fmt: skip


@pytest.fixture
def gitlab_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, list[list[str]]]:
    """A checkout of a nested project on a self-hosted GitLab, with a delivered run; every
    `gh` call fails the test, and `glab` answers one merge request."""
    root = _repo(tmp_path / "r")
    _with_run(root, pr=f"https://{HOST}/{SLUG}/-/merge_requests/5")
    _git(root, "remote", "add", "origin", f"git@{HOST}:{SLUG}.git")
    file = profiles_file(root)
    file.write_text(f"forge:\n  type: gitlab\n  host: {HOST}\n" + file.read_text())
    config = tmp_path / "glab-config"
    config.mkdir()
    (config / "config.yml").write_text(f"hosts:\n    {HOST}: {{}}\n")
    monkeypatch.setenv("GLAB_CONFIG_DIR", str(config))
    monkeypatch.setenv("FR_TESTER_GATE_DIR", str(tmp_path / "tester-state"))
    calls: list[list[str]] = []

    def glab(args: list[str], *, host: str | None = None, **_: object) -> str:
        assert host == HOST
        calls.append(args)
        assert args == ["api", MR], args
        return json.dumps(_mr())

    def no_gh(*a: object, **k: object) -> str:
        raise AssertionError(f"gh was called for a GitLab repo: {a}")

    monkeypatch.setattr(_glab, "_run_glab", glab)
    monkeypatch.setattr("fr.gh._run_gh", no_gh)
    monkeypatch.setattr(ops_gate_cmd, "_interactive", lambda: True)
    monkeypatch.setattr(tester_cmd, "_interactive", lambda: True)
    monkeypatch.chdir(root)
    return root, calls


# ------------------------------------------------------------- gh#2094: the client


def test_the_preview_reads_a_self_hosted_merge_request(
    gitlab_repo: tuple[Path, list[list[str]]],
) -> None:
    result = runner.invoke(app, ["ops", "gate", "--run", "run-1"])
    assert result.exit_code == 0, result.output
    assert f"PR #5 of {SLUG}" in result.output and "nothing done" in result.output
    assert gitlab_repo[1] and all(c == ["api", MR] for c in gitlab_repo[1])


@pytest.mark.parametrize("group", ["ops", "tester"])
def test_acting_is_refused_before_anything_runs_naming_what_the_forge_lacks(
    gitlab_repo: tuple[Path, list[list[str]]], monkeypatch: pytest.MonkeyPatch, group: str
) -> None:
    ran: list[object] = []
    monkeypatch.setattr("fr.triage.gitseam.run_this_fr", lambda *a, **k: ran.append(a))
    result = runner.invoke(app, [group, "gate", "--run", "run-1", "--yes"])
    assert result.exit_code == 2, result.output
    flat = " ".join(result.output.split())
    for op in ("pr_checks", "pr_required_checks", "edit_pr_labels", "list_issue_comments"):
        assert op in flat
    assert "pr_view" not in flat and "gitlab" in flat and "nothing" in flat
    assert "preview" not in flat  # Gitea has none, nor has a planless tester walk on GitLab
    assert ran == [] and gitlab_repo[1] == []


def test_a_refused_tester_walk_keeps_the_steps_state(
    gitlab_repo: tuple[Path, list[list[str]]],
) -> None:
    from fr.tester.state import HostTesterState, tester_state_path

    state = HostTesterState(tester_state_path(gitlab_repo[0], "run-1"))
    state.start(2)
    args = ["tester", "gate", "--run", "run-1", "--reset-step", "2", "--yes"]
    assert runner.invoke(app, args).exit_code == 2
    assert state.started(2) is not None


@pytest.mark.parametrize("group", ["ops", "tester"])
def test_a_preview_names_what_a_forge_cannot_read(
    gitlab_repo: tuple[Path, list[list[str]]], group: str
) -> None:
    """Gitea has no `pr_view`: a named refusal, never a traceback."""
    file = profiles_file(gitlab_repo[0])
    file.write_text(file.read_text().replace("type: gitlab", "type: gitea"))
    result = runner.invoke(app, [group, "gate", "--run", "run-1"])
    assert result.exit_code == 2, result.output
    assert isinstance(result.exception, SystemExit)
    assert "pr_view" in result.output and "gitea" in result.output


def test_the_post_merge_check_asks_the_checkouts_forge(
    gitlab_repo: tuple[Path, list[list[str]]],
) -> None:
    client, repo = ops_cmd._post_merge_forge(gitlab_repo[0])
    assert isinstance(client, RealGlabClient) and client._host == HOST and repo == SLUG


@pytest.mark.parametrize(
    ("remote", "declared", "host"),
    [
        ("https://github.com/o/r.git", "", None),
        ("git@ghe.example.invalid:o/r.git", "", "ghe.example.invalid"),
        (
            "git@alias:o/r.git",
            "forge:\n  type: github\n  host: ghe.example.invalid\n",
            "ghe.example.invalid",
        ),
    ],
    ids=["github.com", "ghe-origin", "ghe-declared"],
)
def test_a_github_repo_keeps_its_instance(
    tmp_path: Path, remote: str, declared: str, host: str | None
) -> None:
    """`gh --repo OWNER/REPO` reads no remote, so the instance must be threaded."""
    root = _repo(tmp_path / "r")
    _git(root, "remote", "add", "origin", remote)
    if declared:
        profiles_file(root).parent.mkdir(exist_ok=True)
        profiles_file(root).write_text(declared + "profiles: {}\n")
    client = hostclient.client_for_repo(root)
    assert isinstance(client, RealGhClient) and client._host == host


# ------------------------------------------------------------- gh#1899: the remote gate


def test_a_gate_cannot_be_built_without_its_remote_write_gate() -> None:
    parameter = inspect.signature(Gate).parameters["remote"]
    assert parameter.default is inspect.Parameter.empty
    with pytest.raises(TypeError, match="remote"):
        Gate(None, None, None, None, print, None)  # type: ignore[arg-type,call-arg]


# ------------------------------------------------------------- gh#2195: the printed command


def _planless() -> RunState:
    return RunState(
        run="r1",
        workflow="fr-debugging@2",
        branch="fix/x",
        started="2026-12-25T00:00:00Z",
        cursor="deliver",
        steps={
            "debug": StepRecord(state="done", emitted={"debug": "debug/x.md"}),
            "deliver": StepRecord(state="done", emitted={"pr": "https://github.com/o/r/pull/1"}),
        },
    )


def _with_gates(monkeypatch: pytest.MonkeyPatch, gates: list[str]) -> RunState:
    from types import SimpleNamespace

    monkeypatch.setattr(
        "fr.verification.exit.run_exit",
        lambda *a, **k: SimpleNamespace(gates=tuple(gates)),
    )
    monkeypatch.setattr("fr.run.dod.dod_section", lambda *a, **k: (["DOD"], None))
    return _planless()


def test_a_planless_runs_hand_off_and_brief_name_the_unit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands.run_cmd import _closeout_handoff_lines
    from fr.run.closeout import devops_brief

    state = _with_gates(monkeypatch, ["ops-pre", "ops-post@prod"])
    lines = _closeout_handoff_lines(tmp_path, state, committed=False)
    assert lines[-1].strip() == "fr ops gate --run r1 --gate ops-pre"
    brief = devops_brief(tmp_path, state)
    assert "    fr ops gate --run r1 --gate ops-pre" in brief.splitlines()
    assert "one environment at a time" in brief and "fr gate pass --pr 1 " in brief
    assert "from that workspace's worktree" in brief  # under `repo` only it has the evidence
    assert "--phase post-merge" not in brief  # it runs every environment's ops at once


def test_a_planless_run_with_only_post_merge_ops_is_handed_the_pickup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its pre-merge unit has nothing to pass, so nothing runs before the merge."""
    from fr.commands.run_cmd import _closeout_handoff_lines
    from fr.run.closeout import devops_brief

    state = _with_gates(monkeypatch, ["ops-post"])
    lines = _closeout_handoff_lines(tmp_path, state, committed=False)
    assert lines[-1].strip() == "fr pickup --run r1"
    brief = devops_brief(tmp_path, state)
    assert "fr ops gate" not in brief and "fr ops apply <op> --run r1 --yes" in brief


def test_a_planless_run_with_only_pre_merge_ops_is_told_of_no_later_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`fr gate pass` refuses an instance the run does not owe."""
    from fr.run.closeout import devops_brief

    brief = devops_brief(tmp_path, _with_gates(monkeypatch, ["ops-pre"]))
    assert "--gate ops-pre" in brief and "After the PR merges" not in brief


@pytest.mark.parametrize(
    ("placement", "said"),
    [("stealth", "publishes no obligations"), ("quiet", "one environment at a time")],
)
def test_the_gates_refusal_of_a_planless_unit_fits_the_placement(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], placement: str, said: str
) -> None:
    import typer

    with pytest.raises(typer.Exit):
        ops_gate_cmd._planless_journal(
            tmp_path, _planless(), None, False, placement=placement, pr=1
        )
    err = capsys.readouterr().err
    assert said in err and ("fr ops apply" in err) is (placement != "stealth")


def test_a_stealth_planless_run_is_told_why_nothing_can_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands.run_cmd import _closeout_handoff_lines
    from fr.run.closeout import devops_brief

    state = _with_gates(monkeypatch, ["ops-pre", "ops-post"])
    monkeypatch.setattr("fr.artifacts.paths.outside_repo", lambda root: "stealth")
    lines = _closeout_handoff_lines(tmp_path, state, committed=False)
    assert lines[-1].strip() == "fr pickup --run r1"
    brief = devops_brief(tmp_path, state)
    assert "publishes no obligations" in brief
    assert not any(c in brief for c in ("fr ops apply", "fr ops gate", "fr gate pass"))


@pytest.mark.parametrize(
    ("planless", "command"),
    [
        (True, "with `fr ops apply <op> --run r1 --yes` in an ops workspace"),
        (False, "through the DevOps stage (`fr ops gate --run r1`)"),
    ],
)
def test_a_blocked_ops_pass_names_a_command_that_closes_the_op(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    planless: bool,
    command: str,
) -> None:
    from types import SimpleNamespace

    import typer
    from fr.commands.gate_cmd import _refuse_on_blockers

    held = SimpleNamespace(line="op to-prod: never checked", what="op to-prod", discharged=False)
    monkeypatch.setattr("fr.ops.holds.gate_items", lambda *a, **k: [held])
    state = _planless() if planless else _planned(tmp_path, ops=True)
    with pytest.raises(typer.Exit):
        _refuse_on_blockers(tmp_path, state, "ops-post@prod")
    err = " ".join(capsys.readouterr().err.split())
    assert command in err
    # under `repo` only the ops workspace holds the evidence, so a pass elsewhere loops
    assert ("then pass again on the host, from that workspace's worktree" in err) is planless


def test_a_planned_runs_command_names_no_unit(tmp_path: Path) -> None:
    from fr.run.closeout import devops_brief

    state = _planned(tmp_path, ops=True)
    lines = devops_brief(tmp_path, state).splitlines()
    assert "    fr ops gate --run r1" in lines


# ------------------------------------------------------------- gh#2204: unread profiles


@pytest.fixture
def unread(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = _repo(tmp_path / "r")
    _with_run(root)
    profiles_file(root).write_text("profiles: {ops: [unclosed\n")
    _git(root, "remote", "add", "origin", "https://github.com/o/r.git")
    _commit(root)
    monkeypatch.chdir(root)
    monkeypatch.setenv("FR_PROFILE", "ops")
    return root


def _container(monkeypatch: pytest.MonkeyPatch, inside: bool) -> None:
    kwdefaults = {**(ops_profile.in_ops_profile.__kwdefaults__ or {}), "evidence": lambda: inside}
    monkeypatch.setattr(ops_profile.in_ops_profile, "__kwdefaults__", kwdefaults)


def test_apply_in_a_container_names_the_failed_read(
    unread: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _container(monkeypatch, True)
    result = runner.invoke(app, ["ops", "apply", "x", "--plan", PLAN_REL, "--yes"])
    assert result.exit_code == 2, result.output
    assert "the ops profiles cannot be read" in result.output
    assert "fr isolation up" not in result.output


def test_apply_outside_a_container_gives_the_route_and_the_failed_read(
    unread: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _container(monkeypatch, False)
    result = runner.invoke(app, ["ops", "apply", "x", "--plan", PLAN_REL, "--yes"])
    assert result.exit_code == 2, result.output
    assert "fr isolation up --profile" in result.output
    assert "the ops profiles cannot be read" in result.output


def test_status_warns_with_the_failed_read(unread: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _container(monkeypatch, True)
    result = runner.invoke(app, ["ops", "status", "--plan", PLAN_REL])
    assert "the ops profiles cannot be read" in result.output
    assert "not inside an ops profile" not in result.output


def test_the_gate_names_the_failed_read_not_a_missing_profile(
    unread: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = runner.invoke(app, ["ops", "gate", "--run", "run-1"])
    assert result.exit_code == 2, result.output
    assert "the ops profiles cannot be read" in result.output
    assert "fr init scaffold" not in result.output


def test_a_profile_that_is_no_mapping_is_an_unread_one(tmp_path: Path) -> None:
    root = _repo(tmp_path / "r")
    profiles_file(root).parent.mkdir(exist_ok=True)
    profiles_file(root).write_text("profiles: [ops]\n")
    with pytest.raises(ops_profile.ProfilesUnreadError):
        ops_profile.ops_profiles(root)


# ------------------------------------------------------------- gate passes on such a forge


@pytest.mark.parametrize("flags", [[], ["--yes"]], ids=["preview", "act"])
def test_a_gate_pass_records_nothing_when_the_forge_cannot_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flags: list[str]
) -> None:
    """Under `forge.comments: off` the ledger record is pushed before the label moves, so a
    forge with no label write must stop the pass first."""
    from fr.commands import gate_cmd

    class Client(RealGlabClient):
        def pr_view(self, repo: str, number: int) -> dict[str, Any]:
            return {"state": "MERGED", "labels": ["gate:tester"], "head_oid": HEAD}

    monkeypatch.chdir(_repo(tmp_path / "r"))
    recorded: list[object] = []
    monkeypatch.setattr(gate_cmd, "client_for_target", lambda *a: Client())
    monkeypatch.setattr(gate_cmd, "_forge_policy", lambda *a: (False, "off"))
    monkeypatch.setattr(gate_cmd, "_ledger_home", lambda *a, **k: object())
    monkeypatch.setattr(gate_cmd, "_record_in_ledger", lambda *a, **k: recorded.append(a) or True)
    args = ["--pr", "5", "--gate", "tester", "--repo", "g/p", "--host", "gitlab.com",
            "--notes", "n", "--walks", "owed", "--tracker", "g/p#1"]  # fmt: skip
    result = runner.invoke(app, ["gate", "pass", *args, *flags])
    assert result.exit_code == 2, result.output
    assert "edit_pr_labels" in result.output and recorded == []
