"""The approval guard's bash hooks (spec 2026-12-batch-only-operator-approves R9).

fr-approval-guard.sh refuses a Claude Code session that works on an fr run (a live pipeline
sentinel, a binding to a workspace that still exists, or a valid workspace as its directory) a
`gh` merge, ready or approval-label command, and allows every other session.
hermes/fr-approval-guard.sh refuses such a command while it runs inside an fr workspace. Both use
lib/fr-approval-command.sh, whose answers are the shared table
tests/fixtures/approval-commands.json, driven here through every bash on the host (macOS's bash
3.2 included) and in packages/fr-harness-core/test/approval.test.ts against approval.ts.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = [
    pytest.mark.skipif(
        shutil.which("jq") is None or shutil.which("git") is None, reason="hooks need jq and git"
    ),
    pytest.mark.own_artifacts,
]

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOKS = REPO_ROOT / "plugins" / "super-fr" / "hooks"
CLAUDE = HOOKS / "fr-approval-guard.sh"
HERMES = HOOKS / "hermes" / "fr-approval-guard.sh"
LIB = HOOKS / "lib" / "fr-approval-command.sh"
CASES = json.loads((REPO_ROOT / "tests" / "fixtures" / "approval-commands.json").read_text())[
    "cases"
]
BASHES = sorted({b for b in ("/bin/bash", shutil.which("bash")) if b and Path(b).is_file()})


# --- the matcher, through every bash ------------------------------------------


@pytest.mark.parametrize("bash", BASHES)
def test_the_shell_matcher_answers_the_shared_table(bash: str) -> None:
    script = 'for c in "$@"; do fr_approval_match "$c" || echo -; echo "<end>"; done'
    commands = [c["command"] for c in CASES]
    res = subprocess.run(
        [bash, "-c", f'. "$0"; {script}', str(LIB), *commands],
        capture_output=True,
        text=True,
        check=True,
    )
    got = [None if a.strip() == "-" else a.strip() for a in res.stdout.split("<end>")[:-1]]
    assert dict(zip(commands, got, strict=True)) == {c["command"]: c["match"] for c in CASES}


# --- Claude Code ---------------------------------------------------------------


@pytest.fixture
def world(tmp_path: Path) -> dict[str, Path]:
    home = tmp_path / "home"
    ws = home / ".cache" / "fr" / "worktrees" / "repo" / "feat"
    ws.mkdir(parents=True)
    (tmp_path / "sentinels").mkdir()
    (tmp_path / "sessions").mkdir()
    return {"home": home, "ws": ws, "tmp": tmp_path}


def _claude(
    world: dict[str, Path], command: str, cwd: Path | None = None, **env: str
) -> str | None:
    payload = {
        "session_id": "s1",
        "cwd": str(cwd or world["tmp"]),
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
    }
    res = subprocess.run(
        ["bash", str(CLAUDE)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "HOME": str(world["home"]),
            "FR_SENTINEL_DIR": str(world["tmp"] / "sentinels"),
            "FR_SESSIONS_DIR": str(world["tmp"] / "sessions"),
            **env,
        },
    )
    assert res.returncode == 0, res.stderr
    if not res.stdout.strip():
        return None
    out = json.loads(res.stdout)["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny"
    return str(out["permissionDecisionReason"])


def _bind(world: dict[str, Path], worktree: Path) -> None:
    (world["tmp"] / "sessions" / "s1.json").write_text(json.dumps({"worktree": str(worktree)}))


def _arm(world: dict[str, Path], body: object) -> None:
    text = body if isinstance(body, str) else json.dumps(body)
    (world["tmp"] / "sentinels" / "s1.json").write_text(text)


def test_a_bound_session_is_refused_naming_its_workspace_and_the_operator(world: dict) -> None:
    _bind(world, world["ws"])
    reason = _claude(world, "cd x && gh pr merge 5")
    assert reason is not None
    assert reason.startswith(
        f"fr-approval-guard: this session works on an fr run (bound to workspace {world['ws']};"
    )
    assert "`fr isolation detach --session s1`" in reason
    assert "`gh pr merge`" in reason and "operator" in reason


def test_a_session_with_a_live_sentinel_is_refused(world: dict) -> None:
    _arm(world, {"repo_root": "/r/repo", "skill": "fr-goal"})
    reason = _claude(world, "gh pr ready 5") or ""
    assert "(its fr pipeline is live in /r/repo and lists no workspace; a new session" in reason
    _arm(world, {"repo_root": "/r/repo", "workspaces": ["worktrees/gone", "worktrees/repo/feat"]})
    reason = _claude(world, "gh pr ready 5") or ""
    assert f"(its fr pipeline is live in {world['ws']}; a new session works on no run" in reason
    assert "`fr isolation down --branch <branch>` only for a workspace that is this" in reason


def test_a_pipeline_whose_workspaces_are_all_gone_is_no_run(world: dict) -> None:
    _arm(world, {"repo_root": "/r/repo", "workspaces": ["worktrees/gone", "worktrees/gone2"]})
    assert _claude(world, "gh pr merge 5") is None
    _arm(world, {"repo_root": "/r/repo", "workspaces": []})
    assert "(its fr pipeline is live in /r/repo " in (_claude(world, "gh pr merge 5") or "")


def test_an_unbound_session_that_sits_in_a_workspace_is_refused(
    world: dict, workspace: Path
) -> None:
    reason = _claude(world, "gh pr merge 5", cwd=workspace)
    assert f"(it sits in workspace {workspace})" in (reason or "")
    (workspace / ".fr-isolation").unlink()
    assert _claude(world, "gh pr merge 5", cwd=workspace) is None


def test_a_session_on_no_run_may_merge(world: dict) -> None:
    assert _claude(world, "gh pr merge 5") is None


def test_a_binding_to_a_workspace_that_is_gone_is_no_run(world: dict) -> None:
    _bind(world, world["tmp"] / "gone")
    assert _claude(world, "gh pr merge 5") is None


def test_state_that_cannot_be_read_allows(world: dict) -> None:
    _arm(world, "not json")
    (world["tmp"] / "sessions" / "s1.json").write_text("{")
    assert _claude(world, "gh pr merge 5") is None
    _bind(world, world["ws"])
    assert (
        _claude(world, "gh pr merge 5", FR_JQ_CANDIDATES="/nonexistent/jq", PATH="/usr/bin:/bin")
        is None
    )


def test_reads_and_fr_commands_pass_in_a_session_on_a_run(world: dict) -> None:
    _bind(world, world["ws"])
    for command in ("gh pr view 5", "fr triage batch merge b1", "gh pr ready 5 --undo"):
        assert _claude(world, command) is None, command


# --- Hermes --------------------------------------------------------------------


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / ".devcontainer" / "dev").mkdir(parents=True)
    (repo / ".devcontainer" / "dev" / "devcontainer.json").write_text("{}\n")
    _git(tmp_path, "init", "-q", "-b", "main", str(repo))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")
    wt = tmp_path / "wt"
    _git(repo, "worktree", "add", "-q", str(wt), "-b", "feat/x")
    wt = wt.resolve()
    (wt / ".fr-isolation").write_text(
        json.dumps({"toplevel": str(wt), "branch": "feat/x", "mode": "worktree"})
    )
    return wt


def _hermes(command: str, cwd: Path, **env: str) -> str | None:
    payload = {"tool_name": "terminal", "tool_input": {"command": command}, "cwd": str(cwd)}
    res = subprocess.run(
        ["bash", str(HERMES)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env={**os.environ, **env},
    )
    assert res.returncode == 0, res.stderr
    if not res.stdout.strip():
        return None
    out = json.loads(res.stdout)
    assert out["decision"] == "block"
    return str(out["reason"])


def test_hermes_refuses_inside_an_fr_workspace(workspace: Path) -> None:
    reason = _hermes("gh pr merge 5", workspace)
    assert reason is not None and "operator" in reason
    assert f"(the command runs in, or changes into, workspace {workspace})" in reason


def test_hermes_refuses_after_a_leading_cd_into_one(workspace: Path, tmp_path: Path) -> None:
    assert _hermes(f"cd {workspace} && gh pr edit 5 --add-label approved-fr", tmp_path) is not None
    assert _hermes("cd wt && gh pr ready 5", tmp_path) is not None
    assert _hermes(f"\ncd {workspace} && gh pr merge 5", tmp_path) is not None
    assert _hermes(f"set -e\ncd {workspace}\ngh pr merge 5", tmp_path) is not None
    for home in ("$HOME/wt", "${HOME}/wt", '"$HOME/wt"', "~/wt"):
        assert _hermes(f"cd {home} && gh pr merge 5", Path("/"), HOME=str(tmp_path)), home
    away = f"cd {workspace} && gh pr merge 5\ncd {tmp_path} && ls"
    assert _hermes(away, tmp_path) is not None
    assert _hermes(f"cd {tmp_path} && gh pr merge 5", workspace) is not None


def test_hermes_allows_outside_any_checkout_and_reads_inside(
    workspace: Path, tmp_path: Path
) -> None:
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    assert _hermes("gh pr merge 5", outside) is None
    assert _hermes("gh pr view 5", workspace) is None
    assert _hermes(f"cd {outside} && gh pr merge 5", tmp_path) is None
