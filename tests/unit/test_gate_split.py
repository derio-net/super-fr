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
ENV_31 = "e" + "x" * 30


def test_the_environment_limit_is_29_so_the_longest_label_fits_50() -> None:
    from fr.gates import env_fits, is_env

    assert len(f"gate:ops-post@{ENV_29}-passed") == 50
    assert env_fits(ENV_29) and not env_fits(ENV_30)
    # read: what fr wrote before R29a (p1-r5)
    assert is_env(ENV_31) and not is_env(ENV_31 + "a")


def test_a_31_character_environment_still_reads_on_a_spec_line_and_an_op() -> None:
    """p1-r5: fr before R29a wrote up to 31 characters, so a frozen, merged spec or ops.yaml
    with one still reads; 32 never did."""
    import pytest
    from fr.ops.model import Op
    from fr.verification.spec_section import SectionError, parse_section
    from pydantic import ValidationError

    text = "# S\n\n## Verification\n\nstrategy: candidate\nenvironments: {}\n"
    section = parse_section(text.format(ENV_31))
    assert section is not None and section.envs == (ENV_31,)
    with pytest.raises(SectionError):
        parse_section(text.format(ENV_31 + "a"))
    base = {"id": "o", "summary": "s", "phase": "post-merge"}
    assert Op.model_validate({**base, "env": ENV_31}).env == ENV_31
    with pytest.raises(ValidationError):
        Op.model_validate({**base, "env": ENV_31 + "a"})


def test_a_30_character_environment_is_refused_where_it_is_written(tmp_path: Path) -> None:
    """R29a: the plan's self-review, the check of a live spec and its ops, refuses an
    environment of 30 characters on the spec's `environments:` line and on an op, naming
    the limit and why; 29 passes."""
    from tests.unit.test_plan_review_instances import _errors

    ops = (
        "schema_version: 1\nops:\n  - id: deploy\n    summary: deploy it\n"
        "    phase: post-merge\n    check: 'true'\n    env: {}\n"
    )
    verification = "strategy: none\nenvironments: {}\n"
    errors = _errors(tmp_path / "a", verification=verification.format(ENV_30),
                     ops=ops.format(ENV_30))  # fmt: skip
    long = [e for e in errors if "29 characters" in e and "50" in e]
    assert len(long) == 2, errors
    errors = _errors(tmp_path / "b", verification=verification.format(ENV_29),
                     ops=ops.format(ENV_29))  # fmt: skip
    assert not [e for e in errors if "29 characters" in e], errors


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


def test_an_old_long_environment_label_reads_and_passes_in_its_own_spelling() -> None:
    """p1-r5: `gate:devops@<30 or 31>` is the `ops-post` instance and its old `-passed`
    passes it; `gate:ops-post@<31>-passed` would not fit 50, so a pass of that hold writes
    the old spelling, the one label that fits, and removes the old hold."""
    from fr.labels import gate_held, held_gates, malformed_gate_labels, passed_gates
    from fr.verification.labels import pass_gate

    old = "dev" + "ops"
    hold = f"gate:{old}@{ENV_31}"
    assert held_gates([hold]) == {f"ops-post@{ENV_31}"} and not malformed_gate_labels([hold])
    assert passed_gates([f"{hold}-passed"]) == {f"ops-post@{ENV_31}"}
    assert not gate_held([hold, f"{hold}-passed"])

    class Forge:
        def __init__(self) -> None:
            self.edits: list[tuple[frozenset[str], frozenset[str]]] = []

        def ensure_labels(self, repo: str, labels: object) -> None:
            pass

        def edit_pr_labels(self, repo: str, pr: int, *, add: frozenset[str],
                           remove: frozenset[str]) -> None:  # fmt: skip
            self.edits.append((add, remove))

    forge = Forge()
    pass_gate(forge, "o/r", 5, f"ops-post@{ENV_31}", why="w", comment=False,  # type: ignore[arg-type]
              labels=[hold], envs=(ENV_31,))  # fmt: skip
    assert forge.edits == [(frozenset({f"{hold}-passed"}), frozenset({hold}))]
    assert len(f"{hold}-passed") <= 50


def test_a_new_label_of_a_30_character_environment_is_never_written() -> None:
    import pytest
    from fr.verification.labels import pass_gate

    with pytest.raises(ValueError, match="29 characters"):
        pass_gate(object(), "o/r", 5, f"ops-post@{ENV_30}", why="w", comment=False,  # type: ignore[arg-type]
                  labels=[f"gate:ops-post@{ENV_30}"], envs=(ENV_30,))  # fmt: skip
