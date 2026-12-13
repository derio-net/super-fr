"""`fr.artifacts.layout`: one module says where every artifact is (spec
2026-12-12-fr-branch-layout R13, section C).

Every expected path here is a literal, written out: a value computed with `fr.artifacts.paths`
would move with the thing under test.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.layout import Layout, RowUnknownError, layout_at, layout_for, layout_of
from fr.artifacts.paths import KIND_DIRS
from fr.placement.merged import merged_features
from fr.settings import SettingsError

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_merged import Product, _home, _row, quiet, stealthy, tick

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


@pytest.mark.parametrize("placement", ["quiet", "stealthy"])
def test_every_path_outside_the_repo_placement(
    placement: str, request: pytest.FixtureRequest
) -> None:
    product: Product = request.getfixturevalue(placement)
    layout = layout_for(product.root)
    top = product.space.root
    own = product.space.feature
    assert own is not None
    assert (layout.placement, layout.root, layout.own) == (product.space.placement, top, own)
    for (kind, name), rel in ENTRIES.items():
        assert layout.path(kind, name) == top / "features" / own / rel, kind
        there = top / "features/feat__x" / rel
        assert layout.path(kind, name, feature="feat__x") == there, kind
        assert layout.id_of(there) == (kind, name), kind
        assert layout.id_of(f"features/feat__x/{rel}") == (kind, name), kind
        home = layout.home_of(there)
        assert home is not None and (home.feature, home.after_merge) == ("feat__x", False), kind
        assert layout.name_of(there) == f"features/feat__x/{rel}", kind
    for (kind, name), rel in EPICS.items():
        assert layout.path(kind, name) == top / "epics" / rel, kind
        assert layout.id_of(top / "epics" / rel) == (kind, name), kind
        assert layout.home_of(top / "epics" / rel) is None, kind


def test_a_file_inside_an_artifact_is_that_artifact(quiet: Product) -> None:
    layout = layout_for(quiet.root)
    for below, want in {
        "docs/fr/plans/p/01.yaml": ("plan", "p"),
        "docs/fr/runs/r.records/x__phase-1.yaml": ("records", "r"),
        "docs/superpowers/specs/a.md": ("spec", "a"),  # a root written before the rename
        "docs/acceptance/features/a.yaml": ("acceptance-fragment", "a"),
        "OWNER": None,
        "src/x.py": None,
    }.items():
        assert layout.id_of(f"features/feat__x/{below}") == want, below
    assert layout.id_of("elsewhere/x.yaml") is None


def test_what_is_recorded_after_the_merge(quiet: Product) -> None:
    layout = layout_for(quiet.root)
    ledger = quiet.space.root / "ledger/feat__x"
    for (kind, name), where in {
        ("gate-passes", ""): ledger / "gate-passes.yaml",
        ("acceptance-fragment", "a"): ledger / "docs/acceptance/features/a.yaml",
        ("journal-specs", "a"): ledger / "docs/fr/journals/specs/a.md",
        ("journal-plans", "a"): ledger / "docs/fr/journals/plans/a.md",
        ("usage", "r"): ledger / "docs/fr/usage/r.yaml",
    }.items():
        assert layout.after_merge("feat__x", kind, name) == where, kind
        home = layout.home_of(where)
        assert home is not None and (home.feature, home.after_merge) == ("feat__x", True), kind
        assert layout.id_of(where) == (kind, name), kind
    # the merge record itself sits in the feature's own root
    merged = layout.after_merge("feat__x", "merged")
    assert merged == quiet.space.root / "features/feat__x/merged.yaml"


def test_a_feature_directory_that_leaves_the_features_names_no_path(
    quiet: Product, tmp_path: Path
) -> None:
    from fr.settings import SettingsError

    outside = tmp_path / "outside"
    outside.mkdir()
    (quiet.space.root / "features").mkdir(exist_ok=True)
    (quiet.space.root / "features" / "feat__link").symlink_to(outside, target_is_directory=True)
    layout = layout_for(quiet.root)
    with pytest.raises(SettingsError, match="outside the features"):
        layout.path("spec", "a", feature="feat__link")
    with pytest.raises(SettingsError, match="outside the features"):
        layout.emitted("", feature="feat__link")
    # a reader of many features reads the others and names the link
    assert list(layout.linked_out()) == ["feat__link"]
    assert "feat__link" not in [f.id for f in layout.features()]
    # a link that stays inside the features is a path like any other
    (quiet.space.root / "features" / "feat__same").symlink_to("feat__x", target_is_directory=True)
    assert layout.path("spec", "a", feature="feat__same")


def test_validation_names_a_feature_directory_that_is_a_link_out(
    quiet: Product, tmp_path: Path
) -> None:
    from fr.artifacts.validate import _linked_feature_issues

    outside = tmp_path / "outside"
    outside.mkdir()
    (quiet.space.root / "features").mkdir(exist_ok=True)
    (quiet.space.root / "features" / "feat__link").symlink_to(outside, target_is_directory=True)
    issues = _linked_feature_issues(quiet.root)
    assert [i.path.name for i in issues] == ["feat__link"]
    assert "link out of the features directory" in issues[0].message


def test_an_id_that_is_no_path_segment_names_no_path(quiet: Product) -> None:
    from fr.settings import SettingsError

    layout = layout_for(quiet.root)
    for bad in ("..", "a/b", ""):
        with pytest.raises(SettingsError):
            layout.after_merge(bad, "merged")
        with pytest.raises(SettingsError):
            layout.path("spec", "a", feature=bad)


def test_a_path_a_cursor_recorded_is_read_below_its_feature(quiet: Product) -> None:
    rel = "docs/fr/specs/a-design.md"
    assert layout_at(quiet.root).emitted(rel) == quiet.root / rel
    there = quiet.space.root / "features/feat__x" / rel
    assert layout_for(quiet.root).emitted(rel, feature="feat__x") == there


@pytest.mark.parametrize("placement", ["quiet", "stealthy"])
def test_the_features_with_their_branch_base_and_heads(
    placement: str, request: pytest.FixtureRequest
) -> None:
    product: Product = request.getfixturevalue(placement)
    base = git(product.ops, "rev-parse", "main").strip()
    product.feature("b")
    product.feature("a")
    heads = {n: git(product.ops, "rev-parse", f"feat/{n}").strip() for n in "ab"}
    got = {f.id: f for f in layout_for(product.root).features() if f.id != product.space.feature}
    assert list(got) == ["feat__a", "feat__b"]
    for n in "ab":
        f = got[f"feat__{n}"]
        assert f.root == product.space.root / "features" / f"feat__{n}"
        assert (f.branch, f.base, tuple(f.heads)) == (f"feat/{n}", base, (heads[n],))


def test_a_layout_kept_over_a_write_gives_no_later_one_its_old_answer(quiet: Product) -> None:
    """`merged_features` keeps its answers by each feature's stamp: one taken after what it
    stands for was read would file the old answer under the new key (review p1-r2)."""
    quiet.feature("a")
    quiet.merge("a")
    quiet.delete_branch("a")  # only HEADS says what the branch held
    heads = quiet.feature_root("a") / "HEADS"
    recorded = heads.read_text()
    heads.write_text("")
    kept = layout_for(quiet.root)
    assert [tuple(f.heads) for f in kept.features() if f.id == "feat__a"] == [()]
    heads.write_text(recorded)
    assert merged_features(kept, quiet.root).features == (), "what it read first"
    (found,) = merged_features(layout_for(quiet.root), quiet.root).features
    assert found.feature == "feat__a"


@pytest.mark.parametrize("placement", ["repo", "quiet", "stealthy"])
def test_the_name_rel_gives_is_taken_back_by_id_of(
    placement: str, request: pytest.FixtureRequest
) -> None:
    got = request.getfixturevalue(placement)
    layout = layout_for(got if isinstance(got, Path) else got.root)
    folders = {"superpowers", "archive", "journal", "journal-archived", "acceptance"}
    for kind, name in ENTRIES:
        if kind not in folders:  # those hold other kinds, or files that are no artifact
            assert layout.id_of(layout.rel(kind, name)) == (kind, name)


def test_the_features_of_a_repo_are_its_one_root(repo: Path) -> None:
    (only,) = layout_for(repo).features()
    assert (only.id, only.root, only.branch) == ("", repo, None)


def test_the_feature_of_a_branch(quiet: Product) -> None:
    layout = layout_for(quiet.root)
    assert layout.feature_of_branch("feat/a-b") == "feat__a-b"
    assert layout.feature_of_branch("feat/../../x") is None


def test_a_branch_gives_its_feature_strictly_or_by_slug(quiet: Product) -> None:
    layout = layout_for(quiet.root)
    assert layout.feature_for_branch("feat/a-b") == "feat__a-b"
    assert layout.slug_of_branch("feat/a-b") == "feat__a-b"
    with pytest.raises(SettingsError):
        layout.feature_for_branch("feat/../../x")


def test_the_epic_root_is_the_checkout_under_repo(repo: Path) -> None:
    assert layout_for(repo).epic_root == repo


def test_the_epic_root_is_a_folder_beside_the_features_outside_repo(quiet: Product) -> None:
    assert layout_for(quiet.root).epic_root == quiet.wt / "epics"


def test_what_a_root_holds(quiet: Product) -> None:
    quiet.feature("a", rows=[_row("r")])
    plans = quiet.feature_root("a") / "docs/fr/plans"
    (plans / "p").mkdir(parents=True)
    (plans / "p/_meta.yaml").write_text("x: 1\n")
    (plans / "empty").mkdir()
    layout = layout_for(quiet.root)
    assert layout.held("plan", feature="feat__a") == {"p": plans / "p"}
    specs = layout.held("spec", feature="feat__a")
    assert list(specs) == ["2026-01-01-alpha-design", "a-design"]
    assert layout.held("run", feature="feat__a") == {}


def test_the_frozen_commit_and_the_files_there(quiet: Product) -> None:
    quiet.feature("a", rows=[_row("r")])
    frozen = git(quiet.wt, "rev-parse", "HEAD").strip()
    quiet.merge("a")
    quiet.write_fragment("a", [_row("r"), _row("late")])
    quiet.fr_commit("a")
    layout = layout_for(quiet.root)
    (a,) = quiet.view().features
    assert layout.frozen_commit(a, "acceptance-fragment") == (frozen, None)
    assert layout.frozen_commits([a], "spec") == {"feat__a": (frozen, None)}
    want = ("feat__a", frozen, "acceptance-fragment")
    got = layout.files([want])[want]
    name = "features/feat__a/docs/acceptance/features/a.yaml"
    assert isinstance(got, dict) and list(got) == [name] and "late" not in got[name]
    absent = ("feat__a", frozen, "run")
    assert layout.files([absent]) == {absent: {}}


def test_the_files_of_a_kind_are_its_own_artifacts_alone(quiet: Product) -> None:
    """A run's records and its shape sit beside the cursor and are no cursor."""
    quiet.feature("a")
    runs = quiet.feature_root("a") / "docs/fr/runs"
    (runs / "r.records").mkdir(parents=True)
    for name in ("r.yaml", "r.shape.md", "r.records/deliver.yaml"):
        (runs / name).write_text("x: 1\n")
    quiet.fr_commit("a")
    at = git(quiet.wt, "rev-parse", "HEAD").strip()
    layout = layout_for(quiet.root)
    top = "features/feat__a/docs/fr/runs"
    got = layout.files([("feat__a", at, "run"), ("feat__a", at, "records")])
    assert got["feat__a", at, "run"] == {f"{top}/r.yaml": "x: 1\n"}
    assert got["feat__a", at, "records"] == {f"{top}/r.records/deliver.yaml": "x: 1\n"}


