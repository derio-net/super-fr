"""A run, a spec and a plan are found by their id from any checkout of the repo, and a rename
reopens nothing that was recorded (spec 2026-12-12-fr-branch-layout R11, R12, R24; gh#2007).

Every repo is a local sandbox; nothing reaches a forge.
"""

from __future__ import annotations

import ast
from pathlib import Path

import fr
import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.ops import placement as ops_placement
from fr.ops.evidence import JournalEvidence
from fr.ops.holds import gate_items
from fr.run.cursors import find_run
from typer.testing import CliRunner

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import _fold, _gated, _merged_pr, _st, _walked
from tests.unit.settings_repo import git
from tests.unit.test_ops_prove import Prompt, prompt

__all__ = ["clean_quiet", "prompt"]

OLD_SPEC, OLD_PLAN, OLD_RUN = "2026-12-01-a", "2026-12-01-a", "2026-12-01-feat-a"
"""What the spec, plan and run of the feature were called before the branch was converted."""
SPEC = """---
fr_schema: 3
---
# A

## Requirements

| Req | What |
|---|---|
| R1 | it holds |

## Test Plan

1. [ops-post] Look at the page.

## Verification

| Surface | Strategy |
|---|---|
| ops | live |
"""
OPS = """schema_version: 1
ops:
  - id: rehearse
    summary: Rehearse the move
    phase: post-merge
    check: proof
  - id: click-ui
    summary: Click the toggle
    phase: post-merge
    commands: [open the page]
"""
ROW = {
    "id": "it-holds",
    "capability": "a",
    "acceptance": "it holds",
    "status": "walk-owed",
    "levels": {},
    "notes": "n",
    "verify": "live",
}


def _formerly(product: CleanProduct, formerly: dict[str, object]) -> str:
    """`feature.yaml` of the feature `a`, with what its artifacts were called before."""
    data = yaml.safe_load((product.feature_root("a") / "feature.yaml").read_text())
    return yaml.safe_dump({**data, "formerly": formerly}, sort_keys=False)


def _cursor(run: str, spec: str, plan: str) -> str:
    return (
        f"run: {run}\nworkflow: fr-goal@1\nbranch: feat/a\nstarted: '2026-12-01T09:00:00Z'\n"
        "cursor: deliver\nsteps:\n"
        f"  brainstorm: {{state: done, emitted: {{spec: {spec}}}}}\n"
        f"  plan: {{state: done, emitted: {{plan: {plan}}}}}\n"
        "  deliver: {state: pending}\n"
    )


@pytest.fixture
def quiet(
    clean_quiet: CleanProduct, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, prompt: Prompt
) -> CleanProduct:
    """The feature `a` of `feat/a`: a spec, a plan with two ops and a run that emitted both."""
    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    monkeypatch.setattr("fr.ops.profile.in_ops_profile", lambda *a, **k: True)
    monkeypatch.setattr("fr.ops.load._tip_text", lambda *a, **k: None)  # no `.fr/ops.yaml`
    monkeypatch.setattr("fr.ops.trust.repo_key", lambda _root: "work")  # no forge names it
    clean_quiet.feature("a")
    clean_quiet.complete_plan("a")
    clean_quiet.write_fragment("a", rows=[ROW])
    run = _cursor(clean_quiet.feature_id("a"), "spec.md", "plans/a")
    files = {"spec.md": SPEC, "plans/a/ops.yaml": OPS, "runs/a/run.yaml": run}
    clean_quiet.write("a", files)
    git(clean_quiet.root, "fetch", "-q", "origin")
    return clean_quiet


@pytest.fixture
def converted(quiet: CleanProduct) -> CleanProduct:
    """The same, whose run, spec and plan had other names before the branch was converted: the
    cursor keeps the paths it named them by."""
    names = {"features": ["feat__a"], "spec": OLD_SPEC, "plans": {"a": OLD_PLAN},
             "runs": {"a": OLD_RUN}}  # fmt: skip
    old_spec, old_plan = (f"{ARTIFACT_ROOT}/{p}" for p in (f"specs/{OLD_SPEC}-design.md",
                                                           f"plans/{OLD_PLAN}"))  # fmt: skip
    run = _cursor(OLD_RUN, old_spec, old_plan)
    quiet.write("a", {"feature.yaml": _formerly(quiet, names), "runs/a/run.yaml": run})
    return quiet


def _fr(at: Path, *argv: str, code: int = 0) -> str:
    result = CliRunner().invoke(app, list(argv), env={"FR_REPO_ROOT": str(at)})
    assert result.exit_code == code, (argv, result.output, result.exception)
    return " ".join(result.output.split())


