"""`CleanLayout`: where everything is in the clean layout of the placement branch (spec
2026-12-12-fr-branch-layout R1-R5, R8-R10, section A).

Every expected path here is a literal. What every `Layout` promises, this one included, is held
by `test_layout_contract.py`; this file pins what only this layout does: its directories, its
ids, the old ids that go on resolving, and what it refuses.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.clean_layout import AmbiguousIdError, CleanLayout, clean_over
from fr.artifacts.feature_kind import FeatureFile, Formerly, parse_feature, render_feature
from fr.artifacts.layout import RowUnknownError
from fr.settings import SettingsError

A, B = "a" * 40, "b" * 40
F = "2026-12-quiet-cutover"

ROOT = paths.ARTIFACT_ROOT


def make(root: Path, month: str, name: str, **fields: object) -> Path:
    """A feature directory with its `feature.yaml`, written the way the layout reads it."""
    directory = root / "features" / month / name
    directory.mkdir(parents=True)
    data: dict[str, object] = {"fr_schema": 1, **fields}
    (directory / "feature.yaml").write_text(render_feature(FeatureFile.model_validate(data)))
    return directory


@pytest.fixture
def root(tmp_path: Path) -> Path:
    out = tmp_path / "top"
    out.mkdir()
    return out


def layout(root: Path, own: str | None = None, month: str = "2026-12") -> CleanLayout:
    return clean_over(root, paths.QUIET, own, month=lambda: month)


# --- where every kind is --------------------------------------------------------------

PATHS = {
    ("spec", F): "features/2026-12/quiet-cutover/spec.md",
    ("journal-specs", F): "features/2026-12/quiet-cutover/spec-journal.md",
    ("acceptance-fragment", F): "features/2026-12/quiet-cutover/acceptance.yaml",
    ("change", F): "features/2026-12/quiet-cutover/change.yaml",
    ("plan", f"{F}--cutover"): "features/2026-12/quiet-cutover/plans/cutover",
    ("journal-plans", f"{F}--cutover"): "features/2026-12/quiet-cutover/plans/cutover/journal.md",
    ("run", F): "features/2026-12/quiet-cutover/runs/quiet-cutover/run.yaml",
    ("run", f"{F}--run-2"): "features/2026-12/quiet-cutover/runs/quiet-cutover--run-2/run.yaml",
    ("usage", F): "features/2026-12/quiet-cutover/runs/quiet-cutover/usage.yaml",
    ("records", F): "features/2026-12/quiet-cutover/runs/quiet-cutover/records",
    ("shape", F): "features/2026-12/quiet-cutover/runs/quiet-cutover/shape.md",
    ("pr-body", F): "features/2026-12/quiet-cutover/runs/quiet-cutover/pr-body.md",
    ("heads", F): "features/2026-12/quiet-cutover/runs/quiet-cutover/heads.json",
    # A planless fix's carriers beside its run (spec 2026-12-batch-workflow-solo §D).
    ("followup", F): "features/2026-12/quiet-cutover/runs/quiet-cutover/followup.yaml",
    ("tester-results", F): (
        "features/2026-12/quiet-cutover/runs/quiet-cutover/tester-results.yaml"
    ),
    ("journal-debug", f"{F}--clobber"): "features/2026-12/quiet-cutover/debug/clobber.md",
    ("evidence", "walk/x.txt"): "features/2026-12/quiet-cutover/evidence/walk/x.txt",
    ("feature", F): "features/2026-12/quiet-cutover/feature.yaml",
}
AFTER = {
    ("merged", ""): "after-merge/merged.yaml",
    ("gate-passes", ""): "after-merge/gate-passes.yaml",
    ("acceptance-fragment", F): "after-merge/acceptance.yaml",
    ("journal-specs", F): "after-merge/spec-journal.md",
    ("journal-plans", f"{F}--cutover"): "after-merge/plan-journal-cutover.md",
    ("usage", F): "after-merge/usage/quiet-cutover.yaml",
    # A planless run's op records after the merge (spec 2026-12-batch-workflow-solo §D).
    ("journal-debug", f"{F}--clobber"): "after-merge/debug-journal-clobber.md",
}
OUTSIDE = {
    ("epic", "metadata"): "epics/metadata/epic.md",
    ("journal-epics", "metadata"): "epics/metadata/journal.md",
    ("epic-closed", "metadata"): "epics/metadata/closed.yaml",
    ("acceptance-fragment", "legacy"): "repo/legacy-acceptance.yaml",
    ("audit-archived", "a.md"): "repo/audits/a.md",
    ("brainstorm", "b.md"): "repo/brainstorms/b.md",
    ("plan-legacy-archived", "old"): "repo/old-plans/old",
    ("formerly", ""): "repo/formerly.yaml",
}


def test_every_path_is_where_the_spec_puts_it(root: Path) -> None:
    make(root, "2026-12", "quiet-cutover", branch="feat/quiet-cutover")
    lay = layout(root, F)
    for (kind, name), rel in PATHS.items():
        assert lay.path(kind, name) == root / rel, (kind, name)
        assert lay.path(kind, name, feature=F) == root / rel
        assert lay.id_of(root / rel) == (kind, name), (kind, name)
        assert lay.home_of(root / rel) is not None
    for (kind, name), rel in AFTER.items():
        where = lay.after_merge(F, kind, name)
        assert where == root / "features/2026-12/quiet-cutover" / rel, (kind, name)
        assert lay.id_of(where) == (kind, name)
        home = lay.home_of(where)
        assert home is not None and home.after_merge and home.feature == F
    for (kind, name), rel in OUTSIDE.items():
        assert lay.path(kind, name) == root / rel, (kind, name)
        assert lay.id_of(root / rel) == (kind, name), (kind, name)
        home = lay.home_of(root / rel)
        # the legacy rows are no feature's, and a reader of rows asks whose each file is
        assert (home.feature if home else None) == ("repo" if name == "legacy" else None)


def test_where_a_kind_is_kept(root: Path) -> None:
    make(root, "2026-12", "quiet-cutover", branch="feat/quiet-cutover")
    lay = layout(root, F)
    here = root / "features/2026-12/quiet-cutover"
    assert lay.path("plan") == here / "plans"
    assert lay.path("run") == here / "runs"
    assert lay.path("journal-debug") == here / "debug"
    assert lay.path("evidence") == here / "evidence"
    assert lay.path("epic") == root / "epics"
    assert lay.epic_root == root / "epics" and lay.features_dir == root / "features"
    assert lay.record_dir(F) == here / "after-merge"


def test_a_name_that_is_not_this_features_is_refused(root: Path) -> None:
    make(root, "2026-12", "quiet-cutover", branch="feat/quiet-cutover")
    lay = layout(root, F)
    for kind, name in (("spec", "2026-12-other"), ("plan", "2026-12-other--p"), ("plan", "p")):
        with pytest.raises(SettingsError, match="not"):
            lay.path(kind, name, feature=F)
    with pytest.raises(SettingsError, match="run-"):
        lay.path("plan", f"{F}--run-2", feature=F)
    with pytest.raises(SettingsError, match="archive"):
        lay.path("run-archived", F, feature=F)


def test_a_slash_id_is_taken_wherever_an_id_is(root: Path) -> None:
    make(root, "2026-12", "quiet-cutover", branch="feat/quiet-cutover")
    lay = layout(root, F)
    assert lay.path("spec", "2026-12/quiet-cutover") == lay.path("spec", F)
    assert lay.path("plan", "2026-12/quiet-cutover--cutover") == lay.path("plan", f"{F}--cutover")


def test_the_feature_of_an_id_alone_is_found_without_being_told(root: Path) -> None:
    make(root, "2026-12", "quiet-cutover", branch="feat/quiet-cutover")
    make(root, "2026-11", "other", branch="feat/other")
    lay = layout(root, F)
    assert lay.path("spec", "2026-11-other") == root / "features/2026-11/other/spec.md"
    assert lay.path("run", "2026-11-other--run-2") == (
        root / "features/2026-11/other/runs/other--run-2/run.yaml"
    )


# --- old ids go on resolving ------------------------------------------------------------


def converted(root: Path) -> CleanLayout:
    formerly = Formerly(
        features=["feat__quiet-cutover", "moved__2026-12-09-quiet-cutover"],
        spec="2026-12-09-quiet-cutover",
        plans={"cutover": "2026-12-07-cutover"},
        runs={"cutover": "2026-12-07-cutover"},
        debug={"clobber": "2026-07-23-marketplace-config-clobber"},
        paths={f"{ROOT}/notes/x.md": "evidence/x.md"},
    )
    make(root, "2026-12", "quiet-cutover", branch="feat/quiet-cutover", base=A, formerly=formerly)
    return layout(root)


def test_an_old_id_of_each_kind_resolves_to_the_new_file(root: Path) -> None:
    lay = converted(root)
    here = root / "features/2026-12/quiet-cutover"
    assert lay.path("spec", "2026-12-09-quiet-cutover") == here / "spec.md"
    assert lay.path("acceptance-fragment", "2026-12-09-quiet-cutover") == here / "acceptance.yaml"
    assert lay.path("journal-specs", "2026-12-09-quiet-cutover") == here / "spec-journal.md"
    assert lay.path("plan", "2026-12-07-cutover") == here / "plans/cutover"
    assert lay.path("journal-plans", "2026-12-07-cutover") == here / "plans/cutover/journal.md"
    assert lay.path("run", "2026-12-07-cutover") == here / "runs/cutover/run.yaml"
    assert lay.path("usage", "2026-12-07-cutover") == here / "runs/cutover/usage.yaml"
    assert lay.path("journal-debug", "2026-07-23-marketplace-config-clobber") == (
        here / "debug/clobber.md"
    )
    assert lay.path("change", "feat__quiet-cutover") == here / "change.yaml"
    assert lay.path("spec", "moved__2026-12-09-quiet-cutover") == here / "spec.md"


def test_an_old_id_is_the_feature_asked_for_too(root: Path) -> None:
    lay = converted(root)
    here = root / "features/2026-12/quiet-cutover"
    assert lay.path("plan", "2026-12-07-cutover", feature="feat__quiet-cutover") == (
        here / "plans/cutover"
    )
    assert lay.bookkeeping("feat__quiet-cutover").where("owner") == here / "feature.yaml"
    assert lay.record_dir("feat__quiet-cutover") == here / "after-merge"


def test_the_new_run_name_of_a_converted_run_resolves_by_its_folder(root: Path) -> None:
    lay = converted(root)
    assert lay.path("run", "2026-12-cutover") == (
        root / "features/2026-12/quiet-cutover/runs/cutover/run.yaml"
    )


def test_an_old_path_is_read_as_the_old_id_it_holds(root: Path) -> None:
    lay = converted(root)
    here = root / "features/2026-12/quiet-cutover"
    assert lay.emitted(f"{ROOT}/specs/2026-12-09-quiet-cutover-design.md") == here / "spec.md"
    assert lay.emitted(f"{ROOT}/plans/2026-12-07-cutover") == here / "plans/cutover"
    assert lay.emitted(f"{ROOT}/notes/x.md") == here / "evidence/x.md"
    assert lay.emitted("spec.md", feature=F) == here / "spec.md"
    assert lay.emitted("features/2026-12/quiet-cutover/plans/cutover") == here / "plans/cutover"
    assert lay.id_of(f"{ROOT}/specs/2026-12-09-quiet-cutover-design.md") == (
        "spec",
        "2026-12-09-quiet-cutover-design",
    )


def test_an_id_two_features_hold_is_refused_naming_both(root: Path) -> None:
    for name in ("one", "two"):
        make(root, "2026-12", name, branch=f"feat/{name}", formerly=Formerly(spec="2026-01-a"))
    with pytest.raises(AmbiguousIdError, match="2026-12-one.*2026-12-two|2026-12-two.*2026-12-one"):
        layout(root).path("spec", "2026-01-a")


def test_an_old_feature_id_two_features_share_resolves_with_the_file_asked_for(
    root: Path,
) -> None:
    """Three branches here held two runs for two specs each (§D, rule 1)."""
    make(
        root,
        "2026-12",
        "one",
        branch="feat/x",
        formerly=Formerly(features=["feat__x"], plans={"p": "2026-01-p"}),
    )
    make(
        root,
        "2026-12",
        "two",
        branch="feat/x",
        formerly=Formerly(features=["feat__x"], plans={"q": "2026-02-q"}),
    )
    lay = layout(root)
    assert lay.path("plan", "2026-02-q", feature="feat__x") == (
        root / "features/2026-12/two/plans/q"
    )
    with pytest.raises(AmbiguousIdError, match="feat__x"):
        lay.record_dir("feat__x")


def test_an_id_that_no_feature_holds_is_refused(root: Path) -> None:
    lay = converted(root)
    with pytest.raises(SettingsError, match="2026-01-nothing"):
        lay.path("plan", "2026-01-nothing")


# --- features, branches and names --------------------------------------------------------


def test_the_features_are_listed_by_id_with_what_feature_yaml_says(root: Path) -> None:
    make(root, "2026-12", "b", branch="feat/b", base=A, heads=[B])
    make(root, "2026-11", "a")
    lay = layout(root)
    assert [f.id for f in lay.features()] == ["2026-11-a", "2026-12-b"]
    a, b = lay.features()
    assert (a.branch, a.base, list(a.heads)) == (None, None, [])
    assert (b.branch, b.base, list(b.heads)) == ("feat/b", A, [B])
    assert b.root == root / "features/2026-12/b"


def test_a_branch_is_found_by_its_text_and_never_by_its_name(root: Path) -> None:
    make(root, "2026-12", "weird", branch="feat/quiet-cutover")
    lay = layout(root)
    assert lay.feature_of_branch("feat/quiet-cutover") == "2026-12-weird"
    assert lay.feature_for_branch("feat/quiet-cutover") == "2026-12-weird"
    assert lay.feature_of_branch("feat/nobody") is None
    assert lay.feature_of_branch("feat/../x") is None
    assert lay.feature_for_branch("feat/nobody") == "2026-12-nobody"
    with pytest.raises(SettingsError):
        lay.feature_for_branch("feat/../x")
    assert lay.slug_of_branch("feat/a-b") == "feat__a-b"


def test_a_new_branch_takes_the_month_it_is_first_written_in(root: Path) -> None:
    make(root, "2026-11", "x", branch="feat/x")
    assert layout(root, month="2027-01").feature_for_branch("fix/x") == "2027-01-x"
    make(root, "2027-01", "x", branch="fix/x")
    assert layout(root, month="2027-01").feature_for_branch("chore/x") == "2027-01-x-2"


def test_a_branch_used_again_after_its_feature_merged_gets_a_new_directory(root: Path) -> None:
    old = make(root, "2026-11", "x", branch="feat/x")
    (old / "after-merge").mkdir()
    (old / "after-merge/merged.yaml").write_text("- {merged: " + A + "}\n")
    lay = layout(root)
    assert lay.feature_of_branch("feat/x") == "2026-11-x"  # the newest, to read
    assert lay.feature_for_branch("feat/x") == "2026-12-x"  # a directory to write
    make(root, "2026-12", "x", branch="feat/x")
    again = layout(root)
    assert again.feature_of_branch("feat/x") == "2026-12-x"  # the one that has not merged
    assert again.feature_for_branch("feat/x") == "2026-12-x"


def test_a_fork_never_finds_this_repositorys_branch_of_the_same_name(root: Path) -> None:
    make(root, "2026-12", "x", branch="fix-x")
    make(root, "2026-12", "alice-fix-x", branch="fix-x", fork="alice")
    lay = layout(root)
    assert lay.feature_of_branch("fix-x") == "2026-12-x"
    assert lay.feature_of_branch("fix-x", fork="alice") == "2026-12-alice-fix-x"
    assert lay.feature_of_branch("fix-x", fork="bob") is None
    assert lay.feature_for_branch("fix-x", fork="bob") == "2026-12-bob-fix-x"


def test_a_name_an_old_id_equals_is_not_taken_for_a_new_feature(root: Path) -> None:
    make(root, "2026-12", "other", branch="feat/other", formerly=Formerly(spec="2026-12-x"))
    assert layout(root).feature_for_branch("feat/x") == "2026-12-x-2"


def test_a_link_out_of_the_features_is_no_feature_and_is_named(root: Path, tmp_path: Path) -> None:
    make(root, "2026-12", "x", branch="feat/x")
    (tmp_path / "elsewhere").mkdir()
    (root / "features/2026-12/evil").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    (root / "features/2026-10").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    lay = layout(root)
    assert [f.id for f in lay.features()] == ["2026-12-x"]
    assert set(lay.linked_out()) == {"2026-12-evil", "2026-10"}
    with pytest.raises(SettingsError, match="link"):
        lay.path("spec", "2026-12-evil")


def test_a_feature_yaml_that_is_a_link_is_a_problem_and_never_read(
    root: Path, tmp_path: Path
) -> None:
    here = make(root, "2026-12", "x", branch="feat/x")
    outside = tmp_path / "other.yaml"
    outside.write_text("fr_schema: 1\nbranch: feat/stolen\n")
    (here / "feature.yaml").unlink()
    (here / "feature.yaml").symlink_to(outside)
    lay = layout(root)
    (feature,) = lay.features()
    assert feature.branch is None
    assert lay.feature_of_branch("feat/stolen") is None
    assert any("link" in p for p in lay.problems()["2026-12-x"])


def test_a_bad_feature_yaml_is_a_listed_problem_not_a_crash_and_is_never_written_over(
    root: Path,
) -> None:
    here = make(root, "2026-12", "x", branch="feat/x")
    (here / "feature.yaml").write_text("fr_schema: 1\nbranch: feat/x\nbase: nope\nsurprise: 1\n")
    lay = layout(root)
    (feature,) = lay.features()
    assert feature.branch is None and feature.base is None
    problems = lay.problems()["2026-12-x"]
    assert any("base" in p for p in problems) and any("surprise" in p for p in problems)
    assert all("features/2026-12/x/feature.yaml" in p for p in problems)
    with pytest.raises(SettingsError, match="feature.yaml"):
        lay.bookkeeping("2026-12-x").claim("feat/y", A)
    assert "surprise" in (here / "feature.yaml").read_text()


# --- bookkeeping --------------------------------------------------------------------------


def test_bookkeeping_answers_from_and_records_into_feature_yaml(root: Path) -> None:
    lay = layout(root)
    fid = lay.feature_for_branch("feat/x")
    book = lay.bookkeeping(fid)
    assert not book.claimed and book.branch_text is None and book.base is None
    assert book.claim("feat/x", A) == (root / "features/2026-12/x/feature.yaml",)
    assert book.claimed and book.branch_text == "feat/x" and book.base == A
    assert book.add_head(B) == root / "features/2026-12/x/feature.yaml"
    assert book.add_head(B) is None
    assert list(book.heads) == [B]
    assert book.merge_records == root / "features/2026-12/x/after-merge/merged.yaml"
    text = (root / "features/2026-12/x/feature.yaml").read_text()
    assert parse_feature(text).heads == [B] and not (root / "features/2026-12/x/HEADS").exists()


def test_a_claim_keeps_what_a_conversion_wrote_and_refuses_another_branch(root: Path) -> None:
    lay = converted(root)
    book = lay.bookkeeping("2026-12-quiet-cutover")
    with pytest.raises(SettingsError, match="feat/quiet-cutover"):
        book.claim("feat/other", A)
    book.claim("feat/quiet-cutover", B)  # the same branch again: its base is kept
    kept = parse_feature((root / "features/2026-12/quiet-cutover/feature.yaml").read_text())
    assert kept.base == A and kept.formerly is not None and kept.formerly.spec


def test_a_spec_nobody_started_is_claimed_by_the_first_branch(root: Path) -> None:
    make(root, "2026-12", "waiting")
    book = layout(root).bookkeeping("2026-12-waiting")
    assert not book.claimed
    book.claim("feat/waiting", A)
    assert book.claimed and book.branch_text == "feat/waiting"


def test_a_snapshot_is_put_back(root: Path) -> None:
    lay = layout(root)
    book = lay.bookkeeping(lay.feature_for_branch("feat/x"))
    book.claim("feat/x", A)
    before = book.snapshot()
    book.add_head(B)
    book.merge_records.parent.mkdir()
    book.merge_records.write_text("- {merged: " + A + "}\n")
    book.restore(before)
    assert list(book.heads) == [] and not book.merge_records.exists()
    book.restore({**before, book.where("owner"): None})
    assert not book.where("owner").exists()


def test_the_stamp_moves_with_the_bookkeeping(root: Path) -> None:
    lay = layout(root)
    book = lay.bookkeeping(lay.feature_for_branch("feat/x"))
    first = book.stamp
    book.claim("feat/x", A)
    second = book.stamp
    book.add_head(B)
    assert len({first, second, book.stamp}) == 3


# --- who owns a row ----------------------------------------------------------------------


def test_a_row_is_owned_by_the_branch_of_its_feature(root: Path) -> None:
    make(root, "2026-12", "x", branch="feat/x")
    assert layout(root).owner_of_row("2026-12-x") == "2026-12-x"


def test_a_row_cannot_be_told_when_its_feature_has_no_branch_or_another_names_its_spec(
    root: Path,
) -> None:
    make(root, "2026-12", "waiting")
    make(root, "2026-12", "delivered", branch="feat/d")
    make(root, "2026-12", "deliverer", branch="feat/e", spec="2026-12-delivered")
    lay = layout(root)
    with pytest.raises(RowUnknownError, match="no branch"):
        lay.owner_of_row("2026-12-waiting")
    with pytest.raises(RowUnknownError, match="2026-12-deliverer"):
        lay.owner_of_row("2026-12-delivered")
    assert lay.owner_of_row("2026-12-deliverer") == "2026-12-deliverer"
    with pytest.raises(RowUnknownError, match="not a feature"):
        lay.owner_of_row("2026-12-ghost")


def test_a_layout_is_a_snapshot_of_the_features_it_read_first(root: Path) -> None:
    make(root, "2026-12", "x", branch="feat/x")
    lay = layout(root)
    assert [f.id for f in lay.features()] == ["2026-12-x"]
    make(root, "2026-12", "y", branch="feat/y")
    assert [f.id for f in lay.features()] == ["2026-12-x"]
    assert [f.id for f in layout(root).features()] == ["2026-12-x", "2026-12-y"]
    assert lay.feature_for_branch("fix/y") == "2026-12-y-2"  # but a name on disk is taken


def test_a_checkout_that_writes_no_feature_has_no_default(root: Path) -> None:
    make(root, "2026-12", "x", branch="feat/x")
    lay = layout(root)
    assert lay.own is None
    with pytest.raises(SettingsError, match="no feature"):
        lay.path("run", "")
    assert lay.held("spec", feature="2026-12-x") == {}


def test_what_is_held_is_listed_by_id(root: Path) -> None:
    here = make(root, "2026-12", "x", branch="feat/x")
    (here / "plans/a").mkdir(parents=True)
    (here / "plans/a/_meta.yaml").write_text("x: 1\n")
    (here / "plans/empty").mkdir()
    (here / "runs/x").mkdir(parents=True)
    (here / "runs/x/run.yaml").write_text("x: 1\n")
    (here / "runs/x--run-2").mkdir()
    (here / "runs/x--run-2/run.yaml").write_text("x: 1\n")
    (here / "spec.md").write_text("x\n")
    lay = layout(root)
    assert lay.held("plan", feature="2026-12-x") == {"2026-12-x--a": here / "plans/a"}
    assert list(lay.held("run", feature="2026-12-x")) == ["2026-12-x", "2026-12-x--run-2"]
    assert lay.held("spec", feature="2026-12-x") == {"2026-12-x": here / "spec.md"}
    assert lay.held("usage", feature="2026-12-x") == {}
    assert lay.held("spec", feature="2026-12-nobody") == {}


def test_a_journal_id_names_both_of_its_parts_in_order(root: Path) -> None:
    here = make(root, "2026-12", "x", branch="feat/x")
    lay = layout(root)
    assert lay.journal_parts("journal-specs", "2026-12-x") == [
        here / "spec-journal.md",
        here / "after-merge/spec-journal.md",
    ]
    assert lay.journal_parts("journal-plans", "2026-12-x--p") == [
        here / "plans/p/journal.md",
        here / "after-merge/plan-journal-p.md",
    ]
    with pytest.raises(SettingsError):
        lay.journal_parts("spec", "2026-12-x")


def test_a_clean_layout_is_for_quiet_and_stealth(root: Path) -> None:
    with pytest.raises(SettingsError, match="quiet or stealth"):
        clean_over(root, paths.REPO, None)


# --- the inverse -------------------------------------------------------------------------


def test_the_table_names_every_kind_the_layout_keeps() -> None:
    from fr.artifacts.clean_layout import FEATURE_KINDS

    assert FEATURE_KINDS <= {kind for kind, _ in PATHS}


@pytest.mark.parametrize("month", ["2026-01", "2026-12", "2031-07"])
@pytest.mark.parametrize("name", ["a", "quiet-cutover", "x-2", "A.b_c-d", "12-fr-branch-layout"])
def test_an_id_takes_back_the_path_it_made_for_every_kind(
    root: Path, month: str, name: str
) -> None:
    from fr.artifacts.clean_layout import FEATURE_KINDS

    fid = f"{month}-{name}"
    lay = layout(root, fid, month)
    names = {
        **{k: fid for k in ("spec", "journal-specs", "acceptance-fragment", "change", "feature")},
        **{k: f"{fid}--plan-x" for k in ("plan", "journal-plans", "journal-debug")},
        **{
            k: fid
            for k in (
                *("run", "usage", "records", "shape", "pr-body", "heads"),
                *("followup", "tester-results"),  # spec 2026-12-batch-workflow-solo §D
            )
        },
        "evidence": "a/b.txt",
    }
    assert set(names) == FEATURE_KINDS
    for kind, ident in names.items():
        where = lay.path(kind, ident)
        assert lay.id_of(where) == (kind, ident), kind
        assert lay.id_of(lay.rel(kind, ident)) == (kind, ident), kind
        assert lay.path_in(lay.path("spec", fid).parent, kind, ident) == where, kind
    for kind, ident in (("run", f"{fid}--run-2"), ("usage", f"{fid}--run-12")):
        assert lay.id_of(lay.path(kind, ident)) == (kind, ident)
    for kind, ident in (
        ("journal-plans", f"{fid}--plan-x"),
        ("acceptance-fragment", fid),
        ("journal-specs", fid),
        ("usage", fid),
    ):
        where = lay.after_merge(fid, kind, ident)
        assert lay.id_of(where) == (kind, ident), kind


def test_the_clean_layout_is_named_where_the_layouts_are() -> None:
    from fr.artifacts import layout as layouts

    assert type(layouts.layout_over(Path("."), "quiet")) is CleanLayout


# --- what the layout refuses (path safety) -------------------------------------------------


def _elsewhere(root: Path) -> Path:
    out = root.parent / "elsewhere"
    out.mkdir(exist_ok=True)
    (out / "formerly.yaml").write_text("fr_schema: 1\n")
    (out / "merged.yaml").write_text("- {merged: x}\n")
    (out / "feature.yaml").write_text("fr_schema: 1\nbranch: feat/leak\n")
    return out


def test_repo_formerly_is_never_read_through_a_link(root: Path) -> None:
    out = _elsewhere(root)
    (root / "repo").mkdir()
    (root / "repo/formerly.yaml").symlink_to(out / "formerly.yaml")
    problems = layout(root).problems()
    assert "link" in " ".join(problems["repo"]) and "repo/formerly.yaml" in problems["repo"][0]
    assert layout(root).index.repo_formerly is None


def test_a_linked_repo_directory_is_no_place_to_read_formerly_from(root: Path) -> None:
    out = _elsewhere(root)
    (root / "repo").symlink_to(out, target_is_directory=True)
    assert "link" in " ".join(layout(root).problems()["repo"])


@pytest.mark.parametrize("where", ["feature", "repo"])
def test_a_file_that_is_not_text_is_a_problem_naming_it_never_a_crash(
    root: Path, where: str
) -> None:
    if where == "feature":
        make(root, "2026-12", "x", branch="feat/x")
        (root / "features/2026-12/x/feature.yaml").write_bytes(b"\xff\xfe\x00")
        problems = layout(root).problems()["2026-12-x"]
    else:
        (root / "repo").mkdir()
        (root / "repo/formerly.yaml").write_bytes(b"\xff\xfe\x00")
        problems = layout(root).problems()["repo"]
    assert any("cannot be read as text" in p for p in problems)
    assert any("feature.yaml" in p or "formerly.yaml" in p for p in problems)


def test_a_linked_features_directory_lists_nothing_and_says_why(root: Path) -> None:
    out = _elsewhere(root)
    make(out, "2026-12", "leak", branch="feat/leak")
    (root / "features").symlink_to(out / "features", target_is_directory=True)
    lay = layout(root)
    assert not lay.features()
    assert "link" in " ".join(lay.problems()["features"])


@pytest.mark.parametrize(
    "rel",
    [
        "/etc/passwd",
        "a\0b",
        "../x",
        "features/2026-12/x/../../../y",
        "features/2026-12/x/.git/config",
        "./x",
        "a//b",
    ],
)
def test_a_cursor_path_that_leaves_the_tree_is_refused_before_any_join(
    root: Path, rel: str
) -> None:
    make(root, "2026-12", "x", branch="feat/x")
    with pytest.raises(SettingsError):
        layout(root, "2026-12-x").emitted(rel, feature="2026-12-x")


def test_a_path_in_another_feature_is_refused_when_a_feature_is_given(root: Path) -> None:
    make(root, "2026-12", "x", branch="feat/x")
    make(root, "2026-12", "y", branch="feat/y")
    lay = layout(root, "2026-12-x")
    assert lay.emitted("features/2026-12/x/spec.md", feature="2026-12-x") == (
        root / "features/2026-12/x/spec.md"
    )
    with pytest.raises(SettingsError, match="another feature"):
        lay.emitted("features/2026-12/y/spec.md", feature="2026-12-x")


def test_a_folder_that_is_a_link_out_of_the_feature_is_refused_for_every_path(
    root: Path,
) -> None:
    out = _elsewhere(root)
    here = make(root, "2026-12", "x", branch="feat/x")
    (here / "after-merge").symlink_to(out, target_is_directory=True)
    (here / "plans").symlink_to(out, target_is_directory=True)
    lay = layout(root, "2026-12-x")
    for call in (
        lambda: lay.path("plan", "2026-12-x--p"),
        lambda: lay.after_merge("2026-12-x", "gate-passes"),
        lambda: lay.record_dir("2026-12-x") / "merged.yaml",
        lambda: lay.emitted("plans/p/_meta.yaml", feature="2026-12-x"),
        lambda: lay.path_in(here, "plan", "2026-12-x--p"),
        lambda: lay.bookkeeping("2026-12-x").merge_records,
    ):
        with pytest.raises(SettingsError, match="link"):
            call()
    assert (out / "merged.yaml").read_text() == "- {merged: x}\n"


def test_a_file_that_is_a_link_is_refused_even_when_it_stays_inside_the_feature(
    root: Path,
) -> None:
    out = _elsewhere(root)
    here = make(root, "2026-12", "x", branch="feat/x")
    (here / "spec.md").symlink_to(out / "formerly.yaml")
    (here / "real.md").write_text("t\n")
    (here / "change.yaml").symlink_to(here / "real.md")
    lay = layout(root, "2026-12-x")
    for kind in ("spec", "change"):
        with pytest.raises(SettingsError, match="link"):
            lay.path(kind, "2026-12-x")


def test_the_bookkeeping_files_never_go_through_a_link(root: Path) -> None:
    out = _elsewhere(root)
    here = make(root, "2026-12", "x", branch="feat/x")
    (here / "after-merge").mkdir()
    (here / "after-merge/merged.yaml").symlink_to(out / "merged.yaml")
    book = layout(root, "2026-12-x").bookkeeping("2026-12-x")
    with pytest.raises(SettingsError, match="link"):
        book.merge_records  # noqa: B018
    (here / "feature.yaml").unlink()
    (here / "feature.yaml").symlink_to(out / "feature.yaml")
    with pytest.raises(SettingsError, match="link"):
        book.claim("feat/x", A)
    with pytest.raises(SettingsError, match="link"):
        book.add_head(A)
    assert (out / "feature.yaml").read_text() == "fr_schema: 1\nbranch: feat/leak\n"
    assert not layout(root).index.entries["2026-12-x"].merged


def test_an_epic_or_repo_path_through_a_link_is_refused(root: Path) -> None:
    out = _elsewhere(root)
    (root / "epics").symlink_to(out, target_is_directory=True)
    (root / "repo").symlink_to(out, target_is_directory=True)
    lay = layout(root)
    for kind, name in (("epic", "e"), ("brainstorm", "b"), ("formerly", "")):
        with pytest.raises(SettingsError, match="link"):
            lay.path(kind, name)


def test_listing_resolves_no_file_of_a_feature(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for i in range(30):
        make(root, "2026-12", f"f{i}", branch=f"feat/f{i}")
    calls = []
    real = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda self, *a, **k: (calls.append(self), real(self))[1])
    assert len(layout(root).features()) == 30
    assert calls == []


# --- an id two features hold ----------------------------------------------------------------


def test_an_old_id_that_is_a_live_features_own_id_is_refused_naming_both(root: Path) -> None:
    make(root, "2026-12", "live", branch="feat/live")
    make(root, "2026-12", "other", branch="feat/o", formerly=Formerly(
        features=["2026-12-live"], spec="2026-12-live-s", plans={"p": "2026-12-live--p"},
        runs={"r": "2026-12-live--r"}, debug={"d": "2026-12-live--d"}))  # fmt: skip
    lay = layout(root)
    for call in (
        lambda: lay.path("spec", "2026-12-live"),
        lambda: lay.path("change", "2026-12-live"),
        lambda: lay.path("plan", "2026-12-live--p"),
        lambda: lay.path("run", "2026-12-live--r"),
        lambda: lay.path("journal-debug", "2026-12-live--d"),
        lambda: lay.bookkeeping("2026-12-live"),
        lambda: lay.path("spec", "2026-12-live", feature="2026-12-live"),
    ):
        with pytest.raises(AmbiguousIdError) as raised:
            call()
        assert "2026-12-live" in str(raised.value) and "2026-12-other" in str(raised.value)


def test_a_feature_that_holds_its_own_id_in_formerly_is_not_ambiguous(root: Path) -> None:
    make(root, "2026-12", "x", branch="feat/x", formerly=Formerly(features=["2026-12-x"]))
    assert layout(root).path("spec", "2026-12-x").name == "spec.md"


def test_an_old_id_equal_to_another_live_features_id_is_an_index_problem(root: Path) -> None:
    make(root, "2026-12", "live", branch="feat/live")
    make(root, "2026-12", "other", branch="feat/o", formerly=Formerly(features=["2026-12-live"]))
    problems = layout(root).problems()
    assert any(
        "2026-12-live" in p and "features/2026-12/other" in p for p in problems["2026-12-other"]
    )
    assert "2026-12-live" not in problems


# --- a row's owner fails closed only for the owner ------------------------------------------


@pytest.mark.parametrize("broken", ["invalid", "missing"])
def test_a_row_is_not_told_while_another_features_file_cannot_be_read(
    root: Path, broken: str
) -> None:
    make(root, "2026-12", "ok", branch="feat/ok")
    bad = make(root, "2026-12", "bad", branch="feat/bad")
    if broken == "invalid":
        (bad / "feature.yaml").write_text("fr_schema: 1\nsurprise: 1\n")
    else:
        (bad / "feature.yaml").rename(bad / "spec.md")  # git keeps no empty directory
    lay = layout(root)
    with pytest.raises(RowUnknownError, match="2026-12-bad"):
        lay.owner_of_row("2026-12-ok")
    assert [f.id for f in lay.features()] == ["2026-12-bad", "2026-12-ok"]
    assert lay.path("spec", "2026-12-ok").name == "spec.md"
    assert lay.feature_of_branch("feat/ok") == "2026-12-ok"


# --- no component below the root is a link ---------------------------------------------------


def _tree(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*")}


def _x(root: Path) -> Path:
    return make(root, "2026-12", "x", branch="feat/x")


def _stash(root: Path) -> Path:
    out = root.parent / "stash"
    out.mkdir(exist_ok=True)
    return out


def _linked_features_out(root: Path) -> None:
    out = _stash(root)
    make(out, "2026-12", "x", branch="feat/x")
    (root / "features").symlink_to(out / "features", target_is_directory=True)


def _linked_features_inside(root: Path) -> None:
    make(root / "stash", "2026-12", "x", branch="feat/x")
    (root / "features").symlink_to(root / "stash" / "features", target_is_directory=True)


def _linked_month(root: Path) -> None:
    out = _stash(root)
    (out / "x").mkdir()
    (root / "features").mkdir()
    (root / "features/2026-12").symlink_to(out, target_is_directory=True)


def _linked_feature(root: Path) -> None:
    here = make(root / "stash", "2026-12", "x", branch="feat/x")
    (root / "features/2026-12").mkdir(parents=True)
    (root / "features/2026-12/x").symlink_to(here, target_is_directory=True)


def _linked_folder(root: Path) -> None:
    here = _x(root)
    (here / "after-merge").symlink_to(_stash(root), target_is_directory=True)
    (here / "plans").symlink_to(here / "runs", target_is_directory=True)


def _linked_file(root: Path) -> None:
    here = _x(root)
    (here / "real.md").write_text("t\n")
    for name in ("spec.md", "change.yaml", "acceptance.yaml"):
        (here / name).symlink_to(here / "real.md")


def _dangling(root: Path) -> None:
    here = _x(root)
    (here / "after-merge").symlink_to(root / "nowhere", target_is_directory=True)
    (here / "spec.md").symlink_to(root / "nowhere.md")


def _to_dot_git(root: Path) -> None:
    (root / ".git").mkdir()
    for name in ("epics", "repo"):
        (root / name).symlink_to(root / ".git", target_is_directory=True)
    _x(root)


SETUPS = {
    "features-out": _linked_features_out,
    "features-inside": _linked_features_inside,
    "month": _linked_month,
    "feature": _linked_feature,
    "folder": _linked_folder,
    "file": _linked_file,
    "dangling": _dangling,
    "dot-git": _to_dot_git,
}


@pytest.mark.parametrize("setup", sorted(SETUPS))
def test_no_component_below_the_root_may_be_a_link(root: Path, setup: str) -> None:
    SETUPS[setup](root)
    before = _tree(root.parent)
    f = "2026-12-x"
    lay = layout(root, f)
    calls = [
        lambda: lay.path("spec", f),
        lambda: lay.path("change", f),
        lambda: lay.path("plan", f"{f}--p"),
        lambda: lay.path("epic", "e"),
        lambda: lay.path("brainstorm", "b"),
        lambda: lay.path("formerly"),
        lambda: lay.emitted("spec.md", feature=f),
        lambda: lay.emitted("epics/e/epic.md"),
        lambda: lay.emitted("repo/formerly.yaml"),
        lambda: lay.record_dir(f),
        lambda: lay.after_merge(f, "gate-passes"),
        lambda: lay.bookkeeping(f).claim("feat/x", A),
        lambda: lay.bookkeeping(f).add_head(B),
    ]
    refused = 0
    for call in calls:
        try:
            call()
        except SettingsError as e:
            refused += 1
            assert "link" in str(e), e
    assert refused, setup
    assert _tree(root.parent) == before, "nothing is written through a link"


@pytest.mark.parametrize(
    "setup, calls",
    [
        ("features-out", ["path", "emitted", "record_dir", "after_merge", "claim", "add_head"]),
        ("features-inside", ["path", "emitted", "record_dir", "after_merge", "claim", "add_head"]),
        ("month", ["path", "emitted", "record_dir", "after_merge", "claim", "add_head"]),
        ("feature", ["path", "emitted", "record_dir", "after_merge", "claim", "add_head"]),
        ("folder", ["after_merge", "record_dir"]),
        ("dot-git", ["epic", "repo"]),
    ],
)
def test_each_way_to_a_link_is_refused_by_name_where_it_is_met(
    root: Path, setup: str, calls: list[str]
) -> None:
    SETUPS[setup](root)
    f = "2026-12-x"
    lay = layout(root, f)
    ways = {
        "path": lambda: lay.path("spec", f),
        "emitted": lambda: lay.emitted("spec.md", feature=f),
        "record_dir": lambda: lay.record_dir(f) / "merged.yaml",
        "after_merge": lambda: lay.after_merge(f, "gate-passes"),
        "claim": lambda: lay.bookkeeping(f).claim("feat/x", A),
        "add_head": lambda: lay.bookkeeping(f).add_head(B),
        "epic": lambda: lay.path("epic", "e"),
        "repo": lambda: lay.path("brainstorm", "b"),
    }
    for name in calls:
        with pytest.raises(SettingsError, match="link"):
            ways[name]()


def test_a_root_reached_through_a_link_works(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    via = tmp_path / "via"
    via.symlink_to(real, target_is_directory=True)
    make(real, "2026-12", "x", branch="feat/x")
    lay = layout(via, "2026-12-x")
    assert lay.path("spec", "2026-12-x") == via / "features/2026-12/x/spec.md"
    lay.bookkeeping("2026-12-x").add_head(A)
    assert lay.emitted("features/2026-12/x/spec.md", feature="2026-12-x").name == "spec.md"
    assert layout(via).feature_of_branch("feat/x") == "2026-12-x"


def test_a_path_outside_the_root_is_refused(root: Path) -> None:
    from fr.artifacts.clean_layout import unlinked

    with pytest.raises(SettingsError, match="not below"):
        unlinked(root, root.parent / "else")
    with pytest.raises(SettingsError):
        unlinked(root, root / "a" / ".." / "b")


# --- a directory that cannot be read is no empty one (lens l-errors-r1) ----------------------


@pytest.fixture
def unreadable(root: Path) -> Iterator[Path]:
    make(root, "2026-12", "x", branch="feat/x")
    month = root / "features" / "2026-12"
    month.chmod(0o300)  # it may be entered, not listed
    try:
        yield month
    finally:
        month.chmod(0o755)


@pytest.mark.parametrize(
    "ask",
    [
        lambda lay: lay.new_feature("feat/x"),
        lambda lay: lay.feature_for_branch("feat/x"),
        lambda lay: [f.id for f in lay.features()],
    ],
    ids=["new feature", "feature for branch", "features"],
)
def test_a_month_that_cannot_be_listed_is_refused_by_name(
    root: Path, unreadable: Path, ask: Callable[[CleanLayout], object]
) -> None:
    with pytest.raises(SettingsError, match="cannot be read") as refused:
        ask(layout(root))
    assert str(unreadable) in str(refused.value)


def test_a_month_that_is_not_there_holds_nothing(root: Path) -> None:
    make(root, "2026-11", "x", branch="feat/x")
    assert layout(root).new_feature("feat/x") == "2026-12-x"
