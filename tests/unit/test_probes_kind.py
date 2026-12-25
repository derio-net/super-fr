"""The `probes` artifact kind, born at 1 (spec 2026-11-29-tester-gate-walker R18)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts import MIGRATIONS
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import ARTIFACT_KINDS, artifact_kind
from fr.artifacts.validate import validate_artifact


def _probes(tmp_path: Path, text: str) -> Path:
    path = tmp_path / f"{ARTIFACT_ROOT}/plans/p/probes.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_the_probes_kind_is_registered_at_one() -> None:
    kind = ARTIFACT_KINDS["probes"]
    assert kind.current_version == 1
    assert tuple(MIGRATIONS.chain("probes", 1)) == ()


def test_the_validator_accepts_run_and_a_snapshot_compare_pair(tmp_path: Path) -> None:
    path = _probes(
        tmp_path,
        "schema_version: 1\nprobes:\n"
        "  - id: deployed\n    run: curl -fsS http://example.com/health\n"
        "  - id: printed\n    since: true\n    timeout: 30\n    run: ./check --since x\n"
        "  - id: history\n    snapshot: curl -fsS http://example.com/l\n"
        '    compare: ./check-history --before "$FR_SNAPSHOT"\n'
        "  - id: all\n    run: a\n    snapshot: b\n    compare: c\n",
    )
    assert validate_artifact(artifact_kind("probes"), path) == ()


def test_the_validator_refuses_compare_without_snapshot_a_duplicate_id_and_an_unknown_key(
    tmp_path: Path,
) -> None:
    kind = artifact_kind("probes")
    cases = {
        "compare": "schema_version: 1\nprobes:\n  - id: a\n    compare: x\n",
        "snapshot": "schema_version: 1\nprobes:\n  - id: a\n    run: y\n    snapshot: x\n",
        "nothing": "schema_version: 1\nprobes:\n  - id: a\n",
        "twice": "schema_version: 1\nprobes:\n  - {id: a, run: x}\n  - {id: a, run: y}\n",
        "unknown": "schema_version: 1\nprobes:\n  - {id: a, run: x, check: y}\n",
    }
    for name, text in cases.items():
        path = _probes(tmp_path, text)
        problems = validate_artifact(kind, path)
        assert problems, name
    assert any(
        "twice" in p.message for p in validate_artifact(kind, _probes(tmp_path, cases["twice"]))
    )
    assert any(
        "check" in p.message for p in validate_artifact(kind, _probes(tmp_path, cases["unknown"]))
    )


def test_load_probes_reports_bad_yaml_as_a_value_error(tmp_path) -> None:
    """Review p1-r2: a malformed probes.yaml is a ValueError, never a YAMLError."""
    import pytest
    from fr.tester.probes_model import PROBES_FILE, load_probes

    (tmp_path / PROBES_FILE).write_text("probes: [\n")
    with pytest.raises(ValueError):
        load_probes(tmp_path)
    (tmp_path / PROBES_FILE).write_text("schema_version: 1\nschema_version: 1\nprobes: []\n")
    with pytest.raises(ValueError):
        load_probes(tmp_path)


def test_probe_fields_are_strict() -> None:
    """Review p1-r5: no lax coercion of `since` or `timeout`."""
    import pytest
    from fr.tester.probes_model import Probe
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Probe.model_validate({"id": "p", "run": "true", "since": "yes"})
    with pytest.raises(ValidationError):
        Probe.model_validate({"id": "p", "run": "true", "timeout": True})
    assert Probe.model_validate({"id": "p", "run": "true", "timeout": 5}).timeout == 5


@pytest.mark.parametrize("dangling", [False, True])
def test_a_probes_file_that_is_a_link_is_refused(tmp_path: Path, dangling: bool) -> None:
    """gh#1829: the plan is input, so its probes are never read from somewhere else."""
    from fr.tester.probes_model import load_probes

    (tmp_path / "plan").mkdir()
    if not dangling:
        (tmp_path / "outside.yaml").write_text("schema_version: 1\nprobes: []\n")
    (tmp_path / "plan/probes.yaml").symlink_to(tmp_path / "outside.yaml")
    with pytest.raises(ValueError, match="is a link"):
        load_probes(tmp_path / "plan")
