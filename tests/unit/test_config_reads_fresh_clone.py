"""`.fr/lenses.yaml` and `.fr/debt.yaml` in a clone with no `fr-config` worktree (super-fr#2010):
read from the fetched configuration branch, and refused, never read as absent, when it cannot
be told whether the repo has them."""

from __future__ import annotations

import shlex
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from fr.cli import app
from fr.config.space import EVERY_BRANCH, config_space
from fr.debt.engine import DEFAULT_STALE_DAYS, DebtConfigError, load_stale_days
from fr.lenses.model import LensError
from fr.lenses.resolve import load_config
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_config_space import stealth_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

LENSES = "disable: [simplicity]\nlenses:\n  local-lens: {title: Local, brief: Look here.}\n"
DEBT = "stale_days: 3\n"


def _lens(root: Path) -> object:
    config = load_config(root)
    return (list(config.disable), list(config.lenses))


def _debt(root: Path) -> object:
    return load_stale_days(root, None)


Reader = tuple[str, str, object, object, Callable[[Path], object], type[Exception]]
READERS: list[Reader] = [
    ("lenses.yaml", LENSES, (["simplicity"], ["local-lens"]), ([], []), _lens, LensError),
    ("debt.yaml", DEBT, 3, DEFAULT_STALE_DAYS, _debt, DebtConfigError),
]
readers = pytest.mark.parametrize("reader", READERS, ids=["lenses", "debt"])


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    return home


@pytest.fixture
def quiet(tmp_path: Path) -> Path:
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    return root


def _put(root: Path, name: str, data: bytes) -> None:
    """*data* as `.fr/<name>` on origin's `fr-config`."""
    wt = root.parent / "cfg"
    git(root, "worktree", "add", "-q", "--detach", str(wt), "origin/fr-config")
    (wt / ".fr" / name).write_bytes(data)
    git(wt, "add", "-A")
    git(wt, "commit", "-qm", name)
    git(wt, "push", "-q", "origin", "HEAD:refs/heads/fr-config")
    git(root, "worktree", "remove", "--force", str(wt))


def _clone(tmp_path: Path, *args: str) -> Path:
    fresh = tmp_path / "fresh"
    git(tmp_path, "clone", "-q", *args, (tmp_path / "origin.git").as_uri(), str(fresh))
    return fresh


def _fetch_every_branch(clone: Path) -> None:
    """The remedy the refusal prints, run as printed."""
    git(clone, *shlex.split(EVERY_BRANCH)[1:])
    git(clone, "fetch", "-q", "origin")


@readers
@pytest.mark.parametrize("detached", [False, True])
def test_a_fresh_clone_reads_the_fetched_branch(
    quiet: Path, tmp_path: Path, home: Path, reader: Reader, detached: bool
) -> None:
    name, text, expected, _, read, _ = reader
    _put(quiet, name, text.encode())
    fresh = _clone(tmp_path)
    if detached:
        git(fresh, "checkout", "-q", "--detach")
    assert read(fresh) == expected
    assert not (home / ".cache" / "fr" / "worktrees").exists()  # a read makes nothing


@readers
def test_a_fetched_branch_without_the_file_is_the_default(
    quiet: Path, tmp_path: Path, reader: Reader
) -> None:
    _, _, _, default, read, _ = reader
    assert read(_clone(tmp_path)) == default


@readers
def test_the_worktree_is_read_when_it_is_there(quiet: Path, tmp_path: Path, reader: Reader) -> None:
    """Its file as edited, and its lack of one, though the fetched branch says otherwise."""
    name, text, expected, default, read, _ = reader
    fresh = _clone(tmp_path)
    space = config_space(fresh)
    git(fresh, "worktree", "add", "-q", "--detach", str(space.checkout), "origin/fr-config")
    space.file(name).write_text(text)
    assert read(fresh) == expected
    space.file(name).unlink()
    _put(quiet, name, text.encode())
    git(fresh, "fetch", "-q", "origin")
    assert read(fresh) == default


