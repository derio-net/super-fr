"""A command reads the features of the placement branch a number of times that does not depend on
how many there are (spec 2026-12-12-fr-branch-layout R20): with 400 features, one `fr status`
read all of them 1,609 times.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from fr.artifacts import clean_index, clean_layout
from fr.artifacts.paths import read_space
from fr.cli import app
from fr.placement import own
from typer.testing import CliRunner

from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.clean_product import clean_stealthy as stealthy
from tests.unit.placement_product import _home

__all__ = ["_home", "quiet", "stealthy"]


@pytest.fixture(params=["quiet", "stealthy"])
def product(request: pytest.FixtureRequest) -> CleanProduct:
    made: CleanProduct = request.getfixturevalue(request.param)
    return made


@pytest.fixture
def passes(monkeypatch: pytest.MonkeyPatch) -> Callable[[Callable[[], object]], int]:
    """How often a call reads every feature, in a process that remembers nothing, over a branch
    that did not change in the last two seconds."""
    real = clean_index.read_disk
    seen: list[Path] = []

    def read(root: Path) -> clean_index.Index:
        seen.append(root)
        return real(root)

    monkeypatch.setattr(clean_index, "read_disk", read)
    monkeypatch.setattr(clean_layout, "read_disk", read, raising=False)
    monkeypatch.setattr(clean_index, "_SETTLED_NS", 0)

    def count(call: Callable[[], object]) -> int:
        own._OWN.clear()
        clean_index.clear()
        seen.clear()
        call()
        return len(seen)

    return count


def _more(product: CleanProduct, names: range) -> None:
    """Features with a spec and a plan of it, one in three merged."""
    for n in names:
        name = f"f{n}"
        product.feature(name)
        product.write(name, {"spec.md": f"---\nfr_schema: 3\n---\n# {name}\n"})
        product.complete_plan(name)
        if n % 3 == 0:
            product.merge(name)


@pytest.mark.parametrize("command", [["status"], ["validate", "artifacts"]])
def test_a_command_reads_the_features_as_often_however_many_there_are(
    product: CleanProduct,
    passes: Callable[[Callable[[], object]], int],
    command: list[str],
) -> None:
    def run() -> None:
        result = CliRunner().invoke(app, command)
        assert "f1" in result.output or command != ["status"], result.output

    _more(product, range(3))
    few = passes(run)
    _more(product, range(3, 9))
    many = passes(run)
    assert few and many <= few


def test_the_space_of_a_checkout_is_found_without_reading_the_others(
    product: CleanProduct, passes: Callable[[Callable[[], object]], int]
) -> None:
    """Also outside a command that only reads, where each question reads again: what it found
    is kept while nothing on the branch changed, that there is no feature too."""

    def ask() -> None:
        for _ in range(20):
            read_space(product.root)

    product.feature("f1")
    assert passes(ask) <= 1


def test_a_feature_that_another_checkout_made_is_seen(
    product: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """That there is none is not kept once the branch got another: here the very one asked for."""
    from tests.unit.settings_repo import git

    monkeypatch.setattr(clean_index, "_SETTLED_NS", 0)
    product.feature("f1")
    git(product.root, "checkout", "-q", "-b", "feat/later")
    before = read_space(product.root).feature
    assert before is not None and before.endswith("-later")

    at = product.feature_root("later")
    at = at.with_name("elsewhere")
    at.mkdir(parents=True)
    (at / "feature.yaml").write_text("fr_schema: 1\nbranch: feat/later\n")

    after = read_space(product.root).feature
    assert after is not None and after.endswith("-elsewhere")


def test_what_this_process_wrote_is_seen_before_it_is_committed(
    product: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`fr run adopt` takes a spec nobody had started, and asks for its own feature next."""
    from tests.unit.settings_repo import git

    monkeypatch.setattr(clean_index, "_SETTLED_NS", 0)
    product.feature("f1")
    idea = product.feature_root("f1").with_name("idea")
    idea.mkdir()
    (idea / "feature.yaml").write_text("fr_schema: 1\n")
    git(product.root, "checkout", "-q", "-b", "feat/later")
    before = read_space(product.root).feature
    assert before is not None and before.endswith("-later")

    product.layout().bookkeeping(f"{before[:7]}-idea").claim("feat/later", None)

    after = read_space(product.root).feature
    assert after is not None and after.endswith("-idea")


def test_a_claim_on_a_feature_that_was_there_is_seen(
    product: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A spec nobody had started is taken by this branch in another process: no directory is
    new, and the commit of it is."""
    from tests.unit.settings_repo import git

    monkeypatch.setattr(clean_index, "_SETTLED_NS", 0)
    product.feature("f1")
    root = product.feature_root("f1").parent
    (root / "idea").mkdir()
    owner = root / "idea/feature.yaml"
    owner.write_text("fr_schema: 1\n")
    git(root, "add", "-A", ".")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "idea")
    git(product.root, "checkout", "-q", "-b", "feat/later")
    before = read_space(product.root).feature
    assert before is not None and before.endswith("-later")

    owner.write_text("fr_schema: 1\nbranch: feat/later\n")
    git(root, "add", "-A", ".")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "claim")

    after = read_space(product.root).feature
    assert after is not None and after.endswith("-idea")
