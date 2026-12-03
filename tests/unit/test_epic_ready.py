"""Delivered and ready (spec 2026-11-29-epics-architect R10)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.epic.model import EpicError, parse_epic
from fr.epic.ready import OfflineIssues, delivered, ready
from fr.epic.speclink import SpecLink

from tests.unit.epic_helpers import EPIC


class Fake:
    def __init__(self, states: dict[str, str | None]) -> None:
        self.states = states

    def state(self, ref: str):  # type: ignore[no-untyped-def]
        return self.states.get(ref)


def _epic(issues: bool = False, question: bool = False):  # type: ignore[no-untyped-def]
    text = EPIC
    if issues:
        text = text.replace("| S1 | first | |", "| S1 | first | #11 |").replace(
            "| S2 | second | |", "| S2 | second | #12 |"
        )
    if question:
        text = text.replace(
            "|----|----------|--------|\n", "|----|----------|--------|\n| Q1 | Why? | S2 |\n"
        )
    return parse_epic(text)


def _link(sub: str, archived: bool) -> SpecLink:
    return SpecLink(Path("x-design.md"), "demo", sub, archived)


def test_a_closed_issue_is_delivered_an_open_one_is_not_an_unreadable_one_is_unknown() -> None:
    sub = _epic(issues=True).sub_features[0]
    assert delivered(sub, [], Fake({"#11": "closed"})) is True
    assert delivered(sub, [], Fake({"#11": "open"})) is False
    assert delivered(sub, [], Fake({})) is None
    assert delivered(sub, [_link("S1", True)], OfflineIssues()) is None


def test_with_no_issue_only_an_archived_spec_delivers() -> None:
    sub = _epic().sub_features[0]
    assert delivered(sub, [], OfflineIssues()) is False
    assert delivered(sub, [_link("S1", False)], OfflineIssues()) is False
    assert delivered(sub, [_link("S2", True)], OfflineIssues()) is False
    assert delivered(sub, [_link("S1", True)], OfflineIssues()) is True


def test_a_sub_feature_with_an_undelivered_need_is_not_ready() -> None:
    assert ready(_epic(), "S2", [], OfflineIssues()) == ["S2 needs S1 (first) is not delivered"]


def test_an_open_question_blocking_it_is_a_reason() -> None:
    reasons = ready(_epic(question=True), "S2", [_link("S1", True)], OfflineIssues())
    assert reasons == ["Q1 blocks S2: Why?"]


def test_an_unreadable_needed_issue_is_its_own_refusal() -> None:
    reasons = ready(_epic(issues=True), "S2", [], Fake({}))
    assert len(reasons) == 1 and "cannot read #11" in reasons[0]


def test_nothing_is_owed_when_all_is_delivered() -> None:
    assert ready(_epic(issues=True), "S2", [], Fake({"#11": "closed"})) == []
    assert ready(_epic(), "S1", [], OfflineIssues()) == []


def test_an_id_the_epic_does_not_hold_is_an_error() -> None:
    with pytest.raises(EpicError, match="S9"):
        ready(_epic(), "S9", [], OfflineIssues())
