"""A repo-to-quiet carry with real linked worktrees and a local bare origin (#2114)."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts import paths
from fr.git_policy import push
from fr.isolation.marker import marker_at
from fr.placement import drift, quiet
from fr.settings import SettingsError

from tests.unit.settings_repo import git
from tests.unit.test_placement_drift import FRAG, FRAG_TEXT, LIVE, _home, drifted  # noqa: F401


def _hook(directory: Path, name: str, body: str) -> Path:
    directory.mkdir(exist_ok=True)
    hook = directory / name
    hook.write_text(f"#!/bin/sh\n{body}\n")
    hook.chmod(0o755)
    return hook


def _head(root: Path) -> str:
    return git(root, "rev-parse", "HEAD").strip()


def _landed(ws: Path, origin: Path) -> None:
    assert git(origin, "rev-parse", "feat/live").strip() == _head(ws)
    assert git(origin, "rev-parse", "fr").strip() == _head(quiet.worktree_path(ws))
    assert git(origin, "show", f"fr:{LIVE}/acceptance.yaml") == FRAG_TEXT
    assert yaml.safe_load(git(origin, "show", f"fr:{LIVE}/feature.yaml"))["heads"] == [_head(ws)]
    assert not (ws / FRAG).exists()
    assert (marker_at(ws) or {})["placement"] == "quiet"


@pytest.mark.parametrize("where", ["shared", "absolute", "relative"])
def test_only_product_commits_run_product_hooks(tmp_path: Path, where: str) -> None:
    root, ws = drifted(tmp_path)
    hooks = root / ".git/hooks"
    if where == "absolute":
        hooks = tmp_path / "hooks"
        git(root, "config", "core.hooksPath", str(hooks))
    elif where == "relative":
        hooks = ws / ".githooks"
        git(root, "config", "core.hooksPath", hooks.name)
    log = tmp_path / "called"
    for name in ("pre-commit", "prepare-commit-msg", "commit-msg", "post-commit"):
        _hook(
            hooks, name, f'echo "{name}:$(git branch --show-current)" >> "{log}"\ntest -f README.md'
        )
    config = git(ws, "config", "--local", "--get-regexp", "^core\\.")
    drift.migrate_branch(ws)
    _landed(ws, tmp_path / "origin.git")
    quiet.write_branch_file(
        ws, quiet.CONFIG_BRANCH, paths.SWITCH_REF, ".fr/note", "metadata", "chore(fr): config"
    )
    assert git(tmp_path / "origin.git", "show", "fr-config:.fr/note") == "metadata"
    assert log.read_text().splitlines() == [
        f"{name}:feat/live"
        for name in ("pre-commit", "prepare-commit-msg", "commit-msg", "post-commit")
    ]
    assert git(ws, "config", "--local", "--get-regexp", "^core\\.") == config


def _work(root: Path) -> tuple[str, str, str, str]:
    return (
        _head(root),
        git(root, "ls-files", "-s"),
        git(root, "status", "--porcelain"),
        (root / "mine").read_text(),
    )


@pytest.mark.parametrize("step", ["carry", "removal", "head", "push"])
def test_unpublished_failure_restores_both_sides_and_retries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    root, ws = drifted(tmp_path)
    fr = quiet.ensure_worktree(ws)
    origin = tmp_path / "origin.git"
    for tree in (ws, fr):
        (tree / "mine").write_text("staged")
        git(tree, "add", "mine")
        (tree / "mine").write_text("unstaged")
        (tree / "untracked").write_text("keep")
    before = _work(ws), _work(fr), git(origin, "show-ref")
    with monkeypatch.context() as patch:
        if step == "carry":

            def refused(*args: Any, **kwargs: Any) -> None:
                raise SettingsError("carry refused")

            patch.setattr(drift, "into_clean", refused)
        elif step == "removal":
            hook = _hook(root / ".git/hooks", "pre-commit", "echo removal >&2; exit 1")
        elif step == "head":
            # Enable signing only for the placement commit, after the product commit.
            hook = _hook(root / ".git/hooks", "post-commit", "git config commit.gpgsign true")
            git(root, "config", "gpg.program", "false")
        else:
            hook = _hook(origin / "hooks", "pre-receive", "echo rejected >&2; exit 1")
        with pytest.raises(SettingsError) as error:
            drift.migrate_branch(ws)
        if step != "carry":
            hook.unlink()
        if step == "head":
            assert git(ws, "config", "commit.gpgsign").strip() == "true"
            git(root, "config", "--unset", "commit.gpgsign")
    assert "migrate-branch" in str(error.value)
    assert (_work(ws), _work(fr), git(origin, "show-ref")) == before
    assert (ws / FRAG).read_text() == FRAG_TEXT
    assert not (fr / LIVE).exists()
    assert (marker_at(ws) or {}).get("placement", "repo") == "repo"
    for tree in (ws, fr):
        assert (tree / "untracked").read_text() == "keep"
    drift.migrate_branch(ws)
    _landed(ws, origin)


def test_dirty_artifact_is_not_removed(tmp_path: Path) -> None:
    _, ws = drifted(tmp_path)
    (ws / FRAG).write_text("not committed")
    git(ws, "add", FRAG)
    (ws / FRAG).write_text("changed again")
    with pytest.raises(SettingsError, match=FRAG):
        drift.migrate_branch(ws)
    assert git(ws, "show", f":{FRAG}") == "not committed"
    assert (ws / FRAG).read_text() == "changed again"


@pytest.mark.parametrize("ack", ["lost", "unknown", "unknown-landed"])
def test_transport_failure_checks_the_actual_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ack: str
) -> None:
    _, ws = drifted(tmp_path)
    origin = tmp_path / "origin.git"
    real = push.run_git
    sent = False

    def transport(
        cwd: Path, args: Sequence[str], *a: Any, **kw: Any
    ) -> subprocess.CompletedProcess[str]:
        nonlocal sent
        if args[0] == "push":
            assert not sent
            sent = True
            if ack != "unknown":
                assert real(cwd, args, *a, **kw).returncode == 0
            raise subprocess.TimeoutExpired("git push", 120)
        if sent and ack.startswith("unknown") and args[0] == "ls-remote":
            return subprocess.CompletedProcess(args, 1, "", "offline")
        return real(cwd, args, *a, **kw)

    with monkeypatch.context() as patch:
        patch.setattr(push, "run_git", transport)
        if ack == "lost":
            drift.migrate_branch(ws)
        else:
            with pytest.raises(SettingsError, match="uncertain") as error:
                drift.migrate_branch(ws)
            assert _head(ws) in str(error.value) and _head(quiet.worktree_path(ws)) in str(
                error.value
            )
            assert not (ws / FRAG).exists()
    assert sent
    drift.migrate_branch(ws)
    _landed(ws, origin)


def test_concurrent_index_edit_survives_a_failed_head_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts import commit

    _, ws = drifted(tmp_path)
    fr = quiet.ensure_worktree(ws)
    real = commit._git
    rel = f"{LIVE}/feature.yaml"

    def edited(cwd: Path, *args: str, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if cwd == fr and "commit" in args:
            path = fr / rel
            written = path.read_bytes()
            path.write_bytes(written + b"# concurrent index edit\\n")
            git(fr, "add", "--", rel)
            path.write_bytes(written)
            return subprocess.CompletedProcess(args, 1, "", "signing failed")
        return real(cwd, *args, **kwargs)

    monkeypatch.setattr(commit, "_git", edited)
    with pytest.raises(SettingsError) as error:
        drift.migrate_branch(ws)
    assert git(fr, "show", f":{rel}").endswith("# concurrent index edit\\n")
    assert rel in str(error.value) and _head(fr) in str(error.value)
    assert "residue" in str(error.value)


def test_later_commit_is_not_rolled_back_or_reported_as_ours(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, ws = drifted(tmp_path)
    fr = quiet.ensure_worktree(ws)
    real = push.run_git
    ours = ""

    def interrupted(
        cwd: Path, args: Sequence[str], *a: Any, **kw: Any
    ) -> subprocess.CompletedProcess[str]:
        nonlocal ours
        if args[0] == "push":
            ours = _head(fr)
            git(fr, "commit", "--allow-empty", "-qm", git(fr, "log", "-1", "--format=%s"))
            return subprocess.CompletedProcess(args, 1, "", "refused")
        return real(cwd, args, *a, **kw)

    monkeypatch.setattr(push, "run_git", interrupted)
    with pytest.raises(SettingsError) as error:
        drift.migrate_branch(ws)
    assert git(fr, "rev-parse", "HEAD^").strip() == ours
    assert ours in str(error.value) and _head(fr) in str(error.value)
    assert "residue" in str(error.value)
