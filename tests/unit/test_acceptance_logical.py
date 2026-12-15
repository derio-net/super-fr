"""Logical references (spec 2026-11-04-repo-feature-settings R18, interim repo-only resolution)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.acceptance.logical import (
    LOGICAL_KINDS,
    LogicalRef,
    is_logical,
    parse_logical,
    resolution_problem,
    resolve_logical,
    to_logical,
)
from fr.acceptance.model import AcceptanceError, Row
from fr.artifacts.paths import ARTIFACT_ROOT

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import _home

__all__ = ["_home", "clean_quiet"]

SLUG = "2026-07-04-acceptance-matrix"


def _touch(root: Path, rel: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("x\n")


def test_the_logical_kinds_are_spec_plan_and_epic() -> None:
    assert LOGICAL_KINDS == ("spec", "plan", "epic")


def test_spec_and_plan_refs_parse() -> None:
    assert parse_logical(f"spec:{SLUG}#R3") == LogicalRef("spec", SLUG, "R3")
    assert parse_logical(f"plan:{SLUG}") == LogicalRef("plan", SLUG, "")
    assert is_logical(f"spec:{SLUG}#R3") and is_logical(f"plan:{SLUG}")


@pytest.mark.parametrize("ref", ["spec:", "spec:a/b#R1", "plan:x#", "spec:#R1"])
def test_a_malformed_logical_ref_is_refused(ref: str) -> None:
    with pytest.raises(AcceptanceError):
        parse_logical(ref)


def test_code_refs_are_not_logical_and_pass_through() -> None:
    code = "super-fr:tests/unit/test_x.py#test_y"
    assert not is_logical(code)
    assert to_logical(code) == code


def test_a_live_spec_resolves(tmp_path: Path) -> None:
    _touch(tmp_path, f"{ARTIFACT_ROOT}/specs/{SLUG}-design.md")
    assert resolve_logical(f"spec:{SLUG}#R3", tmp_path) == Path(
        f"{ARTIFACT_ROOT}/specs/{SLUG}-design.md"
    )


def test_a_spec_without_the_design_suffix_resolves(tmp_path: Path) -> None:
    _touch(tmp_path, f"{ARTIFACT_ROOT}/specs/{SLUG}.md")
    assert resolve_logical(f"spec:{SLUG}", tmp_path) == Path(f"{ARTIFACT_ROOT}/specs/{SLUG}.md")


def test_an_archived_spec_resolves_to_its_twin(tmp_path: Path) -> None:
    _touch(tmp_path, f"{ARTIFACT_ROOT}/implemented/specs/{SLUG}-design.md")
    assert resolve_logical(f"spec:{SLUG}#R3", tmp_path) == Path(
        f"{ARTIFACT_ROOT}/implemented/specs/{SLUG}-design.md"
    )


def test_a_plan_folder_resolves_live_or_archived(tmp_path: Path) -> None:
    _touch(tmp_path, f"{ARTIFACT_ROOT}/plans/2026-01-01-live/_meta.yaml")
    _touch(tmp_path, f"{ARTIFACT_ROOT}/implemented/plans/2026-01-01-done/_meta.yaml")
    assert resolve_logical("plan:2026-01-01-live", tmp_path) == Path(
        f"{ARTIFACT_ROOT}/plans/2026-01-01-live"
    )
    assert resolve_logical("plan:2026-01-01-done", tmp_path) == Path(
        f"{ARTIFACT_ROOT}/implemented/plans/2026-01-01-done"
    )


def test_an_unknown_slug_resolves_to_none_with_a_reason(tmp_path: Path) -> None:
    assert resolve_logical("spec:2026-01-01-nope#R1", tmp_path) is None
    reason = resolution_problem("spec:2026-01-01-nope#R1", tmp_path)
    assert reason is not None and "2026-01-01-nope" in reason
    assert resolution_problem("plan:2026-01-01-nope", tmp_path) is not None


def test_a_resolvable_ref_has_no_problem(tmp_path: Path) -> None:
    _touch(tmp_path, f"{ARTIFACT_ROOT}/specs/{SLUG}-design.md")
    assert resolution_problem(f"spec:{SLUG}#R3", tmp_path) is None


@pytest.mark.parametrize(
    "path",
    [
        f"{ARTIFACT_ROOT}/implemented/specs/{SLUG}-design.md",
        f"{ARTIFACT_ROOT}/specs/{SLUG}-design.md",
    ],
)
def test_a_spec_path_ref_converts_to_its_logical_form(path: str) -> None:
    assert to_logical(f"super-fr:{path}#R3") == f"spec:{SLUG}#R3"


def test_a_plan_folder_ref_converts_to_its_logical_form() -> None:
    assert to_logical(f"super-fr:{ARTIFACT_ROOT}/plans/2026-01-01-live/") == "plan:2026-01-01-live"
    assert (
        to_logical(f"super-fr:{ARTIFACT_ROOT}/implemented/plans/2026-01-01-done")
        == "plan:2026-01-01-done"
    )


def test_a_journal_path_has_no_logical_form() -> None:
    ref = f"super-fr:{ARTIFACT_ROOT}/implemented/journals/debug/2026-07-23-x.md"
    assert to_logical(ref) == ref


def test_another_repos_spec_keeps_its_path_when_the_own_repo_is_named() -> None:
    ref = f"other:{ARTIFACT_ROOT}/specs/{SLUG}-design.md#R3"
    assert to_logical(ref, own_repo="super-fr") == ref
    assert to_logical(ref.replace("other:", "Super-FR:"), own_repo="super-fr") == f"spec:{SLUG}#R3"


def _row(origin: str) -> Row:
    return Row.model_validate(
        {"id": "r", "capability": "c", "acceptance": "a", "origin": [origin], "status": "ci"}
    )


def test_a_row_origin_may_be_logical() -> None:
    assert _row(f"spec:{SLUG}#R3").origin == (f"spec:{SLUG}#R3",)
    assert _row(f"plan:{SLUG}").origin == (f"plan:{SLUG}",)


def test_a_row_origin_that_looks_logical_but_is_malformed_is_refused() -> None:
    with pytest.raises(ValueError, match="spec:"):
        _row("spec:a/b#R1")


# --- R18 from plan 3: logical refs resolve through R1's resolver ------------------------


def test_candidates_follow_the_resolver_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import MappingProxyType

    from fr.acceptance.logical import candidates
    from fr.artifacts import paths

    moved = dict(paths.KIND_DIRS, spec="elsewhere/specs", plan="elsewhere/plans")
    monkeypatch.setattr(paths, "KIND_DIRS", MappingProxyType(moved))
    assert candidates(parse_logical(f"spec:{SLUG}"))[0] == f"elsewhere/specs/{SLUG}-design.md"
    assert candidates(parse_logical(f"plan:{SLUG}"))[0] == f"elsewhere/plans/{SLUG}"
    _touch(tmp_path, f"elsewhere/specs/{SLUG}-design.md")
    assert resolve_logical(f"spec:{SLUG}", tmp_path) == Path(f"elsewhere/specs/{SLUG}-design.md")
    _touch(tmp_path, "elsewhere/plans/2026-01-01-p/_meta.yaml")
    assert resolve_logical("plan:2026-01-01-p", tmp_path) == Path("elsewhere/plans/2026-01-01-p")


@pytest.fixture
def elsewhere(clean_quiet: CleanProduct) -> CleanProduct:
    """A spec and a plan of another feature than the checkout's, which a conversion renamed."""
    clean_quiet.feature("other")
    claim = (clean_quiet.feature_root("other") / "feature.yaml").read_text()
    clean_quiet.write("other", {
        "spec.md": "# x\n",
        "plans/p/_meta.yaml": "x\n",
        "feature.yaml": f"{claim}formerly:\n  spec: {SLUG}\n",
    })  # fmt: skip
    return clean_quiet