def test_the_holders_of_a_kind_at_the_pushed_tip(quiet: Product) -> None:
    quiet.feature("a", rows=[_row("r")])
    quiet.feature("b", rows=[_row("s")])
    held = layout_for(quiet.root).holders("spec")
    assert held == [
        ("2026-01-01-alpha-design", "feat__a"),
        ("a-design", "feat__a"),
        ("2026-01-01-alpha-design", "feat__b"),
        ("b-design", "feat__b"),
    ]


def test_what_every_feature_holds_at_the_ref(quiet: Product) -> None:
    quiet.feature("a", rows=[_row("r")])
    assert list(layout_for(quiet.root).every("acceptance-fragment")) == ["feat__a"]


def test_the_records_of_a_merged_feature_with_their_history(quiet: Product) -> None:
    quiet.feature("a", rows=[_row("r")])
    quiet.feature("b")
    for name in "ab":
        quiet.merge(name)
    ledger = quiet.space.root / "ledger/feat__a/docs/acceptance/features"
    ledger.mkdir(parents=True)
    for text in ("one\n", "two\n"):
        tick()
        (ledger / "a.yaml").write_text(text)
        (ledger / "notes.txt").write_text(text)
        git(quiet.wt, "add", "-A")
        git(quiet.wt, "commit", "-qm", "x")
        git(quiet.wt, "push", "-q", "origin", "HEAD:fr")
    got = layout_for(quiet.root).recorded(quiet.view().features, "acceptance-fragment")
    assert list(got) == ["feat__a"]
    name = "ledger/feat__a/docs/acceptance/features/a.yaml"
    assert got["feat__a"].texts == {name: "two\n"}
    assert got["feat__a"].stray == ("ledger/feat__a/docs/acceptance/features/notes.txt",)
    assert [v.texts for v in got["feat__a"].versions] == [{name: "one\n"}, {name: "two\n"}]
    assert got["feat__a"].versions[0].when < got["feat__a"].versions[1].when


