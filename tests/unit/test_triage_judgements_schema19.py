"""Judgements schema 19: the driver's `baselines:`, the commit each merged PR landed with
(spec 2026-12-batch-landing-evidence R5)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.triage.batch import save_baselines
from fr.triage.errors import TriageError
from fr.triage.model import (
    JUDGEMENTS_READS,
    JUDGEMENTS_SCHEMA,
    BaselineRecord,
    Judgements,
    load_judgements,
)
from pydantic import ValidationError


def _record(pr: int = 7, **over: Any) -> dict[str, Any]:
    return {
        "repo": "example-org/demo",
        "pr": pr,
        "head": "b" * 40,
        "merge_commit": "m" * 40,
        "merged_at": "2026-12-20T11:30:00Z",
        "placement": "quiet",
        "commit": "c" * 40,
        "feature": "2026-12-a",
        "run": "r1",
        **over,
    }


def _doc(schema: int, *records: dict[str, Any]) -> dict[str, Any]:
    return {"schema": schema, "tiers": [{"n": 1, "title": "Now"}], "baselines": list(records)}


def test_judgements_schema_is_19_and_reads_every_older_one() -> None:
    assert JUDGEMENTS_SCHEMA == 19
    assert JUDGEMENTS_READS == tuple(range(1, 20))
    for schema in range(1, 19):
        assert Judgements.model_validate({"schema": schema}).schema_ == schema


def test_baselines_need_schema_19() -> None:
    assert Judgements.model_validate(_doc(19, _record())).baselines[0].commit == "c" * 40
    with pytest.raises(ValidationError, match="schema 19"):
        Judgements.model_validate(_doc(18, _record()))


def test_a_record_has_either_a_commit_or_a_reason() -> None:
    reason = _record(commit=None, feature=None, run=None, reason="the branch did not exist")
    assert BaselineRecord.model_validate(reason).reason == "the branch did not exist"
    with pytest.raises(ValidationError):
        BaselineRecord.model_validate(_record(reason="both"))
    with pytest.raises(ValidationError):
        BaselineRecord.model_validate(_record(commit=None))


def test_two_records_for_one_pr_are_refused() -> None:
    with pytest.raises(ValidationError, match="example-org/demo#7"):
        Judgements.model_validate(_doc(19, _record(), _record(commit="d" * 40)))
    assert len(Judgements.model_validate(_doc(19, _record(), _record(pr=8))).baselines) == 2


_OTHER = (
    "# ranked by hand\n"
    "schema: 18\n"
    "tiers:\n"
    "  - {n: 1, title: Now}   # keep this comment\n"
    "issues:\n"
    "  demo#1: {tier: 1}\n"
)


def test_save_baselines_keeps_every_other_byte(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(_OTHER, encoding="utf-8")
    record = BaselineRecord.model_validate(_record())

    save_baselines(path, [record], read=load_judgements(path).baselines)

    text = path.read_text("utf-8")
    assert text.startswith(_OTHER.replace("schema: 18", f"schema: {JUDGEMENTS_SCHEMA}"))
    assert load_judgements(path).baselines == [record]
    assert yaml.safe_load(text)["baselines"][0]["pr"] == 7


def test_save_baselines_refuses_a_list_changed_since_it_was_read(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(yaml.safe_dump(_doc(19, _record())), encoding="utf-8")
    read = load_judgements(path).baselines
    path.write_text(yaml.safe_dump(_doc(19, _record(), _record(pr=8))), encoding="utf-8")

    with pytest.raises(TriageError, match="changed"):
        save_baselines(path, [*read, BaselineRecord.model_validate(_record(pr=9))], read=read)


def test_save_baselines_refuses_two_records_for_one_pr(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(_OTHER, encoding="utf-8")
    twice = [BaselineRecord.model_validate(_record()), BaselineRecord.model_validate(_record())]

    with pytest.raises(TriageError, match="example-org/demo#7"):
        save_baselines(path, twice, read=[])
    assert path.read_text("utf-8") == _OTHER


def test_a_reasons_runs_round_trip_through_save_baselines(tmp_path: Path) -> None:
    """Review p1-r25: which runs could be the PR's is kept with the reason."""
    path = tmp_path / "judgements.yaml"
    path.write_text(_OTHER, encoding="utf-8")
    reason = BaselineRecord.model_validate(
        _record(commit=None, feature=None, run=None, reason="two runs", runs=["r1", "r2"])
    )

    save_baselines(path, [reason], read=[])

    assert load_judgements(path).baselines == [reason]
    assert load_judgements(path).baselines[0].runs == ["r1", "r2"]
