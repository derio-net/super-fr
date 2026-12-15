"""The names of one conversion given to the next, of nearly the same tree (spec
2026-12-12-fr-branch-layout R20)."""

from __future__ import annotations

from fr.artifacts.paths import ARTIFACT_ROOT as FR
from fr.placement.join import Joined, OldTree, join
from fr.placement.pins import Pin, match, pins_of

from tests.unit.test_placement_join import SHA, T0, Tree, cursor, meta, placed, plan, rows, spec

ACC = "docs/acceptance/features"


def again(first: Tree, second: Tree) -> tuple[Joined, Joined]:
    """(the conversion of *first*, that of *second* with its names)."""
    made = first.join()
    tree = OldTree(tuple(second.dirs.values()), tuple(second.files), second.default)
    return made, join(tree, pins_of({f.id: f.file for f in made.features}))


def named(joined: Joined) -> dict[str, str]:
    """Anchor (the first old directory) -> id."""
    return {f.file.formerly.features[0]: f.id for f in joined.features if f.file.formerly}


def merged_b(tree: Tree) -> Tree:
    """A merged feature with rows, no run, and a name that others want."""
    return tree.directory("feat__b", "feat/b", {spec("2026-12-01-b"): "s",
                                                f"{ACC}/2026-12-01-b.yaml": rows("r")},
                          merged=SHA["a"])  # fmt: skip


def test_one_more_run_takes_no_name_from_a_feature_that_had_it() -> None:
    more = merged_b(Tree()).directory(
        "fix__b", "fix/b", {f"{FR}/runs/2026-12-20-fix-b.yaml": cursor("fix/b")}
    )
    assert named(more.join()) == {"feat__b": "2026-12-b-2", "fix__b": "2026-12-b"}
    was, now = again(merged_b(Tree()), more)
    assert named(now) == {**named(was), "fix__b": "2026-12-b-2"}


def test_a_branch_that_starts_its_run_keeps_its_name_and_month() -> None:
    first = Tree().directory("feat__b", "feat/b", {})
    was, now = again(first, Tree().directory("feat__b", "feat/b", {
        f"{FR}/runs/2027-01-20-feat-b.yaml": cursor("feat/b")}))  # fmt: skip
    assert named(was) == named(now) == {"feat__b": "2026-11-b"}


def test_the_features_of_one_directory_are_told_apart_by_what_they_are_made_of() -> None:
    def two(*extra: str) -> Tree:
        files = {spec(s): s for s in ("2026-12-02-one", "2026-12-03-two", *extra)}
        return Tree().directory("moved__s", None, files, base=None, heads=())

    was, now = again(two(), two("2026-12-01-zero"))
    old = {p: f.id for f in was.features for p in placed(f)}
    new = {p: f.id for f in now.features for p in placed(f)}
    assert new == {**old, spec("2026-12-01-zero"): "2026-12-zero"}


def test_a_feature_whose_spec_went_gives_its_name_to_no_other_of_the_directory() -> None:
    first = Tree().directory("moved__s", None, {spec("2026-12-02-one"): "1"})
    was, now = again(first, Tree().directory("moved__s", None, {spec("2026-12-02-one-"): "2"}))
    assert {f.id for f in was.features}.isdisjoint(f.id for f in now.features)


def test_a_run_that_was_not_there_takes_neither_spec_nor_plan_from_a_merged_feature() -> None:
    slug, name = "2026-12-02-s", "2026-12-02-p"

    def tree() -> Tree:
        return Tree().directory("moved__s", "moved/s", {
            spec(slug): "s", f"{ACC}/{slug}.yaml": rows("r"),
            f"{plan(name)}/_meta.yaml": meta(slug)}, merged=SHA["a"])  # fmt: skip

    more = tree().directory("feat__n", "feat/n", {
        f"{FR}/runs/2026-12-09-feat-n.yaml":
            cursor("feat/n", spec=spec(slug), plan=plan(name))})  # fmt: skip
    was, now = again(tree(), more)
    (old,) = was.features
    kept = next(f for f in now.features if f.id == old.id)
    assert placed(kept) == placed(old) and kept.file == old.file
    other = next(f for f in now.features if f.id != old.id)
    assert (other.file.branch, other.file.spec) == ("feat/n", old.id)


def test_the_folders_of_runs_plans_and_debug_journals_stay() -> None:
    def tree(*months: str) -> Tree:
        files = {}
        for m in months:
            files |= {
                f"{FR}/runs/2026-12-{m}-feat-x-again.yaml":
                    cursor("feat/x", started=f"2026-12-{m}", plan=plan(f"2026-12-{m}-p")),
                f"{plan(f'2026-12-{m}-p')}/_meta.yaml": meta(None),
                f"{FR}/journals/debug/2026-12-{m}-d.md": "d",
            }  # fmt: skip
        return Tree().directory("feat__x", "feat/x", files)

    was, now = again(tree("09"), tree("09", "02"))
    old, new = (j.features[0].file.formerly for j in (was, now))
    assert old is not None and new is not None
    for kept, more in ((old.runs, new.runs), (old.plans, new.plans), (old.debug, new.debug)):
        assert kept.items() <= more.items() and len(more) == 2


def test_a_debug_journal_that_is_a_feature_alone_keeps_its_name() -> None:
    def tree(*branches: str) -> Tree:
        out = Tree().directory("moved__d", None, {f"{FR}/journals/debug/2026-12-01-d.md": "d"})
        for b in branches:
            out.directory(b.replace("/", "__"), b, {f"{FR}/runs/2026-12-02-x.yaml": cursor(b)})
        return out

    was, now = again(tree(), tree("feat/d-2"))
    assert named(was)["moved__d"] == named(now)["moved__d"] == "2026-12-d"


def test_a_conversion_with_no_names_given_is_as_ever() -> None:
    tree = merged_b(Tree())
    assert join(OldTree(tuple(tree.dirs.values()), tuple(tree.files), "main"), ()) == tree.join()
    assert T0 == tree.dirs["feat__b"].frozen_at


def test_the_same_directory_counts_before_what_is_shared_and_then_the_most_does() -> None:
    spec_, run, plan_ = ("spec", "s"), ("run", "r"), ("plan", "p")
    here = Pin("2026-12-here", ("feat__a",), frozenset({spec_}))
    there = Pin("2026-12-there", ("feat__b",), frozenset({spec_, run, plan_}))
    less = Pin("2026-12-a-less", ("feat__b",), frozenset({run}))
    every = frozenset({spec_, run, plan_})
    assert match([(0, "feat__a", every)], [there, here]) == {0: here}
    assert match([(0, "feat__b", every)], [less, there]) == {0: there}
    assert match([(0, "feat__b", every), (1, "feat__b", frozenset({run}))], [less, there]) == {
        0: there, 1: less}  # fmt: skip
    assert match([(0, "feat__a", frozenset({("path", "x")}))], [here, there]) == {}
