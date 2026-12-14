"""What every `Layout` promises, whatever its directories are called (spec
2026-12-12-fr-branch-layout R13; phase 2 review p2-r8).

No test here names a directory. `LAYOUTS` holds one builder per implementation: a new one is
added there and must pass every test as it is. What each layout's paths ARE is pinned in its
own file (`test_clean_layout.py`; `test_layout.py` for the `repo` placement, whose one layout
has no features and is under no contract here).
"""

from __future__ import annotations

import inspect
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import get_protocol_members

import pytest
from fr.artifacts import paths
from fr.artifacts.clean_layout import CleanTree, clean_over
from fr.artifacts.layout import Layout, feature_named

A, B = "a" * 40, "b" * 40
Make = Callable[[Path, str, str | None], Layout]


@dataclass(frozen=True)
class Impl:
    """What differs between layouts, and nothing else: how one is built, what an artifact is
    called in it, and what it has no use for. The tests below assert the same of each."""

    make: Make
    named: Callable[[str], list[tuple[str, str]]]
    """The (kind, name) of one of every kind a feature holds, given the feature's id."""
    after: Callable[[str], list[tuple[str, str]]]
    """The same, for what is recorded after the merge."""
    held: Callable[[str], list[tuple[str, str]]]
    """What a test writes and lists again."""
    tree: Callable[[str], CleanTree]
    """The names of the same layout in the tree of the placement's ref."""


def _clean_named(fid: str) -> list[tuple[str, str]]:
    """In the clean layout the feature's id carries every name: an id is the feature's, a
    plan's is `<id>--<plan>`, and the first run is the feature's own id."""
    return [
        ("spec", fid),
        ("plan", f"{fid}--a"),
        ("run", fid),
        ("records", fid),
        ("journal-specs", fid),
        ("journal-plans", f"{fid}--a"),
        ("journal-debug", f"{fid}--a"),
        ("change", fid),
        ("usage", fid),
        ("acceptance-fragment", fid),
        ("shape", fid),
        ("pr-body", fid),
        ("heads", fid),
    ]


def _clean_over(root: Path, placement: str, own: str | None) -> Layout:
    return clean_over(root, placement, own, month=lambda: "2026-12")


IMPLS: dict[str, Impl] = {
    "clean": Impl(
        _clean_over,
        _clean_named,
        lambda fid: [("gate-passes", ""), ("acceptance-fragment", fid), ("journal-specs", fid)],
        lambda fid: [
            ("spec", fid), ("run", fid), ("journal-plans", f"{fid}--a"),
            ("acceptance-fragment", fid), ("usage", fid),
        ],
        CleanTree,
    ),
}  # fmt: skip
LAYOUTS: dict[str, Make] = {name: impl.make for name, impl in IMPLS.items()}
OUTSIDE = (paths.QUIET, paths.STEALTH)


@pytest.fixture(params=[(n, p) for n in LAYOUTS for p in OUTSIDE], ids=lambda p: "-".join(p))
def case(request: pytest.FixtureRequest) -> tuple[str, str]:
    """(which layout, under which placement): one fixture, so `impl` and `layout` agree."""
    return request.param


@pytest.fixture
def impl(case: tuple[str, str]) -> Impl:
    return IMPLS[case[0]]


@pytest.fixture
def layout(case: tuple[str, str], tmp_path: Path) -> Layout:
    """Two claimed features, the first this checkout's own, and one link out."""
    name, placement = case
    made = LAYOUTS[name](tmp_path / "top", placement, None)
    own = made.feature_for_branch("feat/x")
    for branch in ("feat/x", "fix/y"):
        made.bookkeeping(made.feature_for_branch(branch)).claim(branch, A)
    (tmp_path / "elsewhere").mkdir()
    link = made.emitted("", feature=own).parent / "feat__link"
    link.symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    return LAYOUTS[name](tmp_path / "top", placement, own)


