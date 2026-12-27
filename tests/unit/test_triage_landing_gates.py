"""Evidence from before the landing passes nothing (spec 2026-12-batch-landing-evidence R7, R9,
R10): both routes of the driver, through the real landing reads, `gated_rows_at` and
`pr_gates.gate_actions`, over sandbox repositories under quiet and under `repo`. A walk and an
outcome the PR brought hold the gate; the same recorded after the landing pass it."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT, KIND_DIRS, OLD_ARTIFACT_ROOT
from fr.journal.model import JournalEntry, append_journal_entry, journal_path
from fr.run.model import RunState, StepRecord, dump_run_state
from fr.triage.batch_drive_types import GatedRow, GateLedger
from fr.triage.gitseam import Checkout
from fr.triage.ledger import LedgerRead, read_into
from fr.triage.model import load_judgements
from fr.triage.pr_gates import gate_actions

from tests.unit.acceptance_helpers import write_fragments
from tests.unit.landing_support import (
    LandingDriver,
    SandboxForge,
    facts_of,
    merged_after,
    merged_pr,
)
from tests.unit.placement_product import Product, _home, quiet, stealthy
from tests.unit.requirements_support import row
from tests.unit.settings_repo import git
from tests.unit.test_triage_exit_gates_drive import ISSUE
from tests.unit.test_triage_landing_routes import MERGED, _judgements, _read
from tests.unit.test_triage_ledger_baseline import OTHER_WALK, STEP, WALK, _push
from tests.unit.test_triage_ledger_quiet import BRANCH, PLAN, SECTION, SPEC, quiet_feature

__all__ = ["_home", "quiet", "stealthy"]

LABELS = frozenset({"gate:tester"})
LATER = {**WALK, "at": "2026-12-22T10:00:00Z", "evidence": "walked after the landing"}
LATER_FAIL = {**LATER, "at": "2026-12-22T11:00:00Z", "outcome": "fail", "evidence": "it broke"}
LEFT_OUT = "read walked, but a walk recorded before the PR merged counts for nothing"


@pytest.fixture(autouse=True)
def _clones(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.commands import triage_batch_cmd

    monkeypatch.setattr(triage_batch_cmd, "_checkout_refusal", lambda path, repo: None)


def _entry(eid: str, kind: str = "discovery", **kw: object) -> JournalEntry:
    return JournalEntry.model_validate({
        "kind": kind, "scope": "spec", "id": eid, "created": "2026-12-20T00:00:00+00:00",
        "title": eid, "body": "b", **kw,
    })  # fmt: skip


RAN = _entry("test-plan-step-1")
OWED = _entry("test-plan-step-1", "finding", state="open")


@dataclass
class Landed:
    """A merged PR #9 on `feat/a` and how to record evidence after its landing."""

    checkout: Checkout
    forge: SandboxForge
    merged_at: str
    walk: Callable[[dict[str, str]], None]
    outcome: Callable[[JournalEntry], None]
    root: Path


def _held(
    route: str, landed: Landed, tmp_path: Path, labels: frozenset[str] = LABELS
) -> tuple[LedgerRead, list[Any]]:
    """What one pass of *route* reads of PR #9, and the actions it plans from that."""
    pr = merged_pr(9, BRANCH, landed.merged_at)
    driver = LandingDriver(landed.checkout, landed.forge, tmp_path)
    read = _read(route, driver, facts_of(pr), load_judgements(_judgements(tmp_path)), pr)
    assert isinstance(read, LedgerRead), driver.reported
    owner = "b1" if route == "batch" else ""
    return read, gate_actions(owner, "t/t", read_into(GateLedger(9, labels), read), (), set())


# --- quiet ---------------------------------------------------------------------------------


def _fetch(product: Product) -> None:
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=product.root, check=True)


def _after(product: Product) -> Path:
    return product.space.root / "ledger" / "feat__a"


def _quiet_walk(product: Product, walk: dict[str, str], rid: str = "r-live") -> None:
    """One more walk of *rid* in a's `after-merge/`, as `fr acceptance set-status` adds it."""
    path = _after(product) / KIND_DIRS["acceptance-fragment"] / "s.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = (yaml.safe_load(path.read_text()) if path.is_file() else None) or {
        "schema_version": 1, "feature": "s", "repo": "t/t", "amendments": []
    }  # fmt: skip
    status = "walked" if walk["outcome"] == "pass" else "failing"
    base = len(doc["amendments"])
    doc["amendments"].append({"row": rid, "op": "set-status", "base": base, "status": status,
                              "notes": "n", "why": "w", "walk": walk})  # fmt: skip
    path.write_text(yaml.safe_dump(doc))
    product.wt_commit(path.parent, "chore(fr): a walk after the merge")
    _fetch(product)


def _quiet_outcome(product: Product, entry: JournalEntry) -> None:
    append_journal_entry(journal_path(_after(product), "spec", "s"), "s", entry)
    product.wt_commit(_after(product), "chore(fr): an outcome after the merge")
    _fetch(product)


def _quiet_landed(
    product: Product,
    *,
    walk: bool,
    outcome: JournalEntry | None,
    before: Callable[[], None] = lambda: None,
    test_plan: str = STEP,
) -> Landed:
    """Feature `a`'s PR lands with a Test Plan step, its row walked when *walk*, and *outcome*
    recorded for the step; *before* runs before it lands."""
    checkout = quiet_feature(product)
    before()
    root = product.feature_root("a")
    spec = root / SPEC
    spec.write_text(spec.read_text() + test_plan)
    if walk:
        (frag,) = (root / KIND_DIRS["acceptance-fragment"]).glob("*.yaml")
        doc = yaml.safe_load(frag.read_text())
        doc["rows"][0] = {**doc["rows"][0], "status": "walked", "walks": [WALK]}
        frag.write_text(yaml.safe_dump(doc, sort_keys=False))
    if outcome is not None:
        append_journal_entry(journal_path(root, "spec", "s"), "s", outcome)
    _push(product, "chore(fr): what the PR brought")
    product.merge("a")
    _fetch(product)
    view = checkout.view()  # its placement branch: `fr`, or stealth's tracking branch
    assert view.ref is not None
    return Landed(
        checkout, SandboxForge(view.repo, view.ref, {9: MERGED}), merged_after(view.repo, view.ref),
        lambda w: _quiet_walk(product, w), lambda e: _quiet_outcome(product, e), product.root,
    )  # fmt: skip


# --- repo ----------------------------------------------------------------------------------


def _repo_commit(repo: Path, message: str) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    git(repo, "push", "-q", "origin", "main")
    git(repo, "fetch", "-q", "origin")


def _repo_walk(repo: Path, walk: dict[str, str]) -> None:
    (frag,) = (repo / KIND_DIRS["acceptance-fragment"]).glob("*.yaml")
    doc = yaml.safe_load(frag.read_text())
    live = doc["rows"][0]
    live["walks"] = [*(live.get("walks") or ()), walk]
    live["status"] = "walked" if walk["outcome"] == "pass" else "failing"
    frag.write_text(yaml.safe_dump(doc, sort_keys=False))
    _repo_commit(repo, "chore: a walk after the merge")


def _repo_outcome(repo: Path, entry: JournalEntry) -> None:
    append_journal_entry(journal_path(repo, "spec", "s"), "s", entry)
    _repo_commit(repo, "chore: an outcome after the merge")


