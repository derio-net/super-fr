"""fr-isolation-required.sh — PreToolUse(Edit|Write|…) hook.

Blocks edits to tracked source in an fr-enabled repo unless the edit lands in a
valid isolation workspace (marker present + recorded toplevel == current
toplevel + a real linked worktree). Escapes: `.fr-isolation-allow` globlist and
`FR_BASE_OK=1`. Session-independent and complementary to the Bash sentinel
guard (#328 Task 3).

Git calls hit the real binary (cheap throwaway repos), so the hook's
linked-worktree detection is exercised for real.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT

from tests.unit.hooks_tree import open_hooks

pytestmark = [
    pytest.mark.skipif(
        shutil.which("jq") is None or shutil.which("git") is None,
        reason="hook needs jq + git",
    ),
    pytest.mark.own_artifacts,
]

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = open_hooks() / "fr-isolation-required.sh"


@pytest.fixture(autouse=True)
def _open_side(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests pin the pre-9.2 side of S1's transition (spec 2026-11-28-s1-followups
    R10): they drive a copy of the hook tree whose plugin.json names 9.1.0, and no
    `FR_OLD_PATHS=refuse` (set by `pytest --fr-ended`) reaches their subprocesses."""
    monkeypatch.delenv("FR_OLD_PATHS", raising=False)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
        check=True,
        capture_output=True,
        text=True,
    )


def fr_repo(tmp_path: Path, name: str = "repo", fr_enabled: bool = True) -> Path:
    repo = tmp_path / name
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    (repo / "README.md").write_text("x\n")
    if fr_enabled:
        d = repo / ".devcontainer" / "dev"
        d.mkdir(parents=True)
        (d / "devcontainer.json").write_text('{"image": "x"}\n')
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")
    return repo


def linked_worktree(repo: Path, branch: str = "feat/x") -> Path:
    wt = repo.parent / f"{repo.name}-wt"
    _git(repo, "worktree", "add", "-q", str(wt), "-b", branch)
    return wt


def write_marker(
    root: Path, toplevel: Path, branch: str = "feat/x", mode: str = "worktree"
) -> None:
    (root / ".fr-isolation").write_text(
        json.dumps({"toplevel": str(toplevel.resolve()), "branch": branch, "mode": mode})
    )


def payload(file_path: Path, tool: str = "Edit") -> dict:
    return {"tool_name": tool, "tool_input": {"file_path": str(file_path)}}


def run_hook(p: dict, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT)],
        input=json.dumps(p),
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
    )


def decision(result: subprocess.CompletedProcess[str]) -> str | None:
    if not result.stdout.strip():
        return None
    return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"]


def allowed(result: subprocess.CompletedProcess[str]) -> bool:
    return result.returncode == 0 and decision(result) is None


# ---------- allow paths ----------


def test_non_edit_tool_allows(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)
    assert allowed(run_hook(payload(repo / "a.py", tool="Bash")))


def test_fr_base_ok_env_allows(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)  # fr-enabled, no marker → would block
    assert allowed(run_hook(payload(repo / "a.py"), env={"FR_BASE_OK": "1"}))


def test_file_outside_git_allows(tmp_path: Path) -> None:
    loose = tmp_path / "loose"
    loose.mkdir()
    assert allowed(run_hook(payload(loose / "a.py")))


def test_non_fr_repo_allows(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path, fr_enabled=False)
    assert allowed(run_hook(payload(repo / "a.py")))


def test_valid_marker_in_worktree_allows(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)
    write_marker(wt, wt)
    assert allowed(run_hook(payload(wt / "a.py")))


@pytest.mark.parametrize("target", ["devcontainer", "worktree"])
def test_a_marker_carrying_the_isolation_target_still_allows(tmp_path: Path, target: str) -> None:
    """p2-r20: `fr isolation up` records `target` beside `mode`; the gate
    reads `mode` and must ignore the new key."""
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)
    (wt / ".fr-isolation").write_text(
        json.dumps(
            {
                "toplevel": str(wt.resolve()),
                "branch": "feat/x",
                "mode": "worktree",
                "target": target,
            }
        )
    )
    assert allowed(run_hook(payload(wt / "a.py")))


def test_valid_marker_allows_a_symlink_that_stays_inside_the_worktree(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)
    write_marker(wt, wt)
    (wt / "inside-link.md").symlink_to(wt / "README.md")
    assert allowed(run_hook(payload(wt / "inside-link.md")))


def test_allowlist_path_allows(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)  # fr-enabled linked worktree, NO marker
    (wt / ".fr-isolation-allow").write_text("notes/**\n")
    (wt / "notes").mkdir()
    assert allowed(run_hook(payload(wt / "notes" / "x.md")))


def notebook_payload(notebook_path: Path) -> dict:
    """The shape NotebookEdit really sends: its schema requires `notebook_path` and
    sets additionalProperties false, so it can never carry a `file_path`."""
    return {
        "tool_name": "NotebookEdit",
        "tool_input": {"notebook_path": str(notebook_path), "new_source": "print(1)"},
    }


