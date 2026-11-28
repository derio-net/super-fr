"""The wave driver's ports (spec 2026-11-28-arch-triage-ports R1, R10)."""

from __future__ import annotations

import dataclasses

from fr.triage.wave_driver_ports import DriverPorts


def test_driver_ports_is_a_frozen_dataclass() -> None:
    assert dataclasses.is_dataclass(DriverPorts)
    assert DriverPorts.__dataclass_params__.frozen  # type: ignore[attr-defined]