def _repo_landed(
    tmp_path: Path,
    how: str,
    *,
    walk: bool,
    outcome: JournalEntry | None,
    extra: Callable[[Path], None] = lambda repo: None,
    test_plan: str = STEP,
) -> Landed:
    """`feat/a` under `repo` brings the run, its spec with a Test Plan step and the row (walked
    when *walk*) and *outcome*, and lands on `main` by *how*."""
    from tests.unit.test_triage_baseline import _land, _repo_product

    tmp_path.mkdir()
    repo = _repo_product(tmp_path)
    git(repo, "checkout", "-q", BRANCH)
    (repo / SPEC).parent.mkdir(parents=True, exist_ok=True)
    (repo / SPEC).write_text(
        f"# Spec\n\n## Requirements\n\nR1. x\n\n## Verification\n\n{SECTION}{test_plan}"
    )
    live: dict[str, object] = {**row(SPEC, rid="r-live"), "issues": [ISSUE], "status": "walk-owed"}
    if walk:
        live |= {"status": "walked", "walks": [WALK]}
    write_fragments(repo, [live], repo="t/t", feature="s")
    steps = {"brainstorm": StepRecord(state="done", emitted={"spec": SPEC})}
    state = RunState(run="r1", workflow="fr-goal@1", branch=BRANCH,
                     started="2026-10-01T00:00:00Z", cursor="deliver", steps=steps)  # fmt: skip
    (repo / KIND_DIRS["run"] / "r1.yaml").write_text(dump_run_state(state))
    other = state.model_copy(update={"run": "rz", "branch": "feat/z"})  # l-tests-r3
    (repo / KIND_DIRS["run"] / "rz.yaml").write_text(dump_run_state(other))
    if outcome is not None:
        append_journal_entry(journal_path(repo, "spec", "s"), "s", outcome)
    extra(repo)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat(a): what the PR brought")
    git(repo, "checkout", "-q", "main")
    merge = _land(repo, how)
    view = {"head_oid": "h" * 40, "merge_commit": merge, "head_repo": "t/t"}
    return Landed(
        Checkout(repo), SandboxForge(repo, "origin/main", {9: view}), "2026-12-20T10:00:00Z",
        lambda w: _repo_walk(repo, w), lambda e: _repo_outcome(repo, e), repo,
    )  # fmt: skip


# --- the cases, on both routes and every landing ------------------------------------------

ROUTES = pytest.mark.parametrize("route", ["batch", "loose"])
LANDINGS = pytest.mark.parametrize("how", ["quiet", "squash", "rebase", "merge"])


def _landed(how: str, quiet: Product, tmp_path: Path, **kw: Any) -> Landed:
    if how == "quiet":
        return _quiet_landed(quiet, **kw)
    return _repo_landed(tmp_path / "repo", how, **kw)


def _passes(actions: list[Any]) -> list[str]:
    return [a.gate for a in actions if a.kind == "gate-pass"]


@ROUTES
@LANDINGS
def test_a_walk_and_an_outcome_the_pr_brought_hold_the_gate(
    route: str, how: str, quiet: Product, tmp_path: Path
) -> None:
    landed = _landed(how, quiet, tmp_path, walk=True, outcome=RAN)

    read, actions = _held(route, landed, tmp_path)

    assert _passes(actions) == []
    assert [(r.id, r.walked, r.left_out) for r in read.rows] == [("r-live", False, True)]
    lines = " ".join(read.blockers["tester"])
    assert "row r-live" in lines and "Test Plan step 1" in lines, lines
    (held,) = actions
    assert held.kind == "gate-held" and LEFT_OUT in held.detail, held
    assert "r-live" in held.detail and "Test Plan step 1" in held.detail, held


@ROUTES
@LANDINGS
def test_a_row_never_walked_plans_nothing(
    route: str, how: str, quiet: Product, tmp_path: Path
) -> None:
    landed = _landed(how, quiet, tmp_path, walk=False, outcome=RAN)

    read, actions = _held(route, landed, tmp_path)

    assert [(r.walked, r.left_out) for r in read.rows] == [(False, False)]
    assert actions == []


@ROUTES
@LANDINGS
def test_the_same_person_recording_both_after_the_landing_passes_it(
    route: str, how: str, quiet: Product, tmp_path: Path
) -> None:
    """Under quiet the later walk is in a's `after-merge/`, so it waits only for the gate's own
    passed label (`Exit.awaiting`): it still passes."""
    landed = _landed(how, quiet, tmp_path, walk=True, outcome=RAN)
    landed.walk(LATER)
    landed.outcome(_entry("test-plan-step-1-2"))

    read, actions = _held(route, landed, tmp_path)

    assert _passes(actions) == ["tester"], (actions, read.blockers)


@ROUTES
@LANDINGS
def test_an_outcome_owed_at_the_landing_and_settled_after_it_passes(
    route: str, how: str, quiet: Product, tmp_path: Path
) -> None:
    landed = _landed(how, quiet, tmp_path, walk=False, outcome=OWED)
    landed.walk(LATER)
    landed.outcome(_entry("settled-1", "finding", state="fixed", resolves="test-plan-step-1"))

    read, actions = _held(route, landed, tmp_path)

    assert _passes(actions) == ["tester"], (actions, read.blockers)


def _row_only(landed: Landed) -> None:
    landed.walk(LATER)


def _step_only(landed: Landed) -> None:
    landed.outcome(_entry("test-plan-step-1-2"))


def _fails_later(landed: Landed) -> None:
    landed.walk(LATER)
    landed.walk(LATER_FAIL)
    landed.outcome(_entry("test-plan-step-1-2"))


def _id_repeated(landed: Landed) -> None:
    landed.walk(LATER)
    landed.outcome(_entry("test-plan-step-1"))  # by hand: fr never gives an id in use


@ROUTES
@LANDINGS
@pytest.mark.parametrize(
    ("after", "blocker"),
    [(_row_only, "Test Plan step 1"), (_step_only, "row r-live"), (_fails_later, "row r-live"),
     (_id_repeated, "Test Plan step 1")],
    ids=["row-only", "step-only", "a-later-fail", "an-id-repeated"],
)  # fmt: skip
def test_half_of_it_after_the_landing_holds_the_gate(
    route: str,
    how: str,
    after: Callable[[Landed], None],
    blocker: str,
    quiet: Product,
    tmp_path: Path,
) -> None:
    landed = _landed(how, quiet, tmp_path, walk=True, outcome=RAN)
    after(landed)

    read, actions = _held(route, landed, tmp_path)

    assert _passes(actions) == []
    assert blocker in " ".join(read.blockers["tester"]), read.blockers


