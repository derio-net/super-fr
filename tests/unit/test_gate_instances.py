"""Gate instances and the environment grammar (spec 2026-11-29-tester-gate-walker R1-R3)."""

from __future__ import annotations

from fr import gates


def test_post_merge_gates_are_still_tester_and_devops() -> None:
    assert gates.POST_MERGE_GATES == {"tester", "devops"}
