"""The clean layout of the placement branch (spec 2026-12-12-fr-branch-layout R1-R5, R8-R10).

Placeholder grown in the next commit: `location_problems` is what `validate_feature` asks.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Final

from fr.artifacts import paths
from fr.artifacts.layout import FEATURE_FILE

MONTH: Final = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])")


def location_problems(path: Path) -> list[str]:
    """What is wrong with where the file *path* is: a `feature.yaml` sits in a feature's own
    directory, `<features>/<YYYY-MM>/<name>/`."""
    parts = Path(path).parts
    if (
        len(parts) >= 4
        and parts[-1] == FEATURE_FILE
        and parts[-4] == paths.FEATURES_DIR
        and MONTH.fullmatch(parts[-3])
    ):
        return []
    return [
        f"{FEATURE_FILE} belongs in a feature's own directory, "
        f"{paths.FEATURES_DIR}/<YYYY-MM>/<name>/"
    ]