@readers
def test_a_leftover_directory_is_no_worktree(quiet: Path, tmp_path: Path, reader: Reader) -> None:
    name, text, expected, _, read, _ = reader
    _put(quiet, name, text.encode())
    fresh = _clone(tmp_path)
    config_space(fresh).checkout.mkdir(parents=True)
    assert read(fresh) == expected


@readers
@pytest.mark.parametrize("data", [b"bogus: 1\n", b"a: [\n", b"\xff\xfe\n"])
def test_an_unusable_file_on_the_branch_is_an_error(
    quiet: Path, tmp_path: Path, reader: Reader, data: bytes
) -> None:
    name, _, _, _, read, error = reader
    _put(quiet, name, data)
    with pytest.raises(error, match=name):
        read(_clone(tmp_path))


@readers
def test_an_unreadable_file_in_the_worktree_is_an_error(
    quiet: Path, tmp_path: Path, reader: Reader
) -> None:
    name, _, _, _, read, error = reader
    fresh = _clone(tmp_path)
    space = config_space(fresh)
    git(fresh, "worktree", "add", "-q", "--detach", str(space.checkout), "origin/fr-config")
    space.file(name).mkdir()
    with pytest.raises(error, match=name):
        read(fresh)


@readers
def test_stealth_with_no_configuration_clone_is_an_error(
    tmp_path: Path, home: Path, reader: Reader
) -> None:
    _, _, _, _, read, error = reader
    root, clone = stealth_repo(tmp_path, home)
    with pytest.raises(error, match="configuration clone"):
        read(root)
    git(tmp_path, "init", "-q", "-b", "main-config", str(clone))
    shutil.rmtree(clone / ".git")
    with pytest.raises(error, match="configuration clone"):
        read(root)


@readers
def test_a_one_branch_shallow_clone_cannot_tell(
    quiet: Path, tmp_path: Path, reader: Reader
) -> None:
    """It lacks `fr-config`, so a quiet repo looks like a `repo` one with no such file."""
    name, text, expected, _, read, error = reader
    _put(quiet, name, text.encode())
    fresh = _clone(tmp_path, "--depth", "1", "-b", "main")
    with pytest.raises(error, match="fetch-depth: 0"):
        read(fresh)
    git(fresh, "fetch", "-q", "origin", "fr-config:refs/remotes/origin/fr-config")
    assert read(fresh) == expected


@readers
@pytest.mark.parametrize("args", [("--depth", "1"), ("--single-branch",)])
def test_a_one_branch_clone_cannot_tell_until_it_fetches_every_branch(
    quiet: Path, tmp_path: Path, reader: Reader, args: tuple[str, ...]
) -> None:
    """Review d-r1: `--unshallow` keeps the one-branch refspec, so it settles nothing."""
    name, text, expected, _, read, error = reader
    _put(quiet, name, text.encode())
    fresh = _clone(tmp_path, *args, "-b", "main")
    if "--depth" in args:
        git(fresh, "fetch", "-q", "--unshallow")
    with pytest.raises(error, match="replace-all"):
        read(fresh)
    _fetch_every_branch(fresh)
    assert read(fresh) == expected


@readers
def test_the_remedy_settles_a_repo_placement_clone(tmp_path: Path, reader: Reader) -> None:
    """It has no `fr-config` to fetch, so the remedy must not need one."""
    _, _, _, default, read, error = reader
    make_repo(tmp_path)
    fresh = _clone(tmp_path, "--single-branch", "-b", "main")
    with pytest.raises(error, match="replace-all"):
        read(fresh)
    _fetch_every_branch(fresh)
    assert read(fresh) == default


@readers
@pytest.mark.parametrize("kind", ["--bare", "--mirror"])
def test_the_remedy_settles_a_worktree_of_a_bare_clone(
    quiet: Path, tmp_path: Path, reader: Reader, kind: str
) -> None:
    """Review d-r9: a bare clone has an origin and no fetch refspec to widen. Review d-r11: a
    mirror fetches every branch, but not to `origin/`."""
    name, text, expected, _, read, error = reader
    _put(quiet, name, text.encode())
    bare, fresh = tmp_path / "bare.git", tmp_path / "fresh"
    git(tmp_path, "clone", "-q", kind, (tmp_path / "origin.git").as_uri(), str(bare))
    git(bare, "worktree", "add", "-q", "--detach", str(fresh), "main")
    with pytest.raises(error, match="replace-all"):
        read(fresh)
    _fetch_every_branch(fresh)
    assert read(fresh) == expected


