"""`fr.artifacts.layout`: one module says where every artifact is (spec
2026-12-12-fr-branch-layout R13, section C).

Every expected path here is a literal, written out: a value computed with `fr.artifacts.paths`
would move with the thing under test.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.layout import Layout, layout_at, layout_for, layout_of
from fr.artifacts.paths import KIND_DIRS, space_for
from fr.placement.merged import merged_features
from fr.settings import SettingsError

from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.clean_product import clean_stealthy as stealthy
from tests.unit.placement_product import _home, _row
from tests.unit.settings_repo import feature_id_of, feature_path, git, make_repo

__all__ = ["_home", "quiet", "stealthy"]

ENTRIES = {
    ("superpowers", "x"): "docs/fr/x",
    ("archive", "x"): "docs/fr/implemented/x",
    ("spec", "2026-01-02-a-design"): "docs/fr/specs/2026-01-02-a-design.md",
    ("spec-archived", "a-design"): "docs/fr/implemented/specs/a-design.md",
    ("plan", "2026-01-02-a"): "docs/fr/plans/2026-01-02-a",
    ("plan-archived", "a"): "docs/fr/implemented/plans/a",
    ("plan-legacy-archived", "a"): "docs/fr/archived-plans/a",
    ("spec-legacy-archived", "a"): "docs/fr/archived-specs/a.md",
    ("journal", "x"): "docs/fr/journals/x",
    ("journal-specs", "a"): "docs/fr/journals/specs/a.md",
    ("journal-plans", "a"): "docs/fr/journals/plans/a.md",
    ("journal-debug", "a"): "docs/fr/journals/debug/a.md",
    ("journal-archived", "x"): "docs/fr/implemented/journals/x",
    ("journal-archived-specs", "a"): "docs/fr/implemented/journals/specs/a.md",
    ("journal-archived-plans", "a"): "docs/fr/implemented/journals/plans/a.md",
    ("journal-archived-debug", "a"): "docs/fr/implemented/journals/debug/a.md",
    ("run", "2026-01-02-r"): "docs/fr/runs/2026-01-02-r.yaml",
    ("run-archived", "r"): "docs/fr/implemented/runs/r.yaml",
    ("change", "feat-a"): "docs/fr/changes/feat-a.yaml",
    ("usage", "r"): "docs/fr/usage/r.yaml",
    ("usage-archived", "r"): "docs/fr/implemented/usage/r.yaml",
    ("audit-archived", "a.md"): "docs/fr/implemented/audits/a.md",
    ("acceptance", "report.md"): "docs/acceptance/report.md",
    ("acceptance-fragment", "a"): "docs/acceptance/features/a.yaml",
    # what sits beside a run's cursor
    ("records", "r"): "docs/fr/runs/r.records",
    ("shape", "r"): "docs/fr/runs/r.shape.md",
    ("pr-body", "r"): "docs/fr/runs/r.pr-body.md",
    ("heads", "r"): "docs/fr/runs/r.stealth.json",
    ("records-archived", "r"): "docs/fr/implemented/runs/r.records",
    ("shape-archived", "r"): "docs/fr/implemented/runs/r.shape.md",
    ("pr-body-archived", "r"): "docs/fr/implemented/runs/r.pr-body.md",
    ("heads-archived", "r"): "docs/fr/implemented/runs/r.stealth.json",
}
EPICS = {
    ("epic", "a"): "docs/fr/epics/a.md",
    ("epic-archived", "a"): "docs/fr/implemented/epics/a.md",
    ("journal-epics", "a"): "docs/fr/journals/epics/a.md",
    ("journal-archived-epics", "a"): "docs/fr/implemented/journals/epics/a.md",
}
CONFIG = {
    ("workflow", "w"): ".fr/workflows/w.yaml",
    ("verification", "v"): ".fr/verifications/v.yaml",
    ("plan-config", ""): ".fr/plan-config.yaml",
    ("models", ""): ".fr/models.yaml",
    ("trackers", ""): ".fr/trackers.yaml",
}


def test_the_table_here_names_every_kind() -> None:
    assert set(KIND_DIRS) <= {kind for kind, _ in (ENTRIES | EPICS | CONFIG)}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path)


def test_every_path_of_the_repo_placement(repo: Path) -> None:
    layout: Layout = layout_for(repo)
    assert (layout.placement, layout.root, layout.own) == ("repo", repo, None)
    for (kind, name), rel in (ENTRIES | EPICS | CONFIG).items():
        assert layout.path(kind, name) == repo / rel, kind
        assert layout.rel(kind, name) == rel, kind
        assert layout.id_of(repo / rel) == (kind, name), kind
        assert layout.id_of(rel) == (kind, name), kind


def test_validation_names_a_feature_directory_that_is_a_link_out(
    quiet: CleanProduct, tmp_path: Path
) -> None:
    from fr.artifacts.validate import _linked_feature_issues

    outside = tmp_path / "outside"
    outside.mkdir()
    link = quiet.feature_root("link")
    link.parent.mkdir(parents=True)
    link.symlink_to(outside, target_is_directory=True)
    issues = _linked_feature_issues(quiet.root)
    assert [i.path.name for i in issues] == ["link"]
    assert "link out of the features directory" in issues[0].message


def test_an_id_that_is_no_path_segment_names_no_path(quiet: CleanProduct) -> None:
    from fr.settings import SettingsError

    layout = layout_for(quiet.root)
    for bad in ("..", "a/b", ""):
        with pytest.raises(SettingsError):
            layout.after_merge(bad, "merged")
        with pytest.raises(SettingsError):
            layout.path("spec", "a", feature=bad)


def test_a_path_a_cursor_recorded_is_read_below_its_feature(quiet: CleanProduct) -> None:
    rel = "docs/fr/specs/a-design.md"
    assert layout_at(quiet.root).emitted(rel) == quiet.root / rel
    fid = feature_id_of("x")
    there = quiet.feature_root("x")
    layout = layout_for(quiet.root)
    assert layout.emitted(f"docs/fr/specs/{fid}.md", feature=fid) == there / "spec.md"
    assert layout.emitted(f"docs/fr/plans/{fid}--p", feature=fid) == there / "plans/p"


@pytest.mark.parametrize("placement", ["quiet", "stealthy"])
def test_the_features_with_their_branch_base_and_heads(
    placement: str, request: pytest.FixtureRequest
) -> None:
    product: CleanProduct = request.getfixturevalue(placement)
    base = git(product.ops, "rev-parse", "main").strip()
    product.feature("b")
    product.feature("a")
    heads = {n: git(product.ops, "rev-parse", f"feat/{n}").strip() for n in "ab"}
    got = {f.id: f for f in layout_for(product.root).features()}
    assert list(got) == [feature_id_of("a"), feature_id_of("b")]
    for n in "ab":
        f = got[feature_id_of(n)]
        assert f.root == product.feature_root(n)
        assert (f.branch, f.base, tuple(f.heads)) == (f"feat/{n}", base, (heads[n],))


def test_a_layout_kept_over_a_write_gives_no_later_one_its_old_answer(quiet: CleanProduct) -> None:
    """`merged_features` keeps its answers by each feature's stamp: one taken after what it
    stands for was read would file the old answer under the new key (review p1-r2)."""
    quiet.feature("a")
    quiet.merge("a")
    quiet.delete_branch("a")  # only its `heads` say what the branch held
    file = quiet.feature_root("a") / "feature.yaml"
    recorded = file.read_text()
    file.write_text(recorded[: recorded.index("heads:")])
    kept = layout_for(quiet.root)
    assert [tuple(f.heads) for f in kept.features()] == [()]
    file.write_text(recorded)
    assert merged_features(kept, quiet.root).features == (), "what it read first"
    (found,) = merged_features(layout_for(quiet.root), quiet.root).features
    assert found.feature == feature_id_of("a")


def test_the_name_rel_gives_is_taken_back_by_id_of(repo: Path) -> None:
    layout = layout_for(repo)
    folders = {"superpowers", "archive", "journal", "journal-archived", "acceptance"}
    for kind, name in ENTRIES:
        if kind not in folders:  # those hold other kinds, or files that are no artifact
            assert layout.id_of(layout.rel(kind, name)) == (kind, name)


def test_the_features_of_a_repo_are_its_one_root(repo: Path) -> None:
    (only,) = layout_for(repo).features()
    assert (only.id, only.root, only.branch) == ("", repo, None)


def test_a_branch_gives_its_feature_strictly_or_by_slug(quiet: CleanProduct) -> None:
    layout = layout_for(quiet.root)
    assert layout.feature_of_branch("feat/a-b") is None  # it has none yet
    assert layout.feature_for_branch("feat/a-b") == feature_id_of("a-b")
    assert layout.slug_of_branch("feat/a-b") == "feat__a-b"
    with pytest.raises(SettingsError):
        layout.feature_for_branch("feat/../../x")


def test_the_epic_root_is_the_checkout_under_repo(repo: Path) -> None:
    assert layout_for(repo).epic_root == repo


def test_the_epic_root_is_a_folder_beside_the_features_outside_repo(quiet: CleanProduct) -> None:
    assert layout_for(quiet.root).epic_root == quiet.wt / "epics"


def test_what_a_root_holds(quiet: CleanProduct) -> None:
    quiet.feature("a", rows=[_row("r")])
    fid, plans = feature_id_of("a"), quiet.feature_root("a") / "plans"
    (plans / "p").mkdir(parents=True)
    (plans / "p/_meta.yaml").write_text("x: 1\n")
    (plans / "empty").mkdir()
    layout = layout_for(quiet.root)
    assert layout.held("plan", feature=fid) == {f"{fid}--p": plans / "p"}
    assert layout.held("spec", feature=fid) == {fid: quiet.feature_root("a") / "spec.md"}
    assert layout.held("run", feature=fid) == {}


def test_the_frozen_commit_and_the_files_there(quiet: CleanProduct) -> None:
    quiet.feature("a", rows=[_row("r")])
    fid = feature_id_of("a")
    frozen = git(quiet.wt, "rev-parse", "HEAD").strip()
    quiet.merge("a")
    quiet.write_fragment("a", [_row("r"), _row("late")])
    quiet.fr_commit("a")
    layout = layout_for(quiet.root)
    (a,) = quiet.view().features
    assert layout.frozen_commit(a, "acceptance-fragment") == (frozen, None)
    assert layout.frozen_commits([a], "spec") == {fid: (frozen, None)}
    want = (fid, frozen, "acceptance-fragment")
    got = layout.files([want])[want]
    name = f"{feature_path('a')}/acceptance.yaml"
    assert isinstance(got, dict) and list(got) == [name] and "late" not in got[name]
    absent = (fid, frozen, "run")
    assert layout.files([absent]) == {absent: {}}


def test_the_files_of_a_kind_are_its_own_artifacts_alone(quiet: CleanProduct) -> None:
    """A run's records and its shape sit beside the cursor and are no cursor."""
    quiet.feature("a")
    fid, run = feature_id_of("a"), f"{feature_path('a')}/runs/a"
    quiet.write("a", {f"runs/a/{n}": "x: 1\n"
                      for n in ("run.yaml", "shape.md", "records/deliver.yaml")})  # fmt: skip
    at = git(quiet.wt, "rev-parse", "HEAD").strip()
    got = layout_for(quiet.root).files([(fid, at, "run"), (fid, at, "records")])
    assert got[fid, at, "run"] == {f"{run}/run.yaml": "x: 1\n"}
    assert got[fid, at, "records"] == {f"{run}/records/deliver.yaml": "x: 1\n"}


