"""What lets a walk recorded after the merge count, for the gate it claims (cut-over
2026-12-12, spec 2026-12-03-metadata-off-product-branch R6).

A ledger walk on a gated row counts only with the passed label of the merged PR. Three
defects made that label unreachable: the gate would not pass until the walk counted, the
label asked for was the strategy's gate and not the one the row's spec declares, and a row
the move to quiet filed under `moved/<slug>` asked a branch that never had a PR.
"""

from __future__ import annotations

from typing import Any

import pytest
import yaml
from fr.artifacts.paths import KIND_DIRS
from fr.placement.merged import MergedPr
from fr.run.model import parse_run_state

from tests.unit.settings_repo import git
from tests.unit.test_placement_merged import (
    REPO,
    ROW,
    FakeForge,
    Product,
    _fold,
    _gated,
    _home,
    _ledger_write,
    _set,
    _st,
    quiet,
    tick,
)

__all__ = ["_home", "quiet"]

SPEC = "a"
WALK = {"strategy": "live", "harness": "operator", "model": "human", "outcome": "pass",
        "at": "2026-12-12T10:00:00Z", "evidence": "it spun"}  # fmt: skip


def _rows() -> list[dict[str, Any]]:
    return [{**_gated(), "origin": [f"spec:{SPEC}#R1"]}]


def _spec(product: Product, name: str, *lines: str) -> None:
    path = product.feature_root(name) / KIND_DIRS["spec"] / f"{SPEC}-design.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join(("strategy: none", f"- {ROW}: live — only the live widget spins", *lines))
    path.write_text(f"# A\n\n## Verification\n\n{body}\n\n## Test Plan\n\n1. [tester] Spin it.\n")


def _cursor(product: Product, name: str, *, spec: str = SPEC, branch: str | None = None) -> str:
    text = (
        f"run: r{name}\nworkflow: fr-goal@1\nbranch: {branch or f'feat/{name}'}\n"
        "started: '2026-12-01T09:00:00Z'\ncursor: deliver\nsteps:\n  brainstorm:\n"
        f"    state: done\n    emitted: {{spec: {KIND_DIRS['spec']}/{spec}-design.md}}\n"
        "  deliver: {state: done}\n"
    )
    path = product.feature_root(name) / KIND_DIRS["run"] / f"r{name}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return text


def _forge(product: Product, sha: str, *labels: str, name: str = "a") -> FakeForge:
    head = git(product.root, "rev-parse", f"feat/{name}").strip()
    return FakeForge({f"feat/{name}": [MergedPr(7, head, sha, labels=labels)]})


def _walk(product: Product, ledger: str = "a", base: int = 0, **extra: Any) -> None:
    _ledger_write(product, ledger, [_set(ROW, base, "walked", walk=WALK, **extra)])


def _merged_a(product: Product, *gate_lines: str) -> str:
    """Feature a, merged: its spec (with *gate_lines*), its gated row and its run."""
    product.feature("a", rows=_rows())
    _spec(product, "a", *gate_lines)
    _cursor(product, "a")
    product.fr_commit("a")
    return product.merge("a")


def _owed(product: Product, gate: str, *, run: str = "a", branch: str | None = None) -> list[str]:
    """The gated rows *gate*'s own check still finds unwalked, for the run of *run*."""
    from fr.acceptance.fold import clear_fold_cache
    from fr.ops.holds import gate_items

    clear_fold_cache()
    state = parse_run_state(_cursor(product, run, branch=branch))
    git(product.root, "checkout", "-q", f"feat/{run}")
    try:
        items = gate_items(product.root, state, gate)
    finally:
        git(product.root, "checkout", "-q", product.home)
    return [i.what for i in items if i.what.startswith("row ") and not i.discharged]


# --- the label asked for is the gate the row's spec declares --------------------------