def test_a_notebook_edit_in_a_valid_workspace_allows(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)
    write_marker(wt, wt)
    assert allowed(run_hook(notebook_payload(wt / "analysis.ipynb")))


# ---------- deny paths ----------


def test_a_notebook_edit_blocks_like_any_other_edit(tmp_path: Path) -> None:
    """The gate named NotebookEdit in its matcher, header and `case`, yet read only
    `file_path`. NotebookEdit's target is `notebook_path`, so the path arrived empty
    and `fr_isolation_decide_edit` allows an empty path. Every notebook edit went
    through ungated: declared coverage, not observed enforcement (#550's Claude-side
    twin, found by the fr-triage post-merge walk)."""
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)  # fr-enabled, no marker
    assert decision(run_hook(notebook_payload(wt / "analysis.ipynb"))) == "deny"


def test_no_marker_blocks(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)  # fr-enabled, no marker
    assert decision(run_hook(payload(wt / "a.py"))) == "deny"


@pytest.mark.parametrize("target", ["README.md", "does-not-exist.md"])
def test_marked_worktree_symlink_to_base_clone_blocks(tmp_path: Path, target: str) -> None:
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)
    write_marker(wt, wt)
    (wt / f"base-{target}").symlink_to(repo / target)
    assert decision(run_hook(payload(wt / f"base-{target}"))) == "deny"


def test_mismatched_toplevel_blocks(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)
    write_marker(wt, tmp_path / "somewhere-else")  # recorded toplevel ≠ current
    assert decision(run_hook(payload(wt / "a.py"))) == "deny"


def test_marker_in_main_clone_blocks(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)  # the MAIN clone, not a linked worktree
    write_marker(repo, repo)
    assert decision(run_hook(payload(repo / "a.py"))) == "deny"


def test_non_worktree_mode_blocks(tmp_path: Path) -> None:
    # mode != "worktree" is forward-compat data; until a container-native Target
    # ships its own probe, a non-worktree marker must fail CLOSED, not allow on
    # a bare toplevel match (review #328: latent false-allow).
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)
    write_marker(wt, wt, mode="devcontainer")
    assert decision(run_hook(payload(wt / "a.py"))) == "deny"


def test_garbage_mode_blocks(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)
    write_marker(wt, wt, mode="nonsense")
    assert decision(run_hook(payload(wt / "a.py"))) == "deny"


# ---------- robustness ----------


def test_allowlist_nested_new_path_allows(tmp_path: Path) -> None:
    # The repo-relative path must survive a not-yet-created nested Write target
    # (data/ and sub/ do not exist) — the symlink-robust rel computation keeps
    # the full path, so `data/**` still matches.
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)
    (wt / ".fr-isolation-allow").write_text("data/**\n")
    assert allowed(run_hook(payload(wt / "data" / "sub" / "x.json")))


def test_relative_file_path_allows(tmp_path: Path) -> None:
    # A relative path can't be keyed to the right repo — allow (explicit), don't
    # misfire against the session cwd.
    assert allowed(run_hook({"tool_name": "Edit", "tool_input": {"file_path": "a.py"}}))


# ---------- super-fr#553: a drifted checkout is denied, by name ----------


def test_drifted_checkout_denies_naming_both_branches(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)
    wt = linked_worktree(repo)  # on feat/x
    write_marker(wt, wt)
    _git(wt, "checkout", "-q", "-b", "chore/elsewhere")

    result = run_hook(payload(wt / "a.py"))

    assert decision(result) == "deny"
    reason = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
    assert "feat/x" in reason and "chore/elsewhere" in reason
    assert "fr isolation up --branch chore/elsewhere" in reason


def test_a_repo_with_only_archived_plans_blocks_a_base_edit(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path, fr_enabled=False)
    d = repo / ARTIFACT_ROOT / "implemented" / "plans" / "x"
    d.mkdir(parents=True)
    (d / "_meta.yaml").write_text("plan: x\n")
    assert not (repo / ARTIFACT_ROOT / "plans").exists()
    assert decision(run_hook(payload(repo / "a.py"), env={"PATH": "/usr/bin:/bin"})) == "deny"


def test_a_repo_with_only_legacy_archived_plans_blocks_a_base_edit(tmp_path: Path) -> None:
    # Independent review of #1478, item 2: the legacy `archived-plans/` plan home.
    repo = fr_repo(tmp_path, fr_enabled=False)
    d = repo / ARTIFACT_ROOT / "archived-plans" / "x"
    d.mkdir(parents=True)
    (d / "_meta.yaml").write_text("plan: x\n")
    assert not (repo / ARTIFACT_ROOT / "plans").exists()
    assert decision(run_hook(payload(repo / "a.py"), env={"PATH": "/usr/bin:/bin"})) == "deny"