@readers
def test_a_refspec_that_excludes_the_branch_cannot_tell(
    quiet: Path, tmp_path: Path, reader: Reader
) -> None:
    """Review d-r8."""
    name, text, _, _, read, error = reader
    _put(quiet, name, text.encode())
    fresh = _clone(tmp_path)
    git(fresh, "config", "--add", "remote.origin.fetch", "^refs/heads/fr-config")
    for ref in ("fr", "fr-config"):  # the fixture also leaves the switch of before 9.2 on `fr`
        git(fresh, "update-ref", "-d", f"refs/remotes/origin/{ref}")
    with pytest.raises(error, match="replace-all"):
        read(fresh)


@readers
def test_with_no_origin_an_absent_file_is_absent(tmp_path: Path, reader: Reader) -> None:
    """Review d-r7: quiet needs an `origin`, so nothing is hidden, whatever else is odd."""
    _, _, _, default, read, _ = reader
    make_repo(tmp_path)
    fresh = _clone(tmp_path, "--depth", "1", "-o", "upstream")
    assert read(fresh) == default
    git(fresh, "config", "remote.origin.fetch", "+refs/pull/*/head:refs/remotes/origin/pr/*")
    assert read(fresh) == default


@readers
def test_a_git_failure_is_not_an_absent_file(tmp_path: Path, reader: Reader) -> None:
    """Review d-r2: git exits 128 on a repository it cannot read; with none there is no
    branch to miss."""
    _, _, _, default, read, error = reader
    plain = tmp_path / "plain"
    plain.mkdir()
    assert read(plain) == default
    (plain / ".git").mkdir()
    with pytest.raises(error):
        read(plain)


@readers
def test_a_repo_placement_clone_reads_its_own_file(tmp_path: Path, reader: Reader) -> None:
    name, text, expected, default, read, _ = reader
    root = make_repo(tmp_path)
    assert read(_clone(tmp_path)) == default
    (root / ".fr").mkdir()
    (root / ".fr" / name).write_text(text)
    git(root, "add", "-A")
    git(root, "commit", "-qm", name)
    git(root, "push", "-q", "origin", "main")
    shutil.rmtree(tmp_path / "fresh")
    assert read(_clone(tmp_path, "--depth", "1", "-b", "main")) == expected


def test_the_commands_use_what_the_branch_says(
    quiet: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _put(quiet, "lenses.yaml", LENSES.encode())
    fresh = _clone(tmp_path)
    monkeypatch.setenv("FR_REPO_ROOT", str(fresh))
    listed = CliRunner().invoke(app, ["lenses", "list"])
    assert listed.exit_code == 0 and "local-lens" in listed.output, listed.output
    assert "simplicity" not in listed.output, listed.output


def test_fr_debt_prints_the_whole_remedy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Review d-r10: the error was cut at 300 characters, before its CI hint."""
    make_repo(tmp_path)
    fresh = _clone(tmp_path, "--depth", "1", "-b", "main")
    monkeypatch.setenv("FR_REPO_ROOT", str(fresh))
    done = CliRunner().invoke(app, ["debt", "--offline"])
    assert done.exit_code == 2 and done.output.rstrip().endswith("in CI"), done.output


def test_lenses_reset_does_not_deny_a_lens_it_cannot_see(
    quiet: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review d-r12."""
    _put(quiet, "lenses.yaml", b"lenses:\n  security: {title: Ours, brief: Ours.}\n")
    fresh = _clone(tmp_path, "--single-branch", "-b", "main")
    monkeypatch.setenv("FR_REPO_ROOT", str(fresh))
    done = CliRunner().invoke(app, ["lenses", "reset", "security"])
    assert done.exit_code == 2 and "replace-all" in done.output, done.output
    assert "does not define" not in done.output
