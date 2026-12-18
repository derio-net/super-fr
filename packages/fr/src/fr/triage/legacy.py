"""The queue records of a `judgements.yaml` stamped 16 or lower, frozen (spec
2026-12-09-gates-and-queue R29, R57).

Schema 17 keeps one entry kind beside a batch, the PR the operator added (`operator`). The four
kinds R29 removes (`closeout`, `export`, `archive`, `housekeeping`) are still read from an older
file: `upgrade_queues` validates each record against the shape that shipped, `QueueRecordV16`,
and turns each entry of a removed kind into `{pr, kind: legacy, was: <kind>}`, which the live
model reads and the planner never plans. Every other byte of the event is kept; the record's
`wave` is dropped, since a schema 17 record names none (R28).

The models here are a capture, not code under maintenance: their vocabularies are inlined, and
`tests/unit/test_triage_queue_schema17.py` pins their source. A later removal freezes a `…V17`
beside them; it never edits these (the artifact-versioning rule, applied to the judgements file,
which is no registered kind).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

QUEUE_ENTRY_KINDS_V16 = ("closeout", "export", "archive", "housekeeping", "operator")
"""The entry kinds a schema 13-16 queue record may name, inlined."""

REMOVED_KINDS = frozenset({"closeout", "export", "archive", "housekeeping"})
"""The kinds schema 17 reads as `legacy` (R29)."""


class QueueEntryRefV16(BaseModel):
    """A schema 13-16 queue entry: a batch id, or a PR number and one of five kinds."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    batch: str | None = None
    pr: int | None = None
    kind: Literal["closeout", "export", "archive", "housekeeping", "operator"] | None = None

    @model_validator(mode="after")
    def _a_batch_or_a_pr_and_its_kind(self) -> QueueEntryRefV16:
        as_pr = self.pr is not None or self.kind is not None
        if (self.batch is not None) == as_pr:
            raise ValueError("a queue entry names a batch id, or a PR number and its kind")
        if as_pr and (self.pr is None or self.kind is None):
            raise ValueError("a queue entry's PR needs both `pr` and `kind`")
        return self


class QueueRecordV16(BaseModel):
    """A schema 13-16 queue record's own fields; its events are read by the live model once
    their entries are upgraded, since no event but its entry changed shape at 17."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    repo: str = Field(min_length=1)
    wave: int | None = None
    scope: str = Field(min_length=1)
    base: str = Field(min_length=1)
    events: list[dict[str, Any]] = []


FROZEN_CLASSES = ("QueueEntryRefV16", "QueueRecordV16")
FROZEN_CLASS_SHA256 = {
    "QueueEntryRefV16": "632f151d179117d061d0e0c61935610c89a067444b08996abbe829fc00526d15",
    "QueueRecordV16": "03b2688451dfcae42ffc76f1a394566e0bb685daa90bd7d8d67b7feab1f41f50",
}


def _entry(raw: object) -> object:
    """*raw*, an entry of a schema 13-16 event, as schema 17 names it. An entry already in
    that form (a dump of an upgraded model under its old stamp) is left as it is."""
    if isinstance(raw, dict) and raw.get("kind") == "legacy" and raw.get("was") in REMOVED_KINDS:
        return raw
    ref = QueueEntryRefV16.model_validate(raw)
    if ref.kind in REMOVED_KINDS:
        return {"pr": ref.pr, "kind": "legacy", "was": ref.kind}
    return ref.model_dump(exclude_none=True)


def upgrade_queues(raw: object) -> object:
    """*raw*, the `queues:` list of a file stamped 16 or lower, as schema 17 reads it. Anything
    the frozen reader refuses raises (pydantic's `ValidationError`, which the loader names)."""
    if not isinstance(raw, list):
        return raw  # the live model reports the wrong type
    out = []
    for item in raw:
        record = QueueRecordV16.model_validate(item)
        events = []
        for event in record.events:
            new = dict(event)
            if "entry" in new:
                new["entry"] = _entry(new["entry"])
            if isinstance(new.get("entries"), list):
                new["entries"] = [_entry(e) for e in new["entries"]]
            events.append(new)
        # R28, R57: schema 17's record names no wave; an older record's is dropped
        out.append({**record.model_dump(exclude={"events", "wave"}), "events": events})
    return out
