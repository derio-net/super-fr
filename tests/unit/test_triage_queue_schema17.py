"""Judgements schema 17 (spec 2026-12-09-gates-and-queue R29, R57): a queue entry is a batch or
an operator-added PR. The four kinds R29 removes (close-out, archive, export, housekeeping) are
read from a file stamped 16 or lower through the frozen `fr.triage.legacy.QueueRecordV16` and
come out as `legacy` entries, which the planner never plans."""

from __future__ import annotations

import hashlib
import inspect
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.triage import legacy
from fr.triage.batch import save_batches
from fr.triage.errors import TriageError
from fr.triage.model import (
    _EVENT_SCHEMAS,
    JUDGEMENTS_READS,
    JUDGEMENTS_SCHEMA,
    Judgements,
    QueueEntryRef,
    load_judgements,
)
from pydantic import ValidationError

SHA = "a" * 40
MAIN = "b" * 40
OLD_KINDS = ("closeout", "export", "archive", "housekeeping")


def _record(kind: str) -> dict[str, Any]:
    at = "2026-11-19T10:{:02d}:00Z"
    entry = {"pr": 7, "kind": kind}
    return {
        "repo": "o/r",
        "wave": 3,
        "scope": "s",
        "base": MAIN,
        "events": [
            {"kind": "queue_built", "at": at.format(1), "slot": 1, "sha": SHA, "entry": entry,
             "head": SHA, "patch_id": "c" * 40, "base": MAIN},
            {"kind": "approval", "at": at.format(2), "entry": entry, "head": SHA},
            {"kind": "queue_land", "at": at.format(3), "entries": [entry, {"batch": "b"}],
             "main": SHA},
        ],
    }  # fmt: skip


def test_the_schema_is_17_and_reads_1_to_it() -> None:
    assert JUDGEMENTS_SCHEMA == 17
    assert JUDGEMENTS_READS == tuple(range(1, 18))
    assert any(n == 17 for n, _ in _EVENT_SCHEMAS)


@pytest.mark.parametrize("kind", OLD_KINDS)
def test_a_schema_16_file_with_a_removed_kind_loads_as_legacy(kind: str) -> None:
    j = Judgements.model_validate({"schema": 16, "queues": [_record(kind)]})
    built, approval, land = j.queues[0].events
    assert built.entry == QueueEntryRef(pr=7, kind="legacy", was=kind)  # type: ignore[union-attr]
    assert approval.entry.kind == "legacy"  # type: ignore[union-attr]
    assert [e.kind for e in land.entries] == ["legacy", None]  # type: ignore[union-attr]


@pytest.mark.parametrize("kind", OLD_KINDS)
def test_a_schema_17_file_refuses_a_removed_kind(kind: str) -> None:
    with pytest.raises(ValidationError):
        Judgements.model_validate({"schema": 17, "queues": [_record(kind)]})


def test_a_schema_16_file_already_carrying_legacy_reads_as_the_upgrade_gives_it() -> None:
    """An entry already in the upgraded form under an old stamp (a dump of the upgraded model,
    or a body written before its restamp) is recognised, never refused."""
    raw = _record("closeout")
    raw["events"][0]["entry"] = {"pr": 7, "kind": "legacy", "was": "closeout"}
    done = Judgements.model_validate({"schema": 16, "queues": [raw]})
    assert (
        done.queues
        == Judgements.model_validate({"schema": 16, "queues": [_record("closeout")]}).queues
    )
    bad = _record("closeout")
    bad["events"][0]["entry"] = {"pr": 7, "kind": "legacy", "was": "operator"}
    with pytest.raises(ValidationError):
        Judgements.model_validate({"schema": 16, "queues": [bad]})


def test_an_operator_entry_reads_the_same_at_16_and_17() -> None:
    old = Judgements.model_validate({"schema": 16, "queues": [_record("operator")]})
    current = {k: v for k, v in _record("operator").items() if k != "wave"}  # R28: no wave
    new = Judgements.model_validate({"schema": 17, "queues": [current]})
    assert old.queues == new.queues


def test_was_names_only_a_legacy_entry() -> None:
    with pytest.raises(ValidationError):
        QueueEntryRef(pr=7, kind="operator", was="closeout")
    with pytest.raises(ValidationError):
        QueueEntryRef(pr=7, kind="legacy")


def test_a_write_of_another_section_rewrites_a_16_files_queues_as_17(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump({"schema": 16, "queues": [_record("archive")]}), "utf-8")
    save_batches(path, [], read=[])
    text = path.read_text("utf-8")
    assert "\nschema: 17\n" in f"\n{text}"
    assert "kind: archive" not in text and "was: archive" in text
    loaded = load_judgements(path)
    assert loaded.queues[0].events[0].entry.kind == "legacy"  # type: ignore[union-attr]


def test_a_malformed_old_record_is_a_named_refusal(tmp_path: Path) -> None:
    raw = _record("closeout")
    raw["events"][0]["entry"] = {"pr": 7, "kind": "nonsense"}
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump({"schema": 16, "queues": [raw]}), "utf-8")
    with pytest.raises(TriageError, match="invalid judgements"):
        load_judgements(path)


def test_the_frozen_reader_has_not_been_edited() -> None:
    drifted = {
        name
        for name in legacy.FROZEN_CLASSES
        if hashlib.sha256(inspect.getsource(getattr(legacy, name)).encode()).hexdigest()
        != legacy.FROZEN_CLASS_SHA256[name]
    }
    assert not drifted, f"{sorted(drifted)} changed; freeze a `…V17` beside them instead"
    assert legacy.QUEUE_ENTRY_KINDS_V16 == ("closeout", "export", "archive", "housekeeping",
                                            "operator")  # fmt: skip


def test_an_upgraded_model_dumped_under_its_old_stamp_reads_back_the_same() -> None:
    """A dump of an upgraded model keeps the file's old stamp; its `legacy` entries read back
    unchanged rather than through the frozen reader, which never knew the kind."""
    from fr.triage.legacy import _entry

    done = {"pr": 7, "kind": "legacy", "was": "closeout"}
    assert _entry(done) is done
