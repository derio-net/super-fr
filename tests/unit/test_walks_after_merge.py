"""Walks and links recorded after a merge (super-fr#2005): the numbering of a row's
amendments never depends on a forge label, a link undoes no waiting walk, the wave driver
reads what the ledger holds, and fr reads back every ledger fragment it writes."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import KIND_DIRS
from fr.placement.merged import MergedPr
from fr.triage import ledger
from fr.triage.gitseam import Checkout

from tests.unit.clean_product import to_clean
from tests.unit.placement_product import (
    REPO,
    ROW,
    FakeForge,
    Product,
    _amend,
    _fold,
    _fr_run,
    _home,
    _ledger_write,
    _set,
    _st,
    quiet,
)
from tests.unit.settings_repo import git
from tests.unit.test_ledger_gate_claims import (
    SPEC,
    WALK,
    _entry,
    _forge,
    _merged_a,
    _owed,
    _rows,
    _spec,
    _walk,
)
from tests.unit.test_triage_ledger_quiet import BRANCH, quiet_feature

__all__ = ["_home", "quiet"]

PASSED = "gate:ops-post-passed"
HELD = "gate:ops-post"
AGAIN = {**WALK, "at": "2026-12-12T12:00:00Z", "evidence": "it spun again"}


def _set_status(product: Product, *args: str, feature: str = "a") -> None:
    to_clean(product)
    done = _fr_run(
        product.root, "acceptance", "set-status", "--id", ROW, "--feature", feature, *args
    )
    assert done.exit_code == 0, done.output


def _record_walk(product: Product, note: str, **kw: Any) -> None:
    _set_status(
        product, "--status", "walked", "--notes", note, "--walk", note, "--harness", "operator",
        "--model", "human", "--strategy", "live", **kw,
    )  # fmt: skip


def _row(folded: Any) -> Any:
    return {r.id: r for r in folded.matrix.rows}[ROW]


def _link(product: Product, issue: str = "o/r#9", *extra: str) -> None:
    _set_status(product, "--issue", issue, *extra)


# --- repeats: the base a writer names holds on both sides of the label ------------------


def test_two_walks_recorded_before_the_label_contest_nothing(quiet: Product) -> None:
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _record_walk(quiet, "one")
    _record_walk(quiet, "two")
    held = _fold(quiet.root, _forge(quiet, sha, HELD))
    assert _st(held) == "not-implemented" and ROW not in held.contested
    assert _owed(quiet, "ops-post") == []
    passed = _fold(quiet.root, _forge(quiet, sha, PASSED))
    assert _st(passed) == "walked" and ROW not in passed.contested
    assert [w.evidence for w in _row(passed).walks] == ["one", "two"]


def test_a_rows_revision_is_the_same_before_and_after_the_label(quiet: Product) -> None:
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet)
    _ledger_write(quiet, "a", [_set(ROW, 1, "walk-owed", verify="none")])  # never counts
    _ledger_write(quiet, "a", [_set(ROW, 2, "unwired")])
    for label in (HELD, PASSED):
        folded = _fold(quiet.root, _forge(quiet, sha, label))
        assert folded.revisions[ROW] == 3, label
        assert ROW not in folded.contested, label


def test_a_walk_written_against_a_passed_base_still_contests(quiet: Product) -> None:
    """R17 holds: two walkers who did not see each other leave the row contested."""
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet)
    _ledger_write(quiet, "a", [_set(ROW, 0, "walked", walk=AGAIN)])
    assert ROW in _fold(quiet.root, _forge(quiet, sha, PASSED)).contested


def test_a_withheld_walk_clears_no_contest(quiet: Product) -> None:
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _ledger_write(quiet, "a", [_amend(ROW, 0, "unwired")])
    _ledger_write(quiet, "a", [_amend(ROW, 0, "walk-owed")])  # stale
    _walk(quiet, base=2)
    assert ROW in _fold(quiet.root, _forge(quiet, sha, HELD)).contested
    assert ROW not in _fold(quiet.root, _forge(quiet, sha, PASSED)).contested


def test_a_change_in_the_frozen_root_takes_no_revision(quiet: Product) -> None:
    """Only its own branch reads it, so a number it took would differ from every other view."""
    _merged_a(quiet, f"gate: {ROW}=devops")
    quiet.write_fragment("a", _rows(), [_set(ROW, 0, "walked", walk=WALK)])
    git(quiet.root, "checkout", "-q", "feat/a")
    assert _fold(quiet.root).revisions[ROW] == 0


# --- a link states no status ------------------------------------------------------------


@pytest.mark.parametrize("note", [(), ("--notes", "tracked")], ids=["bare", "with a note"])
def test_a_link_after_a_waiting_walk_keeps_the_walk(quiet: Product, note: tuple[str, ...]) -> None:
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _record_walk(quiet, "one")
    _link(quiet, "o/r#9", *note)
    assert _owed(quiet, "ops-post") == []
    held = _row(_fold(quiet.root, _forge(quiet, sha, HELD)))
    assert (held.status, held.issues) == ("not-implemented", ("o/r#9",)), "the link counts now"
    folded = _fold(quiet.root, _forge(quiet, sha, PASSED))
    passed = _row(folded)
    assert (passed.status, passed.issues) == ("walked", ("o/r#9",))
    assert passed.notes == "; ".join(("one", *note[1:]))
    assert ROW not in folded.contested


def test_a_link_with_no_walk_waiting_moves_nothing(quiet: Product) -> None:
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    before = _row(_fold(quiet.root, _forge(quiet, sha, HELD)))
    _link(quiet)
    for label in (HELD, PASSED):
        row = _row(_fold(quiet.root, _forge(quiet, sha, label)))
        assert row == before.model_copy(update={"issues": ("o/r#9",)})


def test_a_status_restated_by_hand_still_takes_the_walk_back(quiet: Product) -> None:
    """`--status` is a statement about the row, whatever it read before: only the link-only
    form states none."""
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _record_walk(quiet, "one")
    _set_status(quiet, "--status", "not-implemented", "--notes", "wrong build", "--issue", "o/r#9")
    assert _owed(quiet, "ops-post") == [f"row {ROW} (ops-post)"]
    assert _st(_fold(quiet.root, _forge(quiet, sha, PASSED))) == "not-implemented"


@pytest.mark.parametrize("first", [True, False], ids=["first ledger write", "a later one"])
def test_an_amendment_committed_and_never_pushed_counts_in_the_next_base(
    quiet: Product, first: bool
) -> None:
    """gh#2214: `amend` was stopped between its commit and its push; the next write of the row
    goes out with it, so naming the pushed revision would contest the row."""
    _merged_a(quiet, f"gate: {ROW}=devops")
    to_clean(quiet)
    if not first:
        _ledger_write(quiet, "a", [_amend(ROW, 0, "unwired")])
    _ledger_write(quiet, "a", [_amend(ROW, 0 if first else 1, "walk-owed")], push=False)

    _set_status(quiet, "--status", "not-implemented", "--notes", "again")

    folded = _fold(quiet.root)
    assert ROW not in folded.contested
    assert folded.revisions[ROW] == (2 if first else 3)
    assert _st(folded) == "not-implemented"


def test_a_second_link_keeps_the_first(quiet: Product) -> None:
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _record_walk(quiet, "one")
    _link(quiet, "o/r#9")
    _link(quiet, "o/r#10")
    for label, status in ((HELD, "not-implemented"), (PASSED, "walked")):
        row = _row(_fold(quiet.root, _forge(quiet, sha, label)))
        assert (row.status, row.issues) == (status, ("o/r#9", "o/r#10"))


def test_a_closeouts_tracker_link_keeps_a_waiting_walk(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The close-out links an owed gate's tracker the same way, whatever it could read of the
    label."""
    from fr import closeout
    from fr.artifacts.paths import space_for
    from fr.triage.batch_drive_types import GatedRow

    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _record_walk(quiet, "one")
    monkeypatch.setattr(closeout, "_gated_rows", lambda *a: (GatedRow(ROW, "ops-post", False, ()),))
    reading = closeout._Reading(owed={"ops-post": "o/r#9"}, spec_slug=SPEC)
    space = space_for(quiet.root)
    assert (
        closeout._link_owed_rows(quiet.root, space, quiet.feature_id("a"), "feat/a", reading)
        is None
    )
    row = _row(_fold(quiet.root, _forge(quiet, sha, PASSED)))
    assert (row.status, row.issues) == ("walked", ("o/r#9",))


