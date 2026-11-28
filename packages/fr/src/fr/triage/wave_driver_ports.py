"""The wave driver's ports: every effect it takes from the command layer (spec
2026-11-28-arch-triage-ports R1).

`DriverPorts` is one frozen record of callables. The command module builds it
(`fr.commands.triage_batch_cmd.command_ports`, the composition root, R2); a test may
build one of fakes. The driver reads every command-layer name, console and
`fr_dispatch` object through it, so this module, like the driver code that moves into
`fr/triage`, imports no command module, no `fr_dispatch` and no `typer` (R8).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DriverPorts:
    """The command-layer effects one wave driver run reads."""
