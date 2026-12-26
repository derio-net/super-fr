"""A merged PR's gates are read as its feature stood when the PR landed (spec
2026-12-batch-landing-evidence R1, R2): under quiet the run cursor, spec, plan and rows at the
`fr` commit of the landing, what was recorded after the merge at the tip. Every repo here is a
local sandbox with a bare origin; nothing reaches a network."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT, KIND_DIRS
from fr.journal.model import JournalEntry, append_journal_entry, journal_path
from fr.run.model import RunState, StepRecord, dump_run_state
from fr.triage import ledger
from fr.triage.baseline import Baseline
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.model import BaselineRecord

from tests.unit.acceptance_helpers import write_fragments
from tests.unit.placement_product import Product, _amend, _home, _ledger_write, quiet
from tests.unit.requirements_support import row
from tests.unit.test_triage_exit_gates_drive import ISSUE
from tests.unit.test_triage_ledger_quiet import BRANCH, PLAN, SECTION, SPEC, _put, quiet_feature

__all__ = ["_home", "quiet"]

STEP = "\n## Test Plan\n\n- [tester] (rows: r-live) click it\n"


def _push(product: Product, message: str = "chore(fr): after the landing") -> None:
    product.fr_commit("a", message, push=True)
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=product.root, check=True)


def _landed(product: Product, *, step: bool = False) -> tuple[Checkout, Baseline]:
    """Feature `a` as its PR landed: its `fr` commit then, as the baseline."""
    checkout = quiet_feature(product)
    if step:
        spec = product.feature_root("a") / SPEC
        spec.write_text(spec.read_text() + STEP)
        _push(product, "chore(fr): a Test Plan step")
    commit = checkout.rev_parse("origin/fr")
    feature = checkout.view().feature_of(BRANCH, commit=commit)
    record = BaselineRecord(
        repo="t/t", pr=9, head="h" * 40, merge_commit="m" * 40, merged_at="2026-12-20T10:00:00Z",
        placement="quiet", commit=commit, feature=feature, run="r1",
    )  # fmt: skip
    return checkout, Baseline(record)


def _rows(product: Product, *rows: dict[str, object]) -> None:
    for old in (product.feature_root("a") / KIND_DIRS["acceptance-fragment"]).glob("*.yaml"):
        old.unlink()
    write_fragments(product.feature_root("a"), list(rows), repo="t/t", feature="s")


def _live(**over: object) -> dict[str, object]:
    return {**row(SPEC, rid="r-live"), "issues": [ISSUE], "status": "walk-owed", **over}


WALK = {"strategy": "live", "harness": "claude-code", "model": "m", "outcome": "pass",
        "at": "2026-12-21", "evidence": "log"}  # fmt: skip


def _add_step(p: Product) -> None:
    spec = p.feature_root("a") / SPEC
    spec.write_text(spec.read_text() + STEP)


def _drop_step(p: Product) -> None:
    spec = p.feature_root("a") / SPEC
    spec.write_text(spec.read_text().replace(STEP, ""))


def _add_op(p: Product) -> None:
    ops = "schema_version: 1\nops:\n  - id: k\n    summary: s\n    phase: post-merge\n"
    _put(p, "a", f"{PLAN}/ops.yaml", ops)


def _add_row(p: Product) -> None:
    _rows(p, _live(), {**row(SPEC, rid="r-new"), "issues": [ISSUE], "status": "walk-owed",
                       "verify": "live"})  # fmt: skip


def _drop_row(p: Product) -> None:
    _rows(p)


def _walk_row(p: Product) -> None:
    _rows(p, _live(status="walked", walks=[WALK]))


def _other_spec(p: Product) -> None:
    """The cursor names another spec, whose Verification section names another gate."""
    other = f"{ARTIFACT_ROOT}/specs/t.md"
    _put(p, "a", other, "# T\n\n## Requirements\n\nR1. x\n\n## Verification\n\ngate: developer\n")
    steps = {"brainstorm": StepRecord(state="done", emitted={"spec": other}),
             "plan": StepRecord(state="done", emitted={"plan": PLAN})}  # fmt: skip
    state = RunState(run="r1", workflow="fr-goal@1", branch=BRANCH,
                     started="2026-10-01T00:00:00Z", cursor="deliver", steps=steps)  # fmt: skip
    _put(p, "a", f"{KIND_DIRS['run']}/r1.yaml", dump_run_state(state))


@pytest.mark.parametrize(
    ("edit", "step"),
    [
        (_add_step, False),
        (_drop_step, True),
        (_add_op, False),
        (_add_row, False),
        (_drop_row, False),
        (_walk_row, False),
        (_other_spec, False),
    ],
    ids=[
        "step-added",
        "step-dropped",
        "op-added",
        "row-added",
        "row-dropped",
        "row-walked",
        "cursor-moved",
    ],  # fmt: skip
)
def test_an_edit_after_the_landing_changes_nothing_the_gate_asks_for(
    quiet: Product, edit: Callable[[Product], None], step: bool
) -> None:
    checkout, baseline = _landed(quiet, step=step)
    at_landing = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True)
    edit(quiet)
    _push(quiet)

    today = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True)
    landed = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)

    assert landed == at_landing
    assert today != at_landing  # with no baseline the tip is read, as before


def test_a_row_pushed_later_with_an_earlier_committer_date_is_not_read(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout, baseline = _landed(quiet)
    at_landing = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True)
    quiet.merge("a")
    # a ledger line of its own row: the fold of the feature as it merged is read too
    _ledger_write(quiet, "a", [_amend("r-live", 0, "walk-owed")])
    monkeypatch.setenv("GIT_COMMITTER_DATE", "1000000000 +0000")
    _add_row(quiet)
    from tests.unit.settings_repo import git

    git(quiet.wt, "add", "-A")
    git(quiet.wt, "commit", "-qm", "chore(fr): back-dated")
    git(quiet.wt, "push", "-q", "origin", "HEAD:fr")
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)

    landed = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)

    assert [r.id for r in landed.rows] == [r.id for r in at_landing.rows] == ["r-live"]


def test_an_outcome_recorded_after_the_merge_is_read_at_the_tip(quiet: Product) -> None:
    checkout, baseline = _landed(quiet, step=True)
    held = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)
    assert any("step" in line for line in held.blockers["tester"]), held.blockers
    after = quiet.space.root / "ledger" / "feat__a"
    entry = JournalEntry(
        kind="discovery",
        scope="spec",
        id="test-plan-step-1",  # fmt: skip
        created="2026-12-21T00:00:00+00:00",
        title="ran",
        body="ran it",
    )
    append_journal_entry(journal_path(after, "spec", "s"), "s", entry)
    quiet.wt_commit(after, "chore(fr): an outcome after the merge")
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)

    got = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)

    assert not any("step" in line for line in got.blockers["tester"]), got.blockers


def test_a_landing_whose_feature_the_tip_does_not_hold_is_a_triage_error(
    quiet: Product,
) -> None:
    checkout, baseline = _landed(quiet)
    gone = Baseline(baseline.record.model_copy(update={"feature": "2026-12-nobody"}))

    with pytest.raises(TriageError, match="cannot be told"):
        ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=gone)


def test_a_cursor_read_at_the_landing_ignores_the_tip(quiet: Product) -> None:
    checkout, baseline = _landed(quiet)
    _other_spec(quiet)
    _push(quiet)

    docs = ledger.read_cursors(checkout, "origin/main", branch=BRANCH, landed=baseline.commit)

    assert [d["steps"]["brainstorm"]["emitted"]["spec"] for _, d in docs] == [SPEC]  # type: ignore[index]
    assert yaml.safe_load(docs[0][0])["run"] == "r1"


def test_a_landing_in_the_old_layout_is_read_through_formerly_at_a_clean_tip(
    quiet: Product,
) -> None:
    from tests.unit.clean_product import to_clean

    checkout, baseline = _landed(quiet)
    at_landing = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True)
    to_clean(quiet)
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)

    landed = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)

    assert landed == at_landing


def test_a_branch_used_again_reads_the_feature_that_landed_not_the_later_one(
    quiet: Product,
) -> None:
    from tests.unit.clean_product import to_clean

    checkout, baseline = _landed(quiet, step=True)
    at_landing = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True)
    to_clean(quiet)
    first = quiet.feature_root("a")
    (first / "after-merge").mkdir(exist_ok=True)
    (first / "after-merge" / "merged.yaml").write_text(f"- merged: {'m' * 40}\n  pr: 9\n")
    quiet.fr_commit("a", "chore(fr): a merged")
    base = checkout.rev_parse("origin/main")
    quiet._book("a", base, None)  # a later feature claims `feat/a` again
    second = quiet.feature_root("a")
    assert second != first
    steps = {"brainstorm": StepRecord(state="done", emitted={"spec": SPEC})}
    state = RunState(run="r2", workflow="fr-goal@1", branch=BRANCH,
                     started="2026-12-21T00:00:00Z", cursor="deliver", steps=steps)  # fmt: skip
    (second / "runs").mkdir(parents=True, exist_ok=True)
    (second / "runs" / "r2.yaml").write_text(dump_run_state(state))
    outcome = JournalEntry(
        kind="discovery",
        scope="spec",
        id="test-plan-step-1",
        title="ran",
        created="2026-12-21T00:00:00+00:00",
        body="the later feature's",
    )
    later = quiet.after("a", "journal-specs")  # type: ignore[attr-defined]
    later.parent.mkdir(parents=True, exist_ok=True)
    append_journal_entry(later, "s", outcome)  # l-tests-r11: never the landed feature's
    _push(quiet, "chore(fr): feat/a again")

    today = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True)
    landed = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)

    assert today.run != "r1"  # with no baseline the tip's feature of `feat/a` is the later one
    assert landed == at_landing and landed.run == "r1"


# --- review p1-r1, p1-r9: the fold reads the run's own feature as it stood at the landing ----

OTHER_WALK = {"strategy": "live", "harness": "operator", "model": "human", "outcome": "pass",
              "at": "2026-12-12T10:00:00Z", "evidence": "it spun"}  # fmt: skip


def _other_feature(product: Product) -> None:
    """Feature `b`, merged before the landing, defines `r-other`, a gated row citing a's spec."""
    product.feature("b")
    other = {**row(SPEC, rid="r-other"), "issues": [ISSUE], "status": "walk-owed",
             "verify": "live"}  # fmt: skip
    write_fragments(product.feature_root("b"), [other], repo="t/t", feature="b")
    product.fr_commit("b", "chore(fr): b's rows")
    product.merge("b")


