"""A run cursor is found by a name, and its `run:` field must be a name of that same file
(#2046, Part of #1934).

The layout, not the cursor, names the file: under the clean layout a cursor is served by its
feature's listed name, and a converted one also by the id it had before (`formerly.runs`). A
`run:` field that names ANOTHER run (the placement branch is unreviewed; origin/fr has one such
cursor, #2045) is no id of this file. `every_cursor` already reads it so
(`fr.artifacts.layout.names_run`); `find_run` and the isolation preserve's run listing took the
field unchecked, so `fr gate pass --run <x>` read x's cursor as the sibling's run, and a teardown
refusal named the sibling's run as the one this branch holds.

The branch is written in the old layout and converted by `fr.placement.convert.build`, as in
`test_closeout_converted`.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.layout import layout_for
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.isolation import preserve
from fr.run.cursors import RunLookupError, RunNotFoundError, every_cursor, find_run

from tests.unit.old_branch import git
from tests.unit.test_closeout_converted import (
    PLAN,
    PLAN_Y,
    RUN,
    RUN_Y,
    _converted_product,
    _feature_id,
    _fresh,
    _home,
)

__all__ = ["_fresh", "_home"]


def test_a_converted_cursor_is_found_by_its_old_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control: a converted cursor whose `run:` is its own old id is found by that id."""
    repo = _converted_product(tmp_path, monkeypatch)

    assert find_run(repo, RUN).run == RUN
    assert find_run(repo, RUN_Y).run == RUN_Y


def test_find_run_refuses_a_cursor_whose_run_names_another_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """x's cursor carries `run: <y's id>`. Asked for x's run, `find_run` does not hand back a
    state that calls itself y's run: it refuses, naming both, and the refusal is not "absent"
    (which `fr gate pass` would answer from another feature)."""
    repo = _converted_product(tmp_path, monkeypatch, x_run=RUN_Y)

    with pytest.raises(RunLookupError) as caught:
        find_run(repo, RUN)
    assert not isinstance(caught.value, RunNotFoundError)
    assert RUN in str(caught.value) and RUN_Y in str(caught.value)
    assert find_run(repo, RUN_Y).run == RUN_Y  # y's own cursor is still y's run


def test_every_cursor_and_find_run_agree_on_a_misnamed_cursor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`every_cursor` already gives x's cursor no id but a name of its own file: y's id is
    answered by y's cursor alone."""
    repo = _converted_product(tmp_path, monkeypatch, x_run=RUN_Y)

    ids = [run for _, run, _ in every_cursor(repo)]
    assert ids.count(RUN_Y) == 1, ids


def test_the_preserve_listing_names_no_other_run_for_a_misnamed_cursor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On x's branch, the runs the isolation teardown names come from x's own feature. x's
    cursor carries y's id: the listing names it by its own file's name, never as y's run."""
    repo = _converted_product(tmp_path, monkeypatch, x_run=RUN_Y)
    git(repo, "checkout", "-q", "-b", "feat/x")
    layout = layout_for(repo, read_only=True)

    runs = preserve._feature_runs(layout, _feature_id(repo), "feat/x")

    assert len(runs) == 1, runs
    assert runs[0].id != RUN_Y, runs
    assert "holds run " + RUN_Y not in preserve.runs_line(runs)


def test_the_preserve_listing_keeps_a_converted_cursors_old_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control: a converted cursor's own old id is its id in the listing."""
    repo = _converted_product(tmp_path, monkeypatch)
    git(repo, "checkout", "-q", "-b", "feat/x")
    layout = layout_for(repo, read_only=True)

    (run,) = preserve._feature_runs(layout, _feature_id(repo), "feat/x")

    assert run.id == RUN


