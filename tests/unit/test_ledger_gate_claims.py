"""What lets a walk recorded after the merge count, for the gate it claims (cut-over
2026-12-12, spec 2026-12-03-metadata-off-product-branch R6).

A ledger walk on a gated row counts only with the passed label of the merged PR. Three
defects made that label unreachable: the gate would not pass until the walk counted, the
label asked for was the strategy's gate and not the one the row's spec declares, and a row
the move to quiet filed under `moved/<slug>` asked a branch that never had a PR.
"""

from __future__ import annotations

import shutil
from pathlib import Path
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
    _fold_as_written,
    _gated,
    _home,
    _ledger_write,
    _set,
    _st,
    quiet,
)

__all__ = ["_home", "quiet"]

SPEC = "a"
WALK = {"strategy": "live", "harness": "operator", "model": "human", "outcome": "pass",
        "at": "2026-12-12T10:00:00Z", "evidence": "it spun"}  # fmt: skip


def _rows() -> list[dict[str, Any]]:
    return [{**_gated(), "origin": [f"spec:{SPEC}#R1"]}]


def _spec(product: Product, name: str, *lines: str, root: Path | None = None) -> None:
    path = (root or product.feature_root(name)) / KIND_DIRS["spec"] / f"{SPEC}-design.md"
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


def _moved(
    product: Product,
    *runs: str,
    spec: str = SPEC,
    junk: dict[str, str] | None = None,
    closed: tuple[str, ...] = (),
    spec_first: bool = False,
    plain: bool = False,
) -> dict[str, str]:
    """What `fr placement move` writes for *runs* and for the spec they emitted: each root in
    ONE commit that already holds its `merged.yaml`, dated at its merge, and the spec with its
    row in `moved__a`, whose branch never existed. *closed* runs had closed out before the
    move; with *spec_first* the spec had merged before any of them; with *plain* neither the
    spec nor the row names a strategy or a gate."""
    commit, product.fr_commit = product.fr_commit, lambda *a, **k: None  # type: ignore[method-assign]
    shas: dict[str, str] = {}
    try:
        early = product.merge("z") if spec_first and not product.feature("z") else ""
        for name in runs:
            product.feature(name)
            _cursor(product, name, spec=spec)
            path = product.feature_root(name) / KIND_DIRS["run"] / f"r{name}.yaml"
            path.write_text(path.read_text() + (junk or {}).get(name, ""))
            shas[name] = product.merge(name)
    finally:
        product.fr_commit = commit  # type: ignore[method-assign]
    origin = "z" if spec_first else runs[-1]
    merged = early or shas[runs[-1]]
    base = (product.feature_root(origin) / "BASE").read_text()
    if spec_first:
        shutil.rmtree(product.feature_root("z"))
    root = product.feature_root(runs[0]).with_name("moved__a")
    root.mkdir()
    (root / "OWNER").write_text("moved/a\n")
    (root / "BASE").write_text(base)
    _spec(product, "a", f"gate: {ROW}=devops", root=root)
    rows = _rows()
    if plain:
        (root / KIND_DIRS["spec"] / f"{SPEC}-design.md").write_text(
            "# A\n\n## Verification\n\n- another-row: none\n\n## Test Plan\n\n1. Spin it.\n"
        )
        del rows[0]["verify"]
    fragment = root / KIND_DIRS["acceptance-fragment"] / f"{SPEC}.yaml"
    fragment.parent.mkdir(parents=True)
    fragment.write_text(yaml.safe_dump(
        {"schema_version": 1, "feature": SPEC, "repo": REPO, "rows": rows, "amendments": []}
    ))  # fmt: skip
    for at, name, sha in [(root, origin, merged)] + [
        (product.feature_root(n), n, shas[n]) for n in runs
    ]:
        head = git(product.root, "rev-parse", f"feat/{name}").strip()
        (at / "HEADS").write_text(f"{head}\n")
        kind = "closeout" if at.name.removeprefix("feat__") in closed else "moved"
        (at / "merged.yaml").write_text(f"- merged: {sha}\n  head: {head}\n  {kind}: true\n")
        _commit_moved(product, at, sha)
    return shas


def _commit_moved(product: Product, root: Path, sha: str) -> None:
    when = git(product.root, "log", "-1", "--format=%ct", sha).strip()
    dated = {"GIT_COMMITTER_DATE": f"{when} +0000", "GIT_AUTHOR_DATE": f"{when} +0000"}
    with pytest.MonkeyPatch.context() as env:
        for key, value in dated.items():
            env.setenv(key, value)
        git(product.wt, "add", "-A", "--", str(root.relative_to(product.wt)))
        git(product.wt, "commit", "-q", "-m", f"chore(fr): move {root.name}")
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
    assert _owed(quiet, "devops") == []


both_readings = pytest.mark.parametrize(
    "fold", [_fold_as_written, _fold], ids=["as written", "as a reader converts it"]
)
"""The old branch itself, and its conversion, which every reader reads since phase 4."""


@both_readings
@pytest.mark.parametrize(
    ("runs", "spec", "why"),
    [(("a", "b"), SPEC, ("feat__a, feat__b", "2026-12-b delivered the spec of 2026-12-a")),
     (("a",), "other", ("no run", "has no branch"))],
    ids=["two runs", "no run"],
)  # fmt: skip
def test_a_moved_row_with_no_single_run_never_counts(
    quiet: Product, runs: tuple[str, ...], spec: str, why: tuple[str, str], fold: Any
) -> None:
    sha = _moved(quiet, *runs, spec=spec)["a"]
    _walk(quiet)
    folded = fold(quiet.root, _forge(quiet, sha, "gate:devops-passed"))
    assert _st(folded) == "not-implemented"
    said = why[fold is _fold]
    assert any(ROW in n and said in n for n in folded.notices), folded.notices


