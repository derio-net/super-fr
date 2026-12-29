"""Which gate holds a row, over a branch in the clean layout: the runs that delivered its spec
wherever they are, the names the spec had when its feature merged, and the merge its rows stand
at as the conversion wrote it (spec 2026-12-12-fr-branch-layout R20, R24, §E). No later edit of
the placement branch changes one of these answers silently."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.acceptance.fold import Effective, clear_fold_cache, effective
from fr.artifacts.feature_kind import parse_feature, render_feature
from fr.artifacts.layout import RowUnknownError, layout_for
from fr.artifacts.paths import ARTIFACT_ROOT as FR
from fr.placement import unconverted
from fr.placement.merged import MergedPr, merged_features

from tests.unit import old_branch as old
from tests.unit.old_branch import DAY, T0, git
from tests.unit.placement_product import FakeForge, _home
from tests.unit.test_unconverted_read import publish

__all__ = ["_home"]

A, B, C = "2026-12-spun", "2026-12-built", "2026-12-other"
OLD_SPEC = "2026-12-02-s"
ROW = "spins"
WALK = {"strategy": "live", "harness": "operator", "model": "human", "outcome": "pass",
        "at": "2026-12-12T10:00:00Z", "evidence": "it spun"}  # fmt: skip
PLAIN = "# A\n\n## Verification\n\n- another-row: none\n\n## Test Plan\n\n1. Spin it.\n"
"""A spec that names no strategy and no gate for the row: only its run's shape can."""
GATED = PLAIN.replace("- another-row: none", f"gate: {ROW}=devops")


def at(fid: str, path: str) -> str:
    return f"features/{fid[:7]}/{fid[8:]}/{path}"


def feature(facts: tuple[str, str, str] | None, branch: str | None, **more: Any) -> str:
    """One `feature.yaml`, as fr writes it."""
    data: dict[str, Any] = {"fr_schema": 1, **({"branch": branch} if branch else {}), **more}
    if facts is not None:
        data |= {"base": facts[0], "heads": [facts[1]]}
    return render_feature(parse_feature(yaml.safe_dump(data)))


def run(branch: str, spec: str = f"{FR}/specs/{OLD_SPEC}-design.md") -> str:
    return (
        f"run: r\nworkflow: fr-goal@1\nbranch: {branch}\nsteps:\n  brainstorm:\n"
        f"    state: done\n    emitted: {{spec: {spec}}}\n"
    )


def fragment(*, rows: bool = True, amendments: list[dict[str, Any]] | None = None) -> str:
    row = {"id": ROW, "capability": "c", "acceptance": "a", "origin": [f"spec:{OLD_SPEC}#R1"],
           "status": "walk-owed"}  # fmt: skip
    return yaml.safe_dump({"schema_version": 2, "feature": OLD_SPEC, "repo": "o/p",
                           "rows": [row] if rows else [], "amendments": amendments or []},
                          sort_keys=False)  # fmt: skip


def walked() -> str:
    """What is recorded after the merge: the row says walked, no label asked."""
    return fragment(rows=False, amendments=[
        {"row": ROW, "op": "set-status", "base": 0, "status": "walked", "notes": "n", "why": "w",
         "walk": WALK}
    ])  # fmt: skip


@dataclass
class Branch:
    """A product whose `feat/a` (day 3) and `feat/b` (day 5) merged, and its clean branch."""

    repo: Path
    facts: dict[str, tuple[str, str, str]]
    labels: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def write(self, when: int, files: Mapping[str, str | None]) -> None:
        ref = "refs/remotes/origin/fr"
        has = subprocess.run(
            ["git", "-C", str(self.repo), "rev-parse", "--verify", "-q", ref], capture_output=True
        )
        old.commits(self.repo, ref, [(when, files)], parent=has.stdout.decode().strip() or None)
        unconverted.clear()

    def fold(self) -> Effective:
        clear_fold_cache()
        forge = FakeForge({
            branch: [MergedPr(7, head, merge, labels=self.labels.get(branch, ()))]
            for branch, (_, head, merge) in self.facts.items()
        })  # fmt: skip
        return effective(self.repo, forge=forge)  # type: ignore[arg-type]

    def status(self) -> str:
        return {r.id: r.status for r in self.fold().matrix.rows}[ROW]

    def said(self) -> str:
        return "\n".join(self.fold().notices)

    def layout(self) -> Any:
        return layout_for(self.repo, read_only=True)


@pytest.fixture
def branch(tmp_path: Path) -> Iterator[Branch]:
    repo = tmp_path / "work"
    facts = old.product(repo, {"feat/a": T0 + 3 * DAY, "feat/b": T0 + 5 * DAY,
                               "feat/c": T0 + 8 * DAY})  # fmt: skip
    old.commits(repo, "refs/heads/fr", [(T0 - DAY, {"README.md": "read me\n"})])
    publish(repo)
    git(repo, "checkout", "-q", "--detach", "main")
    yield Branch(repo, facts)
    unconverted.clear()


@pytest.fixture
def live_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """`fr-goal` takes `live` by default here: the tester gate, named by no spec."""
    import fr.workflow.resolve as shapes

    real = shapes.resolve_workflow
    monkeypatch.setattr(
        shapes, "resolve_workflow",
        lambda *a, **k: real(*a, **k).model_copy(update={"verification": "live"}),
    )  # fmt: skip


def spec_apart(branch: Branch, b: Mapping[str, Any] | None = None, **files: str | None) -> None:
    """A holds the spec and its rows and no run; B holds the run that emitted the spec."""
    a, f = branch.facts["feat/a"], branch.facts
    branch.write(T0, {
        at(A, "feature.yaml"): feature(a, "feat/a", formerly={"spec": OLD_SPEC}),
        at(A, "spec.md"): PLAIN,
        at(A, "acceptance.yaml"): fragment(),
        at(B, "feature.yaml"): feature(f["feat/b"], "feat/b", **({"spec": A} if b is None else b)),
        at(B, "runs/built/run.yaml"): run("feat/b"),
        **files,
    })  # fmt: skip
    branch.write(T0 + 20 * DAY, {at(A, "after-merge/acceptance.yaml"): walked()})


# --- the runs that delivered a spec ---------------------------------------------------------


@pytest.mark.usefixtures("live_default")
def test_a_spec_another_feature_delivered_is_held_by_that_runs_default(branch: Branch) -> None:
    spec_apart(branch)
    assert branch.status() == "walk-owed"
    assert B in branch.said()  # R24: whose pull request carries the gate cannot be told


def test_a_delivering_run_whose_default_gates_nothing_frees_the_row(branch: Branch) -> None:
    spec_apart(branch)
    assert branch.status() == "walked"


def test_a_delivering_feature_that_has_not_merged_is_an_unknown_gate(branch: Branch) -> None:
    branch.facts["feat/b"] = old.product(branch.repo.parent / "p2", {"feat/z": T0})["feat/z"]
    spec_apart(branch)
    assert branch.status() == "walk-owed"
    assert f"{B}" in branch.said() and "merged" in branch.said()


STRAY = "2026-12-stray"
PASSES = "schema_version: 1\npasses: []\n"


def test_a_directory_of_records_alone_withholds_no_other_features_row(branch: Branch) -> None:
    """gh#2214: a gate pass filed under no feature delivered no spec."""
    spec_apart(branch)
    branch.write(T0 + 21 * DAY, {at(STRAY, "after-merge/gate-passes.yaml"): PASSES})
    assert branch.status() == "walked"
    assert STRAY not in branch.said()


@pytest.mark.parametrize("lost", ["feature.yaml", "runs/x/run.yaml"])
def test_a_directory_that_lost_its_own_files_may_have_delivered(branch: Branch, lost: str) -> None:
    """What a later edit takes out frees no row: the directory held more than records."""
    held = feature(None, "feat/stray", spec=A) if lost == "feature.yaml" else run("feat/stray")
    spec_apart(branch, **{at(STRAY, lost): held})
    branch.write(T0 + 21 * DAY, {
        at(STRAY, lost): None, at(STRAY, "after-merge/gate-passes.yaml"): PASSES,
    })  # fmt: skip
    assert branch.status() == "walk-owed"
    assert STRAY in branch.said()


