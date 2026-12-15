"""A feature still in flight may carry a stamp newer than this fr; a merged one may not.

Under quiet every feature's artifacts, merged or not, live on the shared `origin/fr`
branch, so a branch that legitimately moves a kind's `current_version` (its code and its
cursor ship together) pushes a newer-stamped file that every other checkout then reads
with the older fr. Under `repo` that file stayed on its own branch until merge. The
validator therefore reports such a file, apart, and does not fail on it, but only while
git says positively that the feature is unmerged AND its branch is still live. A merged
feature's file, an unreadable stamp, and a feature git cannot place stay failures.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.registry import artifact_kind
from fr.artifacts.validate import validate_repo

from tests.unit.test_placement_merged import Product, _home, quiet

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
    assert not report.ok
    assert any("only understands up to version" in i.message for i in report.issues)
    assert report.in_flight == ()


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
