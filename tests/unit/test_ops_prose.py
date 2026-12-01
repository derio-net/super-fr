"""Post-merge operator steps written as spec prose (spec 2026-12-01-post-merge-steps R1-R3)."""

from __future__ import annotations

import fr.ops.gap


def test_the_gap_heuristic_calls_a_kubectl_span_a_command() -> None:
    assert fr.ops.gap._span_is_command("kubectl apply -f x")
