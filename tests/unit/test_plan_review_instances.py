"""`fr plan self-review` and gate instances, op environments and probe pointers (spec
2026-11-29-tester-gate-walker R2, R18)."""

from __future__ import annotations

from pathlib import Path

from fr.artifacts.paths import ARTIFACT_ROOT
from fr.parser import parse as parse_plan
from fr.plan_ops import self_review

from tests.unit.test_plan_acceptance_links import _create_plan, _repo

SPEC_REL = f"{ARTIFACT_ROOT}/specs/2026-07-04-toy.md"


def _errors(
    tmp_path: Path,
    *,
    verification: str = "strategy: none\n",
    test_plan: str = "1. walk\n",
    ops: str | None = None,
    probes: str | None = None,
) -> list[str]:
    repo = _repo(tmp_path)
    body = (
        "# Toy\n\n## Verification\n\n" + verification + "\n## Test Plan\n\n" + test_plan + "\n"
        "## Implementation Plans\n\n| Plan | Repo | File | Depends on |\n|--|--|--|--|\n"
    )
    (repo / SPEC_REL).write_text(body)
    plan_dir = _create_plan(repo)
    if ops is not None:
        (plan_dir / "ops.yaml").write_text(ops)
    if probes is not None:
        (plan_dir / "probes.yaml").write_text(probes)
    return [i.message for i in self_review(parse_plan(plan_dir)) if i.severity == "error"]


def test_an_untagged_step_in_a_spec_with_environments_is_an_error(tmp_path: Path) -> None:
    errors = _errors(
        tmp_path,
        verification="strategy: none\nenvironments: staging\n",
        test_plan="1. [tester@staging] a\n2. b\n",
    )
    assert any("Test Plan step 2 has no gate tag" in e for e in errors), errors


def test_a_step_naming_an_undeclared_env_is_an_error(tmp_path: Path) -> None:
    errors = _errors(tmp_path, test_plan="1. [tester@prod] a\n")
    assert any("step 1 names environment 'prod'" in e for e in errors), errors


def test_tagged_steps_over_declared_envs_pass(tmp_path: Path) -> None:
    errors = _errors(
        tmp_path,
        verification="strategy: none\nenvironments: staging\n",
        test_plan="1. [tester@staging] a\n2. [tester] b\n",
    )
    assert not any("Test Plan step" in e for e in errors), errors


def test_an_op_naming_an_undeclared_env_is_an_error(tmp_path: Path) -> None:
    ops = (
        "schema_version: 1\nops:\n  - id: deploy\n    summary: deploy it\n"
        "    phase: post-merge\n    check: 'true'\n    env: prod\n"
    )
    errors = _errors(tmp_path, ops=ops)
    assert any("op `deploy` names environment 'prod'" in e for e in errors), errors


PROBES = "schema_version: 1\nprobes:\n  - id: health\n    run: 'true'\n"


def test_a_probe_pointer_naming_no_declared_probe_is_an_error(tmp_path: Path) -> None:
    errors = _errors(
        tmp_path,
        verification="strategy: none\ngate: tester\n",
        test_plan="1. [tester] (probe: health, ghost) look\n",
        probes=PROBES,
    )
    assert any("`ghost`" in e and "no declared probe" in e for e in errors), errors
    assert not any("`health`" in e for e in errors), errors


def test_a_probe_pointer_without_a_probes_file_is_an_error(tmp_path: Path) -> None:
    errors = _errors(tmp_path, test_plan="1. [tester] (probe: health) look\n")
    assert any("`health`" in e and "no declared probe" in e for e in errors), errors


def test_a_probe_pointer_on_a_devops_step_is_an_error(tmp_path: Path) -> None:
    errors = _errors(tmp_path, test_plan="1. [ops-post] (probe: health) look\n", probes=PROBES)
    assert any("step 1" in e and "ops-post step" in e for e in errors), errors
