"""Review p4-r10: the pages that describe the `after-merge/` directory's gate condition name the
passed label of every held instance, as `fr.acceptance.ledger_fold._missing` requires, never the
unscoped `gate:<gate>-passed` alone."""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
PAGES = (
    ".claude/rules/acceptance-matrix.md",
    ".opencode/instructions/acceptance-matrix.md",
    "docs/explainers/fr-acceptance.md",
    "docs/reference/acceptance-matrix.md",
)


@pytest.mark.parametrize("page", PAGES)
def test_each_page_names_the_instance_labels_of_the_ledger_gate(page: str) -> None:
    text = " ".join((REPO / page).read_text().split())
    assert "gate:<gate>@<env>-passed" in text, page
    assert "after-merge/" in text, page
