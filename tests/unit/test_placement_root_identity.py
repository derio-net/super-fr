"""Placement history reads in an attached worktree with two spellings of HOME (#2122)."""

from pathlib import Path

import pytest
from fr.artifacts.registry import ARTIFACT_KINDS
from fr.artifacts.runner import migrate_text
from fr.artifacts.view import ViewUnreachable
from fr.cli import app
from fr.placement import merged, unconverted
from typer.testing import CliRunner

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import ROW, Product, _home, _row, quiet
from tests.unit.settings_repo import git

__all__ = ["_home", "clean_quiet", "quiet"]


@pytest.fixture
def alias_home(_home: Path) -> Path:
    alias = _home.with_name(_home.name.swapcase())
    if not alias.exists():
        pytest.skip("needs a case-insensitive volume")
    return alias


def _linked(product: Product, alias: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = Path.home()
    linked = home.parent / "linked"
    git(product.root, "worktree", "add", "-q", "-b", "feat/linked", str(linked), "main")
    monkeypatch.chdir(linked)
    monkeypatch.setenv("FR_REPO_ROOT", str(linked))
    monkeypatch.setenv("HOME", str(alias))
    return alias / product.wt.relative_to(home)


@pytest.mark.parametrize("legacy_switch", [False, True])
def test_attached_validation_and_status_read_the_merged_tree(
    alias_home: Path,
    clean_quiet: CleanProduct,
    monkeypatch: pytest.MonkeyPatch,
    legacy_switch: bool,
) -> None:
    product = clean_quiet
    if not legacy_switch:
        (product.wt / "settings.yaml").unlink()
        product.wt_commit(product.wt, "keep settings only on fr-config")
    product.feature("a", rows=[_row(ROW)])
    stamp = ARTIFACT_KINDS["spec"].current_version
    fragment = product.at("a", "acceptance-fragment").read_text()
    product.write(
        "a",
        {
            "spec.md": f"---\nfr_schema: {stamp}\n---\n# a\n",
            "acceptance.yaml": migrate_text("acceptance-fragment", fragment),
        },
    )
    sha = product.merge("a")
    product.feature("b")
    product.merge("b")
    roots = [product.feature_root(n).relative_to(product.wt) for n in "ab"]
    alias = _linked(product, alias_home, monkeypatch)
    top = Path(git(alias, "rev-parse", "--show-toplevel").strip())
    assert alias.samefile(top) and alias.resolve() != top.resolve()
    runner = CliRunner()
    checked = runner.invoke(app, ["validate", "artifacts"], catch_exceptions=False)
    assert checked.exit_code == 0, checked.output
    status = runner.invoke(app, ["acceptance", "status"], catch_exceptions=False)
    assert status.exit_code == 0, status.output
    assert f"at {sha[:12]}" in status.output and "not-implemented: 1" in status.output

    # One Git discovery for both siblings even under the alternate spelling (gh#2024).
    calls = []
    discover = merged.pushed_ref

    def counted(root: Path, placement: str) -> tuple[Path, str] | None:
        calls.append(root)
        return discover(root, placement)

    monkeypatch.setattr(merged, "pushed_ref", counted)
    found = merged.pushed_refs([alias / r for r in roots], "quiet")
    assert len(calls) == 1 and set(found.values()) == {(top, "refs/remotes/origin/fr")}


def test_attached_old_tree_can_be_read_before_conversion(
    alias_home: Path, quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    _linked(quiet, alias_home, monkeypatch)
    status = CliRunner().invoke(app, ["acceptance", "status", "--brief"], catch_exceptions=False)
    assert status.exit_code == 0 and "not-implemented: 1" in status.output, status.output


def test_wrong_checkout_is_reported_by_validation_and_only_fails_its_own_read(
    clean_quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    product = clean_quiet
    product.feature("a")
    product.merge("a")
    product.feature("b")
    a, b = product.feature_root("a"), product.feature_root("b")
    tip = git(product.wt, "rev-parse", "HEAD").strip()
    discover = merged.pushed_ref

    def wrong(root: Path, placement: str) -> tuple[Path, str] | None:
        if root == a:
            return product.root, "refs/remotes/origin/fr"
        return discover(root, placement)

    monkeypatch.setattr(merged, "pushed_ref", wrong)
    checked = CliRunner().invoke(app, ["validate", "artifacts"], catch_exceptions=False)
    assert checked.exit_code != 0 and "placement checkout" in checked.output, checked.output
    bad, good = (a, tip, ""), (b, tip, "")
    reads = merged.files_at_each([bad, good], "quiet")
    assert isinstance(reads[bad], ViewUnreachable)
    assert isinstance(files := reads[good], dict) and "feature.yaml" in files


def test_an_alias_of_a_snapshot_reads_its_source_tree(
    alias_home: Path, clean_quiet: CleanProduct
) -> None:
    product = clean_quiet
    product.feature("a")
    tip = git(product.wt, "rev-parse", "HEAD").strip()
    feature = product.feature_root("a").relative_to(product.wt)
    snapshot = unconverted._copy(product.wt, tip, feature.parent.as_posix(), tip)
    alias = snapshot.with_name(snapshot.name.swapcase())
    assert alias.samefile(snapshot)
    files = merged.files_at(alias / feature.name, "quiet", tip, "")
    assert files["feature.yaml"] == (product.feature_root("a") / "feature.yaml").read_text()


def test_distinct_case_siblings_are_not_aliases(tmp_path: Path) -> None:
    top, other = tmp_path / "Tree", tmp_path / "tree"
    top.mkdir()
    if other.exists():
        pytest.skip("needs a case-sensitive volume")
    other.mkdir()
    with pytest.raises(ViewUnreachable, match="placement checkout"):
        merged._rel(other, top)


def test_an_unrelated_checkout_or_escaping_link_is_not_a_relative_path(tmp_path: Path) -> None:
    top, other = tmp_path / "tree", tmp_path / "another"
    top.mkdir()
    outside = other / "MixedCase"
    outside.mkdir(parents=True)
    (top / "escape").symlink_to(other, target_is_directory=True)
    (top / "loop").symlink_to("loop", target_is_directory=True)
    for path in (outside, top / "escape" / outside.name, top / "loop" / "missing"):
        with pytest.raises(ViewUnreachable, match="placement checkout") as caught:
            merged._rel(path, top)
        assert str(path) in str(caught.value) and str(top) in str(caught.value)
    assert merged._rel(other, other) == "."
    assert merged._rel(outside / "missing", other) == "MixedCase/missing"
