"""A repo-to-quiet carry with real linked worktrees and a local bare origin (#2114)."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts import paths
from fr.git_policy import push, vouch
from fr.isolation.marker import marker_at
from fr.placement import drift, quiet
from fr.settings import SettingsError

from tests.unit.settings_repo import git, make_repo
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
    assert "rolled back" in str(error.value), str(error.value)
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


@pytest.mark.parametrize("ack", ["lost", "unknown", "unknown-landed", "late"])
def test_transport_failure_checks_the_actual_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ack: str
) -> None:
    root, ws = drifted(tmp_path)
    _hook(root / ".git/hooks", "commit-msg", 'echo "approved by product hook" > "$1"')
    origin = tmp_path / "origin.git"
    real = push.run_git
    sent = False
    deferred: list[str] = []

    def transport(
        cwd: Path, args: Sequence[str], *a: Any, **kw: Any
    ) -> subprocess.CompletedProcess[str]:
        nonlocal sent
        if args[0] == "push":
            assert not sent
            sent = True
            if ack == "late":
                deferred.extend(args)
            elif ack != "unknown":
                assert real(cwd, args, *a, **kw).returncode == 0
            raise subprocess.TimeoutExpired("git push", 120)
        if sent and ack.startswith("unknown") and args[0] == "ls-remote":
            return subprocess.CompletedProcess(args, 1, "", "offline")
        result = real(cwd, args, *a, **kw)
        if deferred and args[0] == "ls-remote":
            assert real(cwd, deferred).returncode == 0
            deferred.clear()
        return result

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
    assert sent and not deferred
    assert git(ws, "log", "-1", "--format=%s").strip() == "approved by product hook"
    drift.migrate_branch(ws)
    _landed(ws, origin)
    assert not git(ws, "for-each-ref", "refs/fr/migrate-branch/")


@pytest.mark.parametrize("already_carried", [True, False])
def test_concurrent_index_edit_survives_a_failed_head_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, already_carried: bool
) -> None:
    from fr.artifacts import commit

    _, ws = drifted(tmp_path)
    fr = quiet.ensure_worktree(ws)
    real = commit._git
    rel = f"{LIVE}/feature.yaml"
    if already_carried:
        base, names = drift.branch_files(ws)
        assert base
        with drift._migration(ws, "feat/live", base, names) as attempt:
            drift._carry(
                ws,
                paths.QUIET,
                "feat/live",
                {FRAG: ("100644", FRAG_TEXT.encode())},
                None,
                "earlier carry",
                print,
                attempt=attempt,
            )
    original = _head(fr)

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
    if already_carried:
        assert _head(fr) == original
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


def test_inherited_product_index_is_not_used_for_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.commit import commit_paths

    root, ws = drifted(tmp_path)
    fr = quiet.ensure_worktree(ws)
    index = git(ws, "rev-parse", "--path-format=absolute", "--git-path", "index").strip()
    (ws / "mine").write_text("staged")
    git(ws, "add", "mine")
    (ws / "mine").write_text("unstaged")
    log = tmp_path / "product-hook"
    _hook(
        root / ".git/hooks",
        "pre-commit",
        'test -n "$GIT_INDEX_FILE" && test -f README.md || exit 1\n'
        f'git diff --cached --name-only > "{log}"',
    )
    with monkeypatch.context() as hook:
        hook.setenv("GIT_INDEX_FILE", index)
        drift.migrate_branch(ws)
    _landed(ws, tmp_path / "origin.git")
    assert log.read_text().splitlines() == [FRAG]
    before = _work(ws)
    assert git(ws, "diff", "--cached", "--name-only").splitlines() == ["mine"]
    assert git(ws, "show", ":mine") == "staged" and (ws / "mine").read_text() == "unstaged"
    note = fr / LIVE / "note"
    note.write_text("metadata")
    with monkeypatch.context() as hook:
        hook.setenv("GIT_INDEX_FILE", index)
        outcome = commit_paths(fr, [note], "chore(fr): metadata")
    assert outcome.committed, outcome.reason
    assert git(fr, "show", f"HEAD:{LIVE}/note") == "metadata"
    assert not git(fr, "diff", "--cached", "--name-only")
    assert _work(ws) == before


def test_product_hook_keeps_its_glob_semantics(tmp_path: Path) -> None:
    root, ws = drifted(tmp_path)
    before = _head(ws)
    _hook(
        root / ".git/hooks",
        "pre-commit",
        """test -z "$(git diff --cached --name-only -- '*.yaml')" || { echo yaml >&2; exit 1; }""",
    )
    with pytest.raises(SettingsError, match="yaml"):
        drift.migrate_branch(ws)
    assert _head(ws) == before and (ws / FRAG).read_text() == FRAG_TEXT


@pytest.mark.parametrize("branch", ["fr", "fr-config"])
def test_product_checkout_never_gets_the_metadata_hook_policy(tmp_path: Path, branch: str) -> None:
    from fr.artifacts.commit import commit_paths

    repo = make_repo(tmp_path)
    work = quiet.worktree_path(repo).parent / branch
    git(repo, "worktree", "add", "-q", "-b", branch, str(work))
    _hook(repo / ".git/hooks", "pre-commit", "echo product-refusal >&2; exit 1")
    path = work / "product.txt"
    path.write_text("product")
    outcome = commit_paths(work, [path], "product edit")
    assert not outcome.committed and "product-refusal" in str(outcome.reason)


def test_same_named_tag_does_not_change_the_hook_policy(tmp_path: Path) -> None:
    root, ws = drifted(tmp_path)
    fr = quiet.ensure_worktree(ws)
    git(root, "tag", "fr")
    _hook(root / ".git/hooks", "prepare-commit-msg", "test -f README.md")
    drift.migrate_branch(ws)
    assert git(tmp_path / "origin.git", "rev-parse", "refs/heads/fr").strip() == _head(fr)
    assert git(tmp_path / "origin.git", "rev-parse", "feat/live").strip() == _head(ws)


def test_switched_placement_tree_is_not_a_metadata_destination(tmp_path: Path) -> None:
    _, ws = drifted(tmp_path)
    fr = quiet.ensure_worktree(ws)
    quiet.ensure_worktree(ws)
    git(fr, "switch", "-qc", "feat/other", "main")
    before = _head(fr)
    with pytest.raises(SettingsError, match="feat/other"):
        quiet.write_branch_file(ws, "fr", paths.MEMORY_REF, "note", "metadata", "note")
    assert _head(fr) == before and not (fr / "note").exists()


def test_checkout_changed_while_asking_is_left_alone(tmp_path: Path) -> None:
    _, ws = drifted(tmp_path)
    fr = quiet.ensure_worktree(ws)
    before = _head(ws), _head(fr)

    class Gate:
        def approve(self, writes: Any) -> None:
            git(ws, "switch", "-qc", "feat/other")

    with pytest.raises(SettingsError, match="feat/live"):
        drift._into_outside(ws, "feat/live", paths.QUIET, print, Gate())
    assert (_head(ws), _head(fr)) == before
    assert (ws / FRAG).read_text() == FRAG_TEXT and not (fr / LIVE).exists()


@pytest.mark.parametrize("moved", ["product", "metadata"])
def test_moved_tip_cannot_publish_half_a_migration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, moved: str
) -> None:
    from fr.git_policy import product

    _, ws = drifted(tmp_path)
    fr = quiet.ensure_worktree(ws)
    original = _head(fr)
    origin = tmp_path / "origin.git"
    refs = git(origin, "show-ref")
    record, fetch = product._record_pushed_head, vouch.fetch

    def successor(root: Path, space: Any) -> str | None:
        git(ws, "commit", "-qm", "concurrent work", "--allow-empty")
        return record(root, space)

    def rewind(root: Path, remote: str) -> None:
        fetch(root, remote)
        git(fr, "reset", "--hard", original)

    if moved == "product":
        monkeypatch.setattr(product, "_record_pushed_head", successor)
    else:
        monkeypatch.setattr(vouch, "fetch", rewind)
    with pytest.raises(SettingsError, match="moved"):
        drift.migrate_branch(ws)
    assert git(origin, "show-ref") == refs
    if moved == "product":
        assert git(ws, "log", "-1", "--format=%s").strip() == "concurrent work"


@pytest.mark.parametrize("control", [False, True])
def test_branch_diff_keeps_raw_git_names(tmp_path: Path, control: bool) -> None:
    _, ws = drifted(tmp_path)
    name = FRAG.replace(".yaml", "\rx.yaml") if control else os.fsdecode(b"product-\xff")
    blob = git(ws, "hash-object", "-w", "README.md").strip()
    subprocess.run(
        ["git", "update-index", "-z", "--index-info"],
        cwd=ws,
        check=True,
        input=os.fsencode(f"100644 {blob}\t{name}\0"),
    )
    git(ws, "commit", "-qm", "odd path")
    if control:
        assert name in drift.branch_files(ws)[1]
        with pytest.raises(SettingsError, match="refused"):
            drift.migrate_branch(ws)
        assert (marker_at(ws) or {}).get("placement", "repo") == "repo"
    else:
        drift.migrate_branch(ws)
        _landed(ws, tmp_path / "origin.git")
        assert git(ws, "rev-parse", f"HEAD:{name}").strip() == blob


@pytest.mark.parametrize("retry", ["rewound", "product-moved", "lost", "cancelled", "rejected"])
def test_retry_preserves_the_pending_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, retry: str
) -> None:
    _, ws = drifted(tmp_path)
    fr = quiet.ensure_worktree(ws)
    origin = tmp_path / "origin.git"
    old = _head(fr)
    refs = git(origin, "show-ref")
    run = push.run_git
    fetch = vouch.fetch

    def timeout(
        cwd: Path, args: Sequence[str], *a: Any, **kw: Any
    ) -> subprocess.CompletedProcess[str]:
        if args[0] == "push":
            if retry == "cancelled":
                raise KeyboardInterrupt
            raise subprocess.TimeoutExpired("git push", 120)
        return run(cwd, args, *a, **kw)

    with monkeypatch.context() as patch:
        patch.setattr(push, "run_git", timeout)
        with pytest.raises(
            KeyboardInterrupt if retry == "cancelled" else SettingsError,
            match="publication uncertain",
        ):
            drift.migrate_branch(ws)
    pair = _head(ws), _head(fr)
    assert git(origin, "show-ref") == refs and pair[1] != old
    assert (marker_at(ws) or {}).get("placement", "repo") == "repo"

    def successor(root: Path, remote: str) -> None:
        fetch(root, remote)
        git(ws, "commit", "--allow-empty", "-qm", "concurrent work")

    def lose(
        cwd: Path, args: Sequence[str], *a: Any, **kw: Any
    ) -> subprocess.CompletedProcess[str]:
        result = run(cwd, args, *a, **kw)
        if args[0] == "push":
            assert result.returncode == 0
            raise subprocess.TimeoutExpired("git push", 120)
        return result

    if retry == "rewound":
        git(fr, "reset", "--hard", old)
    elif retry == "product-moved":
        monkeypatch.setattr(vouch, "fetch", successor)
    elif retry == "lost":
        monkeypatch.setattr(push, "run_git", lose)
    elif retry == "rejected":
        _hook(origin / "hooks", "pre-receive", "exit 1")
    if retry in ("lost", "cancelled"):
        drift.migrate_branch(ws)
        _landed(ws, origin)
        assert not git(ws, "for-each-ref", "refs/fr/migrate-branch/", "refs/fr/migrate-metadata/")
    else:
        with pytest.raises(SettingsError) as error:
            drift.migrate_branch(ws)
        assert all(sha in str(error.value) for sha in pair)
        assert git(origin, "show-ref") == refs
        for kind, sha in zip(("branch", "metadata"), pair, strict=True):
            assert git(ws, "rev-parse", f"refs/fr/migrate-{kind}/feat/live").strip() == sha
        if retry == "rejected":
            assert (_head(ws), _head(fr)) == pair


def test_retry_does_not_trust_a_deleted_metadata_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, ws = drifted(tmp_path)
    origin = tmp_path / "origin.git"
    run = push.run_git
    sent = False

    def disconnect(
        cwd: Path, args: Sequence[str], *a: Any, **kw: Any
    ) -> subprocess.CompletedProcess[str]:
        nonlocal sent
        if sent and args[0] == "ls-remote":
            return subprocess.CompletedProcess(args, 1, "", "offline")
        result = run(cwd, args, *a, **kw)
        if args[0] == "push":
            assert result.returncode == 0
            sent = True
            raise subprocess.TimeoutExpired("git push", 120)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(push, "run_git", disconnect)
        with pytest.raises(SettingsError, match="publication uncertain"):
            drift.migrate_branch(ws)
    metadata = _head(quiet.worktree_path(ws))
    assert git(ws, "rev-parse", "refs/remotes/origin/fr").strip() == metadata
    git(origin, "update-ref", "-d", "refs/heads/fr", metadata)
    remaining = git(origin, "show-ref")
    with pytest.raises(SettingsError, match="missing"):
        drift.migrate_branch(ws)
    assert git(origin, "show-ref") == remaining
    assert git(ws, "rev-parse", "refs/fr/migrate-branch/feat/live").strip() == _head(ws)
    assert git(ws, "rev-parse", "refs/fr/migrate-metadata/feat/live").strip() == metadata
    assert (marker_at(ws) or {}).get("placement", "repo") == "repo"


@pytest.mark.parametrize("delete", [False, True])
def test_repeat_send_checks_the_unchanged_metadata_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, delete: bool
) -> None:
    _, ws = drifted(tmp_path)
    origin = tmp_path / "origin.git"
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_DATE", "2026-04-04T12:00:00Z")
    original = _head(ws)
    drift.migrate_branch(ws)
    product = _head(ws)
    metadata = _head(quiet.worktree_path(ws))
    git(ws, "reset", "--hard", original)
    git(origin, "update-ref", "refs/heads/feat/live", original, product)
    run = push.run_git

    def send(
        cwd: Path, args: Sequence[str], *a: Any, **kw: Any
    ) -> subprocess.CompletedProcess[str]:
        if args[0] == "push" and delete:
            git(origin, "update-ref", "-d", "refs/heads/fr", metadata)
        return run(cwd, args, *a, **kw)

    monkeypatch.setattr(push, "run_git", send)
    if delete:
        with pytest.raises(SettingsError, match="publication uncertain"):
            drift.migrate_branch(ws)
        assert not git(origin, "for-each-ref", "refs/heads/fr")
        assert git(ws, "rev-parse", "refs/fr/migrate-metadata/feat/live").strip() == metadata
    else:
        drift.migrate_branch(ws)
        _landed(ws, origin)
    assert git(origin, "rev-parse", "feat/live").strip() == product


def test_reverse_product_hook_refusal_can_retry(tmp_path: Path) -> None:
    from tests.unit.test_placement_drift import back_of
    from tests.unit.test_placement_drift_hardening import quiet_branch

    root, ws = quiet_branch(tmp_path)
    (here,) = (quiet.worktree_path(ws) / "features").glob("*/q")
    rel = back_of(here)
    before = _head(ws)
    hook = _hook(root / ".git/hooks", "pre-commit", "echo stopped >&2; exit 1")
    with pytest.raises(SettingsError, match="stopped"):
        drift.migrate_branch(ws)
    assert _head(ws) == before and not git(ws, "status", "--porcelain")
    assert (here / "acceptance.yaml").read_text() == FRAG_TEXT
    hook.unlink()
    drift.migrate_branch(ws)
    assert git(tmp_path / "origin.git", "show", f"feat/q:{rel}") == FRAG_TEXT
    assert (marker_at(ws) or {}).get("placement") == "repo"
