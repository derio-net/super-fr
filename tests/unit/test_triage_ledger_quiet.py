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
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT, KIND_DIRS
from fr.run.model import RunState, StepRecord, dump_run_state
from fr.triage import ledger
from fr.triage.batch_drive_types import GatedRow
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.model import PullRequest

from tests.unit.acceptance_helpers import write_fragments
from tests.unit.placement_product import Product, _home, quiet
from tests.unit.requirements_support import row
from tests.unit.settings_repo import feature_id_of
from tests.unit.test_triage_exit_gates_drive import ISSUE

__all__ = ["_home", "quiet"]

SPEC = f"{ARTIFACT_ROOT}/specs/s.md"
PLAN = f"{ARTIFACT_ROOT}/plans/p"
BRANCH = "feat/a"
SECTION = "strategy: candidate\n- r-live: live — needs the merged build\n"


def _put(product: Product, name: str, rel: str, text: str) -> None:
    path = product.feature_root(name) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def quiet_feature(
    product: Product, name: str = "a", *, run: bool = True, spec: str = SPEC, plan: str = PLAN
) -> Checkout:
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
    _put(product, name, f"{PLAN}/_meta.yaml", f"schema_version: 1\nspec: {SPEC}\n")
    phase = {"phase": {"number": 1, "title": "t", "tag": "agentic", "files": ["a.py", "b/*.py"]}}
    _put(product, name, f"{PLAN}/01.yaml", yaml.safe_dump(phase))
    live = {**row(SPEC, rid="r-live"), "issues": [ISSUE], "status": "walk-owed"}
    write_fragments(froot, [live], repo="t/t", feature="s")
    if run:
        steps = {
            "brainstorm": StepRecord(state="done", emitted={"spec": spec}),
            "plan": StepRecord(state="done", emitted={"plan": plan}),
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


def test_with_blockers_the_plan_and_its_ops_are_read_from_the_fr_branch(
    quiet: Product,
) -> None:
    """The fr branch's plan holds an op and its row is unwalked: the exact blockers are those
    two lines, and a read without `blockers=True` computes none."""
    checkout = quiet_feature(quiet)
    ops = "schema_version: 1\nops:\n  - id: k\n    summary: s\n    phase: post-merge\n"
    _put(quiet, "a", f"{PLAN}/ops.yaml", ops)
    quiet.fr_commit("a", "chore(fr): an op", push=True)
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)

    held = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True)

    assert held.blockers_unknown == {}
    assert dict(held.blockers) == {
        "ops-post": ("op k [post-merge]: never checked",),
        "tester": ("row r-live (tester): no walk (status walk-owed)",),
    }
    assert ledger.gated_rows_at(checkout, "origin/main", BRANCH).blockers == {}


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


# --- an open PR's cursor, plan overlap, drift and the anchor, by head branch (R4) --------


def _pr(checkout: Checkout) -> PullRequest:
    head = checkout.rev_parse("origin/feat/a")
    return PullRequest(repo="t/t", number=9, title="t", state="OPEN", is_draft=False, url="u",
                       head_ref=BRANCH, head_oid=head)  # fmt: skip


def test_an_open_prs_cursor_is_read_from_the_fr_branch_by_its_head_branch(
    quiet: Product,
) -> None:
    from fr.triage.cursor import read_cursor
    from fr.triage.model import CursorPosition

    checkout = quiet_feature(quiet)

    got = read_cursor(checkout, _pr(checkout))

    assert got.read == "read", got
    # the plan it records is read on the fr branch too, and has no pre-merge op (R29b, p1-r4)
    assert got.position == CursorPosition(run="r1", step="deliver", kind="none", pre_ops=False)


def test_the_plan_files_of_a_quiet_batch_are_read_from_the_fr_branch(quiet: Product) -> None:
    from fr.triage.plan_overlap import PlanPaths, read_plan_paths

    checkout = quiet_feature(quiet)

    assert read_plan_paths(checkout, BRANCH) == PlanPaths(("a.py", "b/*.py"), PLAN)
    assert read_plan_paths(checkout, "feat/other").__class__.__name__ == "Unread"


def test_the_run_version_of_a_pr_whose_diff_holds_no_cursor_is_read_from_the_view(
    quiet: Product,
) -> None:
    from fr.triage import drift

    checkout = quiet_feature(quiet)

    assert drift.cursor_for(checkout.view(), BRANCH) == ("r1", None)
    assert drift.cursor_for(checkout.view(), "feat/other") is None


