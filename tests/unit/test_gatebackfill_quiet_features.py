"""`fr status`, gate backfill and `fr gate pass` find another feature's run, spec and plan
under a quiet repo (spec 2026-12-03-metadata-off-product-branch R5; plan
2026-12-07-readers-and-closeout phase 3, task 2).

Feature `a` is merged and holds its artifacts on `origin/fr` only; the caller is on
`feat/view`, which owns none of them. Every repo is a local sandbox with a bare origin.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fr.acceptance.fold import clear_fold_cache
from fr.artifacts.paths import ARTIFACT_ROOT, KIND_DIRS
from fr.cli import app
from fr.gatebackfill import candidates, delivery, render, trackers
from fr.gatebackfill.candidates import Candidate
from fr.gatebackfill.forge import Git
from fr.run.cursors import every_cursor
from typer.testing import CliRunner

from tests.unit.clean_product import to_clean
from tests.unit.gatebackfill_fixtures import FakeForge
from tests.unit.placement_product import Product, _home, calendar, quiet
from tests.unit.settings_repo import feature_id_of, git
from tests.unit.test_debt_quiet_features import KEY, SPEC, merged_feature

__all__ = ["_home", "calendar", "quiet"]

SLUG = SPEC.removesuffix(".md").removesuffix("-design")
A = f"{SPEC[:7]}-a"  # converted from the old layout: named by its dated spec, not by today


def _b() -> str:
    """Feature `b` is started in the clean layout, by `_with_plan`."""
    return feature_id_of("b")


def _plan() -> str:
    return f"{_b()}--b"


def _world(product: Product) -> Path:
    """Feature `a` merged, holding the debt-test artifacts and a complete plan."""
    froot = merged_feature(product)
    return froot


def _with_plan(product: Product) -> None:
    to_clean(product)
    product.feature("b")
    product.complete_plan("b")
    (run := product.at("b", "run")).parent.mkdir(parents=True)
    run.write_text(
        f"run: {_b()}\nworkflow: fr-goal@1\nbranch: feat/b\nstarted: '2026-12-01T09:00:00Z'\n"
        "cursor: plan\nsteps:\n  plan:\n    state: done\n"
        "    emitted: {plan: plans/b}\n"
    )
    product.fr_commit("b", "chore(fr): seed b")
    product.merge("b")
    git(product.root, "fetch", "-q", "origin")


def _status(root: Path, *argv: str):  # type: ignore[no-untyped-def]
    clear_fold_cache()
    return CliRunner().invoke(app, ["status", *argv], env={**os.environ, "FR_REPO_ROOT": str(root)})


def test_status_lists_another_features_owed_artifacts_and_its_archive_command(
    quiet: Product,
) -> None:
    _world(quiet)
    _with_plan(quiet)

    result = _status(quiet.root)

    assert result.exit_code == 0, result.output
    flat = " ".join(result.output.split())
    assert "fr archive --branch feat/b" in flat  # the archivable plan of feature b
    assert f"fr archive {ARTIFACT_ROOT}/plans" not in flat
    # feature a's debug journal, spec, orphan journal and run, and feature b's run: a merged
    # feature owes its live artifacts until its `merged:` record (R25), which neither has
    assert "owed (5)" in flat
    assert flat.count("fr archive --branch feat/a") == 4


@pytest.mark.usefixtures("calendar")
def test_the_spec_of_another_feature_is_found(quiet: Product) -> None:
    _world(quiet)

    found = candidates.find_spec(quiet.root, SLUG)

    assert found is not None and Path(found).name == f"{A}.md"
    assert "Implementation Plans" in (quiet.root / found).read_text()
    assert candidates.find_spec(quiet.root, "no-such-slug") is None


def test_a_journal_key_of_another_feature_resolves(quiet: Product) -> None:
    _world(quiet)

    command = trackers._journal_resolve(quiet.root, KEY)

    assert command is not None
    assert f"--scope spec --slug {SLUG} --id s-step4 --state fixed" in command


@pytest.mark.usefixtures("calendar")
def test_every_cursor_reads_every_features_cursors(quiet: Product) -> None:
    _world(quiet)
    _with_plan(quiet)

    got = every_cursor(quiet.root)

    # a run is named by its own id, not by the clean layout's `<month>-<folder>` (#2000)
    assert [(f, r) for f, r, _ in got] == [(A, "r1"), (_b(), _b())]
    assert all("workflow: fr-goal@1" in text for _, _, text in got)
    assert trackers.runs_by_head(quiet.root) == {"feat/a": ["r1"], "feat/b": [_b()]}
    index = delivery.DeliveryCache().cursors(quiet.root)
    assert (frozenset({"p1"}), frozenset(), "feat/a") in index


def test_the_run_of_another_feature_is_found_for_a_gate_pass(quiet: Product) -> None:
    from fr.commands import gate_cmd

    _world(quiet)

    state = gate_cmd._run_for(quiet.root, None, "feat/a")

    assert state is not None and state.run == "r1"


def test_the_delivering_pr_of_a_plan_comes_through_the_features_owner_branch(
    quiet: Product,
) -> None:
    _with_plan(quiet)
    forge = FakeForge()
    forge.add_pr(7)
    forge.by_head["feat/b"] = [7]
    cand = Candidate(key=f"plan:{_plan()}#p1", source="plan", title="t", plans=(_plan(),))
    chain = delivery._Chain(
        quiet.root, forge, Git(quiet.root), "origin/main", delivery.DeliveryCache()
    )

    got = chain.by_commit(cand)

    assert got is not None and got.pr is not None
    assert (got.pr.number, got.pr.basis) == (7, "commit")
    assert ("prs_by_head", "feat/b") in forge.calls


@pytest.mark.usefixtures("calendar")
def test_the_delivering_pr_of_a_spec_comes_through_its_run_or_its_feature(quiet: Product) -> None:
    _world(quiet)
    _with_plan(quiet)
    spec = candidates.row_spec(quiet.root, (f"spec:{A}#R1",))
    forge = FakeForge()
    forge.add_pr(8)
    forge.by_head["feat/a"] = [8]
    cand = Candidate(key="row:r", source="row", title="t", spec_rel=spec)
    cache = delivery.DeliveryCache()
    chain = delivery._Chain(quiet.root, forge, Git(quiet.root), "origin/main", cache)

    by_feature = chain.by_commit(cand)
    cache._cursors = [(frozenset(), frozenset({f"{A}.md"}), "feat/a")]
    by_run = chain.by_run(cand)

    assert by_feature is not None and by_feature.pr is not None and by_feature.pr.number == 8
    assert by_run is not None and by_run.pr is not None and by_run.pr.number == 8


def test_first_add_reads_every_place_the_plan_had_on_the_fr_branch(quiet: Product) -> None:
    from fr.placement.view import placement_view

    _with_plan(quiet)
    view = placement_view(quiet.root)
    fr_git = Git(view.repo)

    sha = fr_git.first_add(view.ref or "", *view.first_places("plan", _plan(), feature=_b()))
    other = Git(quiet.root).first_add("origin/main", f"{KIND_DIRS['plan']}/{_plan()}")

    assert sha is not None
    assert other is None  # the product's own history holds no fr file under quiet


def test_the_age_and_ticks_of_another_features_plan_are_read(quiet: Product) -> None:
    _with_plan(quiet)

    manual, ticked, archived = candidates._phase_facts(quiet.root, _plan(), 1)
    age = candidates._age_days(
        Git(quiet.root), "origin/main", quiet.root, _plan(), datetime.now(UTC)
    )

    assert manual is not None and not archived  # the plan was read, not "unreadable"
    assert ticked != "" and age is not None and age >= 0


def test_an_unreadable_fr_branch_refuses_the_cursor_read(quiet: Product) -> None:
    from fr.artifacts.view import ViewUnreachable

    _world(quiet)
    git(quiet.root, "update-ref", "-d", "refs/remotes/origin/fr")

    with pytest.raises(ViewUnreachable, match="git fetch origin fr"):
        every_cursor(quiet.root)


def test_p3_r2_a_materialised_file_cannot_leave_the_scratch_directory() -> None:
    from fr.gatebackfill.features import Held, materialised
    from fr.settings import SettingsError

    for rel in ("../../escape.md", "sub/.git/config"):
        with pytest.raises(SettingsError, match="outside"):
            materialised("spec", Held("a", "x.md", {rel: "owned"}), folder=True)


def test_p3_r3_a_journal_in_a_directory_that_is_no_scope_prints_no_command(
    quiet: Product,
) -> None:
    from fr.journal.model import append_journal_entry, owed_body

    from tests.unit.test_debt_quiet_features import _entry

    _world(quiet)
    to_clean(quiet)
    quiet.feature("c")
    key = "spec:2026-12-01-evil#step1"
    body = owed_body(what="w", why="y", how="h", key=key)
    path = quiet.feature_root("c") / KIND_DIRS["journal"] / "$(touch pwned)" / "z.md"
    append_journal_entry(path, "z", _entry("owed", "spec", "z-step1", body))
    quiet.fr_commit("c", "chore(fr): evil")
    quiet.merge("c")
    git(quiet.root, "fetch", "-q", "origin")

    assert trackers._journal_resolve(quiet.root, key) is None
    assert "$(" not in (trackers._journal_resolve(quiet.root, KEY) or "")


@pytest.mark.usefixtures("calendar")
def test_p3_r6_a_printed_command_never_names_a_scratch_path(quiet: Product) -> None:
    _world(quiet)
    _with_plan(quiet)

    spec_cmd = trackers.discharge_command(f"spec:{SLUG}#step9", repo_root=quiet.root)
    journal_cmd = trackers._journal_resolve(quiet.root, KEY) or ""
    plan_dir, plan_note = render.plan_ref(quiet.root, _plan())

    for text in (spec_cmd, journal_cmd, plan_dir, plan_note):
        assert "fr-features-" not in text
        assert "/tmp" not in text and "/var/" not in text
    assert "--spec '<spec>'" in spec_cmd
    assert f"feature {A}" in spec_cmd and "feat/a" in spec_cmd
    assert f"feature {A}" in journal_cmd  # another feature's journal: say whose it is
    assert (plan_dir, _b() in plan_note) == ("<plan-dir>", True)


def test_p3_r7_the_run_a_backfill_command_names_resolves_for_the_gate_pass(
    quiet: Product,
) -> None:
    """The tracker prints `--run <id>` from `runs_by_head`, which reads every feature's
    cursor; `fr gate pass --run <id>` must read the same set, not only this checkout's."""
    import click
    from fr.commands import gate_cmd

    _world(quiet)
    printed = trackers.pass_command(
        "ops-post", 7, run_id=trackers.run_for_head(quiet.root, "feat/a")
    )
    assert "--run r1" in printed

    assert gate_cmd._run_for(quiet.root, "r1", "feat/a").run == "r1"  # type: ignore[union-attr]
    with pytest.raises((click.exceptions.Exit, SystemExit)):
        gate_cmd._run_for(quiet.root, "no-such-run", "feat/a")