def test_the_repo_layouts_listing_names_a_cursor_by_its_file(tmp_path: Path) -> None:
    """Under `repo` a cursor's only name is its file's: `b.yaml` carrying `run: a` is listed as
    `b`, never as run `a`."""
    runs_dir = tmp_path / ARTIFACT_ROOT / "runs"
    runs_dir.mkdir(parents=True)
    cursor = (
        "workflow: fr-debugging@1\nbranch: fix/b\ncursor: debug\n"
        "steps:\n  debug: {state: running}\n"
    )
    (runs_dir / "b.yaml").write_text(f"run: a\n{cursor}")
    (runs_dir / "c.yaml").write_text(f"run: c\n{cursor}")

    assert sorted(r.id for r in preserve.branch_runs(tmp_path, "fix/b")) == ["b", "c"]


def test_the_quiet_gate_lookup_refuses_a_cursor_whose_run_names_another_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Under quiet, `fr ops gate` and `fr tester gate` find a run through
    `fr.ops.placement.locate_run`, not `find_run`. Asked for x's run, it must not hand back x's
    cursor as y's run (t8's review of #2053): it refuses, naming the file as the placement branch
    has it, and the refusal is not "absent"."""
    from fr.ops.placement import locate_run
    from fr.placement import quiet

    repo = _converted_product(tmp_path, monkeypatch, x_run=RUN_Y)
    quiet.ensure_worktree(repo)

    with pytest.raises(RunLookupError) as caught:
        locate_run(repo, RUN, None)
    assert not isinstance(caught.value, RunNotFoundError)
    said = str(caught.value)
    assert RUN in said and RUN_Y in said, said
    assert "features/" in said and "/runs/" in said, said
    assert locate_run(repo, RUN_Y, None).state.run == RUN_Y


def test_the_quiet_gate_lookup_finds_an_honest_converted_cursor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control: a converted cursor whose `run:` is its own old id is found by that id."""
    from fr.ops.placement import locate_run
    from fr.placement import quiet

    repo = _converted_product(tmp_path, monkeypatch)
    quiet.ensure_worktree(repo)

    assert locate_run(repo, RUN, None).state.run == RUN


def test_find_runs_refusal_names_the_file_as_the_placement_branch_has_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """t8's review, item 4: the refusal names `features/<YYYY-MM>/<name>/runs/.../run.yaml`,
    never a temporary snapshot directory the reader built."""
    repo = _converted_product(tmp_path, monkeypatch, x_run=RUN_Y)

    with pytest.raises(RunLookupError) as caught:
        find_run(repo, RUN)
    said = str(caught.value)
    assert "(features/" in said, said
    assert "fr-artifacts-" not in said and str(tmp_path) not in said, said


def test_the_triage_ledger_reads_a_misnamed_cursor_under_its_own_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#2052 (high): the wave driver's ledger reads every cursor at a ref. x's cursor carries
    y's id; read, it is x's run by the name the layout gives it, so y's id names y's cursor
    alone."""
    from fr.triage import ledger
    from fr.triage.gitseam import Checkout

    repo = _converted_product(tmp_path, monkeypatch, x_run=RUN_Y)

    docs = [doc for _, doc in ledger.read_cursors(Checkout(repo), "origin/main")]
    runs = [doc["run"] for doc in docs if isinstance(doc, dict)]
    assert runs.count(RUN_Y) == 1, runs
    x_doc = next(d for d in docs if isinstance(d, dict) and d["branch"] == "feat/x")
    assert x_doc["run"] != RUN_Y, x_doc
    (y_doc,) = [d for d in docs if isinstance(d, dict) and d["branch"] == "feat/y"]
    assert y_doc["run"] == RUN_Y


def test_the_tester_auto_pass_refuses_two_features_one_branch_one_borrowed_run_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#2052 (high), the hopper shape: two features' cursors name ONE branch, and one carries
    the other's run id. The auto-pass read (now `landed_run`, over the cursors at the landing)
    deduped them by that raw id into one run and read whichever came last; it must see two runs
    and tell neither."""
    from fr.triage import ledger
    from fr.triage.baseline import Cannot, landed_run
    from fr.triage.gitseam import Checkout

    repo = _converted_product(tmp_path, monkeypatch, x_run=RUN_Y)
    read = ledger.read_cursors(Checkout(repo), "origin/main")
    one_branch = [  # y's cursor as if its feature named x's branch, as the hopper pair do
        (text, {**doc, "branch": "feat/x"}) if isinstance(doc, dict) else (text, doc)
        for text, doc in read
    ]

    got = landed_run([doc for _, doc in one_branch], "feat/x", "t/t", 7)

    assert isinstance(got, Cannot) and "more than one run" in got.why, got
    assert len(got.runs) == 2 and RUN_Y in got.runs, got


