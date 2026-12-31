"""The stamp-only hops for the rows an op proves (spec 2026-12-batch-premerge-ops-coverage,
Artifact versions): `ops` 3 -> 4, `followup` 1 -> 2 and `record` 15 -> 16. Each moves the
stamp only, and refuses, byte-identical, a file that already carries the new key under the old
stamp."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts import MIGRATIONS, run_migrations
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import ARTIFACT_KINDS, PRE_FRAMEWORK_VERSION, artifact_kind
from fr.artifacts.validate import validate_artifact

V3 = (
    "schema_version: 3\n"
    "# a comment the operator wrote\n"
    "ops:\n"
    "  - {id: a, summary: s, phase: pre-merge, check: proof}\n"
)


def _repo(tmp_path: Path, text: str) -> Path:
    repo = tmp_path / "repo"
    path = repo / f"{ARTIFACT_ROOT}/plans/p/ops.yaml"
    path.parent.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    path.write_text(text)
    return path


def test_the_ops_chain_reaches_four_hop_by_hop() -> None:
    assert ARTIFACT_KINDS["ops"].current_version == 4
    chain = MIGRATIONS.chain("ops", PRE_FRAMEWORK_VERSION)
    assert [(s.from_version, s.to_version) for s in chain] == [(1, 2), (2, 3), (3, 4)]


def test_the_followup_and_record_chains_end_one_further() -> None:
    assert ARTIFACT_KINDS["followup"].current_version == 2
    assert [(s.from_version, s.to_version) for s in MIGRATIONS.chain("followup", 1)] == [(1, 2)]
    assert ARTIFACT_KINDS["record"].current_version == 16
    assert [(s.from_version, s.to_version) for s in MIGRATIONS.chain("record", 15)] == [(15, 16)]


def test_a_v3_ops_yaml_migrates_to_four_stamp_only(tmp_path: Path) -> None:
    path = _repo(tmp_path, V3)
    report = run_migrations(path.parents[4], dry_run=False)
    assert report.ok, report.failed
    assert path.read_text() == V3.replace("schema_version: 3", "schema_version: 4", 1)


@pytest.mark.parametrize(
    "extra",
    [
        "  - {id: b, summary: s, phase: pre-merge, check: proof, rows: [x]}\n",
        "rows_without_op: {x: no walk}\n",
    ],
)
def test_a_v3_file_carrying_a_new_key_is_refused_byte_identical(tmp_path: Path, extra: str) -> None:
    text = V3 + extra
    path = _repo(tmp_path, text)
    report = run_migrations(path.parents[4], dry_run=False)
    assert report.failed
    assert path.read_text() == text


def test_the_new_ops_keys_need_a_version_four_stamp(tmp_path: Path) -> None:
    body = "ops:\n  - {id: a, summary: s, phase: pre-merge, check: proof, rows: [x]}\n"
    old = _repo(tmp_path, "schema_version: 3\n" + body)
    problems = artifact_kind("ops").validate(old)
    assert any("`rows:` needs `schema_version: 4`" in p for p in problems), problems
    old.write_text("schema_version: 3\nrows_without_op: {x: r}\n")
    problems = artifact_kind("ops").validate(old)
    assert any("`rows_without_op:` needs `schema_version: 4`" in p for p in problems), problems
    old.write_text("schema_version: 4\n" + body)
    assert validate_artifact(artifact_kind("ops"), old) == ()


FOLLOWUP_V1 = "schema_version: 1\nops:\n- id: a\n  summary: s\n  phase: pre-merge\n  check: proof\n"


def test_the_followup_hop_moves_the_stamp_and_refuses_a_new_key(tmp_path: Path) -> None:
    (hop,) = MIGRATIONS.chain("followup", 1)
    plain = tmp_path / "r.followup.yml"
    plain.write_text(FOLLOWUP_V1)
    hop.fn(plain)  # nothing raised, nothing written: the runner writes the stamp
    assert plain.read_text() == FOLLOWUP_V1
    for extra in ("  rows: [x]\n", "rows_without_op: {x: r}\n"):
        carrying = tmp_path / "s.followup.yml"
        carrying.write_text(FOLLOWUP_V1 + extra)
        with pytest.raises(ValueError, match="schema"):
            hop.fn(carrying)
        assert carrying.read_text() == FOLLOWUP_V1 + extra


def test_the_followup_is_pinned_at_version_one() -> None:
    from fr.artifacts.registry import as_pinned

    kind = ARTIFACT_KINDS["followup"]
    assert kind.pinned_at == 1
    v2 = FOLLOWUP_V1.replace("schema_version: 1", "schema_version: 2", 1)
    assert as_pinned("followup", "r.followup.yml", v2) == FOLLOWUP_V1


def test_the_record_hop_refuses_a_followup_carrying_a_new_key(tmp_path: Path) -> None:
    import yaml
    from fr.artifacts.record_questions import UnreadableRecordError

    (hop,) = MIGRATIONS.chain("record", 15)
    base = {
        "schema_version": 15,
        "run": "r",
        "step": "debug",
        "outcome": "done",
        "followup": {
            "schema_version": 1,
            "ops": [{"id": "a", "summary": "s", "phase": "pre-merge", "check": "proof"}],
        },
    }
    plain = tmp_path / "debug.yaml"
    plain.write_text(yaml.safe_dump(base))
    hop.fn(plain)
    base["followup"]["ops"][0]["rows"] = ["x"]  # type: ignore[index]
    carrying = tmp_path / "debug2.yaml"
    carrying.write_text(text := yaml.safe_dump(base))
    with pytest.raises(UnreadableRecordError, match="rows"):
        hop.fn(carrying)
    assert carrying.read_text() == text
