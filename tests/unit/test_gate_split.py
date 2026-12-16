"""The devops gate is two gates (spec 2026-12-09-gates-and-queue R29a).

`ops-pre` holds the merge and comes from the plan's pre-merge ops alone; `ops-post` is a
post-merge gate, per environment, from its post-merge ops. A plan with only a post-merge
op is therefore not held before its merge.
"""

from __future__ import annotations

from pathlib import Path

from fr.artifacts.paths import ARTIFACT_ROOT
from fr.labels import pre_merge_held
from fr.ops.load import plan_op_promotion
from fr.verification.labels import desired_labels

from tests.fixture_loader import copy_fixture_tree

FIXTURES = Path(__file__).parent / "fixtures" / "ops"
PLAN = Path(f"{ARTIFACT_ROOT}/plans/p")

POST_ONLY = """\
schema_version: 1
ops:
  - id: rotate
    summary: Rotate the token
    phase: post-merge
  - id: deploy-prod
    summary: Deploy to prod
    phase: post-merge
    env: prod
"""


def _repo(tmp_path: Path, ops_yaml: str | None = None) -> Path:
    root = tmp_path / "repo"
    copy_fixture_tree(FIXTURES / "yaml-only", root)
    if ops_yaml is not None:
        (root / PLAN / "ops.yaml").write_text(ops_yaml)
    return root


def _held_before_merge(instances: frozenset[str]) -> frozenset[str]:
    names = [d.name for d in desired_labels(frozenset({"none"}), instances)]
    return pre_merge_held(names)


def test_a_plan_with_only_a_post_merge_op_carries_ops_post_and_no_ops_pre(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path, POST_ONLY)
    instances, unknown = plan_op_promotion(root, root / PLAN)
    assert (instances, unknown) == (frozenset({"ops-post", "ops-post@prod"}), False)
    assert _held_before_merge(instances) == frozenset()


def test_a_plan_with_a_pre_merge_op_carries_ops_pre(tmp_path: Path) -> None:
    root = _repo(tmp_path)  # create-key is pre-merge, rotate post-merge
    instances, unknown = plan_op_promotion(root, root / PLAN)
    assert (instances, unknown) == (frozenset({"ops-pre", "ops-post"}), False)
    assert _held_before_merge(instances) == frozenset({"ops-pre"})
    names = {d.name for d in desired_labels(frozenset({"none"}), instances)}
    assert {"gate:ops-pre", "gate:ops-post"} <= names


def test_a_plan_with_only_a_pre_merge_op_carries_no_ops_post(tmp_path: Path) -> None:
    pre_only = POST_ONLY.replace("post-merge\n  - id", "pre-merge\n  - id").split(
        "  - id: deploy-prod"
    )[0]
    root = _repo(tmp_path, pre_only)
    assert plan_op_promotion(root, root / PLAN) == (frozenset({"ops-pre"}), False)


def test_a_plan_whose_ops_cannot_be_read_carries_both(tmp_path: Path) -> None:
    root = _repo(tmp_path, "ops: [not, a, mapping\n")
    instances, unknown = plan_op_promotion(root, root / PLAN)
    assert (instances, unknown) == (frozenset({"ops-pre", "ops-post"}), True)
    assert _held_before_merge(instances) == frozenset({"ops-pre"})


# --- the environment limit (R29a) ----------------------------------------------------

ENV_29 = "e" + "x" * 28
ENV_30 = "e" + "x" * 29


def test_the_environment_limit_is_29_so_the_longest_label_fits_50() -> None:
    from fr.gates import is_env

    assert len(f"gate:ops-post@{ENV_29}-passed") == 50
    assert is_env(ENV_29) and not is_env(ENV_30)


def test_a_30_character_environment_is_refused_on_a_spec_line() -> None:
    import pytest
    from fr.verification.spec_section import SectionError, parse_section

    text = "# S\n\n## Verification\n\nstrategy: candidate\nenvironments: {}\n"
    assert parse_section(text.format(ENV_29)) is not None
    with pytest.raises(SectionError, match=r"29 characters.*50"):
        parse_section(text.format(ENV_30))


def test_a_30_character_environment_is_refused_on_an_op() -> None:
    import pytest
    from fr.ops.model import Op
    from pydantic import ValidationError

    base = {"id": "o", "summary": "s", "phase": "post-merge"}
    assert Op.model_validate({**base, "env": ENV_29}).env == ENV_29
    with pytest.raises(ValidationError, match=r"29 characters.*50"):
        Op.model_validate({**base, "env": ENV_30})


def test_a_30_character_environment_is_refused_by_gate_pass(
    tmp_path: Path, monkeypatch: object
) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    monkeypatch.chdir(tmp_path)  # type: ignore[attr-defined]

    res = CliRunner().invoke(
        app,
        [
            "gate",
            "pass",
            "--repo",
            "o/r",
            "--pr",
            "5",
            "--notes",
            "n",
            "--gate",
            f"tester@{ENV_30}",
        ],
    )
    assert res.exit_code == 2, res.output
    assert "29 characters" in res.output and "50" in res.output