def test_the_wave_driver_reads_a_misnamed_cursor_under_its_own_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#2052 (medium): the run the wave driver names in a Need (`fr ops gate --run <id>`) is
    found by `_run_found`. For x's branch it is x's run by the layout's name, never y's id."""
    from fr.placement.view import placement_view
    from fr.triage.wave_driver_items import _run_found

    repo = _converted_product(tmp_path, monkeypatch, x_run=RUN_Y)
    view = placement_view(repo)

    found, why = _run_found(lambda: view, "feat/x")
    assert why is None and found is not None, (found, why)
    assert found[0] != RUN_Y, found
    assert _run_found(lambda: view, "feat/y")[0] == (RUN_Y, PLAN_Y)


class _TwoFeaturesOneBranch:
    """A view whose two features each hold a cursor naming branch `b`, and whose layout cannot
    tell which feature `b` has (a `feature.yaml` that cannot be read may be its)."""

    def readable(self, kind: str) -> dict[str, dict[str, str]]:
        cursor = "workflow: fr-goal@1\nbranch: b\nsteps: {}\n"
        return {"fa": {"ra.yaml": f"run: ra\n{cursor}"}, "fb": {"rb.yaml": f"run: ra\n{cursor}"}}

    def names_run(self, served: str, field: object, *, feature: str, commit: object = None) -> bool:
        return field == served

    def feature_of(self, branch: str, *, commit: object = None) -> str | None:
        from fr.settings import SettingsError

        raise SettingsError("which feature 'b' has cannot be told: features/2026-12/b/feature.yaml")


def test_the_wave_driver_refuses_two_features_naming_one_branch() -> None:
    """#2052 (medium), narrowed by #2055: two features' cursors name one branch (the hopper
    pair) and the layout's own rule cannot tell which feature the branch has. The driver says
    why and what to fix, which the pass shows as a Need. (When the rule can tell, the branch's
    feature is read: `test_run_name_followups`.)"""
    from fr.triage.wave_driver_items import _run_found

    found, why = _run_found(lambda: _TwoFeaturesOneBranch(), "b")  # type: ignore[arg-type,return-value]

    assert found is None, found
    assert why is not None and "feature.yaml" in why and "fr validate artifacts" in why, why


def test_the_archive_names_a_plans_misnamed_run_by_its_own_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#2052 (low/medium): `fr archive` and `fr run adopt` ask which run emitted a plan
    (`find_run_for_plan`). x's cursor emitted x's plan and carries y's id: the answer is x's run
    by the layout's name, never y's id (the archive would move and name the wrong run)."""
    from fr.archive import find_run_for_plan

    repo = _converted_product(tmp_path, monkeypatch, x_run=RUN_Y)
    plan = Path(ARTIFACT_ROOT) / "plans" / PLAN

    assert find_run_for_plan(repo, plan, branch="feat/x") not in (None, RUN_Y)
    assert find_run_for_plan(repo, Path(ARTIFACT_ROOT) / "plans" / PLAN_Y, branch="feat/y") == RUN_Y


def test_the_archive_keeps_an_honest_converted_runs_old_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control: a converted cursor whose `run:` is its old id is answered by that id."""
    from fr.archive import find_run_for_plan

    repo = _converted_product(tmp_path, monkeypatch)

    assert find_run_for_plan(repo, Path(ARTIFACT_ROOT) / "plans" / PLAN, branch="feat/x") == RUN