@both_readings
@pytest.mark.parametrize("runs", [("a",), ("a", "b")], ids=["one run", "two runs"])
def test_a_moved_row_is_held_through_the_default_of_the_run_that_built_it(
    quiet: Product, monkeypatch: pytest.MonkeyPatch, runs: tuple[str, ...], fold: Any
) -> None:
    """The conversion keeps the spec in one of the runs' features: the other run's default
    still holds the row."""
    import fr.workflow.resolve as shapes

    real = shapes.resolve_workflow
    sha = _moved(quiet, *runs, plain=True)["a"]
    _walk(quiet)
    assert _st(fold(quiet.root, _forge(quiet, sha))) == "walked"  # its shape gates nothing
    monkeypatch.setattr(
        shapes, "resolve_workflow",
        lambda *a, **k: real(*a, **k).model_copy(update={"verification": "live"}),
    )  # fmt: skip
    assert _st(fold(quiet.root, _forge(quiet, sha))) == "not-implemented"


def test_a_run_written_after_the_merge_claims_no_moved_row(quiet: Product) -> None:
    sha = _moved(quiet, "a", spec="other")["a"]
    _walk(quiet)
    _cursor(quiet, "a", spec=SPEC)
    quiet.fr_commit("a", "chore(fr): a cursor rewritten after the merge")
    folded = _fold(quiet.root, _forge(quiet, sha, "gate:devops-passed"))
    assert _st(folded) == "not-implemented"


# --- what the security review and the independent review broke --------------------------


def _record(product: Product, name: str, text: str) -> None:
    path = product.feature_root(name) / "merged.yaml"
    path.write_text((path.read_text() if path.is_file() else "") + text)
    product.fr_commit(name, "chore(fr): a merged record")


def _sha_head(product: Product, name: str, sha: str) -> str:
    head = git(product.root, "rev-parse", f"feat/{name}").strip()
    return f"- merged: {sha}\n  head: {head}\n"


@pytest.mark.parametrize("record", ["  closeout: true\n", ""], ids=["closed out", "archived"])
def test_closing_a_run_out_keeps_its_moved_rows_walk(quiet: Product, record: str) -> None:
    """The owner was read from the last `merged.yaml` record, which a close-out appends: the
    cut-over's rows would have gone back to debt as its gate finished."""
    sha = _moved(quiet, "a")["a"]
    _walk(quiet)
    _record(quiet, "a", _sha_head(quiet, "a", sha) + record)
    assert _st(_fold(quiet.root, _forge(quiet, sha, "gate:devops-passed"))) == "walked"


def test_a_closed_out_run_still_makes_the_owner_ambiguous(quiet: Product) -> None:
    shas = _moved(quiet, "a", "b", closed=("a",))
    _walk(quiet)
    folded = _fold(quiet.root, _forge(quiet, shas["b"], "gate:devops-passed", name="b"))
    assert _st(folded) == "not-implemented", "b's PR vouched for a row a may own"


def test_a_run_merged_after_the_moved_feature_owns_none_of_its_rows(quiet: Product) -> None:
    """What the move wrote decides, not a record anyone who can push `fr` may write."""
    sha = _moved(quiet, "a", spec="other")["a"]
    quiet.feature("c")
    _cursor(quiet, "c")
    quiet.fr_commit("c")
    later = quiet.merge("c")
    _record(quiet, "c", _sha_head(quiet, "c", later) + "  moved: true\n")
    _walk(quiet)
    forge = _forge(quiet, later, "gate:devops-passed", name="c")
    assert _st(_fold_as_written(quiet.root, forge)) == "not-implemented"
    assert sha != later
    # a conversion joins a spec with the run that emitted it whenever that merged (spec
    # 2026-12-12-fr-branch-layout §D rule 3), and the row is then that feature's (R24)
    assert _st(_fold(quiet.root, forge)) == "walked"
    assert _st(_fold(quiet.root, _forge(quiet, later, "gate:devops", name="c"))) == (
        "not-implemented"
    )


@pytest.mark.parametrize("junk", ["x: 2026-02-31\n", "x: {\n"], ids=["bad date", "bad yaml"])
def test_a_cursor_that_cannot_be_parsed_is_still_a_possible_owner(
    quiet: Product, junk: str
) -> None:
    shas = _moved(quiet, "a", "b", junk={"b": junk})
    _walk(quiet)
    folded = _fold_as_written(quiet.root, _forge(quiet, shas["a"], "gate:devops-passed"))
    assert _st(folded) == "not-implemented", "dropping b would make a look like the one owner"
    assert any("a run cursor cannot be read" in n for n in folded.notices), folded.notices


@pytest.mark.parametrize(
    "undo",
    [
        _set(ROW, 1, "walk-owed", verify="none"),
        {"row": ROW, "op": "retire", "base": 1, "notes": "n", "why": "w"},
    ],
    ids=["with a strategy move", "by retiring"],
)
def test_a_walk_undone_by_a_withheld_amendment_discharges_nothing(
    quiet: Product, undo: dict[str, Any]
) -> None:
    _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet)
    _ledger_write(quiet, "a", [undo])
    assert _owed(quiet, "devops") == [f"row {ROW} (devops)"]


@pytest.mark.parametrize("gate", ["none", "reviewer"])
def test_a_spec_never_frees_a_row_its_strategy_gates(quiet: Product, gate: str) -> None:
    """No looser than before the spec was read: such a row keeps its strategy's gate."""
    sha = _merged_a(quiet, f"gate: {ROW}={gate}")
    _walk(quiet)
    held = _fold(quiet.root, _forge(quiet, sha, "gate:tester"))
    assert _st(held) == "not-implemented"
    assert any("gate:tester-passed" in n for n in held.notices), held.notices


