"""Which gate holds a row, over a branch in the clean layout: the runs that delivered its spec
wherever they are, the names the spec had when its feature merged, and the merge its rows stand
at as the conversion wrote it (spec 2026-12-12-fr-branch-layout R20, R24, §E). No later edit of
the placement branch changes one of these answers silently."""

from __future__ import annotations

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
from tests.unit.test_placement_merged import FakeForge, _home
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
    assert "gate:devops-passed" in branch.said()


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
    branch.labels["feat/c"] = ("gate:devops-passed",)
    assert branch.status() == "walk-owed"
    assert "cannot be told" in branch.said() and A in branch.said()


def test_a_name_two_features_claim_is_an_unknown_gate(branch: Branch) -> None:
    gated_apart(branch)
    branch.write(T0 + 1, {
        at(B, "feature.yaml"): feature(branch.facts["feat/b"], "feat/b",
                                       formerly={"spec": OLD_SPEC}),
        at(B, "spec.md"): GATED,
    })  # fmt: skip
    branch.labels["feat/c"] = ("gate:devops-passed",)
    assert branch.status() == "walk-owed"
    assert A in branch.said() and B in branch.said()


def test_an_id_another_feature_claims_breaks_no_read(branch: Branch) -> None:
    """The claim is somebody's push: it makes one gate unknown, never the whole fold fail."""
    gated_apart(branch)
    branch.write(T0 + 21 * DAY, {
        at(B, "feature.yaml"): feature(branch.facts["feat/b"], "feat/b", formerly={"spec": C})
    })  # fmt: skip
    branch.labels["feat/c"] = ("gate:devops-passed",)
    assert branch.status() == "walk-owed"


def test_names_that_cannot_be_read_are_unknown_never_none(branch: Branch) -> None:
    gated_apart(branch)
    layout = branch.layout()
    facts = layout.as_merged(merged_features(layout, branch.repo))
    assert facts.names(A, A) == {A, OLD_SPEC}
    with pytest.raises(RowUnknownError):
        facts.names("2026-12-ghost", "2026-12-ghost")
