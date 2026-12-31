"""An op that names no row digests as it did before `rows:` existed (spec
2026-12-batch-premerge-ops-coverage, Compatibility and Artifact versions).

A delivered run has a published obligations digest (`run_owed`) and a trust grant (the per-op
digest and the set hash). The literals below were computed by fr 11.14.0, before `rows:`, for
the fixture plan here; a change to what an op without rows digests to moves them, and every
delivered run would then need a new pass and a new grant. A debug run pinned its followup at
version 1, and keeps its digest and trust key after the stamp-only hop to version 2.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

OPS_YAML = """\
schema_version: 3
ops:
  - id: seal
    summary: Seal the secret
    phase: pre-merge
    check: proof
    commands: [sops -e secrets/ci.yaml]
  - id: promote
    summary: Promote the release
    phase: post-merge
    needs: [seal]
    check: 'true'
    apply: 'echo promoted'
    env: prod
"""
GATES = ("ops-post@prod", "ops-pre")

OWED_DIGEST = "11981d690e8592eebe041fca85bbc5e3b5324061dffc580d50735e0ed24d3c6b"
SEAL_DIGEST = "5eaef04ac93388c0aabe7f22dd2dbdb671628b98b9161a64692f9fe525d7455e"
PROMOTE_DIGEST = "45bebfbc7a4404368a2bac83804eacd17fc41e5b05178aeb4169475ecc898aff"
SET_HASH = "86aa48ebd150903d89502aa8eb9107d4dc2c2ac61d52549780ceca2e4be36f13"


def _plan(tmp_path: Path, text: str = OPS_YAML) -> Path:
    plan = tmp_path / "plan"
    plan.mkdir()
    (plan / "ops.yaml").write_text(text)
    return plan


def _owed_digest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, plan: Path) -> str:
    from fr.ops.load import load_ops
    from fr.verification.lifecycle import run_owed

    source = SimpleNamespace(load=lambda: load_ops(plan, tmp_path))
    monkeypatch.setattr("fr.ops.source.run_source", lambda root, run: source)
    state = SimpleNamespace(run="r1", workflow="fr-goal@2")
    owed = run_owed(tmp_path, state, GATES)  # type: ignore[arg-type]
    assert owed is not None
    return owed.digest


def test_the_obligations_digest_of_ops_without_rows_is_the_one_published_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _owed_digest(tmp_path, monkeypatch, _plan(tmp_path)) == OWED_DIGEST


def test_the_trust_digests_of_ops_without_rows_are_the_ones_granted_before(tmp_path: Path) -> None:
    from fr.ops.load import OpsConfig, load_ops
    from fr.ops.trust import fingerprint, set_hash

    ops = load_ops(_plan(tmp_path), tmp_path).ops
    fp = fingerprint(ops, OpsConfig(), tmp_path)
    assert (fp["seal"], fp["promote"]) == (SEAL_DIGEST, PROMOTE_DIGEST)
    assert set_hash(fp) == SET_HASH


def test_a_debug_run_pinned_at_followup_one_keeps_its_pin_after_the_hop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The followup is pinned by a digest of its text at version 1: after the stamp-only hop
    to 2 the run still reads as pinned, its obligations digest and its trust key unchanged."""
    from fr.artifacts.layout import layout_for
    from fr.artifacts.registry import artifact_kind
    from fr.artifacts.runner import MIGRATIONS
    from fr.ops.source import run_source
    from fr.run.followup import declaration_path, obligations
    from fr.run.model import load_run_state

    from tests.unit.test_ops_run_source import OPS
    from tests.unit.test_solo_debug import _delivering

    root, _ = _delivering(tmp_path, monkeypatch, OPS)
    state = load_run_state(root, "r")
    before = run_source(root, "r")
    owed = obligations(root, state, reviewed=True).digest
    path = declaration_path(layout_for(root), "r")
    v1 = path.read_text()
    assert v1.startswith("schema_version: 1\n")
    assert artifact_kind("followup").current_version == 2
    (hop,) = MIGRATIONS.chain("followup", 1)
    hop.fn(path)  # stamp only: the runner then writes the stamp
    artifact_kind("followup").write_version(path, 2)
    assert path.read_text() == v1.replace("schema_version: 1", "schema_version: 2", 1)
    after = run_source(root, "r")
    assert after.digest == before.digest
    assert after.fingerprint_extra() == before.fingerprint_extra()
    assert after.trust_tree() == before.trust_tree()
    assert obligations(root, load_run_state(root, "r"), reviewed=True).digest == owed


def test_an_op_that_names_rows_digests_them(tmp_path: Path, monkeypatch) -> None:
    from fr.ops.load import OpsConfig, load_ops
    from fr.ops.trust import fingerprint

    text = OPS_YAML.replace("schema_version: 3", "schema_version: 4").replace(
        "    commands: [sops -e secrets/ci.yaml]\n",
        "    commands: [sops -e secrets/ci.yaml]\n    rows: [cloud-live-walk]\n",
    )
    plan = _plan(tmp_path, text)
    fp = fingerprint(load_ops(plan, tmp_path).ops, OpsConfig(), tmp_path)
    assert fp["seal"] != SEAL_DIGEST and fp["promote"] == PROMOTE_DIGEST
    assert _owed_digest(tmp_path, monkeypatch, plan) != OWED_DIGEST


ARTIFACT_TREE = {
    "artifact:plan/_meta.yaml": "d746ae5528a6e9d7638dd500cf9250015be8d7cb",
    "artifact:plan/ops.yaml": "926130123dcfb434ba2256cf9a6ab42cc9b6eab4",
}
"""p1-r3: the quiet and stealth trust tree of the fixture plan, computed by fr 11.14.0."""


def test_the_trust_tree_of_a_plan_keeps_its_hash_across_the_ops_stamp_hop(
    tmp_path: Path,
) -> None:
    """p1-r3: the stamp-only hop 3 -> 4 moves no grant; a file that uses a new key does."""
    from fr.ops.trust import artifact_entries
    from fr.run.ticket_inputs import pinned_digest

    plan = _plan(tmp_path)
    (plan / "_meta.yaml").write_text("slug: p\n")
    assert artifact_entries(plan, None) == ARTIFACT_TREE
    v4 = OPS_YAML.replace("schema_version: 3", "schema_version: 4")
    (plan / "ops.yaml").write_text(v4)
    assert artifact_entries(plan, None) == ARTIFACT_TREE
    assert pinned_digest("plan", "ops.yaml", v4) == pinned_digest("plan", "ops.yaml", OPS_YAML)
    rows = v4.replace(
        "    commands: [sops -e secrets/ci.yaml]\n",
        "    commands: [sops -e secrets/ci.yaml]\n    rows: [cloud-live-walk]\n",
    )
    (plan / "ops.yaml").write_text(rows)
    assert (
        artifact_entries(plan, None)["artifact:plan/ops.yaml"]
        != ARTIFACT_TREE["artifact:plan/ops.yaml"]
    )
    assert pinned_digest("plan", "ops.yaml", rows) != pinned_digest("plan", "ops.yaml", OPS_YAML)
