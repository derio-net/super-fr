"""Whether a repo declares `ci none` (spec 2026-11-19 R4: merge on non-draft alone).

The driver reads it through its port, the board and `fr triage queue list` from the
clone they run in; both read it here, so neither imports the other's command module.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fr.acceptance.ci import CI_CONFIG_PATHS
from fr.config.space import LEGACY_PROFILES, PROFILES
from fr.config.space import rel as space_rel
from fr.services.resolve import resolve_services
from fr.triage.gitseam import Checkout

SERVICE_PATHS: tuple[str, ...] = (
    LEGACY_PROFILES,
    space_rel(PROFILES),
    *sorted({p for paths in CI_CONFIG_PATHS.values() for p in paths}),
)
"""What `ci none` is resolved from: the services declaration and the CI configs."""


def ci_none_at(checkout: Checkout) -> bool:
    """Whether the clone's `origin/<default>`, as last fetched, declares `ci none` (R4)."""
    ref = f"origin/{checkout.default_branch()}"
    with tempfile.TemporaryDirectory(prefix="fr-ci-") as tmp:
        checkout.snapshot_paths(ref, SERVICE_PATHS, Path(tmp))
        return ci_is_none(Path(tmp))


def ci_is_none(path: Path) -> bool:
    """Whether the repo at *path* declares `ci none` (R4: merge on non-draft alone).
    An unreadable declaration is not `none`: the checks still gate the merge."""
    try:
        return resolve_services(path, lenient=True).ci.type == "none"
    except Exception:  # noqa: BLE001 — a services read never stops a pass
        return False