def test_a_row_held_through_the_shapes_default_strategy_is_held_here_too(quiet: Product) -> None:
    """The run takes its shape's default strategy when the section names none; the gate line
    then holds the row, so the fold must not read it as held by nothing."""
    product = quiet
    product.feature("a", rows=[{k: v for k, v in _rows()[0].items() if k != "verify"}])
    path = product.feature_root("a") / KIND_DIRS["spec"] / f"{SPEC}-design.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# A\n\n## Verification\n\ngate: tester\n\n## Test Plan\n\n1. Spin it.\n")
    _cursor(product, "a")
    product.fr_commit("a")
    sha = product.merge("a")
    _walk(product)
    assert _st(_fold(product.root, _forge(product, sha, "gate:tester"))) == "not-implemented"


def test_an_unreadable_gate_remap_fails_closed(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.verification.rows as rows

    sha = _merged_a(quiet)
    _walk(quiet)
    monkeypatch.setattr(rows, "load_remap", lambda root: ({}, "`exit:` is not protected"))
    folded = _fold(quiet.root, _forge(quiet, sha, "gate:tester-passed"))
    assert _st(folded) == "not-implemented"
    assert any("`exit:` is not protected" in n for n in folded.notices), folded.notices


def test_a_walk_in_the_ledger_before_the_stage_started_discharges_nothing(
    quiet: Product,
) -> None:
    """R12: what the placement branch carried at the pin is not the stage's evidence, in a
    ledger root as in a feature root."""
    from fr.acceptance.fold import clear_fold_cache
    from fr.ops.holds import gate_items
    from fr.ops.placement import ArtifactCheckout, _pin_walks

    _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet)
    pin = git(quiet.wt, "rev-parse", "HEAD").strip()
    at_pin = _pin_walks(ArtifactCheckout(quiet.wt, "features/feat__a"), pin)
    state = parse_run_state(_cursor(quiet, "a"))

    def owed() -> list[str]:
        clear_fold_cache()
        git(quiet.root, "checkout", "-q", "feat/a")
        items = gate_items(quiet.root, state, "devops", exclude_walks=at_pin)
        git(quiet.root, "checkout", "-q", quiet.home)
        return [i.what for i in items if i.what.startswith("row ") and not i.discharged]

    assert owed() == [f"row {ROW} (devops)"]
    again = {**WALK, "at": "2026-12-12T11:00:00Z", "evidence": "walked by the stage"}
    _ledger_write(quiet, "a", [_set(ROW, 1, "walked", walk=again)])
    assert owed() == []


def test_a_spec_merged_before_its_run_is_still_owned_by_that_run(quiet: Product) -> None:
    """29 specs of this repo merged before the run that built them: merge order hid it."""
    sha = _moved(quiet, "a", spec_first=True)["a"]
    _walk(quiet)
    assert _st(_fold(quiet.root, _forge(quiet, sha, "gate:devops-passed"))) == "walked"


def test_a_run_hidden_after_the_move_still_makes_the_owner_ambiguous(quiet: Product) -> None:
    shas = _moved(quiet, "a", "b")
    shutil.rmtree(quiet.feature_root("a"))
    quiet.fr_commit("a", "chore(fr): a's root removed")
    _walk(quiet, "b")
    folded = _fold_as_written(quiet.root, _forge(quiet, shas["b"], "gate:devops-passed", name="b"))
    assert _st(folded) == "not-implemented", "b's PR vouched for a row a may own"
    assert any("several runs emitted spec a" in n for n in folded.notices), folded.notices


@pytest.mark.parametrize("status", ["walk-owed", "failing", "unwired"])
def test_a_walk_taken_back_inside_a_stage_discharges_nothing(quiet: Product, status: str) -> None:
    """A stage judges a row by its walks and not its status (R12), and the withdrawn walk is
    still listed on the row."""
    from fr.ops.holds import gate_items

    _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet)
    _ledger_write(quiet, "a", [_set(ROW, 1, status)])
    state = parse_run_state(_cursor(quiet, "a"))
    git(quiet.root, "checkout", "-q", "feat/a")
    items = gate_items(quiet.root, state, "devops", exclude_walks={})
    assert [i.discharged for i in items if i.what.startswith("row ")] == [False]


def _merged_plain(product: Product, section: str, cursor: tuple[str, str] = ("", "")) -> str:
    """Feature a merged with a row that names no strategy, under a spec with *section*."""
    product.feature("a", rows=[{k: v for k, v in _rows()[0].items() if k != "verify"}])
    path = product.feature_root("a") / KIND_DIRS["spec"] / f"{SPEC}-design.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# A\n\n## Verification\n\n{section}\n\n## Test Plan\n\n1. Spin it.\n")
    _cursor(product, "a")
    run = product.feature_root("a") / KIND_DIRS["run"] / "ra.yaml"
    run.write_text(run.read_text().replace(*cursor) if cursor[0] else run.read_text())
    product.fr_commit("a")
    return product.merge("a")


def test_a_rows_own_gate_line_holds_it_whatever_its_strategy(quiet: Product) -> None:
    # the run names no spec, so no shape's default strategy can hold the row instead
    sha = _merged_plain(quiet, f"gate: {ROW}=devops", ("spec: ", "plan: "))
    _walk(quiet)
    held = _fold(quiet.root, _forge(quiet, sha, "gate:devops"))
    assert _st(held) == "not-implemented"
    assert any("gate:devops-passed" in n for n in held.notices), held.notices
    assert _st(_fold(quiet.root, _forge(quiet, sha, "gate:devops-passed"))) == "walked"