def test_a_quiet_prs_anchor_is_its_spec_when_the_diff_names_none(quiet: Product) -> None:
    from fr.triage.collect import _anchor_pr

    checkout = quiet_feature(quiet)

    files = {"files": [{"path": "a.txt"}]}
    got = _anchor_pr(object(), _pr(checkout), files, lambda repo: checkout.view())  # type: ignore[arg-type]
    none = _anchor_pr(object(), _pr(checkout), {"files": []}, lambda repo: None)  # type: ignore[arg-type]

    assert (got.anchor, got.anchor_path) == (
        "spec",
        f"{ARTIFACT_ROOT}/specs/{feature_id_of('a')}.md",
    )
    assert "## Verification" in (got.anchor_body or "")
    assert none.anchor_reason == "no clone of t/t: intent not read"  # asked, no clone: unread


def test_the_closeout_cursor_lookup_reads_every_feature_of_the_fr_branch(quiet: Product) -> None:
    from fr.triage.wave_driver_items import _cursors

    checkout = quiet_feature(quiet)

    docs = _cursors(checkout.view())

    assert [d["run"] for d in docs if isinstance(d, dict)] == ["r1"]


# --- review p2-r1: the exit's configuration is the config space's, not the product's -----


@pytest.fixture
def quiet_gates_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Product:
    """A quiet repo whose `fr-config` branch (not the product, which holds no `.fr/`) says
    `artifacts.gates: off`."""
    from fr.artifacts.paths import space_for

    from tests.unit.settings_repo import git, make_repo
    from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET + "artifacts:\n  gates: off\n")
    git(repo, "checkout", "-q", "-b", "feat/view")
    monkeypatch.chdir(repo)
    return Product(repo, space_for(repo))


def test_the_exit_reads_the_configuration_of_the_config_space(
    quiet_gates_off: Product,
) -> None:
    checkout = quiet_feature(quiet_gates_off)

    read = ledger.gated_rows_at(checkout, "origin/main", BRANCH)

    assert read.run == "r1"
    assert read.rows == () and read.run_gate == "none"  # `gates: off` on fr-config holds


# --- review p2-r2: a cursor names artifacts, never configuration ---------------------------


@pytest.mark.parametrize(
    ("spec", "plan", "what"),
    [
        (".fr/settings.yaml", PLAN, "spec"),
        (f"{ARTIFACT_ROOT}/specs/../../../.fr/settings.yaml", PLAN, "spec"),
        (SPEC, ".fr/verifications", "plan"),
        (SPEC, f"{ARTIFACT_ROOT}/plans/../../../.fr", "plan"),
    ],
)
def test_a_cursor_naming_a_path_outside_its_kind_directory_is_refused(
    quiet: Product, spec: str, plan: str, what: str
) -> None:
    checkout = quiet_feature(quiet, spec=spec, plan=plan)

    with pytest.raises(TriageError, match=rf"{what} .*outside"):
        ledger.gated_rows_at(checkout, "origin/main", BRANCH)
    with pytest.raises(TriageError, match=rf"{what} .*outside"):
        ledger.closeout_read(checkout, "origin/main", BRANCH, "t/t")


# --- review p2-r4: the driver's own ledger path, end to end on the real git view -----------
# (a drive pass cannot run in a scenario: it needs a forge, a fake `gh` whose captured routes
# are the repo's alone. The driver's reads of a merged PR's rows, `triage_drive_loose._read`,
# are exercised here over a real quiet clone instead; the scenario covers `release status`.)


class _Driver:
    def __init__(self, root: Path) -> None:
        self.root, self.reported = root, []

    def path_of(self, repo: str) -> Path:
        return self.root

    def _fetched_reader(self, repo: str) -> Checkout:
        return Checkout(self.root)

    def _report_once(self, key: str, message: str) -> None:
        self.reported.append(message)


def test_the_drivers_loose_ledger_reads_the_quiet_row_and_refuses_without_origin_fr(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    from fr.commands import triage_batch_cmd, triage_drive_loose

    monkeypatch.setattr(triage_batch_cmd, "_checkout_refusal", lambda path, repo: None)
    quiet_feature(quiet)
    loose = SimpleNamespace(repo="t/t", head_ref=BRANCH, number=7)
    driver = _Driver(quiet.root)

    got = triage_drive_loose._read(driver, loose, {})  # type: ignore[arg-type]

    assert got is not None and got.rows == (
        GatedRow("r-live", "tester", walked=False, issues=(ISSUE,)),
    )
    subprocess.run(
        ["git", "update-ref", "-d", "refs/remotes/origin/fr"], cwd=quiet.root, check=True
    )
    again = triage_drive_loose._read(driver, loose, {})  # type: ignore[arg-type]
    assert again is None
    assert len(driver.reported) == 1 and "origin/fr" in driver.reported[0]
