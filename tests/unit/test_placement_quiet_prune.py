"""`ensure_worktree` never prunes another worktree (review pr1431-n1).

In devcontainer mode the container sees the common git dir (bind-mounted at its host
path) and its own workspace, never the host's other worktrees. A global `git worktree
prune` run there deregisters every one of them, because their paths do not exist from
the container's view. A directory renamed away stands in for "not mounted" here: git only
stats the path. Origins are LOCAL bare repos.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest
from fr.placement.quiet import ensure_config_worktree, ensure_worktree, worktree_path

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_quiet import QUIET, push_fr_branch, push_quiet_switch


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    return home


def _registered(repo: Path) -> set[str]:
    out = git(repo, "worktree", "list", "--porcelain")
    return {
        str(Path(line.removeprefix("worktree ")).resolve())
        for line in out.splitlines()
        if line.startswith("worktree ")
    }


def test_an_unmounted_worktree_survives_the_fr_worktree_being_created(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    push_fr_branch(repo, QUIET)
    other = tmp_path / "other-workspace"
    git(repo, "worktree", "add", "-q", str(other), "-b", "feat/other")
    hidden = tmp_path / "other-workspace.unmounted"
    other.rename(hidden)  # the container's view: the path is not there
    try:
        ensure_worktree(repo)
    finally:
        hidden.rename(other)
    assert str(other.resolve()) in _registered(repo)
    assert git(other, "status", "--porcelain") == ""  # still a working git checkout


def test_a_deleted_fr_worktree_is_recreated(tmp_path: Path) -> None:
    """The case the prune existed for: the fr worktree's directory was removed, so git
    still registers it and `worktree add` would refuse. Only that entry is cleared."""
    repo = make_repo(tmp_path)
    push_fr_branch(repo, QUIET)
    path = ensure_worktree(repo)
    shutil.rmtree(path)
    other = tmp_path / "other-workspace"
    git(repo, "worktree", "add", "-q", str(other), "-b", "feat/other")
    hidden = tmp_path / "other-workspace.unmounted"
    other.rename(hidden)
    try:
        again = ensure_worktree(repo)
    finally:
        hidden.rename(other)
    assert again == worktree_path(repo)
    assert (again / "settings.yaml").is_file()
    assert {str(again.resolve()), str(other.resolve())} <= _registered(repo)


def test_a_locked_stale_fr_entry_is_left_alone(tmp_path: Path) -> None:
    """`git worktree prune` never removes a locked entry; neither does fr."""
    repo = make_repo(tmp_path)
    push_fr_branch(repo, QUIET)
    path = ensure_worktree(repo)
    git(repo, "worktree", "lock", str(path))
    shutil.rmtree(path)
    with pytest.raises(Exception, match="cannot create"):
        ensure_worktree(repo)
    assert str(path.resolve()) in _registered(repo)


# --------------------------- gh#1992: registered from a container, at ITS $HOME


@pytest.fixture
def container_made(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict[str, Path]]:
    """A repo whose `fr` and `fr-config` worktrees were created in a container: registered
    in the shared git dir at paths this host does not have."""
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    host = str(tmp_path / "home")
    inside = tmp_path / "container/home"
    inside.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(inside))
    made = {"fr": ensure_worktree(repo)}
    config = ensure_config_worktree(repo)
    assert config is not None
    made["fr-config"] = config
    (tmp_path / "container").rename(tmp_path / "gone")
    monkeypatch.setenv("HOME", host)
    monkeypatch.setattr("fr.isolation.where.container_evidence", lambda: False)
    return repo, made


def test_the_host_replaces_worktrees_a_container_registered(
    tmp_path: Path,
    container_made: tuple[Path, dict[str, Path]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo, made = container_made
    path = ensure_worktree(repo)
    config = ensure_config_worktree(repo)
    assert (path / ".git").is_file() and config is not None and (config / ".git").is_file()
    assert git(path, "symbolic-ref", "HEAD").strip() == "refs/heads/fr"
    err = capsys.readouterr().err
    assert str(made["fr"]) in err and str(made["fr-config"]) in err  # said, never silent


def test_a_container_that_comes_back_never_shares_the_hosts_worktree(
    tmp_path: Path, container_made: tuple[Path, dict[str, Path]]
) -> None:
    """Review d-r1: with its entry deleted, git gave the same admin dir to the host's new
    worktree, and the container's next commit undid the host's."""
    repo, made = container_made
    path = ensure_worktree(repo)
    (path / "evidence").write_text("the host's\n")
    git(path, "add", "evidence")
    git(path, "commit", "-qm", "evidence")
    (tmp_path / "gone").rename(tmp_path / "container")
    old = made["fr"]
    assert git(old, "rev-parse", "--git-dir") != git(path, "rev-parse", "--git-dir")
    assert git(old, "status", "--porcelain") == ""  # its own files, against its own commit
    assert git(old, "rev-parse", "--abbrev-ref", "HEAD").strip() == "HEAD"
    (old / "late").write_text("the container's\n")
    git(old, "add", "-A")
    git(old, "commit", "-qm", "late")
    assert git(repo, "show", "fr:evidence") == "the host's\n"
    assert git(path, "status", "--porcelain") == ""


def test_a_worktree_this_user_may_not_look_at_keeps_its_branch(
    tmp_path: Path, container_made: tuple[Path, dict[str, Path]]
) -> None:
    """Another account's home: unreadable is not missing."""
    repo, made = container_made
    (tmp_path / "gone").rename(tmp_path / "container")
    closed = tmp_path / "container/home"
    closed.chmod(0)
    try:
        with pytest.raises(Exception, match="already .*worktree"):
            ensure_worktree(repo)
    finally:
        closed.chmod(0o755)
    assert git(made["fr"], "symbolic-ref", "HEAD").strip() == "refs/heads/fr"


