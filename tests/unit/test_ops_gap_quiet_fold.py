"""`fr ops gate` stage 1's ops-gap check under quiet folds every feature's rows.

Under quiet each feature's acceptance rows live in its own root on the artifact branch.
The check materialises only the run's own feature root at the artifact pin, so it must fold
that tree's fragments over every merged feature's: folded alone, a pending amendment of a
row another feature defines names an unknown row, and the fail-closed quiet branch refused
the whole stage (fr 9.2.9, run 2026-12-12-feat-fr-branch-layout).
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from fr.ops import gate as gate_mod
from fr.ops.gate import StageFailed

from tests.unit.settings_repo import git
from tests.unit.test_ops_gate import HEAD, SPEC, _gate
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture
from tests.unit.test_placement_merged import ROW, Product, _amend, _row
from tests.unit.test_placement_merged import _home as _home  # noqa: F401 — HOME, clock
from tests.unit.test_placement_merged import quiet as quiet  # noqa: F401 — the fixture


def _b_amends(product: Product, row_id: str) -> str:
    """Feature b, unmerged: its spec, and a pending amendment of *row_id*. The pin."""
    product.feature("b", amendments=[_amend(row_id, 0, "walk-owed")])
    spec = product.feature_root("b") / SPEC
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(
        "# S\n\n## Verification\n\nstrategy: none\ngate: developer\n\n## Test Plan\n\n"
        "- [devops] walk the stage\n"
    )
    product.fr_commit("b", "chore(fr): b's spec")
    return git(product.wt, "rev-parse", "HEAD").strip()


def _quiet_gate(ops_root: Path, product: Product, pin: str) -> gate_mod.Gate:
    gate, *_ = _gate(ops_root)
    gate.target = dataclasses.replace(
        gate.target,
        placement="quiet",
        owner_branch="feat/b",
        feature_root=product.feature_root("b"),
        primary=product.root,
    )
    gate.state.set_artifact_pin(pin)
    return gate


def test_the_ops_gap_check_knows_a_row_another_merged_feature_defines(
    ops_root: Path, quiet: Product
) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    gate = _quiet_gate(ops_root, quiet, _b_amends(quiet, ROW))

    gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)  # no gap, and no refusal


def test_an_amendment_of_a_row_no_feature_defines_still_refuses(
    ops_root: Path, quiet: Product
) -> None:
    quiet.feature("a", rows=[_row(ROW)])
    quiet.merge("a")
    gate = _quiet_gate(ops_root, quiet, _b_amends(quiet, "no-such-row"))

    with pytest.raises(StageFailed) as caught:
        gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)
    assert caught.value.code == 2
    assert "could not read the artifact branch" in str(caught.value)
    assert "unknown row no-such-row" in str(caught.value)
