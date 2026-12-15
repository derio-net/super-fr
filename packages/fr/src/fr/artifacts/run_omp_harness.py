"""Run 12 -> 13: `Attempt.harness` may name `omp` (spec 2026-12-15-omp-harness R22).

Stamp-only. The closed harness set grew by one member; no field moved and none was removed,
so an old cursor needs no body change. The stamp is what makes a released fr that does not
know `omp` say "written by a newer fr; upgrade" for a cursor that records it, instead of a
validation error on `Attempt.harness`.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from fr.artifacts.run_cursor import UnreadableRunCursorError
from fr.artifacts.runner import MIGRATIONS, SchemaMigration


def refuse_unreadable_v12_cursor(path: Path) -> None:
    from fr.artifacts.run_usage_split import _already_v12

    try:
        text = path.read_text()
        readable = _already_v12(text, yaml.safe_load(text))
    except OSError, yaml.YAMLError:
        readable = False
    if not readable:
        raise UnreadableRunCursorError(
            f"{path}: not a readable version-12 run cursor; "
            "left unchanged, not stamped as version 13"
        )


MIGRATIONS.register(
    SchemaMigration(
        kind="run",
        from_version=12,
        to_version=13,
        fn=refuse_unreadable_v12_cursor,
        description="run cursor: Attempt.harness may name omp; stamp only",
    )
)