def _d_gates_the_row_too(product: Product) -> None:
    """Feature d, merged after a: it amended a's row in its own fragments, and its own spec,
    which the row cites, gates it."""
    product.feature("d")
    _spec(product, "d", f"gate: {ROW}=devops")
    spec = product.feature_root("d") / KIND_DIRS["spec"] / "a-design.md"
    spec.rename(spec.with_name("d-design.md"))
    product.write_fragment("d", [], [_amend(ROW, 0, "walk-owed")])
    product.fr_commit("d")
    product.merge("d")


def _cited_by_both() -> list[dict[str, Any]]:
    (row, *rest) = _rows()
    return [{**row, "origin": ["spec:a#R1", "spec:d#R1"]}, *rest]


def test_a_link_through_another_features_ledger_walks_nothing(quiet: Product) -> None:
    """d-r1: d's passed label vouches for d's check, not for the walk a's ledger holds."""
    quiet.feature("a")
    _spec(quiet, "a", f"gate: {ROW}=devops")
    quiet.write_fragment("a", _cited_by_both())
    quiet.fr_commit("a")
    sha_a = quiet.merge("a")
    _d_gates_the_row_too(quiet)
    _record_walk(quiet, "one")
    refused = _fr_run(
        quiet.root, "acceptance", "set-status", "--id", ROW, "--feature", "d", "--issue", "o/r#9"
    )
    assert refused.exit_code != 0
    assert f"link it with `--feature {quiet.feature_id('a')}`" in " ".join(refused.output.split())
    _ledger_write(quiet, "d", [_set(ROW, 2, "walked", issues=["o/r#9"])])  # written by hand

    def forge(label_a: str, label_d: str) -> FakeForge:
        def merged(branch: str, sha: str, label: str, n: int) -> MergedPr:
            return MergedPr(n, None, sha, (label,))

        sha_d = git(quiet.root, "rev-parse", "origin/main").strip()
        return FakeForge({
            "feat/a": [merged("feat/a", sha_a, label_a, 1)],
            "feat/d": [merged("feat/d", sha_d, label_d, 2)],
        })  # fmt: skip

    held = _row(_fold(quiet.root, forge(HELD, PASSED)))
    assert (held.status, held.issues) == ("walk-owed", ("o/r#9",))
    assert _row(_fold(quiet.root, forge(PASSED, HELD))).status == "walked"


