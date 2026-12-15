"""A feature still in flight may carry a stamp newer than this fr; a merged one may not.

Under quiet every feature's artifacts, merged or not, live on the shared `origin/fr`
branch, so a branch that legitimately moves a kind's `current_version` (its code and its
cursor ship together) pushes a newer-stamped file that every other checkout then reads
with the older fr. Under `repo` that file stayed on its own branch until merge. The
validator therefore reports such a file, apart, and does not fail on it, but only while
git says positively that the feature is unmerged AND its branch still exists on the remote
(and the forge, when given, has no merged PR for it). A merged feature's file, an
unreadable stamp, and a feature git cannot place stay failures, and say why.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.registry import artifact_kind
from fr.artifacts.validate import validate_repo
from fr.placement.merged import MergedPr

from tests.unit.settings_repo import git
from tests.unit.test_placement_merged import FakeForge, Product, _home, quiet

__all__ = ["_home", "quiet"]


def _cursor(product: Product, name: str, stamp: object) -> Path:
    runs = product.feature_root(name) / KIND_DIRS["run"]
    runs.mkdir(parents=True, exist_ok=True)
    path = runs / f"2026-12-15-feat-{name}.yaml"
    path.write_text(yaml.safe_dump({"schema_version": stamp, "branch": f"feat/{name}"}))
    product.fr_commit(name, "chore(fr): cursor")
    return path


def _newer() -> int:
    return artifact_kind("run").current_version + 1


def test_an_unmerged_feature_with_a_live_branch_may_carry_a_newer_stamp(quiet: Product) -> None:
    quiet.feature("a")
    path = _cursor(quiet, "a", _newer())
    report = validate_repo(quiet.root, allow_migratable=True)
    assert report.ok, [str(i) for i in report.issues]
    assert [i.path.name for i in report.in_flight] == [path.name]
    assert "feat/a" in report.in_flight[0].message
    assert "newer" in report.in_flight[0].message


def test_the_same_file_of_a_merged_feature_still_fails(quiet: Product) -> None:
    quiet.feature("a")
    _cursor(quiet, "a", _newer())
    quiet.merge("a")
    report = validate_repo(quiet.root, allow_migratable=True)
    _strict_because(report, "is merged into")


def test_a_feature_whose_branch_is_gone_is_not_in_flight(quiet: Product) -> None:
    """A squash merge leaves no head on the default ref and, once the forge deletes the
    branch, no live ref either: git cannot place it, so the file keeps failing."""
    quiet.feature("a")
    _cursor(quiet, "a", _newer())
    quiet.delete_branch("a")
    report = validate_repo(quiet.root, allow_migratable=True)
    assert not report.ok
    assert report.in_flight == ()


def test_a_recorded_merge_is_not_in_flight_even_with_a_live_branch(quiet: Product) -> None:
    quiet.feature("a")
    _cursor(quiet, "a", _newer())
    (quiet.feature_root("a") / "merged.yaml").write_text(
        yaml.safe_dump([{"merged": "0" * 40, "head": "1" * 40}])
    )
    quiet.fr_commit("a", "chore(fr): merged record")
    report = validate_repo(quiet.root, allow_migratable=True)
    assert not report.ok


@pytest.mark.parametrize("stamp", ["not a number", -1])
def test_an_unreadable_stamp_of_an_in_flight_feature_still_fails(
    quiet: Product, stamp: object
) -> None:
    quiet.feature("a")
    _cursor(quiet, "a", stamp)
    report = validate_repo(quiet.root, allow_migratable=True)
    assert not report.ok


def test_an_in_flight_feature_does_not_excuse_another_features_newer_file(
    quiet: Product,
) -> None:
    quiet.feature("a")
    quiet.feature("b")
    _cursor(quiet, "a", _newer())
    _cursor(quiet, "b", _newer())
    quiet.merge("b")
    report = validate_repo(quiet.root, allow_migratable=True)
    assert [i.path.name for i in report.issues] == ["2026-12-15-feat-b.yaml"]
    assert [i.path.name for i in report.in_flight] == ["2026-12-15-feat-a.yaml"]


def test_the_default_ref_unreadable_means_nothing_is_in_flight(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    quiet.feature("a")
    _cursor(quiet, "a", _newer())
    monkeypatch.setattr("fr.placement.merged.default_ref", lambda root: (None, "no default ref"))
    report = validate_repo(quiet.root, allow_migratable=True)
    assert not report.ok
    assert report.in_flight == ()


def _strict_because(report, text: str) -> None:  # type: ignore[no-untyped-def]
    assert not report.ok and report.in_flight == ()
    assert any("not excused as in flight: " in i.message and text in i.message
               for i in report.issues), [i.message for i in report.issues]  # fmt: skip


def test_a_root_with_no_base_is_not_judged_unmerged(quiet: Product) -> None:
    """d-r1: with no BASE git cannot tell the feature's commits from main's, so
    `merged_features` lists it unmerged even once it merged: that is doubt, not evidence."""
    quiet.feature("a")
    (quiet.feature_root("a") / "BASE").unlink()
    (quiet.feature_root("a") / "HEADS").unlink()
    _cursor(quiet, "a", _newer())
    quiet.merge("a")
    _strict_because(validate_repo(quiet.root), "BASE")


def test_an_unreadable_history_is_doubt(quiet: Product, monkeypatch: pytest.MonkeyPatch) -> None:
    """d-r1: git could not read the default ref's history, so it judged nothing merged."""
    from fr.artifacts.view import ViewUnreachable
    from fr.placement import refhistory

    quiet.feature("a")
    _cursor(quiet, "a", _newer())
    quiet.merge("a")

    def unreadable(cls, repo, tip):  # type: ignore[no-untyped-def]
        raise ViewUnreachable("history unreadable")

    monkeypatch.setattr(refhistory.Ancestry, "read", classmethod(unreadable))
    _strict_because(validate_repo(quiet.root), "cannot read the history")


