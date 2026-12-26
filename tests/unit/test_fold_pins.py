"""A layout's pins (spec 2026-12-batch-landing-evidence R1; review p1-r17, p1-r18): a pinned
feature is read at its pin, whatever the commit dates say. For an adopted feature the pin stands
for the adoption and the first freeze stays; for one whose merge cannot be told only the pinned
text counts. Over the clean-branch sandbox of `test_clean_gate_facts`."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import yaml
from fr.acceptance.fold import Effective, clear_fold_cache, fold_of_space
from fr.placement.merged import MergedPr

from tests.unit.placement_product import FakeForge
from tests.unit.settings_repo import git
from tests.unit.test_clean_gate_facts import (
    DAY,
    ROW,
    T0,
    A,
    Branch,
    _adoption,
    at,
    branch,
    feature,
    fragment,
)

__all__ = ["branch"]


def _fold(b: Branch, pins: dict[str, str] | None = None) -> Effective:
    clear_fold_cache()
    forge = FakeForge({
        name: [MergedPr(7, head, merge, labels=b.labels.get(name, ()))]
        for name, (_, head, merge) in b.facts.items()
    })  # fmt: skip
    layout = b.layout()
    if pins is not None:
        layout = replace(layout, pins=pins)
    return fold_of_space(b.repo, layout, forge=forge)


def _pin(b: Branch) -> str:
    """The pushed `fr` commit now, as the clean layout holds it."""
    from fr.placement.unconverted import clean_commit

    sha = git(b.repo, "rev-parse", "refs/remotes/origin/fr").strip()
    return clean_commit(b.repo, sha, base="", product=b.repo, default_branch="main")


def _shape(folded: Effective) -> Any:
    rows = {r.id: (r.acceptance, r.status) for r in folded.matrix.rows}
    return rows, sorted(folded.contested), dict(folded.revisions)


def _with_late_row(b: Branch, text: str, when: int) -> None:
    later = yaml.safe_load(text)
    later["rows"].append({**later["rows"][0], "id": "late"})
    b.write(when, {at(A, "acceptance.yaml"): yaml.safe_dump(later)})


def test_an_adopted_features_pin_stands_for_its_adoption_and_keeps_the_first_freeze(
    branch: Branch,
) -> None:
    _, text = _adoption(branch)
    pin = _pin(branch)
    unpinned = _fold(branch)
    assert _shape(_fold(branch, {A: pin})) == _shape(unpinned)
    assert unpinned.matrix.rows[0].acceptance == "last" and ROW not in unpinned.contested

    _with_late_row(branch, text, T0 + 7 * DAY)  # after the pin, before the merge's date

    assert "late" in {r.id for r in _fold(branch).matrix.rows}
    assert _shape(_fold(branch, {A: pin})) == _shape(unpinned)


def test_a_feature_whose_merge_cannot_be_told_counts_its_pinned_text_alone(
    branch: Branch,
) -> None:
    """Its rows stand at a merge nobody knows (`acceptance_merged` names no commit): its
    versions would say what it held, but the pin says it."""
    f = branch.facts
    unknown = {"features": ["feat__a"], "acceptance_merged": "e" * 40}
    branch.write(T0, {
        at(A, "feature.yaml"): feature(f["feat/a"], "feat/a", formerly=unknown),
        at(A, "acceptance.yaml"): fragment(),
    })  # fmt: skip
    pin = _pin(branch)
    before = _fold(branch, {A: pin})
    assert any("cannot be told" in n for n in before.notices), before.notices

    _with_late_row(branch, fragment(), T0 + 11 * DAY)

    later = _fold(branch)
    assert "late" in {r.id for r in later.matrix.rows} | set(later.contested)
    assert _shape(_fold(branch, {A: pin})) == _shape(before)
