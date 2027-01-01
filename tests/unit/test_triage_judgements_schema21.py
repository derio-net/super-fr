"""Judgements schema 21: a batch's `waivers` (spec 2026-12-batch-prerequisite-ancestry R9)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.triage.batch import save_batches
from fr.triage.model import JUDGEMENTS_READS, JUDGEMENTS_SCHEMA, Judgements, load_judgements
from pydantic import ValidationError

WAIVER = {
    "prerequisite": "a",
    "stage": "obsolete",
    "reason": "superseded",
    "at": "2026-12-30T10:00:00Z",
}


def _doc(schema: int, **batch: Any) -> dict[str, Any]:
    return {
        "schema": schema,
        "tiers": [{"n": 1, "title": "Now"}],
        "issues": {"demo#1": {"tier": 1}, "demo#2": {"tier": 1}},
        "batches": [
            {"id": "a", "title": "a", "ids": ["demo#1"]},
            {"id": "b", "title": "b", "ids": ["demo#2"], "after": ["a"], **batch},
        ],
    }


def test_judgements_schema_21_and_every_older_one_are_read() -> None:
    assert JUDGEMENTS_SCHEMA >= 21
    assert JUDGEMENTS_READS[:21] == tuple(range(1, 22))
    for schema in range(1, 22):
        assert Judgements.model_validate({"schema": schema}).schema_ == schema


def test_waivers_need_schema_21() -> None:
    loaded = Judgements.model_validate(_doc(21, waivers=[WAIVER]))
    assert loaded.batches[1].waivers[0].stage == "obsolete"
    with pytest.raises(ValidationError, match="schema 21"):
        Judgements.model_validate(_doc(20, waivers=[WAIVER]))
    assert Judgements.model_validate(_doc(20)).batches[1].waivers == []


@pytest.mark.parametrize(
    "bad",
    [
        {**WAIVER, "reason": "  "},
        {**WAIVER, "stage": "proposed"},
        {**WAIVER, "stage": "pr-open"},
        {k: v for k, v in WAIVER.items() if k != "reason"},
    ],
)
def test_a_waiver_without_reason_or_at_an_unfinished_stage_is_refused(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Judgements.model_validate(_doc(21, waivers=[bad]))


def test_one_waiver_per_prerequisite() -> None:
    with pytest.raises(ValidationError, match="more than once"):
        Judgements.model_validate(_doc(21, waivers=[WAIVER, {**WAIVER, "reason": "again"}]))


def test_a_write_stamps_the_current_schema_and_keeps_the_waivers(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump(_doc(20)), encoding="utf-8")
    read = load_judgements(path)
    waived = read.batches[1].model_copy(
        update={"waivers": Judgements.model_validate(_doc(21, waivers=[WAIVER])).batches[1].waivers}
    )
    save_batches(path, [read.batches[0], waived], read=read.batches)
    text = path.read_text("utf-8")
    assert yaml.safe_load(text)["schema"] == JUDGEMENTS_SCHEMA
    assert load_judgements(path).batches[1].waivers == waived.waivers