@pytest.mark.parametrize(
    "cursor",
    [("workflow: fr-goal@1\n", ""), ("fr-goal@1", "no-such-shape@1"), ("steps:", "x: {\nsteps:")],
    ids=["no shape", "unknown shape", "not a cursor"],
)
def test_a_shape_that_cannot_be_read_never_reads_as_ungated(
    quiet: Product, cursor: tuple[str, str]
) -> None:
    sha = _merged_plain(quiet, "- another-row: none", cursor)
    _walk(quiet)
    assert _st(_fold_as_written(quiet.root, _forge(quiet, sha, "gate:tester"))) == "not-implemented"


def test_an_unreadable_remap_holds_no_row_without_a_strategy(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.verification.rows as rows

    from tests.unit.test_placement_merged import _row

    quiet.feature("a", rows=[_row(ROW)])
    sha = quiet.merge("a")
    _ledger_write(quiet, "a", [_set(ROW, 0, "ci")])
    monkeypatch.setattr(rows, "load_remap", lambda root: ({}, "`exit:` is not protected"))
    assert _st(_fold(quiet.root, _forge(quiet, sha))) == "ci"


def test_a_ledger_fragment_that_does_not_parse_stops_no_pin(quiet: Product) -> None:
    from fr.ops.placement import ArtifactCheckout, _pin_walks

    _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet)
    bad = quiet.space.root / "ledger" / "feat__b" / KIND_DIRS["acceptance-fragment"] / "b.yaml"
    bad.parent.mkdir(parents=True)
    bad.write_text("rows: {\n")
    git(quiet.wt, "add", "-A")
    git(quiet.wt, "commit", "-q", "-m", "chore(fr): a bad ledger fragment")
    at_pin = _pin_walks(ArtifactCheckout(quiet.wt, "features/feat__a"), "HEAD")
    assert len(at_pin[ROW]) == 1


# --- what the third review found: honest mistakes, and gates that went unseen ------------


def _ledger_text(product: Product, name: str, text: str) -> None:
    path = product.space.root / "ledger" / f"feat__{name}" / KIND_DIRS["acceptance-fragment"]
    path.mkdir(parents=True, exist_ok=True)
    (path / f"{name}.yaml").write_text(text)
    git(product.wt, "add", "-A")
    git(product.wt, "commit", "-q", "-m", "chore(fr): a ledger fragment")
    git(product.wt, "push", "-q", "origin", "HEAD:fr")


def test_a_root_born_merged_after_the_move_owns_nothing(quiet: Product) -> None:
    """Only the move's own unbroken run of commits says what it carried: a root pushed later
    that copies their shape neither owns a moved row nor hides who does."""
    sha = _moved(quiet, "a")["a"]
    _walk(quiet)  # an ordinary commit: the move is over
    quiet.feature_root("late").mkdir()
    _cursor(quiet, "late")
    (quiet.feature_root("late") / "merged.yaml").write_text(_sha_head(quiet, "a", sha))
    quiet.fr_commit("late")
    assert _st(_fold_as_written(quiet.root, _forge(quiet, sha, "gate:devops-passed"))) == "walked"
    # a conversion cannot tell the two runs apart: whose pull request it is is unknown
    converted = _fold(quiet.root, _forge(quiet, sha, "gate:devops-passed"))
    assert _st(converted) == "not-implemented"


@pytest.mark.parametrize("what", ["junk cursor", "quoted name"])
def test_one_odd_push_disables_no_moved_row(quiet: Product, what: str) -> None:
    sha = _moved(quiet, "a")["a"]
    _walk(quiet)
    late = quiet.feature_root("late")
    (late / KIND_DIRS["run"]).mkdir(parents=True)
    (late / "merged.yaml").write_text(_sha_head(quiet, "a", sha))
    name = "x.yaml" if what == "junk cursor" else 'x"\t.yaml'
    (late / KIND_DIRS["run"] / name).write_text("x: {\n")
    quiet.fr_commit("late")
    assert _st(_fold_as_written(quiet.root, _forge(quiet, sha, "gate:devops-passed"))) == "walked"