def test_a_local_branch_alone_is_no_evidence(quiet: Product) -> None:
    """d-r2: the local branch left behind after a merge proves nothing; only the remote's."""
    quiet.feature("a")
    _cursor(quiet, "a", _newer())
    git(quiet.ops, "push", "-q", "origin", "--delete", "feat/a")
    assert "feat/a" in git(quiet.ops, "branch", "--list", "feat/a")
    _strict_because(validate_repo(quiet.root), "no longer exists on the remote")


def test_a_squash_merge_the_forge_reports_is_strict(quiet: Product) -> None:
    """d-r2: a squash merge leaves no head on main, so git alone calls it unmerged; the
    forge's merged PR for the branch keeps its newer file failing."""
    quiet.feature("a")
    _cursor(quiet, "a", _newer())
    sha = quiet.merge("a", squash=True)
    assert validate_repo(quiet.root).ok  # git alone: the known gap
    forge = FakeForge({"feat/a": [MergedPr(7, None, sha)]})
    _strict_because(validate_repo(quiet.root, forge=forge), "merged PR (#7)")
    assert forge.asked == ["feat/a"]  # the one branch, not every feature root


def test_a_forge_with_no_merged_pr_keeps_the_feature_in_flight(quiet: Product) -> None:
    quiet.feature("a")
    _cursor(quiet, "a", _newer())
    report = validate_repo(quiet.root, forge=FakeForge())
    assert report.ok and len(report.in_flight) == 1


def test_a_forge_that_cannot_be_read_leaves_the_git_verdict(
    quiet: Product, capsys: pytest.CaptureFixture[str]
) -> None:
    quiet.feature("a")
    _cursor(quiet, "a", _newer())
    report = validate_repo(quiet.root, forge=FakeForge(fail=True))
    assert report.ok and len(report.in_flight) == 1
    assert "the forge could not be read for feat/a" in capsys.readouterr().err


def test_a_detached_checkout_reads_the_snapshot_and_judges_the_same(quiet: Product) -> None:
    """d-r4: CI checks out detached, so `read_space` materialises origin/fr into a temporary
    copy; the judgement must place the copy's files in their feature roots too."""
    quiet.feature("a")
    quiet.feature("b")
    _cursor(quiet, "a", _newer())
    _cursor(quiet, "b", _newer())
    quiet.merge("b")
    git(quiet.root, "checkout", "-q", "--detach", "origin/main")
    report = validate_repo(quiet.root)
    assert [i.path.name for i in report.in_flight] == ["2026-12-15-feat-a.yaml"]
    assert [i.path.name for i in report.issues] == ["2026-12-15-feat-b.yaml"]
    assert "fr-artifacts-" in str(report.in_flight[0].path)  # the snapshot, not the worktree


def test_a_judgement_that_raises_is_strict_and_says_so(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """d-r5: a crash while judging never excuses the file, and the failure names it."""
    quiet.feature("a")
    _cursor(quiet, "a", _newer())

    def boom(*a: object, **k: object) -> None:
        raise TypeError("boom")

    monkeypatch.setattr("fr.artifacts.inflight.in_flight", boom)
    _strict_because(validate_repo(quiet.root), "the in-flight judgement failed (TypeError: boom)")
