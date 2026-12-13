"""The `feature` artifact kind: `feature.yaml`, a feature's own record (spec
2026-12-12-fr-branch-layout R4, section A).

The file is input from whoever can push to the placement branch: a closed-world model, a
strict loader, and every branch, sha and path judged before anything uses it.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.artifacts.feature_kind import FeatureFileError, parse_feature, render_feature
from fr.artifacts.registry import artifact_kind

A, B = "a" * 40, "b" * 40
ROOT = paths.ARTIFACT_ROOT
FULL = f"""\
fr_schema: 1
branch: feat/quiet-cutover
fork: alice
base: {A}
heads: [{B}]
spec: 2026-12-quiet-cutover
formerly:
  features: [feat__quiet-cutover, moved__2026-12-09-quiet-cutover]
  spec: 2026-12-09-quiet-cutover
  plans: {{cutover: 2026-12-07-cutover}}
  runs: {{cutover: 2026-12-07-cutover}}
  debug: {{clobber: 2026-07-23-marketplace-config-clobber}}
  paths: {{{ROOT}/notes/x.md: evidence/x.md}}
  acceptance_merged: {A}
  merge_records:
    - {{base: {A}, heads: [{B}], branch: feat/other}}
"""


def test_the_kind_is_registered_at_version_one_with_a_validator() -> None:
    kind = artifact_kind("feature")
    assert kind.current_version == 1
    assert kind.validate.__name__ == "validate_feature"
    assert not kind.retired


def test_a_full_file_parses_and_renders_back_to_the_same_data() -> None:
    parsed = parse_feature(FULL)
    assert parsed.branch == "feat/quiet-cutover" and parsed.fork == "alice"
    assert parsed.base == A and list(parsed.heads) == [B]
    assert parsed.spec == "2026-12-quiet-cutover"
    assert parsed.formerly is not None
    assert parsed.formerly.features == ["feat__quiet-cutover", "moved__2026-12-09-quiet-cutover"]
    assert parsed.formerly.plans == {"cutover": "2026-12-07-cutover"}
    assert parsed.formerly.acceptance_merged == A
    assert parse_feature(render_feature(parsed)) == parsed


def test_a_spec_nobody_started_has_no_branch() -> None:
    parsed = parse_feature("fr_schema: 1\n")
    assert parsed.branch is None and parsed.base is None and list(parsed.heads) == []


@pytest.mark.parametrize(
    ("text", "field"),
    [
        ("fr_schema: 1\nsurprise: 1\n", "surprise"),
        ("fr_schema: 1\nformerly:\n  surprise: 1\n", "formerly.surprise"),
        ("fr_schema: 1\nbranch: feat/../x\n", "branch"),
        ("fr_schema: 1\nbranch: -x\n", "branch"),
        ("fr_schema: 1\nbranch: 12\n", "branch"),
        ("fr_schema: 1\nfork: a/b\n", "fork"),
        (f"fr_schema: 1\nbase: {A[:12]}\n", "base"),
        (f"fr_schema: 1\nheads: [{A}, zz]\n", "heads[1]"),
        (f"fr_schema: 1\nheads: [{A}, {A}]\n", "heads"),
        ("fr_schema: 1\nspec: a/b\n", "spec"),
        ("fr_schema: 1\nformerly:\n  features: [a/b]\n", "formerly.features[0]"),
        ("fr_schema: 1\nformerly:\n  plans: {p: ../x}\n", "formerly.plans.p"),
        ("fr_schema: 1\nformerly:\n  paths: {x: ../y}\n", "formerly.paths.x"),
        ("fr_schema: 1\nformerly:\n  paths: {../x: y}\n", "formerly.paths"),
        ("fr_schema: 1\nformerly:\n  acceptance_merged: abc\n", "formerly.acceptance_merged"),
        ("fr_schema: 2\n", "fr_schema"),
        ("- a\n- b\n", "top level"),
        ("", "empty"),
    ],
)
def test_a_bad_file_is_refused_naming_its_field(text: str, field: str) -> None:
    with pytest.raises(FeatureFileError) as raised:
        parse_feature(text, "features/2026-12/x/feature.yaml")
    assert field in str(raised.value)
    assert "features/2026-12/x/feature.yaml" in str(raised.value)


def test_a_repeated_key_is_refused_and_not_resolved_silently() -> None:
    with pytest.raises(FeatureFileError, match="duplicate key"):
        parse_feature(f"fr_schema: 1\nbranch: feat/a\nbranch: feat/b\nbase: {A}\n")


def test_the_validator_names_each_problem(tmp_path: Path) -> None:
    where = tmp_path / "features/2026-12/x/feature.yaml"
    where.parent.mkdir(parents=True)
    where.write_text(f"fr_schema: 1\nbranch: feat/../x\nheads: [{A}, nope]\nextra: 1\n")
    problems = artifact_kind("feature").validate(where)
    assert any("branch" in p for p in problems)
    assert any("heads[1]" in p for p in problems)
    assert any("extra" in p for p in problems)
    where.write_text(FULL)
    assert artifact_kind("feature").validate(where) == []


def test_the_validator_wants_the_file_where_a_feature_is(tmp_path: Path) -> None:
    where = tmp_path / "features/x/feature.yaml"
    where.parent.mkdir(parents=True)
    where.write_text("fr_schema: 1\n")
    assert any("<YYYY-MM>" in p for p in artifact_kind("feature").validate(where))
