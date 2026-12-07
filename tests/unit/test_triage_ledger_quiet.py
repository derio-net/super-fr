"""The driver reads a quiet repo's runs from the fr branch (spec
2026-12-03-metadata-off-product-branch R4; plan 2026-12-07-readers-and-closeout phase 2).

Under `quiet` a feature's run cursor, spec, plan, journals and acceptance fragment live
in the feature root of `origin/fr`, never on the product's default branch. Every repo here
is a local sandbox with a bare origin; nothing reaches a network.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import KIND_DIRS
from fr.run.model import RunState, StepRecord, dump_run_state
from fr.triage import ledger
from fr.triage.batch_drive_types import GatedRow
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout

from tests.unit.acceptance_helpers import write_fragments
from tests.unit.requirements_support import row
from tests.unit.test_placement_merged import Product, _home, quiet
from tests.unit.test_triage_exit_gates_drive import ISSUE

__all__ = ["_home", "quiet"]

SPEC = "docs/superpowers/specs/s.md"
PLAN = "docs/superpowers/plans/p"
BRANCH = "feat/a"
SECTION = "strategy: candidate\n- r-live: live — needs the merged build\n"


def _put(product: Product, name: str, rel: str, text: str) -> None:
    path = product.feature_root(name) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def quiet_feature(product: Product, name: str = "a", *, run: bool = True) -> Checkout:
    """Feature *name* on `feat/<name>` holding a run cursor, its spec, a plan, a spec
    journal and a fragment with one gated row, all on `origin/fr` and none on `main`."""
    product.feature(name)
    froot = product.feature_root(name)
    _put(
        product,
        name,
        SPEC,
        f"# Spec\n\n## Requirements\n\nR1. x\n\n## Verification\n\n{SECTION}",
    )
    _put(product, name, f"{PLAN}/_prose.md", "# p\n")
    live = {**row(SPEC, rid="r-live"), "issues": [ISSUE], "status": "walk-owed"}
    write_fragments(froot, [live], repo="t/t", feature="s")
    if run:
        steps = {
            "brainstorm": StepRecord(state="done", emitted={"spec": SPEC}),
            "plan": StepRecord(state="done", emitted={"plan": PLAN}),
        }
        state = RunState(
            run="r1", workflow="fr-goal@1", branch=f"feat/{name}",
            started="2026-10-01T00:00:00Z", cursor="deliver", steps=steps,
        )  # fmt: skip
        _put(product, name, f"{KIND_DIRS['run']}/r1.yaml", dump_run_state(state))
    product.fr_commit(name, "chore(fr): run", push=True)
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=product.root, check=True)
    return Checkout(product.root)


def test_the_gated_rows_of_a_quiet_run_are_read_from_the_fr_branch(quiet: Product) -> None:
    checkout = quiet_feature(quiet)

    read = ledger.gated_rows_at(checkout, "origin/main", BRANCH)

    assert read.rows == (GatedRow("r-live", "tester", walked=False, issues=(ISSUE,)),)
    assert read.run == "r1"


def test_the_closeout_read_names_a_quiet_run(quiet: Product) -> None:
    checkout = quiet_feature(quiet)

    got = ledger.closeout_read(checkout, "origin/main", BRANCH, "t/t")

    assert got.run == "r1"
    assert got.rows == (GatedRow("r-live", "tester", walked=False, issues=(ISSUE,)),)


def test_with_blockers_the_spec_and_plan_journals_are_read_from_the_fr_branch(
    quiet: Product,
) -> None:
    checkout = quiet_feature(quiet)
    _put(quiet, "a", f"{KIND_DIRS['journal-specs']}/s.md", "")
    quiet.fr_commit("a", "chore(fr): journals", push=True)
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)

    read = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True)

    assert read.run == "r1"
    assert read.blockers_unknown == {} or all(read.blockers_unknown.values())


def test_a_branch_no_run_names_reads_no_run_only_when_the_fr_branch_was_read(
    quiet: Product,
) -> None:
    checkout = quiet_feature(quiet)

    assert ledger.gated_rows_at(checkout, "origin/main", "feat/other") == ledger.NO_RUN
    assert ledger.closeout_read(checkout, "origin/main", "feat/other", "t/t").run is None


def test_an_unreadable_fr_branch_is_a_triage_error_never_no_run(quiet: Product) -> None:
    checkout = quiet_feature(quiet)
    subprocess.run(
        ["git", "update-ref", "-d", "refs/remotes/origin/fr"], cwd=quiet.root, check=True
    )

    with pytest.raises(TriageError, match=r"quiet.*origin/fr"):
        ledger.gated_rows_at(checkout, "origin/main", BRANCH)
    with pytest.raises(TriageError, match=r"quiet.*origin/fr"):
        ledger.closeout_read(checkout, "origin/main", BRANCH, "t/t")
    with pytest.raises(TriageError, match=r"quiet.*origin/fr"):
        ledger.read_cursors(checkout, "origin/main")