def test_another_feature_file_that_is_not_valid_is_an_unknown_gate(branch: Branch) -> None:
    spec_apart(branch, b={}, **{at(B, "runs/built/run.yaml"): None,
                                at(C, "feature.yaml"): "fr_schema: 1\nbranch: [\n"})  # fmt: skip
    assert branch.status() == "walk-owed"
    assert C in branch.said()


def test_a_spec_with_no_run_anywhere_is_held_by_no_default(branch: Branch) -> None:
    """What the old layout answers too: no run took a default strategy for it."""
    spec_apart(branch, b={}, **{at(B, "runs/built/run.yaml"): run("feat/b", "null")})
    assert branch.status() == "walked"


@pytest.mark.parametrize("name", [f"{FR}/specs/{OLD_SPEC}-design.md", at(A, "spec.md")],
                         ids=["old name", "new name"])  # fmt: skip
@pytest.mark.parametrize("where", [A, B], ids=["its own run", "elsewhere"])
@pytest.mark.usefixtures("live_default")
def test_a_run_that_emitted_the_spec_counts_though_no_feature_says_so(
    branch: Branch, where: str, name: str
) -> None:
    spec_apart(branch, b={}, **{at(B, "runs/built/run.yaml"): None,
                                at(where, "runs/r/run.yaml"): run("feat/a", name)})  # fmt: skip
    assert branch.status() == "walk-owed"


@pytest.mark.usefixtures("live_default")
def test_a_delivery_taken_out_after_the_merge_is_an_unknown_gate(branch: Branch) -> None:
    spec_apart(branch, **{at(B, "runs/built/run.yaml"): run("feat/b", "null")})
    assert branch.status() == "walk-owed"
    branch.write(T0 + 21 * DAY, {at(B, "feature.yaml"): feature(branch.facts["feat/b"], "feat/b")})
    assert branch.status() == "walk-owed"
    assert "changed" in branch.said() and B in branch.said()


def test_a_feature_file_that_could_not_be_read_at_its_merge_may_have_delivered(
    branch: Branch,
) -> None:
    """What it says now, that it delivered nothing, is not what it said then."""
    now = feature(branch.facts["feat/b"], "feat/b")
    spec_apart(branch, **{at(B, "runs/built/run.yaml"): None,
                          at(B, "feature.yaml"): "fr_schema: 1\nbranch: [\n"})  # fmt: skip
    branch.write(T0 + 21 * DAY, {at(B, "feature.yaml"): now})
    assert branch.status() == "walk-owed"
    assert f"{B} cannot be read as it merged" in branch.said()


def test_a_run_that_cannot_be_read_may_have_emitted_the_spec(branch: Branch) -> None:
    spec_apart(branch, b={}, **{at(B, "runs/built/run.yaml"): "x: {\n"})
    assert branch.status() == "walk-owed"
    assert B in branch.said() and "run" in branch.said()


def test_future_cursor_cannot_release_a_merged_row(branch: Branch) -> None:
    newer = "schema_version: 9999\n" + run("feat/b")
    spec_apart(branch, {}, **{at(B, "runs/built/run.yaml"): newer})
    assert branch.status() == "walk-owed"
    assert "unsupported run schema_version" in branch.said()


def test_a_cursor_that_emitted_what_is_no_path_is_unknown(branch: Branch) -> None:
    odd = run("feat/b").replace(f"spec: {FR}/specs/{OLD_SPEC}-design.md", "spec: [x]")
    spec_apart(branch, {}, **{at(B, "runs/built/run.yaml"): odd})
    assert branch.status() == "walk-owed"
    assert "cannot be told" in branch.said() and B in branch.said()


def test_runs_git_cannot_give_are_unknown_never_none(branch: Branch) -> None:
    spec_apart(branch, b={}, **{at(B, "runs/built/run.yaml"): None})
    layout = branch.layout()
    facts = layout.as_merged(layout.rows_merged(merged_features(layout, branch.repo)))
    assert facts.shapes_elsewhere(A) == []
    facts.__dict__["_runs"] = {B: "git says no"}
    with pytest.raises(RowUnknownError, match=f"{B}.*git says no"):
        facts.shapes_elsewhere(A)


@pytest.mark.parametrize("own_run", [True, False], ids=["a merged run too", "the only run"])
def test_a_run_in_flight_counts_only_when_the_spec_has_no_other(
    branch: Branch, own_run: bool
) -> None:
    """A later plan of the same spec must not hold back the rows whose own run merged."""
    flight = "2026-12-flight"
    spec_apart(branch, b={}, **{
        at(B, "runs/built/run.yaml"): None,
        at(flight, "feature.yaml"): feature(None, "feat/flight"),
        at(flight, "runs/flight/run.yaml"): run("feat/flight"),
        **({at(A, "runs/spun/run.yaml"): run("feat/a")} if own_run else {}),
    })  # fmt: skip
    assert branch.status() == ("walked" if own_run else "walk-owed")
    assert ("not merged" in branch.said() and flight in branch.said()) is not own_run


