"""`HerdrCoreRunner` — run-unit work in herdr-core (hc) terminals (spec
2026-12-herdr-core-runner R1-R6, R12).

hc is faked at `fr_herdr._hc._run_hc`, the one subprocess seam; its answers are the
live captures under `tests/fixtures/hc/` (see the README there). No hc is driven.
"""

from __future__ import annotations

from fr_dispatch.registry import runner_units
from fr_dispatch.testing import check_constructible


def test_herdr_core_is_a_registered_runner() -> None:
    from fr_herdr.hc_runner import HerdrCoreRunner

    assert runner_units("herdr-core") == {"run"}
    check_constructible(HerdrCoreRunner)
    assert HerdrCoreRunner.name == "herdr-core"
