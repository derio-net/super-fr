"""The quiet fold asks git once for every merged feature, never once each (gh#2024).

With ~600 merged features one `fr acceptance status` started 11,235 git processes and took
minutes. The number of processes may depend on how deep the trees are, never on how many
features merged, how many of them have a ledger, or how many gated rows those change.
"""

from __future__ import annotations

import subprocess
from typing import Any

import pytest
import yaml
from fr.acceptance.fold import Effective, effective
from fr.acceptance.model import AcceptanceError
from fr.placement import merged, refhistory
from fr.placement.merged import MergedPr

from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.clean_product import clean_stealthy as stealthy
from tests.unit.placement_product import FakeForge, _home, _ledger_write, _row, _set
from tests.unit.settings_repo import git
from tests.unit.test_ledger_gate_claims import WALK

__all__ = ["_home", "quiet", "stealthy"]


def _merged_gated(
    product: CleanProduct, name: str, *, by_shape: bool = False, walked: bool = True
) -> tuple[str, list[MergedPr]]:
    """Feature *name*, merged with its head OFF the first-parent line: a gated row, the spec
    that gates it, its run, and (*walked*) a walk recorded after the merge. *by_shape*: the
    spec names no strategy and no gate, so the workflow its run took is asked."""
    row = {**_row(f"{name}-spins"), "verify": "live"}
    if by_shape:
        del row["verify"]
    product.feature(name, rows=[row])
    lines = f"strategy: none\n- {name}-spins: live — it spins\ngate: {name}-spins=ops-post\n"
    emitted = {"brainstorm": {"emitted": {"spec": "spec.md"}}}
    product.write(name, {
        "spec.md": f"# {name}\n\n## Verification\n\n{'It spins.' if by_shape else lines}\n",
        f"runs/{name}/run.yaml": yaml.safe_dump({"workflow": "fr-goal@1", "steps": emitted}),
    })  # fmt: skip
    head = git(product.root, "rev-parse", f"feat/{name}").strip()
    sha = product.merge(name)
    if walked:
        _ledger_write(product, name, [_set(f"{name}-spins", 0, "walked", walk=WALK)])
    return f"feat/{name}", [MergedPr(7, head, sha, labels=("gate:ops-post-passed",))]


def _counted(
    monkeypatch: pytest.MonkeyPatch, product: CleanProduct, forge: Any
) -> tuple[int, Effective]:
    """(git processes of one fold with nothing remembered, the fold)."""
    refhistory.clear()
    merged._VIEWS.clear()
    real, calls = subprocess.run, []

    def run(argv: Any, *a: Any, **k: Any) -> Any:
        if isinstance(argv, list) and argv[:1] == ["git"]:
            calls.append(argv)
        return real(argv, *a, **k)

    with monkeypatch.context() as m:
        m.setattr(subprocess, "run", run)
        folded = effective(product.root, forge=forge)
    return len(calls), folded


