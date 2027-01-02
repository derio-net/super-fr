"""Judgements schema 22: a queue record holds `queue_timeout`, a confirmed CI timeout's retry or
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


def test_judgements_schema_22_is_read_with_every_older_one() -> None:
    assert JUDGEMENTS_SCHEMA >= 22
    assert JUDGEMENTS_READS == tuple(range(1, JUDGEMENTS_SCHEMA + 1))
    for schema in range(1, 23):
        assert Judgements.model_validate({"schema": schema}).schema_ == schema


HOW: list[dict[str, Any]] = [
    {},  # a retry
    {"asked": True},  # its first ask, which started it
    {"asked": True, "refused": "HTTP 403: Resource not accessible by integration"},
    {"held": True, "cause": "spent"},
    {"held": True, "cause": "unstarted", "refused": "HTTP 403"},
]


@pytest.mark.parametrize("how", HOW)
def test_a_timeout_needs_schema_22(how: dict[str, Any]) -> None:
    Judgements.model_validate(_doc(22, _timeout(**how)))
    for older in (21, 20):
        with pytest.raises(ValidationError, match="`queue_timeout` events need schema 22"):
            Judgements.model_validate(_doc(older, _timeout(**how)))


@pytest.mark.parametrize(
    "how",
    [
        {"held": True},  # a hold says why
        {"cause": "spent"},  # a retry has no cause
        {"held": True, "asked": True, "cause": "spent"},  # an ask is no hold
        {"refused": "x"},  # a retry was refused nothing
        {"held": True, "cause": "spent", "refused": "x"},  # spent retries were refused nothing
    ],
)
def test_a_timeout_says_what_it_is_and_why(how: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        QueueTimeoutEvent.model_validate(_timeout(**how))


def test_a_schema_21_queue_record_without_a_timeout_still_reads() -> None:
    built = {"kind": "train_open", "at": AT, "base": "m" * 40, "members": [{"batch": "b"}]}
    loaded = Judgements.model_validate(_doc(21, built))
    assert loaded.schema_ == 21 and loaded.queues[0].events[0].kind == "train_open"


def test_a_release_timeout_names_its_version_and_base_and_no_entry() -> None:
    event = QueueTimeoutEvent.model_validate(
        _timeout(entry=None, head=None, version="1.2.0", base="m" * 40, held=True, cause="spent")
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
    path.write_text(yaml.safe_dump(_doc(21)), encoding="utf-8")
    judgements = load_judgements(path)
    assert judgements.schema_ == 21
    record = judgements.queues[0]
    event = QueueTimeoutEvent.model_validate(_timeout())
    save_queues(path, [record.model_copy(update={"events": [event]})], read=judgements.queues)
    again = load_judgements(path)
    assert yaml.safe_load(path.read_text("utf-8"))["schema"] == JUDGEMENTS_SCHEMA
    assert again.queues[0].events == [event]
    assert isinstance(again.queues[0], QueueRecord)