def _back_dated(
    product: Product, monkeypatch: pytest.MonkeyPatch, edit: Callable[[], None]
) -> None:
    """*edit* a's own files, committed with a committer date long before every merge."""
    from tests.unit.settings_repo import git

    edit()
    monkeypatch.setenv("GIT_COMMITTER_DATE", "1000000000 +0000")
    git(product.wt, "add", "-A")
    git(product.wt, "commit", "-qm", "chore(fr): back-dated")
    git(product.wt, "push", "-q", "origin", "HEAD:fr")
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=product.root, check=True)


def _walked(read: ledger.LedgerRead) -> dict[str, bool]:
    return {r.id: r.walked for r in read.rows}


@pytest.mark.parametrize("clean", [False, True], ids=["old-layout", "clean-tip"])
def test_a_back_dated_amendment_of_another_features_row_in_the_own_fragment_counts_nothing(
    quiet: Product, monkeypatch: pytest.MonkeyPatch, clean: bool
) -> None:
    from tests.unit.clean_product import to_clean

    _other_feature(quiet)
    checkout, baseline = _landed(quiet)
    quiet.merge("a")
    at_landing = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True)
    assert _walked(at_landing) == {"r-live": False, "r-other": False}
    if clean:
        to_clean(quiet)
        subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)
    frags = [
        p for p in quiet.feature_root("a").rglob("*.yaml")
        if "rows" in (yaml.safe_load(p.read_text()) or {})
    ]  # fmt: skip
    assert len(frags) == 1

    def amend() -> None:
        doc = yaml.safe_load(frags[0].read_text())
        doc["amendments"] = [{"row": "r-other", "op": "set-status", "base": 0, "status": "walked",
                              "notes": "n", "why": "w", "walk": OTHER_WALK}]  # fmt: skip
        frags[0].write_text(yaml.safe_dump(doc, sort_keys=False))

    _back_dated(quiet, monkeypatch, amend)

    today = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True)
    landed = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)

    assert _walked(today)["r-other"] is True  # the date-frozen fold takes it in
    assert _walked(landed) == {"r-live": False, "r-other": False}


