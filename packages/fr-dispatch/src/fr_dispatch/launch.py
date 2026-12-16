"""Shared launch-model validation for dispatch and optional session operations."""

import re


def validate_model(harness: str, model: str) -> None:
    """Refuse a malformed OpenCode or omp selection before any launch/preparation side effect."""
    if harness in ("opencode", "omp") and not re.fullmatch(r"[^/\s]+/[^\s]+", model):
        name = "OpenCode" if harness == "opencode" else "omp"
        raise ValueError(f"{name} requires an explicit provider/model")
