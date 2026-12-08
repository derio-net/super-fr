"""No triage export PR (spec 2026-12-03-metadata-off-product-branch R16).

A scope's durable state is its `fr-triage/<scope-id>` branch alone: the driver plans no
export entry and opens no export PR, `.fr/triage.yaml` has no `export:` key, and nothing
the engine reads lives under `docs/triage/`. A recorded `export` event is still read.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest
import yaml
from fr.triage.batch_drive import Snapshot
from fr.triage.model import Judgements, TriageConfig
from pydantic import ValidationError

pytestmark = pytest.mark.own_artifacts

SRC = Path(__file__).parents[2] / "packages/fr/src/fr"


def test_the_export_planning_and_execution_modules_are_gone() -> None:
    for name in ("fr.triage.batch_drive_export", "fr.triage.wave_driver_export"):
        assert importlib.util.find_spec(name) is None, name


def test_the_snapshot_carries_nothing_an_export_needs() -> None:
    fields = set(Snapshot.__dataclass_fields__)
    assert not {f for f in fields if f.startswith("export")}


def test_the_pure_pass_has_no_export_action_kind() -> None:
    from fr.triage import batch_drive_types as types

    text = Path(types.__file__).read_text()
    assert not re.search(r'"export(-[a-z]+)?"', text.replace('"export",\n    "archive"', ""))


def test_export_path_is_refused_naming_the_one_durable_home() -> None:
    with pytest.raises(ValidationError, match=r"fr-triage/<scope-id>"):
        TriageConfig.model_validate(yaml.safe_load("export:\n  path: docs/triage\n"))


def test_a_config_without_the_key_is_unchanged() -> None:
    assert TriageConfig.model_validate({}).export is None


def test_an_old_export_event_is_still_read() -> None:
    got = Judgements.model_validate(
        {
            "schema": 4,
            "exports": [{"wave": "3", "repo": "example-org/widgets", "at": "2026-10-05T12:00:00Z"}],
        }
    )
    assert got.exports[0].wave == "3"


def test_nothing_the_engine_ships_reads_docs_triage() -> None:
    """The architecture and origins pages render from the scope's state directory."""
    offenders = [
        str(p.relative_to(SRC))
        for p in SRC.rglob("*.py")
        if "docs/triage" in p.read_text(encoding="utf-8")
    ]
    assert offenders == []
