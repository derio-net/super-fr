"""A pytest a test starts must not clean the host's shared temp root (gh#1940).

Every pytest process, at exit, deletes the old numbered `pytest-<n>` directories of
`$TMPDIR/pytest-of-<user>/` that no live session locks (`_pytest.pathlib.
cleanup_numbered_dir`). On a host where several sessions run the suite that root holds
gigabytes of fixture repositories, and the next pytest to exit pays for deleting them:
one inner pytest started by `test_suite_isolation_inherited_columns.py` spent about 30
minutes in that at-exit cleanup. So the suite points `PYTEST_DEBUG_TEMPROOT`, which pytest
reads for its temp root, at a directory inside this session's own base temp.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts


def test_a_child_pytest_gets_a_temp_root_inside_this_sessions(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    root = Path(os.environ["PYTEST_DEBUG_TEMPROOT"])
    assert root.is_dir()
    assert root.resolve().is_relative_to(tmp_path_factory.getbasetemp().resolve())


def test_this_sessions_temp_root_belongs_to_this_checkout(
    tmp_path_factory: pytest.TempPathFactory, pytestconfig: pytest.Config
) -> None:
    """The suite itself exits through the same cleanup, so its root is per checkout:
    a session deletes only its own checkout's earlier runs, never another session's."""
    from tests.conftest import suite_temp_root

    if (
        getattr(pytestconfig, "workerinput", {}).get("fr_suite_root") is None
        and getattr(pytestconfig, "_fr_suite_root", None) is None
    ):
        pytest.skip("this session was given its temp root (--basetemp, PYTEST_DEBUG_TEMPROOT)")
    root = suite_temp_root(Path(__file__).resolve().parents[2])
    assert root.name.startswith("fr-suite-")
    base = tmp_path_factory.getbasetemp().resolve()
    assert base.is_relative_to(root.resolve()), base


def test_the_checkout_root_is_stable_and_distinct(tmp_path: Path) -> None:
    from tests.conftest import suite_temp_root

    assert suite_temp_root(tmp_path / "a") == suite_temp_root(tmp_path / "a")
    assert suite_temp_root(tmp_path / "a") != suite_temp_root(tmp_path / "b")


def test_a_root_that_is_not_safely_ours_is_not_used(tmp_path: Path) -> None:
    """A fixed name in a shared temp dir could be planted: a link, or a directory others
    can write, is refused and pytest's own default stays in force."""
    from tests.conftest import private_dir

    mine = tmp_path / "mine"
    assert private_dir(mine) == mine and mine.is_dir()
    link = tmp_path / "link"
    link.symlink_to(mine)
    assert private_dir(link) is None
    shared = tmp_path / "shared"
    shared.mkdir(mode=0o777)
    shared.chmod(0o777)
    assert private_dir(shared) is None


def test_a_root_whose_checkout_is_gone_is_reaped(tmp_path: Path) -> None:
    """d-r2: each checkout keeps its own root; once the checkout is gone (a reaped
    worktree) the next session deletes the root, so they do not pile up."""
    from tests.conftest import claim_root, reap_gone_roots

    live, gone = tmp_path / "live", tmp_path / "gone"
    live.mkdir()
    gone.mkdir()
    keep = claim_root(tmp_path / "fr-suite-aaa", live)
    drop = claim_root(tmp_path / "fr-suite-bbb", gone)
    other = tmp_path / "fr-suite-ccc"  # no record of its checkout: not ours to judge
    other.mkdir(mode=0o700)
    (drop / "pytest-1").mkdir()
    gone.rmdir()
    reap_gone_roots(tmp_path)
    assert keep is not None and keep.is_dir()
    assert drop is not None and not drop.exists()
    assert other.is_dir()
