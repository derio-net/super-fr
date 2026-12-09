"""The `ops` kind's 2 -> 3 hop: `env:` on a post-merge op (spec
2026-11-29-tester-gate-walker R2, Artifact versions). Stamp-only: every version-2 file is
a valid version-3 file; a version-2 file carrying `env:` is refused byte-identical."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fr.artifacts import MIGRATIONS, run_migrations
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.artifacts.registry import ARTIFACT_KINDS, PRE_FRAMEWORK_VERSION, artifact_kind
from fr.artifacts.validate import validate_artifact

V1 = (
    "schema_version: 1\n"
    "# a comment the operator wrote\n"
    "ops:\n"
    "  - {id: a, summary: s, phase: post-merge, check: 'true'}\n"
)


def _repo(tmp_path: Path, text: str) -> Path:
    repo = tmp_path / "repo"
    path = repo / f"{ARTIFACT_ROOT}/plans/p/ops.yaml"
    path.parent.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    path.write_text(text)
    return path


def test_the_ops_chain_reaches_three_hop_by_hop() -> None:
    assert ARTIFACT_KINDS["ops"].current_version == 3
    chain = MIGRATIONS.chain("ops", PRE_FRAMEWORK_VERSION)
    assert [(s.from_version, s.to_version) for s in chain] == [(1, 2), (2, 3)]


def test_a_v1_ops_yaml_migrates_one_to_two_to_three_stamp_only(tmp_path: Path) -> None:
    path = _repo(tmp_path, V1)
    report = run_migrations(path.parents[4], dry_run=False)
    assert report.ok, report.failed
    assert path.read_text() == V1.replace("schema_version: 1", "schema_version: 3", 1)


def test_a_v2_file_carrying_env_is_refused_byte_identical(tmp_path: Path) -> None:
    text = (
        "schema_version: 2\nops:\n"
        "  - {id: a, summary: s, phase: post-merge, check: 'true', env: prod}\n"
    )
    path = _repo(tmp_path, text)
    report = run_migrations(path.parents[4], dry_run=False)
    assert report.failed
    assert path.read_text() == text


def test_env_needs_a_version_three_stamp(tmp_path: Path) -> None:
    body = "ops:\n  - {id: a, summary: s, phase: post-merge, check: 'true', env: prod}\n"
    old = _repo(tmp_path, "schema_version: 2\n" + body)
    problems = artifact_kind("ops").validate(old)  # the structure check, stamp aside
    assert any("`env:` needs `schema_version: 3`" in p for p in problems), problems
    old.write_text("schema_version: 3\n" + body)
    assert validate_artifact(artifact_kind("ops"), old) == ()
