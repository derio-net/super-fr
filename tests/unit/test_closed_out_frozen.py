"""A closed-out feature root is frozen history (spec 2026-12-09-epics-off-repo R13): a
feature whose `after-merge/merged.yaml` holds a `closeout: true` record is skipped by
`fr validate artifacts` and the migration runner's locators, as `implemented/` was under
`repo`, while the state readers (logical references, the fragment test) still read it. A
`merged.yaml` that cannot be read keeps the root in scope.

Real git fixtures: a quiet workspace over a local bare origin.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.acceptance.logical import resolve_logical_at
from fr.artifacts.registry import iter_artifact_paths
from fr.artifacts.validate import validate_repo
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.placement.merged import record_text

from tests.unit.settings_repo import feature_id_of, feature_path, git, make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

STALE = "schema_version: 2\nplan: {plan}\ntarget_repo: derio-net/q\nfr_version: '>=3.0.0,<4.0.0'\n"
SPEC = "# A spec\n\n## Requirements\n"
SHA = "a" * 40


@pytest.fixture
def ws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    monkeypatch.chdir(state.worktree)
    fr_root = Path(os.environ["HOME"]) / ".cache" / "fr" / "worktrees" / "work" / "fr"
    return Path(state.worktree), fr_root


def _feature(fr_root: Path, name: str, merged: str | None) -> Path:
    """A feature holding a stale plan and a spec; *merged* is its `merged.yaml`."""
    root = fr_root / feature_path(name)
    meta = root / "plans" / name / "_meta.yaml"
    meta.parent.mkdir(parents=True, exist_ok=True)
    (root / "feature.yaml").write_text(f"fr_schema: 1\nbranch: feat/{name}\n")
    meta.write_text(STALE.format(plan=f"{feature_id_of(name)}--{name}"))
    (root / "spec.md").write_text(SPEC)
    if merged is not None:
        (root / "after-merge").mkdir()
        (root / "after-merge" / "merged.yaml").write_text(merged)
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", f"chore(fr): {name}")
    return meta


def _plan_issues(ws: Path) -> list[Path]:
    return [i.path for i in validate_repo(ws, kind_name="plan").issues]


CLOSED_OUT = record_text(SHA, head=SHA, closeout=True)


def test_validation_and_locators_skip_a_closed_out_root(ws: tuple[Path, Path]) -> None:
    wt, fr_root = ws
    done = _feature(fr_root, "done", CLOSED_OUT)
    live = _feature(fr_root, "live", record_text(SHA, head=SHA))
    issues = _plan_issues(wt)
    assert live in issues
    assert done not in issues
    found = list(iter_artifact_paths(wt, "plan"))
    assert live in found
    assert done not in found


def test_an_unparseable_merged_cache_keeps_the_root_in_scope(ws: tuple[Path, Path]) -> None:
    wt, fr_root = ws
    odd = _feature(fr_root, "odd", "- merged: [unclosed\n")
    assert odd in _plan_issues(wt)
    assert odd in list(iter_artifact_paths(wt, "plan"))


def test_state_readers_still_read_a_closed_out_root(ws: tuple[Path, Path]) -> None:
    wt, fr_root = ws
    _feature(fr_root, "done", CLOSED_OUT)
    found = resolve_logical_at(f"spec:{feature_id_of('done')}", wt)
    assert found is not None
    assert found.path == fr_root / feature_path("done") / "spec.md"


def test_the_fragment_test_still_sees_a_closed_out_roots_rows(ws: tuple[Path, Path]) -> None:
    from fr.acceptance.fold import has_fragments

    wt, fr_root = ws
    _feature(fr_root, "done", CLOSED_OUT)
    frag = fr_root / feature_path("done") / "acceptance.yaml"
    frag.write_text("schema_version: 1\n")
    assert has_fragments(wt)