def test_a_default_strategy_the_repo_cannot_install_still_holds_its_row(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.verification.effective as effective
    import fr.workflow.resolve as shapes

    real = shapes.resolve_workflow
    monkeypatch.setattr(
        shapes, "resolve_workflow",
        lambda *a, **k: real(*a, **k).model_copy(update={"verification": "live"}),
    )  # fmt: skip
    monkeypatch.setattr(effective, "install_problem", lambda m, root: "no installer")
    sha = _merged_plain(quiet, "- another-row: none")
    _walk(quiet)
    held = _fold(quiet.root, _forge(quiet, sha, "gate:tester"))
    assert _st(held) == "not-implemented"
    assert any("gate:tester-passed" in n for n in held.notices), held.notices


def test_a_row_whose_spec_is_nowhere_never_reads_as_ungated(quiet: Product) -> None:
    row = {k: v for k, v in _rows()[0].items() if k != "verify"}
    quiet.feature("a", rows=[row])
    shutil.rmtree(quiet.feature_root("a") / KIND_DIRS["spec"])
    quiet.fr_commit("a")
    sha = quiet.merge("a")
    _walk(quiet)
    folded = _fold(quiet.root, _forge(quiet, sha))
    assert _st(folded) == "not-implemented"
    assert any(f"spec {SPEC}" in n for n in folded.notices), folded.notices


@pytest.mark.parametrize("home", ["a", "legacy"])
@pytest.mark.parametrize("first", ["a", "b"])
def test_another_spec_the_row_cites_gates_it_too(quiet: Product, home: str, first: str) -> None:
    """Whichever fragment holds the row and whichever merged first, the row's own PR carries
    the label: another spec's gate may have passed without ever seeing the row."""
    quiet.feature("b")
    path = quiet.feature_root("b") / KIND_DIRS["spec"] / "b-design.md"
    path.parent.mkdir(parents=True)
    path.write_text(f"# B\n\n## Verification\n\nstrategy: none\ngate: {ROW}=devops\n")
    quiet.fr_commit("b")
    cites = ["spec:b#R1"] if home == "legacy" else [f"spec:{SPEC}#R1", "spec:b#R1"]
    row = {k: v for k, v in _rows()[0].items() if k != "verify"} | {"origin": cites}
    quiet.feature("a", rows=[row])
    if home == "legacy":
        frag = quiet.write_fragment("a", [row])
        data = yaml.safe_load(frag.read_text()) | {"feature": "legacy"}
        frag.unlink()
        frag.with_name("legacy.yaml").write_text(yaml.safe_dump(data))
    else:
        spec = quiet.feature_root("a") / KIND_DIRS["spec"] / f"{SPEC}-design.md"
        spec.parent.mkdir(parents=True, exist_ok=True)
        spec.write_text("# A\n\n## Verification\n\nstrategy: none\n")
    quiet.fr_commit("a")
    sha = {name: quiet.merge(name) for name in (first, "b" if first == "a" else "a")}
    amendment = _set(ROW, 0, "walked", walk=WALK)
    _ledger_text(quiet, "a", yaml.safe_dump(
        {"schema_version": 1, "feature": home, "repo": REPO, "amendments": [amendment]}
    )) if home == "a" else _legacy_ledger(quiet, amendment)  # fmt: skip

    def forge(labelled: str | None) -> FakeForge:
        return FakeForge({
            f"feat/{n}": [MergedPr(
                k, git(quiet.root, "rev-parse", f"feat/{n}").strip(), sha[n],
                labels=("gate:devops-passed",) if n == labelled else (),
            )]
            for k, n in ((7, "a"), (8, "b"))
        })  # fmt: skip

    for labelled in (None, "b"):
        held = _fold_as_written(quiet.root, forge(labelled))
        assert _st(held) == "not-implemented", labelled
        assert any("feat/a" in n and "gate:devops-passed" in n for n in held.notices)
    assert _st(_fold_as_written(quiet.root, forge("a"))) == "walked"


def _legacy_ledger(product: Product, amendment: dict[str, Any]) -> None:
    path = product.space.root / "ledger" / "feat__a" / KIND_DIRS["acceptance-fragment"]
    path.mkdir(parents=True)
    (path / "legacy.yaml").write_text(yaml.safe_dump(
        {"schema_version": 1, "feature": "legacy", "repo": REPO, "amendments": [amendment]}
    ))  # fmt: skip
    git(product.wt, "add", "-A")
    git(product.wt, "commit", "-q", "-m", "chore(fr): ledger")
    git(product.wt, "push", "-q", "origin", "HEAD:fr")


def test_a_walk_recorded_after_one_was_taken_back_counts(quiet: Product) -> None:
    _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet)
    _ledger_write(quiet, "a", [_set(ROW, 1, "walk-owed", verify="none")])
    assert _owed(quiet, "devops") == [f"row {ROW} (devops)"]
    again = {**WALK, "at": "2026-12-12T12:00:00Z", "evidence": "walked again"}
    _ledger_write(quiet, "a", [_set(ROW, 1, "walked", walk=again)])
    assert _owed(quiet, "devops") == []


def test_walks_in_two_ledgers_lock_neither_gate(quiet: Product) -> None:
    """b amended a's row before it merged, so each of the two PRs may vouch for a walk in its
    own ledger: a walk in both must not leave the row waiting for neither."""
    _merged_a(quiet, f"gate: {ROW}=devops")
    quiet.feature("b", amendments=[_set(ROW, 0, "walk-owed")])
    quiet.merge("b")
    _walk(quiet, "a", base=1)
    _walk(quiet, "b", base=1)
    assert _owed(quiet, "devops") == []


@pytest.mark.parametrize(
    "junk",
    [
        "x: 2026-02-31\n",
        "x: !!int foo\n",
        "x: !!timestamp foo\n",
        "x: !!bool foo\n",
        'x: !!int ""\n',
    ],
)
def test_a_ledger_value_yaml_cannot_build_breaks_no_reader(quiet: Product, junk: str) -> None:
    from fr.ops.placement import ArtifactCheckout, _pin_walks

    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _ledger_text(quiet, "a", junk)
    folded = _fold(quiet.root, _forge(quiet, sha))
    assert _st(folded) == "not-implemented"
    assert any("not valid YAML" in n for n in folded.notices), folded.notices
    assert not any(_pin_walks(ArtifactCheckout(quiet.wt, "features/feat__a"), "HEAD").values())


def test_a_merged_features_own_fragment_passes_no_gate(quiet: Product) -> None:
    """Its root is frozen at the merge: every other view ignores what is written there since,
    so the gate may not pass on it."""
    _merged_a(quiet, f"gate: {ROW}=devops")
    quiet.write_fragment("a", _rows(), [_set(ROW, 0, "walked", walk=WALK)])
    quiet.fr_commit("a", "chore(fr): a walk in the frozen root")
    assert _owed(quiet, "devops") == [f"row {ROW} (devops)"]


def test_a_reused_branchs_label_is_read_from_the_pr_that_merged_the_feature(
    quiet: Product,
) -> None:
    sha = _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet)
    head = git(quiet.root, "rev-parse", "feat/a").strip()
    other = MergedPr(6, head, "0" * 40, labels=("gate:devops-passed",))
    mine = MergedPr(7, head, sha, labels=("gate:devops",))
    for prs in ([other, mine], [mine, other]):
        assert _st(_fold(quiet.root, FakeForge({"feat/a": prs}))) == "not-implemented"