def test_the_label_asked_for_is_the_gate_the_spec_declares(quiet: Product) -> None:
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet)
    held = _fold(quiet.root, _forge(quiet, sha, "gate:devops"))
    assert _st(held) == "not-implemented"
    assert any(ROW in n and "gate:devops-passed" in n for n in held.notices), held.notices
    assert _st(_fold(quiet.root, _forge(quiet, sha, "gate:devops-passed"))) == "walked"
    other = _fold(quiet.root, _forge(quiet, sha, "gate:devops", "gate:tester-passed"))
    assert _st(other) == "not-implemented", "another gate's label vouches for nothing"


def test_a_gate_line_changed_after_the_merge_moves_no_gate(quiet: Product) -> None:
    """The placement branch has no review: the spec is read as it merged."""
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet)
    _spec(quiet, "a", f"gate: {ROW}=tester")
    quiet.fr_commit("a", "chore(fr): a later edit of the spec")
    assert _st(_fold(quiet.root, _forge(quiet, sha, "gate:tester-passed"))) == "not-implemented"


def test_a_spec_whose_section_cannot_be_read_fails_closed(quiet: Product) -> None:
    sha = _merged_a(quiet, "gate: nonsense", "gate: tester")
    _walk(quiet)
    labels = ("gate:tester-passed", "gate:devops-passed")
    folded = _fold(quiet.root, _forge(quiet, sha, *labels))
    assert _st(folded) == "not-implemented"
    assert any(ROW in n and "`## Verification`" in n for n in folded.notices), folded.notices


# --- a gate's own check counts the walk that waits only for its own label ---------------


@pytest.mark.parametrize("gate", ["devops", "tester"])
def test_a_walk_waiting_only_for_this_gates_label_discharges_its_row(
    quiet: Product, gate: str
) -> None:
    _merged_a(quiet, f"gate: {ROW}={gate}")
    assert _owed(quiet, gate) == [f"row {ROW} ({gate})"]
    _walk(quiet)
    assert _owed(quiet, gate) == []
    assert _st(_fold(quiet.root)) == "not-implemented", "every other view still waits"


def test_a_failed_walk_waiting_for_the_label_discharges_nothing(quiet: Product) -> None:
    _merged_a(quiet, f"gate: {ROW}=devops")
    _ledger_write(quiet, "a", [_set(ROW, 0, "walked", walk={**WALK, "outcome": "fail"})])
    assert _owed(quiet, "devops") == [f"row {ROW} (devops)"]


def test_a_walk_taken_back_discharges_nothing(quiet: Product) -> None:
    _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet)
    _ledger_write(quiet, "a", [_set(ROW, 1, "walk-owed")])
    assert _owed(quiet, "devops") == [f"row {ROW} (devops)"]


def test_a_walk_that_also_moves_the_strategy_discharges_nothing(quiet: Product) -> None:
    _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet, verify="none")
    assert _owed(quiet, "devops") == [f"row {ROW} (devops)"]


def test_a_run_cannot_vouch_for_a_row_another_pr_owns(quiet: Product) -> None:
    """b's run cites a's spec; the row's label is a's PR's, so b's gate never counts it."""
    _merged_a(quiet, f"gate: {ROW}=devops")
    quiet.feature("b")
    _spec(quiet, "b", f"gate: {ROW}=devops")
    _cursor(quiet, "b")
    quiet.fr_commit("b")
    quiet.merge("b")
    _walk(quiet, "b")
    assert _owed(quiet, "devops", run="b") == [f"row {ROW} (devops)"]


def test_an_environments_gate_counts_only_its_own_rows_walks(quiet: Product) -> None:
    sha = _merged_a(quiet, "environments: staging, prod", f"gate: {ROW}=tester@staging",
                    "gate: tester@prod")  # fmt: skip
    _walk(quiet)
    assert _owed(quiet, "tester@staging") == []
    one = _fold(quiet.root, _forge(quiet, sha, "gate:tester@staging-passed", "gate:tester@prod"))
    assert _st(one) == "not-implemented", "every held instance of the gate must pass"
    wrong = _fold(quiet.root, _forge(quiet, sha, "gate:tester@prod-passed"))
    assert _st(wrong) == "not-implemented", "the row's own environment must have passed"


