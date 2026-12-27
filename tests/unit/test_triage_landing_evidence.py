"""What a merged PR's landing baseline holds already (spec 2026-12-batch-landing-evidence R7,
R10): the walks of every feature's fragments there, `after-merge/` included, and the ids of the
run's spec- and plan-journal entries, but an outcome still owed there. Under `repo` they are read
at the merge commit. Every repo here is a local sandbox with a bare origin; nothing reaches a
network."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml
from fr.acceptance.model import Walk
from fr.artifacts.paths import KIND_DIRS
from fr.journal.model import JournalEntry, append_journal_entry, journal_path
from fr.triage.baseline import Baseline, Evidence, landed_evidence
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout
from fr.triage.model import BaselineRecord

from tests.unit.acceptance_helpers import write_fragments
from tests.unit.placement_product import Product, _home, quiet
from tests.unit.requirements_support import row
from tests.unit.settings_repo import git
from tests.unit.test_triage_exit_gates_drive import ISSUE
from tests.unit.test_triage_ledger_baseline import OTHER_WALK, WALK, _landed_now, _push
from tests.unit.test_triage_ledger_quiet import BRANCH, PLAN, SPEC, quiet_feature

__all__ = ["_home", "quiet"]

B_WALK = {**OTHER_WALK, "evidence": "b's own walk"}
AMEND_WALK = {**OTHER_WALK, "evidence": "a's amendment of b's row"}
LATER_WALK = {**OTHER_WALK, "at": "2026-12-22T10:00:00Z", "evidence": "after the landing"}


def _walk(w: dict[str, str]) -> Walk:
    return Walk.model_validate(w)


def _entry(eid: str, kind: str = "discovery", scope: str = "spec", **kw: object) -> JournalEntry:
    return JournalEntry.model_validate({
        "kind": kind, "scope": scope, "id": eid, "created": "2026-12-20T00:00:00+00:00",
        "title": eid, "body": "b", **kw,
    })  # fmt: skip


def _record(root: Path, scope: str, slug: str, *entries: JournalEntry) -> None:
    for e in entries:
        append_journal_entry(journal_path(root, scope, slug), slug, e)  # type: ignore[arg-type]


def _owed(eid: str) -> JournalEntry:
    return _entry(eid, "finding", state="open")


def _settles(eid: str, owed: str) -> JournalEntry:
    return _entry(eid, "finding", state="fixed", resolves=owed)


def _after(product: Product) -> Path:
    return product.space.root / "ledger" / "feat__a"


def _after_merge_walk(product: Product, walk: dict[str, str], rid: str = "r-live") -> None:
    """One more walk of *rid* in a's `after-merge/`, as `fr acceptance set-status` adds it."""
    path = _after(product) / KIND_DIRS["acceptance-fragment"] / "s.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = (yaml.safe_load(path.read_text()) if path.is_file() else None) or {
        "schema_version": 1, "feature": "s", "repo": "t/t", "amendments": []
    }  # fmt: skip
    doc["amendments"].append({"row": rid, "op": "set-status", "base": 0, "status": "walked",
                              "notes": "n", "why": "w", "walk": walk})  # fmt: skip
    path.write_text(yaml.safe_dump(doc))
    product.wt_commit(path.parent, "chore(fr): a walk after the merge")
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=product.root, check=True)


def _feature_b(product: Product) -> None:
    """Feature `b`, merged, whose own row `r-other` cites a's spec and carries b's walk."""
    product.feature("b")
    other = {**row(SPEC, rid="r-other"), "issues": [ISSUE], "status": "walked",
             "verify": "live", "walks": [B_WALK]}  # fmt: skip
    write_fragments(product.feature_root("b"), [other], repo="t/t", feature="b")
    product.fr_commit("b", "chore(fr): b's rows")
    product.merge("b")


def _amend_in_own_fragment(product: Product) -> None:
    """a's own fragment, before the landing: its row walked, and b's row amended with a walk."""
    (frag,) = (product.feature_root("a") / KIND_DIRS["acceptance-fragment"]).glob("*.yaml")
    doc = yaml.safe_load(frag.read_text())
    doc["rows"][0] = {**doc["rows"][0], "status": "walked", "walks": [WALK]}
    doc["amendments"] = [{"row": "r-other", "op": "set-status", "base": 0, "status": "walked",
                          "notes": "n", "why": "w", "walk": AMEND_WALK}]  # fmt: skip
    frag.write_text(yaml.safe_dump(doc, sort_keys=False))
    _push(product, "chore(fr): a's walks")


def _evidence(checkout: Checkout, baseline: Baseline) -> Evidence:
    return landed_evidence(checkout, checkout.view(), baseline, branch=BRANCH, spec=SPEC, plan=PLAN)


@pytest.mark.parametrize("clean", [False, True], ids=["old-layout", "clean-tip"])
def test_the_walks_of_every_features_fragments_at_the_landing_are_held(
    quiet: Product, clean: bool
) -> None:
    from tests.unit.clean_product import to_clean

    _feature_b(quiet)
    checkout = quiet_feature(quiet)
    _amend_in_own_fragment(quiet)
    _after_merge_walk(quiet, OTHER_WALK)
    baseline = _landed_now(quiet, checkout)
    _after_merge_walk(quiet, LATER_WALK)
    if clean:
        to_clean(quiet)
        subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)

    got = _evidence(checkout, baseline)

    assert got.walks["r-live"] == {_walk(WALK), _walk(OTHER_WALK)}, got.walks
    assert got.walks["r-other"] == {_walk(B_WALK), _walk(AMEND_WALK)}, got.walks