def _grant(at: Path, plan_dir: Path, plan: str) -> None:
    """The operator's grant for the plan's ops, as `fr ops trust` keeps it, in the test's own
    trust directory."""
    from fr.ops import trust
    from fr.ops.load import load_ops, load_ops_config

    tree = dict(sorted({**trust.head_tree(at), **trust.artifact_tree(at, plan_dir)}.items()))
    ops, digest = load_ops(plan_dir, at).ops, trust.tree_digest(tree)
    fp = trust.fingerprint(ops, load_ops_config(at), at, code_tree=digest)
    owner = HostWorktreeTarget(at).up(profile=None, branch="feat/a").worktree
    trust.grant_trust(Path(owner), plan, fp, tree=tree)


@pytest.fixture(params=["base clone", "another feature's workspace", "detached"])
def checkout(
    request: pytest.FixtureRequest,
    converted: CleanProduct,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    git(converted.root, "checkout", "-q", "main")
    at = converted.root
    if request.param == "detached":
        at = tmp_path / "detached"
        git(converted.root, "worktree", "add", "-q", "--detach", str(at), "main")
    elif request.param != "base clone":
        up = HostWorktreeTarget(converted.root).up(profile=None, branch="feat/other")
        at = Path(up.worktree)
        monkeypatch.chdir(at)
        _fr(at, "change", "add", "--bump", "patch", "--summary", "its own feature")
    monkeypatch.chdir(at)
    return at


def test_a_run_a_spec_and_a_plan_are_found_by_either_id_from_any_checkout(
    converted: CleanProduct, checkout: Path
) -> None:
    fid = converted.feature_id("a")
    for run in (fid, fid.replace("-a", "/a"), OLD_RUN):
        assert "feat/a" in _fr(checkout, "run", "status", run), run
    for spec in (fid, f"{fid[:7]}/{fid[8:]}", OLD_SPEC):
        shown = Path(_fr(checkout, "spec", "show", spec, "--path"))
        assert shown == converted.feature_root("a") / "spec.md", spec
    _grant(checkout, converted.at("a", "plan", "a"), f"{fid}--a")
    for plan in (f"{fid}--a", OLD_PLAN, f"{ARTIFACT_ROOT}/plans/{OLD_PLAN}"):
        assert "rehearse" in _fr(checkout, "ops", "status", "--plan", plan, code=1), plan
        assert _fr(checkout, "pickup", plan, "--phase", "1"), plan


def test_a_schema_2_run_read_from_a_detached_checkout_waits_on_no_publication(
    quiet: CleanProduct, tmp_path: Path
) -> None:
    """A detached checkout reads a temporary copy of the pushed `fr` branch: no write of its own
    can be interrupted there and none waits to publish from it, so a schema-2 run reads as it
    is. The placement walk on the shipped schema 2 found `fr run status` printing only
    "uncommitted cursor bytes" there (review p5-r7)."""
    from fr.run.publication import waiting

    at = tmp_path / "detached"
    git(quiet.root, "checkout", "-q", "main")
    git(quiet.root, "worktree", "add", "-q", "--detach", str(at), "main")
    state = find_run(at, quiet.feature_id("a")).model_copy(update={"workflow": "fr-goal@2"})
    assert waiting(at, state) is None


def test_every_cursor_names_a_converted_run_by_its_own_id(converted: CleanProduct) -> None:
    """The reader of every run (`fr gate pass --run`'s fallback, the gate backfill) names a
    converted run by the id it carries and had, not by the name the layout files it under; a
    cursor whose field is an id its file never had keeps the file's name, so `--run` cannot
    reach it by the forged one."""
    from fr.run.cursors import every_cursor

    fid = converted.feature_id("a")
    git(converted.root, "checkout", "-q", "main")
    assert [(f, r) for f, r, _ in every_cursor(converted.root)] == [(fid, OLD_RUN)]
    forged = _cursor("2026-12-01-feat-elsewhere", "spec.md", "plans/a")
    git(converted.root, "checkout", "-q", "feat/a")
    converted.write("a", {"runs/a/run.yaml": forged})
    git(converted.root, "checkout", "-q", "main")
    assert [(f, r) for f, r, _ in every_cursor(converted.root)] == [(fid, fid)]


def test_a_cursor_naming_its_run_by_an_alias_is_named_by_the_file(
    converted: CleanProduct,
) -> None:
    """`2026-12/a` is an alias the layout accepts for the run `2026-12-a`, but no run id: the
    readers of every run name that cursor by its file, and the gate backfill prints no `--run`
    from it (review d-r2, d-r3)."""
    from fr.gatebackfill.trackers import runs_by_head
    from fr.run.cursors import every_cursor

    fid = converted.feature_id("a")
    alias = f"{fid[:7]}/{fid[8:]}"
    git(converted.root, "checkout", "-q", "feat/a")
    converted.write("a", {"runs/a/run.yaml": _cursor(alias, "spec.md", "plans/a")})
    git(converted.root, "checkout", "-q", "main")
    assert [(f, r) for f, r, _ in every_cursor(converted.root)] == [(fid, fid)]
    assert runs_by_head(converted.root) == {}


def test_the_gate_backfill_prints_only_a_run_id_its_cursor_holds(converted: CleanProduct) -> None:
    """The gate backfill's `fr gate pass --run` names a run by the id its cursor's own file
    carries: a converted run's old id; a forged field never reaches the command (d-r2)."""
    from fr.gatebackfill.trackers import pass_command, run_for_head, runs_by_head

    git(converted.root, "checkout", "-q", "main")
    assert runs_by_head(converted.root) == {"feat/a": [OLD_RUN]}
    git(converted.root, "checkout", "-q", "feat/a")
    forged = _cursor("2026-12-01-feat-elsewhere", "spec.md", "plans/a")
    converted.write("a", {"runs/a/run.yaml": forged})
    git(converted.root, "checkout", "-q", "main")
    assert run_for_head(converted.root, "feat/a") is None
    assert pass_command("ops-post", 7, run_id="a b").endswith("--run 'a b'")


# --- a rename reopens nothing --------------------------------------------------------------


def _recorded(quiet: CleanProduct) -> Path:
    """The proof op proved, the other attested, the Test Plan step run and the row walked;
    the workspace of `feat/a` that they were recorded from."""
    from fr.journal.model import JournalEntry, append_journal_entry
    from fr.ops.evidence import record_op

    fid = quiet.feature_id("a")
    at = Path(HostWorktreeTarget(quiet.root).up(profile=None, branch="feat/a").worktree)
    record_op(at, f"{fid}--a", op="rehearse", result="proof", phase="post-merge")
    record_op(at, f"{fid}--a", op="click-ui", result="attested", phase="post-merge")
    append_journal_entry(
        quiet.feature_root("a") / "spec-journal.md", fid,
        JournalEntry(scope="spec", kind="discovery", id="test-plan-step-1",
                     title="Test Plan step 1: ran", created="2026-12-13T09:00:00+00:00"),
    )  # fmt: skip
    walk = {"strategy": "live", "harness": "claude-code", "model": "m", "outcome": "pass",
            "at": "2026-12-13", "evidence": "a note"}  # fmt: skip
    quiet.write_fragment("a", rows=[{**ROW, "status": "walked", "walks": [walk]}])
    quiet.fr_commit("a")
    return at


def _rename(quiet: CleanProduct) -> None:
    """The plan `a` is called `better` now; its run's cursor still says `plans/a`."""
    root, fid = quiet.feature_root("a"), quiet.feature_id("a")
    (root / "plans/a").rename(root / "plans/better")
    quiet.write("a", {"feature.yaml": _formerly(quiet, {"plans": {"better": f"{fid}--a"}})})


def test_a_row_may_cite_what_belongs_to_no_feature_by_its_old_path(
    clean_quiet: CleanProduct,
) -> None:
    """R8, R11: the conversion keeps an evidence file that several features cite below `repo/`."""
    from fr.artifacts.view import view_for

    (evidence := clean_quiet.space.root / "repo/evidence/seen.md").parent.mkdir(parents=True)
    evidence.write_text("# Seen\n")
    formerly = {"paths": {"docs/acceptance/evidence/seen.md": "evidence/seen.md"}}
    (clean_quiet.space.root / "repo/formerly.yaml").write_text(yaml.safe_dump(formerly))
    clean_quiet.wt_commit(clean_quiet.space.root / "repo", "chore(fr): what no feature has")
    view = view_for(clean_quiet.root)
    assert view.holds("docs/acceptance/evidence/seen.md")
    assert not view.holds("docs/acceptance/evidence/unseen.md")


def test_what_was_recorded_for_a_plan_counts_after_its_directory_is_renamed(
    quiet: CleanProduct,
) -> None:
    fid = quiet.feature_id("a")
    _recorded(quiet)
    before = find_run(quiet.root, fid)
    assert [i.line for i in gate_items(quiet.root, before, "ops-post") if not i.discharged] == []
    pin = git(quiet.wt, "rev-parse", "HEAD").strip()

    _rename(quiet)

    state = find_run(quiet.root, fid)
    items = gate_items(quiet.root, state, "ops-post")
    assert len(items) >= 3, [i.line for i in items]  # the two ops and the step or the row
    assert [i.line for i in items if not i.discharged] == []
    _grant(quiet.root, quiet.feature_root("a") / "plans/better", f"{fid}--better")
    for plan in (f"{fid}--better", f"{fid}--a"):
        ev = JournalEvidence(quiet.root, plan)
        found = [ev.latest(op, runbook=False) for op in ("rehearse", "click-ui")]
        assert [e and e.result for e in found] == ["proof", "attested"], plan
        shown = _fr(quiet.root, "ops", "status", "rehearse", "--plan", plan)
        assert "DONE (proof)" in shown
    co = ops_placement.ArtifactCheckout(
        quiet.wt, quiet.feature_root("a").relative_to(quiet.wt).as_posix(), product=quiet.root,
        branch="feat/a",
    )  # fmt: skip
    for plan in (f"{fid}--better", f"{fid}--a"):
        held = ops_placement._pin_entries(co, pin, "plan", plan)
        assert {"op-rehearse-1", "op-click-ui-1"} <= set(held), plan


def test_what_is_recorded_after_a_rename_goes_on_the_same_plans_journal(
    quiet: CleanProduct,
) -> None:
    from fr.ops.evidence import record_op

    fid = quiet.feature_id("a")
    at = _recorded(quiet)
    _rename(quiet)
    record_op(at, f"{fid}--a", op="rehearse", result="proof", phase="post-merge")
    text = (quiet.feature_root("a") / "plans/better/journal.md").read_text()
    assert "id=op-rehearse-1 " in text and "id=op-rehearse-2 " in text
    assert not (quiet.feature_root("a") / "plans/a").exists()


def test_the_id_of_a_renamed_plan_whose_folder_was_used_again_is_refused(
    quiet: CleanProduct,
) -> None:
    from fr.artifacts.clean_layout import AmbiguousIdError

    fid = quiet.feature_id("a")
    _rename(quiet)
    quiet.write("a", {"plans/a/_prose.md": "# another\n"})
    for plan in (f"{fid}--a", f"{fid}--better"):
        if plan.endswith("better"):
            assert quiet.layout().path("plan", plan).name == "better"
            continue
        with pytest.raises(AmbiguousIdError, match="plans/a, and plans/better"):
            quiet.layout().path("plan", plan)


# --- who owns a row ------------------------------------------------------------------------


def test_the_search_and_guess_code_does_not_come_back() -> None:
    """R24: what decided by a search of every root which feature an artifact belongs to. Only
    the frozen reader that the conversion is checked against (R14) keeps that rule, and
    `test_old_layout.py` names who may ask it."""
    gone = {"moved_cursors", "_moved_owner", "_synthetic", "layout_as_written"}
    package = Path(fr.__file__).parent
    assert not (package / "run/held.py").exists()
    named = {
        (path.relative_to(package).as_posix(), node.name)
        for path in package.rglob("*.py")
        if path != package / "placement/old_layout.py"
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in gone
    }
    assert named == set()


@pytest.mark.parametrize("delivered", [False, True], ids=["its own branch", "another feature"])
def test_a_walk_counts_by_the_pull_request_of_its_features_branch(
    clean_quiet: CleanProduct, delivered: bool
) -> None:
    """gh#1995: the pull request of the branch that `feature.yaml` names carries the gate's
    label. When another feature delivered this one's spec, whose request carries it cannot be
    told, and the walk does not count."""
    quiet = clean_quiet
    quiet.feature("a", rows=[_gated()])
    sha = quiet.merge("a")
    assert _walked(quiet).exit_code == 0
    if delivered:
        quiet.feature("b")
        data = yaml.safe_load((quiet.feature_root("b") / "feature.yaml").read_text())
        data["spec"] = quiet.feature_id("a")
        quiet.write("b", {"feature.yaml": yaml.safe_dump(data, sort_keys=False)})
    folded = _fold(quiet.root, _merged_pr(quiet, sha, ("gate:tester-passed",)))
    assert _st(folded) == ("not-implemented" if delivered else "walked")
    if delivered:
        assert any("b delivered the spec of" in n for n in folded.notices), folded.notices


def test_recomputing_a_runs_cost_finds_it_by_either_name(converted: CleanProduct) -> None:
    """Its cursor still says the old id, which is a name of that file (#2046)."""
    for name in (OLD_RUN, converted.feature_id("a")):
        assert "recomputed" in _fr(converted.root, "run", "cost", name, "--recompute")


@pytest.mark.parametrize("merged", [False, True])
def test_a_merged_features_run_counts_its_cursor_only(quiet: CleanProduct, merged: bool) -> None:
    """Nothing is archived under quiet: the merge is what gives the branch name back."""
    from fr.isolation.types import IsolationState, SessionBinding, save_state
    from fr.run.cost import run_evidence
    from fr.run.cursors import find_run

    at = "2026-12-01T10:00:00+00:00"
    if merged:
        quiet.merge("a")
    save_state(
        IsolationState(
            repo_root=quiet.root,
            branch="feat/a",
            worktree=quiet.root,
            profile="dev",
            created_at=at,
            sessions=[SessionBinding(session_id="s-later", harness="claude", attached_at=at)],
        )
    )
    state = find_run(quiet.root, quiet.feature_id("a"))

    found = [session for _harness, session in run_evidence(state, quiet.root)]
    assert found == ([] if merged else ["s-later"])
