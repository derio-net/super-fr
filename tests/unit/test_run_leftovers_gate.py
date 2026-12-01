"""The leftovers gate (spec 2026-12-01-run-leftovers-phase, R1–R5)."""

from __future__ import annotations

from fr.journal.model import effective_finding_states


def test_an_empty_journal_folds_to_nothing() -> None:
    assert effective_finding_states([]) == {}
