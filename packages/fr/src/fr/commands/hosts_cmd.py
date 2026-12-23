"""`fr hosts`: this host's configuration and its count of agent sessions.

`hosts` is in `fr.artifacts.trigger.READ_ONLY_COMMANDS`: it reads and writes no repo artifact.
"""

from __future__ import annotations

import typer

from fr.commands.hosts_capacity_cmd import capacity_cmd, release_cmd

hosts_app = typer.Typer(help="This host: its sessions' capacity.", no_args_is_help=True)

hosts_app.command("capacity")(capacity_cmd)
hosts_app.command("release")(release_cmd)
