"""A closed-out feature root is frozen history (spec 2026-12-09-epics-off-repo R13): a
feature root whose `merged.yaml` holds a `closeout: true` record is skipped by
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
from fr.artifacts import paths
from fr.artifacts.bookkeeping import MERGE_RECORDS
from fr.artifacts.registry import iter_artifact_paths
from fr.artifacts.validate import validate_repo
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.placement.merged import record_text

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

STALE = "schema_version: 2\nplan: {slug}\ntarget_repo: derio-net/q\nfr_version: '>=3.0.0,<4.0.0'\n"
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


def _feature(fr_root: Path, feature: str, slug: str, merged: str | None) -> Path:
    """A feature root holding a stale plan and a spec; *merged* is its `merged.yaml`."""
    root = fr_root / paths.FEATURES_DIR / feature
    meta = root / paths.KIND_DIRS["plan"] / slug / "_meta.yaml"
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(STALE.format(slug=slug))
    spec = root / paths.KIND_DIRS["spec"] / f"{slug}-design.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(SPEC)
    if merged is not None:
        (root / MERGE_RECORDS).write_text(merged)
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", f"chore(fr): {feature}")
    return meta


def _plan_issues(ws: Path) -> list[Path]:
    return [i.path for i in validate_repo(ws, kind_name="plan").issues]


CLOSED_OUT = record_text(SHA, (SHA,), closeout=True)


def test_validation_and_locators_skip_a_closed_out_root(ws: tuple[Path, Path]) -> None:
    wt, fr_root = ws
    done = _feature(fr_root, "feat__done", "2026-12-01-done", CLOSED_OUT)
    live = _feature(fr_root, "feat__live", "2026-12-01-live", record_text(SHA, (SHA,)))
    issues = _plan_issues(wt)
    assert live in issues
    assert done not in issues
    found = list(iter_artifact_paths(wt, "plan"))
    assert live in found
    assert done not in found
    frozen = fr_root / paths.FEATURES_DIR / "feat__done"
    assert frozen not in paths.search_roots(wt, paths.repo_glob("plan", "*/_meta.yaml"))


def test_an_unparseable_merged_cache_keeps_the_root_in_scope(ws: tuple[Path, Path]) -> None:
    wt, fr_root = ws
    odd = _feature(fr_root, "feat__odd", "2026-12-01-odd", "- merged: [unclosed\n")
    assert odd in _plan_issues(wt)
    assert odd in list(iter_artifact_paths(wt, "plan"))


def test_state_readers_still_read_a_closed_out_root(ws: tuple[Path, Path]) -> None:
    wt, fr_root = ws
    _feature(fr_root, "feat__done", "2026-12-01-done", CLOSED_OUT)
    found = resolve_logical_at("spec:2026-12-01-done", wt)
    assert found is not None
    assert found.feature_root == fr_root / paths.FEATURES_DIR / "feat__done"


def test_the_fragment_test_still_sees_a_closed_out_roots_rows(ws: tuple[Path, Path]) -> None:
    from fr.acceptance.fold import has_fragments

    wt, fr_root = ws
    _feature(fr_root, "feat__done", "2026-12-01-done", CLOSED_OUT)
    frag = (
        fr_root
        / paths.FEATURES_DIR
        / "feat__done"
        / paths.KIND_DIRS["acceptance-fragment"]
        / "2026-12-01-done.yaml"
    )
    frag.parent.mkdir(parents=True, exist_ok=True)
    frag.write_text("schema_version: 1\n")
    assert has_fragments(wt)
