"""gh#1905: `merge_ref_trust_allowed`, whether `queue.trust_merge_ref` may skip a lone
combination's own checks given the default branch's required checks and `queue.land`."""

from __future__ import annotations

from typing import Any

from fr.ghclient import UnsupportedForgeOperation
from fr.triage.queue_exec import merge_ref_trust_allowed


class _Client:
    def __init__(self, names: list[str] | Exception) -> None:
        self.names = names
        self.asked: list[tuple[str, str]] = []

    def required_check_names(self, repo: str, base: str) -> list[str]:
        self.asked.append((repo, base))
        if isinstance(self.names, Exception):
            raise self.names
        return self.names


def _said() -> tuple[list[str], Any]:
    lines: list[str] = []
    return lines, lambda key, line: lines.append(line)


def test_push_onto_a_branch_requiring_a_check_turns_trust_off_and_says_why() -> None:
    lines, report = _said()
    assert not merge_ref_trust_allowed(_Client(["ci-ok"]), "o/r", "main", "push", report)
    assert len(lines) == 1 and "ci-ok" in lines[0] and "merge-ref trust is off" in lines[0]


def test_push_onto_a_branch_requiring_nothing_keeps_trust() -> None:
    lines, report = _said()
    assert merge_ref_trust_allowed(_Client([]), "o/r", "main", "push", report)
    assert lines == []


def test_land_merge_keeps_trust_without_reading_the_rules() -> None:
    client = _Client(["ci-ok"])
    assert merge_ref_trust_allowed(client, "o/r", "main", "merge")
    assert client.asked == []


def test_rules_that_cannot_be_read_turn_trust_off() -> None:
    lines, report = _said()
    client = _Client(UnsupportedForgeOperation("required_check_names", "glab"))
    assert not merge_ref_trust_allowed(client, "o/r", "main", "push", report)
    assert len(lines) == 1 and "could not be read" in lines[0]
