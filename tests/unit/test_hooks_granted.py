"""The real hook entry scripts in a Cloud worker's granted checkout (spec R8, R9, R11).

The Claude Code edit, shell (a live pipeline sentinel) and approval guards turn grants on;
the Hermes entry scripts do not, whatever the environment says. Drift refuses edits and keeps
the shell open so `git switch` can return; an expired grant closes both, and `fr isolation
up` stays allowed so a new grant can be given. Each case is one of the shared table's
(`tests/fixtures/isolation-decision-cases.json`), built by `granted_world`.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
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
    for reason in (edit, shell):  # p2-r7: the way back over unpushed commits
        assert "request word this worker first sent again" in reason
    assert (
        _shell(built, tmp_path, "fr isolation up --branch feat/x --grant fr-worker-grant:x") is None
    )


def test_a_hanging_helper_refuses_in_bounded_time(tmp_path: Path, keys: granted_world.Keys) -> None:
    """p2-r3: a check that cannot finish refuses, named, long before Claude Code's own hook
    timeout would let the edit through."""
    built = _world("valid", keys, tmp_path)
    hang = tmp_path / "bin" / "ssh-keygen"
    hang.parent.mkdir()
    hang.write_text("#!/bin/sh\nexec sleep 30\n")
    hang.chmod(0o755)
    started = time.monotonic()
    reason = _edit(
        built,
        tmp_path,
        FR_SSH_KEYGEN_CANDIDATES=str(hang),
        FR_GRANT_TIMEOUT="4",
        FR_GRANT_STEP_TIMEOUT="2",
    )
    assert time.monotonic() - started < 15
    assert reason is not None and "did not finish within 4s (at verify)" in reason


def test_the_approval_guard_counts_a_granted_checkout_as_a_workspace(
    tmp_path: Path, keys: granted_world.Keys
) -> None:
    """p2-r1: an unbound session with no sentinel (a worker resumed under a new id) in a
    validly granted checkout works on a run, so it may not merge."""
    built = granted_world.build(CASE["valid"], keys, tmp_path / "w")
    out = _run(
        HOOKS / "fr-approval-guard.sh",
        {
            "session_id": "fresh-session",
            "cwd": str(built.root),
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "gh pr merge 5 --squash"},
        },
        built,
        tmp_path,
        FR_SESSIONS_DIR=str(tmp_path / "sessions"),
    )
    assert out is not None, "a merge from a granted checkout went through"
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


_DEF = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\(\)\s*[({]", re.M)
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_CHOICE = re.compile(r"^FR_GRANTS_ACCEPTED=([01])\s*$", re.M)


def _code(text: str) -> str:
    return "\n".join(line.split("#", 1)[0] if line.lstrip().startswith("#") else line
                     for line in text.splitlines())  # fmt: skip


def _judges_a_marker() -> set[str]:
    """Every library function that reaches `_fr_marker_valid`, read from the libraries."""
    bodies: dict[str, set[str]] = {}
    for lib in sorted((HOOKS / "lib").glob("*.sh")):
        text = _code(lib.read_text())
        starts = list(_DEF.finditer(text))
        for here, after in zip(starts, [*starts[1:], None], strict=True):
            body = text[here.end() : after.start() if after else len(text)]
            bodies[here[1]] = set(_WORD.findall(body))
    reach = {"_fr_marker_valid"}
    while grown := {name for name, words in bodies.items() if words & reach} - reach:
        reach |= grown
    return reach


def test_every_entry_script_that_judges_a_marker_chooses_about_grants() -> None:
    """p2-r1: a hook that loads the library and judges a marker states FR_GRANTS_ACCEPTED
    after sourcing it, 1 or 0. A Hermes hook chooses 0; the library's reset is no choice."""
    judges = _judges_a_marker()
    assert {"fr_isolation_marker_valid", "fr_isolation_decide_edit"} <= judges
    chosen: dict[str, str] = {}
    for script in sorted([*HOOKS.glob("*.sh"), *HOOKS.glob("hermes/*.sh")]):
        code = _code(script.read_text())
        if "fr-isolation-decision.sh" not in code and '"$LIB"' not in code:
            continue
        if not set(_WORD.findall(code)) & judges:
            continue
        name = str(script.relative_to(HOOKS))
        found = list(_CHOICE.finditer(code))
        assert found, f"{name} judges a marker but never sets FR_GRANTS_ACCEPTED"
        loaded = max(code.rfind('. "$LIB"'), code.rfind('lib/fr-isolation-decision.sh"'))
        assert found[0].start() > loaded, f"{name} chooses before it loads the library"
        chosen[name] = found[-1][1]
    assert chosen == {
        "fr-approval-guard.sh": "1",
        "fr-isolation-guard.sh": "1",
        "fr-isolation-required.sh": "1",
        "hermes/fr-approval-guard.sh": "0",
        "hermes/fr-isolation-guard.sh": "0",
        "hermes/fr-isolation-required.sh": "0",
    }