def test_a_walk_that_waits_for_the_label_says_so(quiet: Product) -> None:
    from fr.ops.holds import gate_items

    _merged_a(quiet, f"gate: {ROW}=devops")
    _walk(quiet)
    state = parse_run_state(_cursor(quiet, "a"))
    git(quiet.root, "checkout", "-q", "feat/a")
    (item,) = [i for i in gate_items(quiet.root, state, "devops") if i.what.startswith("row ")]
    assert item.discharged
    assert "once gate:devops-passed is on the PR" in item.why


def test_a_run_whose_spec_is_gone_never_reads_as_owing_no_step(quiet: Product) -> None:
    from fr.acceptance.model import AcceptanceError
    from fr.ops.holds import gated_steps

    _merged_a(quiet, "gate: devops")
    state = parse_run_state(_cursor(quiet, "a", spec="gone"))
    git(quiet.root, "checkout", "-q", "feat/a")
    with pytest.raises(AcceptanceError, match="gone-design.md"):
        gated_steps(quiet.root, state, "devops")


@pytest.mark.parametrize("before", ["taken back", "failed"])
def test_a_walk_in_the_frozen_root_revives_nothing(quiet: Product, before: str) -> None:
    _merged_a(quiet, f"gate: {ROW}=devops")
    if before == "taken back":
        _walk(quiet)
        _ledger_write(quiet, "a", [_set(ROW, 1, "walk-owed", verify="none")])
    else:
        _ledger_write(quiet, "a", [_set(ROW, 0, "walked", walk={**WALK, "outcome": "fail"})])
    later = {**WALK, "at": "2026-12-12T13:00:00Z"}
    quiet.write_fragment("a", _rows(), [_set(ROW, 1, "walked", walk=later)])
    quiet.fr_commit("a", "chore(fr): a walk in the frozen root")
    assert _owed(quiet, "devops") == [f"row {ROW} (devops)"]


def test_a_missing_spec_is_an_unknown_gate_even_when_another_spec_gates(quiet: Product) -> None:
    row = {**_rows()[0], "origin": [f"spec:{SPEC}#R1", "spec:gone#R1"]}
    quiet.feature("a", rows=[row])
    _spec(quiet, "a", f"gate: {ROW}=devops")
    quiet.fr_commit("a")
    sha = quiet.merge("a")
    _walk(quiet)
    folded = _fold(quiet.root, _forge(quiet, sha, "gate:devops-passed"))
    assert _st(folded) == "not-implemented"
    assert any("spec gone" in n for n in folded.notices), folded.notices


# --- a run's spec may sit in another feature's root ------------------------------------


def _steps(product: Product, gate: str, *, at: str | None = None) -> list[tuple[int, str | None]]:
    from fr.ops.holds import gated_steps

    state = parse_run_state(_cursor(product, "a"))
    git(product.root, "checkout", "-q", at or "feat/a")
    return [(step.n, kind) for step, kind in gated_steps(product.root, state, gate)]


def _outcome(product: Product, root: Path) -> None:
    path = root / KIND_DIRS["journal"] / "specs" / f"{SPEC}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 "
        "created=2026-12-12T10:00:00Z -->\n### ran\n\nit spun\n"
    )


@pytest.mark.parametrize("at", ["feat/a", "main"])
def test_a_moved_runs_steps_are_read_where_the_move_left_its_spec(quiet: Product, at: str) -> None:
    from fr.verification.exit import run_exit

    _moved(quiet, "a")
    assert _steps(quiet, "tester", at=at) == [(1, None)]
    assert run_exit(quiet.root, parse_run_state(_cursor(quiet, "a"))).row_gates == {ROW: "devops"}
    _outcome(quiet, quiet.feature_root("a").with_name("moved__a"))
    assert _steps(quiet, "tester", at=at) == [(1, "discovery")]


def test_an_outcome_in_the_runs_own_ledger_counts_from_any_checkout(quiet: Product) -> None:
    _merged_a(quiet, f"gate: {ROW}=devops")
    _outcome(quiet, quiet.feature_root("a").parent.parent / "ledger" / "feat__a")
    assert _steps(quiet, "tester", at="main") == [(1, "discovery")]


def test_a_spec_two_features_hold_differently_is_unknown(quiet: Product) -> None:
    from fr.acceptance.model import AcceptanceError

    _moved(quiet, "a")
    twin = quiet.feature_root("a").with_name("feat__copy")
    _spec(quiet, "copy", f"gate: {ROW}=devops", root=twin)
    assert _steps(quiet, "tester") == [(1, None)], "the same text is the same spec"
    _spec(quiet, "copy", "gate: none", root=twin)
    with pytest.raises(AcceptanceError, match="feat__copy"):
        _steps(quiet, "tester")


