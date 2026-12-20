"""The `run` kind's 12 -> 13 migration: a cursor may record the harness `omp`
(spec 2026-12-15-omp-harness R22).

`Attempt.harness` validates against the live `HARNESSES`, so a cursor that records `omp`
raises in a released fr that does not know it. The kind moves its `current_version` with a
stamp-only hop, so that fr reports "written by a newer fr; upgrade" instead of a validation
error. Phase 1 measured (journal `omp-h10`) that no other persisted kind validates against
`HARNESSES`, so `run` is the only kind that moves.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from fr.artifacts import MIGRATIONS, run_migrations
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import ARTIFACT_KINDS, read_version
from fr.artifacts.validate import validate_artifact
from fr.run.model import RunStateError, current_run_schema_version, parse_run_state

V12 = (
    "schema_version: 12\nrun: r1\nworkflow: fr-goal@1\nbranch: b\n"
    "started: '2026-12-15T00:00:00Z'\ncursor: implement\n"
    "steps:\n"
    "  implement:\n"
    "    state: running\n"
    "    units:\n"
    "      phase/1/implement-phase:\n"
    "        state: done\n"
    "        attempts:\n"
    "        - dispatched: '2026-12-15T00:01:00Z'\n"
    "          agent: a1\n"
    "          agent_type: fr-phase-executor\n"
    "          harness: claude-code\n"
    "          model: claude-opus-5\n"
    "          tier: hard\n"
    "          returned: '2026-12-15T00:30:00Z'\n"
    "          outcome: done\n"
    "fr_version: 9.2.8\n"
)
V13_OMP = V12.replace("schema_version: 12", "schema_version: 13").replace(
    "harness: claude-code", "harness: omp"
)


def _seed(root: Path, text: str) -> Path:
    path = root / ARTIFACT_ROOT / "runs" / "r1.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_the_run_kind_moved_to_thirteen_and_the_model_writes_it() -> None:
    """The first stamp capable of carrying an omp attempt remains round-trippable."""
    import yaml
    from fr.run.legacy_v13 import RunStateV13
    from fr.run.model import dump_run_state

    state = parse_run_state(V13_OMP)
    saved = RunStateV13.model_validate(yaml.safe_load(dump_run_state(state)))
    assert saved.schema_version == 13
    assert saved.model_dump(exclude_none=True) == state.model_dump(exclude_none=True)
    assert current_run_schema_version() == ARTIFACT_KINDS["run"].current_version >= 13


def test_a_cursor_whose_attempt_records_omp_reads_under_the_live_model() -> None:
    state = parse_run_state(V13_OMP)
    (attempt,) = state.steps["implement"].units["phase/1/implement-phase"].attempts
    assert attempt.harness == "omp"
    assert state.schema_version == 13


def test_a_harness_outside_the_closed_set_is_still_refused() -> None:
    with pytest.raises(RunStateError):
        parse_run_state(V13_OMP.replace("harness: omp", "harness: pi"))


def test_the_hop_is_registered_stamp_only_from_twelve_to_thirteen() -> None:
    chain = MIGRATIONS.chain("run", 12)
    assert (chain[0].from_version, chain[0].to_version) == (12, 13)
    assert "stamp only" in chain[0].description


def test_a_v12_cursor_is_stamped_thirteen_and_its_body_is_untouched() -> None:
    """Exercise the historical hop independently of the hops after it."""
    from fr.artifacts.runner import MigrationRegistry, migrate_text

    registry = MigrationRegistry(
        kinds={"run": dataclasses.replace(ARTIFACT_KINDS["run"], current_version=13)}
    )
    registry.register(MIGRATIONS.chain("run", 12)[0])
    migrated = migrate_text("run", V12, registry=registry)
    assert migrated == V12.replace("schema_version: 12", "schema_version: 13")


def test_a_v12_cursor_is_stamped_current_and_its_body_is_untouched(tmp_path: Path) -> None:
    cursor = _seed(tmp_path, V12)

    report = run_migrations(tmp_path, dry_run=False)

    assert report.failed == (), report.failed
    assert read_version("run", cursor) == current_run_schema_version()
    assert cursor.read_text() == V12.replace(
        "schema_version: 12", f"schema_version: {current_run_schema_version()}"
    )


def test_a_cursor_that_does_not_read_as_v12_is_refused_byte_identical(tmp_path: Path) -> None:
    broken = V12 + "nonsense_key: 1\n"
    cursor = _seed(tmp_path, broken)

    report = run_migrations(tmp_path, dry_run=False)

    assert [f.path for f in report.failed] == [cursor]
    assert "version-12" in report.failed[0].error
    assert cursor.read_bytes() == broken.encode()


def test_a_body_already_wholly_v13_lets_the_runner_finish_the_stamp(tmp_path: Path) -> None:
    """The crash window: the body names omp, the stamp still says 12."""
    cursor = _seed(tmp_path, V13_OMP.replace("schema_version: 13", "schema_version: 12"))

    report = run_migrations(tmp_path, dry_run=False)

    assert report.failed == (), report.failed
    assert read_version("run", cursor) == current_run_schema_version()
    assert cursor.read_text() == V13_OMP.replace(
        "schema_version: 13", f"schema_version: {current_run_schema_version()}"
    )


def test_an_fr_that_knows_only_twelve_reports_a_newer_fr_for_an_omp_cursor(
    tmp_path: Path,
) -> None:
    """Validated with the stamp check alone: the older fr never reaches the harness field."""
    cursor = _seed(tmp_path, V13_OMP)
    older = dataclasses.replace(ARTIFACT_KINDS["run"], current_version=12)

    (issue,) = validate_artifact(older, cursor)

    assert "version 13" in issue.message and "only understands up to version 12" in issue.message
    assert "upgrade fr" in issue.message