def test_a_spec_in_another_quiet_feature_resolves_there_by_either_name(
    elsewhere: CleanProduct,
) -> None:
    other, product = elsewhere.feature_root("other"), elsewhere.root
    for ref in (f"spec:{SLUG}#R1", f"spec:{elsewhere.feature_id('other')}#R1"):
        assert resolve_logical(ref, product) == other / "spec.md"
        assert resolution_problem(ref, product) is None
    assert resolve_logical("spec:2026-01-01-nope", product) is None


def test_path_shaped_outputs_stay_relative_for_an_out_of_repo_feature(
    elsewhere: CleanProduct,
) -> None:
    from fr.acceptance.logical import as_path_ref, origin_spec_path, resolve_logical_at

    other, product = elsewhere.feature_root("other"), elsewhere.root
    tmp_path, fid = product.parent, elsewhere.feature_id("other")
    spec_ref = as_path_ref(f"spec:{SLUG}#R1", product, "o/r")
    plan_ref = as_path_ref(f"plan:{fid}--p", product, "o/r")
    origin = origin_spec_path(f"spec:{SLUG}#R1", product)
    for out in (spec_ref, plan_ref, origin):
        assert out is not None and str(tmp_path) not in out and ":/" not in out
    assert spec_ref == f"o/r:{ARTIFACT_ROOT}/specs/{fid}.md#R1"
    assert plan_ref == f"o/r:{ARTIFACT_ROOT}/plans/{fid}--p"
    assert origin == f"{ARTIFACT_ROOT}/specs/{fid}.md"
    found = resolve_logical_at(f"spec:{SLUG}", product)
    assert found is not None and found.path == other / "spec.md"


def test_path_shaped_outputs_are_unchanged_under_repo(tmp_path: Path) -> None:
    from fr.acceptance.logical import as_path_ref, origin_spec_path, resolve_logical_at

    _touch(tmp_path, f"{ARTIFACT_ROOT}/specs/{SLUG}-design.md")
    assert as_path_ref(f"spec:{SLUG}#R1", tmp_path, "o/r") == (
        f"o/r:{ARTIFACT_ROOT}/specs/{SLUG}-design.md#R1"
    )
    assert origin_spec_path(f"spec:{SLUG}", tmp_path) == f"{ARTIFACT_ROOT}/specs/{SLUG}-design.md"
    found = resolve_logical_at(f"spec:{SLUG}", tmp_path)
    assert found is not None and found.path == tmp_path / found.rel
    assert resolve_logical(f"spec:{SLUG}", tmp_path) == found.rel


def test_a_row_is_judged_by_the_spec_of_another_feature(elsewhere: CleanProduct) -> None:
    """Its strategy is in the spec its origin names, wherever that is: without it the row would
    hold no issue open, and a close printed before its walk is the worse error."""
    from fr.acceptance.walks import holds_open

    row = _row(f"spec:{elsewhere.feature_id('other')}#R1")
    assert not holds_open(row, elsewhere.root)
    section = "# x\n\n## Verification\n\nstrategy: none\n- r: live — only live\n"
    elsewhere.write("other", {"spec.md": section})
    assert holds_open(row, elsewhere.root)