def test_a_row_is_owned_by_the_feature_that_defines_it(quiet: Product) -> None:
    quiet.feature("a", rows=[_row("r")])
    layout = layout_for(quiet.root)
    assert layout.owner_of_row("feat__a", "a") == "feat__a"
    assert layout.carried_runs("feat__a") is None


def test_a_row_the_move_filed_apart_is_owned_by_the_run_that_emitted_its_spec(
    quiet: Product,
) -> None:
    """The stopgap of #1996: a `moved/<slug>` feature's branch never existed."""

    def born(fid: str, files: dict[str, str]) -> None:
        root = quiet.space.root / "features" / fid
        for rel, text in {"merged.yaml": "[]\n", **files}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        tick()
        git(quiet.wt, "add", "-A")
        git(quiet.wt, "commit", "-qm", fid)
        git(quiet.wt, "push", "-q", "origin", "HEAD:fr")

    cursor = "workflow: fr-goal@1\nsteps:\n  a:\n    emitted: {spec: docs/fr/specs/s-design.md}\n"
    born("feat__built", {"OWNER": "feat/built\n", "docs/fr/runs/r.yaml": cursor})
    born("moved__s", {"OWNER": "moved/s\n"})
    born("moved__t", {"OWNER": "moved/t\n"})
    layout = layout_for(quiet.root)
    assert layout.owner_of_row("moved__s", "s") == "feat__built"
    assert layout.owner_of_row("moved__s") == "feat__built"  # its own spec
    assert layout.carried_runs("moved__s") == [cursor]
    with pytest.raises(RowUnknownError, match="no run the move carried emitted spec t"):
        layout.owner_of_row("moved__t", "t")


