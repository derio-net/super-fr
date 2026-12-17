"""`fr ops gate` stage 1's ops-gap check under quiet and stealth folds every feature's rows
at the artifact pin.

Under quiet and stealth each feature's acceptance rows live in its own root on the artifact
branch. The check materialises only the run's own feature root at the pin, so it must fold
that tree's fragments over every merged feature's: folded alone, a pending amendment of a
row another feature defines names an unknown row, and the fail-closed branch refused the
whole stage (fr 9.2.9, run 2026-12-12-feat-fr-branch-layout). The whole fold is read at
the pin, which never moves (independent review of #2036, ind-1..ind-6).
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import pytest
from fr.acceptance import fold as fold_mod
from fr.ops import gate as gate_mod
from fr.ops import placement as ops_placement
from fr.ops.gate import StageFailed
from fr.settings import SettingsError

from tests.unit.clean_product import to_clean
from tests.unit.placement_product import ROW, Product, _amend, _ledger_write, _row
from tests.unit.placement_product import _home as _home  # noqa: F401 — HOME, clock
from tests.unit.placement_product import quiet as old_quiet  # noqa: F401 — the fixture
from tests.unit.placement_product import stealthy as old_stealthy  # noqa: F401 — the fixture
from tests.unit.settings_repo import git
from tests.unit.test_ops_gate import HEAD, SPEC, SPEC_SLUG, _gate
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture

FAR = "r-far"
DEVELOPER = "strategy: none\ngate: developer\n"
CLEAN, OLD_PIN = "clean", "old-pin"
"""How the artifact branch stands at the pin (spec 2026-12-12-fr-branch-layout): converted to
the clean layout, the run's feature at `features/<yyyy-mm>/b`; or still in the old layout
at the pin, converted only afterwards, so the check reads the pin through the in-memory
conversion while the checkout is clean."""


@pytest.fixture(
    params=[(p, f) for p in ("quiet", "stealthy") for f in (CLEAN, OLD_PIN)],
    ids=lambda v: "-".join(v),
)
def product(request: pytest.FixtureRequest) -> Product:
    """A product built in the old layout, converted by `_b` as the param says."""
    placement, form = request.param
    made: Product = request.getfixturevalue(f"old_{placement}")
    made.form = form  # type: ignore[attr-defined]
    return made


@pytest.fixture
def quiet(old_quiet: Product) -> Product:  # noqa: F811 — the clean form under quiet
    old_quiet.form = CLEAN  # type: ignore[attr-defined]
    return old_quiet


def _citing(row_id: str = FAR) -> dict[str, Any]:
    """A row that cites the run's spec."""
    return {**_row(row_id), "origin": [f"spec:{SPEC_SLUG}#R1"]}


def _b(product: Product, amendments: list[dict[str, Any]], section: str = DEVELOPER) -> str:
    """Feature b, the run's: its spec (a devops step that runs a command, no plan, so no
    op) and *amendments*, pushed. The pin."""
    product.feature("b", amendments=amendments)
    spec = product.feature_root("b") / SPEC
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(
        f"# S\n\n## Requirements\n\nR1. x\n\n## Verification\n\n{section}\n## Test Plan\n\n"
        "- [devops] run `pulumi up` on the stack\n"
    )
    product.fr_commit("b", "chore(fr): b's spec")
    if getattr(product, "form", CLEAN) == OLD_PIN:
        pin = git(product.wt, "rev-parse", "HEAD").strip()
        to_clean(product)
        return pin
    to_clean(product)
    return git(product.wt, "rev-parse", "HEAD").strip()


def _a_merged(product: Product, rows: list[dict[str, Any]]) -> None:
    product.feature("a", rows=rows)
    product.merge("a")


def _quiet_gate(ops_root: Path, product: Product, pin: str) -> tuple[gate_mod.Gate, list[str]]:
    gate, *_, said = _gate(ops_root)
    gate.target = dataclasses.replace(
        gate.target,
        placement=product.space.placement,
        owner_branch="feat/b",
        feature_root=product.feature_root("b"),
        primary=product.ops,
    )
    gate.state.set_artifact_pin(pin)
    return gate, said


