"""The wave driver's landed-import section (spec 2026-12-01-post-merge-steps R8-R12): after
a queue landing, the durable `<export.path>/<scope>/` paths it changed are imported into
the scope's state, so the repo's `main` and the state do not drift apart.

The method is `WaveDriver`'s own; every command-layer effect it takes is read through
`self.ports`. This module imports no command module, no `fr_dispatch` and no `typer`.
"""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Collection, Sequence
from pathlib import Path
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


def _back_up(state: Path, paths: Sequence[str], backup: Path) -> None:
    """Copy each of *paths* the *state* holds into *backup*, at the same relative path."""
    for rel in paths:
        source = state / rel
        if source.is_file() and not source.is_symlink():
            (backup / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, backup / rel)


def _restore(state: Path, paths: Sequence[str], backup: Path) -> None:
    """Put each of *paths* back as *backup* holds it: copied back, or removed when the
    state did not hold it before the import (p2-r1: a failed import changes nothing)."""
    for rel in paths:
        target, saved = state / rel, backup / rel
        if saved.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(saved, target)
        elif target.is_file() or target.is_symlink():
            target.unlink()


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
        # Outside the state directory, which is itself committed and pushed (p2-r2).
        scratch = Path(tempfile.mkdtemp(prefix="fr-landed-import-"))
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
            snapshot, backup = scratch / "snapshot", scratch / "backup"
            checkout.snapshot_paths(commit, tuple(f"{rel}/{p}" for p in paths), snapshot)
            paths = tuple(
                p for p in paths if (snapshot / rel / p).exists() or (self.target / p).exists()
            )
            if not paths:
                return
            _back_up(self.target, paths, backup)
            try:
                report = import_state(snapshot, rel, self.target, force=False, only=paths)
            except TriageError, OSError:
                _restore(self.target, paths, backup)  # all or nothing (p2-r1)
                raise
            done = sorted({*report.copied, *report.removed})
            say(
                "export",
                f"imported {', '.join(done) or 'nothing'} from the landing at {commit[:12]}",
            )
        except (TriageError, OSError) as exc:
            say("warn", f"landed import failed, the state is unchanged: {exc}")
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
