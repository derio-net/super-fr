"""Run 13 -> 14: additive solo controls, handoff and reshape history."""

from pathlib import Path

import yaml
from pydantic import ValidationError

from fr.artifacts.run_cursor import UnreadableRunCursorError
from fr.artifacts.runner import MIGRATIONS, SchemaMigration


def check_source(path: Path) -> None:
    from fr.run.legacy_v13 import RunStateV13

    try:
        RunStateV13.model_validate(yaml.safe_load(path.read_text()))
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise UnreadableRunCursorError(
            f"{path}: not a readable version-13 run cursor; left unchanged ({exc})"
        ) from exc


MIGRATIONS.register(
    SchemaMigration(
        kind="run",
        from_version=13,
        to_version=14,
        fn=check_source,
        description="run cursor: optional solo stops, handoff and reshape history; stamp only",
    )
)