def _pinned(gate: gate_mod.Gate, pin: str) -> fold_mod.Effective:
    """`_pinned_matrix`'s fold over the run's feature root at *pin*."""
    co = ops_placement.artifact_checkout(gate)
    assert co is not None
    spec_rel = SPEC
    scratch = co.materialise(pin, gate_mod._head_paths(gate.target, spec_rel))
    try:
        return gate_mod._pinned_matrix(gate.target, co, scratch, pin)
    finally:
        import shutil

        shutil.rmtree(scratch, ignore_errors=True)


def test_the_ops_gap_check_knows_a_row_another_merged_feature_defines(
    ops_root: Path, product: Product
) -> None:
    _a_merged(product, [_row(ROW)])
    gate, _ = _quiet_gate(ops_root, product, _b(product, [_amend(ROW, 0, "walk-owed")]))

    gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)  # no gap, and no refusal


def test_the_runs_feature_is_its_month_and_name_in_the_clean_layout(
    ops_root: Path, product: Product
) -> None:
    """The run's feature root is `features/<yyyy-mm>/b`, feature `<yyyy-mm>-b`, never the
    directory's last name alone: its pending amendment is the run's own, applied once, at a
    clean pin and at an old one read through the conversion."""
    _a_merged(product, [_row(ROW)])
    pin = _b(product, [_amend(ROW, 0, "walk-owed")])
    gate, _ = _quiet_gate(ops_root, product, pin)
    co = ops_placement.artifact_checkout(gate)
    assert co is not None
    month, name = Path(co.feature_rel).parts[-2:]
    assert name == "b" and len(month) == 7 and month[4] == "-", co.feature_rel

    folded = _pinned(gate, pin)
    assert folded.revisions[ROW] == 1
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == "walk-owed"


def test_an_amendment_of_a_row_no_feature_defines_still_refuses(
    ops_root: Path, product: Product
) -> None:
    _a_merged(product, [_row(ROW)])
    gate, _ = _quiet_gate(ops_root, product, _b(product, [_amend("no-such-row", 0, "walk-owed")]))

    with pytest.raises(StageFailed) as caught:
        gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)
    assert caught.value.code == 2
    assert "could not read the artifact branch" in str(caught.value)
    assert "unknown row no-such-row" in str(caught.value)


def test_another_features_devops_row_citing_the_spec_is_a_gap(
    ops_root: Path, product: Product
) -> None:
    """ind-4: the other feature's row is really read: it makes the run devops-gated, and
    the spec's command step with no op is a gap (an empty fold would see none)."""
    _a_merged(product, [_citing()])
    pin = _b(product, [], DEVELOPER + f"gate: {FAR}=devops\n")
    gate, _ = _quiet_gate(ops_root, product, pin)

    with pytest.raises(StageFailed) as caught:
        gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)
    assert caught.value.code == 2
    assert "has an ops gap" in str(caught.value) and "pulumi up" in str(caught.value)


def test_a_merged_own_feature_is_folded_once(ops_root: Path, product: Product) -> None:
    """ind-4: the run's own feature merged before the pin: its frozen fragments and the
    pin's copy are the same file, and its amendment is applied once."""
    _a_merged(product, [_row(ROW)])
    _b(product, [_amend(ROW, 0, "walk-owed")])
    product.merge("b")
    git(product.wt, "commit", "-q", "--allow-empty", "-m", "chore(fr): later")
    git(product.wt, "push", "-q", product.fr_push[0], f"HEAD:{product.fr_push[1]}")
    pin = git(product.wt, "rev-parse", "HEAD").strip()
    gate, _ = _quiet_gate(ops_root, product, pin)

    folded = _pinned(gate, pin)
    assert folded.revisions[ROW] == 1
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == "walk-owed"
    gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)


def test_the_fold_is_read_at_the_pin(ops_root: Path, product: Product) -> None:
    """ind-1: what the artifact branch gains after the pin (a feature merged later, a
    ledger amendment) changes nothing the check reads."""
    _a_merged(product, [_row(ROW)])
    pin = _b(product, [])
    product.feature("c", rows=[_citing("r-late")])
    product.merge("c")
    _ledger_write(product, "a", [_amend(ROW, 0, "failing")])
    gate, _ = _quiet_gate(ops_root, product, pin)

    folded = _pinned(gate, pin)
    rows = {r.id: r.status for r in folded.matrix.rows}
    assert "r-late" not in rows
    assert rows[ROW] == "not-implemented"


