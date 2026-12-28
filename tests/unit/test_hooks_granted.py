"""The real hook entry scripts in a Cloud worker's granted checkout (spec R8, R9, R11).

The Claude Code edit guard and shell guard (a live pipeline sentinel) turn grants on; the
Hermes entry scripts do not, whatever the environment says. Drift refuses edits and keeps
the shell open so `git switch` can return; an expired grant closes both, and `fr isolation
up` stays allowed so a new grant can be given. Each case is one of the shared table's
(`tests/fixtures/isolation-decision-cases.json`), built by `granted_world`.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.unit import granted_world
from tests.unit.hooks_tree import open_hooks, side_env

pytestmark = [
    pytest.mark.skipif(
        any(shutil.which(t) is None for t in ("jq", "git", "ssh-keygen", "python3")),
        reason="needs jq, git, ssh-keygen and python3",
    ),
    pytest.mark.own_artifacts,
]

HOOKS = open_hooks()
_AMBIENT = (
    "CLAUDE_CODE_REMOTE",
    "CLAUDE_CODE_REMOTE_SESSION_ID",
    "KUBERNETES_SERVICE_HOST",
    "FR_GRANTS_ACCEPTED",
    "FR_BASE_OK",
)
CASE = {c["id"]: c for c in granted_world.CASES["granted"]}


@pytest.fixture(scope="module")
def keys(tmp_path_factory: pytest.TempPathFactory) -> granted_world.Keys:
    return granted_world.Keys.make(tmp_path_factory.mktemp("keys"))


def _run(
    script: Path, payload: dict[str, Any], built: granted_world.Built, tmp: Path, **extra: str
) -> dict[str, Any] | None:
    env = {k: v for k, v in side_env().items() if k not in _AMBIENT}
    env.update(built.env, GIT_CONFIG_NOSYSTEM="1", FR_SENTINEL_DIR=str(tmp / "sentinels"))
    env.update(extra)
    done = subprocess.run(
        ["bash", str(script)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout.strip() else None


def _world(case: str, keys: granted_world.Keys, tmp: Path) -> granted_world.Built:
    built = granted_world.build(CASE[case], keys, tmp / "w")
    sentinels = tmp / "sentinels"
    sentinels.mkdir()
    (sentinels / "sess-1.json").write_text(
        json.dumps({"repo_root": str(built.root), "skill": "fr-goal"})
    )
    return built


def _edit(built: granted_world.Built, tmp: Path, **extra: str) -> str | None:
    out = _run(
        HOOKS / "fr-isolation-required.sh",
        {"tool_name": "Edit", "tool_input": {"file_path": str(built.root / "work.txt")}},
        built,
        tmp,
        **extra,
    )
    return None if out is None else out["hookSpecificOutput"]["permissionDecisionReason"]


def _shell(built: granted_world.Built, tmp: Path, command: str) -> str | None:
    out = _run(
        HOOKS / "fr-isolation-guard.sh",
        {
            "session_id": "sess-1",
            "cwd": str(built.root),
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": command},
        },
        built,
        tmp,
    )
    return None if out is None else out["hookSpecificOutput"]["permissionDecisionReason"]


def test_a_valid_grant_opens_edits_and_the_shell(tmp_path: Path, keys: granted_world.Keys) -> None:
    built = _world("valid", keys, tmp_path)
    assert _edit(built, tmp_path) is None
    assert _shell(built, tmp_path, "git status") is None


def test_drift_refuses_edits_and_keeps_the_shell_open(
    tmp_path: Path, keys: granted_world.Keys
) -> None:
    built = _world("other-branch", keys, tmp_path)
    reason = _edit(built, tmp_path)
    assert reason is not None and "branch drift" in reason and "git switch feat/x" in reason
    assert _shell(built, tmp_path, "git switch feat/x") is None


def test_an_expired_grant_closes_both_and_leaves_up_open(
    tmp_path: Path, keys: granted_world.Keys
) -> None:
    built = _world("expired", keys, tmp_path)
    edit = _edit(built, tmp_path)
    assert edit is not None and "expired" in edit
    shell = _shell(built, tmp_path, "git status")
    assert shell is not None and "expired" in shell
    assert (
        _shell(built, tmp_path, "fr isolation up --branch feat/x --grant fr-worker-grant:x") is None
    )


def test_an_environment_variable_cannot_turn_grants_on(
    tmp_path: Path, keys: granted_world.Keys
) -> None:
    """The library resets the switch when it loads; only the entry script turns it on."""
    built = _world("valid", keys, tmp_path)
    assert _edit(built, tmp_path, FR_GRANTS_ACCEPTED="1") is None  # on anyway: Claude Code
    for script, payload in (
        (
            "fr-isolation-required.sh",
            {"tool_name": "write_file", "tool_input": {"path": str(built.root / "work.txt")}},
        ),
        (
            "fr-isolation-guard.sh",
            {
                "tool_name": "terminal",
                "cwd": str(built.root),
                "tool_input": {"command": "git commit -qm x"},
            },
        ),
    ):
        out = _run(HOOKS / "hermes" / script, payload, built, tmp_path, FR_GRANTS_ACCEPTED="1")
        assert out is not None and out["decision"] == "block", script