def test_a_back_dated_own_row_that_a_later_commit_drops_is_not_read(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    _other_feature(quiet)
    checkout, baseline = _landed(quiet)
    quiet.merge("a")
    _back_dated(quiet, monkeypatch, lambda: _add_row(quiet))
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    from tests.unit.placement_product import tick

    tick()
    _rows(quiet, _live())
    _push(quiet, "chore(fr): r-new dropped")

    landed = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)

    assert sorted(_walked(landed)) == ["r-live", "r-other"]


def test_a_row_added_later_with_another_features_id_leaves_the_ledger_readable(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    _other_feature(quiet)
    checkout, baseline = _landed(quiet)
    quiet.merge("a")
    clash = {**row(SPEC, rid="r-other"), "issues": [ISSUE], "status": "walk-owed"}
    _back_dated(quiet, monkeypatch, lambda: _rows(quiet, _live(), clash))

    landed = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)

    assert sorted(_walked(landed)) == ["r-live", "r-other"]


# --- review p1-r6: the baseline's own run is read ---------------------------------------------


def test_the_baselines_run_is_read_and_its_absence_is_an_error(quiet: Product) -> None:
    checkout, baseline = _landed(quiet)
    other = Baseline(baseline.record.model_copy(update={"run": "zz-new"}))

    with pytest.raises(TriageError, match="zz-new"):
        ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=other)