def test_the_folds_notices_are_said(
    ops_root: Path, quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ind-2: a feature the fold skipped is reported, never dropped."""
    _a_merged(quiet, [_row(ROW)])
    gate, said = _quiet_gate(ops_root, quiet, _b(quiet, []))
    real = fold_mod.fold_feature_tree

    def noisy(*a: Any, **kw: Any) -> fold_mod.Effective:
        return dataclasses.replace(real(*a, **kw), notices=("feat__z: skipped, see why",))

    monkeypatch.setattr(fold_mod, "fold_feature_tree", noisy)
    gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)
    assert any("feat__z: skipped, see why" in line for line in said), said


def test_a_settings_error_from_the_fold_refuses(
    ops_root: Path, quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ind-3: a SettingsError (a bad feature id, a view refusal) is the clean refusal."""
    _a_merged(quiet, [_row(ROW)])
    gate, _ = _quiet_gate(ops_root, quiet, _b(quiet, []))

    def broken(*a: Any, **kw: Any) -> fold_mod.Effective:
        raise SettingsError("'..' is not a feature id")

    monkeypatch.setattr(fold_mod, "fold_feature_tree", broken)
    with pytest.raises(StageFailed) as caught:
        gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)
    assert caught.value.code == 2
    assert "is not a feature id" in str(caught.value)


def test_exit_for_spec_refuses_a_matrix_without_a_repo(tmp_path: Path) -> None:
    """ind-6: *matrix* is honoured with *repo* only; alone it is refused, never ignored."""
    from fr.acceptance.model import Matrix
    from fr.verification.exit import exit_for_spec

    with pytest.raises(ValueError, match="repo"):
        exit_for_spec(tmp_path, SPEC, matrix=Matrix())


# --------------------------------------------- R29h (#2043): the check fails closed at the pin


def _drop_feature(monkeypatch: pytest.MonkeyPatch, name: str) -> list[str]:
    """Every merged feature whose id ends in `-<name>` has no frozen commit at the pin, as when
    no pushed fr commit of its root precedes its merge; the ids dropped are returned."""
    from fr.artifacts.clean_layout import CleanLayout

    real = CleanLayout.frozen_commits
    dropped: list[str] = []

    def none_for_it(self: Any, features: Any, kind: str) -> dict[str, Any]:
        out = dict(real(self, features, kind))
        for fid in out:
            if fid.endswith(f"-{name}"):
                dropped.append(fid)
                out[fid] = (None, f"{fid}: no pushed fr commit at or before its merge")
        return out

    monkeypatch.setattr(CleanLayout, "frozen_commits", none_for_it)
    return dropped


def test_a_dropped_feature_that_holds_the_only_ops_post_row_refuses(
    ops_root: Path, product: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R29h (a): feature a, which defines the one ops-post row citing the run's spec, cannot be
    read at the pin. Folded without it, the run has no ops-post gate and no gap; the check
    refuses instead, and names a."""
    _a_merged(product, [_citing()])
    pin = _b(product, [], DEVELOPER + f"gate: {FAR}=ops-post\n")
    gate, _ = _quiet_gate(ops_root, product, pin)
    dropped = _drop_feature(monkeypatch, "a")

    with pytest.raises(StageFailed) as caught:
        gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)
    assert dropped, "the fold never asked for feature a's frozen commit"
    assert caught.value.code == 2
    assert dropped[0] in str(caught.value)
    assert "nothing was brought up" in str(caught.value).lower()


def test_any_dropped_feature_refuses_whatever_its_rows(
    ops_root: Path, product: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R29h (a), d-2043-any-dropped-feature: a dropped feature whose rows cite no spec of the
    run refuses too, since its rows cannot be known."""
    _a_merged(product, [_row(ROW)])
    gate, _ = _quiet_gate(ops_root, product, _b(product, []))
    dropped = _drop_feature(monkeypatch, "a")

    with pytest.raises(StageFailed) as caught:
        gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)
    assert caught.value.code == 2 and dropped[0] in str(caught.value)


