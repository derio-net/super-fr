"""`compute.yaml`: the host's CPU budget and the most one command gets (spec
2026-12-batch-compute-admission R2).

Without the file or a key, the budget is three quarters of the host's CPUs, rounded down, at
least 1, and one command gets half the budget, rounded up. The file is apart from `hosts.yaml`,
which an fr from before this feature would refuse with a key it does not know; both have one
strict reader. A file fr cannot use is an error that grants nothing.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from fr.capacity.model import CapacityError
from fr.stations.model import parse_versioned

SCHEMA_VERSION = 1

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


def _load(path: Path) -> _File | None:
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise CapacityError(f"{path}: cannot be read: {exc}") from exc
    try:
        return parse_versioned(_File, data, str(path), SCHEMA_VERSION, CapacityError)
    except ValueError as exc:  # a number too long to print
        raise CapacityError(f"{path}: {exc}") from exc