def test_the_devops_stage_reports_a_missing_spec_as_a_refusal(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    import fr.ops.gate as stage
    from fr.ops.holds import gated_steps

    _merged_a(quiet, "gate: devops")
    run = parse_run_state(_cursor(quiet, "a", spec="gone"))
    git(quiet.root, "checkout", "-q", "feat/a")
    said: list[str] = []
    gate: Any = SimpleNamespace(
        target=SimpleNamespace(run=run, slug="a"), tree=lambda: SimpleNamespace(path=quiet.root),
        labels=lambda **_: (), say=said.append, instance=None, walk=(),
    )  # fmt: skip
    monkeypatch.setattr(stage, "_once", lambda: [])
    result = stage.run(gate)
    assert (result.ok, result.code) == (False, 2)
    assert "gone-design.md" in " ".join(said)

    monkeypatch.setattr(stage.ops_placement, "artifact_checkout", lambda _g: None)
    act: Any = SimpleNamespace(number=5, act=lambda _g: gated_steps(quiet.root, run, "devops"))
    with pytest.raises(stage.StageFailed, match="gone-design.md"):
        stage._act(gate, act)


def test_another_features_copy_never_stands_in_for_the_runs_spec(quiet: Product) -> None:
    """Read from feature c's checkout, whose root holds an edited file of the same name and a
    journal saying the step ran, run a's step is still its own and still open."""
    _merged_a(quiet, f"gate: {ROW}=devops")
    quiet.feature("c")
    other = quiet.feature_root("c") / KIND_DIRS["spec"] / f"{SPEC}-design.md"
    other.parent.mkdir(parents=True, exist_ok=True)
    other.write_text("# C\n\n## Test Plan\n\n1. [tester] One.\n2. [tester] Two.\n")
    _outcome(quiet, quiet.feature_root("c"))
    quiet.fr_commit("c")
    assert _steps(quiet, "tester", at="feat/c") == [(1, None)]


# --- a run's plan, and the evidence that closes its ops, are found the same way ----------


PLAN = f"{KIND_DIRS['plan']}/p"


def _with_op(product: Product, home: Path) -> Any:
    """Run a, whose plan (in *home*) has one post-merge op nobody has checked."""
    cursor = _cursor(product, "a").replace(
        "  deliver:", f"  plan: {{state: done, emitted: {{plan: {PLAN}}}}}\n  deliver:"
    )
    (product.feature_root("a") / KIND_DIRS["run"] / "ra.yaml").write_text(cursor)
    plan = home / PLAN
    plan.mkdir(parents=True)
    (plan / "_meta.yaml").write_text("plan: p\n")
    (plan / "ops.yaml").write_text(
        "schema_version: 1\nops:\n  - id: rotate-key\n    summary: s\n    phase: post-merge\n"
    )
    product.fr_commit("a")
    return parse_run_state(cursor)


def _op_done(home: Path) -> None:
    path = home / KIND_DIRS["journal"] / "plans" / "p.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "<!-- fr:journal kind=op scope=plan id=op-rotate-key-1 "
        "created=2026-12-12T10:00:00Z -->\n### op rotate-key: attested\n\n"
        "op: rotate-key\nresult: attested\nphase: post-merge\nattested_by: operator\n"
    )


@pytest.mark.parametrize("at", ["feat/a", "main"])
@pytest.mark.parametrize("moved", [False, True], ids=["beside the run", "moved"])
def test_an_open_op_holds_the_gate_wherever_the_plan_is(
    quiet: Product, at: str, moved: bool
) -> None:
    from fr.ops.holds import gate_items
    from fr.verification.exit import run_exit

    _merged_a(quiet, "gate: devops")
    own = quiet.feature_root("a")
    home = own.with_name("moved__a") if moved else own
    run = _with_op(quiet, home)
    git(quiet.root, "checkout", "-q", at)

    def op() -> list[bool]:
        items = gate_items(quiet.root, run, "devops")
        return [i.discharged for i in items if i.what.startswith("op rotate-key")]

    assert "devops" in run_exit(quiet.root, run).gates
    assert op() == [False]
    _op_done(home)
    assert op() == [True]


def test_a_plan_no_feature_holds_is_never_a_plan_with_no_op(quiet: Product) -> None:
    from fr.acceptance.model import AcceptanceError
    from fr.ops.holds import gate_items

    _merged_a(quiet, "gate: devops")
    run = _with_op(quiet, quiet.feature_root("a"))
    shutil.rmtree(quiet.feature_root("a") / PLAN)
    git(quiet.root, "checkout", "-q", "feat/a")
    with pytest.raises(AcceptanceError, match="/p"):
        gate_items(quiet.root, run, "devops")


def test_an_op_is_never_closed_from_the_ledger(quiet: Product) -> None:
    """fr records an op in the plan's journal alone, the file a stage's pin covers."""
    from fr.ops.holds import gate_items

    _merged_a(quiet, "gate: devops")
    own = quiet.feature_root("a")
    run = _with_op(quiet, own)
    _op_done(own.parent.parent / "ledger" / own.name)
    git(quiet.root, "checkout", "-q", "feat/a")
    for pin in (None, lambda _op: set()):
        items = gate_items(quiet.root, run, "devops", exclude_op_entries=pin)
        assert [i.discharged for i in items if i.what.startswith("op ")] == [False]


@pytest.mark.parametrize("gates_it", [False, True], ids=["reworded only", "its spec gates it"])
def test_an_amender_vouches_only_when_its_own_spec_gates_the_row(
    quiet: Product, gates_it: bool
) -> None:
    """Feature d amended a's row in its own fragment. Its label speaks for the row only when
    the row cites d's spec and that spec gates it: else d's gate never checked the row."""
    row = {k: v for k, v in _rows()[0].items() if k != "verify"}
    cites = [f"spec:{SPEC}#R1", "spec:d#R1"] if gates_it else [f"spec:{SPEC}#R1"]
    quiet.feature("a", rows=[{**row, "origin": cites}])
    _spec(quiet, "a", f"gate: {ROW}=devops")
    quiet.fr_commit("a")
    shas = {"a": quiet.merge("a")}
    quiet.feature("d", rows=[], amendments=[_set(ROW, 0, "unwired")])
    spec = quiet.feature_root("d") / KIND_DIRS["spec"] / "d-design.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(f"# D\n\n## Verification\n\nstrategy: none\ngate: {ROW}=devops\n")
    quiet.fr_commit("d")
    shas["d"] = quiet.merge("d")
    _ledger_write(quiet, "d", [_set(ROW, 1, "walked", walk=WALK)])

    def status(labelled: str) -> str:
        return _st(_fold(quiet.root, FakeForge({
            f"feat/{n}": [MergedPr(
                k, git(quiet.root, "rev-parse", f"feat/{n}").strip(), sha,
                labels=("gate:devops-passed",) if n == labelled else (),
            )]
            for k, (n, sha) in enumerate(shas.items(), 7)
        })))  # fmt: skip

    assert status("d") == ("walked" if gates_it else "unwired")
    assert status("a") == ("unwired" if gates_it else "walked")