def test_an_unreadable_after_merge_fragment_refuses(
    ops_root: Path, product: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R29h (a): a merged feature's `after-merge/` fragment the fold cannot read is dropped
    with a notice; the check refuses and names it."""
    from fr.acceptance import ledger_fold

    _a_merged(product, [_row(ROW)])
    gate, _ = _quiet_gate(ops_root, product, _b(product, []))
    real = ledger_fold.parse_fragment

    def broken(text: str, *, source: str) -> Any:
        if "after-merge" in source:
            raise ledger_fold.AcceptanceError("not yaml")
        return real(text, source=source)

    _ledger_write(product, "a", [_amend(ROW, 0, "walk-owed")])
    gate.state.drop_artifact_pin()
    gate.state.set_artifact_pin(git(product.wt, "rev-parse", "HEAD").strip())
    monkeypatch.setattr(ledger_fold, "parse_fragment", broken)

    with pytest.raises(StageFailed) as caught:
        gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)
    assert caught.value.code == 2 and "not yaml" in str(caught.value)
    assert "after-merge" in str(caught.value)


def test_an_ambiguous_spec_name_at_the_pin_refuses(
    ops_root: Path, quiet: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R29h (b): `names_of` meets two features holding the run's spec: the code-2 refusal,
    never a traceback."""
    from fr.artifacts import paths
    from fr.placement import unconverted

    _a_merged(quiet, [_row(ROW)])
    gate, _ = _quiet_gate(ops_root, quiet, _b(quiet, []))

    class Ambiguous:
        def known_as(self, kind: str, name: str) -> set[str]:
            raise paths.AmbiguousArtifactError(f"two features hold {kind} {name}")

    monkeypatch.setattr(unconverted, "reader_layout", lambda *a, **kw: Ambiguous())
    with pytest.raises(StageFailed) as caught:
        gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)
    assert caught.value.code == 2
    assert "two features hold" in str(caught.value)


def test_no_feature_of_the_run_at_the_pin_refuses(
    ops_root: Path, product: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R29h (c): when the run's feature directory names no feature, the check refuses; it
    never falls back to the newest feature of the run's branch."""
    from fr.artifacts import clean_layout

    _a_merged(product, [_row(ROW)])
    gate, _ = _quiet_gate(ops_root, product, _b(product, []))
    monkeypatch.setattr(clean_layout, "feature_at", lambda _d: None)

    with pytest.raises(StageFailed) as caught:
        gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)
    assert caught.value.code == 2
    assert "names no feature" in str(caught.value)
    assert "nothing was brought up" in str(caught.value).lower()


@pytest.fixture(params=["quiet", "stealthy"])
def placed(request: pytest.FixtureRequest) -> Product:
    made: Product = request.getfixturevalue(f"old_{request.param}")
    made.form = CLEAN  # type: ignore[attr-defined]
    return made


def _ambiguous_at(monkeypatch: pytest.MonkeyPatch, source: str) -> None:
    """Make *source* raise the clean layout's ambiguity: an id two features hold."""
    from fr.acceptance import fold
    from fr.artifacts.clean_layout import AmbiguousIdError
    from fr.verification import exit as exit_mod

    def raise_(*_a: Any, **_k: Any) -> Any:
        raise AmbiguousIdError("2026-12-b is held by two features")

    if source == "pinned_matrix":
        monkeypatch.setattr(gate_mod, "_pinned_matrix", raise_)
    elif source == "fold_feature_tree":
        monkeypatch.setattr(fold, "fold_feature_tree", raise_)
    else:
        monkeypatch.setattr(exit_mod, "exit_for_spec", raise_)