def test_a_link_keeps_a_waiting_status_that_is_no_walk(quiet: Product) -> None:
    """d-r10: `manual` waits for the label as a walk does."""
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _set_status(quiet, "--status", "manual", "--notes", "a process")
    _link(quiet)
    row = _row(_fold(quiet.root, _forge(quiet, sha, PASSED)))
    assert (row.status, row.issues) == ("manual", ("o/r#9",))


def test_a_repeated_link_says_its_note_once(quiet: Product) -> None:
    """d-r6: as on a row that waits for nothing."""
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _record_walk(quiet, "one")
    _link(quiet, "o/r#9", "--notes", "see the issue")
    again = _fr_run(
        quiet.root, "acceptance", "set-status", "--id", ROW, "--feature", "a",
        "--issue", "o/r#9", "--notes", "see the issue",
    )  # fmt: skip
    assert "nothing to commit" in " ".join(again.output.split())
    assert _row(_fold(quiet.root, _forge(quiet, sha, PASSED))).notes == "one; see the issue"


def test_walked_is_refused_over_a_later_failing_walk(quiet: Product) -> None:
    """d-r12: the fold would withhold it for good, so the writer says so."""
    (row, *_) = _rows()
    quiet.feature("a", rows=[{**row, "status": "walked", "walks": [WALK]}])
    _spec(quiet, "a")
    quiet.fr_commit("a")
    quiet.merge("a")
    _ledger_write(quiet, "a", [_set(ROW, 0, "failing", walk={**AGAIN, "outcome": "fail"})])
    to_clean(quiet)
    done = _fr_run(
        quiet.root, "acceptance", "set-status", "--id", ROW, "--feature", "a",
        "--status", "walked", "--notes", "fine really",
    )  # fmt: skip
    assert done.exit_code != 0
    assert "latest walk did not pass" in " ".join(done.output.split())


# --- the wave driver's reading ------------------------------------------------------------


TEST_PLAN = "\n## Test Plan\n\n1. [tester] Look at it.\n"


def _driver_read(product: Product, **kw: Any) -> ledger.LedgerRead:
    git(product.root, "fetch", "-q", "origin")
    return ledger.gated_rows_at(Checkout(product.root), "origin/main", BRANCH, **kw)


def _delivered(product: Product, *, plan: str = "") -> None:
    quiet_feature(product)
    if plan:
        spec = next((product.feature_root("a") / KIND_DIRS["spec"]).glob("*.md"))
        spec.write_text(spec.read_text() + plan)
        product.fr_commit("a", "chore(fr): a test plan")
    product.merge("a")


def _ledger_file(product: Product, rel: str, text: str) -> None:
    path = product.space.root / "ledger" / "feat__a" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    git(product.wt, "add", "-A")
    git(product.wt, "commit", "-q", "-m", "chore(fr): ledger")
    git(product.wt, "push", "-q", "origin", "HEAD:fr")


def _ledger_walks(product: Product, *amendments: dict[str, Any]) -> None:
    _ledger_file(product, f"{KIND_DIRS['acceptance-fragment']}/s.yaml", yaml.safe_dump(
        {"schema_version": 1, "feature": "s", "repo": "t/t", "amendments": list(amendments)}
    ))  # fmt: skip


def test_the_driver_reads_a_ledger_walk_of_its_own_gate(quiet: Product) -> None:
    _delivered(quiet)
    before = _driver_read(quiet, blockers=True)
    assert [r.walked for r in before.rows] == [False]
    _ledger_walks(quiet, _set("r-live", 0, "walked", walk=WALK))
    read = _driver_read(quiet, blockers=True)
    assert [(r.id, r.gate, r.walked) for r in read.rows] == [("r-live", "tester", True)]
    assert dict(read.blockers) == {"tester": ()}


