"""Advisory, once-per-process notice for product-branch artifact placement."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path

from fr.artifacts.paths import outside_repo
from fr.git import GitUnavailableError, git_answer
from fr.placement.modes import PATHS
from fr.settings import SettingsError

# Enable in a separate release only after three consecutive waves on super-fr with
# no open issue labelled placement-defect, and runner dispatch works under quiet.
SHIPS = False
_NOTICED = False


def notify(checkout: Callable[[], Path | None], command: str) -> None:
    global _NOTICED
    if not SHIPS or _NOTICED or command == PATHS or os.environ.get("FR_NO_PLACEMENT_NOTICE") == "1":
        return
    try:
        root = checkout()
        if root is None or outside_repo(root) is not None:
            return
        origin = git_answer(root, "remote", "get-url", "origin")
        if origin.returncode != 0 or not origin.stdout.strip():
            return
    except GitUnavailableError, SettingsError:
        return  # A notice never substitutes for the command's own placement decision.
    _NOTICED = True
    print(
        "fr: placement `repo` with an origin is deprecated; use `fr placement move --to quiet` "
        "to move existing fr inputs, then protect `fr-config` with "
        "`scripts/setup-config-app.sh <owner>/<repo>`.",
        file=sys.stderr,
    )
