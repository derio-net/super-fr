"""Smoke for the wave merge queue (spec 2026-11-19-wave-merge-queue)."""

from __future__ import annotations

from fr.triage import model


def test_the_judgements_schema_is_an_int() -> None:
    assert isinstance(model.JUDGEMENTS_SCHEMA, int)


def test_the_judgements_schema_is_pinned_to_the_queues_version() -> None:
    """l-tests-r4: spec R24 wrote schema 13, wave-queue-gaps R16 wrote 14, batch-driver-truth
    R8 writes 15, queue-followups-2 R10 16, gates-and-queue R29 17; a bump is a decision,
    made here on purpose."""
    assert model.JUDGEMENTS_SCHEMA == 17