def test_the_driver_reads_an_issue_linked_in_the_ledger(quiet: Product) -> None:
    _delivered(quiet)
    _ledger_walks(quiet, _set("r-live", 0, "walk-owed", issues=["t/t#99"]))
    (row,) = _driver_read(quiet).rows
    assert "t/t#99" in row.issues and not row.walked


@pytest.mark.parametrize(
    "amendments",
    [
        [_set("r-live", 0, "walked", walk={**WALK, "outcome": "fail"})],
        [_set("r-live", 0, "walked", walk=WALK), _set("r-live", 1, "walk-owed")],
        [_set("r-live", 0, "walked", walk=WALK, verify="none")],
    ],
    ids=["failed", "taken back", "moves the strategy"],
)
def test_the_driver_counts_no_more_than_the_gates_own_check(
    quiet: Product, amendments: list[dict[str, Any]]
) -> None:
    _delivered(quiet)
    _ledger_walks(quiet, *amendments)
    read = _driver_read(quiet, blockers=True)
    assert [r.walked for r in read.rows] == [False]
    assert read.blockers["tester"]


def test_the_driver_ignores_an_unpushed_ledger_walk(quiet: Product) -> None:
    _delivered(quiet)
    path = quiet.space.root / "ledger/feat__a" / KIND_DIRS["acceptance-fragment"] / "s.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump({
        "schema_version": 1, "feature": "s", "repo": "t/t",
        "amendments": [_set("r-live", 0, "walked", walk=WALK)],
    }))  # fmt: skip
    assert [r.walked for r in _driver_read(quiet).rows] == [False]


def _fragment(product: Product, name: str, rows: list[Any], amendments: Any = ()) -> Path:
    """`Product.write_fragment`, in the repo `quiet_feature` writes for."""
    path = product.write_fragment(name, rows, amendments)
    path.write_text(path.read_text().replace(REPO, "t/t"))
    return path


def _foreign_row(product: Product, **update: Any) -> None:
    """Feature z, merged: it defines a gated row that cites a's spec."""
    product.feature("z")
    row = {**_rows()[0], "id": "r-far", "origin": ["spec:s#R1"], "status": "walk-owed",
           "verify": "live", "notes": "owed", **update}  # fmt: skip
    _fragment(product, "z", [row])
    product.fr_commit("z")
    product.merge("z")


def test_the_driver_reads_a_gated_row_in_another_features_root(quiet: Product) -> None:
    """d-r3: the rows of a run moved to quiet are in a root of their own, as the gate's own
    check knows."""
    _delivered(quiet)
    _foreign_row(quiet)
    _ledger_walks(quiet, _set("r-far", 0, "walked", walk=WALK))
    read = {r.id: r.walked for r in _driver_read(quiet).rows}
    assert read == {"r-live": False, "r-far": False}, "z's PR carries the label of z's row"


def test_the_driver_folds_what_was_pushed_not_the_local_worktree(quiet: Product) -> None:
    """d-r2: a later feature puts the walked row back in debt; the `fr` worktree is behind."""
    _delivered(quiet)
    _ledger_walks(quiet, _set("r-live", 0, "walked", walk=WALK))
    before = git(quiet.wt, "rev-parse", "HEAD").strip()
    quiet.feature("d")
    _fragment(quiet, "d", [], [_amend("r-live", 1, "failing")])
    quiet.fr_commit("d")
    quiet.merge("d")
    git(quiet.wt, "reset", "-q", "--hard", before)
    read = _driver_read(quiet, blockers=True)
    assert [r.walked for r in read.rows] == [False]
    assert read.blockers["tester"]
    assert git(quiet.wt, "rev-parse", "HEAD").strip() == before, "a reader moves no worktree"


def _own_fragment(product: Product) -> Path:
    return product.feature_root("a") / KIND_DIRS["acceptance-fragment"] / "s.yaml"


@pytest.mark.parametrize("damage", ["emptied", "removed"])
def test_a_tip_that_lost_the_runs_rows_hides_none_of_them(quiet: Product, damage: str) -> None:
    """d-r7: the fold reads a feature as it merged, so what is folded is never chosen by what
    its tip says."""
    _delivered(quiet)
    _foreign_row(quiet)
    path = _own_fragment(quiet)
    if damage == "removed":
        path.unlink()
    else:
        path.write_text("schema_version: 1\nfeature: s\nrepo: t/t\nrows: []\n")
    quiet.fr_commit("a")
    read = _driver_read(quiet, blockers=True)
    assert {r.id: r.walked for r in read.rows} == {"r-live": False, "r-far": False}
    assert any("r-live" in b for b in read.blockers["tester"])


