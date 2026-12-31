"""Judgements schema 20: an approval holds the digest of the PR's change fragment and says what
voided it (spec 2026-12-batch-release-fragment-pin R6, R7)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.triage.batch import save_baselines
from fr.triage.model import (
    JUDGEMENTS_READS,
    JUDGEMENTS_SCHEMA,
    ApprovalEvent,
    Judgements,
    QueueApprovalEvent,
    load_judgements,
)
from pydantic import ValidationError

AT = "2026-12-20T10:00:00Z"
DIGEST = "d" * 64


def _approval(**over: Any) -> dict[str, Any]:
    return {"kind": "approval", "at": AT, "pr": 7, "head": "a" * 40, "patch_id": "p", **over}


def _batch_doc(schema: int, event: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": schema,
        "tiers": [{"n": 1, "title": "Now"}],
        "issues": {"demo#1": {"tier": 1}},
        "batches": [{"id": "b", "title": "b", "ids": ["demo#1"], "events": [event]}],
    }


def _queue_doc(schema: int, event: dict[str, Any]) -> dict[str, Any]:
    queue_event = {k: v for k, v in event.items() if k != "pr"}
    queue_event["entry"] = {"pr": 7, "kind": "operator"}
    return {
        "schema": schema,
        "queues": [
            {"repo": "example-org/demo", "scope": "s", "base": "c" * 40, "events": [queue_event]}
        ],
    }


def test_judgements_schema_20_and_every_older_one_are_read() -> None:
    assert JUDGEMENTS_SCHEMA >= 20
    assert tuple(range(1, 21)) == JUDGEMENTS_READS[:20]
    for schema in range(1, 21):
        assert Judgements.model_validate({"schema": schema}).schema_ == schema


@pytest.mark.parametrize("doc", [_batch_doc, _queue_doc])
@pytest.mark.parametrize(
    "over", [{"fragment": DIGEST}, {"fragment": "none"}, {"voided_by": "fragment"}]
)
def test_a_fragment_and_its_void_need_schema_20(doc: Any, over: dict[str, Any]) -> None:
    event = _approval(**over, **({"voided_at": "b" * 40} if "voided_by" in over else {}))
    Judgements.model_validate(doc(20, event))
    with pytest.raises(ValidationError, match="schema 20"):
        Judgements.model_validate(doc(19, event))


def test_the_events_carry_the_digest_and_the_cause() -> None:
    event = ApprovalEvent.model_validate(_approval(fragment=DIGEST))
    assert (event.fragment, event.voided_by) == (DIGEST, None)
    queued = QueueApprovalEvent.model_validate(
        {"kind": "approval", "at": AT, "entry": {"pr": 7, "kind": "operator"}, "head": "a" * 40,
         "fragment": "none", "voided_at": "b" * 40, "voided_by": "fragment"}
    )  # fmt: skip
    assert (queued.fragment, queued.voided_by) == ("none", "fragment")
    with pytest.raises(ValidationError):
        ApprovalEvent.model_validate(_approval(voided_by="label"))


def test_a_file_is_stamped_the_current_schema_when_written(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text("schema: 18\ntiers:\n  - {n: 1, title: Now}\n", encoding="utf-8")
    save_baselines(path, [], read=load_judgements(path).baselines)
    assert yaml.safe_load(path.read_text("utf-8"))["schema"] == JUDGEMENTS_SCHEMA == 21
