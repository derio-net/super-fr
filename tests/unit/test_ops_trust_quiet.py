"""`grant_trust` under quiet: the plan lives in the feature root on the artifact branch,
outside the workspace the gate's `fr ops trust` runs in (cut-over 2026-12-07, stage 4)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.ops.trust import grant_trust, load_trust, store_path
from fr.refs import RefResolution

from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.placement_product import _home
from tests.unit.settings_repo import feature_id_of, git

__all__ = ["_home", "quiet"]

PLAN = f"{feature_id_of('a')}--p"


@pytest.fixture
def plan(quiet: CleanProduct, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "store"))
    quiet.feature("a")
    quiet.write("a", {"plans/p/_meta.yaml": "slug: p\n"})
    git(quiet.root, "checkout", "-q", "feat/a")
    return quiet.at("a", "plan", "p")


def test_a_plan_in_the_feature_is_trusted_from_the_workspace(
    quiet: CleanProduct, plan: Path
) -> None:
    entry = grant_trust(quiet.root, PLAN, {"op:a": "x"})
    assert entry.id == "op-trust-1"
    assert "op-trust-1" in (plan / "journal.md").read_text()
    assert load_trust(quiet.root, PLAN) is not None


def test_a_grant_made_before_the_plan_got_its_id_is_its_still(
    quiet: CleanProduct, plan: Path
) -> None:
    grant_trust(quiet.root, PLAN, {"op:a": "x"})
    claim = quiet.feature_root("a") / "feature.yaml"
    claim.write_text(claim.read_text() + "formerly:\n  plans: {p: 2026-12-02-p}\n")
    quiet.wt_commit(claim, "chore(fr): its old name")
    store_path(quiet.root, PLAN).rename(store_path(quiet.root, "2026-12-02-p"))
    assert load_trust(quiet.root, PLAN) is not None


def test_a_plan_reached_through_a_link_in_the_feature_is_refused(
    quiet: CleanProduct, plan: Path, tmp_path: Path
) -> None:
    (elsewhere := tmp_path / "elsewhere").mkdir()
    (plan / "_meta.yaml").rename(elsewhere / "_meta.yaml")
    plan.rmdir()
    plan.symlink_to(elsewhere, target_is_directory=True)
    with pytest.raises(ValueError, match="unsafe path|no plan"):
        grant_trust(quiet.root, PLAN, {"op:a": "x"})


def test_a_plan_outside_the_placement_is_refused_not_crashed(
    quiet: CleanProduct, plan: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (stray := tmp_path / "stray" / "p").mkdir(parents=True)
    monkeypatch.setattr(
        "fr.refs.resolve_plan_ref", lambda ref, root: RefResolution(ref, stray, (stray,), (stray,))
    )
    with pytest.raises(ValueError, match="unsafe path"):
        grant_trust(quiet.root, PLAN, {"op:a": "x"})


def test_the_untrusted_refusal_names_a_plan_outside_the_checkout_by_its_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from types import SimpleNamespace

    import typer
    from fr.commands.ops_cmd import _require_trust

    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "store"))
    plan = tmp_path / "fr/features/2026-12/x/plans/p"
    from fr.ops.source import OpsSource

    source = OpsSource(root=tmp_path / "ws", key="p", plan_dir=plan)
    sel = SimpleNamespace(root=tmp_path / "ws", source=source, fingerprint={"op:a": "x"}, tree={})
    with pytest.raises(typer.Exit):
        _require_trust("status", sel, runbook=False)  # type: ignore[arg-type]
    assert f"fr ops trust --plan {plan}`" in capsys.readouterr().err