def test_a_retraction_removed_at_the_tip_still_counts(quiet: Product) -> None:
    _delivered(quiet)
    _ledger_walks(quiet, _set("r-live", 0, "walked", walk=WALK))
    quiet.feature("d")
    _fragment(quiet, "d", [], [_amend("r-live", 1, "failing")])
    quiet.fr_commit("d")
    quiet.merge("d")
    next((quiet.feature_root("d") / KIND_DIRS["acceptance-fragment"]).glob("*.yaml")).unlink()
    quiet.fr_commit("d")
    assert [r.walked for r in _driver_read(quiet).rows] == [False]


def test_an_unreadable_tip_is_no_answer(quiet: Product) -> None:
    from fr.triage.errors import TriageError

    _delivered(quiet)
    _foreign_row(quiet)
    path = _own_fragment(quiet)
    path.write_text(path.read_text() + "\nnonsense: true\n")
    quiet.fr_commit("a")
    with pytest.raises(TriageError, match="cannot be read"):
        _driver_read(quiet)


def _unfound(monkeypatch: pytest.MonkeyPatch) -> None:
    """Feature a as after a squash merge: git finds no merge of it."""
    import fr.placement.merged as merged

    real = merged.merged_features

    def none_of_a(*a: Any, **kw: Any) -> Any:
        view = real(*a, **kw)
        return replace(view, features=tuple(f for f in view.features if f.feature != "feat__a"))

    monkeypatch.setattr(merged, "merged_features", none_of_a)