def test_under_repo_a_branch_used_again_reads_the_run_that_landed(tmp_path: Path) -> None:
    """r1 landed and was archived; `zz-new` took the branch again on the default branch."""
    from tests.unit.test_triage_baseline import _land, _repo_product

    repo = _repo_product(tmp_path)
    merge = _land(repo, "merge")
    from tests.unit.settings_repo import git

    run = repo / KIND_DIRS["run"] / "r1.yaml"
    archived = repo / KIND_DIRS["run-archived"] / "r1.yaml"
    archived.parent.mkdir(parents=True, exist_ok=True)
    run.rename(archived)
    state = RunState(run="zz-new", workflow="fr-goal@1", branch=BRANCH,
                     started="2026-12-21T00:00:00Z", cursor="deliver", steps={})  # fmt: skip
    run.with_name("zz-new.yaml").write_text(dump_run_state(state))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: zz-new")
    git(repo, "push", "-q", "origin", "main")
    git(repo, "fetch", "-q", "origin")
    record = BaselineRecord(repo="t/t", pr=9, head="h" * 40, merge_commit=merge,
                            merged_at="2026-12-20T10:00:00Z", placement="repo", commit=merge,
                            run="r1")  # fmt: skip

    read = ledger.gated_rows_at(Checkout(repo), "origin/main", BRANCH, baseline=Baseline(record))

    assert read.run == "r1"


# --- review p1-r17: the fold reads the run's own spec and cursors as they landed too --------


def _far_feature(product: Product) -> None:
    """Feature `z`, merged, defines `r-far`, a row only a's spec gates: z's own spec asks for no
    verification after the merge."""
    product.feature("z")
    far = {**row(SPEC, rid="r-far"), "issues": [ISSUE], "status": "walk-owed"}
    write_fragments(product.feature_root("z"), [far], repo="t/t", feature="z")
    _put(product, "z", f"{ARTIFACT_ROOT}/specs/z.md",
         "# Z\n\n## Requirements\n\nR1. x\n\n## Verification\n\nstrategy: none\n")  # fmt: skip
    product.fr_commit("z", "chore(fr): z's rows")
    product.merge("z")


