"""Building the wave driver in a test (spec 2026-11-28-arch-triage-ports R9).

`make_driver` is the one place a test constructs the driver class directly: it passes the
command module's own ports (`command_ports()`, whose fields look their names up at call
time, so a test's `monkeypatch.setattr(triage_batch_cmd, ...)` still reaches the driver),
unless the test gives its own `ports`.
"""

from __future__ import annotations

from typing import Any

from fr.commands import triage_batch_cmd
from fr.triage.wave_driver import WaveDriver


def make_driver(*args: Any, **kwargs: Any) -> WaveDriver:
    """The driver, built with `ports=command_ports()` unless *kwargs* names `ports`."""
    kwargs.setdefault("ports", triage_batch_cmd.command_ports())
    return WaveDriver(*args, **kwargs)


def installed_as(version: str) -> Any:
    """The identity a `post_merge` that installed *version* would leave: the running code's
    directory and tree under another version (spec 2026-11-30-batch-driver-resilience R2)."""
    from fr.triage.code_identity import CodeIdentity, running

    now = running()
    return CodeIdentity(version, now.package_dir, now.fingerprint)