def test_a_container_never_forgets_the_hosts_worktree(
    container_made: tuple[Path, dict[str, Path]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """There, a path that is missing may be the host's live worktree (pr1431-n1)."""
    repo, made = container_made
    monkeypatch.setattr("fr.isolation.where.container_evidence", lambda: True)
    with pytest.raises(Exception, match="already .*worktree"):
        ensure_worktree(repo)
    assert str(made["fr"].resolve()) in _registered(repo)


def test_a_locked_container_registration_is_left_alone(
    container_made: tuple[Path, dict[str, Path]],
) -> None:
    repo, made = container_made
    git(repo, "worktree", "lock", str(made["fr"]))
    with pytest.raises(Exception, match="already .*worktree"):
        ensure_worktree(repo)


def test_a_worktree_someone_made_elsewhere_is_left_alone(tmp_path: Path) -> None:
    """Not at a path fr gives its own worktree (an unmounted disk, say): the refusal stands."""
    repo = make_repo(tmp_path)
    push_fr_branch(repo, QUIET)
    other = tmp_path / "disk/mine"
    git(repo, "worktree", "add", "-q", "-b", "fr", str(other), "origin/fr")
    (tmp_path / "disk").rename(tmp_path / "unmounted")
    with pytest.raises(Exception, match="already .*worktree"):
        ensure_worktree(repo)
    assert str(other.resolve()) in _registered(repo)


def test_a_live_worktree_registered_by_a_relative_path_keeps_its_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review d-r9: git may record the path relative to the entry itself
    (`worktree.useRelativePaths`); read against the working directory it looks absent."""
    repo = make_repo(tmp_path)
    push_fr_branch(repo, QUIET)
    monkeypatch.setattr("fr.isolation.where.container_evidence", lambda: False)
    monkeypatch.setenv("HOME", str(tmp_path / "one"))
    live = ensure_worktree(repo)
    common = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    (entry,) = (common / "worktrees").glob("fr*")
    (entry / "gitdir").write_text(os.path.relpath(live.resolve() / ".git", entry.resolve()) + "\n")
    monkeypatch.setenv("HOME", str(tmp_path / "two"))
    with pytest.raises(Exception, match="already .*worktree"):
        ensure_worktree(repo)
    assert git(live, "symbolic-ref", "HEAD").strip() == "refs/heads/fr"


def test_a_container_never_clears_the_hosts_relative_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review d-r12: a relative path read from the mounted clone can name the container's own
    path, where nothing is; the entry is still the host's live worktree."""
    repo = make_repo(tmp_path)
    push_fr_branch(repo, QUIET)
    live = ensure_worktree(repo)
    common = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    (entry,) = (common / "worktrees").glob("fr*")
    (entry / "gitdir").write_text(os.path.relpath(live.resolve() / ".git", entry.resolve()) + "\n")
    hidden = tmp_path / "unmounted"
    live.rename(hidden)
    monkeypatch.setattr("fr.isolation.where.container_evidence", lambda: True)
    with pytest.raises(Exception, match="cannot create"):
        ensure_worktree(repo)
    assert entry.is_dir()
