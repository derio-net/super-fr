"""Run 14 -> 15: a held review's ticket may record fix checks (spec
2026-12-batch-review-convergence R18).

Stamp-only. `Transition.event` gained `fix-check`, `fix-checked` and `fix-unread`, and a ticket
`extra_round` and `journaled`; no stored
value changes its meaning, so a version-14 body needs no change. The stamp makes a released
fr that does not know the events say "written by a newer fr; upgrade" instead of a validation
error. The seal of a held ticket does not cover the stamp (`fr.run.tickets.cursor_digest`), so
a review held across this hop still returns.
"""

from pathlib import Path

import yaml
from pydantic import ValidationError

from fr.artifacts.run_cursor import UnreadableRunCursorError
from fr.artifacts.runner import MIGRATIONS, SchemaMigration


def check_source(path: Path) -> None:
    from fr.run.legacy_v14 import RunStateV14

    try:
        RunStateV14.model_validate(yaml.safe_load(path.read_text()))
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise UnreadableRunCursorError(
            f"{path}: not a readable version-14 run cursor; left unchanged ({exc})"
        ) from exc


MIGRATIONS.register(
    SchemaMigration(
        kind="run",
        from_version=14,
        to_version=15,
        fn=check_source,
        description="run cursor: a held review's ticket may record fix checks; stamp only",
    )
)