def test_a_root_read_with_no_placement(tmp_path: Path, quiet: Product) -> None:
    """A directory that already is an artifact root, and a space a caller already holds."""
    tree = tmp_path / "copy"
    assert layout_at(tree).path("plan", "p") == tree / "docs/fr/plans/p"
    of = layout_of(quiet.space, quiet.root)
    assert of.path("run", "r", feature="feat__x") == (
        quiet.space.root / "features/feat__x/docs/fr/runs/r.yaml"
    )


def test_the_names_beside_a_cursor_are_the_ones_their_writers_use() -> None:
    from fr.artifacts.paths import RECORDS_SUFFIX
    from fr.placement.stealth import PLACEMENT_SUFFIX
    from fr.record.pr_body import DURABLE_PR_BODY_SUFFIX
    from fr.shape import SHAPE_FILE_SUFFIX

    names = (RECORDS_SUFFIX, SHAPE_FILE_SUFFIX, DURABLE_PR_BODY_SUFFIX, PLACEMENT_SUFFIX)
    assert names == (".records", ".shape.md", ".pr-body.md", ".stealth.json")


def test_a_path_alone_says_whose_it_is_and_when_it_was_recorded() -> None:
    """What a structure validator has: a path, with no checkout to ask."""
    from fr.artifacts.layout import feature_at, fragment_after_merge

    own = Path("/x/fr/features/feat__a/docs/acceptance/features/a.yaml")
    later = Path("/x/fr/ledger/feat__a/docs/acceptance/features/a.yaml")
    assert feature_at(Path("/x/fr/features/feat__a/docs/fr/changes/feat__a.yaml")) == "feat__a"
    assert feature_at(own) == "feat__a"
    assert feature_at(Path("/x/product/docs/fr/changes/feat__a.yaml")) is None
    assert feature_at(Path("/x/features")) is None
    assert fragment_after_merge(later) and not fragment_after_merge(own)
    assert not fragment_after_merge(Path("docs/acceptance/features/a.yaml"))
