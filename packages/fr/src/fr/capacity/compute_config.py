"""`compute.yaml`: the host's CPU budget and the most one command gets (spec
2026-12-batch-compute-admission R2).

Without the file or a key, the budget is three quarters of the host's CPUs, rounded down, at
least 1, and one command gets half the budget, rounded up. The file is apart from `hosts.yaml`,
which an fr from before this feature would refuse with a key it does not know. A file fr cannot
use is an error that grants nothing.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError

from fr.capacity.model import CapacityError
from fr.yamlio import StrictLoader, load_foreign

SCHEMA_VERSION = 1
KEYS = ("schema_version", "budget", "per_command")

CpuCount = Callable[[], int | None]
Positive = Annotated[StrictInt, Field(ge=1)]


class _File(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: StrictInt
    budget: Positive | None = None
    per_command: Positive | None = None


@dataclass(frozen=True)
class Budget:
    """The CPUs all commands share and the most one gets, each with where it comes from;
    *path* is the file that sets both."""

    budget: int
    per_command: int
    budget_source: str
    per_command_source: str
    path: Path


def default_compute_path() -> Path:
    """`compute.yaml` beside `hosts.yaml`: `$XDG_CONFIG_HOME/fr/`, else `~/.config/fr/`."""
    from fr.models import xdg_config_home

    return xdg_config_home() / "fr" / "compute.yaml"


def read_budget(path: Path | None = None, cpus: CpuCount = os.cpu_count) -> Budget:
    """The budget and the share from *path*, the defaults for what it does not say."""
    path = path or default_compute_path()
    found = _load(path)
    if found is not None and found.budget is not None:
        budget, budget_source = found.budget, f"`budget` in {path}"
    else:
        why = f"no {path}" if found is None else f"no `budget` in {path}"
        count = cpus()
        if count:
            budget = max(1, count * 3 // 4)
            budget_source = f"three quarters of the host's {count} CPUs ({why})"
        else:
            budget, budget_source = 1, f"1, as the host's CPU count is unknown ({why})"
    if found is not None and found.per_command is not None:
        if found.per_command > budget:
            raise CapacityError(
                f"{path}: `per_command`: {found.per_command} is above the budget of {budget} "
                f"({budget_source})"
            )
        share, share_source = found.per_command, f"`per_command` in {path}"
    else:
        why = f"no {path}" if found is None else f"no `per_command` in {path}"
        share, share_source = -(-budget // 2), f"half the budget, rounded up ({why})"
    return Budget(budget, share, budget_source, share_source, path)


class _Loader(StrictLoader):
    def duplicate_key(self, node: object, key_node: object, key: object) -> None:  # type: ignore[override]
        raise yaml.YAMLError(f"`{key}` is repeated")


def _load(path: Path) -> _File | None:
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise CapacityError(f"{path}: cannot be read: {exc}") from exc
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CapacityError(f"{path}: not UTF-8 text ({exc.reason})") from exc
    try:
        doc = load_foreign(text, _Loader)
    except yaml.YAMLError as exc:
        raise CapacityError(f"{path}: not valid YAML: {' '.join(str(exc).split())}") from exc
    if not isinstance(doc, dict):
        raise CapacityError(f"{path}: must be a mapping with `schema_version: {SCHEMA_VERSION}`")
    version = doc.get("schema_version")
    if version is None:
        raise CapacityError(f"{path}: `schema_version`: missing (this fr reads {SCHEMA_VERSION})")
    if isinstance(version, int) and not isinstance(version, bool) and version > SCHEMA_VERSION:
        raise CapacityError(
            f"{path}: `schema_version`: {version} is newer than this fr reads "
            f"({SCHEMA_VERSION}); upgrade fr"
        )
    if version != SCHEMA_VERSION or isinstance(version, bool):
        raise CapacityError(f"{path}: `schema_version`: must be {SCHEMA_VERSION}, got {version!r}")
    try:
        return _File.model_validate(doc)
    except ValidationError as exc:
        first = exc.errors()[0]
        key = ".".join(str(p) for p in first["loc"])
        if first["type"] == "extra_forbidden":
            why = f"not a key fr reads ({', '.join(KEYS)})"
        else:
            why = f"must be a whole number of at least 1, got {first['input']!r}"
        raise CapacityError(f"{path}: `{key}`: {why}") from None