# --- S1 (spec 2026-11-19-event-driven-a-la-carte R5, R8, R13) through the hook --------


def test_the_deny_names_the_new_allowlist(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)
    result = run_hook(payload(repo / "src.py"))
    reason = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
    assert "`.fr/isolation-allow`" in reason
    assert ".fr-isolation-allow" not in reason


def test_the_new_allowlist_in_the_working_tree_allows(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)
    (repo / ".fr").mkdir()
    (repo / ".fr" / "isolation-allow").write_text("notes/**\n")
    assert allowed(run_hook(payload(repo / "notes" / "a.md")))
    assert decision(run_hook(payload(repo / "src.py"))) == "deny"


def test_the_fr_config_worktree_is_a_write_target_and_its_switch_is_read(
    tmp_path: Path,
) -> None:
    from tests.unit.test_isolation_decision_core import quiet_config_worktree

    home = tmp_path / "home"
    wt = quiet_config_worktree(tmp_path, home)
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    assert allowed(run_hook(payload(wt / ".fr" / "ci.yaml"), env))
    # the product checkout, quiet through fr-config alone, stays blocked
    assert decision(run_hook(payload(tmp_path / "q" / "prod" / "src.py"), env)) == "deny"


# --- review p2-r5: the allowlist never unlocks itself -------------------------------------


@pytest.mark.parametrize("allow_at", [".fr/isolation-allow", ".fr-isolation-allow"])
@pytest.mark.parametrize("edited", [".fr/isolation-allow", ".fr-isolation-allow"])
def test_no_allowlist_allows_an_edit_to_either_allowlist(
    tmp_path: Path, allow_at: str, edited: str
) -> None:
    """A `*` (or `.fr/**`) line would otherwise let an edit tool rewrite the allowlist
    itself, and with it every later decision: both files are outside every allowlist."""
    repo = fr_repo(tmp_path)
    allow = repo / allow_at
    allow.parent.mkdir(exist_ok=True)
    allow.write_text("*\n.fr/**\n.fr-isolation-allow\n")
    assert allowed(run_hook(payload(repo / "anything.py")))
    assert decision(run_hook(payload(repo / edited))) == "deny"
    assert decision(run_hook(payload(repo / edited, tool="Write"))) == "deny"


def _star_allow(repo: Path) -> None:
    (repo / ".fr").mkdir(exist_ok=True)
    (repo / ".fr" / "isolation-allow").write_text("*\n")


def test_no_allowlist_allows_an_edit_to_the_isolation_marker(tmp_path: Path) -> None:
    repo = fr_repo(tmp_path)
    _star_allow(repo)
    assert decision(run_hook(payload(repo / ".fr-isolation"))) == "deny"
    assert decision(run_hook(payload(repo / ".FR-Isolation"))) == "deny"


def test_an_alias_of_a_protected_file_is_refused_by_identity(tmp_path: Path) -> None:
    """A symlink or hard link names the allowlist under another name: dev+inode decides."""
    repo = fr_repo(tmp_path)
    _star_allow(repo)
    (repo / "notes").mkdir()
    (repo / "notes" / "link").symlink_to(repo / ".fr" / "isolation-allow")
    os.link(repo / ".fr" / "isolation-allow", repo / "notes" / "hard")
    assert decision(run_hook(payload(repo / "notes" / "link"))) == "deny"
    assert decision(run_hook(payload(repo / "notes" / "hard"))) == "deny"
    assert allowed(run_hook(payload(repo / "notes" / "plain.md")))


@pytest.mark.parametrize("name", [".fr-isolatİon", ".fr/isolatıon-allow", "ﬁle"])
def test_a_non_ascii_name_beside_the_protected_files_is_refused(tmp_path: Path, name: str) -> None:
    """Unicode case folding or normalisation could name a protected file: fail closed."""
    repo = fr_repo(tmp_path)
    _star_allow(repo)
    assert decision(run_hook(payload(repo / name))) == "deny"
    assert allowed(run_hook(payload(repo / "docs" / "café.md")))


def test_a_deny_over_differing_switches_names_the_sync(tmp_path: Path) -> None:
    """Spec R6, decision p2-config-changes-by-pr: the hook cannot write, so it names the
    fr command that brings the old copy in step."""
    from tests.unit.test_isolation_decision_core import push_config_switch, quiet_repo

    repo = quiet_repo(tmp_path, settings="placement: quiet\n")
    env = {"PATH": "/usr/bin:/bin"}
    reason = json.loads(run_hook(payload(repo / "src.py"), env).stdout)["hookSpecificOutput"][
        "permissionDecisionReason"
    ]
    assert "fr settings sync" not in reason
    push_config_switch(repo, "placement: quiet\n# reviewed\n")
    reason = json.loads(run_hook(payload(repo / "src.py"), env).stdout)["hookSpecificOutput"][
        "permissionDecisionReason"
    ]
    assert "fr settings sync" in reason and "origin/fr-config:.fr/settings.yaml" in reason