@pytest.mark.parametrize("placement", ["quiet", "stealthy"])
def test_the_git_processes_do_not_grow_with_the_merged_features(
    placement: str, request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    product: CleanProduct = request.getfixturevalue(placement)

    def add(gated: str, by_shape: str, bare: str, claimed: str) -> None:
        """One feature for each letter: merged with a gated row and a ledger, in each of
        `_merged_gated`'s forms; merged with neither; claimed but never merged."""
        for name in bare:
            product.feature(name)
            product.merge(name)
        for name in claimed:
            product.feature(name)
        prs.update(_merged_gated(product, n) for n in gated)
        prs.update(_merged_gated(product, n, by_shape=True) for n in by_shape)

    prs: dict[str, list[MergedPr]] = {}
    add("a", "c", "d", "e")
    few, folded = _counted(monkeypatch, product, FakeForge(prs))
    assert [r.status for r in folded.matrix.rows] == ["walked"] * 2
    add("fghijk", "lmn", "opq", "rst")
    many, folded = _counted(monkeypatch, product, FakeForge(prs))
    assert [r.status for r in folded.matrix.rows] == ["walked"] * 11
    assert many == few


def _failing(monkeypatch: pytest.MonkeyPatch, *verbs: str) -> None:
    """Every git call with one of *verbs* among its arguments fails from here on."""
    real = subprocess.run

    def run(argv: Any, *a: Any, **k: Any) -> Any:
        if isinstance(argv, list) and argv[:1] == ["git"] and set(verbs) & set(argv):
            kept = {key: v for key, v in k.items() if key != "input"}
            return real(["git", "cat-file", "-e", "0" * 40], *a, **kept)
        return real(argv, *a, **k)

    monkeypatch.setattr(subprocess, "run", run)
    refhistory.clear()
    merged._VIEWS.clear()


@pytest.mark.parametrize("verb", ["diff-tree", "--batch", "--timestamp"])
def test_a_read_for_every_feature_that_fails_refuses_the_fold(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch, verb: str
) -> None:
    """One call answers for every feature now, so its failure must not read as "none of them
    has a row"."""
    _merged_gated(quiet, "a")
    _failing(monkeypatch, verb)
    with pytest.raises(AcceptanceError, match="cannot be read"):
        effective(quiet.root, forge=FakeForge())


def test_an_unreadable_product_history_says_so(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    _merged_gated(quiet, "a")
    _failing(monkeypatch, "--parents")
    view = quiet.view()
    assert not view.features and view.unmerged == (quiet.feature_id("a"),)
    assert any("cannot read the history of" in n for n in view.notices)
    monkeypatch.undo()


def test_a_write_between_two_folds_is_read_by_the_second(quiet: CleanProduct) -> None:
    """What the first fold remembers is keyed on what it read: nothing is cleared here."""
    prs = dict([_merged_gated(quiet, "a")])
    assert [r.status for r in effective(quiet.root, forge=FakeForge(prs)).matrix.rows] == ["walked"]
    _ledger_write(quiet, "a", [_set("a-spins", 1, "failing")])
    assert [r.status for r in effective(quiet.root, forge=FakeForge(prs)).matrix.rows] == [
        "failing"
    ]
    prs |= dict([_merged_gated(quiet, "b")])
    folded = effective(quiet.root, forge=FakeForge(prs))
    assert {r.id: r.status for r in folded.matrix.rows} == {
        "a-spins": "failing",
        "b-spins": "walked",
    }


def test_a_base_the_default_ref_does_not_hold_costs_no_process_each(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A claim with no default ref writes HEAD as the base, so it need not be on main."""

    def add(names: str) -> None:
        for name in names:
            quiet.feature(name, rows=[_row(name)])
            git(quiet.ops, "checkout", "-q", "-b", f"side-{name}", f"feat/{name}~1")
            git(quiet.ops, "commit", "-q", "--allow-empty", "-m", f"side {name}")
            base = git(quiet.ops, "rev-parse", "HEAD").strip()
            git(quiet.ops, "checkout", "-q", quiet.home)
            claim = quiet.feature_root(name) / "feature.yaml"
            told = yaml.safe_load(claim.read_text())
            claim.write_text(yaml.safe_dump({**told, "base": base}))
            quiet.fr_commit(name)
            quiet.merge(name)

    add("ab")
    few, _ = _counted(monkeypatch, quiet, FakeForge())
    add("cdefg")
    many, folded = _counted(monkeypatch, quiet, FakeForge())
    assert [r.id for r in folded.matrix.rows] == list("abcdefg")
    assert many == few


def test_the_rows_this_branchs_own_merged_root_amends_cost_no_process_each(
    quiet: CleanProduct, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Such an amendment is judged as a ledger's is, though it is not merged yet."""
    prs = dict(_merged_gated(quiet, name, walked=False) for name in "abcdef")
    git(quiet.ops, "merge", "-q", "--ff-only", "main")
    base = git(quiet.ops, "rev-parse", "HEAD").strip()
    git(quiet.ops, "commit", "-q", "--allow-empty", "-m", "view")
    quiet._book("view", base, git(quiet.ops, "rev-parse", "HEAD").strip())
    quiet.write_fragment("view", [_row("v")])
    quiet.fr_commit("view")
    quiet.merge("view")

    def amended(names: str) -> tuple[int, Effective]:
        quiet.write_fragment("view", [_row("v")], [_set(f"{n}-spins", 0, "manual") for n in names])
        return _counted(monkeypatch, quiet, FakeForge(prs))

    amended("a")  # what a process asks once: the forge's identity, the gate's settings
    few, _ = amended("ab")
    many, folded = amended("abcdef")
    assert len([n for n in folded.notices if "stays as it was: the ops-post gate" in n]) == 6
    assert many == few


def test_a_commit_entry_where_changes_are_recorded_holds_none(quiet: CleanProduct) -> None:
    """Git answers `<id> submodule` for an entry whose commit the clone does not hold."""
    _merged_gated(quiet, "a")
    quiet.feature("b")
    quiet.merge("b")
    link = quiet.feature_root("b").relative_to(quiet.wt) / "after-merge"
    git(quiet.wt, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},{link.as_posix()}")
    git(quiet.wt, "commit", "-qm", "link")
    git(quiet.wt, "push", "-q", "origin", "HEAD:fr")
    assert [r.id for r in effective(quiet.root, forge=FakeForge()).matrix.rows] == ["a-spins"]