def test_the_run_journals_ids_at_the_landing_are_held_but_an_outcome_still_owed(
    quiet: Product,
) -> None:
    checkout = quiet_feature(quiet)
    own = quiet.feature_root("a")
    _record(own, "spec", "s", _entry("test-plan-step-1"), _owed("test-plan-step-2"),
            _owed("test-plan-step-3"), _settles("settled-3", "test-plan-step-3"))  # fmt: skip
    _record(own, "plan", "p", _entry("op-k-1", scope="plan"))
    _push(quiet, "chore(fr): journals")
    _record(_after(quiet), "spec", "s", _entry("test-plan-step-4"), _owed("test-plan-step-5"))
    _record(_after(quiet), "plan", "p", _entry("op-k-2", scope="plan"))
    quiet.wt_commit(_after(quiet), "chore(fr): recorded after the merge")
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)
    baseline = _landed_now(quiet, checkout)
    _record(_after(quiet), "spec", "s", _settles("settled-2", "test-plan-step-2"),
            _entry("test-plan-step-6"))  # fmt: skip
    _record(_after(quiet), "plan", "p", _entry("op-k-3", scope="plan"))
    quiet.wt_commit(_after(quiet), "chore(fr): after the landing")
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)

    got = _evidence(checkout, baseline)

    assert got.outcomes == {"test-plan-step-1", "test-plan-step-3", "settled-3",
                            "test-plan-step-4"}  # fmt: skip
    assert got.op_entries == {"op-k-1", "op-k-2"}


def test_an_unreadable_own_fragment_or_journal_at_the_landing_is_a_triage_error(
    quiet: Product,
) -> None:
    checkout = quiet_feature(quiet)
    (frag,) = (quiet.feature_root("a") / KIND_DIRS["acceptance-fragment"]).glob("*.yaml")
    frag.write_text("rows: [ {id: r-live\n")
    _push(quiet, "chore(fr): a broken fragment")
    broken = _landed_now(quiet, checkout)

    with pytest.raises(TriageError, match="fragment"):
        _evidence(checkout, broken)


def test_an_unreadable_journal_at_the_landing_is_a_triage_error(quiet: Product) -> None:
    checkout = quiet_feature(quiet)
    path = journal_path(quiet.feature_root("a"), "spec", "s")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# s\n\n<!-- fr:journal kind=nonsense -->\n### x\n")
    _push(quiet, "chore(fr): a broken journal")

    with pytest.raises(TriageError, match="journal"):
        _evidence(checkout, _landed_now(quiet, checkout))


def test_an_unreadable_after_merge_fragment_is_skipped(quiet: Product) -> None:
    _feature_b(quiet)
    checkout = quiet_feature(quiet)
    path = _after(quiet) / KIND_DIRS["acceptance-fragment"] / "s.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("amendments: [ {row: r-live\n")
    quiet.wt_commit(path.parent, "chore(fr): a broken ledger fragment")
    subprocess.run(["git", "fetch", "-q", "origin"], cwd=quiet.root, check=True)

    got = _evidence(checkout, _landed_now(quiet, checkout))

    assert got.walks["r-other"] == {_walk(B_WALK)}


# --- repo: the merge commit (R10) ---------------------------------------------------------


def _repo_landed(tmp_path: Path) -> tuple[Checkout, Baseline, Path]:
    """`feat/a` brings a fragment with a walk and both journals, merged on `main`."""
    from tests.unit.test_triage_baseline import _land, _repo_product

    repo = _repo_product(tmp_path)
    git(repo, "checkout", "-q", BRANCH)
    live = {**row(SPEC, rid="r-live"), "issues": [ISSUE], "status": "walked", "walks": [WALK]}
    write_fragments(repo, [live], repo="t/t", feature="s")
    _record(repo, "spec", "s", _entry("test-plan-step-1"), _owed("test-plan-step-2"))
    _record(repo, "plan", "p", _entry("op-k-1", scope="plan"))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "feat(a): evidence")
    git(repo, "checkout", "-q", "main")
    merge = _land(repo, "merge")
    record = BaselineRecord(repo="t/t", pr=9, head="h" * 40, merge_commit=merge,
                            merged_at="2026-12-20T10:00:00Z", placement="repo", commit=merge,
                            run="r1")  # fmt: skip
    return Checkout(repo), Baseline(record), repo


def test_under_repo_the_evidence_is_read_at_the_merge_commit_though_the_journals_moved(
    tmp_path: Path,
) -> None:
    checkout, baseline, repo = _repo_landed(tmp_path)
    for scope, slug in (("spec", "s"), ("plan", "p")):
        live = journal_path(repo, scope, slug)  # type: ignore[arg-type]
        archived = repo / KIND_DIRS[f"journal-archived-{scope}s"] / live.name
        archived.parent.mkdir(parents=True, exist_ok=True)
        live.rename(archived)
    (frag,) = (repo / KIND_DIRS["acceptance-fragment"]).glob("*.yaml")
    doc = yaml.safe_load(frag.read_text())
    doc["rows"][0]["walks"].append(LATER_WALK)
    frag.write_text(yaml.safe_dump(doc, sort_keys=False))
    _record(repo, "spec", "s", _entry("test-plan-step-3"))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: archived, and more evidence")
    git(repo, "push", "-q", "origin", "main")
    git(repo, "fetch", "-q", "origin")

    got = landed_evidence(checkout, checkout.view(), baseline, branch=BRANCH, spec=SPEC, plan=PLAN)

    assert got.walks == {"r-live": {_walk(WALK)}}
    assert got.outcomes == {"test-plan-step-1"} and got.op_entries == {"op-k-1"}
