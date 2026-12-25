"""A feature still in flight may carry a stamp newer than this fr; a merged one may not.

Under quiet every feature's artifacts, merged or not, live on the shared `origin/fr`
branch, so a branch that legitimately moves a kind's `current_version` (its code and its
cursor ship together) pushes a newer-stamped file that every other checkout then reads
with the older fr. Under `repo` that file stayed on its own branch until merge. The
validator therefore reports such a file, apart, and does not fail on it, but only while
git says positively that the feature is unmerged AND its branch still exists on the remote
(and the forge, when given, has no merged PR for it). A merged feature's file, an
unreadable stamp, and a feature git cannot place stay failures, and say why.

The placement branch is in the clean layout (spec 2026-12-12-fr-branch-layout): a feature is
`features/<yyyy-mm>/<name>/`, its branch and base in its `feature.yaml`, its merge records in
`after-merge/`.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.registry import artifact_kind
from fr.artifacts.validate import validate_repo
from fr.placement.merged import MergedPr, merged_file

from tests.unit.clean_product import CleanProduct as Product
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.placement_product import FakeForge, _home
from tests.unit.settings_repo import git

__all__ = ["_home", "quiet"]


def _cursor(product: Product, name: str, stamp: object) -> Path:
    path = product.at(name, "run")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump({"schema_version": stamp, "branch": f"feat/{name}"}))
    product.fr_commit(name, "chore(fr): cursor")
    return path


def _book(product: Product, name: str, edit) -> None:  # type: ignore[no-untyped-def]
    """The feature's `feature.yaml` changed by *edit*."""
    path = product.feature_root(name) / "feature.yaml"
    data = yaml.safe_load(path.read_text())
    edit(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    product.fr_commit(name, "chore(fr): feature.yaml")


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
    (records := merged_file(quiet.feature_root("a"))).parent.mkdir(parents=True, exist_ok=True)
    records.write_text(yaml.safe_dump([{"merged": "0" * 40, "head": "1" * 40}]))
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
    assert [i.path for i in report.issues] == [quiet.at("b", "run")]
    assert [i.path for i in report.in_flight] == [quiet.at("a", "run")]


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
    _book(quiet, "a", lambda data: [data.pop(k, None) for k in ("base", "heads")])
    _cursor(quiet, "a", _newer())
    quiet.merge("a")
    _strict_because(validate_repo(quiet.root), "records no base")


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
    tails = [quiet.at(n, "run").relative_to(quiet.space.root).as_posix() for n in "ab"]
    assert [i.path.as_posix().endswith(tails[0]) for i in report.in_flight] == [True]
    assert [i.path.as_posix().endswith(tails[1]) for i in report.issues] == [True]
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


# --- the clean layout's own questions -------------------------------------------------------


def test_a_feature_yaml_naming_no_branch_is_doubt(quiet: Product) -> None:
    quiet.feature("a")
    _cursor(quiet, "a", _newer())
    _book(quiet, "a", lambda data: data.pop("branch"))
    _strict_because(validate_repo(quiet.root), "names no branch")


@pytest.mark.parametrize(
    "rel", ["features/stray.yaml", "features/2026-12/stray.yaml", "features/notamonth/x/y.yaml"]
)
def test_a_file_outside_a_month_and_a_name_is_doubt(quiet: Product, rel: str) -> None:
    from fr.artifacts.inflight import Doubt, in_flight

    quiet.feature("a")
    assert isinstance(in_flight(quiet.root, quiet.space.root / rel), Doubt)


def test_it_names_the_clean_feature_id(quiet: Product) -> None:
    from fr.artifacts.inflight import InFlight, in_flight

    quiet.feature("a")
    path = _cursor(quiet, "a", _newer())
    assert in_flight(quiet.root, path) == InFlight(quiet.feature_id("a"), "feat/a")


def test_an_unconverted_origin_fr_is_read_through_its_conversion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CI today: origin/fr is in the old layout, and `read_space` converts it in memory on a
    detached checkout; the judgement places the converted files in their features."""
    from tests.unit.placement_product import quiet as old_quiet

    product = old_quiet.__wrapped__(tmp_path, monkeypatch)
    product.feature("a")
    product.feature("b")
    for name in "ab":
        runs = product.feature_root(name) / KIND_DIRS["run"]
        runs.mkdir(parents=True, exist_ok=True)
        (runs / f"r-{name}.yaml").write_text(
            yaml.safe_dump({"schema_version": _newer(), "branch": f"feat/{name}"})
        )
        product.fr_commit(name, "chore(fr): cursor")
    product.merge("b")
    git(product.root, "checkout", "-q", "--detach", "origin/main")
    report = validate_repo(product.root)
    assert [i.path.name for i in report.in_flight] == ["run.yaml"], report.issues
    assert "feat/a" in report.in_flight[0].message
    assert [i.path.name for i in report.issues] == ["run.yaml"]
    assert "is merged into" in report.issues[0].message


def test_a_feature_git_judged_neither_way_is_doubt_not_merged(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A view that lists the feature neither merged nor unmerged is no evidence of a merge."""
    from fr.placement import merged

    quiet.feature("a")
    _cursor(quiet, "a", _newer())
    real = merged.merged_features

    def blind(*args, **kw):  # type: ignore[no-untyped-def]
        from dataclasses import replace

        return replace(real(*args, **kw), unmerged=())

    monkeypatch.setattr(merged, "merged_features", blind)
    _strict_because(validate_repo(quiet.root), "git did not judge feature")


def test_a_file_of_a_copy_this_process_read_is_judged_in_that_copy(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A whole-tree reader lists the files of one copy of the branch (`read_space` on a
    detached checkout) and asks about each later: when another copy of the same branch is the
    space by then, the file is still judged in the copy it came from, by its product."""
    from fr.artifacts import iter_artifact_paths, paths
    from fr.artifacts.inflight import InFlight, in_flight

    quiet.feature("a")
    _cursor(quiet, "a", _newer())
    git(quiet.root, "checkout", "-q", "--detach", "origin/main")
    (path,) = (p for p in iter_artifact_paths(quiet.root, "run") if "fr-artifacts-" in str(p))
    real = paths.read_space

    def another(root: Path) -> paths.ArtifactSpace:
        space = real(root)
        elsewhere = quiet.root.parent / "another-copy"
        elsewhere.mkdir(exist_ok=True)
        return paths.ArtifactSpace(space.placement, elsewhere, space.feature)

    monkeypatch.setattr(paths, "read_space", another)
    assert in_flight(quiet.root, path) == InFlight(quiet.feature_id("a"), "feat/a")


@pytest.mark.parametrize("link", ["debug", "debug/d.md", "runs/a/run.yaml", "spec-journal.md"])
def test_a_link_is_named_from_a_detached_checkouts_copy_too(
    quiet: Product, tmp_path: Path, link: str
) -> None:
    """gh#2027: the copy CI judges holds no link, nor its text as an artifact (review d-r5), so
    the commit it is from is asked."""
    quiet.feature("a")
    (tmp_path / "outside").mkdir()
    at = quiet.feature_root("a") / link
    at.parent.mkdir(parents=True, exist_ok=True)
    at.symlink_to(tmp_path / "outside")
    quiet.fr_commit("a", "chore(fr): a link")
    git(quiet.root, "checkout", "-q", "--detach", "origin/main")
    git(quiet.root, "worktree", "remove", "--force", str(quiet.space.root))
    (issue,) = validate_repo(quiet.root).issues
    assert issue.path.name == at.name and "is a link" in issue.message
