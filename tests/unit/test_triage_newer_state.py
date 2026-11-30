"""State a newer fr wrote (spec 2026-11-30-batch-driver-resilience R4-R6)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import typer
import yaml
from fr.triage.drive_errors import (
    DriverRefusal,
    TransientPassFailure,
    classify,
    fail_exit,
    newer_schema,
)
from fr.triage.errors import NewerStateSchema, TriageError
from fr.triage.model import (
    FACTS_READS,
    JUDGEMENTS_READS,
    JUDGEMENTS_SCHEMA,
    load_facts,
    load_judgements,
)
from fr.triage.wave_driver_reach import ForgeReadError


def _newer(tmp_path: Path) -> NewerStateSchema:
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump({"schema": JUDGEMENTS_SCHEMA + 1}))
    with pytest.raises(NewerStateSchema) as caught:
        load_judgements(path)
    return caught.value


def test_a_newer_integer_schema_raises_newer_state_schema(tmp_path: Path) -> None:
    exc = _newer(tmp_path)
    assert isinstance(exc, TriageError)
    assert exc.path == tmp_path / "judgements.yaml"
    assert exc.found == JUDGEMENTS_SCHEMA + 1
    assert exc.reads_max == max(JUDGEMENTS_READS)
    facts = tmp_path / "facts.json"
    facts.write_text(json.dumps({"schema": max(FACTS_READS) + 1}))
    with pytest.raises(NewerStateSchema) as caught:
        load_facts(facts)
    assert caught.value.found == max(FACTS_READS) + 1
    assert caught.value.reads_max == max(FACTS_READS)


@pytest.mark.parametrize("value", [0, "15", True])
def test_an_older_or_non_integer_schema_keeps_the_old_error(tmp_path: Path, value: object) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump({"schema": value}))
    with pytest.raises(TriageError) as caught:
        load_judgements(path)
    assert not isinstance(caught.value, NewerStateSchema)


def test_classify_finds_it_through_a_forge_read_wrap(tmp_path: Path) -> None:
    found = _newer(tmp_path)
    try:
        raise ForgeReadError(str(found), code=2) from found
    except ForgeReadError as wrapped:
        failure = classify(TransientPassFailure("forge-read", str(wrapped), original=wrapped))
    assert isinstance(failure, DriverRefusal)
    assert failure.cause == "state:newer-schema"
    assert failure.original is found
    assert str(found.found) in failure.resume


def test_classify_finds_it_behind_a_fail_exit(tmp_path: Path) -> None:
    found = _newer(tmp_path)
    try:
        try:
            raise found
        except NewerStateSchema as exc:
            raise fail_exit(str(exc)) from None
    except typer.Exit as out:
        assert out.__context__ is found
        failure = classify(out)
    assert isinstance(failure, DriverRefusal)
    assert failure.cause == "state:newer-schema"
    assert failure.original is found


def test_newer_schema_walk_survives_a_cycle(tmp_path: Path) -> None:
    a, b = RuntimeError("a"), RuntimeError("b")
    a.__cause__, b.__cause__ = b, a
    assert newer_schema(a) is None
    found = _newer(tmp_path)
    a.__context__ = found
    assert newer_schema(a) is found
