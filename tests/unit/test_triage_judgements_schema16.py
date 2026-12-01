"""Judgements schema 16: the `queue_trusted` event (spec 2026-11-30-queue-followups-2 R10)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.triage.batch import save_queues
from fr.triage.model import (
    JUDGEMENTS_READS,
    JUDGEMENTS_SCHEMA,
    Judgements,
    QueueTrustedEvent,
    load_judgements,
)
from pydantic import ValidationError

PARENT = "a" * 40
COMBO = "c" * 40


def _trusted() -> dict[str, Any]:
    return {
        "kind": "queue_trusted",
        "at": "2026-11-30T11:00:00Z",
        "slot": 1,
        "sha": COMBO,
        "tree": "e" * 40,
        "source": "d" * 40,
        "head": "b" * 40,
        "base": PARENT,
        "since": "2026-11-30T10:00:00Z",
        "checks": ["ci-ok"],
    }


def _doc(schema: int, *events: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": schema,
        "tiers": [{"n": 1, "title": "Now"}],
        "queues": [
            {
                "repo": "example-org/demo",
                "wave": 1,
                "scope": "s",
                "base": PARENT,
                "events": [{"kind": "queue_open", "at": "2026-11-30T10:00:00Z"}, *events],
            }
        ],
    }


def test_judgements_schema_reads_1_to_16() -> None:
    assert JUDGEMENTS_SCHEMA == 16
    assert JUDGEMENTS_READS == tuple(range(1, 17))


def test_a_queue_trusted_event_round_trips_at_schema_16(tmp_path: Path) -> None:
    judgements = Judgements.model_validate(_doc(16, _trusted()))
    event = judgements.queues[0].events[-1]
    assert isinstance(event, QueueTrustedEvent)
    assert event.sha == COMBO and event.checks == ["ci-ok"]

    # an engine write of a schema-15 file stamps 16 and keeps the event
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump(_doc(15)), encoding="utf-8")
    read = load_judgements(path).queues
    record = read[0].model_copy(update={"events": [*read[0].events, event]})
    save_queues(path, [record], read=read)
    assert yaml.safe_load(path.read_text())["schema"] == 16
    assert load_judgements(path).queues[0].events[-1] == event


def test_a_queue_trusted_event_in_a_file_stamped_15_is_refused() -> None:
    with pytest.raises(ValidationError, match="schema 16"):
        Judgements.model_validate(_doc(15, _trusted()))


def test_a_schema_15_file_still_loads() -> None:
    assert Judgements.model_validate(_doc(15)).schema_ == 15


@pytest.mark.parametrize(
    "missing", ["slot", "sha", "tree", "source", "head", "base", "since", "checks"]
)
def test_a_queue_trusted_event_needs_every_field(missing: str) -> None:
    event = {k: v for k, v in _trusted().items() if k != missing}
    with pytest.raises(ValidationError):
        Judgements.model_validate(_doc(16, event))
