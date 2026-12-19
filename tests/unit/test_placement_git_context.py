"""A hook's repository is not the checkout a placement read asks about (#2118, #2117)."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fr import archive, archive_preview
from fr.acceptance import amend, local, pin
from fr.acceptance.check import resolve_identity
from fr.acceptance.model import Matrix
from fr.acceptance.report import render_report
from fr.archive import paths_dirty
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.view import _git as view_git
from fr.commands import archive_cmd
from fr.commands.acceptance_cmd import RETIRED_MATRIX_REL, _ids_at
from fr.commands.common import resolve_repo_root
from fr.config import migrate
from fr.git import git_answer, repo_root, status
from fr.git_policy.push import run_git
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.marker import is_linked_worktree
from fr.isolation.runner import subprocess_runner
from fr.isolation.types import IsolationState, load_state, save_state
from fr.placement import move, quiet, stealth
from fr.placement.move_git import MoveError, _commit_tree
from fr.settings import SettingsError
from fr.triage.gitseam import Checkout
from fr.triage.gitseam import git as checkout_git

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import ROW, _home, _row
from tests.unit.settings_repo import git, make_repo

__all__ = ["_home", "clean_quiet"]


@pytest.fixture(autouse=True)
def _sandbox(monkeypatch: pytest.MonkeyPatch) -> None:
    # Fixture construction itself must never stage into the invoking hook's index.
    for key in tuple(os.environ):
        if key.startswith("GIT_") or key == "FR_REPO_ROOT":
            monkeypatch.delenv(key)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")


def _index(root: Path) -> Path:
    return Path(git(root, "rev-parse", "--absolute-git-dir").strip()) / "index"


def _stamp(index: Path) -> tuple[bytes, int]:
    return index.read_bytes(), index.stat().st_mtime_ns


@pytest.mark.parametrize("mode", ["git-dir", "work-tree", "index-only"])
def test_linked_pre_commit_reads_quiet_like_the_shell(
    clean_quiet: CleanProduct, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    product = clean_quiet
    product.feature("a", rows=[_row(ROW)])
    product.merge("a")
    ws = tmp_path / "linked"
    git(product.root, "worktree", "add", "-qb", "fix/hook", str(ws), "main")
    config = quiet.ensure_config_worktree(ws)
    assert config is not None
    (ws / ".fr").mkdir(exist_ok=True)
    (ws / ".fr/settings.yaml").write_text("not: the configuration branch\n")
    for key in ("FR_SKIP_MIGRATION", "FR_REPO_ROOT"):
        monkeypatch.delenv(key, raising=False)
    cmd = [sys.executable, "-P", "-m", "fr", "acceptance", "check", "--no-fetch"]
    shell = subprocess.run(cmd, cwd=ws, capture_output=True, text=True)
    assert shell.returncode == 0 and ROW in shell.stdout, shell.stdout + shell.stderr

    # Leave unrelated staging in the real index; commit only through a private one.
    (ws / "later").write_text("staged\n")
    git(ws, "add", "later")
    index = _index(ws)
    before = _stamp(index)
    private = tmp_path / "caller-index"
    monkeypatch.setenv("GIT_INDEX_FILE", str(private))
    monkeypatch.setenv("GIT_DIR", str(index.parent))
    git(ws, "read-tree", "HEAD")
    (ws / "now").write_text("commit this\n")
    git(ws, "add", "now")
    assert quiet.require_current_config_worktree(ws) == config
    assert quiet.fr_worktree_problem(product.wt) is None
    hook = product.root / ".git/hooks/pre-commit"
    output = tmp_path / "answer"
    hook.write_text(
        "#!/bin/sh\nset -eu\n"
        'test -n "$GIT_DIR" && test -n "$GIT_INDEX_FILE" || exit 99\n'
        + ("unset GIT_DIR GIT_WORK_TREE\n" if mode == "index-only" else "")
        + ('export GIT_WORK_TREE="$PWD"\n' if mode == "work-tree" else "")
        + f"{shlex.join(cmd)} > {shlex.quote(str(output))}\n"
    )
    hook.chmod(0o755)
    commit = subprocess.run(
        ["git", "commit", "-qm", "hook"], cwd=ws, capture_output=True, text=True
    )
    assert commit.returncode == 0, commit.stderr
    assert output.read_text() == shell.stdout
    assert git(ws, "show", "--format=", "--name-only", "HEAD").strip() == "now"
    assert _stamp(index) == before


def test_explicit_checkout_and_private_index_win(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    other = tmp_path / "other"
    git(root, "worktree", "add", "-qb", "other", str(other))
    (other / "sub").mkdir()
    (tmp_path / "caller").mkdir()
    caller = make_repo(tmp_path / "caller")
    (caller / "pending").write_text("pending\n")
    git(caller, "add", "pending")
    before = {i: _stamp(i) for i in (_index(caller), _index(other))}
    with monkeypatch.context() as hook:
        for key, path in {
            "GIT_DIR": caller / ".git",
            "GIT_WORK_TREE": caller,
            "GIT_COMMON_DIR": caller / ".git",
            "GIT_INDEX_FILE": _index(caller),
            "GIT_OBJECT_DIRECTORY": caller / ".git/objects",
        }.items():
            hook.setenv(key, str(path))
        hook.setenv("GIT_AUTHOR_NAME", "fixture")
        assert resolve_repo_root(other / "sub") == repo_root(other) == other.resolve()
        assert git_answer(other, "branch", "--show-current").stdout.strip() == "other"
        assert view_git(other, ["ls-files"]) == b"README.md\n"
        made = _commit_tree(other, None, [], {"only": ("100644", b"own")}, "private", None)
        objects = tmp_path / "private-objects"
        objects.mkdir()
        blob = (
            view_git(
                other,
                ["hash-object", "-w", "--stdin"],
                b"private blob",
                env={"GIT_OBJECT_DIRECTORY": str(objects)},
            )
            .decode()
            .strip()
        )
        assert (objects / blob[:2] / blob[2:]).is_file()
        assert os.environ["GIT_WORK_TREE"] == str(caller)
    assert git(other, "ls-tree", "--name-only", made).strip() == "only"
    assert git(other, "show", "-s", "--format=%an", made).strip() == "fixture"
    assert {i: _stamp(i) for i in before} == before


def _sibling(root: Path, branch: str) -> Path:
    ws = root.parent / branch
    git(root, "worktree", "add", "-qb", branch, str(ws))
    save_state(
        IsolationState(
            repo_root=root,
            branch=branch,
            worktree=ws,
            profile="worktree",
            created_at="2026-01-01T00:00:00Z",
        )
    )
    return ws


def test_move_reports_only_changed_siblings_without_refreshing_any_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    siblings = [_sibling(root, name) for name in ("clean", "staged", "dirty")]
    for ws in siblings[1:]:
        (ws / "edit").write_text("original\n")
        git(ws, "add", "edit")
        git(ws, "commit", "-qm", "tracked")
        (ws / "edit").write_text("changed\n")
    git(siblings[1], "add", "edit")
    for ws in siblings:
        # Same bytes, stale stat cache: an ordinary status would refresh it.
        os.utime(ws / "README.md", (1000000000, 1000000000))
    before = {i: _stamp(i) for i in map(_index, siblings)}
    monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "1")
    assert sorted(move.dirty_workspaces(root)) == sorted(
        f"{w} ({w.name}): edit" for w in siblings[1:]
    )
    assert {i: _stamp(i) for i in before} == before
    monkeypatch.setenv("GIT_DIR", str(root / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(root))
    monkeypatch.setenv("GIT_INDEX_FILE", str(root / ".git/index"))
    assert sorted(move.dirty_workspaces(root)) == sorted(
        f"{w} ({w.name}): edit" for w in siblings[1:]
    )
    assert {i: _stamp(i) for i in before} == before


def test_foreign_probes_see_sibling_staging_and_respect_its_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    ws = _sibling(root, "foreign")
    (ws / "pending").write_text("staged")
    git(ws, "add", "pending")
    os.utime(ws / "README.md", (1000000000, 1000000000))
    index = _index(ws)
    before = _stamp(index)
    monkeypatch.setenv("GIT_DIR", str(root / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(root / ".git/index"))
    monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "1")
    args = ["status", "--porcelain"]
    assert paths_dirty(root, ws / "pending")
    assert run_git(ws, args).stdout == "A  pending\n"
    assert checkout_git(args, ws) == "A  pending\n"
    assert subprocess_runner(["git", *args], cwd=ws).stdout == "A  pending\n"
    assert _stamp(index) == before
    lock = index.with_suffix(".lock")
    lock.write_bytes(b"held")
    (ws / "pending").write_text("changed")
    assert run_git(ws, ["add", "pending"]).returncode != 0
    assert lock.read_bytes() == b"held" and _stamp(index) == before
    lock.unlink()
    assert run_git(ws, ["add", "pending"]).returncode == 0
    assert git_answer(ws, "show", ":pending").stdout == "changed"


def test_failed_sibling_status_is_not_clean(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    sibling = _sibling(root, "unreadable")
    _index(sibling).write_bytes(b"corrupt")
    with pytest.raises(MoveError, match="status"):
        move.dirty_workspaces(root)


def test_selective_commit_hook_archives_only_in_scratch(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    live = Path(ARTIFACT_ROOT) / "journals/debug/demo.md"
    (root / live).parent.mkdir(parents=True)
    (root / live).write_text("<!-- fr:journal-schema=6 -->\n# Journal: demo\n")
    git(root, "add", str(live))
    git(root, "commit", "-qm", "journal")
    ws = _sibling(root, "linked")
    (ws / "README.md").write_text("wanted\n")
    (ws / "later").write_text("pending\n")
    git(ws, "add", "later")
    code = (
        "from pathlib import Path\n"
        "from fr.archive import archive_journal, merge_evidence\n"
        "from fr.commands.archive_cmd import _dry_run\n"
        f"assert merge_evidence(Path({str(root)!r}), fetch=True).fetched\n"
        "def move():\n"
        "    archive_journal(Path.cwd(), 'debug', 'demo')\n"
        "_dry_run(move, (), {})\n"
    )
    hook = root / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexec " + shlex.join([sys.executable, "-P", "-c", code]) + "\n")
    hook.chmod(0o755)
    done = subprocess.run(
        ["git", "commit", "-qm", "selective", "--only", "--", "README.md"],
        cwd=ws,
        text=True,
        capture_output=True,
        env={**os.environ, "GIT_DIR": str(_index(ws).parent), "GIT_WORK_TREE": str(ws)},
    )
    assert done.returncode == 0, done.stderr
    assert (ws / live).is_file()
    assert git(ws, "show", "--format=", "--name-only", "HEAD").strip() == "README.md"
    assert git(ws, "diff", "--cached", "--name-only").strip() == "later"
    assert (root / ".git/FETCH_HEAD").exists() and not _index(ws).with_name("FETCH_HEAD").exists()


def test_product_reads_do_not_follow_a_foreign_hook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    (tmp_path / "second").mkdir()
    other = make_repo(tmp_path / "second")
    plan = other / ARTIFACT_ROOT / "plans/requested/_meta.yaml"
    plan.parent.mkdir(parents=True)
    plan.write_text("invalid: plan\n")
    (other / "README.md").write_text("requested\n")
    git(other, "add", ".")
    git(other, "commit", "-qm", "other")
    git(other, "push", "-q")
    sha = git(other, "rev-parse", "HEAD:README.md").strip()
    monkeypatch.setenv("GIT_DIR", str(root / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(root))
    assert amend.fetch_default(other, "origin/main") is None
    assert (other / ".git/FETCH_HEAD").exists() and not (root / ".git/FETCH_HEAD").exists()
    assert local.head_blobs(other, ["README.md"]) == {"README.md": sha}
    assert pin._committed_text(other, "README.md") == "requested\n"
    assert archive.merge_evidence(other, fetch=False).unparsed_on_ref == ("requested",)


@pytest.mark.parametrize("probe", ["identity", "legacy", "stamp", "marker"])
def test_checkout_metadata_ignores_hook_selectors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, probe: str
) -> None:
    root = make_repo(tmp_path)
    ws = _sibling(root, "linked")
    (tmp_path / "target").mkdir()
    target = make_repo(tmp_path / "target")
    legacy = target / RETIRED_MATRIX_REL
    legacy.parent.mkdir(parents=True)
    legacy.write_text("rows: [{id: older}]\n")
    git(target, "add", ".")
    git(target, "commit", "-qm", "legacy")
    stamp = git(target, "log", "-1", "--format=%cs %h").strip()
    monkeypatch.setenv("GIT_DIR", str(_index(ws).parent))
    monkeypatch.setenv("GIT_COMMON_DIR", str(root / ".git"))
    if probe == "identity":
        assert resolve_identity(Matrix(), target) == ("target", "origin")
    elif probe == "legacy":
        assert _ids_at(target, "HEAD") == {"older"}
    elif probe == "stamp":
        assert stamp in render_report(Matrix(), target, target, "..", "github", "main")
    else:
        assert not is_linked_worktree(target)
        monkeypatch.setenv("GIT_DIR", str(root / ".git"))
        assert is_linked_worktree(ws)


@pytest.mark.parametrize("kind", ["explicit", "passthrough", "absolute"])
def test_runner_respects_index_ownership(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    root = make_repo(tmp_path)
    ws = _sibling(root, "linked")
    state = load_state(root, "linked")
    assert state is not None
    private = tmp_path / "private"
    env = {"PATH": os.environ["PATH"], "GIT_INDEX_FILE": str(private)}
    subprocess.run(["git", "read-tree", "HEAD"], cwd=ws, env=env, check=True)
    (ws / "README.md").write_text("wanted\n")
    before = _stamp(_index(ws))
    args = ["add", "README.md"]
    with monkeypatch.context() as hook:
        if kind == "absolute":
            hook.setenv("GIT_DIR", str(root / ".git"))
            hook.setenv("GIT_WORK_TREE", str(root))
            binary = shutil.which("git")
            assert binary
            subprocess_runner([binary, *args], cwd=ws, check=True)
        elif kind == "explicit":
            subprocess_runner(["git", *args], cwd=ws, env=env, check=True)
        else:
            hook.setenv("GIT_INDEX_FILE", str(private))
            assert HostWorktreeTarget(root).exec(state, ["git", *args]) == 0
    assert git(root, "show", ":README.md") == "x\n"
    if kind == "absolute":
        assert git(ws, "show", ":README.md") == "wanted\n"
    else:
        assert _stamp(_index(ws)) == before
        monkeypatch.setenv("GIT_INDEX_FILE", str(private))
        assert git(ws, "show", ":README.md") == "wanted\n"


def test_untracked_files_and_nested_worktrees_cannot_hide_changes(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    ws = _sibling(root, "linked")
    git(root, "config", "status.showUntrackedFiles", "no")
    (ws / "pending").write_text("untracked\n")
    assert move.dirty_workspaces(root) == [f"{ws} (linked): pending"]
    assert paths_dirty(root, ws / "pending")
    assert status(ws) == "?? pending"
    (root / "pending").write_text("untracked\n")
    assert Checkout(ws).dirty_paths() == ("pending",)
    nested = root / "nested"
    git(root, "worktree", "add", "-qb", "nested", str(nested))
    assert not paths_dirty(root, nested / "README.md")
    (nested / "README.md").write_text("changed\n")
    git(nested, "add", "README.md")
    assert paths_dirty(root, nested / "README.md")
    assert paths_dirty(root, Path("nested/README.md"))


@pytest.mark.parametrize("probe", ["usage", "preview", "tracked", "source"])
def test_diff_preflights_do_not_refresh_the_index(tmp_path: Path, probe: str) -> None:
    root = make_repo(tmp_path)
    ws = _sibling(root, "linked")
    target = ws / "README.md"
    os.utime(target, (1000000000, 1000000000))
    before = _stamp(_index(ws))
    if probe == "usage":
        assert not archive_cmd._edited_in_worktree(ws, target)
    elif probe == "preview":
        with archive_preview.scratch_checkout(ws) as scratch:
            assert (scratch / "README.md").read_text() == "x\n"
    elif probe == "tracked":
        assert "README.md" in migrate._clean_tracked(ws)
    else:
        assert migrate.source_text(ws, target) == "x\n"
    assert _stamp(_index(ws)) == before


@pytest.mark.parametrize("raw", [b"unrelated-\xff", b"unrelated-\rname"])
def test_foreign_probes_preserve_git_path_bytes(tmp_path: Path, raw: bytes) -> None:
    root = make_repo(tmp_path)
    ws = _sibling(root, "linked")
    blob = git(root, "rev-parse", "HEAD:README.md").strip()
    name = os.fsdecode(raw)
    git(root, "update-index", "--add", "--cacheinfo", "100644", blob, name)
    git(root, "update-index", "--skip-worktree", "--", name)
    before = _stamp(_index(root))
    assert migrate._clean_tracked(root) == {"README.md"}
    assert Checkout(ws).dirty_paths() == (name,)
    assert _stamp(_index(root)) == before
    git(root, "commit", "-qm", "index-only path")
    before = _stamp(_index(root))
    assert migrate._clean_tracked(root) == {"README.md", name}
    assert _stamp(_index(root)) == before


def test_unreadable_foreign_indexes_refuse_probes(clean_quiet: CleanProduct) -> None:
    config = quiet.ensure_config_worktree(clean_quiet.root)
    assert config is not None
    wt = clean_quiet.wt
    _index(config).write_bytes(b"corrupt")
    _index(wt).write_bytes(b"corrupt")
    with pytest.raises(SettingsError, match="status"):
        quiet.require_current_config_worktree(clean_quiet.root)
    assert "status" in (quiet.fr_worktree_problem(wt) or "")
    with pytest.raises(SettingsError, match="status"):
        stealth._dirty_elsewhere(wt, [])
    with pytest.raises(SettingsError, match="tracked files"):
        migrate._clean_tracked(wt)
    with pytest.raises(archive.GitStatusError):
        archive_cmd._porcelain(wt)
    with pytest.raises(archive.GitStatusError):
        archive_cmd._edited_in_worktree(wt, wt / "file")