def _entry(scope: str, kind: str, ident: str, created: str, extra: str = "") -> str:
    return (
        f"<!-- fr:journal kind={kind} scope={scope} id={ident} created={created}{extra} -->\n"
        f"### {ident}\n\nx\n\n"
    )


@pytest.mark.parametrize("at", ["feat/a", "main"])
@pytest.mark.parametrize("moved", [False, True], ids=["beside the run", "moved"])
def test_an_open_owed_entry_is_listed_wherever_the_journal_is(
    quiet: Product, monkeypatch: pytest.MonkeyPatch, at: str, moved: bool
) -> None:
    from fr.run import dod

    monkeypatch.setattr(dod, "_manual_phases", lambda *_: [])
    _merged_a(quiet, "gate: devops")
    own = quiet.feature_root("a")
    home = own.with_name("moved__a") if moved else own
    run = _with_op(quiet, home)
    journal = home / KIND_DIRS["journal"] / "plans" / "p.md"
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.write_text(
        _entry("plan", "owed", "do-the-thing", "2026-12-01T10:00:00Z")
        + _entry("plan", "owed", "was-done", "2026-12-01T10:00:00Z")
        + _entry("plan", "finding", "was-done-resolved-1", "2026-12-02T10:00:00Z",
                 " state=fixed resolves=was-done")
    )  # fmt: skip
    git(quiet.root, "checkout", "-q", at)

    def owed(**kw: Any) -> list[str]:
        done = dod.definition_of_done(quiet.root, run, **kw)
        return [i.what for g in done.groups if g.name == dod.OWED_GROUP for i in g.items]

    first = "owed do-the-thing (plan journal)"
    assert owed() == [first]
    # inside a stage another feature's root closes nothing
    again = ["owed was-done (plan journal)"] if moved else []
    assert owed(exclude_outcomes=set()) == [first, *again]


def test_the_runs_own_outcome_beats_the_older_one_the_move_filed(
    quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.acceptance import fold
    from fr.artifacts.layout import layout_as_written

    # one spec with two journals has no place in the clean layout (`test_placement_join.py`
    # names the file), so this rule is for the old one alone and goes with it in phase 5
    monkeypatch.setattr(fold, "_quiet_root", layout_as_written)
    _merged_a(quiet, f"gate: {ROW}=devops")
    own = quiet.feature_root("a")
    home = own.with_name("moved__a")
    spec = own / KIND_DIRS["spec"] / f"{SPEC}-design.md"
    moved = home / KIND_DIRS["spec"] / spec.name
    moved.parent.mkdir(parents=True)
    spec.rename(moved)
    for root, kind, day in ((home, "discovery", "01"), (own, "owed", "12")):
        path = root / KIND_DIRS["journal"] / "specs" / f"{SPEC}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_entry("spec", kind, "test-plan-step-1", f"2026-12-{day}T00:00:00Z"))
    quiet.fr_commit("a")
    assert _steps(quiet, "tester", at="feat/a") == [(1, "owed")]


def test_two_differing_copies_are_named_by_feature_never_by_local_path(quiet: Product) -> None:
    """The message can reach a public PR body."""
    from fr.record.pr_body import _manual_operations

    _merged_a(quiet, "gate: devops")
    own = quiet.feature_root("a")
    run = _with_op(quiet, own.with_name("moved__a"))
    shutil.copytree(own.with_name("moved__a") / PLAN, own.with_name("moved__b") / PLAN)
    (own.with_name("moved__b") / PLAN / "_meta.yaml").write_text("plan: p\nother: 1\n")
    body = _manual_operations(quiet.root, run)
    assert "moved__a" in body and "moved__b" in body
    assert str(quiet.space.root) not in body and str(quiet.space.root.resolve()) not in body


def test_the_owed_list_refuses_a_recorded_spec_that_is_nowhere(quiet: Product) -> None:
    from fr.run.dod import DodError, _owed

    _merged_a(quiet, "gate: devops")
    own = quiet.feature_root("a")
    (own / KIND_DIRS["spec"] / f"{SPEC}-design.md").unlink()
    run = parse_run_state(_cursor(quiet, "a"))
    with pytest.raises(DodError, match=SPEC):
        _owed(quiet.root, run, None, set(), set(), {}, False)


def test_an_unreadable_second_spec_never_breaks_the_fold_for_an_amender(quiet: Product) -> None:
    """The row's own spec settles the gate, so d's spec is read only to see whether d may
    vouch: unreadable, it may not, and the row's own PR is asked."""
    row = {k: v for k, v in _rows()[0].items() if k != "verify"}
    quiet.feature("a", rows=[{**row, "origin": [f"spec:{SPEC}#R1", "spec:d#R1"]}])
    _spec(quiet, "a", f"gate: {ROW}=devops")
    quiet.fr_commit("a")
    sha = quiet.merge("a")
    quiet.feature("d", rows=[], amendments=[_set(ROW, 0, "unwired")])
    spec = quiet.feature_root("d") / KIND_DIRS["spec"] / "d-design.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text("# D\n\n## Verification\n\nstrategy: none\nstrategy: [\nnonsense\n")
    quiet.fr_commit("d")
    quiet.merge("d")
    _ledger_write(quiet, "d", [_set(ROW, 1, "walked", walk=WALK)])
    assert _st(_fold(quiet.root, _forge(quiet, sha, "gate:devops-passed"))) == "walked"