def test_git_is_asked_no_more_for_many_delivered_specs(
    branch: Branch, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.placement import merged, refhistory

    real = subprocess.run
    calls: list[Any] = []

    def counting(argv: Any, *a: Any, **k: Any) -> Any:
        calls.append(argv)
        return real(argv, *a, **k)

    def asked() -> tuple[int, Effective]:
        refhistory.clear()
        merged._VIEWS.clear()
        calls.clear()
        with monkeypatch.context() as m:
            m.setattr(subprocess, "run", counting)
            folded = branch.fold()
        return len(calls), folded

    spec_apart(branch)
    few, _ = asked()
    f = branch.facts
    for n in range(12):
        fid, by = f"2026-12-more{n}", f"2026-12-by{n}"
        row = fragment().replace(ROW, f"row{n}").replace(OLD_SPEC, f"2026-12-03-m{n}")
        late = walked().replace(ROW, f"row{n}").replace(OLD_SPEC, f"2026-12-03-m{n}")
        branch.write(T0 + n + 1, {
            at(fid, "feature.yaml"): feature(f["feat/a"], f"feat/m{n}",
                                             formerly={"spec": f"2026-12-03-m{n}"}),
            at(fid, "spec.md"): PLAIN, at(fid, "acceptance.yaml"): row,
            at(by, "feature.yaml"): feature(f["feat/b"], f"feat/by{n}", spec=fid),
            at(by, "runs/b/run.yaml"): run(f"feat/by{n}", f"{FR}/specs/2026-12-03-m{n}-design.md"),
        })  # fmt: skip
        branch.write(T0 + 20 * DAY + n, {at(fid, "after-merge/acceptance.yaml"): late})
    many, folded = asked()
    assert sum(r.status == "walked" for r in folded.matrix.rows) == 13
    assert many <= few


# --- the names a spec had -------------------------------------------------------------------


def gated_apart(branch: Branch) -> None:
    """A holds the spec, which gates the row by name; C holds the row and cites the spec by its
    old name."""
    f = branch.facts
    branch.write(T0, {
        at(A, "feature.yaml"): feature(f["feat/a"], "feat/a", formerly={"spec": OLD_SPEC}),
        at(A, "spec.md"): GATED,
        at(B, "feature.yaml"): feature(f["feat/b"], "feat/b"),
        at(B, "spec.md"): PLAIN,
        at(C, "feature.yaml"): feature(f["feat/c"], "feat/c"),
        at(C, "spec.md"): PLAIN.replace("# A", "# C"),
        at(C, "acceptance.yaml"): fragment().replace(f"feature: {OLD_SPEC}", f"feature: {C}"),
    })  # fmt: skip
    branch.write(T0 + 20 * DAY, {
        at(C, "after-merge/acceptance.yaml"):
            walked().replace(f"feature: {OLD_SPEC}", f"feature: {C}")
    })  # fmt: skip


def test_the_spec_is_found_by_the_name_it_had(branch: Branch) -> None:
    gated_apart(branch)
    assert branch.status() == "walk-owed"
    assert "gate:ops-post-passed" in branch.said()


@pytest.mark.parametrize("taken", [False, True], ids=["by none", "by another"])
@pytest.mark.parametrize("formerly", [None, {"spec": "2026-12-02-another"}], ids=["gone", "other"])
def test_a_former_name_changed_after_the_merge_moves_no_gate(
    branch: Branch, formerly: dict[str, str] | None, taken: bool
) -> None:
    gated_apart(branch)
    more = {} if formerly is None else {"formerly": formerly}
    changed = {at(A, "feature.yaml"): feature(branch.facts["feat/a"], "feat/a", **more)}
    if taken:  # by a feature whose spec gates nothing
        changed |= {
            at(B, "feature.yaml"): feature(branch.facts["feat/b"], "feat/b",
                                           formerly={"spec": OLD_SPEC})
        }  # fmt: skip
    branch.write(T0 + 21 * DAY, changed)
    branch.labels["feat/c"] = ("gate:ops-post-passed",)
    assert branch.status() == "walk-owed"
    assert "cannot be told" in branch.said() and A in branch.said()


def test_a_name_two_features_claim_is_an_unknown_gate(branch: Branch) -> None:
    gated_apart(branch)
    branch.write(T0 + 1, {
        at(B, "feature.yaml"): feature(branch.facts["feat/b"], "feat/b",
                                       formerly={"spec": OLD_SPEC}),
        at(B, "spec.md"): GATED,
    })  # fmt: skip
    branch.labels["feat/c"] = ("gate:ops-post-passed",)
    assert branch.status() == "walk-owed"
    assert A in branch.said() and B in branch.said()


def test_an_id_another_feature_claims_breaks_no_read(branch: Branch) -> None:
    """The claim is somebody's push: it makes one gate unknown, never the whole fold fail."""
    gated_apart(branch)
    branch.write(T0 + 21 * DAY, {
        at(B, "feature.yaml"): feature(branch.facts["feat/b"], "feat/b", formerly={"spec": C})
    })  # fmt: skip
    branch.labels["feat/c"] = ("gate:ops-post-passed",)
    assert branch.status() == "walk-owed"


# --- the merge the rows stand at --------------------------------------------------------------


def rows_elsewhere(branch: Branch, **formerly: Any) -> None:
    """A merged on day 3 and its rows stand at day 8's merge, as a conversion wrote it."""
    f = branch.facts
    branch.write(T0, {
        at(A, "feature.yaml"): feature(f["feat/a"], "feat/a", formerly={
            "features": ["feat__a", "moved__s"], "acceptance_merged": f["feat/c"][2],
            **formerly}),
        at(A, "acceptance.yaml"): fragment(),
    })  # fmt: skip


def position(branch: Branch, fid: str = A) -> str:
    layout = branch.layout()
    view = layout.rows_merged(merged_features(layout, branch.repo))
    found = view.get(fid)
    assert found is not None
    return found.sha if found.rows_at is None else found.rows_at


def owed(branch: Branch, at: str, status: str = "walk-owed") -> None:
    """Where the rows stand cannot be told: the row is there as it stood at the earliest merge
    known (*at*, "" for the tip), it is debt whatever its status says, and it is said."""
    assert position(branch) == at
    folded = branch.fold()
    assert {r.id: r.status for r in folded.matrix.rows}[ROW] == status
    assert ROW in folded.contested and ROW not in folded.awaiting
    assert any(A in n and "cannot be told" in n and ROW in n for n in folded.notices)


def _adoption(branch: Branch, *, claimed: bool = True) -> tuple[str, str]:
    """The spec's rows merged on day 3, another feature amended one on day 5, and
    the adopting run merged on day 8 with a new row and an amendment of each feature."""
    f = branch.facts
    formerly = {"spec": OLD_SPEC, "acceptance_merged": f["feat/a"][2]}
    first = {"row": ROW, "op": "reword", "base": 0, "why": "w", "acceptance": "first"}
    original = fragment(amendments=[first])
    branch.write(T0, {
        at(A, "feature.yaml"): feature(None, None, formerly=formerly),
        at(A, "spec.md"): GATED,
        at(A, "acceptance.yaml"): original,
    })  # fmt: skip
    other = yaml.safe_load(fragment(amendments=[{**first, "base": 1, "acceptance": "middle"}]))
    other["feature"] = B
    other["rows"][0]["id"] = "other"
    branch.write(T0 + 4 * DAY, {
        at(B, "feature.yaml"): feature(f["feat/b"], "feat/b"),
        at(B, "acceptance.yaml"): yaml.safe_dump(other),
    })  # fmt: skip
    later = yaml.safe_load(original)
    later["rows"].append({**later["rows"][0], "id": "added"})
    later["amendments"] += [
        {**first, "base": 2, "acceptance": "last"},
        {"row": "other", "op": "retire", "base": 0, "notes": "gone", "why": "w"},
    ]
    claim = feature(f["feat/c"], "feat/c", formerly=formerly)
    text = yaml.safe_dump(later)
    branch.write(T0 + 6 * DAY, {
        **({at(A, "feature.yaml"): claim} if claimed else {}),
        at(A, "acceptance.yaml"): text,
    })  # fmt: skip
    return claim, text


def test_adoption_keeps_both_merge_positions_and_freezes_the_additions(branch: Branch) -> None:
    _, text = _adoption(branch)
    # Neither a root rewrite nor removal of the old merge key changes either freeze.
    tip = feature(branch.facts["feat/c"], "feat/c", formerly={"spec": OLD_SPEC})
    branch.write(T0 + 10 * DAY, {
        at(A, "feature.yaml"): tip,
        at(A, "acceptance.yaml"): fragment().replace("walk-owed", "manual"),
        at(A, "after-merge/acceptance.yaml"): walked().replace("base: 0", "base: 3"),
    })  # fmt: skip
    folded = branch.fold()
    rows = {r.id: r for r in folded.matrix.rows}
    assert set(rows) == {ROW, "added"}
    assert rows[ROW].acceptance == "last" and folded.revisions[ROW] == 4
    assert [r.id for r in folded.retired] == ["other"]
    assert not folded.contested and not folded.pending
    assert rows[ROW].status == "walk-owed"
    branch.labels["feat/c"] = ("gate:ops-post-passed",)
    assert branch.status() == "walked"
    from fr.acceptance.fold import own_merged_fragments

    git(branch.repo, "branch", "feat/c", branch.facts["feat/c"][1])
    frozen = own_merged_fragments(branch.repo, own(branch, "feat/c"))
    assert frozen is not None and list(frozen[0].values()) == [text]


def test_an_unclaimed_spec_has_only_its_original_rows_until_adoption(branch: Branch) -> None:
    claim, _ = _adoption(branch, claimed=False)
    folded = branch.fold()
    assert {r.id for r in folded.matrix.rows} == {ROW, "other"}
    assert folded.revisions[ROW] == 2
    # A claim made after the alleged merge cannot certify intervening edits.
    branch.write(T0 + 10 * DAY, {at(A, "feature.yaml"): claim})
    owed(branch, branch.facts["feat/a"][2])


def test_a_converted_default_branch_run_is_not_a_waiting_spec(branch: Branch) -> None:
    f = branch.facts
    joined = feature(f["feat/c"], None, formerly={
        "spec": OLD_SPEC, "runs": {"built": "old-run"}, "acceptance_merged": f["feat/a"][2],
    })  # fmt: skip
    branch.write(T0, {at(A, "feature.yaml"): joined, at(A, "acceptance.yaml"): fragment()})
    branch.write(T0 + 6 * DAY, {at(A, "acceptance.yaml"): fragment().replace("walk-owed", "ci")})
    folded = branch.fold()
    assert not folded.contested
    assert {r.id: r.status for r in folded.matrix.rows} == {ROW: "walk-owed"}


def test_adoption_cannot_change_fragment_identity_even_before_merge(branch: Branch) -> None:
    from fr.acceptance.amend import outside_merged_row_edits
    from fr.acceptance.fold import FoldError

    _, text = _adoption(branch)
    changed = text.replace(f"feature: {OLD_SPEC}", f"feature: {A}")
    branch.write(T0 + 7 * DAY, {at(A, "acceptance.yaml"): changed})
    with pytest.raises(FoldError, match="repo or feature"):
        branch.fold()
    git(branch.repo, "update-ref", "refs/remotes/origin/main", branch.facts["feat/b"][2])
    git(branch.repo, "branch", "feat/c", branch.facts["feat/c"][1])
    own(branch, "feat/c")
    assert any("repo or feature" in e for e in outside_merged_row_edits(branch.repo))


@pytest.mark.parametrize("old,new", [("walk-owed", "manual"), ("first", "rewritten")])
def test_adoption_cannot_rewrite_frozen_history(branch: Branch, old: str, new: str) -> None:
    from fr.acceptance.fold import FoldError

    _, text = _adoption(branch)
    branch.write(T0 + 7 * DAY, {at(A, "acceptance.yaml"): text.replace(old, new)})
    with pytest.raises(FoldError, match="edited in place|merged amendment"):
        branch.fold()


def _waiting(
    branch: Branch, *, head: bool = False, fork: str | None = None, name: str = "feat/c"
) -> str:
    f = branch.facts
    formerly = {"spec": OLD_SPEC, "acceptance_merged": f["feat/a"][2]}
    branch.write(T0, {
        at(A, "feature.yaml"): feature(None, None, formerly=formerly),
        at(A, "acceptance.yaml"): fragment(),
        at(A, "spec.md"): GATED,
    })  # fmt: skip
    base, pushed, _ = f["feat/c"]
    claim = feature(
        None, name, formerly=formerly, base=base, heads=[pushed] if head else [], fork=fork
    )
    branch.write(T0 + 6 * DAY, {at(A, "feature.yaml"): claim})
    return claim


def _add_debt(branch: Branch) -> str:
    text = yaml.safe_load(fragment())
    text["rows"].append({**text["rows"][0], "id": "added"})
    added = yaml.safe_dump(text)
    branch.write(T0 + 7 * DAY, {at(A, "acceptance.yaml"): added})
    return added


def _keeps_debt(branch: Branch) -> None:
    folded = branch.fold()
    assert {r.id: r.status for r in folded.matrix.rows} == {ROW: "walk-owed", "added": "walk-owed"}
    assert {ROW, "added"} <= folded.contested
    assert not folded.awaiting


@pytest.mark.parametrize("broken", [None, "branch: ["])
def test_a_live_adoption_survives_losing_its_claim(branch: Branch, broken: str | None) -> None:
    _waiting(branch)
    live(branch, "feat/c", "feat/c")
    _add_debt(branch)
    first = branch.fold()
    assert set(first.owners) == {ROW, "added"} and not first.contested
    branch.write(T0 + 10 * DAY, {at(A, "feature.yaml"): broken})
    _keeps_debt(branch)


def test_adoption_by_taking_over_a_converted_unmerged_branch(branch: Branch) -> None:
    f = branch.facts
    formerly = {"spec": OLD_SPEC, "acceptance_merged": f["feat/a"][2]}
    abandoned = feature(None, "feat/abandoned", base=f["feat/a"][0], heads=["d" * 40],
                        formerly=formerly)  # fmt: skip
    branch.write(T0, {at(A, "feature.yaml"): abandoned, at(A, "acceptance.yaml"): fragment()})
    branch.write(T0 + 6 * DAY, {
        at(A, "feature.yaml"): feature(f["feat/c"], "feat/c", formerly=formerly),
    })  # fmt: skip
    text = yaml.safe_load(_add_debt(branch))
    text["amendments"] = [
        {"row": ROW, "op": "set-status", "base": 0, "why": "w", "notes": "n", "status": "failing"}
    ]
    branch.write(T0 + 7 * DAY + 1, {at(A, "acceptance.yaml"): yaml.safe_dump(text)})
    git(branch.repo, "update-ref", "refs/remotes/origin/main", f["feat/b"][2])
    git(branch.repo, "branch", "feat/c", f["feat/c"][1])
    own(branch, "feat/c")
    before = branch.fold()
    assert len(before.pending) == 1 and not before.stale_pending
    git(branch.repo, "update-ref", "refs/remotes/origin/main", f["feat/c"][2])
    git(branch.repo, "checkout", "-q", "--detach", "main")
    after = branch.fold()
    assert after.matrix == before.matrix and after.revisions == before.revisions
    assert not after.contested and not after.pending


@pytest.mark.parametrize("key", ["head: {}", "evidence: [{}]"], ids=["head", "evidence"])
def test_adoption_cannot_lose_debt_by_removing_the_late_head(branch: Branch, key: str) -> None:
    _waiting(branch)
    _add_debt(branch)
    facts = branch.facts["feat/c"]
    path = at(A, "after-merge/merged.yaml")
    record = f"- merged: {facts[2]}\n  {key.format(facts[1])}\n"
    branch.write(T0 + 9 * DAY, {path: f"- head: {facts[1]}\n" + record})
    folded = branch.fold()
    assert {r.id for r in folded.matrix.rows} == {ROW, "added"} and not folded.contested
    branch.write(T0 + 10 * DAY, {path: None})
    _keeps_debt(branch)


def test_adoption_by_a_fork_cannot_borrow_a_local_head_or_gate_label(branch: Branch) -> None:
    _waiting(branch, fork="outside")
    _add_debt(branch)
    branch.write(T0 + 9 * DAY, {at(A, "after-merge/acceptance.yaml"): walked()})
    branch.labels["feat/c"] = ("gate:ops-post-passed",)
    assert branch.status() == "walk-owed"
    live(branch, "feat/c", "feat/c")
    _keeps_debt(branch)


def test_adoption_cannot_retire_a_row_by_claiming_an_unrelated_head_late(branch: Branch) -> None:
    claim = _waiting(branch, name="feat/never-merged")
    retire = {"op": "retire", "row": ROW, "base": 0, "notes": "gone", "why": "w"}
    branch.write(T0 + 7 * DAY, {at(A, "acceptance.yaml"): fragment(amendments=[retire])})
    assert branch.status() == "walk-owed"
    late = {**yaml.safe_load(claim), "heads": [branch.facts["feat/c"][1]]}
    branch.write(T0 + 10 * DAY, {at(A, "feature.yaml"): yaml.safe_dump(late)})
    owed(branch, branch.facts["feat/a"][2])


@pytest.mark.parametrize("recorded", [False, True])
def test_backdating_an_adoption_cannot_replace_the_original_freeze(
    branch: Branch, recorded: bool
) -> None:
    from fr.acceptance.fold import FoldError

    _waiting(branch, head=True)
    _add_debt(branch)
    if recorded:
        branch.write(
            T0 + 9 * DAY, {at(A, "after-merge/merged.yaml"): old.record(branch.facts["feat/c"])}
        )
    retire = {"op": "retire", "row": ROW, "base": 0, "notes": "gone", "why": "w"}
    branch.write(T0 + 2 * DAY, {at(A, "acceptance.yaml"): fragment(amendments=[retire])})
    with pytest.raises(FoldError, match=f"{A}.*original freeze"):
        branch.fold()


def test_a_claim_after_the_original_merge_cannot_borrow_its_label(branch: Branch) -> None:
    facts = branch.facts["feat/a"]
    formerly = {"spec": OLD_SPEC, "acceptance_merged": facts[2]}
    branch.write(T0, {
        at(A, "feature.yaml"): feature(None, None, formerly=formerly),
        at(A, "acceptance.yaml"): fragment(),
        at(A, "spec.md"): GATED,
    })  # fmt: skip
    branch.write(T0 + 9 * DAY, {at(A, "after-merge/acceptance.yaml"): walked()})
    branch.labels["feat/a"] = ("gate:ops-post-passed",)
    branch.write(
        T0 + 10 * DAY, {at(A, "feature.yaml"): feature(facts, "feat/a", formerly=formerly)}
    )
    owed(branch, facts[2])


def test_an_inserted_earlier_head_cannot_hide_a_live_adoption(branch: Branch) -> None:
    base, head, merged = branch.facts["feat/a"]
    formerly = {"spec": OLD_SPEC, "acceptance_merged": merged}
    branch.write(T0, {
        at(A, "feature.yaml"): feature(None, None, formerly=formerly),
        at(A, "acceptance.yaml"): fragment(),
    })  # fmt: skip
    live(branch, "feat/c", "feat/c")
    owner = feature(None, "feat/c", base=base, formerly=formerly)
    branch.write(T0 + 6 * DAY, {at(A, "feature.yaml"): owner})
    _add_debt(branch)
    assert set(branch.fold().owners) == {ROW, "added"}
    changed = feature(None, "feat/c", base=base, formerly=formerly, heads=[head])
    branch.write(T0 + 9 * DAY, {at(A, "feature.yaml"): changed})
    _keeps_debt(branch)


def test_late_head_belongs_to_the_adopter_not_the_abandoned_branch(branch: Branch) -> None:
    f = branch.facts
    formerly = {"spec": OLD_SPEC, "acceptance_merged": f["feat/a"][2]}
    abandoned = feature(None, "feat/abandoned", base=f["feat/a"][0], heads=["d" * 40],
                        formerly=formerly)  # fmt: skip
    branch.write(T0, {at(A, "feature.yaml"): abandoned, at(A, "acceptance.yaml"): fragment()})
    base, head, _ = f["feat/c"]
    owner = feature(None, "feat/c", base=base, formerly=formerly)
    branch.write(T0 + 6 * DAY, {at(A, "feature.yaml"): owner})
    _add_debt(branch)
    live(branch, "feat/c", "feat/c")
    before = branch.fold()
    assert set(before.owners) == {ROW, "added"} and not before.contested
    record = f"- head: {head}\n" + old.record(f["feat/c"])
    branch.write(T0 + 9 * DAY, {at(A, "after-merge/merged.yaml"): record})
    after = branch.fold()
    assert after.matrix == before.matrix and not after.contested


def test_restoring_the_abandoned_owner_cannot_hide_a_recorded_takeover(branch: Branch) -> None:
    f = branch.facts
    formerly = {"spec": OLD_SPEC, "acceptance_merged": f["feat/a"][2]}
    abandoned = feature(
        None, "feat/abandoned", base=f["feat/a"][0], heads=["d" * 40], formerly=formerly
    )
    branch.write(T0, {at(A, "feature.yaml"): abandoned, at(A, "acceptance.yaml"): fragment()})
    base, head, _ = f["feat/c"]
    owner = feature(None, "feat/c", base=base, formerly=formerly)
    branch.write(T0 + 6 * DAY, {at(A, "feature.yaml"): owner})
    text = yaml.safe_load(_add_debt(branch))
    text["amendments"] = [
        {"row": ROW, "op": "set-status", "base": 0, "why": "w", "notes": "n", "status": "failing"}
    ]
    branch.write(T0 + 7 * DAY + 1, {at(A, "acceptance.yaml"): yaml.safe_dump(text)})
    record = f"- head: {head}\n" + old.record(f["feat/c"])
    branch.write(T0 + 9 * DAY, {at(A, "after-merge/merged.yaml"): record})
    before = branch.fold()
    assert {r.id: r.status for r in before.matrix.rows} == {ROW: "failing", "added": "walk-owed"}
    assert before.revisions[ROW] == 1 and not before.contested
    branch.write(T0 + 10 * DAY, {at(A, "feature.yaml"): abandoned})
    _keeps_debt(branch)


def test_adoption_freeze_cannot_follow_its_own_merge_record(branch: Branch) -> None:
    _waiting(branch, head=True)
    text = yaml.safe_load(_add_debt(branch))
    branch.write(
        T0 + 9 * DAY, {at(A, "after-merge/merged.yaml"): old.record(branch.facts["feat/c"])}
    )
    assert branch.status() == "walk-owed"
    text["amendments"] = yaml.safe_load(walked())["amendments"]
    branch.write(T0 + 8 * DAY, {at(A, "acceptance.yaml"): yaml.safe_dump(text)})
    _keeps_debt(branch)


def test_a_backdated_retirement_cannot_follow_the_adopters_ledger(branch: Branch) -> None:
    _waiting(branch, head=True)
    text = yaml.safe_load(_add_debt(branch))
    ledger = walked().replace("row: spins", "row: added")
    branch.write(T0 + 9 * DAY, {at(A, "after-merge/acceptance.yaml"): ledger})
    before = branch.fold()
    assert before.revisions["added"] == 1 and not before.contested
    text["amendments"] = [{"op": "retire", "row": ROW, "base": 0, "notes": "gone", "why": "w"}]
    branch.write(T0 + 8 * DAY, {at(A, "acceptance.yaml"): yaml.safe_dump(text)})
    after = branch.fold()
    # The ledger still says walked for the ungated addition; both count as debt.
    assert after.matrix == before.matrix and after.revisions == before.revisions
    assert after.contested == {ROW, "added"} and not after.retired
    owed(branch, branch.facts["feat/a"][2])


def test_a_ledger_before_the_adopting_merge_does_not_invalidate_it(branch: Branch) -> None:
    _waiting(branch, head=True)
    branch.write(T0 + 6 * DAY + 1, {at(A, "after-merge/acceptance.yaml"): walked()})
    _add_debt(branch)
    folded = branch.fold()
    assert set(folded.owners) == {ROW, "added"} and not folded.contested
    assert folded.revisions[ROW] == 1 and branch.status() == "walk-owed"


def test_no_side_of_a_merge_can_hide_an_adopted_row(branch: Branch) -> None:
    _waiting(branch, head=True)
    ref = "refs/remotes/origin/fr"
    before = git(branch.repo, "rev-parse", ref)
    _add_debt(branch)
    assert {r.id for r in branch.fold().matrix.rows} == {ROW, "added"}
    side = old.commits(branch.repo, "refs/heads/side", [(T0 + 9 * DAY, {"README.md": "side"})],
                       parent=before)  # fmt: skip
    merge = subprocess.run(
        ["git", "-C", str(branch.repo), "-c", "user.name=x", "-c", "user.email=x@example.com",
         "commit-tree", "-p", ref, "-p", side, "-m", "join", f"{side}^{{tree}}"],
        env={**os.environ, "GIT_COMMITTER_DATE": f"@{T0 + 10 * DAY} +0000"},
        capture_output=True, check=True, text=True).stdout  # fmt: skip
    git(branch.repo, "update-ref", ref, merge.strip())
    unconverted.clear()
    _keeps_debt(branch)


def test_rows_stand_at_the_merge_written_for_them(branch: Branch) -> None:
    rows_elsewhere(branch)
    assert position(branch) == branch.facts["feat/c"][2]


@pytest.mark.parametrize("later", ["feat/b", None])
def test_a_later_change_of_that_merge_is_reported_and_not_followed(
    branch: Branch, later: str | None
) -> None:
    rows_elsewhere(branch)
    f = branch.facts
    new = {"formerly": {"acceptance_merged": f[later][2]}} if later else {}
    branch.write(T0 + 21 * DAY, {at(A, "feature.yaml"): feature(f["feat/a"], "feat/a", **new)})
    assert position(branch) == f["feat/c"][2]
    assert f"{at(A, 'feature.yaml')}: `formerly.acceptance_merged`" in branch.said()
    assert branch.status() == "walk-owed"


def test_a_merge_added_later_to_a_file_that_had_none_moves_nothing(branch: Branch) -> None:
    """An edited row counts as merged only when the freeze point is moved past the edit."""
    f = branch.facts
    branch.write(T0, {at(A, "feature.yaml"): feature(f["feat/a"], "feat/a"),
                      at(A, "acceptance.yaml"): fragment()})  # fmt: skip
    branch.write(T0 + 6 * DAY, {
        at(A, "feature.yaml"): feature(f["feat/a"], "feat/a",
                                       formerly={"acceptance_merged": f["feat/c"][2]}),
        at(A, "acceptance.yaml"): fragment().replace("walk-owed", "manual"),
    })  # fmt: skip
    assert position(branch) == f["feat/a"][2]
    assert branch.status() == "walk-owed"
    assert "acceptance_merged" in branch.said()


def test_a_file_deleted_and_written_again_keeps_its_first_merge(branch: Branch) -> None:
    rows_elsewhere(branch)
    f = branch.facts
    branch.write(T0 + 21 * DAY, {at(A, "feature.yaml"): None})
    branch.write(T0 + 22 * DAY, {
        at(A, "feature.yaml"): feature(f["feat/a"], "feat/a",
                                       formerly={"acceptance_merged": f["feat/b"][2]})
    })  # fmt: skip
    assert position(branch) == f["feat/c"][2]


def test_a_side_history_never_stands_in_for_the_first_version(branch: Branch) -> None:
    """`git log` follows the one parent of a merge that has the same file: a pushed merge could
    show another beginning. Two beginnings that differ are no answer, and the rows are owed."""
    rows_elsewhere(branch)
    f, repo, ref = branch.facts, branch.repo, "refs/remotes/origin/fr"
    tip = git(repo, "rev-parse", ref)
    other = {at(A, "feature.yaml"): feature(f["feat/a"], "feat/a",
                                            formerly={"acceptance_merged": f["feat/b"][2]}),
             at(A, "acceptance.yaml"): fragment()}  # fmt: skip
    side = old.commits(repo, "refs/heads/side", [(T0 - 30 * DAY, other)])
    git(repo, "-c", "user.name=x", "-c", "user.email=x@example.com", "update-ref", ref, git(
        repo, "-c", "user.name=x", "-c", "user.email=x@example.com", "commit-tree", "-p", tip,
        "-p", side, "-m", "merge", f"{side}^{{tree}}"))  # fmt: skip
    unconverted.clear()
    owed(branch, f["feat/a"][2])
    assert "two first versions" in branch.said()


def test_a_merge_its_own_record_contradicts_is_not_followed(branch: Branch) -> None:
    """The directory the rows came from recorded its head: no merge before it holds it."""
    f = branch.facts
    rows_elsewhere(branch, acceptance_merged=f["feat/b"][2],
                   merge_records=[{"base": f["feat/c"][0], "heads": [f["feat/c"][1]]}])  # fmt: skip
    owed(branch, f["feat/a"][2])
    assert "merge_records" in branch.said()


def test_a_merge_its_own_record_holds_is_followed(branch: Branch) -> None:
    f = branch.facts
    rows_elsewhere(branch, merge_records=[{"base": f["feat/c"][0], "heads": [f["feat/c"][1]]}])
    assert position(branch) == f["feat/c"][2]


def test_the_legacy_rows_stand_where_they_first_stood(branch: Branch) -> None:
    from fr.artifacts.clean_index import REPO_DIR

    f = branch.facts
    legacy = fragment().replace(f"feature: {OLD_SPEC}", "feature: legacy")
    branch.write(T0, {at(C, "feature.yaml"): feature(f["feat/c"], "feat/c"),
                      "repo/legacy-acceptance.yaml": legacy,
                      "repo/formerly.yaml": f"acceptance_merged: {f['feat/a'][2]}\n"})  # fmt: skip
    assert position(branch, REPO_DIR) == f["feat/a"][2]
    branch.write(
        T0 + 6 * DAY,
        {
            "repo/legacy-acceptance.yaml": legacy.replace("walk-owed", "ci"),
            "repo/formerly.yaml": f"acceptance_merged: {f['feat/c'][2]}\n",
        },
    )
    assert position(branch, REPO_DIR) == f["feat/a"][2]
    assert branch.status() == "walk-owed"
    assert "repo/formerly.yaml: `acceptance_merged`" in branch.said()


def test_names_that_cannot_be_read_are_unknown_never_none(branch: Branch) -> None:
    gated_apart(branch)
    layout = branch.layout()
    facts = layout.as_merged(layout.rows_merged(merged_features(layout, branch.repo)))
    assert facts.names(A, A) == {A, OLD_SPEC}
    with pytest.raises(RowUnknownError):
        facts.names("2026-12-ghost", "2026-12-ghost")


# --- rows whose merge cannot be told are owed, never gone


def contradicted(branch: Branch, status: str = "manual") -> None:
    """A's rows claim day 5's merge, and the directory's own record contradicts it."""
    f = branch.facts
    rows_elsewhere(branch, acceptance_merged=f["feat/b"][2],
                   merge_records=[{"base": f["feat/c"][0], "heads": [f["feat/c"][1]]}])  # fmt: skip
    branch.write(T0 + 1, {at(A, "acceptance.yaml"): fragment().replace("walk-owed", status)})


def test_a_row_no_debt_status_holds_is_owed_while_its_merge_cannot_be_told(branch: Branch) -> None:
    from fr.debt.engine import acceptance_from_matrix

    contradicted(branch)
    owed(branch, branch.facts["feat/a"][2], "manual")
    folded = branch.fold()
    debt = acceptance_from_matrix(folded.matrix, folded.contested, folded.retired, {})
    assert [r.id for r in debt.rows if r.contested] == [ROW]


def test_a_row_added_after_the_earliest_merge_is_not_lost(branch: Branch) -> None:
    contradicted(branch)
    later = yaml.safe_load(fragment())
    later["rows"].append({**later["rows"][0], "id": "later", "status": "manual"})
    later["amendments"] = [{"row": "elsewhere", "op": "retire", "base": 0, "why": "w",
                            "notes": "n"}]  # fmt: skip
    other = fragment().replace(OLD_SPEC, "2026-12-02-t").replace(f"id: {ROW}", "id: elsewhere")
    f = branch.facts
    branch.write(
        T0 + 2,
        {
            at(B, "feature.yaml"): feature(f["feat/b"], "feat/b"),
            at(B, "acceptance.yaml"): other.replace("walk-owed", "manual"),
        },
    )
    branch.write(T0 + 20 * DAY, {at(A, "acceptance.yaml"): yaml.safe_dump(later, sort_keys=False)})
    folded = branch.fold()
    assert {r.id for r in folded.matrix.rows} == {ROW, "later", "elsewhere"}
    assert folded.contested == {ROW, "later", "elsewhere"}  # what it amends is not known either


def test_a_merge_this_clone_does_not_have_is_not_the_features_own(branch: Branch) -> None:
    rows_elsewhere(branch, acceptance_merged="a" * 40)
    owed(branch, branch.facts["feat/a"][2])


def test_rows_with_no_known_merge_at_all_are_read_from_the_tip(branch: Branch) -> None:
    """The run has not merged, and the merge named for its rows is none here."""
    gone = branch.facts["feat/a"][0], "b" * 40, ""
    branch.write(T0, {
        at(A, "feature.yaml"): feature(gone, "feat/gone", formerly={
            "acceptance_merged": "a" * 40}),
        at(A, "acceptance.yaml"): fragment().replace("walk-owed", "manual")})  # fmt: skip
    owed(branch, "", "manual")


def test_a_feature_file_made_unreadable_hides_no_row(branch: Branch) -> None:
    f = branch.facts
    branch.write(
        T0,
        {
            at(A, "feature.yaml"): feature(f["feat/a"], "feat/a"),
            at(A, "acceptance.yaml"): fragment().replace("walk-owed", "manual"),
        },
    )
    assert ROW not in branch.fold().contested
    branch.write(T0 + 20 * DAY, {at(A, "feature.yaml"): "branch: [\n"})
    owed(branch, f["feat/a"][2], "manual")  # which its first version still says


def test_a_held_feature_with_a_row_of_another_breaks_no_read(branch: Branch) -> None:
    f = branch.facts
    branch.write(T0, {
        at(B, "feature.yaml"): feature(f["feat/b"], "feat/b"),
        at(B, "acceptance.yaml"): fragment(),
        at(A, "feature.yaml"): "branch: [\n",
        at(A, "acceptance.yaml"): fragment().replace("walk-owed", "manual")})  # fmt: skip
    folded = branch.fold()
    assert {r.id: r.status for r in folded.matrix.rows} == {ROW: "walk-owed"}
    assert ROW in folded.contested


@pytest.mark.parametrize("formerly", [None, "", "a" * 40], ids=["no file", "no merge", "unknown"])
def test_legacy_rows_with_no_merge_here_are_owed(branch: Branch, formerly: str | None) -> None:
    legacy = yaml.safe_load(fragment().replace(f"feature: {OLD_SPEC}", "feature: legacy"))
    legacy["rows"][0]["status"] = "manual"
    files = {"repo/legacy-acceptance.yaml": yaml.safe_dump(legacy, sort_keys=False)}
    if formerly is not None:
        text = f"acceptance_merged: {formerly}\n" if formerly else "{}\n"
        files["repo/formerly.yaml"] = text
    branch.write(T0, files)
    link = {"row": ROW, "op": "set-status", "base": 0, "status": "manual", "notes": "again",
            "why": "w"}  # fmt: skip
    legacy["amendments"] = [link]
    branch.write(
        T0 + 20 * DAY, {"repo/legacy-acceptance.yaml": yaml.safe_dump(legacy, sort_keys=False)}
    )
    folded = branch.fold()
    assert [(r.id, r.notes) for r in folded.matrix.rows] == [(ROW, "again")]
    assert folded.revisions[ROW] == 1 and ROW in folded.contested
    assert any("repo/formerly.yaml" in n and ROW in n for n in folded.notices)


def torn(branch: Branch, **kept: Any) -> None:
    """A, merged on day 3, was joined with a directory whose head merged on day 8."""
    f = branch.facts
    branch.write(T0, {
        at(A, "feature.yaml"): feature(f["feat/a"], "feat/a", formerly={
            "features": ["feat__a", "moved__s"],
            "merge_records": [{"base": f["feat/c"][0], "heads": [f["feat/c"][1]], **kept}]}),
        at(A, "acceptance.yaml"): fragment().replace("walk-owed", "manual"),
    })  # fmt: skip


@pytest.mark.parametrize("merged", [None, "a" * 40])
def test_a_part_that_merged_with_no_record_here_stays_owed_whatever_is_edited(
    branch: Branch, merged: str | None
) -> None:
    f = branch.facts
    torn(branch, **({"merged": merged} if merged else {}))
    owed(branch, f["feat/a"][2], "manual")
    later = f"# {f['feat/c'][1]}\n- merged: {f['feat/c'][2]}\n  head: {f['feat/c'][1]}\n"
    branch.write(T0 + 20 * DAY, {at(A, "after-merge/merged.yaml"): later})
    owed(branch, f["feat/a"][2], "manual")
    branch.write(T0 + 21 * DAY, {at(A, "feature.yaml"): feature(f["feat/a"], "feat/a")})
    owed(branch, f["feat/a"][2], "manual")


def test_a_part_whose_record_names_its_merge_is_told(branch: Branch) -> None:
    torn(branch, merged=branch.facts["feat/c"][2])
    assert position(branch) == branch.facts["feat/a"][2]
    assert ROW not in branch.fold().contested


def live(branch: Branch, name: str, of: str) -> None:
    """The product still has the branch *name*, at the head of *of*."""
    git(branch.repo, "update-ref", f"refs/remotes/origin/{name}", branch.facts[of][1])


def held_by_a(branch: Branch, file: str, text: str | None = None) -> None:
    branch.write(T0, {
        at(A, "feature.yaml"): file,
        at(A, "acceptance.yaml"): (text or fragment()).replace("walk-owed", "manual"),
    })  # fmt: skip


def suspected(branch: Branch, row: str = ROW) -> None:
    folded = branch.fold()
    assert {r.id: r.status for r in folded.matrix.rows}[row] == "manual"
    assert row in folded.contested
    assert any(A in n and "cannot be told" in n for n in folded.notices)


def test_a_live_head_moves_no_merge_later(branch: Branch) -> None:
    """Merged on day 3 by its recorded head; the name was used again, and merged on day 8."""
    f = branch.facts
    live(branch, "feat/a", "feat/c")
    held_by_a(branch, feature(f["feat/a"], "feat/a"))
    assert position(branch) == f["feat/a"][2] and ROW not in branch.fold().contested
    branch.write(T0 + 6 * DAY, {at(A, "acceptance.yaml"): fragment().replace("walk-owed", "ci")})
    branch.write(T0 + 20 * DAY,
                 {at(A, "feature.yaml"): feature(None, "feat/a", base=f["feat/a"][0])})  # fmt: skip
    suspected(branch)
    assert position(branch) == f["feat/a"][2]


def test_a_record_says_where_a_name_used_again_first_merged(branch: Branch) -> None:
    f = branch.facts
    squashed = f["feat/a"][0], "c" * 40, ""
    live(branch, "feat/a", "feat/c")
    held_by_a(branch, feature(squashed, "feat/a"))
    record = f"- merged: {f['feat/a'][2]}\n  head: {'c' * 40}\n  pr: 1\n"
    branch.write(T0 + 4 * DAY, {at(A, "after-merge/merged.yaml"): record})
    suspected(branch)
    assert position(branch) == f["feat/a"][2]


@pytest.mark.parametrize("more", [{"branch": "feat/c"}, {"branch": None}, {"fork": "someone"}],
                         ids=["another", "none", "a fork's"])  # fmt: skip
def test_no_other_branchs_label_frees_a_row(branch: Branch, more: dict[str, Any]) -> None:
    """The label is on the pull request of `feat/c`, whose branch is still there."""
    f = branch.facts
    live(branch, "feat/c", "feat/c")
    branch.labels["feat/c"] = ("gate:ops-post-passed",)
    branch.write(T0, {
        at(A, "feature.yaml"): feature(f["feat/a"], "feat/a", formerly={"spec": OLD_SPEC}),
        at(A, "spec.md"): GATED, at(A, "acceptance.yaml"): fragment(),
    })  # fmt: skip
    branch.write(T0 + 20 * DAY, {at(A, "after-merge/acceptance.yaml"): walked()})
    assert branch.status() == "walk-owed" and ROW not in branch.fold().contested
    said = {"branch": "feat/a", "formerly": {"spec": OLD_SPEC}, **more}
    name = said.pop("branch")
    branch.write(T0 + 21 * DAY, {at(A, "feature.yaml"): feature(f["feat/a"], name, **said)})
    assert branch.status() == "walk-owed" and ROW in branch.fold().contested


def test_a_spec_nobody_started_takes_its_branch_with_no_suspicion(branch: Branch) -> None:
    f = branch.facts
    held_by_a(branch, feature(None, None))
    branch.write(T0 + DAY, {at(A, "feature.yaml"): feature(f["feat/a"], "feat/a")})
    assert position(branch) == f["feat/a"][2] and not branch.fold().contested


def test_a_base_changed_under_a_live_head_hides_no_merge(branch: Branch) -> None:
    f = branch.facts
    live(branch, "feat/a", "feat/a")
    held_by_a(branch, feature(None, "feat/a", base=f["feat/a"][0]))
    assert position(branch) == f["feat/a"][2] and not branch.fold().contested
    branch.write(T0 + 20 * DAY,
                 {at(A, "feature.yaml"): feature(None, "feat/a", base=f["feat/a"][2])})  # fmt: skip
    suspected(branch)


# a branch that is given up, and the one that takes its feature over (R7)


def taken_over(branch: Branch, **given_up: Any) -> None:
    """`feat/old` began the feature and was given up; `feat/b` built it, and merged on day 5."""
    f = branch.facts
    old_one = {"base": f["feat/a"][0], "heads": ["d" * 40], **given_up}
    held_by_a(branch, feature(None, "feat/old", **old_one))
    branch.write(T0 + DAY, {at(A, "feature.yaml"): feature(f["feat/b"], "feat/b")})


def test_a_feature_taken_over_from_a_branch_that_never_merged_is_merged(branch: Branch) -> None:
    taken_over(branch)
    live(branch, "feat/old", "feat/a")
    git(branch.repo, "update-ref", "refs/remotes/origin/feat/old", branch.facts["feat/a"][0])
    merge, head = branch.facts["feat/b"][2], branch.facts["feat/b"][1]
    assert position(branch) == merge
    branch.write(
        T0 + 9 * DAY,
        {at(A, "after-merge/merged.yaml"): f"- merged: {merge}\n  head: {head}\n  pr: 2\n"},
    )
    folded = branch.fold()
    assert {r.id for r in folded.matrix.rows} == {ROW} and not folded.contested
    assert A not in "\n".join(folded.notices) and position(branch) == merge


def test_the_branch_that_was_given_up_merging_after_all_makes_it_unknown(branch: Branch) -> None:
    """Its recorded head is on the default branch, whatever the branch names now."""
    taken_over(branch, heads=[branch.facts["feat/a"][1]])
    suspected(branch)


def test_a_merge_a_live_head_alone_tells_is_known_under_the_earlier_branch(branch: Branch) -> None:
    taken_over(branch, heads=[])
    assert ROW not in branch.fold().contested
    live(branch, "feat/old", "feat/c")
    suspected(branch)
    git(branch.repo, "update-ref", "-d", "refs/remotes/origin/feat/old")
    assert ROW not in branch.fold().contested


def test_a_forks_branch_is_not_looked_for_here(branch: Branch) -> None:
    taken_over(branch, heads=[], fork="someone")
    live(branch, "feat/old", "feat/c")
    assert ROW not in branch.fold().contested


@pytest.mark.parametrize("end", ["\r", "\x85", "\u2028", "\u2029"])
def test_a_version_is_read_as_yaml_reads_it(branch: Branch, end: str) -> None:
    """YAML ends a line at each of these: the heads are the file's, not part of `formerly`."""
    f = branch.facts
    odd = (f"fr_schema: 1\nbranch: feat/a\nbase: {f['feat/a'][0]}\nformerly:\n"
           f"  spec: {OLD_SPEC}{end}heads: [{f['feat/a'][1]}]\n")  # fmt: skip
    held_by_a(branch, odd)
    assert position(branch) == f["feat/a"][2]
    plain = feature(None, "feat/a", base=f["feat/a"][0], formerly={"spec": OLD_SPEC})
    branch.write(T0 + 20 * DAY, {at(A, "feature.yaml"): plain})
    suspected(branch)


def test_a_head_and_a_record_added_as_fr_adds_them_raise_no_suspicion(branch: Branch) -> None:
    f = branch.facts
    base, head, merge = f["feat/a"]
    first = {at(A, "feature.yaml"): feature((base, "d" * 40, ""), "feat/a"),
             at(A, "acceptance.yaml"): fragment()}  # fmt: skip
    branch.write(T0, first)
    both = feature(None, "feat/a", base=base, heads=["d" * 40, head])
    branch.write(T0 + DAY, {at(A, "feature.yaml"): both})
    merged = f"- merged: {merge}\n  head: {head}\n"
    branch.write(T0 + 9 * DAY, {at(A, "after-merge/merged.yaml"): merged})
    branch.write(T0 + 10 * DAY, {at(A, "after-merge/merged.yaml"): merged + merged})
    assert position(branch) == merge
    folded = branch.fold()
    assert not folded.contested and A not in "\n".join(folded.notices)


@pytest.mark.parametrize("taken", ["amendment", "file"])
def test_debt_recorded_after_the_merge_is_not_taken_out_again(branch: Branch, taken: str) -> None:
    f = branch.facts
    back = {"row": ROW, "op": "set-status", "base": 0, "status": "failing", "notes": "n",
            "why": "w"}  # fmt: skip
    branch.write(T0, {at(A, "feature.yaml"): feature(f["feat/a"], "feat/a"),
                      at(A, "acceptance.yaml"):
                          fragment().replace("walk-owed", "manual")})  # fmt: skip
    ledger = at(A, "after-merge/acceptance.yaml")
    branch.write(T0 + 20 * DAY, {ledger: fragment(rows=False, amendments=[back])})
    assert branch.status() == "failing"
    branch.write(T0 + 21 * DAY, {ledger: None if taken == "file" else fragment(rows=False)})
    folded = branch.fold()
    assert ROW in folded.contested
    assert any("taken out later" in n and ROW in n for n in folded.notices)


def legacy_rows(branch: Branch, merge: str | None) -> None:
    legacy = fragment().replace(f"feature: {OLD_SPEC}", "feature: legacy")
    branch.write(T0, {"repo/legacy-acceptance.yaml": legacy.replace("walk-owed", "manual"),
                      **({"repo/formerly.yaml": f"acceptance_merged: {merge}\n"} if merge else {}),
                      })  # fmt: skip


def test_no_merge_hides_what_was_recorded(branch: Branch) -> None:
    """A merge of the branch with a side that never had the record, whose tree it takes: `git
    log` follows that side alone."""
    f = branch.facts
    held_by_a(branch, feature(f["feat/a"], "feat/a"))
    ref = "refs/remotes/origin/fr"
    before = git(branch.repo, "rev-parse", ref)
    more = {"row": ROW, "op": "set-status", "base": 0, "status": "failing", "notes": "n",
            "why": "w"}  # fmt: skip
    branch.write(T0 + 20 * DAY, {
        at(A, "after-merge/acceptance.yaml"): fragment(rows=False, amendments=[more])})  # fmt: skip
    assert branch.status() == "failing"
    env = {"GIT_COMMITTER_DATE": f"@{T0 + 21 * DAY} +0000"}
    merge = subprocess.run(
        ["git", "-C", str(branch.repo), "-c", "user.name=x", "-c", "user.email=x@example.com",
         "commit-tree", "-p", before, "-p", ref, "-m", "m", f"{before}^{{tree}}"],
        env={**os.environ, **env}, capture_output=True, check=True, text=True).stdout  # fmt: skip
    git(branch.repo, "update-ref", ref, merge.strip())
    unconverted.clear()
    assert ROW in branch.fold().contested


@pytest.mark.parametrize("known", [True, False])
def test_legacy_rows_stay_when_their_file_is_deleted(branch: Branch, known: bool) -> None:
    legacy_rows(branch, branch.facts["feat/a"][2] if known else None)
    branch.write(T0 + 20 * DAY, {"repo/legacy-acceptance.yaml": None})
    folded = branch.fold()
    assert {r.id: r.status for r in folded.matrix.rows} == {ROW: "manual"}
    assert (ROW in folded.contested) is not known


def test_a_repo_that_never_had_legacy_rows_says_nothing_of_them(branch: Branch) -> None:
    f = branch.facts
    branch.write(T0, {at(A, "feature.yaml"): feature(f["feat/a"], "feat/a"),
                      at(A, "acceptance.yaml"): fragment(),
                      "repo/formerly.yaml": f"acceptance_merged: {f['feat/a'][2]}\n"})  # fmt: skip
    assert "repo" not in branch.said()


@pytest.mark.parametrize("merge", ["known", "none"])
def test_a_held_feature_keeps_its_rows_when_its_fragment_is_deleted(
    branch: Branch, merge: str
) -> None:
    contradicted(branch)
    if merge == "none":
        gone = branch.facts["feat/a"][0], "b" * 40, ""
        branch.write(T0 + 2, {at(A, "feature.yaml"): feature(gone, "feat/gone")})
    branch.write(T0 + 20 * DAY, {at(A, "acceptance.yaml"): None})
    folded = branch.fold()
    assert {r.id: r.status for r in folded.matrix.rows} == {ROW: "manual"}
    assert ROW in folded.contested
    assert any(A in n and ROW in n for n in folded.notices)


def own(branch: Branch, name: str = "feat/a") -> Any:
    """The layout of a reader that has *name* checked out, with its `fr` worktree."""
    from fr.placement.quiet import ensure_worktree

    git(branch.repo, "checkout", "-q", name)
    ensure_worktree(branch.repo)
    return branch.layout()


def test_no_edit_of_a_merged_row_passes_while_its_merge_cannot_be_told(branch: Branch) -> None:
    from fr.acceptance.amend import outside_merged_row_edits
    from fr.acceptance.fold import merged_row_ids, own_merged_fragments
    from fr.acceptance.model import AcceptanceError

    contradicted(branch)
    git(branch.repo, "branch", "feat/a", branch.facts["feat/a"][1])
    layout = own(branch)
    assert layout.own == A
    for ask in (lambda: own_merged_fragments(branch.repo, layout),
                lambda: merged_row_ids(branch.repo, frozenset({ROW}), layout=layout),
                lambda: outside_merged_row_edits(branch.repo)):  # fmt: skip
        with pytest.raises(AcceptanceError, match=f"{A}.*cannot be told"):
            ask()


def test_rows_that_merged_elsewhere_are_merged_though_the_branch_is_not(branch: Branch) -> None:
    """The run is in flight and its spec had merged: its rows change only by amendment."""
    from fr.acceptance.fold import own_merged_fragments

    f = branch.facts
    old.commits(branch.repo, "refs/heads/feat/new", [(T0 + 12 * DAY, {"new.txt": "n"})],
                parent=git(branch.repo, "rev-parse", "main"))  # fmt: skip
    branch.write(T0, {
        at(A, "feature.yaml"): feature((f["feat/a"][2], git(branch.repo, "rev-parse", "feat/new"),
                                        ""), "feat/new", formerly={
                                            "acceptance_merged": f["feat/c"][2]}),
        at(A, "acceptance.yaml"): fragment()})  # fmt: skip
    layout = own(branch, "feat/new")
    assert A in merged_features(layout, branch.repo).unmerged
    found = own_merged_fragments(branch.repo, layout)
    assert found is not None and ROW in "".join(found[0].values())


def test_a_shallow_clone_is_refused_for_the_whole_read(branch: Branch, tmp_path: Path) -> None:
    """Its first commit is no first version, and no last commit before a merge either."""
    from fr.acceptance.fold import FoldHistoryError

    f = branch.facts
    branch.write(T0, {at(A, "feature.yaml"): feature(f["feat/a"], "feat/a"),
                      at(A, "acceptance.yaml"): fragment()})  # fmt: skip
    branch.write(T0 + 20 * DAY, {at(A, "notes.md"): "n\n"})
    cut = git(branch.repo, "rev-parse", "refs/remotes/origin/fr")
    (Path(git(branch.repo, "rev-parse", "--absolute-git-dir")) / "shallow").write_text(f"{cut}\n")
    from fr.placement import refhistory

    refhistory.clear()
    with pytest.raises(FoldHistoryError, match=r"shallow.*git fetch --unshallow.*fetch-depth: 0"):
        branch.fold()