@ROUTES
def test_a_walk_recorded_before_the_landing_in_another_features_fragment_counts_nothing(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    def b_walks_it() -> None:
        quiet.feature("b")
        write_fragments(quiet.feature_root("b"), [], repo="t/t", feature="b")
        quiet.fr_commit("b", "chore(fr): b")
        quiet.merge("b")
        walked = {"row": "r-live", "op": "set-status", "base": 0, "status": "walked",
                  "notes": "n", "why": "w", "walk": OTHER_WALK}  # fmt: skip
        frag = quiet.after_merge_fragment("b")
        frag.parent.mkdir(parents=True, exist_ok=True)
        doc = {"schema_version": 1, "feature": "b", "repo": "t/t", "amendments": [walked]}
        frag.write_text(yaml.safe_dump(doc, sort_keys=False))
        quiet.wt_commit(frag.parent, "chore(fr): b walks a's row")

    landed = _quiet_landed(quiet, walk=False, outcome=None, before=b_walks_it)
    landed.outcome(RAN)

    read, actions = _held(route, landed, tmp_path)

    assert _passes(actions) == [] and [r.walked for r in read.rows] == [False], read
    lines = " ".join(read.blockers["tester"])
    assert "row r-live" in lines and "Test Plan step 1" not in lines, lines


# --- `fr gate pass --run` decides as before (R12) ------------------------------------------


@pytest.mark.parametrize(
    ("walk", "outcome", "refused"),
    [(True, RAN, False), (True, None, True)],
    ids=["what-the-pr-brought-passes", "a-step-never-recorded-refuses"],
)
def test_gate_pass_with_a_run_decides_on_the_same_repository_as_before(
    walk: bool,
    outcome: JournalEntry | None,
    refused: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import typer
    from fr.commands import gate_cmd
    from fr.run.model import parse_run_state

    landed = _repo_landed(tmp_path / "repo", "merge", walk=walk, outcome=outcome)
    state = parse_run_state((landed.root / KIND_DIRS["run"] / "r1.yaml").read_text())
    monkeypatch.chdir(landed.root)

    if refused:
        with pytest.raises((typer.Exit, SystemExit)):
            gate_cmd._refuse_on_blockers(landed.root, state, "tester")
    else:
        gate_cmd._refuse_on_blockers(landed.root, state, "tester")


# --- review p2-r1 to p2-r4 ------------------------------------------------------------------


def _take_back(how: str, product: Product, landed: Landed) -> None:
    """The row put back in debt after its later walk, with no new walk: under quiet a
    `set-status` amendment in a's `after-merge/`, under `repo` the fragment's status."""
    if how == "quiet":
        path = _after(product) / KIND_DIRS["acceptance-fragment"] / "s.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        doc = (yaml.safe_load(path.read_text()) if path.is_file() else None) or {
            "schema_version": 1, "feature": "s", "repo": "t/t", "amendments": []
        }  # fmt: skip
        doc["amendments"].append({"row": "r-live", "op": "set-status",
                                  "base": len(doc["amendments"]), "status": "walk-owed",
                                  "notes": "n", "why": "it broke again"})  # fmt: skip
        path.write_text(yaml.safe_dump(doc))
        product.wt_commit(path.parent, "chore(fr): taken back")
        _fetch(product)
        return
    (frag,) = (landed.root / KIND_DIRS["acceptance-fragment"]).glob("*.yaml")
    doc = yaml.safe_load(frag.read_text())
    doc["rows"][0]["status"] = "walk-owed"
    frag.write_text(yaml.safe_dump(doc, sort_keys=False))
    _repo_commit(landed.root, "chore: taken back")


@ROUTES
@LANDINGS
@pytest.mark.parametrize("walk", [True, False], ids=["walked-in-the-pr", "unwalked-in-the-pr"])
def test_a_row_taken_back_after_its_later_walk_holds_the_gate(
    route: str, how: str, walk: bool, quiet: Product, tmp_path: Path
) -> None:
    """Review p2-r1: a status of debt counts, also with a walk recorded after the landing; and
    the gate is not reported as walked only before the merge."""
    landed = _landed(how, quiet, tmp_path, walk=walk, outcome=None)
    landed.walk(LATER)
    landed.outcome(_entry("test-plan-step-1-2"))
    _take_back(how, quiet, landed)

    read, actions = _held(route, landed, tmp_path)

    assert [(r.walked, r.left_out) for r in read.rows] == [(False, False)], read.rows
    assert _passes(actions) == [] and not any("before the PR merged" in a.detail for a in actions)


def _old_root_land(monkeypatch: pytest.MonkeyPatch) -> None:
    """The PR's artifacts land below the old artifact root (`OLD_ARTIFACT_ROOT`)."""
    import tests.unit.test_triage_baseline as tb

    real = tb._land

    def land(repo: Path, how: str) -> str:
        git(repo, "checkout", "-q", BRANCH)
        git(repo, "mv", ARTIFACT_ROOT, OLD_ARTIFACT_ROOT)
        for p in (repo / "docs").rglob("*"):
            if p.is_file():
                p.write_text(p.read_text().replace(f"{ARTIFACT_ROOT}/", f"{OLD_ARTIFACT_ROOT}/"))
        (frag,) = (repo / KIND_DIRS["acceptance-fragment"]).glob("*.yaml")
        doc = yaml.safe_load(frag.read_text())
        doc["rows"][0]["origin"] = ["spec:s"]  # its spec by name, wherever the root is
        frag.write_text(yaml.safe_dump(doc, sort_keys=False))
        _repo_commit_branch(repo)
        return real(repo, how)

    monkeypatch.setattr(tb, "_land", land)


def _repo_commit_branch(repo: Path) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: below the old root")
    git(repo, "checkout", "-q", "main")


def _two_ops(repo: Path) -> None:
    """A plan with a pre-merge op `k` and a post-merge op `m`, both closed on the PR's branch."""
    from fr.ops.evidence import record_op

    _with_op(repo)
    (repo / KIND_DIRS["plan"] / "p" / "ops.yaml").write_text(
        "schema_version: 1\nops:\n  - id: k\n    summary: s\n    phase: pre-merge\n"
        "  - id: m\n    summary: s\n    phase: post-merge\n"
    )
    journal_path(repo, "plan", "p").unlink()  # drop _with_op's record
    for op, phase in (("k", "pre-merge"), ("m", "post-merge")):
        record_op(repo, "p", op=op, result="attested", phase=phase, attested_by="operator")


@ROUTES
def test_a_landing_below_the_old_root_holds_what_it_brought_after_the_rename(
    route: str, quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reviews p2-r2, p2-r15: the merge commit keeps the cursor, the fragment, the spec, the
    plan and both journals below the old artifact root; `main` renamed the root since. Every
    kind of evidence there is left out, and both of what belongs before the merge counts."""
    from fr.artifacts import root_rename

    _old_root_land(monkeypatch)

    def extra(repo: Path) -> None:
        _two_ops(repo)
        append_journal_entry(journal_path(repo, "spec", "s"), "s", _step_2("n/a"))

    landed = _repo_landed(tmp_path / "repo", "squash", walk=True, outcome=RAN, extra=extra,
                          test_plan=NOTHING)  # fmt: skip
    rename = root_rename.plan_at([landed.root])
    root_rename.apply(rename)
    _repo_commit(landed.root, "chore: the artifacts move to the new root")

    read, actions = _held(route, landed, tmp_path)

    assert read.run == "r1", read
    assert [(r.walked, r.left_out) for r in read.rows] == [(False, True)], read  # the walk
    tester = " ".join(read.blockers["tester"])
    assert "Test Plan step 1 (tester): its outcome was recorded only" in tester, tester
    assert "Test Plan step 2" not in tester, tester  # its n/a belongs before the merge
    assert read.blockers["ops-post"] == (  # k is pre-merge: its evidence counts
        "op m [post-merge]: closed only by evidence recorded before the PR merged, which "
        "counts for nothing",
    ), read.blockers
    assert _passes(actions) == []


@ROUTES
def test_a_walk_from_before_the_landing_counts_nothing_on_a_renamed_row(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """Review p2-r3: under `repo` the row is read at the tip, where it has another id."""
    landed = _repo_landed(tmp_path / "repo", "squash", walk=True, outcome=None)
    landed.outcome(RAN)
    for f in (landed.root / "docs").rglob("*"):
        if f.is_file() and "r-live" in f.read_text():
            f.write_text(f.read_text().replace("r-live", "r-new"))
    _repo_commit(landed.root, "chore: the row has another id")

    read, actions = _held(route, landed, tmp_path)

    assert [(r.id, r.walked) for r in read.rows] == [("r-new", False)]
    assert _passes(actions) == []
    assert "row r-new" in " ".join(read.blockers["tester"]), read.blockers


@ROUTES
@LANDINGS
def test_an_outcome_recorded_only_before_the_merge_is_named_so(
    route: str, how: str, quiet: Product, tmp_path: Path
) -> None:
    """Review p2-r4: never "no recorded outcome" for a step whose outcome the PR brought."""
    landed = _landed(how, quiet, tmp_path, walk=True, outcome=RAN)
    landed.walk(LATER)

    read, actions = _held(route, landed, tmp_path)

    (line,) = read.blockers["tester"]
    assert line.startswith("Test Plan step 1 (tester): its outcome was recorded only before the "
                           "PR merged"), line  # fmt: skip
    assert "click it" in line and "no recorded outcome" not in line
    (held,) = actions
    assert line in held.detail


def _with_op(repo: Path) -> None:
    """A plan with one post-merge op, closed by evidence recorded on the PR's branch."""
    from fr.ops.evidence import record_op

    plan = repo / KIND_DIRS["plan"] / "p"
    plan.mkdir(parents=True)
    (plan / "_prose.md").write_text("# p\n")
    (plan / "ops.yaml").write_text(
        "schema_version: 1\nops:\n  - id: k\n    summary: s\n    phase: post-merge\n"
    )
    steps = {
        "brainstorm": StepRecord(state="done", emitted={"spec": SPEC}),
        "plan": StepRecord(state="done", emitted={"plan": f"{KIND_DIRS['plan']}/p"}),
    }
    state = RunState(run="r1", workflow="fr-goal@1", branch=BRANCH,
                     started="2026-10-01T00:00:00Z", cursor="deliver", steps=steps)  # fmt: skip
    (repo / KIND_DIRS["run"] / "r1.yaml").write_text(dump_run_state(state))
    record_op(repo, "p", op="k", result="attested", phase="post-merge", attested_by="operator")


@ROUTES
def test_op_evidence_recorded_only_before_the_merge_is_named_so(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """The sibling of p2-r4: an op closed only by evidence the landing held."""
    landed = _repo_landed(tmp_path / "repo", "merge", walk=False, outcome=None, extra=_with_op)

    read, _ = _held(route, landed, tmp_path)

    assert read.blockers["ops-post"] == (
        "op k [post-merge]: closed only by evidence recorded before the PR merged, which "
        "counts for nothing",
    ), read.blockers


# --- review p2-r5 to p2-r7 ------------------------------------------------------------------


def _renamed(repo: Path, moves: list[tuple[str, str]], texts: list[tuple[str, str]]) -> None:
    """`git mv` each of *moves*, then each text of *texts* replaced in every artifact file."""
    for old, new in moves:
        git(repo, "mv", old, new)
    for f in (repo / "docs").rglob("*"):
        if f.is_file():
            text = f.read_text()
            for old, new in texts:
                text = text.replace(old, new)
            f.write_text(text)
    _repo_commit(repo, "chore: renamed since the landing")


@ROUTES
def test_an_outcome_from_before_the_landing_counts_nothing_once_the_spec_is_renamed(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """Review p2-r5: the journal is the one the cursor named at the merge commit."""
    landed = _repo_landed(tmp_path / "repo", "squash", walk=True, outcome=RAN)
    repo = landed.root
    moves = [(f"{KIND_DIRS[k]}/s.md", f"{KIND_DIRS[k]}/snew.md") for k in ("spec", "journal-specs")]
    _renamed(repo, moves, [("specs/s.md", "specs/snew.md")])
    landed.walk(LATER)

    read, actions = _held(route, landed, tmp_path)

    assert _passes(actions) == []
    assert "Test Plan step 1" in " ".join(read.blockers["tester"]), read.blockers


@ROUTES
def test_op_evidence_from_before_the_landing_counts_nothing_once_the_plan_is_renamed(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """Review p2-r5: the plan journal too."""
    landed = _repo_landed(tmp_path / "repo", "squash", walk=False, outcome=None, extra=_with_op)
    plans, journals = KIND_DIRS["plan"], KIND_DIRS["journal-plans"]
    moves = [(f"{plans}/p", f"{plans}/pnew"), (f"{journals}/p.md", f"{journals}/pnew.md")]
    _renamed(landed.root, moves, [("plans/p\n", "plans/pnew\n")])

    read, _ = _held(route, landed, tmp_path)

    assert read.blockers["ops-post"] == (
        "op k [post-merge]: closed only by evidence recorded before the PR merged, which "
        "counts for nothing",
    ), read.blockers


@ROUTES
@pytest.mark.parametrize("how", ["quiet", "squash"])
def test_an_unreadable_journal_is_said_so_not_recorded_before_the_merge(
    route: str, how: str, quiet: Product, tmp_path: Path
) -> None:
    """Review p2-r6: a later outcome is there; the journal is what needs repair."""
    landed = _landed(how, quiet, tmp_path, walk=True, outcome=RAN)
    landed.walk(LATER)
    landed.outcome(_entry("test-plan-step-1-2"))
    root = _after(quiet) if how == "quiet" else landed.root
    path = journal_path(root, "spec", "s")
    path.write_text(path.read_text() + "\n<!-- fr:journal kind=nonsense -->\n### x\n")
    if how == "quiet":
        quiet.wt_commit(root, "chore(fr): a broken entry")
        _fetch(quiet)
    else:
        _repo_commit(root, "chore: a broken entry")

    read, _ = _held(route, landed, tmp_path)

    (line,) = read.blockers["tester"]
    assert "journal unreadable" in line and "before the PR merged" not in line, line


def _two_harnesses(product: Product, *walks: dict[str, str]) -> Callable[[], None]:
    """Before the landing: the row names two harnesses, and reads walked by *walks* if any."""

    def edit() -> None:
        (frag,) = (product.feature_root("a") / KIND_DIRS["acceptance-fragment"]).glob("*.yaml")
        doc = yaml.safe_load(frag.read_text())
        doc["rows"][0]["harnesses"] = [WALK["harness"], "opencode"]
        if walks:
            doc["rows"][0] |= {"status": "walked", "walks": list(walks)}
        frag.write_text(yaml.safe_dump(doc, sort_keys=False))

    return edit


@ROUTES
def test_a_row_walked_after_the_merge_on_one_of_two_harnesses_is_reported_held(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """Reviews p2-r7, p2-r8: the landing held no walk of the row, so it reads as it stands;
    the other harness is still owed, which the report names with the walker."""
    landed = _quiet_landed(quiet, walk=False, outcome=None, before=_two_harnesses(quiet))
    landed.outcome(RAN)
    landed.walk({**LATER, "harness": "opencode"})

    read, actions = _held(route, landed, tmp_path)

    assert [(r.walked, r.left_out) for r in read.rows] == [(True, False)], read.rows
    (held,) = actions
    assert held.kind == "gate-held" and "rows walked but" in held.detail, held
    assert "walk still owed on claude-code" in held.detail and "fr tester gate" in held.detail
    assert "before the PR merged" not in held.detail


OPEN_WALK = {**LATER, "harness": "opencode", "at": "2026-12-22T12:00:00Z"}


@ROUTES
@pytest.mark.parametrize(
    ("before", "after", "read", "kind"),
    [
        ((WALK,), (OPEN_WALK,), (False, True), "gate-held"),
        ((WALK, {**WALK, "harness": "opencode"}), (), (False, True), "gate-held"),
        ((), (LATER, OPEN_WALK), (True, False), "gate-pass"),
        ((WALK,), (), (False, True), "gate-held"),
        ((WALK,), (LATER,), (False, True), "gate-held"),
    ],
    ids=[
        "one-before-one-after",
        "both-before",
        "both-after",
        "one-before-nothing-after",
        "one-before-the-same-after",
    ],
)
def test_left_out_on_a_row_of_two_harnesses(
    route: str,
    before: tuple[dict[str, str], ...],
    after: tuple[dict[str, str], ...],
    read: tuple[bool, bool],
    kind: str,
    quiet: Product,
    tmp_path: Path,
) -> None:
    landed = _quiet_landed(quiet, walk=False, outcome=None, before=_two_harnesses(quiet, *before))
    landed.outcome(RAN)
    for w in after:
        landed.walk(w)

    got, actions = _held(route, landed, tmp_path)

    assert [(r.walked, r.left_out) for r in got.rows] == [read], got.rows
    assert [a.kind for a in actions] == [kind], actions
    assert (LEFT_OUT in actions[0].detail) == read[1], actions


# --- the whole of it: a row naming two harnesses, C (claude-code) and O (opencode) ----------

C_B, O_B = WALK, {**WALK, "harness": "opencode"}  # walks the landing holds
C_A, O_A = LATER, OPEN_WALK  # walks recorded after it
C_F = {**LATER, "at": "2026-12-22T13:00:00Z", "outcome": "fail", "evidence": "it broke"}
O_F = {**C_F, "harness": "opencode"}
PASS, SILENT = ("gate-pass", None), ("silent", None)


def _left_out(owed: str) -> tuple[str, str]:
    return "left-out", owed


def _held_owed(owed: str) -> tuple[str, str]:
    return "held", owed


TABLE = [
    # (id, walks the landing holds, walks after it, taken back after, expected)
    ("nothing", (), (), False, SILENT),
    ("C-before", (C_B,), (), False, _left_out("no walk (status walked)")),
    ("C-O-before", (C_B, O_B), (), False, _left_out("no walk (status walked)")),
    ("C-before-C-after", (C_B,), (C_A,), False, _left_out("walk still owed on opencode")),
    ("C-before-O-after", (C_B,), (O_A,), False, _left_out("walk still owed on claude-code")),
    ("C-O-before-C-after", (C_B, O_B), (C_A,), False, _left_out("walk still owed on opencode")),
    ("C-O-before-C-O-after", (C_B, O_B), (C_A, O_A), False, PASS),
    ("C-O-after", (), (C_A, O_A), False, PASS),
    ("O-after", (), (O_A,), False, _held_owed("walk still owed on claude-code")),
    ("C-before-C-O-after", (C_B,), (C_A, O_A), False, PASS),
    ("C-O-after-taken-back", (), (C_A, O_A), True, SILENT),
    ("C-O-before-C-O-after-taken-back", (C_B, O_B), (C_A, O_A), True, SILENT),
    ("C-O-before-taken-back", (C_B, O_B), (), True, SILENT),
    ("C-O-after-C-failed-later", (), (C_A, O_A, C_F), False, SILENT),
    ("C-O-before-C-O-after-O-failed-later", (C_B, O_B), (C_A, O_A, O_F), False, SILENT),
]


@ROUTES
@pytest.mark.parametrize(
    ("before", "after", "taken_back", "expected"),
    [case[1:] for case in TABLE],
    ids=[case[0] for case in TABLE],
)
def test_what_a_row_of_two_harnesses_gives_the_gate(
    route: str,
    before: tuple[dict[str, str], ...],
    after: tuple[dict[str, str], ...],
    taken_back: bool,
    expected: tuple[str, str | None],
    quiet: Product,
    tmp_path: Path,
) -> None:
    """Every Test Plan step is recorded after the landing: the row alone decides. Silent is a
    row that does not read walked as it stands (never walked, taken back, failed later): the
    gate waits for its walk, as before this phase."""
    landed = _quiet_landed(quiet, walk=False, outcome=None, before=_two_harnesses(quiet, *before))
    landed.outcome(RAN)
    for w in after:
        landed.walk(w)
    if taken_back:
        _take_back("quiet", quiet, landed)

    _, actions = _held(route, landed, tmp_path)

    kind, owed = expected
    if kind == "silent":
        assert actions == [], actions
        return
    (action,) = actions
    if kind == "gate-pass":
        assert action.kind == "gate-pass", action
        return
    assert action.kind == "gate-held" and owed in action.detail, action
    assert (LEFT_OUT in action.detail) == (kind == "left-out"), action
    assert ("rows walked but" in action.detail) == (kind == "held"), action
    assert "fr tester gate" in action.detail


# --- review p2-r11, p2-r12: what belongs before the merge counts ---------------------------

OPS_POST = frozenset({"gate:ops-post"})


def _pre_merge_op(closed: bool) -> tuple[str, JournalEntry | None]:
    """`ops.yaml` with one pre-merge op, and its evidence when *closed*."""
    from fr.ops.evidence import op_body

    ops = "schema_version: 1\nops:\n  - id: k\n    summary: s\n    phase: pre-merge\n"
    body = op_body(op="k", result="attested", identity=None, reason=None, phase="pre-merge",
                   attested_by="operator")  # fmt: skip
    entry = JournalEntry(kind="op", scope="plan", id="op-k-1", title="op k: attested",
                         created="2026-12-20T00:00:00+00:00", body=body)  # fmt: skip
    return ops, entry if closed else None


def _ops_post_row(spec: Path) -> None:
    spec.write_text(spec.read_text().replace(SECTION, SECTION + "gate: r-live=ops-post\n"))


def _landed_with_pre_merge_op(how: str, quiet: Product, tmp_path: Path, closed: bool) -> Landed:
    """r-live gated ops-post; the plan's one op is pre-merge, closed before the landing when
    *closed*; the row is walked after it."""
    ops, entry = _pre_merge_op(closed)
    if how == "quiet":
        root = quiet.feature_root("a")

        def before() -> None:
            _ops_post_row(root / SPEC)
            (root / PLAN / "ops.yaml").write_text(ops)
            if entry is not None:
                append_journal_entry(journal_path(root, "plan", "p"), "p", entry)

        landed = _quiet_landed(quiet, walk=False, outcome=None, before=before)
    else:

        def extra(repo: Path) -> None:
            _with_op(repo)
            (repo / KIND_DIRS["plan"] / "p" / "ops.yaml").write_text(ops)
            journal_path(repo, "plan", "p").unlink()  # drop _with_op's post-merge record
            if entry is not None:
                append_journal_entry(journal_path(repo, "plan", "p"), "p", entry)
            _ops_post_row(repo / SPEC)

        landed = _repo_landed(tmp_path / "repo", how, walk=False, outcome=None, extra=extra)
    landed.walk(LATER)
    return landed


@ROUTES
@pytest.mark.parametrize("how", ["quiet", "squash"])
def test_a_pre_merge_ops_evidence_from_before_the_landing_counts(
    route: str, how: str, quiet: Product, tmp_path: Path
) -> None:
    """Review p2-r11: a pre-merge op is closed before the merge, where it belongs."""
    landed = _landed_with_pre_merge_op(how, quiet, tmp_path, closed=True)

    read, actions = _held(route, landed, tmp_path, OPS_POST)

    assert read.blockers["ops-post"] == (), read.blockers
    assert _passes(actions) == ["ops-post"], actions


@ROUTES
@pytest.mark.parametrize("how", ["quiet", "squash"])
def test_an_open_pre_merge_op_still_holds_the_gate(
    route: str, how: str, quiet: Product, tmp_path: Path
) -> None:
    landed = _landed_with_pre_merge_op(how, quiet, tmp_path, closed=False)

    read, actions = _held(route, landed, tmp_path, OPS_POST)

    (line,) = read.blockers["ops-post"]
    assert line.startswith("op k [pre-merge]") and "before the PR merged" not in line, line
    assert _passes(actions) == []


NOTHING = "\n## Test Plan\n\n- [tester] (rows: r-live) click it\n- Nothing to walk: covered by CI\n"
BY_HAND = "\n## Test Plan\n\n- [tester] (rows: r-live) click it\n- Check it by hand\n"


def _step_2(label: str) -> JournalEntry:
    return _entry("test-plan-step-2", title=f"Test Plan step 2: {label}")


@ROUTES
@pytest.mark.parametrize("how", ["quiet", "squash"])
@pytest.mark.parametrize(("label", "passes"), [("n/a", True), ("ran", False)])
def test_the_na_of_a_step_that_declares_nothing_to_walk_counts_from_before_the_landing(
    route: str, how: str, label: str, passes: bool, quiet: Product, tmp_path: Path
) -> None:
    """Review p2-r12: deliver records it then; a `ran` typed there is still left out."""
    landed = _landed(how, quiet, tmp_path, walk=False, outcome=_step_2(label), test_plan=NOTHING)
    landed.walk(LATER)
    landed.outcome(_entry("test-plan-step-1"))

    read, actions = _held(route, landed, tmp_path)

    if passes:
        assert _passes(actions) == ["tester"], (actions, read.blockers)
    else:
        (line,) = read.blockers["tester"]
        assert line.startswith("Test Plan step 2 (tester): its outcome was recorded only"), line


@ROUTES
def test_the_spec_at_the_landing_says_whether_a_step_declares_nothing_to_walk(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """Review p2-r12: a step the delivered spec asks to walk, worded `Nothing to walk` since,
    keeps its n/a from before the landing left out."""
    landed = _repo_landed(tmp_path / "repo", "squash", walk=False, outcome=_step_2("n/a"),
                          test_plan=BY_HAND)  # fmt: skip
    spec = landed.root / SPEC
    spec.write_text(spec.read_text().replace(BY_HAND, NOTHING))
    _repo_commit(landed.root, "chore: the step declares nothing to walk now")
    landed.walk(LATER)
    landed.outcome(_entry("test-plan-step-1"))

    read, actions = _held(route, landed, tmp_path)

    assert _passes(actions) == []
    assert "Test Plan step 2" in " ".join(read.blockers["tester"]), read.blockers


TAGGED = NOTHING.replace("- Nothing to walk", "- [tester] Nothing to walk")


@ROUTES
@pytest.mark.parametrize(("now", "word"), [(BY_HAND, "Check it by hand"),
                                           (TAGGED, "Nothing to walk")],
                         ids=["reworded", "tagged"])  # fmt: skip
def test_the_na_counts_only_for_the_same_step_judged_now(
    route: str, now: str, word: str, quiet: Product, tmp_path: Path
) -> None:
    """Reviews p2-r13, p2-r16: the delivered step declared nothing to walk; the tip's step 2 is
    a real check now (other words, or a gate's tag with the same words), which its n/a from
    before the landing does not close."""
    landed = _repo_landed(tmp_path / "repo", "squash", walk=False, outcome=_step_2("n/a"),
                          test_plan=NOTHING)  # fmt: skip
    spec = landed.root / SPEC
    spec.write_text(spec.read_text().replace(NOTHING, now))
    _repo_commit(landed.root, "chore: the step is a real check now")
    landed.walk(LATER)
    landed.outcome(_entry("test-plan-step-1"))

    read, actions = _held(route, landed, tmp_path)

    assert _passes(actions) == []
    (line,) = read.blockers["tester"]
    assert line.startswith("Test Plan step 2 (tester)") and word in line, line


@ROUTES
def test_a_journal_below_the_old_root_beside_one_at_the_present_root_is_read_too(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """Review p2-r17: the merge commit holds the spec journal below both roots, step 1's
    outcome only in the old one; the tip merged the two by hand, keeping the entry's id."""
    from fr.artifacts.paths import to_old_root

    old = to_old_root(KIND_DIRS["journal-specs"])
    assert old is not None

    def extra(repo: Path) -> None:
        append_journal_entry(repo / old / "s.md", "s", RAN)

    landed = _repo_landed(tmp_path / "repo", "squash", walk=False, outcome=_entry("a-note"),
                          extra=extra)  # fmt: skip
    (landed.root / old / "s.md").unlink()
    append_journal_entry(journal_path(landed.root, "spec", "s"), "s", RAN)
    _repo_commit(landed.root, "chore: the two journals merged by hand")
    landed.walk(LATER)

    read, actions = _held(route, landed, tmp_path)

    assert _passes(actions) == []
    (line,) = read.blockers["tester"]
    assert line.startswith("Test Plan step 1 (tester): its outcome was recorded only"), line


BROKEN_OPS = "schema_version: 1\nops:\n  - id: k\n    phase: pre-merge\n"  # no summary


@ROUTES
@pytest.mark.parametrize("how", ["quiet", "stealth", "squash"])
@pytest.mark.parametrize("held_by", ["ops-post", "ops-post@prod", "run-level"])
def test_ops_unreadable_at_the_landing_report_the_ops_gate_and_stop_no_tester_gate(
    route: str, how: str, held_by: str, request: pytest.FixtureRequest, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """Review p2-r14, l-errors-r8, l-errors-r11, l-security-r6, l-security-r7: whatever holds
    the ops gate, its report gives the reason and a way out that this placement has, with no
    temporary directory, so two passes say the same."""
    gate = "ops-post" if held_by == "run-level" else held_by

    def broken(root: Path, plan: str = PLAN) -> None:
        (root / plan / "ops.yaml").write_text(BROKEN_OPS)
        if held_by == "run-level":
            spec = root / SPEC
            spec.write_text(spec.read_text().replace(SECTION, f"gate: ops-post\n{SECTION}"))

    if how == "squash":

        def extra(repo: Path) -> None:
            _with_op(repo)
            broken(repo)

        landed = _repo_landed(tmp_path / "repo", how, walk=False, outcome=None, extra=extra)
    else:
        product = request.getfixturevalue("quiet" if how == "quiet" else "stealthy")
        landed = _quiet_landed(product, walk=False, outcome=None,
                               before=lambda: broken(product.feature_root("a")))  # fmt: skip
    landed.walk(LATER)
    landed.outcome(RAN)
    if how == "stealth":
        from tests.unit.test_triage_landing_lenses import _online

        _online(product, monkeypatch)

    labels = frozenset({"gate:tester", f"gate:{gate}"})
    read, actions = _held(route, landed, tmp_path, labels)
    again, _ = _held(route, landed, tmp_path, labels)

    assert (read.run_gate == "ops-post") == (held_by == "run-level"), read
    assert _passes(actions) == ["tester"], (actions, read)
    (held,) = [a for a in actions if a.kind == "gate-held"]
    assert held.gate == gate and read.blockers_unknown["ops-post"] in held.detail, held
    assert "fr ops gate --run r1" in held.detail, held
    by_hand, relabel = f"fr gate pass --pr 9 --gate {gate} ", f"`gate:{gate}` to `gate:{gate}-pas"
    assert (by_hand in held.detail, relabel in held.detail) == (
        (False, True) if how == "stealth" else (True, False)
    ), held
    assert read == again and "fr-landed-" not in str(read) and "fr-ledger-" not in str(read)


@ROUTES
def test_an_exit_unreadable_at_the_tip_is_reported_with_no_temporary_path(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """Review p2-r14's sibling: `_report_once` is keyed on the text, so it must not change."""
    landed = _repo_landed(tmp_path / "repo", "squash", walk=False, outcome=None)
    (frag,) = (landed.root / KIND_DIRS["acceptance-fragment"]).glob("*.yaml")
    frag.write_text("rows: [ {id: r-live\n")
    _repo_commit(landed.root, "chore: a broken fragment after the landing")
    pr = merged_pr(9, BRANCH, landed.merged_at)
    reports = []
    for _ in range(2):
        driver = LandingDriver(landed.checkout, landed.forge, tmp_path)
        assert (
            _read(route, driver, facts_of(pr), load_judgements(_judgements(tmp_path)), pr) is None
        )
        reports += driver.reported

    assert len(reports) == 2 and reports[0] == reports[1], reports
    assert "fr-ledger-" not in reports[0] and "fr-landed-" not in reports[0], reports[0]


# --- lens l-tests-r12, l-tests-r13 --------------------------------------------------------


@ROUTES
def test_a_cursor_edited_after_the_landing_drops_no_op_the_gate_asks_for(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """l-tests-r12: the loose route reads the cursor as it landed, never today's."""
    landed = _landed_with_pre_merge_op("quiet", quiet, tmp_path, closed=False)
    cursor = quiet.feature_root("a") / KIND_DIRS["run"] / "r1.yaml"
    doc = yaml.safe_load(cursor.read_text())
    del doc["steps"]["plan"]
    cursor.write_text(yaml.safe_dump(doc))
    _push(quiet)

    read, actions = _held(route, landed, tmp_path, OPS_POST)

    assert _passes(actions) == [], actions
    assert any("op k" in line for line in read.blockers["ops-post"]), read.blockers


@ROUTES
@pytest.mark.parametrize("how", ["quiet", "squash"])
def test_an_op_closed_after_the_landing_counts(
    route: str, how: str, quiet: Product, tmp_path: Path
) -> None:
    """l-tests-r13: what an op recorded after the merge (`after-merge/` under quiet) is read."""
    from fr.ops.evidence import record_op

    landed = _landed_with_pre_merge_op(how, quiet, tmp_path, closed=False)
    if how == "quiet":
        _, entry = _pre_merge_op(closed=True)
        assert entry is not None
        append_journal_entry(journal_path(_after(quiet), "plan", "p"), "p", entry)
        quiet.wt_commit(_after(quiet), "chore(fr): the op closed after the merge")
        _fetch(quiet)
    else:
        record_op(landed.root, "p", op="k", result="attested", phase="pre-merge",
                  attested_by="operator")  # fmt: skip
        _repo_commit(landed.root, "chore: the op closed after the merge")

    read, actions = _held(route, landed, tmp_path, OPS_POST)

    assert read.blockers["ops-post"] == (), read.blockers
    assert _passes(actions) == ["ops-post"], actions


@ROUTES
def test_op_evidence_in_after_merge_at_the_landing_counts_for_nothing(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """l-tests-r13: what `after-merge/` already held when the PR landed is left out too."""
    from fr.ops.evidence import op_body

    root = quiet.feature_root("a")
    post = "schema_version: 1\nops:\n  - id: k\n    summary: s\n    phase: post-merge\n"

    def before() -> None:
        (root / PLAN / "ops.yaml").write_text(post)
        body = op_body(op="k", result="attested", identity=None, reason=None,
                       phase="post-merge", attested_by="operator")  # fmt: skip
        entry = JournalEntry(kind="op", scope="plan", id="op-k-1", title="op k: attested",
                             created="2026-12-20T00:00:00+00:00", body=body)  # fmt: skip
        append_journal_entry(journal_path(_after(quiet), "plan", "p"), "p", entry)
        quiet.wt_commit(_after(quiet), "chore(fr): an op closed in after-merge/")

    landed = _quiet_landed(quiet, walk=False, outcome=None, before=before)

    read, _ = _held(route, landed, tmp_path, OPS_POST)

    assert read.blockers["ops-post"] == (
        "op k [post-merge]: closed only by evidence recorded before the PR merged, which "
        "counts for nothing",
    ), read.blockers


# --- lens l-errors-r7, l-security-r5, l-docs-accuracy-r9, l-tests-r14 ----------------------


def _attested(eid: str, op: str, phase: str = "pre-merge") -> JournalEntry:
    from fr.ops.evidence import op_body

    body = op_body(op=op, result="attested", identity=None, reason=None, phase=phase,
                   attested_by="operator")  # fmt: skip
    return JournalEntry(kind="op", scope="plan", id=eid, title=f"op {op}: attested",
                        created="2026-12-20T00:00:00+00:00", body=body)  # fmt: skip


def _sibling_plan(root: Path) -> None:
    """A second plan `a0` of feature a beside the run's plan p, sorted first."""
    other = root / KIND_DIRS["plan"] / "a0"
    other.mkdir(parents=True)
    for n in ("_prose.md", "_meta.yaml", "01.yaml"):
        (other / n).write_text((root / PLAN / n).read_text())


@ROUTES
@pytest.mark.parametrize("case", ["sibling-closes", "own-beside-sibling", "own-only"])
def test_only_the_runs_own_plan_journal_closes_its_op(
    route: str, case: str, quiet: Product, tmp_path: Path
) -> None:
    """l-errors-r7: `after-merge/` keeps one plan journal per plan; another plan's evidence
    for the same op id closes nothing of this run's, and never hides this run's own."""
    root = quiet.feature_root("a")
    ops, _ = _pre_merge_op(False)

    def before() -> None:
        _ops_post_row(root / SPEC)
        (root / PLAN / "ops.yaml").write_text(ops)
        _sibling_plan(root)

    landed = _quiet_landed(quiet, walk=False, outcome=None, before=before)
    landed.walk(LATER)
    if case != "own-only":
        op = "k" if case == "sibling-closes" else "z"
        append_journal_entry(
            journal_path(_after(quiet), "plan", "a0"), "a0", _attested("op-z-1", op)
        )
    if case != "sibling-closes":
        append_journal_entry(
            journal_path(_after(quiet), "plan", "p"), "p", _attested("op-k-1", "k")
        )
    quiet.wt_commit(_after(quiet), "chore(fr): ops recorded after the merge")
    _fetch(quiet)

    _, actions = _held(route, landed, tmp_path, OPS_POST)

    assert _passes(actions) == ([] if case == "sibling-closes" else ["ops-post"]), actions


@ROUTES
def test_a_sibling_plans_entry_at_the_landing_leaves_out_nothing_of_this_runs(
    route: str, quiet: Product, tmp_path: Path
) -> None:
    """l-errors-r7's sibling in `Evidence`: op entry ids count per journal (`op-<op>-<n>`), so
    the id another plan's `after-merge/` journal held at the landing is no id of this run's."""
    root = quiet.feature_root("a")
    post = "schema_version: 1\nops:\n  - id: k\n    summary: s\n    phase: post-merge\n"

    def before() -> None:
        (root / PLAN / "ops.yaml").write_text(post)
        _sibling_plan(root)
        append_journal_entry(journal_path(_after(quiet), "plan", "a0"), "a0",
                             _attested("op-k-1", "k", "post-merge"))  # fmt: skip
        quiet.wt_commit(_after(quiet), "chore(fr): the sibling plan's op")

    landed = _quiet_landed(quiet, walk=False, outcome=None, before=before)
    append_journal_entry(journal_path(_after(quiet), "plan", "p"), "p",
                         _attested("op-k-1", "k", "post-merge"))  # fmt: skip
    quiet.wt_commit(_after(quiet), "chore(fr): this run's op after the merge")
    _fetch(quiet)

    read, _ = _held(route, landed, tmp_path, OPS_POST)

    assert read.blockers["ops-post"] == (), read.blockers


# --- l-errors-r10, l-docs-accuracy-r12: a name with a dot -----------------------------------


def _cursor_names(root: Path, step: str, kind: str, path: str) -> None:
    cursor = root / KIND_DIRS["run"] / "r1.yaml"
    doc = yaml.safe_load(cursor.read_text())
    doc["steps"][step]["emitted"][kind] = path
    cursor.write_text(yaml.safe_dump(doc))


@ROUTES
@pytest.mark.parametrize(
    ("journal", "at_the_landing", "passes"),
    [("p.2", False, True), ("p", False, False), ("p.2", True, False)],
    ids=["own-after", "stem-sibling-after", "own-at-the-landing"],
)
def test_a_plan_with_a_dotted_name_is_judged_by_its_own_journal(
    route: str, journal: str, at_the_landing: bool, passes: bool, quiet: Product, tmp_path: Path
) -> None:
    """The run's plan `p.2` beside its sibling `p`: only `p.2`'s evidence closes its op, and
    only when it was recorded after the landing."""
    import shutil

    root = quiet.feature_root("a")

    def record() -> None:
        append_journal_entry(journal_path(_after(quiet), "plan", journal), journal,
                             _attested("op-k-1", "k", "post-merge"))  # fmt: skip
        quiet.wt_commit(_after(quiet), "chore(fr): op k closed")
        _fetch(quiet)

    def before() -> None:
        _ops_post_row(root / SPEC)
        (root / PLAN / "ops.yaml").write_text(
            "schema_version: 1\nops:\n  - id: k\n    summary: s\n    phase: post-merge\n"
        )
        shutil.copytree(root / PLAN, root / f"{PLAN}.2")
        _cursor_names(root, "plan", "plan", f"{PLAN}.2")
        if at_the_landing:
            record()

    landed = _quiet_landed(quiet, walk=False, outcome=None, before=before)
    if not at_the_landing:
        record()

    read, _ = _held(route, landed, tmp_path, OPS_POST)

    lines = [x for x in read.blockers["ops-post"] if x.startswith("op k")]
    assert (lines == []) == passes, read.blockers
    assert any("before the PR merged" in x for x in lines) == at_the_landing, lines
    view = landed.checkout.view()  # a bare name is the plan's own too, never its stem's
    fid = view.layout().feature_of_branch(BRANCH)
    named = [view.ledger_named("journal-plans", n, feature=fid) for n in ("p.2", "p.2.md")]
    assert named[0] == named[1] and (named[0] is not None) == (journal == "p.2"), named


@ROUTES
@pytest.mark.parametrize("at_the_landing", [False, True], ids=["after", "at-the-landing"])
def test_a_spec_with_a_dotted_name_is_judged_by_its_own_journal(
    route: str, at_the_landing: bool, quiet: Product, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    import sys

    from tests.unit import test_triage_ledger_quiet as builder

    dotted = SPEC.replace("s.md", "s.2.md")
    monkeypatch.setattr(builder, "SPEC", dotted)
    monkeypatch.setattr(sys.modules[__name__], "SPEC", dotted)

    def record() -> None:
        append_journal_entry(journal_path(_after(quiet), "spec", "s.2"), "s.2", RAN)
        quiet.wt_commit(_after(quiet), "chore(fr): the step's outcome")
        _fetch(quiet)

    def before() -> None:
        _cursor_names(quiet.feature_root("a"), "brainstorm", "spec", dotted)
        if at_the_landing:
            record()

    landed = _quiet_landed(quiet, walk=False, outcome=None, before=before)
    if not at_the_landing:
        record()

    read, _ = _held(route, landed, tmp_path)

    lines = [x for x in read.blockers["tester"] if x.startswith("Test Plan step 1")]
    assert (lines != []) == at_the_landing, read.blockers
    assert all("recorded only before the PR merged" in x for x in lines), lines


# --- l-security-r9: a planless fix ----------------------------------------------------------


@ROUTES
@pytest.mark.parametrize("how", ["quiet", "squash"])
@pytest.mark.parametrize("gate", ["ops-post", "ops-post@prod", "tester"])
def test_a_planless_fix_is_said_nothing_of_and_no_row_passes_its_gate(
    route: str, how: str, gate: str, quiet: Product, tmp_path: Path
) -> None:
    """The driver copies no declaration of a debug run with no plan, so it cannot say that the
    run's operations are unreadable: its gates stay with their walkers. `ops-pre` holds the
    merge, never a merged PR."""
    from fr.run.followup import DEBUG

    def planless(root: Path) -> None:
        runs = root / KIND_DIRS["run"]
        doc = yaml.safe_load((runs / "r1.yaml").read_text())
        doc |= {"workflow": DEBUG, "steps": {"debug": {"state": "done"}}}
        (runs / "r1.yaml").write_text(yaml.safe_dump(doc))
        (runs / "r1.followup.yml").write_text(
            "schema_version: 1\nops:\n  - {id: k, phase: post-merge, summary: s, check: c}\n"
        )

    if how == "quiet":
        landed = _quiet_landed(quiet, walk=False, outcome=None,
                               before=lambda: planless(quiet.feature_root("a")))  # fmt: skip
    else:
        landed = _repo_landed(tmp_path / "repo", how, walk=False, outcome=None, extra=planless)
    labels = frozenset({f"gate:{gate}", "gate:ops-pre"})

    read, actions = _held(route, landed, tmp_path, labels)

    assert read.run == "r1" and read.promotion_unknown and actions == [], (read, actions)
    walked = replace(read, rows=(GatedRow("r-live", gate, walked=True),))
    planned = gate_actions("", "t/t", read_into(GateLedger(9, labels), walked), (), set())
    assert gate == "tester" or planned == [], planned
