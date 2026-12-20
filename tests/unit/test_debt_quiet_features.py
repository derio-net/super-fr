"""`fr debt` and the close-out's owed list read every feature of a quiet repo (spec
2026-12-03-metadata-off-product-branch R5; plan 2026-12-07-readers-and-closeout phase 3).

Under `quiet` a merged feature's journals, spec and run cursor live in its feature root of
`origin/fr`, never in the caller's checkout, which here is `feat/view` and owns none of
them. Every repo is a local sandbox with a bare origin; nothing reaches a network.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.archive import merge_evidence
from fr.artifacts.paths import KIND_DIRS
from fr.closeout import owed_artifacts
from fr.debt import engine
from fr.debt.engine import compute, journal_owed, read_journals
from fr.journal.model import JournalEntry, append_journal_entry, owed_body

from tests.unit.clean_product import to_clean
from tests.unit.placement_product import Product, _home, quiet
from tests.unit.settings_repo import git

__all__ = ["_home", "quiet"]

KEY = "spec:2026-12-01-widget#step4"
SPEC = "2026-12-01-widget-design.md"
NOW = datetime(2030, 1, 1, tzinfo=UTC)


def _entry(kind: str, scope: str, eid: str, body: str = "x") -> JournalEntry:
    return JournalEntry(
        kind=kind,  # type: ignore[arg-type]
        scope=scope,  # type: ignore[arg-type]
        id=eid,
        created="2026-12-01T10:00:00+00:00",
        title=f"{eid} title",
        body=body,
    )


def _put(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def merged_feature(product: Product, name: str = "a") -> Path:
    """Feature *name* merged into main, holding on `origin/fr`: a spec journal with an open
    `owed` entry, a debug journal, a spec whose one plan is archived, that plan's journal
    and a run cursor emitting it."""
    product.feature(name)
    froot = product.feature_root(name)
    jr = froot / KIND_DIRS["journal"]
    owed = owed_body(what="walk it", why="needs main", how="resolve it", key=KEY)
    append_journal_entry(jr / "specs" / "s.md", "s", _entry("owed", "spec", "s-step4", owed))
    append_journal_entry(jr / "debug" / "d.md", "d", _entry("discovery", "debug", "d-1"))
    append_journal_entry(jr / "plans" / "p1.md", "p1", _entry("discovery", "plan", "p1-1"))
    _put(froot / KIND_DIRS["plan"] / "p1" / "_meta.yaml", "schema_version: 2\n")
    _put(
        froot / KIND_DIRS["spec"] / SPEC,
        "# Widget\n\n## Implementation Plans\n\n"
        "| Plan | Repo | File | Depends on |\n|---|---|---|---|\n"
        "| P1 | derio-net/test | p1 | — |\n",
    )
    _put(
        froot / KIND_DIRS["run"] / "r1.yaml",
        "run: r1\nworkflow: fr-goal@1\nbranch: feat/a\nstarted: '2026-12-01T09:00:00Z'\n"
        "cursor: deliver\nsteps:\n  plan:\n    state: done\n"
        f"    emitted: {{plan: {KIND_DIRS['plan']}/p1}}\n  deliver: {{state: done}}\n",
    )
    product.fr_commit(name, "chore(fr): seed")
    product.merge(name)
    to_clean(product)
    git(product.root, "fetch", "-q", "origin")
    return product.feature_root(name)


def test_the_journals_of_a_merged_feature_are_read_from_the_fr_branch(quiet: Product) -> None:
    merged_feature(quiet)
    read = read_journals(quiet.root)

    assert read.unreadable == ()
    here = quiet.feature_root("a").relative_to(quiet.wt)
    assert sorted(p.relative_to(here).as_posix() for p in read.entries) == [
        "debug/d.md", "plans/p1/journal.md", "spec-journal.md"
    ]  # fmt: skip
    items, discharged, unreadable = journal_owed(quiet.root, journals=read)
    assert [i.key for i in items] == [KEY]
    assert (discharged, unreadable) == (set(), [])


def test_the_owed_list_names_the_artifacts_of_a_merged_feature(quiet: Product) -> None:
    froot = merged_feature(quiet)
    evidence = merge_evidence(quiet.root, fetch=False)

    owed = owed_artifacts(quiet.root, evidence).owed

    here = froot.relative_to(quiet.wt)
    got = {(o.kind, o.path.relative_to(here).as_posix()): o.clear for o in owed}
    assert got == {
        ("debug_journal", "debug/d.md"): "fr archive --branch feat/a",
        ("spec", "spec.md"): "fr archive --branch feat/a",
        ("orphan_journal", "plans/p1/journal.md"): "fr archive --branch feat/a",
        ("orphan_run", "runs/r1/run.yaml"): "fr archive --branch feat/a",
    }
    assert {o.feature for o in owed} == {quiet.feature_id("a")}


def test_p3_r4_a_merged_quiet_feature_with_a_live_plan_is_owed_not_held(quiet: Product) -> None:
    """Quiet never moves a plan into `implemented/` (R25): a merged feature's live plan
    is what done means, so its spec is owed (cleared by its `merged:` record) and no row
    reads as "unresolved locally"."""
    merged_feature(quiet)

    result = owed_artifacts(quiet.root, merge_evidence(quiet.root, fetch=False))

    assert result.held == ()
    assert [o.kind for o in result.owed if o.kind == "spec"] == ["spec"]


def test_p3_r1_a_tree_path_leaving_the_scratch_root_is_refused_by_the_consumer(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    from fr import closeout
    from fr.settings import SettingsError

    feature = SimpleNamespace(feature="a", root=Path("x"), branch="feat/a")
    monkeypatch.setattr(
        closeout,
        "_merged_feature_trees",
        lambda root, early_runs: [(feature, {"../escape.md": "x"})],
    )
    with pytest.raises(SettingsError, match="outside"):
        closeout._owed_in_features(quiet.root)


def test_an_unmerged_feature_owes_nothing(quiet: Product) -> None:
    merged_feature(quiet)
    quiet.feature("b")
    _put(quiet.feature_root("b") / "debug" / "x.md", "# x\n")
    quiet.fr_commit("b", "chore(fr): seed b")
    git(quiet.root, "fetch", "-q", "origin")

    owed = owed_artifacts(quiet.root, merge_evidence(quiet.root, fetch=False)).owed

    assert {o.feature for o in owed} == {quiet.feature_id("a")}


def test_the_run_branches_of_every_feature_are_seen(quiet: Product) -> None:
    merged_feature(quiet)

    assert engine._run_branches(quiet.root) == {"p1": "feat/a"}


def test_a_spec_heading_near_miss_of_another_feature_is_reported(quiet: Product) -> None:
    froot = merged_feature(quiet)
    _put(froot / "spec.md", "# Bad\n\n## Test plan\n\n- x\n")
    quiet.fr_commit("a", "chore(fr): near miss")
    git(quiet.root, "fetch", "-q", "origin")

    problems = engine.spec_heading_problems(quiet.root)

    assert len(problems) == 1 and "/a/spec.md:3:" in problems[0]


def test_compute_lists_the_owed_entry_of_another_feature(quiet: Product) -> None:
    merged_feature(quiet)

    report = compute(quiet.root, forge=None, now=NOW)

    assert [o.key for o in report.owed] == [KEY]
    assert report.sources["journals"].state == "read"


def test_an_unreadable_fr_branch_makes_the_journals_unavailable_never_zero(
    quiet: Product,
) -> None:
    merged_feature(quiet)
    git(quiet.root, "update-ref", "-d", "refs/remotes/origin/fr")

    report = compute(quiet.root, forge=None, now=NOW)

    status = report.sources["journals"]
    assert status.state == "unavailable"
    assert "origin/fr" in status.why and "git fetch origin fr" in status.why
    assert report.sources["specs"].state == "unavailable"
    with pytest.raises(engine.ViewUnreachable):
        read_journals(quiet.root)


def test_the_merge_age_of_a_plan_is_its_features_merge_commit(quiet: Product) -> None:
    from tests.unit.test_placement_merged_archive import PLAN, _complete_plan

    quiet.feature("a")
    _complete_plan(quiet.feature_root("a"))
    quiet.fr_commit("a", "chore(fr): plan")
    merge_sha = quiet.merge("a")
    when = datetime.fromisoformat(git(quiet.root, "log", "-1", "--format=%cI", merge_sha).strip())
    # a later commit on the plan's own path must not move the age
    to_clean(quiet)
    fid = quiet.feature_id("a")
    quiet.write("a", {f"plans/{PLAN.partition('-a')[0]}/touch.txt": "later\n"})
    git(quiet.root, "fetch", "-q", "origin")
    assert quiet.view().get(fid) is not None

    report = compute(quiet.root, forge=None, now=NOW)

    (plan,) = report.plans.archivable
    assert plan.merged_at == when.isoformat()
