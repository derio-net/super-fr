"""Whether a repo declares `ci none` (spec 2026-11-19 R4: merge on non-draft alone).

The driver reads it through its port, the board and `fr triage queue list` from the
clone they run in; both read it here, so neither imports the other's command module.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import yaml

from fr._hosts import DEFAULT_HOST_BACKENDS, origin_hostname
from fr.acceptance.ci import CI_CONFIG_PATHS, ci_config
from fr.config.space import LEGACY_PROFILES, PROFILES, config_space
from fr.config.space import rel as space_rel
from fr.git import GitUnavailableError
from fr.isolation.types import profiles_config
from fr.services.model import ServicesError
from fr.services.resolve import is_version_two, resolve_services
from fr.settings import SettingsError
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout

SERVICE_PATHS: tuple[str, ...] = (
    LEGACY_PROFILES,
    space_rel(PROFILES),
    *sorted({p for paths in CI_CONFIG_PATHS.values() for p in paths}),
)
"""What `ci none` is resolved from: the services declaration and the CI configs."""


def ci_none_at(checkout: Checkout) -> bool:
    """Whether the repo of *checkout* declares `ci none` (R4): the declaration as its
    configuration space has it (the clone's `origin/<default>` under `repo`, the configuration
    branch otherwise, super-fr#2250), the CI configs as `origin/<default>` has them, both as
    last fetched. Raises `TriageError` when the declaration cannot be read: that is never
    "not `ci none`" (super-fr#2254), so the caller can say why it holds."""
    ref = f"origin/{checkout.default_branch()}"
    with tempfile.TemporaryDirectory(prefix="fr-ci-") as tmp:
        copy = Path(tmp)
        checkout.snapshot_paths(ref, SERVICE_PATHS, copy)
        try:
            _declare(checkout.path, copy)
            return ci_is_none(copy)
        except (ServicesError, SettingsError, GitUnavailableError, OSError, ValueError,
                yaml.YAMLError) as exc:  # fmt: skip
            raise TriageError(f"cannot read the `ci` service of {PROFILES}: {exc}") from exc


def _declare(product: Path, copy: Path) -> None:
    """Under quiet and stealth, give *copy* the declaration of *product*'s configuration space
    in place of any the product's own tree holds, which counts for nothing there. An
    unprotected configuration branch loses its `ci` on the way (`fr.config.degraded`), and a
    version-1 file, which has none to lose, is left out: it would choose a CI detection that
    discounts fr's own workflow. What nobody reviewed never lifts the checks."""
    if config_space(product).ref is None:
        return
    for own in (LEGACY_PROFILES, space_rel(PROFILES)):
        (copy / own).unlink(missing_ok=True)
    declared = profiles_config(product)
    if not isinstance(declared, dict):
        raise ServicesError(f"{PROFILES} is not a mapping")
    if is_version_two(declared):
        at = copy / space_rel(PROFILES)
        at.parent.mkdir(parents=True, exist_ok=True)
        at.write_text(yaml.safe_dump(declared), encoding="utf-8")


def ci_is_none(path: Path) -> bool:
    """Whether the repo at *path* declares `ci none` (R4: merge on non-draft alone). Raises
    `ServicesError` on a declaration fr cannot honour. With no `ci` declared (a version-1 file
    has none), on a host fr does not know, the forge is a guess, so a CI file of any forge is
    CI."""
    services = resolve_services(path)
    if services.ci.type != "none":
        return False
    guessed = services.forge.source == "default" and (
        origin_hostname(path) not in DEFAULT_HOST_BACKENDS
    )
    return services.ci.source == "declared" or not (
        guessed and any(ci_config(path, forge) for forge in CI_CONFIG_PATHS)
    )
