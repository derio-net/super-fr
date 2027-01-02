"""Confirm a custom triage state directory as its scope's writer (derio-net/super-fr#2417), as
the operator does once with `fr triage state writer --dir <dir> --yes`. A test whose `--dir`
syncs, acts or publishes calls this; the check itself is never patched out."""

from __future__ import annotations

import re
from pathlib import Path

from fr.triage.model import Scope
from fr.triage.scope_config import scope_id
from fr.triage.state_writer import confirm


def confirm_writer(state_dir: Path, scope: Scope | str) -> Path:
    """Make *state_dir* (created when absent) the confirmed state directory of *scope*: a
    Scope, the `OWNER/REPO` of a one-repo scope, or a scope id (`s-` and 8 hex) a test pushes
    under by name. Returns *state_dir*."""
    if isinstance(scope, str) and re.fullmatch(r"s-[0-9a-f]{8}", scope):
        sid = scope
    else:
        sid = scope_id(Scope(kind="repo", target=scope) if isinstance(scope, str) else scope)
    state_dir.mkdir(parents=True, exist_ok=True)
    confirm(state_dir, sid)
    return state_dir
