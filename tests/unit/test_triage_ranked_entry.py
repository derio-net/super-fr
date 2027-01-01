"""A ranked entry's `chart`, `assessed_at` and `parked` (spec 2027-01-batch-roadmap-priority R3,
R19): judgements schema 23 holds them, a lower stamp that holds one is refused, and an entry
without them reads and writes as before."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.triage.batch import save_batches
from fr.triage.model import JUDGEMENTS_SCHEMA, Feature, Judgements, load_judgements
from pydantic import ValidationError

NEW: dict[str, Any] = {
    "chart": "super-fr:triage-experience",
    "assessed_at": "2026-12-31",
    "parked": "waits for the queue rework",
}


def _doc(schema: int, **entry: Any) -> dict[str, Any]:
    return {"schema": schema, "features": [{"rank": 1, "title": "Roadmap", **entry}]}


def test_the_three_keys_load_at_schema_23_and_round_trip() -> None:
    loaded = Judgements.model_validate(_doc(23, **NEW, why="matters"))
    entry = loaded.features[0]
    assert (entry.chart, entry.assessed_at, entry.parked) == (
        "super-fr:triage-experience",
        date(2026, 12, 31),
        "waits for the queue rework",
    )
    raw = loaded.model_dump(mode="json", by_alias=True)
    assert raw["features"] == [
        {"rank": 1, "title": "Roadmap", **NEW, "why": "matters", "start": ""}
    ]
    assert Judgements.model_validate(raw) == loaded


@pytest.mark.parametrize("key", sorted(NEW))
def test_each_key_alone_needs_schema_23(key: str) -> None:
    Judgements.model_validate(_doc(23, **{key: NEW[key]}))
    with pytest.raises(ValidationError, match="schema 23"):
        Judgements.model_validate(_doc(22, **{key: NEW[key]}))


@pytest.mark.parametrize(
    "entry",
    [
        {"chart": "super-fr:roadmap", "epic": "super-fr#10"},
        {"chart": "super-fr:roadmap", "ids": ["super-fr#11"]},
        {"chart": "super-fr:roadmap", "ids": []},
        {"chart": "super-fr"},
        {"chart": "super-fr:"},
        {"chart": ":roadmap"},
        {"chart": "super-fr#10"},
        {"chart": "super-fr:Road-Map"},
        {"chart": "super-fr:road/map"},
        {"chart": "owner/super-fr:roadmap"},
        {"chart": "super fr:roadmap"},
        {"chart": ""},
        {"parked": ""},
        {"parked": "  \n"},
        {"assessed_at": "2026-12-31T10:00:00"},
        {"assessed_at": "2026-12-31 10:00"},
        {"assessed_at": datetime(2026, 12, 31, 10, 0)},
        {"assessed_at": datetime(2026, 12, 31)},
        {"assessed_at": "31.12.2026"},
    ],
)
def test_a_malformed_entry_is_refused(entry: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Judgements.model_validate(_doc(23, **entry))


def test_a_time_written_in_yaml_is_refused_and_a_date_is_read(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text("schema: 23\nfeatures:\n- {rank: 1, title: T, assessed_at: 2026-12-31}\n")
    assert load_judgements(path).features[0].assessed_at == date(2026, 12, 31)
    path.write_text(
        "schema: 23\nfeatures:\n- {rank: 1, title: T, assessed_at: 2026-12-31 10:00:00}\n"
    )
    with pytest.raises(Exception, match="assessed_at"):
        load_judgements(path)


def test_the_repo_name_of_a_chart_is_read_case_blind() -> None:
    assert Feature(rank=1, title="T", chart="Super-FR:roadmap").chart == "super-fr:roadmap"


@pytest.mark.parametrize("schema", range(1, 23))
def test_older_files_load_as_before(schema: int) -> None:
    entry = {"rank": 2, "title": "Group", "ids": ["super-fr#11"], "why": "w", "start": "s"}
    loaded = Judgements.model_validate({"schema": schema, "features": [entry]})
    assert loaded.features[0].model_dump(by_alias=True) == entry


@pytest.mark.parametrize(
    "entry",
    [
        {"rank": 1, "title": "Epic", "epic": "super-fr#10"},
        {"rank": 1, "title": "Group", "ids": ["super-fr#11"]},
        {"rank": 1, "title": "Nothing yet"},
    ],
)
def test_an_entry_without_the_keys_is_written_as_before(entry: dict[str, Any]) -> None:
    dumped = Feature.model_validate(entry).model_dump(by_alias=True)
    expected = {"why": "", "start": "", **entry}
    if "epic" not in entry:
        expected.setdefault("ids", [])
    assert dumped == expected


def test_a_writer_stamps_23_and_keeps_the_keys(tmp_path: Path) -> None:
    path = tmp_path / "judgements.yaml"
    path.write_text(
        "schema: 22\nfeatures:\n- rank: 1\n  title: Old\n  ids: [super-fr#11]\n"
        "tiers: [{n: 1, title: Now}]\nissues:\n  super-fr#11: {tier: 1}\n"
    )
    old = load_judgements(path)
    assert save_batches(path, old.batches, read=old.batches).schema_ == JUDGEMENTS_SCHEMA == 23
    text = path.read_text()
    doc = yaml.safe_load(text)
    doc["features"].append({"rank": 2, "title": "New", **NEW})
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    again = save_batches(path, [], read=[])
    assert again.features[1].chart == NEW["chart"]
    assert load_judgements(path).features == again.features


@pytest.mark.parametrize("value", [86400, 2026.5, True])
def test_a_number_is_no_assessment_date(value: object) -> None:
    with pytest.raises(ValidationError):
        Judgements.model_validate(_doc(23, assessed_at=value))