# --- a row the move to quiet filed under `moved/<slug>` ---------------------------------


def _moved(product: Product, *runs: str, spec: str = SPEC) -> dict[str, str]:
    """The split the move makes: *runs*' roots hold a cursor, `moved__a` the spec and its
    rows, under an owner branch that never existed."""
    for name in runs:
        product.feature(name)
        _cursor(product, name, spec=spec)
        product.fr_commit(name)
    first = product.feature_root(runs[0])
    root = first.with_name("moved__a")
    (root / KIND_DIRS["spec"]).mkdir(parents=True)
    (root / "OWNER").write_text("moved/a\n")
    for meta in ("BASE", "HEADS"):
        (root / meta).write_text((first / meta).read_text())
    _spec(product, runs[0], f"gate: {ROW}=devops")
    made = first / KIND_DIRS["spec"] / f"{SPEC}-design.md"
    made.rename(root / KIND_DIRS["spec"] / made.name)
    fragment = root / KIND_DIRS["acceptance-fragment"] / f"{SPEC}.yaml"
    fragment.parent.mkdir(parents=True)
    fragment.write_text(yaml.safe_dump(
        {"schema_version": 1, "feature": SPEC, "repo": REPO, "rows": _rows(), "amendments": []}
    ))  # fmt: skip
    _commit_moved(product)
    shas = {name: product.merge(name) for name in runs}
    for name in runs:
        head = git(product.root, "rev-parse", f"feat/{name}").strip()
        record = f"- merged: {shas[name]}\n  head: {head}\n  moved: true\n"
        (product.feature_root(name) / "merged.yaml").write_text(record)
        product.fr_commit(name, "chore(fr): moved")
    return shas


def _commit_moved(product: Product) -> None:
    tick()
    git(product.wt, "add", "-A")
    git(product.wt, "commit", "-q", "-m", "chore(fr): moved/a")
    git(product.wt, "push", "-q", "origin", "HEAD:fr")


def test_a_moved_rows_label_is_read_from_its_runs_pr(quiet: Product) -> None:
    sha = _moved(quiet, "a")["a"]
    _walk(quiet)
    assert _st(_fold(quiet.root, _forge(quiet, sha, "gate:devops-passed"))) == "walked"
    held = _fold(quiet.root, _forge(quiet, sha, "gate:devops"))
    assert _st(held) == "not-implemented"
    assert any("feat/a" in n and "gate:devops-passed" in n for n in held.notices), held.notices


def test_a_moved_row_discharges_its_runs_own_gate(quiet: Product) -> None:
    _moved(quiet, "a")
    _walk(quiet)
    _spec(quiet, "a", f"gate: {ROW}=devops")  # what the cut-over run's spec move did
    assert _owed(quiet, "devops") == []


@pytest.mark.parametrize(
    ("runs", "spec", "why"),
    [(("a", "b"), SPEC, "feat/a, feat/b"), (("a",), "other", "no run")],
    ids=["two runs", "no run"],
)
def test_a_moved_row_with_no_single_run_never_counts(
    quiet: Product, runs: tuple[str, ...], spec: str, why: str
) -> None:
    sha = _moved(quiet, *runs, spec=spec)["a"]
    _walk(quiet)
    folded = _fold(quiet.root, _forge(quiet, sha, "gate:devops-passed"))
    assert _st(folded) == "not-implemented"
    assert any(ROW in n and why in n for n in folded.notices), folded.notices


def test_a_run_written_after_the_merge_claims_no_moved_row(quiet: Product) -> None:
    sha = _moved(quiet, "a", spec="other")["a"]
    _walk(quiet)
    _cursor(quiet, "a", spec=SPEC)
    quiet.fr_commit("a", "chore(fr): a cursor rewritten after the merge")
    folded = _fold(quiet.root, _forge(quiet, sha, "gate:devops-passed"))
    assert _st(folded) == "not-implemented"
