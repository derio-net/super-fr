"""Trust covers the run's ops definitions under quiet and stealth (spec
2026-12-01-gate-blockers-shared R16).

The "fr worktree" is a real git checkout holding the feature root; the placement read and
the configuration space's `.fr/ops.yaml` are stubbed at their seams.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ops import trust

from tests.unit.settings_repo import git

HERE = "features/2026-12/x/plans/p"
PLAN = f"{ARTIFACT_ROOT}/plans/p"
OPS = "schema_version: 1\nops:\n  - {id: a, summary: s, phase: pre-merge, check: 'true'}\n"


def _fr_worktree(tmp_path: Path) -> Path:
    repo = tmp_path / "fr-wt"
    git(tmp_path, "init", "-q", "-b", "fr", str(repo))
    plan = repo / HERE
    plan.mkdir(parents=True)
    (plan / "ops.yaml").write_text(OPS)
    (plan / "01.yaml").write_text("phase: 1\n")
    (plan / "journal.md").write_text("# Journal: p\n")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "seed")
    return repo


def test_artifact_entries_name_every_plan_file_and_the_ops_config_by_blob(tmp_path: Path) -> None:
    repo = _fr_worktree(tmp_path)
    entries = trust.artifact_entries(repo / HERE, (".fr/ops.yaml", b"runbook: r\n"))
    assert set(entries) == {
        "artifact:plan/ops.yaml",
        "artifact:plan/01.yaml",
        "artifact:.fr/ops.yaml",
    }, "the journal, which every recorded op grows, defines none"
    # the blob id git itself computes for the file
    blob = git(repo, "hash-object", f"{HERE}/ops.yaml").strip()
    assert entries["artifact:plan/ops.yaml"] == blob


def test_artifact_entries_without_an_ops_config_name_the_plan_only(tmp_path: Path) -> None:
    repo = _fr_worktree(tmp_path)
    assert "artifact:.fr/ops.yaml" not in trust.artifact_entries(repo / HERE, None)


def _quiet(monkeypatch: pytest.MonkeyPatch, config: bytes | None = b"runbook: r\n") -> None:
    monkeypatch.setattr(trust, "_placement", lambda root: "quiet")
    monkeypatch.setattr(
        trust, "_ops_config", lambda root: None if config is None else (".fr/ops.yaml", config)
    )


def test_under_quiet_the_trust_tree_holds_the_artifact_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _fr_worktree(tmp_path)
    _quiet(monkeypatch)
    tree = trust.artifact_tree(tmp_path / "product", repo / HERE)
    assert "artifact:plan/ops.yaml" in tree and "artifact:.fr/ops.yaml" in tree


def test_under_repo_the_trust_tree_gains_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _fr_worktree(tmp_path)
    monkeypatch.setattr(trust, "_placement", lambda root: None)
    assert trust.artifact_tree(repo, repo / HERE) == {}


def _fingerprint(
    monkeypatch: pytest.MonkeyPatch, product: Path, plan_dir: Path
) -> tuple[dict[str, str], dict[str, str]]:
    from fr.commands import ops_cmd
    from fr.ops.load import load_ops, load_ops_config
    from fr.ops.source import plan_source

    monkeypatch.setattr("fr.ops.trust.dirty_paths", lambda root: [])
    opset = load_ops(plan_dir, product)
    return ops_cmd._current_fingerprint(
        "trust", opset.ops, load_ops_config(product), product, plan_source(product, plan_dir)
    )


def test_changing_an_op_in_the_fr_worktree_asks_for_trust_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.settings_repo import make_repo

    product = make_repo(tmp_path)
    repo = _fr_worktree(tmp_path)
    plan_dir = repo / HERE
    _quiet(monkeypatch)
    fp, tree = _fingerprint(monkeypatch, product, plan_dir)
    assert "artifact:plan/ops.yaml" in tree
    (plan_dir / "01.yaml").write_text("phase: 1\nchanged: true\n")  # not an op: still asks
    fp2, tree2 = _fingerprint(monkeypatch, product, plan_dir)
    assert trust.set_hash(fp) != trust.set_hash(fp2)
    assert trust.tree_changes(tree, tree2) == ["artifact:plan/01.yaml"]


def test_changing_the_ops_config_asks_for_trust_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.settings_repo import make_repo

    product = make_repo(tmp_path)
    repo = _fr_worktree(tmp_path)
    plan_dir = repo / HERE
    _quiet(monkeypatch, b"timeout_seconds: 5\n")
    fp, _ = _fingerprint(monkeypatch, product, plan_dir)
    _quiet(monkeypatch, b"timeout_seconds: 9\n")
    fp2, _ = _fingerprint(monkeypatch, product, plan_dir)
    assert trust.set_hash(fp) != trust.set_hash(fp2)


def test_under_repo_the_fingerprint_tree_is_heads_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.settings_repo import make_repo

    product = make_repo(tmp_path)
    (product / PLAN).mkdir(parents=True)
    (product / PLAN / "ops.yaml").write_text(OPS)
    git(product, "add", "-A")
    git(product, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "plan")
    _, tree = _fingerprint(monkeypatch, product, product / PLAN)
    assert tree == trust.head_tree(product)
    assert not [k for k in tree if k.startswith("artifact:")]
