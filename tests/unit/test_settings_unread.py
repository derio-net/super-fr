"""A git that is there but does not answer is no answer: the settings are refused, never the
defaults (super-fr#2253). A missing git, and no repository, keep the defaults."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.config.space import config_space
from fr.git_policy.writer import refuse_unattended_under_ask
from fr.placement import quiet
from fr.settings import SettingsError, load_settings
from fr.settings import load as settings_load
from fr.settings.load import default_commit, read_at_default

from tests.unit.settings_repo import git, land_on_main, make_repo
from tests.unit.test_placement_quiet import push_quiet_switch

ASK = "git:\n  push: ask\n"


@pytest.fixture(params=["repo", "quiet"])
def asking(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    root = make_repo(tmp_path)
    if request.param == "quiet":
        push_quiet_switch(root, f"placement: quiet\n{ASK}")
    else:
        land_on_main(root, ASK)
    return root


def _answer_exit(monkeypatch: pytest.MonkeyPatch, code: int, *words: str) -> None:
    """The git call whose arguments hold *words* exits *code* and prints nothing."""
    real = subprocess.run

    def run(argv: Any, *args: Any, **kwargs: Any) -> Any:
        if all(w in argv for w in words):
            return subprocess.CompletedProcess(argv, code, "", "")
        return real(argv, *args, **kwargs)

    monkeypatch.setattr("fr.git.subprocess.run", run)
    quiet._CACHE.clear()
    settings_load._CACHE.clear()


def _break_call(monkeypatch: pytest.MonkeyPatch, nth: int | None, error: Exception) -> list[int]:
    """Git call number *nth* (every one for None) raises *error*; the calls are counted."""
    real, calls = subprocess.run, [0]

    def run(argv: Any, *args: Any, **kwargs: Any) -> Any:
        calls[0] += 1
        if nth is None or calls[0] == nth:
            raise error
        return real(argv, *args, **kwargs)

    monkeypatch.setattr("fr.git.subprocess.run", run)
    quiet._CACHE.clear()
    settings_load._CACHE.clear()
    return calls


def test_no_single_slow_git_call_lifts_the_ask_hold(
    asking: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whichever call times out, the driver still holds the repo, and a later read is right."""
    for nth in range(1, 60):
        with monkeypatch.context() as patch:
            calls = _break_call(patch, nth, subprocess.TimeoutExpired(["git"], 30))
            assert refuse_unattended_under_ask(asking) is not None, f"call {nth}"
        assert load_settings(asking).settings.git.push == "ask", f"after call {nth}"
        if calls[0] < nth:
            break
    else:
        pytest.fail("the read never ran to its end")
    assert nth > 2


@pytest.mark.parametrize(
    "error", [subprocess.TimeoutExpired(["git"], 30), PermissionError("denied")]
)
@pytest.mark.parametrize(
    "read", [load_settings, default_commit, lambda root: read_at_default(root, "README.md")]
)
def test_a_git_that_does_not_answer_is_refused_by_every_reader(
    asking: Path, monkeypatch: pytest.MonkeyPatch, error: Exception, read: Any
) -> None:
    _break_call(monkeypatch, None, error)
    with pytest.raises(SettingsError, match=r"did not finish|could not run git"):
        read(asking)


def test_a_repository_git_cannot_read_is_not_no_repository(asking: Path) -> None:
    (asking / ".git" / "config").write_text("[broken\n")
    with pytest.raises(SettingsError, match="config"):
        load_settings(asking)
    assert refuse_unattended_under_ask(asking) is not None


