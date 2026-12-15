"""`fr usage compare` and `backfill` read every feature of a quiet repo (spec
2026-12-03-metadata-off-product-branch R5; plan 2026-12-07-readers-and-closeout phase 3,
task 3).

Three features hold their runs, usage files, plans and plan journals on `origin/fr`; the
caller is on `feat/view` and owns none of them. Every repo is a local sandbox.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.view import ViewUnreachable
from fr.usage.backfill import backfill
from fr.usage.compare import load_run_inputs, select_runs
from fr.usage.file import SessionEntry, load_usage

from tests.unit.clean_product import to_clean
from tests.unit.placement_product import Product, _home, quiet
from tests.unit.settings_repo import git
from tests.unit.test_usage_compare import (
    NO_USAGE_CURSOR,
    V4_CURSOR,
    V8_CURSOR,
    _fig,
    _finding,
    _journal,
    _usage,
)

__all__ = ["_home", "quiet"]

OLD, NEW, BARE = "2026-09-01-feat-old", "2026-10-01-feat-new", "2026-10-02-feat-bare"
LIVE = "2026-10-03-feat-live"
OPEN = "2026-10-04-feat-open"
"""The runs as they were named before the branch was converted; below, what they are now."""
A, B, C, D = "2026-09-old", "2026-10-new", "2026-10-bare", "2026-10-open"
C_LIVE = "2026-10-live"


def _put(product: Product, name: str, kind: str, rel: str, text: str) -> None:
    path = product.feature_root(name) / KIND_DIRS[kind] / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture
def world(quiet: Product, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Product:
    """Feature `a`: an archived run with its usage file, archived plan (3 phases) and plan
    journal. `b`: a live run, usage, plan (2 phases) and journal. `c`: an archived run
    with no usage file."""
    monkeypatch.setenv("FR_TRANSCRIPT_ROOT", str(tmp_path / "no-transcripts"))
    monkeypatch.setenv("FR_HOSTNAME", "laptop.example.invalid")
    for name in "abc":
        quiet.feature(name)
    old = SessionEntry(session="s-old", role="main", steps={"implement": _fig(usd=None, turns=12)})
    _put(quiet, "a", "run-archived", f"{OLD}.yaml", V4_CURSOR)
    _put(quiet, "a", "usage-archived", f"{OLD}.yaml", _usage(OLD, [old], version=1))
    for n in ("_meta", "01", "02", "03"):
        _put(quiet, "a", "plan-archived", f"2026-09-01-old-thing/{n}.yaml", "title: x\n")
    _put(
        quiet, "a", "journal-archived", "plans/2026-09-01-old-thing.md",
        _journal("2026-09-01-old-thing", [_finding("o1", 1, "fixed")]),
    )  # fmt: skip
    new = SessionEntry(session="s-new", role="main", steps={"implement": _fig(usd=3.0, turns=40)})
    _put(quiet, "b", "run", f"{NEW}.yaml", V8_CURSOR)
    _put(quiet, "b", "usage", f"{NEW}.yaml", _usage(NEW, [new]))
    for n in ("_meta", "01", "02"):
        _put(quiet, "b", "plan", f"2026-10-01-new-thing/{n}.yaml", "title: x\n")
    _put(
        quiet, "b", "journal", "plans/2026-10-01-new-thing.md",
        _journal("2026-10-01-new-thing", [_finding("a", 1), _finding("b", 2)]),
    )  # fmt: skip
    # `c` is merged: quiet moves nothing when a feature merges (R25), so its runs stay in
    # `runs/` and its usage files in `usage/`. A run with no usage file is backfilled in
    # place; one that has it is left. `d` is not merged: its run is live work, never touched.
    _put(quiet, "c", "run", f"{BARE}.yaml", NO_USAGE_CURSOR)
    _put(quiet, "c", "run", f"{LIVE}.yaml", NO_USAGE_CURSOR.replace(BARE, LIVE))
    _put(quiet, "c", "usage", f"{LIVE}.yaml", _usage(LIVE, [new]))
    quiet.feature("d")
    live = NO_USAGE_CURSOR.replace(BARE, OPEN).replace("feat/bare", "feat/open")
    _put(quiet, "d", "run", f"{OPEN}.yaml", live)
    for name in "abcd":
        quiet.fr_commit(name, f"chore(fr): seed {name}")
    quiet.merge("a")
    quiet.merge("c")
    to_clean(quiet)
    git(quiet.root, "fetch", "-q", "origin")
    return quiet


def _tree(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_the_runs_of_every_feature_are_selected(world: Product) -> None:
    assert select_runs(world.root, "2026-12-01", before=True) == [A, C, C_LIVE, B, D]
    assert select_runs(world.root, "2026-10-01T00:00:00Z", before=True) == [A]
    assert select_runs(world.root, NEW, before=False) == select_runs(world.root, B, before=False)
    assert select_runs(world.root, B, before=False) == [B]


def test_each_runs_cursor_usage_journal_and_phase_count_are_loaded(world: Product) -> None:
    old = load_run_inputs(world.root, OLD)
    new = load_run_inputs(world.root, NEW)
    bare = load_run_inputs(world.root, BARE)

    assert old.cursor is not None and old.cursor["branch"] == "feat/old"
    assert old.usage is not None and old.usage.run in (OLD, A)
    assert [e.id for e in old.journal or []] == ["o1"]
    assert old.plan_phases == 3  # the archived plan's NN.yaml files, not the live plan's
    assert new.usage is not None and [e.id for e in new.journal or []] == ["a", "b"]
    assert new.plan_phases == 2
    assert bare.cursor is not None and bare.usage is None and bare.journal is None


def test_backfill_writes_the_missing_usage_file_below_its_owning_feature_only(
    world: Product,
) -> None:
    before = _tree(world.wt / "features")

    report = backfill(world.root, {"FR_HOSTNAME": "laptop.example.invalid"})

    # a merged feature's own files stay as they were: what is priced later goes in after-merge/
    (target,) = report.written
    assert target == world.wt / "features/2026-10/bare/after-merge/usage/bare.yaml"
    assert load_usage(target) is not None
    after = _tree(world.wt / "features")
    del after[target.relative_to(world.wt / "features").as_posix()]
    assert after == before
    assert git(world.root, "status", "--porcelain", "--untracked-files=all").strip() == ""
    # the other runs that merged already had a usage file, and the two live ones are no backfill's
    assert sorted(report.skipped) == [A, C_LIVE]


def test_backfill_twice_writes_once(world: Product) -> None:
    env = {"FR_HOSTNAME": "laptop.example.invalid"}
    assert len(backfill(world.root, env).written) == 1
    again = backfill(world.root, env)
    assert again.written == [] and C in again.skipped


def test_an_unreadable_fr_branch_refuses_every_read(world: Product) -> None:
    git(world.root, "update-ref", "-d", "refs/remotes/origin/fr")

    with pytest.raises(ViewUnreachable, match="git fetch origin fr"):
        select_runs(world.root, "2026-12-01", before=True)
    with pytest.raises(ViewUnreachable):
        load_run_inputs(world.root, OLD)
    with pytest.raises(ViewUnreachable):
        backfill(world.root, {})


def test_p3_r5_the_run_of_a_feature_merged_after_the_move_is_backfilled_not_silently_skipped(
    world: Product,
) -> None:
    """A run in `runs/` of a merged feature is archived for backfill; an unmerged feature's
    is not (it is live work)."""
    from fr.usage.backfill import _archived_runs

    runs = {(a.feature, a.run): a.usage_kind for a in _archived_runs(world.root)}

    assert runs == {(A, A): "usage", (C, C): "usage", (C, C_LIVE): "usage"}
