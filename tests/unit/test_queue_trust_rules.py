"""gh#1905: `merge_ref_trust_allowed`, whether `queue.trust_merge_ref` may skip a lone
combination's own checks given the default branch's required checks and `queue.land`."""

from __future__ import annotations

from typing import Any

import pytest
from fr.gh import GhError
from fr.ghclient import UnsupportedForgeOperation
from fr.triage.queue_exec import merge_ref_trust_allowed

NO_FORCE_PUSH = [{"type": "non_fast_forward"}]


class _Client:
    def __init__(self, names: list[str] | Exception, rules: Any = NO_FORCE_PUSH) -> None:
        self.names, self.rules = names, rules
        self.asked: list[tuple[str, str]] = []

    def required_check_names(self, repo: str, base: str) -> list[str]:
        self.asked.append((repo, base))
        if isinstance(self.names, Exception):
            raise self.names
        return self.names

    def branch_rules(self, repo: str, branch: str) -> Any:
        if isinstance(self.rules, Exception):
            raise self.rules
        return self.rules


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


def test_land_merge_keeps_trust_without_reading_the_required_checks() -> None:
    client = _Client(["ci-ok"])
    assert merge_ref_trust_allowed(client, "o/r", "main", "merge")
    assert client.asked == []


def test_rules_that_cannot_be_read_turn_trust_off() -> None:
    lines, report = _said()
    client = _Client(UnsupportedForgeOperation("required_check_names", "glab"))
    assert not merge_ref_trust_allowed(client, "o/r", "main", "push", report)
    assert len(lines) == 1 and "could not be read" in lines[0]


@pytest.mark.parametrize("land", ["push", "merge"])
@pytest.mark.parametrize("rules", [[], [{"type": "deletion"}], {"message": "?"}, None])
def test_a_branch_that_allows_force_push_turns_trust_off_and_says_why(
    rules: Any, land: str
) -> None:
    """super-fr#1861: the witness assumes `main` only moves forward. Rewound inside its window,
    `main` reads the parent again although a run tested the PR against another commit."""
    lines, report = _said()
    assert not merge_ref_trust_allowed(_Client([], rules), "o/r", "main", land, report)
    assert len(lines) == 1 and "force-push" in lines[0] and "merge-ref trust is off" in lines[0]


@pytest.mark.parametrize("land", ["push", "merge"])
def test_force_push_rules_that_cannot_be_read_turn_trust_off(land: str) -> None:
    lines, report = _said()
    client = _Client([], GhError("HTTP 403: Upgrade to GitHub Pro"))
    assert not merge_ref_trust_allowed(client, "o/r", "main", land, report)
    assert len(lines) == 1 and "could not be read" in lines[0]


@pytest.mark.parametrize("client", [_Client(GhError("HTTP 502")), _Client([], GhError("HTTP 502"))])
def test_only_a_failed_read_is_said_as_unread(client: _Client) -> None:
    """batch-driver-fixes R14a: the driver tries a failed read again, never a rule it read."""
    (ruled, report), (failed, unread) = _said(), _said()
    assert not merge_ref_trust_allowed(client, "o/r", "main", "push", report, unread)
    assert ruled == [] and len(failed) == 1 and "HTTP 502" in failed[0]
    failed.clear()
    for lasting in (_Client(["ci-ok"]), _Client([], [])):
        assert not merge_ref_trust_allowed(lasting, "o/r", "main", "push", report, unread)
    assert failed == [] and len(ruled) == 2
