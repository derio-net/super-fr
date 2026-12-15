"""The names and ids of the clean layout (spec 2026-12-12-fr-branch-layout R2, R10).

Table-driven: each row is a literal, so the rule is written out where a reader sees it.
"""

from __future__ import annotations

import pytest
from fr.acceptance.logical import _SLUG_RE
from fr.artifacts import paths
from fr.artifacts.clean_names import (
    NamingError,
    check_plan_name,
    choose_name,
    name_of_branch,
    new_feature_id,
    normalise_id,
    run_id,
)
from fr.journal.model import IMPORTED_RE
from fr.run.model import RUN_ID_RE

ROOT = paths.ARTIFACT_ROOT


@pytest.mark.parametrize(
    ("branch", "name"),
    [
        ("feat/quiet-cutover", "quiet-cutover"),
        ("fix/a-b", "a-b"),
        ("chore/x", "x"),
        ("docs/x", "x"),
        ("refactor/x", "x"),
        ("test/x", "x"),
        ("perf/x", "x"),
        ("ci/x", "x"),
        ("build/x", "x"),
        ("release/1.0", "release-1.0"),  # a prefix outside the list stays in the name
        ("feat/a/b", "a-b"),
        ("feat/a!b+c#d", "a-b-c-d"),  # an unsafe run becomes one `-`
        ("feat/a---b", "a-b"),  # `--` is the id's own separator: a name never holds it
        ("feat/a--run-2", "a-run-2"),
        ("feat/Ünïcode", "n-code"),
        ("feat/x-", "x"),
        ("feat/_x", "x"),
        ("topic", "topic"),  # no type segment, no slash
        ("feat", "feat"),  # a branch that is only a type segment keeps it
    ],
)
def test_a_branch_gives_its_name(branch: str, name: str) -> None:
    assert name_of_branch(branch) == name


def test_a_fork_gives_its_owner_first() -> None:
    assert name_of_branch("fix-x", fork="alice") == "alice-fix-x"
    assert name_of_branch("fix/x", fork="alice") == "alice-x"


@pytest.mark.parametrize("branch", ["feat/---", "feat/", "", "feat/..", "/x"])
def test_a_branch_with_no_name_is_refused(branch: str) -> None:
    with pytest.raises(NamingError):
        name_of_branch(branch)


def test_an_id_is_the_month_and_the_name() -> None:
    assert new_feature_id("2026-12", "quiet-cutover") == "2026-12-quiet-cutover"
    with pytest.raises(NamingError):
        new_feature_id("2026-13", "x")
    with pytest.raises(NamingError):
        new_feature_id("2026-1", "x")


@pytest.mark.parametrize(
    ("taken", "old", "name"),
    [
        (set(), set(), "x"),
        ({"2026-12-x"}, set(), "x-2"),
        ({"2026-12-x", "2026-12-x-2"}, set(), "x-3"),
        (set(), {"2026-12-x"}, "x-2"),  # the id would equal an old id (R9)
        ({"2026-12-x-2"}, {"2026-12-x"}, "x-3"),
        ({"2026-11-x"}, set(), "x"),  # another month is another name
    ],
)
def test_the_first_free_name_is_taken(taken: set[str], old: set[str], name: str) -> None:
    assert choose_name("feat/x", "2026-12", taken=taken, formerly=old) == name


def test_a_fork_is_named_from_its_owner() -> None:
    chosen = choose_name(
        "fix-x", "2026-12", taken={"2026-12-alice-fix-x"}, formerly=set(), fork="alice"
    )
    assert chosen == "alice-fix-x-2"


def test_a_second_run_adds_run_n_and_the_first_is_the_feature() -> None:
    assert run_id("2026-12-x", 1) == "2026-12-x"
    assert run_id("2026-12-x", 2) == "2026-12-x--run-2"
    assert run_id("2026-12-x", 10) == "2026-12-x--run-10"
    with pytest.raises(NamingError):
        run_id("2026-12-x", 0)


@pytest.mark.parametrize("name", ["run-2", "run-10", "run-0"])
def test_a_plan_may_not_be_named_for_a_run(name: str) -> None:
    with pytest.raises(NamingError):
        check_plan_name(name)


@pytest.mark.parametrize(
    "name", ["cutover", "run", "run-x", "runs-2", "prerun-2", "a--b", "", "a/b"]
)
def test_any_other_plan_name_is_judged_as_a_segment(name: str) -> None:
    if name in ("a--b", "", "a/b"):
        with pytest.raises(NamingError):
            check_plan_name(name)
    else:
        assert check_plan_name(name) == name


@pytest.mark.parametrize(
    ("given", "id_"),
    [
        ("2026-12/quiet-cutover", "2026-12-quiet-cutover"),
        ("2026-12-quiet-cutover", "2026-12-quiet-cutover"),
        ("2026-12/x--run-2", "2026-12-x--run-2"),
        ("2026-12/x--plan", "2026-12-x--plan"),
        ("feat__x", "feat__x"),  # an old id is left for the index
        (f"{ROOT}/specs/x.md", f"{ROOT}/specs/x.md"),  # so is a path
        ("2026-1/x", "2026-1/x"),
    ],
)
def test_the_slash_form_is_accepted_wherever_an_id_is(given: str, id_: str) -> None:
    assert normalise_id(given) == id_


@pytest.mark.parametrize("branch", ["feat/quiet-cutover", "fix/a-b", "release/1.0", "feat/a!b+c#d"])
def test_every_id_passes_the_grammars_that_already_read_ids(branch: str) -> None:
    fid = new_feature_id("2026-12", name_of_branch(branch))
    for each in (fid, run_id(fid, 1), run_id(fid, 2), f"{fid}--cutover"):
        assert _SLUG_RE.match(each)
        assert RUN_ID_RE.match(each)
        for scope in ("spec", "plan", "debug"):
            assert IMPORTED_RE.match(f"{scope}:{each}#some-entry")
