"""The finished-waves table's figures (spec 2026-11-30-history-page-ux R2, R5a)."""

from __future__ import annotations

from fr.triage.history_waves import wave_rows

from tests.unit.triage_board_fixtures import facts, judgements


def test_the_module_imports_and_a_judgement_with_no_batches_has_no_rows() -> None:
    assert wave_rows(facts([]), judgements({}, []), reports=(), finished=frozenset()) == []