def test_every_path_says_what_it_is_and_whose(layout: Layout, impl: Impl) -> None:
    for feature in layout.features():
        for kind, name in impl.named(feature.id):
            path = layout.path(kind, name, feature=feature.id)
            assert layout.id_of(path) == (kind, name)
            assert layout.id_of(layout.name_of(path)) == (kind, name)
            assert layout.id_of(layout.rel(kind, name)) == (kind, name)
            home = layout.home_of(path)
            assert home is not None and (home.feature, home.after_merge) == (feature.id, False)
            assert layout.emitted(layout.rel(kind, name), feature=feature.id) == path
            assert layout.path_in(feature.root, kind, name) == path
            assert path.resolve().is_relative_to(layout.features_dir.resolve())


def test_no_two_artifacts_share_a_path(layout: Layout, impl: Impl) -> None:
    every = [
        layout.path(kind, name, feature=f.id)
        for f in layout.features()
        for kind, name in impl.named(f.id)
    ]
    assert len(set(every)) == len(every)


def test_the_own_feature_is_the_default(layout: Layout, impl: Impl) -> None:
    assert layout.own == layout.feature_for_branch("feat/x")
    assert layout.own is not None and layout.own_parts == (layout.own,)
    name = dict(impl.named(layout.own))["plan"]
    assert layout.path("plan", name) == layout.path("plan", name, feature=layout.own)


def test_the_features_by_id_branch_and_base(layout: Layout) -> None:
    found = {f.id: (f.branch, f.base, list(f.heads)) for f in layout.features()}
    assert found == {
        layout.feature_of_branch("feat/x"): ("feat/x", A, []),
        layout.feature_of_branch("fix/y"): ("fix/y", A, []),
    }
    assert [f.id for f in layout.features()] == sorted(found)


def test_a_feature_is_named_by_its_id(layout: Layout) -> None:
    for feature in layout.features():
        assert feature_named(layout, feature.id) == feature.id
    assert feature_named(layout, "feat/none") is None


def test_a_link_out_is_no_feature_and_is_named(layout: Layout) -> None:
    linked = layout.linked_out()
    assert len(linked) == 1 and not set(linked) & {f.id for f in layout.features()}
    assert all(p.is_symlink() for p in linked.values())


def test_bookkeeping_is_recorded_per_feature(layout: Layout) -> None:
    own = layout.own or ""
    layout.bookkeeping(own).add_head(B)
    heads = {f.id: list(f.heads) for f in layout.features()}
    assert heads.pop(own) == [B]
    assert list(heads.values()) == [[]]


def test_what_is_recorded_after_a_merge_is_that_features(layout: Layout, impl: Impl) -> None:
    own = layout.own or ""
    for kind, name in impl.after(own):
        where = layout.after_merge(own, kind, name)
        home = layout.home_of(where)
        assert home is not None and (home.feature, home.after_merge) == (own, True)
        assert layout.id_of(where) == (kind, name)
        assert where.is_relative_to(layout.record_dir(own))
    assert layout.after_merge(own, "merged") == layout.bookkeeping(own).merge_records