def test_the_holders_of_a_kind_at_the_pushed_tip(quiet: CleanProduct) -> None:
    for name in "ab":
        quiet.feature(name, rows=[_row(name)])
    ids = [feature_id_of(n) for n in "ab"]
    assert layout_for(quiet.root).holders("spec") == [(i, i) for i in ids]


def test_what_every_feature_holds_at_the_ref(quiet: CleanProduct) -> None:
    quiet.feature("a", rows=[_row("r")])
    assert list(layout_for(quiet.root).every("acceptance-fragment")) == [feature_id_of("a")]


def test_the_records_of_a_merged_feature_with_their_history(quiet: CleanProduct) -> None:
    quiet.feature("a", rows=[_row("r")])
    quiet.feature("b")
    for name in "ab":
        quiet.merge(name)
    for text in ("one\n", "two\n"):
        quiet.write("a", {f"after-merge/{n}": text for n in ("acceptance.yaml", "spec-journal.md")})
    fid, after = feature_id_of("a"), f"{feature_path('a')}/after-merge/acceptance.yaml"
    got = layout_for(quiet.root).recorded(quiet.view().features, "acceptance-fragment")
    assert list(got) == [fid]
    assert got[fid].texts == {after: "two\n"}
    assert [v.texts for v in got[fid].versions] == [{after: "one\n"}, {after: "two\n"}]
    assert got[fid].versions[0].when < got[fid].versions[1].when


def test_a_root_read_with_no_placement(tmp_path: Path, quiet: CleanProduct) -> None:
    """A directory that already is an artifact root, and a space a caller already holds."""
    tree = tmp_path / "copy"
    assert layout_at(tree).path("plan", "p") == tree / "docs/fr/plans/p"
    of, fid = layout_of(space_for(quiet.root), quiet.root), feature_id_of("x")
    assert of.path("run", fid, feature=fid) == quiet.feature_root("x") / "runs/x/run.yaml"
