"""Errors `fr.triage` raises. The command layer maps every one to exit 2.

`ForgeError` is triage's own: `ClientForge` translates the forge adapter's
failures (a forge CLI's error, an operation the backend does not support, a
missing binary) into it, so nothing above `fr.triage.collect` knows which forge
CLI sits underneath (decision d2).
"""

from __future__ import annotations

from pathlib import Path


class TriageError(Exception):
    """A user-facing triage failure: a bad state file, a bad scope."""


class ForgeError(TriageError):
    """A forge call failed — no access, issues disabled, no forge CLI."""


class EpicIdentityError(ForgeError):
    """The forge answered for an epic's issue with another item (a transferred issue, a pull
    request): its index is no longer this epic's, unlike one a failed read leaves unread."""


class ConfigError(TriageError):
    """A repo's or the scope's triage config that fr refuses strictly (a merge method the
    repo does not allow, a bad known key): only its owner can fix it, so a looping driver
    stops on it as a refusal (spec 2026-11-19-batch-train-truth R2)."""


class SwitchError(TriageError):
    """The switch that names a repo's configuration branch cannot be read or verified. The
    text says what to do, and holds nothing of the triage configuration."""


class NewerStateSchema(TriageError):  # noqa: N818 - the spec's name (R4)
    """A state file (`facts.json`, `judgements.yaml`) stamped with an integer schema above
    every schema this fr reads: a newer fr wrote it, and only newer code can read it (spec
    2026-11-30-batch-driver-resilience R4)."""

    def __init__(self, path: Path, found: int, reads_max: int, message: str) -> None:
        super().__init__(message)
        self.path, self.found, self.reads_max = path, found, reads_max