def test_what_is_held_is_what_was_written(layout: Layout, impl: Impl) -> None:
    for kind, name in impl.held(layout.own or ""):
        path = layout.path(kind, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x\n")
        assert layout.held(kind) == {name: path}, kind


def test_an_artifact_is_found_by_its_name_in_any_feature(layout: Layout, impl: Impl) -> None:
    other = layout.feature_of_branch("fix/y") or ""
    for kind, name in impl.held(other):
        path = layout.path(kind, name, feature=other)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x\n")
        assert layout.find(kind, name) == (layout.emitted("", feature=other), path), kind
        assert name in layout.known_as(kind, name), kind
    assert layout.find("plan", "2026-11-01-nowhere") is None


def test_a_journal_is_remembered_at_no_other_place_until_its_plan_is_renamed(
    impl: Impl, layout: Layout
) -> None:
    name = dict(impl.named(layout.own or ""))["plan"]
    layout.path("plan", name).mkdir(parents=True)
    assert list(layout.renamed_from("journal-plans", name)) == []


@pytest.mark.parametrize(
    "module",
    [
        "fr.settings", "fr.artifacts.paths", "fr.artifacts.layout", "fr.artifacts.emitted",
        "fr.config.space", "fr.placement.modes", "fr.placement.claim", "fr.placement.frozen",
        "fr.placement.old_layout", "fr.placement.own", "fr.placement.view",
    ],
)  # fmt: skip
def test_each_module_of_the_layout_can_be_the_first_one_imported(module: str) -> None:
    """They need each other, and which comes first is whoever starts: a cycle that one entry
    hides fails another."""
    done = subprocess.run([sys.executable, "-P", "-c", f"import {module}"], capture_output=True)
    assert done.returncode == 0, done.stderr.decode()


def test_an_epic_belongs_to_no_feature(layout: Layout) -> None:
    path = layout.path("epic", "a")
    assert path.is_relative_to(layout.epic_root)
    assert layout.id_of(path) == ("epic", "a")
    assert layout.home_of(path) is None


def test_a_message_names_a_feature_and_a_file_of_it(layout: Layout) -> None:
    own = layout.own or ""
    shown = layout.shown(own, "x.yaml")
    assert layout.name_of(layout.emitted("", feature=own)) in shown and "x.yaml" in shown
    assert layout.shown(own, "x.yaml") != layout.shown(own, "x.yaml", recorded=True)
    assert layout.slug_of_branch("feat/a-b") == "feat__a-b"


def test_the_tree_of_the_ref_names_what_the_checkout_holds(layout: Layout, impl: Impl) -> None:
    """A reader of git objects and a reader of the checkout agree on every name."""
    tree = impl.tree(layout.placement)
    for feature in layout.features():
        named = dict(impl.named(feature.id))["acceptance-fragment"]
        path = layout.path("acceptance-fragment", named, feature=feature.id)
        name = path.relative_to(layout.root).as_posix()
        assert tree.holds(name) and not tree.recorded_after_merge(name)
        assert any(name.startswith(f"{place}/") for place in tree.places)
        assert tree.artifact_of(name) == ("acceptance-fragment", named)
        records = layout.bookkeeping(feature.id).merge_records.relative_to(layout.root)
        assert tree.merge_records(tree.feature(feature.id)) == records.as_posix()
        late = layout.after_merge(feature.id, "acceptance-fragment", named)
        late_name = late.relative_to(layout.root).as_posix()
        assert tree.recorded_after_merge(late_name)
        assert tree.artifact_of(late_name) == ("acceptance-fragment", named)


def test_a_new_artifacts_name_is_the_one_its_path_has(layout: Layout) -> None:
    own = layout.own or ""
    assert not layout.archives  # what is done stays where it is
    assert layout.start() == own
    plan = layout.new_name("plan", "spare")
    assert layout.id_of(layout.path("plan", plan)) == ("plan", plan) and plan != "spare"
    assert layout.new_name("plan", plan) == plan


def test_a_journal_is_its_own_file_and_what_was_recorded_after_the_merge(
    layout: Layout, impl: Impl
) -> None:
    for kind in ("journal-specs", "journal-plans"):
        name = dict(impl.named(layout.own or ""))[kind]
        own, after = layout.journal_parts(kind, name)
        assert own == layout.path(kind, name)
        assert after == layout.after_merge(layout.own or "", kind, name)


READ_FROM_A_REF = {
    "placement", "root", "owner_of_row", "frozen_commits", "frozen_commit",
    "files", "recorded", "holders", "every", "rows_merged", "as_merged", "versions",
}  # fmt: skip
"""Members that need a placement with history; `test_layout.py` tests them on a real one."""


def test_every_member_is_under_this_contract() -> None:
    source = inspect.getsource(inspect.getmodule(test_every_member_is_under_this_contract))  # type: ignore[arg-type]
    missing = {
        m
        for m in get_protocol_members(Layout) - READ_FROM_A_REF
        if f"layout.{m}" not in source and f"made.{m}" not in source
    }
    assert not missing, f"add a test of {sorted(missing)} to this file"