def test_an_environment_variable_cannot_turn_grants_on(
    tmp_path: Path, keys: granted_world.Keys
) -> None:
    """The library resets the switch, and the answer it keeps, when it loads; only the entry
    script turns grants on."""
    built = _world("valid", keys, tmp_path)
    assert _edit(built, tmp_path, FR_GRANTS_ACCEPTED="1") is None  # on anyway: Claude Code
    expired = granted_world.build(CASE["expired"], keys, tmp_path / "x")
    forged = {"_FR_GA_KEY": f"1|{expired.root}", "_FR_GA_RC": "0", "_FR_GA_OUT": ""}
    reason = _edit(expired, tmp_path, **forged)
    assert reason is not None and "expired" in reason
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


def _allow_listed(built: granted_world.Built) -> None:
    (built.root / ".fr").mkdir(exist_ok=True)
    (built.root / ".fr" / "isolation-allow").write_text("work.txt\n")


def _copied(built: granted_world.Built) -> None:
    marker = json.loads((built.root / ".fr-isolation").read_text())
    marker["toplevel"] = "/elsewhere/widgets"
    (built.root / ".fr-isolation").write_text(json.dumps(marker))


@pytest.mark.parametrize("listed", [True, False])
@pytest.mark.parametrize("how", ["expired", "copied"])
def test_a_grant_with_no_authority_leaves_the_allowlist_its_say(
    tmp_path: Path, keys: granted_world.Keys, how: str, listed: bool
) -> None:
    """p2-r13: the isolation rule's order holds. A granted marker that gives no authority is
    no workspace, so an allowlisted path may be edited and any other is refused."""
    built = _world("expired" if how == "expired" else "valid", keys, tmp_path)
    if how == "copied":
        _copied(built)
    if listed:
        _allow_listed(built)
    reason = _edit(built, tmp_path)
    assert (reason is None) == listed, reason


def test_a_repo_that_is_not_fr_enabled_is_not_gated_by_a_granted_marker(
    tmp_path: Path, keys: granted_world.Keys
) -> None:
    """p2-r13: as before, a repo that is not fr-enabled is outside the gate, whatever marker
    it holds (here no switch was fetched and the marker names no placement)."""
    case = {**CASE["never-fetched"], "marker": {"placement": None}}
    built = granted_world.build(case, keys, tmp_path / "w")
    assert _edit(built, tmp_path) is None


def test_drift_refuses_an_allowlisted_path_as_a_drifted_worktree_does(
    tmp_path: Path, keys: granted_world.Keys
) -> None:
    """p2-r13: a worktree workspace that drifted refuses every edit before the allowlist is
    read (gh#553); a drifted granted checkout does the same."""
    built = _world("other-branch", keys, tmp_path)
    _allow_listed(built)
    reason = _edit(built, tmp_path)
    assert reason is not None and "branch drift" in reason
