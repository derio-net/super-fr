"""Judgements schema 21: a queue record holds `queue_timeout`, a confirmed CI timeout's retry or
hold (spec 2026-12-batch-ci-reliability R11, R12, R13, R19)."""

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
    QueueRecord,
    QueueTimeoutEvent,
    load_judgements,
)
from pydantic import ValidationError

AT = "2026-12-31T10:00:00Z"
RUNS = [{"run": 52734142137, "attempt": 1, "jobs": ["test (3)"]}]


def _timeout(**over: Any) -> dict[str, Any]:
    return {"kind": "queue_timeout", "at": AT, "sha": "c" * 40, "entry": {"batch": "b"},
            "head": "a" * 40, "runs": RUNS, **over}  # fmt: skip


def _doc(schema: int, *events: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": schema,
        "queues": [
            {"repo": "example-org/demo", "scope": "s", "base": "m" * 40, "events": list(events)}
        ],
    }


def test_judgements_schema_is_21_and_reads_every_older_one() -> None:
    assert JUDGEMENTS_SCHEMA == 21
    assert JUDGEMENTS_READS == tuple(range(1, 22))
    for schema in range(1, 21):
        assert Judgements.model_validate({"schema": schema}).schema_ == schema


@pytest.mark.parametrize("held", [False, True])
def test_a_timeout_needs_schema_21(held: bool) -> None:
    Judgements.model_validate(_doc(21, _timeout(held=held)))
    with pytest.raises(ValidationError, match="`queue_timeout` events need schema 21"):
        Judgements.model_validate(_doc(20, _timeout(held=held)))


def test_a_release_timeout_names_its_version_and_base_and_no_entry() -> None:
    event = QueueTimeoutEvent.model_validate(
        _timeout(entry=None, head=None, version="1.2.0", base="m" * 40, held=True)
    )
    assert (event.entry, event.version, event.base, event.held) == (None, "1.2.0", "m" * 40, True)
    for wrong in (
        _timeout(version="1.2.0", base="m" * 40),  # an entry and a release
        _timeout(entry=None, head=None),  # neither
        _timeout(head=None),  # an entry with no head
        _timeout(entry=None, head=None, version="1.2.0"),  # a release with no base
        _timeout(runs=[]),  # no run
        _timeout(runs=[{"run": 1, "attempt": 0, "jobs": ["t"]}]),  # no attempt
    ):
        with pytest.raises(ValidationError):
            QueueTimeoutEvent.model_validate(wrong)


def test_an_older_file_is_still_read_and_a_write_restamps_it(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump(_doc(20)), encoding="utf-8")
    judgements = load_judgements(path)
    assert judgements.schema_ == 20
    record = judgements.queues[0]
    event = QueueTimeoutEvent.model_validate(_timeout())
    save_queues(path, [record.model_copy(update={"events": [event]})], read=judgements.queues)
    again = load_judgements(path)
    assert yaml.safe_load(path.read_text("utf-8"))["schema"] == 21
    assert again.queues[0].events == [event]
    assert isinstance(again.queues[0], QueueRecord)
