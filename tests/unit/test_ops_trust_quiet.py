"""`grant_trust` under quiet: the plan lives in the feature root on the artifact branch,
outside the workspace the gate's `fr ops trust` runs in (cut-over 2026-12-07, stage 4)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, ArtifactSpace
from fr.refs import RefResolution


@pytest.fixture
def quiet_plan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    ws = tmp_path / "ws"
    ws.mkdir()
    art = tmp_path / "fr"
    froot = art / "features" / "feat__x"
    plan = froot / ARTIFACT_ROOT / "plans" / "p"
    plan.mkdir(parents=True)
    space = ArtifactSpace(placement="quiet", root=art, feature="feat__x")
    monkeypatch.setattr("fr.ops.trust.space_for", lambda root, **_: space)
    journals = froot / ARTIFACT_ROOT / "journals" / "plans"
    monkeypatch.setattr(
        "fr.ops.trust.journal_path", lambda root, scope, slug: journals / f"{slug}.md"
    )
    monkeypatch.setattr(
        "fr.ops.trust.archived_journal_path",
        lambda root, scope, slug: froot / ARTIFACT_ROOT / "implemented" / "journals" / f"{slug}.md",
    )
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "store"))
    return ws, froot, plan


def _resolves_to(monkeypatch: pytest.MonkeyPatch, plan: Path) -> None:
    monkeypatch.setattr(
        "fr.refs.resolve_plan_ref", lambda ref, root: RefResolution(ref, plan, (plan,), (plan,))
    )


def test_a_plan_in_the_feature_root_is_trusted_from_the_workspace(
    quiet_plan: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.ops.trust import grant_trust, load_trust

    ws, froot, plan = quiet_plan
    _resolves_to(monkeypatch, plan)
    entry = grant_trust(ws, "p", {"op:a": "x"})
    assert entry.id == "op-trust-1"
    assert "op-trust-1" in (froot / ARTIFACT_ROOT / "journals/plans/p.md").read_text()
    assert load_trust(ws, "p") is not None


def test_a_plan_reached_through_a_link_in_the_feature_root_is_refused(
    quiet_plan: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.ops.trust import grant_trust

    ws, froot, plan = quiet_plan
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    plan.rmdir()
    plan.symlink_to(elsewhere, target_is_directory=True)
    _resolves_to(monkeypatch, plan)
    with pytest.raises(ValueError, match="unsafe path"):
        grant_trust(ws, "p", {"op:a": "x"})


def test_a_plan_outside_the_feature_root_is_refused_not_crashed(
    quiet_plan: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from fr.ops.trust import grant_trust

    ws, _, _ = quiet_plan
    stray = tmp_path / "stray" / "p"
    stray.mkdir(parents=True)
    _resolves_to(monkeypatch, stray)
    with pytest.raises(ValueError, match="unsafe path"):
        grant_trust(ws, "p", {"op:a": "x"})


def test_the_untrusted_refusal_names_a_plan_outside_the_checkout_by_its_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from types import SimpleNamespace

    import typer
    from fr.commands.ops_cmd import _require_trust

    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "store"))
    plan = tmp_path / "fr" / "features" / "feat__x" / ARTIFACT_ROOT / "plans" / "p"
    sel = SimpleNamespace(root=tmp_path / "ws", plan_dir=plan, fingerprint={"op:a": "x"}, tree={})
    with pytest.raises(typer.Exit):
        _require_trust("status", sel, runbook=False)  # type: ignore[arg-type]
    assert f"fr ops trust --plan {plan}`" in capsys.readouterr().err
