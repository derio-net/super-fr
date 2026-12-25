"""The migration check reads the placement branch once (gh#2177).

`own_feature` and the walk each asked for the layout of `origin/fr`. Where the checkout has no
`fr` worktree each answer is a copy of the ref's tip, so a fetch by another session between the
two gave two copies: every path of the second one lay outside the first, was taken for the
repository's own configuration, and another feature's old stamp refused the command (exit 2).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from fr.artifacts import runner
from fr.artifacts.registry import own_feature

from tests.unit.settings_repo import git, plant
from tests.unit.test_placement_quiet import quiet_repo_both

REF = "refs/remotes/origin/fr"


@pytest.fixture
def tips(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, str, str]:
    """A quiet product with no fr worktree, and two tips of `origin/fr`; both hold another
    branch's feature whose run has an old stamp, which this checkout never migrates."""
    from fr.artifacts.paths import space_for

    monkeypatch.setenv("HOME", str(tmp_path / "seed-home"))
    root = quiet_repo_both(tmp_path)
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    wt = space_for(root).root
    made = []
    for text in ("schema_version: 1\nrun: o\n", "schema_version: 1\nrun: o\n# more\n"):
        plant(wt, "o", "feat/o", {"runs/o/run.yaml": text})
        git(wt, "add", "-A")
        git(wt, "commit", "-qm", "chore(fr): o")
        made.append(git(wt, "rev-parse", "HEAD").strip())
    git(root, "worktree", "remove", "--force", str(wt))
    git(root, "branch", "-D", "fr")
    git(root, "update-ref", REF, made[0])
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return root, made[0], made[1]


@pytest.fixture
def fetch_in_between(
    tips: tuple[Path, str, str], monkeypatch: pytest.MonkeyPatch
) -> Callable[[], None]:
    """Another session's fetch lands right after the check asked which feature is its own."""
    root, _, later = tips

    def moved(repo_root: Path) -> Callable[[Path], bool]:
        owned = own_feature(repo_root)
        git(root, "update-ref", REF, later)
        return owned

    return lambda: monkeypatch.setattr(runner, "own_feature", moved)


def test_neither_tip_is_stale_on_its_own(tips: tuple[Path, str, str]) -> None:
    root, first, later = tips
    for tip in (first, later):
        git(root, "update-ref", REF, tip)
        assert not runner.is_stale(root)


def test_a_fetch_during_the_check_makes_nothing_stale(
    tips: tuple[Path, str, str], fetch_in_between: Callable[[], None]
) -> None:
    root = tips[0]
    fetch_in_between()

    assert not runner.is_stale(root)
    assert git(root, "rev-parse", REF).strip() == tips[2]  # it did move


def test_a_fetch_during_the_plan_plans_nothing(
    tips: tuple[Path, str, str], fetch_in_between: Callable[[], None]
) -> None:
    fetch_in_between()

    assert runner.plan_migrations(tips[0]) == ()


def test_a_fetch_during_a_migration_leaves_the_other_feature_alone(
    tips: tuple[Path, str, str], fetch_in_between: Callable[[], None]
) -> None:
    fetch_in_between()

    report = runner.run_migrations(tips[0], dry_run=True)

    assert (report.applied, report.failed) == ((), ())
    assert [p.name for p in report.elsewhere] == ["run.yaml"]


def test_the_next_check_reads_the_branch_again(tips: tuple[Path, str, str]) -> None:
    """One reading lasts one check: a daemon's later one sees what was fetched since."""
    from fr.artifacts.registry import ARTIFACT_KINDS, iter_paths_of

    root, _, later = tips
    assert not runner.is_stale(root)
    git(root, "update-ref", REF, later)

    (run,) = iter_paths_of(root, ARTIFACT_KINDS["run"])

    assert "# more" in run.read_text()