@pytest.mark.parametrize("source", ["pinned_matrix", "fold_feature_tree", "exit_for_spec"])
@pytest.mark.parametrize("unit", ["pre", "post"])
def test_an_ambiguous_id_anywhere_in_the_check_is_the_named_refusal(
    ops_root: Path, placed: Product, monkeypatch: pytest.MonkeyPatch, source: str, unit: str
) -> None:
    """Review p3-r5: an `AmbiguousIdError` (or any `AmbiguousArtifactError`) from the pinned
    fold, the feature-tree fold or the exit read is the code-2 refusal that names it, through
    either gate unit, under quiet and stealth; never a traceback."""
    _a_merged(placed, [_row(ROW)])
    gate, _ = _quiet_gate(ops_root, placed, _b(placed, []))
    _ambiguous_at(monkeypatch, source)
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")  # stealth needs the host worktree
    run = (lambda: gate_mod.run_pre_unit(gate)) if unit == "pre" else (
        lambda: gate_mod.run_post_unit(gate, "ops-post"))  # fmt: skip

    with pytest.raises(StageFailed) as caught:
        gate_mod._refuse_an_ops_gap(gate, HEAD, merged=False)
    assert caught.value.code == 2 and "held by two features" in str(caught.value)
    result = run()
    assert (result.code, result.failed) == (2, 1), result
    assert "held by two features" in result.why


PRE_OPS = (
    "schema_version: 1\nops:\n"
    "  - {id: pre, summary: create the thing, phase: pre-merge, check: 'false', apply: deploy}\n"
)
POST_OPS = "schema_version: 1\nops:\n  - {id: post, summary: after, phase: post-merge}\n"


def test_the_post_unit_reads_the_pre_merge_op_at_the_artifact_pin(
    ops_root: Path, placed: Product
) -> None:
    """Review p3-r10: whether the plan has a pre-merge op is read at the artifact pin, so a
    plan changed on the artifact branch after the pin (its pre-merge op removed) does not
    change `merged_head`'s verdict: `gate:ops-pre` stays held, and with no pass it refuses."""
    from fr.ops.gate import merged_head

    from tests.unit.test_ops_gate import PLAN, FakeForge, FakeTree
    from tests.unit.test_placement_merged_archive import _complete_plan

    gate, _ = _quiet_gate(ops_root, placed, _b(placed, []))
    root = placed.feature_root("b")
    plan_id = f"{root.parent.name}-{root.name}--p"
    _complete_plan(root, plan_id, "plans")
    rel = f"{PLAN.rpartition('/')[0]}/{plan_id}"  # the plan the run emitted, by its id
    gate.target = dataclasses.replace(gate.target, plan_rel=rel)
    plan = ops_placement.plan_dir(gate.target, ops_root / "no-such-workspace")
    (plan / "ops.yaml").write_text(PRE_OPS)
    placed.fr_commit("b", "chore(fr): b's plan has a pre-merge op")
    gate.state.drop_artifact_pin()
    gate.state.set_artifact_pin(git(placed.wt, "rev-parse", "HEAD").strip())
    (plan / "ops.yaml").write_text(POST_OPS)  # after the pin: no pre-merge op any more
    placed.fr_commit("b", "chore(fr): b's pre-merge op removed after the pin")

    gate.forge = FakeForge(state="MERGED", passed=False)
    gate._view = None
    with pytest.raises(StageFailed) as caught:
        merged_head(gate, FakeTree(ops_root))
    assert caught.value.code == 2 and "not passed" in str(caught.value)


# -- through the units (lens l-tests-r5) ----------------------------------------------------


@pytest.mark.parametrize("unit", ["pre", "post"])
@pytest.mark.parametrize("cause", ["dropped", "missing"])
def test_a_refused_ops_gap_check_stops_each_unit_at_stage_1(
    ops_root: Path, product: Product, monkeypatch: pytest.MonkeyPatch, unit: str, cause: str
) -> None:
    """R29h through `run_pre_unit` and `run_post_unit`: a fold that dropped a merged feature,
    and a run whose feature is not at the pin, each stop the unit at stage 1 with code 2."""
    from fr.artifacts import clean_layout

    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")  # stealth refuses a devcontainer
    _a_merged(product, [_row(ROW)])
    gate, _ = _quiet_gate(ops_root, product, _b(product, []))
    if cause == "dropped":
        dropped = _drop_feature(monkeypatch, "a")
    else:
        monkeypatch.setattr(clean_layout, "feature_at", lambda _d: None)

    got = gate_mod.run_pre_unit(gate) if unit == "pre" else gate_mod.run_post_unit(gate, "ops-post")
    assert not got.ok and got.failed == 1 and got.code == 2, got
    assert (dropped[0] if cause == "dropped" else "names no feature") in got.why
