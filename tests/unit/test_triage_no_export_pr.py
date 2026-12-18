"""No triage export PR (spec 2026-12-03-metadata-off-product-branch R16).

A scope's durable state is its `fr-triage/<scope-id>` branch alone: the driver plans no
export entry and opens no export PR, `.fr/triage.yaml` has no `export:` key, and nothing
the engine reads lives under `docs/triage/`. A recorded `export` event is still read.
"""

from __future__ import annotations

import importlib.util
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
    from typing import get_args

    from fr.triage.batch_drive_types import ActionKind, Admitted

    assert not [k for k in get_args(ActionKind) if "export" in k]
    assert "kind" not in Admitted.__dataclass_fields__  # gates-and-queue R29: operator only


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


def test_a_facts_file_collected_before_the_upgrade_still_loads(tmp_path: Path) -> None:
    """p6-r8: a `config.export` a former collect recorded is dropped on the facts read path;
    the refusal stays for `.fr/triage.yaml` itself."""
    import json

    from fr.triage.model import load_facts

    from tests.unit.triage_board_fixtures import facts

    data = facts([]).to_json()
    data["config"] = {"example-org/widgets": {"export": {"path": "docs/triage"}}}
    path = tmp_path / "facts.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    loaded = load_facts(path)
    assert loaded.config["example-org/widgets"].export is None


def test_the_architecture_page_renders_from_the_state_directory_alone(tmp_path: Path) -> None:
    """R16: the pages render from the scope's state directory; no exported copy is read.
    (The origins page reads the same directory through the same `--dir`; its own render
    tests in test_triage_page_writers pin that.)"""
    import yaml
    from fr.cli import app
    from typer.testing import CliRunner

    from tests.unit.test_triage_architecture import SCOPE, SUBSYSTEMS, _state

    state = _state(tmp_path)
    (state / "subsystems.yaml").write_text(yaml.safe_dump(SUBSYSTEMS), encoding="utf-8")
    bare = tmp_path / "plain"
    bare.mkdir()
    result = CliRunner().invoke(
        app,
        ["triage", "architecture", "render", "--repo", SCOPE, "--dir", str(state),
         "--checkout", str(bare)],
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    assert (state / "architecture.html").exists()
    assert not (bare / "docs").exists()
