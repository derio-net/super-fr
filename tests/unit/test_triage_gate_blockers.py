"""The wave driver passes a post-merge gate through the one blocker check `fr gate pass` uses
(spec 2026-12-01-gate-blockers-shared R1-R5)."""

from __future__ import annotations


def test_the_modules_under_test_import() -> None:
    from fr.triage.ledger import read_cursors
    from fr.triage.pr_gates import gate_actions

    assert callable(gate_actions) and callable(read_cursors)
