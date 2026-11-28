"""Building the wave driver in a test (spec 2026-11-28-arch-triage-ports R9).

`make_driver` is the one place a test constructs the driver class directly: it passes the
command module's own ports (`command_ports()`, whose fields look their names up at call
time, so a test's `monkeypatch.setattr(triage_batch_cmd, ...)` still reaches the driver),
unless the test gives its own `ports`.
"""

from __future__ import annotations

from typing import Any

from fr.commands import triage_batch_cmd


def make_driver(*args: Any, **kwargs: Any) -> triage_batch_cmd._Driver:
    """The driver, built with `ports=command_ports()` unless *kwargs* names `ports`."""
    kwargs.setdefault("ports", triage_batch_cmd.command_ports())
    return triage_batch_cmd._Driver(*args, **kwargs)
