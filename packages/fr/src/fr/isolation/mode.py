"""Which isolation mode a NEW workspace gets when no external marker decides it (gh#2069).

One answer for `fr isolation up`, `fr run start`, the gates' stages and every later reader:

1. `FR_ISOLATION_TARGET`, an explicit choice for this process;
2. `isolation:` in the host's `hosts.yaml` (`fr.stations.model.HostFile`): what the host can
   do. A session another program started (a dispatched one) inherits no variable, but reads it;
3. in a Claude Code cloud session, which has no docker, `worktree` (gh#1098);
4. `devcontainer`.

A value or a host file fr cannot use is an `IsolationError`, never the next answer.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from fr import cloud
from fr.isolation.types import IsolationError

ENV = "FR_ISOLATION_TARGET"
DEVCONTAINER = "devcontainer"
WORKTREE = "worktree"


@dataclass(frozen=True)
class CreationMode:
    mode: str
    """`devcontainer` or `worktree`."""
    host_file: Path | None = None
    """The host file that chose it; None when something else did."""


def creation_mode() -> CreationMode:
    """The mode of a new workspace on this host, and whether the host file chose it."""
    env = os.environ.get(ENV)
    if env:
        if env not in (DEVCONTAINER, WORKTREE):
            raise IsolationError(f"unknown {ENV} {env!r} — valid: {DEVCONTAINER} | {WORKTREE}")
        return CreationMode(env)
    from fr.stations.model import StationsError
    from fr.stations.resolve import default_host_path, load_host

    path = default_host_path()
    try:
        host = load_host(path)
    except StationsError as exc:
        raise IsolationError(
            f"cannot tell this host's isolation mode: {exc}; fix the file, or set {ENV}"
        ) from exc
    if host is not None and host.isolation is not None:
        return CreationMode(host.isolation, path)
    return CreationMode(WORKTREE if cloud.detect() else DEVCONTAINER)