def _spec_section(product: Product, section: str) -> None:
    spec = product.feature_root("a") / SPEC
    head = spec.read_text().split("## Verification", 1)[0]
    spec.write_text(f"{head}## Verification\n\n{section}")


def _walk_after_merge(product: Product, rid: str) -> None:
    """A walk of *rid* in a's `after-merge/`, as `fr acceptance set-status --walk` records it."""
    amend = {"row": rid, "op": "set-status", "base": 0, "status": "walked", "notes": "n",
             "why": "w", "walk": OTHER_WALK}  # fmt: skip
    path = product.space.root / "ledger" / "feat__a" / KIND_DIRS["acceptance-fragment"] / "s.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {"schema_version": 1, "feature": "s", "repo": "t/t", "amendments": [amend]}
    path.write_text(yaml.safe_dump(doc))
    product.wt_commit(path.parent, "chore(fr): a walk after the merge")
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=product.root, check=True)


def test_a_back_dated_spec_edit_cannot_make_a_row_only_its_gate_holds_read_walked(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    _far_feature(quiet)
    checkout = quiet_feature(quiet)
    _spec_section(quiet, SECTION + "- r-far: live — needs the merged build\n")
    _push(quiet, "chore(fr): a's spec gates r-far")
    baseline = _landed_now(quiet, checkout)
    quiet.merge("a")
    _walk_after_merge(quiet, "r-far")
    held = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)
    assert _walked(held).get("r-far") is False, _walked(held)

    _back_dated(quiet, monkeypatch, lambda: _spec_section(quiet, "strategy: none\n"))

    landed = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)
    assert _walked(landed) == _walked(held)
    assert landed.blockers == held.blockers


def test_a_back_dated_gate_line_cannot_unwalk_a_row_walked_after_the_merge(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout, baseline = _landed(quiet)
    quiet.merge("a")
    _walk_after_merge(quiet, "r-live")
    walked = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)
    assert _walked(walked) == {"r-live": True}, walked

    _back_dated(
        quiet, monkeypatch, lambda: _spec_section(quiet, SECTION + "gate: r-live=ops-post\n")
    )

    landed = ledger.gated_rows_at(checkout, "origin/main", BRANCH, blockers=True, baseline=baseline)
    assert _walked(landed) == {"r-live": True}


def _landed_now(product: Product, checkout: Checkout) -> Baseline:
    commit = checkout.rev_parse("origin/fr")
    feature = checkout.view().feature_of(BRANCH, commit=commit)
    record = BaselineRecord(
        repo="t/t", pr=9, head="h" * 40, merge_commit="m" * 40, merged_at="2026-12-20T10:00:00Z",
        placement="quiet", commit=commit, feature=feature, run="r1",
    )  # fmt: skip
    return Baseline(record)


def test_the_fold_reads_the_pinned_features_spec_and_cursors_at_its_pin(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What every reader of the fold asks (`Admission`, `read_ahead`, `CleanAsMerged`): where a
    merged feature's files froze. A back-dated spec edit moves the date's answer, not the pin's."""
    from dataclasses import replace

    from fr.placement.merged import merged_features

    checkout, baseline = _landed(quiet)
    quiet.merge("a")
    _back_dated(quiet, monkeypatch, lambda: _spec_section(quiet, "strategy: none\n"))
    view = checkout.view()
    pin = view.clean_commit(baseline.commit)
    layout = view.on_disk()
    merged = layout.rows_merged(merged_features(layout, checkout.path))
    (mine,) = [f for f in merged.features if f.feature == baseline.feature]

    for kind in ("spec", "run", "acceptance-fragment"):
        dated = layout.frozen_commits([mine], kind)[mine.feature][0]
        pinned = replace(layout, pins={mine.feature: pin}).frozen_commits([mine], kind)
        assert dated != pin and pinned == {mine.feature: (pin, None)}, kind