def test_a_squash_merged_run_keeps_its_rows_beside_another_roots(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """d-r8, d-r15: the fold knows nothing of the run's own rows; they are read as on main."""
    _delivered(quiet)
    _foreign_row(quiet)
    _unfound(monkeypatch)
    read = _driver_read(quiet, blockers=True)
    assert {r.id: r.walked for r in read.rows} == {"r-live": False, "r-far": False}
    assert any("r-live" in b for b in read.blockers["tester"])


def test_a_ledger_the_fold_cannot_judge_leaves_the_row_unwalked(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    quiet_feature(quiet)
    path = _own_fragment(quiet)
    data = yaml.safe_load(path.read_text())
    data["rows"][0] |= {"status": "walked", "walks": [WALK]}
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    quiet.fr_commit("a")
    quiet.merge("a")
    _foreign_row(quiet)
    _unfound(monkeypatch)
    assert {r.id: r.walked for r in _driver_read(quiet).rows}["r-live"] is True
    _ledger_walks(quiet, _set("r-live", 0, "failing"))
    assert {r.id: r.walked for r in _driver_read(quiet).rows}["r-live"] is False


def test_a_row_the_frozen_root_lacks_is_still_listed(quiet: Product) -> None:
    """d-r13: added to the run's fragment after the merge, so the fold does not know it."""
    _delivered(quiet)
    path = _own_fragment(quiet)
    data = yaml.safe_load(path.read_text())
    data["rows"].append({**data["rows"][0], "id": "r-new", "verify": "live"})
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    quiet.fr_commit("a")
    _ledger_walks(quiet, _set("r-live", 0, "walked", walk=WALK))
    read = _driver_read(quiet, blockers=True)
    assert {r.id: r.walked for r in read.rows} == {"r-live": True, "r-new": False}
    assert any("r-new" in b for b in read.blockers["tester"])


def _own_rows(product: Product, message: str = "chore(fr): late", **update: Any) -> None:
    """Change the run's own fragment on `fr`, as a commit pushed late does."""
    path = _own_fragment(product)
    data = yaml.safe_load(path.read_text())
    data["rows"][0] |= update
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    product.fr_commit("a", message)


@pytest.mark.parametrize("named_by", ["a link", "another root", "a ledger walk"])
def test_only_a_walk_recorded_elsewhere_raises_an_unwalked_row(
    quiet: Product, named_by: str
) -> None:
    """d-r16: the frozen root reads walked, and the run's own tip says the walk failed."""
    quiet_feature(quiet)
    _own_rows(quiet, status="walked", walks=[WALK])
    quiet.merge("a")
    fails = {**WALK, "at": "2026-12-12T11:00:00Z", "outcome": "fail"}
    _own_rows(quiet, status="failing", walks=[WALK, fails])
    assert [r.walked for r in _driver_read(quiet).rows] == [False]
    if named_by == "a link":
        _ledger_walks(quiet, _set("r-live", 0, "walked", issues=["o/r#9"]))
    elif named_by == "another root":
        _foreign_row(quiet)
    else:
        _ledger_walks(
            quiet, _set("r-live", 0, "walked", walk={**WALK, "at": "2026-12-12T12:00:00Z"})
        )
    read = _driver_read(quiet, blockers=True)
    walked = {r.id: r.walked for r in read.rows}["r-live"]
    assert walked is (named_by == "a ledger walk")
    assert bool(read.blockers["tester"]) is not walked


def test_a_retraction_in_another_merged_root_is_heard_after_a_squash_merge(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fold cannot judge the row, so what a merged feature says of it leaves it unwalked;
    a feature that has not merged says nothing yet."""
    quiet_feature(quiet)
    _own_rows(quiet, status="walked", walks=[WALK])
    quiet.merge("a")
    quiet.feature("d")
    _fragment(quiet, "d", [], [_amend("r-live", 0, "failing")])
    quiet.fr_commit("d")
    _unfound(monkeypatch)
    assert [r.walked for r in _driver_read(quiet).rows] == [True]
    quiet.merge("d")
    assert [r.walked for r in _driver_read(quiet).rows] == [False]


def test_a_merged_fragment_that_only_mentions_the_row_blocks_nothing(quiet: Product) -> None:
    """d-r18: main read this run from its own copy alone."""
    _delivered(quiet)
    quiet.feature("u")
    path = _fragment(quiet, "u", [{**_rows()[0], "notes": "unlike r-live, spins"}])
    path.write_text(path.read_text() + "\nnonsense: true\n")
    quiet.fr_commit("u")
    quiet.merge("u")
    assert [(r.id, r.walked) for r in _driver_read(quiet).rows] == [("r-live", False)]


def test_a_failing_walk_taken_out_of_a_ledger_raises_no_older_one(quiet: Product) -> None:
    """The fold no longer reads it, and the run's own copy does: the older walk is not last."""
    quiet_feature(quiet)
    _own_rows(quiet, status="walked", walks=[WALK])
    quiet.merge("a")
    fails = {**WALK, "at": "2026-12-12T11:00:00Z", "outcome": "fail"}
    _own_rows(quiet, status="failing", walks=[WALK, fails])
    _ledger_walks(quiet, _set("r-live", 0, "failing", walk=fails))
    _ledger_walks(quiet, _set("r-live", 0, "walked", issues=["o/r#9"]))
    assert [r.walked for r in _driver_read(quiet).rows] == [False]


@pytest.mark.parametrize("waiting", [True, False])
def test_a_later_failing_walk_in_the_runs_own_copy_wins(
    quiet: Product, monkeypatch: pytest.MonkeyPatch, waiting: bool
) -> None:
    """d-r23: before the label as after it."""
    import fr.placement.merged as merged

    _delivered(quiet)
    labels = HELD if waiting else PASSED
    sha = git(quiet.root, "rev-parse", "origin/main").strip()
    prs = FakeForge({"feat/a": [MergedPr(7, None, sha, (labels.replace("ops-post", "tester"),))]})
    monkeypatch.setattr(merged, "forge_for", lambda root: (prs, ""))
    _ledger_walks(quiet, _set("r-live", 0, "walked", walk=WALK))
    assert [r.walked for r in _driver_read(quiet).rows] == [True]
    fails = {**WALK, "at": "2026-12-12T11:00:00Z", "outcome": "fail"}
    _own_rows(quiet, status="failing", walks=[fails])
    read = _driver_read(quiet, blockers=True)
    assert [r.walked for r in read.rows] == [False] and read.blockers["tester"]


def test_another_rows_equal_walk_is_not_this_rows(quiet: Product) -> None:
    """d-r19: two rows can carry one walk record, as rows walked together do."""
    quiet_feature(quiet)
    _own_rows(quiet, status="walked", walks=[WALK])
    quiet.merge("a")
    _own_rows(quiet, status="walk-owed", walks=[WALK])
    _foreign_row(quiet, status="walked", walks=[WALK])
    _ledger_walks(quiet, _set("r-live", 0, "walked", issues=["o/r#9"]))
    read = {r.id: (r.walked, r.issues) for r in _driver_read(quiet).rows}
    assert read["r-far"][0] is True
    assert read["r-live"][0] is False and "o/r#9" in read["r-live"][1]


def test_a_failing_walk_recorded_elsewhere_raises_nothing(quiet: Product) -> None:
    quiet_feature(quiet)
    _own_rows(quiet, status="walked", walks=[WALK])
    quiet.merge("a")
    fails = {**WALK, "at": "2026-12-12T11:00:00Z", "outcome": "fail"}
    _own_rows(quiet, status="failing", walks=[WALK, fails])
    _ledger_walks(quiet, _set("r-live", 0, "failing", walk=fails))
    assert [r.walked for r in _driver_read(quiet).rows] == [False]


@pytest.mark.parametrize("linked", [False, True])
def test_a_row_the_frozen_root_does_not_gate_stays_gated(quiet: Product, linked: bool) -> None:
    """d-r20: what gates an own row is what its own pushed copy says."""
    quiet_feature(quiet)
    _own_rows(quiet, origin=["spec:other#R1"])
    quiet.merge("a")
    _own_rows(quiet, origin=["spec:s#R1"])
    _foreign_row(quiet, status="walked", walks=[WALK])
    if linked:
        _ledger_walks(quiet, _set("r-live", 0, "walk-owed", issues=["o/r#9"]))
    read = _driver_read(quiet, blockers=True)
    assert {r.id: r.walked for r in read.rows} == {"r-live": False, "r-far": True}
    assert read.blockers["tester"]


def test_an_unrelated_feature_changes_no_own_row(quiet: Product) -> None:
    """d-r22: a walk pushed late to the run's own root reads as it does alone."""
    _delivered(quiet)
    _own_rows(quiet, status="walked", walks=[WALK])
    assert [r.walked for r in _driver_read(quiet).rows] == [True]
    _foreign_row(quiet)
    assert {r.id: r.walked for r in _driver_read(quiet).rows}["r-live"] is True


@pytest.mark.parametrize("broken", ["nonsense: true\n", "{ no yaml\n"])
def test_a_merged_fragment_fr_cannot_parse_holds_the_rows_it_amends(
    quiet: Product, broken: str
) -> None:
    from fr.triage.errors import TriageError

    quiet_feature(quiet)
    _own_rows(quiet, status="walked", walks=[WALK])
    quiet.merge("a")
    quiet.feature("d")
    path = _fragment(quiet, "d", [], [_amend("r-live", 0, "failing")])
    path.write_text(path.read_text() + broken)
    quiet.fr_commit("d")
    quiet.merge("d")
    with pytest.raises(TriageError, match="cannot be read"):
        _driver_read(quiet)


def test_a_link_on_an_unmerged_branch_restates_no_waiting_walk(quiet: Product) -> None:
    """Its amendment would count on merge with no label asked, so it is refused too."""
    _merged_a(quiet, f"gate: {ROW}=devops")
    _record_walk(quiet, "one")
    done = _fr_run(quiet.root, "acceptance", "set-status", "--id", ROW, "--issue", "o/r#9")
    assert done.exit_code != 0
    assert f"link it with `--feature {quiet.feature_id('a')}`" in " ".join(done.output.split()), (
        done.output
    )


def test_the_driver_reads_a_walk_when_the_local_worktree_lacks_the_feature(
    quiet: Product,
) -> None:
    before = git(quiet.wt, "rev-parse", "HEAD").strip()
    _delivered(quiet)
    _ledger_walks(quiet, _set("r-live", 0, "walked", walk=WALK))
    git(quiet.wt, "reset", "-q", "--hard", before)
    assert [r.walked for r in _driver_read(quiet).rows] == [True]


def test_the_driver_reads_a_test_plan_outcome_in_the_ledger(quiet: Product) -> None:
    """A walker records both after the merge, and either alone holds the gate."""
    _delivered(quiet, plan=TEST_PLAN)
    _ledger_walks(quiet, _set("r-live", 0, "walked", walk=WALK))
    (held,) = _driver_read(quiet, blockers=True).blockers["tester"]
    assert "Test Plan step 1" in held and "no recorded outcome" in held
    journal = f"{KIND_DIRS['journal-specs']}/s.md"
    _ledger_file(
        quiet, journal, _entry("spec", "discovery", "test-plan-step-1", "2026-12-12T10:00:00Z")
    )
    assert dict(_driver_read(quiet, blockers=True).blockers) == {"tester": ()}
    _ledger_file(quiet, journal, "<!-- fr:journal kind=finding broken -->\n### x\n")
    (broken,) = _driver_read(quiet, blockers=True).blockers["tester"]
    assert f"journal unreadable, so nothing it records counts ({journal}" in broken


def test_the_driver_folds_only_when_a_ledger_names_its_rows(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fold reads every feature root: most gates have nothing recorded after the merge."""
    import fr.acceptance.fold as fold

    asked: list[Path] = []
    real = fold.fold_of_space
    monkeypatch.setattr(
        fold, "fold_of_space", lambda root, *a, **kw: asked.append(root) or real(root, *a, **kw)
    )
    _delivered(quiet)
    _driver_read(quiet)
    _ledger_walks(quiet, _set("another-row", 0, "walked", walk=WALK))
    _driver_read(quiet)
    assert asked == []
    _ledger_walks(quiet, _set("r-live", 0, "walked", walk=WALK))
    _driver_read(quiet)
    _driver_read(quiet)
    assert len(asked) == 1, "one fold per pair of branch tips"


def test_the_drivers_own_memo_sees_a_new_ledger_walk(quiet: Product) -> None:
    """The batch route remembers a read by the default branch's tip, which a walk recorded on
    the placement branch never moves."""
    from types import SimpleNamespace

    from fr.triage.baseline import Baseline
    from fr.triage.wave_driver import WaveDriver

    from tests.unit.test_triage_exit_gates_drive import landed_at

    _delivered(quiet)
    git(quiet.root, "fetch", "-q", "origin")
    commit = git(quiet.root, "rev-parse", "origin/fr").strip()
    feature = Checkout(quiet.root).view().feature_of(BRANCH, commit=commit)
    landing = Baseline(landed_at(commit).record.model_copy(update={"feature": feature}))

    class Stub:
        _ledger_rows: dict[Any, Any] = {}

        def _fetched_reader(self, repo: str) -> Checkout:
            git(quiet.root, "fetch", "-q", "origin")
            return Checkout(quiet.root)

        def _landing(self, *a: Any) -> Any:
            return landing

    pr = SimpleNamespace(repo="t/t", number=1)

    def walked() -> list[bool]:
        read = WaveDriver._gated_rows(Stub(), None, None, pr, BRANCH, "b1")  # type: ignore[arg-type]
        assert read is not None
        return [r.walked for r in read.rows]

    assert walked() == [False]
    _ledger_walks(quiet, _set("r-live", 0, "walked", walk=WALK))
    assert walked() == [True]


def test_passing_a_gate_forgets_what_was_read_under_the_old_label(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """d-r9: another run's row may have waited for the label just added, and no tip moved."""
    from types import SimpleNamespace

    from fr.triage import wave_driver_execute as execute
    from fr.triage.batch_drive_types import Action
    from fr.verification.lifecycle import Lifecycle

    monkeypatch.setattr(execute, "pass_gate", lambda *a, **kw: None)
    driver = SimpleNamespace(
        _ledger_rows={("t/t", "x", "b"): None}, client=lambda *a: None,
        ledger_off=lambda *a: None, forge_off=lambda *a: "trackers are off",
        pr_lifecycle=lambda *a: Lifecycle({}, (), ()),  # an untyped PR: no markers
    )  # fmt: skip
    ledger._FOLDS[("x",)] = None  # type: ignore[assignment]
    action = Action("gate-pass", "b", "pass: walked", pr=1, gate="tester")
    execute.ExecuteMixin._pass_gate(driver, action, None, "t/t")  # type: ignore[arg-type]
    assert not driver._ledger_rows and not ledger._FOLDS


def test_a_release_reads_ledger_walks_without_the_forge(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """exit-gates R21: the release decision holds no credential and asks no forge."""
    import fr.placement.merged as merged
    from fr.commands.release_cmd import owed_rows_reader

    def no(root: Path) -> Any:
        raise AssertionError("the release decision asked the forge")

    _delivered(quiet)
    _ledger_walks(quiet, _set("r-live", 0, "walked", walk=WALK))
    git(quiet.root, "fetch", "-q", "origin")
    monkeypatch.setattr(merged, "forge_for", no)
    assert owed_rows_reader(quiet.root)(BRANCH) == {}


# --- a gated row in a fragment that is not its spec's ------------------------------------


def _merged_legacy(product: Product) -> str:
    """Feature a, merged: its spec and run, its gated row in `legacy.yaml`."""
    product.feature("a")
    _spec(product, "a", f"gate: {ROW}=devops")
    frag = product.feature_root("a") / KIND_DIRS["acceptance-fragment"] / "legacy.yaml"
    frag.parent.mkdir(parents=True, exist_ok=True)
    frag.write_text(yaml.safe_dump(
        {"schema_version": 1, "feature": "legacy", "repo": REPO, "rows": _rows()}
    ))  # fmt: skip
    product.fr_commit("a")
    return product.merge("a")


def test_a_walk_of_a_gated_row_in_legacy_waits_for_no_label(quiet: Product) -> None:
    """A row no feature owns (`repo/legacy-acceptance.yaml`) is delivered by no pull request, so
    whose label its walk waits for cannot be told (R24): the walk stays owed."""
    sha = _merged_legacy(quiet)
    to_clean(quiet)
    _ledger_write(quiet, "a", [_set(ROW, 0, "walked", walk=WALK)])
    now = _fold(quiet.root, _forge(quiet, sha, PASSED))
    assert _st(now) == "not-implemented"
    assert any(ROW in n for n in now.notices), now.notices


def test_an_after_merge_fragment_that_names_another_feature_is_not_read(quiet: Product) -> None:
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    to_clean(quiet)
    path = quiet.after_merge_fragment("a")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(
        {"schema_version": 1, "feature": "other", "repo": REPO,
         "amendments": [_set(ROW, 0, "walked", walk=WALK)]}
    ))  # fmt: skip
    quiet.wt_commit(path, "chore(fr): a fragment of another")
    folded = _fold(quiet.root, _forge(quiet, sha, PASSED))
    assert any("names feature other" in n for n in folded.notices), folded.notices
    assert _st(folded) == "not-implemented"
