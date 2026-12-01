"""The wave driver's landed-import section (spec 2026-12-01-post-merge-steps R8-R12): after
a queue landing, the durable `<export.path>/<scope>/` paths it changed are imported into
the scope's state, so the repo's `main` and the state do not drift apart.

The method is `WaveDriver`'s own; every command-layer effect it takes is read through
`self.ports`. This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

import shutil
from collections.abc import Collection, Sequence
from typing import Any

from rich.markup import escape

from fr.triage.batch_drive import action_line
from fr.triage.batch_drive_types import Action
from fr.triage.errors import TriageError
from fr.triage.queue_exec import Landing
from fr.triage.scope_config import scope_id
from fr.triage.state_sync import (
    DURABLE_DIRS,
    DURABLE_FILES,
    OWNER_FILE,
    check_scope_name,
    import_state,
)
from fr.triage.wave_driver_ports import DriverState

_SKIPPED_PARTS = frozenset({"__pycache__"})
_SCRATCH = "landed-import"


def landed_state_paths(
    changed: Collection[str], export_path: str, scope_name: str
) -> tuple[str, ...]:
    """R8: of the *changed* repo paths, the durable ones under `<export_path>/<scope_name>/`,
    relative to that root, sorted."""
    prefix = f"{export_path.strip('/')}/{scope_name}/"
    kept: set[str] = set()
    for path in changed:
        if not path.startswith(prefix):
            continue
        rel = path.removeprefix(prefix)
        parts = rel.split("/")
        if _SKIPPED_PARTS.intersection(parts):
            continue
        if rel in DURABLE_FILES or (len(parts) > 1 and parts[0] in DURABLE_DIRS):
            kept.add(rel)
    return tuple(sorted(kept))


class LandedImportMixin(DriverState):
    """Imports the durable state paths a queue landing changed."""

    def _import_landed(self, facts: Any, repo: str, landings: Sequence[Landing]) -> None:
        """R8-R11: see the module docstring. Every failure is a printed warning."""

        def say(kind: str, text: str) -> None:
            self.ports.say(action_line(Action(kind, repo, escape(text))))  # type: ignore[arg-type]

        config = facts.config_for(repo).export
        if config is None:
            return
        entries = [lan for lan in landings if lan.ref.kind != "export"]  # R9
        if not entries:
            return
        scratch = self.target / _SCRATCH
        try:
            if any(not lan.parent for lan in entries):  # R11
                say("warn", "landed import skipped: an entry's parent commit is unknown")
                return
            checkout = self.checkout(repo)
            changed: set[str] = set()
            for lan in entries:
                changed.update(checkout.diff_paths(lan.parent, lan.commit))
            name = check_scope_name(self.scope.name)
            paths = landed_state_paths(changed, config.path, name)
            if not paths:
                return
            commit = landings[-1].commit
            rel = f"{config.path.strip('/')}/{name}"
            owner = checkout.show(commit, f"{rel}/{OWNER_FILE}")
            if owner is not None and owner.strip() != scope_id(self.scope):
                say(
                    "warn",
                    f"landed import skipped: {rel} is exported by {owner.strip()}, not this scope",
                )
                return
            shutil.rmtree(scratch, ignore_errors=True)
            scratch.mkdir(parents=True)
            checkout.snapshot_paths(commit, tuple(f"{rel}/{p}" for p in paths), scratch)
            paths = tuple(
                p for p in paths if (scratch / rel / p).exists() or (self.target / p).exists()
            )
            if not paths:
                return
            report = import_state(scratch, rel, self.target, force=False, only=paths)
            done = sorted({*report.copied, *report.removed})
            say(
                "export",
                f"imported {', '.join(done) or 'nothing'} from the landing at {commit[:12]}",
            )
        except (TriageError, OSError) as exc:
            say("warn", f"landed import failed: {exc}")
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
