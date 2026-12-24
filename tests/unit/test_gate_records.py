"""Records and evidence land where fr reads them: a gate pass recorded after the merge
(gh#2214) and a step record named through `..` (gh#2223)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import space_for
from fr.record.model import RECORD_SCHEMA_VERSION

from tests.unit.settings_repo import feature_id_of, git, make_repo
from tests.unit.test_gate_cmd import REPO, _pass, forge
from tests.unit.test_placement_clean_tree import BRANCH, SHAPE, SPEC, Walk, walk
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

__all__ = ["forge", "walk"]

TICKETED = SHAPE.replace("schema: 1", "schema: 2").replace(
    "kind: agent", "kind: agent\n    station: developer\n    skill: craft"
)

pytestmark = pytest.mark.own_artifacts


@pytest.fixture
def merged_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A quiet repo whose `feat/x` merged in an earlier month, its merge recorded."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "q").mkdir()
    repo = make_repo(tmp_path / "q")
    push_quiet_switch(repo, QUIET)
    sha = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "checkout", "-q", "-b", "feat/view")
    top = space_for(repo).root
    here = top / "features/2026-02/x"
    (here / "after-merge").mkdir(parents=True)
    (here / "feature.yaml").write_text(f"fr_schema: 1\nbranch: feat/x\nbase: {sha}\n")
    (here / "after-merge/merged.yaml").write_text(f"- merged: {sha}\n  head: {sha}\n")
    git(top, "add", "-A", ".")
    git(top, "commit", "-qm", "chore(fr): x merged")
    git(top, "push", "-q", "origin", "fr")
    monkeypatch.chdir(repo)
    monkeypatch.setattr("fr.archive_followups.owed_identity", lambda *a, **k: (REPO, ""))
    return repo


def _on_fr(repo: Path) -> list[str]:
    git(repo, "fetch", "-q", "origin")
    names = git(repo, "ls-tree", "-r", "--name-only", "origin/fr", "features").splitlines()
    return [n for n in names if n.endswith("gate-passes.yaml")]


def test_a_pass_after_the_close_out_is_recorded_in_the_merged_feature(
    forge: Any, merged_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(merged_repo)
    forge(["gate:tester"])
    monkeypatch.chdir(merged_repo)

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert _on_fr(merged_repo) == ["features/2026-02/x/after-merge/gate-passes.yaml"]
    text = git(merged_repo, "show", f"origin/fr:{_on_fr(merged_repo)[0]}")
    assert [p["gate"] for p in yaml.safe_load(text)["passes"]] == ["tester"]


def _design_record(walk: Walk) -> tuple[str, Path]:
    """A started run whose return is ticketed, and the record of its first step, committed
    and not applied."""
    (walk.shipped / "tiny.yaml").write_text(TICKETED)
    walk.fr("run", "start", "tiny", "--branch", BRANCH)
    run = feature_id_of("widget")
    walk.fr("run", "advance", run)
    spec = Path(walk.paths()["FR_SPEC_FILE"])
    spec.write_text(SPEC)
    record = Path(walk.paths()["FR_FEATURE_DIR"]) / "runs/widget/records/design.yaml"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(
        f"schema_version: {RECORD_SCHEMA_VERSION}\nrun: {run}\nstep: design\noutcome: done\n"
        f"ticket: {json.loads(walk.fr('run', 'status', run, '--json'))['unit']['ticket']}\n"
        f"journal:\n  - {{kind: decision, id: d1, title: scope}}\nemitted: {{spec: {spec}}}\n"
    )
    git(record.parent, "add", record.name)
    git(record.parent, "commit", "-qm", "chore(fr): record in progress")
    return run, record


def test_a_record_named_through_dot_dot_is_applied(walk: Walk) -> None:
    run, record = _design_record(walk)
    dotted = walk.worktree / os.path.relpath(record, walk.worktree)
    assert ".." in dotted.parts

    out = walk.fr("run", "resolve", run, "--step", "design", "--record", str(dotted))

    assert "design done" in out, out
    assert not record.exists()