@pytest.mark.parametrize("code", [-9, 128])
@pytest.mark.parametrize("asking", ["quiet"], indirect=True)
def test_a_git_killed_while_it_reads_the_origin_is_not_no_origin(
    asking: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """Review d-r1: only exit 1 is "not configured", and nothing wrong is remembered."""
    with monkeypatch.context() as patch:
        _answer_exit(patch, code, "remote.origin.url")
        assert refuse_unattended_under_ask(asking) is not None
    assert load_settings(asking).settings.git.push == "ask"


@pytest.mark.parametrize("asking", ["quiet"], indirect=True)
def test_a_git_missing_for_a_moment_leaves_no_answer_behind(
    asking: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review d-r1: an fr that runs while git is upgraded reads the placement right after."""
    with monkeypatch.context() as patch:
        _break_call(patch, None, FileNotFoundError("git"))
        assert config_space(asking).placement == "repo"
    assert config_space(asking).placement == "quiet"
    assert load_settings(asking).settings.git.push == "ask"


@pytest.mark.parametrize("asking", ["quiet"], indirect=True)
def test_a_switch_ref_the_filesystem_will_not_give_is_refused(
    asking: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review d-r3: with no old `origin/fr` ref beside it, nothing else would refuse."""
    git(asking, "update-ref", "-d", "refs/remotes/origin/fr")
    quiet._CACHE.clear()
    real = Path.read_text

    def read_text(self: Path, *args: Any, **kwargs: Any) -> str:
        if self.name == "fr-config":
            raise OSError(5, "Input/output error")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    with pytest.raises(SettingsError, match="Input/output error"):
        load_settings(asking)
    assert refuse_unattended_under_ask(asking) is not None


@pytest.mark.parametrize("asking", ["quiet"], indirect=True)
def test_an_empty_switch_ref_is_not_no_switch(asking: Path) -> None:
    """Review d-r6: what a crash leaves behind."""
    git(asking, "update-ref", "-d", "refs/remotes/origin/fr")
    (asking / ".git" / "refs/remotes/origin/fr-config").write_text("")
    quiet._CACHE.clear()
    assert "fr-config" in str(refuse_unattended_under_ask(asking))


@pytest.mark.parametrize("code", [-9, 128])
def test_a_killed_read_of_a_reftables_ref_is_not_no_ref(
    asking: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """Review d-r6."""
    monkeypatch.setattr(quiet, "_reftable", lambda _common: True)
    _answer_exit(monkeypatch, code, "refs/remotes/origin/fr-config")
    with pytest.raises(SettingsError, match="reftable"):
        load_settings(asking)


@pytest.mark.parametrize("text", ["", "garbage\n", None], ids=["empty", "garbage", "unreadable"])
def test_a_broken_local_default_branch_is_not_no_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str | None
) -> None:
    """Review d-r6: git itself answers "no such ref" for each of them."""
    root = _alone(tmp_path)
    ref = root / ".git" / "refs" / "heads" / "main"
    if text is None:
        ref.chmod(0)
        if os.access(ref, os.R_OK):
            pytest.skip("this user reads any file")
    else:
        ref.write_text(text)
    settings_load._CACHE.clear()
    assert "refs/heads/main" in str(refuse_unattended_under_ask(root))


@pytest.mark.parametrize("asking", ["repo"], indirect=True)
@pytest.mark.parametrize("text", ["", "garbage\n", None], ids=["empty", "garbage", "unreadable"])
def test_a_broken_sole_tracking_ref_is_not_a_remote_never_fetched(
    asking: Path, text: str | None
) -> None:
    """Review d-r7: `for-each-ref` skips it and exits 0."""
    ref = asking / ".git" / "refs" / "remotes" / "origin" / "main"
    if text is None:
        ref.chmod(0)
        if os.access(ref, os.R_OK):
            pytest.skip("this user reads any file")
    else:
        ref.write_text(text)
    settings_load._CACHE.clear()
    _follow_the_remedy(asking)


def _beside(root: Path, *names: str) -> str:
    """Older remote branches *names*, whose commit has no settings file; their commit."""
    old = git(root, "commit-tree", "-m", "old", git(root, "mktree").strip()).strip()
    for name in names:
        git(root, "update-ref", f"refs/remotes/origin/{name}", old)
    return old


@pytest.mark.parametrize("asking", ["repo"], indirect=True)
@pytest.mark.parametrize("text", ["", "garbage\n"], ids=["empty", "garbage"])
@pytest.mark.parametrize("other", [False, True])
def test_a_broken_main_is_not_passed_over_for_another_branch(
    asking: Path, text: str, other: bool
) -> None:
    """Review d-r9: with no `origin/HEAD`, `develop` would be taken for the default. Review
    d-r16: nor once the remedy was followed while *other* broken ref still stopped the fetch."""
    _beside(asking, "develop", "master")
    git(asking, "remote", "set-head", "origin", "-d")
    assert load_settings(asking).ref == "refs/remotes/origin/main"
    (asking / ".git/refs/remotes/origin/main").write_text(text)
    if other:
        _beside(asking, "feature/x")
        (asking / ".git/refs/remotes/origin/feature/x").write_text("")
    _follow_the_remedy(asking)


@pytest.mark.parametrize("asking", ["repo"], indirect=True)
def test_a_usual_clones_broken_main_is_named_with_its_remedy(asking: Path) -> None:
    """Review d-r17: git blames `origin/HEAD`, which no fetch or `set-head` repairs."""
    _beside(asking, "develop")
    git(asking, "remote", "set-head", "origin", "main")
    (asking / ".git/refs/remotes/origin/main").write_text("")
    _follow_the_remedy(asking)


@pytest.mark.parametrize("asking", ["repo"], indirect=True)
@pytest.mark.parametrize("name", [b"a-caf\xe9", b"z-caf\xe9"], ids=["first", "last"])
def test_a_branch_name_that_is_not_utf8_is_no_crash(asking: Path, name: bytes) -> None:
    """Review d-r19: anyone may push one, to a repo whose default is not `main` too."""
    git(asking, "update-ref", "refs/remotes/origin/master", "refs/remotes/origin/main")
    git(asking, "remote", "set-head", "origin", "-d")
    git(asking, "update-ref", "-d", "refs/remotes/origin/main")
    git(asking, "pack-refs", "--all")
    sha = git(asking, "rev-parse", "refs/remotes/origin/master").strip().encode()
    packed = asking / ".git" / "packed-refs"
    head, *refs = packed.read_bytes().splitlines()
    refs = [r for r in refs if not r.startswith(b"^")]
    refs.append(sha + b" refs/remotes/origin/" + name)
    packed.write_bytes(b"\n".join([head, *sorted(refs, key=lambda r: r[41:]), b""]))
    assert (
        name
        in subprocess.run(
            ["git", "for-each-ref"], cwd=asking, check=True, capture_output=True
        ).stdout
    )
    found = load_settings(asking)
    assert (found.ref, found.settings.git.push) == ("refs/remotes/origin/master", "ask")


@pytest.mark.parametrize("asking", ["repo"], indirect=True)
def test_what_is_no_ref_or_no_candidate_refuses_nothing(asking: Path) -> None:
    """A file manager's file, and a broken branch that could not be the default."""
    remote = asking / ".git/refs/remotes/origin"
    (remote / ".DS_Store").write_text("x")
    _beside(asking, "master", "feature/x")
    git(asking, "remote", "set-head", "origin", "-d")
    git(asking, "update-ref", "-d", "refs/remotes/origin/main")
    (remote / "feature/x").write_text("")
    assert load_settings(asking).ref == "refs/remotes/origin/master"
    for name in ("master", "feature/x"):
        (remote / name).unlink()
    assert load_settings(asking).source == "defaults"


def _follow_the_remedy(root: Path) -> None:
    """Review d-r13: a fetch alone fails on the broken file, so the refusal's own commands
    are run, and the hold is read again."""
    refusal = str(refuse_unattended_under_ask(root))
    assert "refs/remotes/origin/main" in refusal
    commands = re.findall(r"`((?:rm|git fetch) [^`]+)`", refusal)
    assert len(commands) == 2, refusal
    for command in commands:
        subprocess.run(command, shell=True, cwd=root, check=True, capture_output=True)
    assert load_settings(root).settings.git.push == "ask"


@pytest.mark.parametrize("asking", ["repo"], indirect=True)
def test_a_repo_whose_only_well_known_branch_is_the_last_one_is_read(asking: Path) -> None:
    _beside(asking, "develop")
    git(asking, "remote", "set-head", "origin", "-d")
    git(asking, "update-ref", "-d", "refs/remotes/origin/main")
    assert load_settings(asking).ref == "refs/remotes/origin/develop"


@pytest.mark.parametrize("part", ["HEAD", "refs", "objects", ""])
@pytest.mark.parametrize("below", [False, True])
def test_a_repository_git_does_not_recognise_is_not_no_repository(
    asking: Path, part: str, below: bool
) -> None:
    """Review d-r10: git says "not a git repository" of each, and nothing wrong is kept."""
    quiet_repo = config_space(asking).placement == "quiet"
    quiet._CACHE.clear()
    broken = asking / ".git" / part
    mode = broken.stat().st_mode
    (asking / "sub").mkdir()
    at = asking / "sub" if below else asking
    broken.chmod(0)
    try:
        if os.access(broken, os.R_OK):
            pytest.skip("this user reads any file")
        assert refuse_unattended_under_ask(at) is not None
        assert refuse_unattended_under_ask(asking) is not None
        if quiet_repo:  # under `repo` no ref names another placement, whatever git says
            with pytest.raises(SettingsError):
                config_space(asking)
    finally:
        broken.chmod(mode)
    assert load_settings(asking).settings.git.push == "ask"


def test_a_directory_below_an_empty_dot_git_or_a_ceiling_is_no_repository(
    asking: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plain = tmp_path / "plain" / "sub"
    plain.mkdir(parents=True)
    (tmp_path / "plain" / ".git").mkdir()
    assert load_settings(plain).source == "defaults"
    (asking / "sub").mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(asking.resolve()))
    assert load_settings(asking / "sub").source == "defaults"


def test_a_directory_below_a_linked_worktree_and_a_ceiling_is_no_repository(
    asking: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review d-r14: its `.git` is a file, and git reads the worktree well."""
    linked = tmp_path / "linked"
    git(asking, "worktree", "add", "-q", "--detach", str(linked), "origin/main")
    (linked / "sub").mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(linked.resolve()))
    assert load_settings(linked / "sub").source == "defaults"
    assert load_settings(linked).settings.git.push == "ask"


def test_an_unborn_repo_keeps_the_defaults(tmp_path: Path) -> None:
    root = tmp_path / "new"
    git(tmp_path, "init", "-q", "-b", "main", str(root))
    assert load_settings(root).source == "defaults"


def _alone(tmp_path: Path) -> Path:
    """A repo with no remote whose local main says `ask`."""
    root = tmp_path / "alone"
    git(tmp_path, "init", "-q", "-b", "main", str(root))
    (root / ".fr").mkdir()
    (root / ".fr" / "settings.yaml").write_text(ASK)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "settings")
    assert refuse_unattended_under_ask(root) is not None
    return root


def test_a_local_default_branch_whose_commit_is_gone_is_refused(tmp_path: Path) -> None:
    """Review d-r4: with no remote the local default branch is the policy source."""
    root = _alone(tmp_path)
    sha = git(root, "rev-parse", "HEAD").strip()
    (root / ".git" / "objects" / sha[:2] / sha[2:]).unlink()
    settings_load._CACHE.clear()
    with pytest.raises(SettingsError, match="refs/heads/main"):
        load_settings(root)
    assert refuse_unattended_under_ask(root) is not None


@pytest.mark.parametrize("code", [-9, 128])
def test_a_killed_read_of_the_default_branchs_name_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """Read as unset, a repo whose default branch has its own name would get the defaults."""
    root = tmp_path / "alone"
    git(tmp_path, "init", "-q", "-b", "trunkish", str(root))
    _answer_exit(monkeypatch, code, "init.defaultBranch")
    with pytest.raises(SettingsError, match="git config"):
        load_settings(root)


def test_a_missing_git_and_no_repository_keep_the_defaults(
    asking: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    assert load_settings(plain).settings.git.push == "auto"
    _break_call(monkeypatch, None, FileNotFoundError("git"))
    assert load_settings(asking).settings.git.push == "auto"
    assert default_commit(asking) is None and read_at_default(asking, "README.md") is None
