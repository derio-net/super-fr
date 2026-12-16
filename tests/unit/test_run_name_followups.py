"""The quiet run-name follow-ups to #2053 (#2055, Part of #1934).

1. The wave driver finds a batch's run by the layout's own rule for a branch
   (`feature_of_branch`: the unmerged feature first, then the newest), so a merged feature that
   once named the same branch neither holds the batch's close-out nor drops its run from the
   gate-release map. It refuses only when that rule cannot tell, with a Need naming the fix.
2. The drift planner re-homes a session with the run's checked id, never a cursor's `run:` that
   names another run.
3. `fr run advance x`, where x's cursor says `run: y`, refuses: it never writes x's state over
   y's cursor. Under every placement.
4. The ledger's cursor read keeps an honest converted cursor's old id when two features hold its
   branch.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.feature_kind import FeatureFile, render_feature
from fr.artifacts.paths import KIND_DIRS
from fr.run.model import (
    RunStateError,
    forget_observed_run_states,
    load_run_state,
    read_run_state,
    save_run_state,
)

from tests.unit.clean_product import CleanProduct
from tests.unit.clean_product import clean_quiet as quiet
from tests.unit.settings_repo import git, make_repo
from tests.unit.test_closeout_converted import RUN, RUN_Y, _converted_product, _fresh, _home

__all__ = ["_fresh", "_home", "quiet"]

SHA = "a" * 40


def _cursor(run: str, branch: str) -> str:
    return (
        f"run: {run}\nworkflow: fr-debugging@1\nbranch: {branch}\n"
        "started: '2026-12-01T09:00:00Z'\ncursor: debug\n"
        "steps:\n  debug: {state: running}\n"
    )


def _feature(top: Path, month: str, name: str, branch: str, *, merged: bool) -> Path:
    """A feature directory of *branch* on the placement branch's worktree *top*, merged or not,
    with one run cursor whose `run:` is the id the layout serves it by."""
    directory = top / "features" / month / name
    (directory / "runs" / name).mkdir(parents=True)
    feature = FeatureFile.model_validate({"fr_schema": 1, "branch": branch})
    (directory / "feature.yaml").write_text(render_feature(feature))
    (directory / "runs" / name / "run.yaml").write_text(_cursor(f"{month}-{name}", branch))
    if merged:
        (directory / "after-merge").mkdir()
        (directory / "after-merge" / "merged.yaml").write_text(f"- {{merged: {SHA}}}\n")
    return directory


def _push_fr(top: Path, message: str) -> None:
    git(top, "add", "-A")
    git(top, "commit", "-qm", message)
    git(top, "push", "-q", "origin", "HEAD:fr")


# --- 1. the wave driver reads the branch's feature by the layout's rule ----------------------


def test_the_driver_reads_the_unmerged_feature_of_a_branch_a_merged_one_also_named(
    quiet: CleanProduct,
) -> None:
    """A merged feature named `feat/a` once; a new one names it now. Both hold a cursor naming
    the branch. The batch's run is the unmerged feature's: no Need, no held close-out."""
    from fr.placement.view import placement_view
    from fr.triage.wave_driver_items import _run_found

    top = quiet.space.root
    _feature(top, "2026-10", "a", "feat/a", merged=True)
    _feature(top, "2026-11", "a", "feat/a", merged=False)
    _push_fr(top, "two features of feat/a")

    found, why = _run_found(lambda: placement_view(quiet.root), "feat/a")

    assert why is None, why
    assert found == ("2026-11-a", None)


def test_the_driver_reads_the_newest_when_every_feature_of_the_branch_merged(
    quiet: CleanProduct,
) -> None:
    """Both features merged (the batch's own PR merged): the newest is the branch's, as
    `gated_rows_at` reads it."""
    from fr.placement.view import placement_view
    from fr.triage.wave_driver_items import _run_found

    top = quiet.space.root
    _feature(top, "2026-10", "a", "feat/a", merged=True)
    _feature(top, "2026-11", "a", "feat/a", merged=True)
    _push_fr(top, "two merged features of feat/a")

    found, why = _run_found(lambda: placement_view(quiet.root), "feat/a")

    assert why is None, why
    assert found == ("2026-11-a", None)


def test_the_driver_refuses_only_when_the_layout_cannot_tell_and_names_the_fix(
    quiet: CleanProduct,
) -> None:
    """A merged feature of `feat/a`, and a directory whose `feature.yaml` cannot be read but whose
    name the branch gives: which feature the branch has cannot be told. The Need names the file
    and what to do."""
    from fr.placement.view import placement_view
    from fr.triage.wave_driver_items import _run_found

    top = quiet.space.root
    _feature(top, "2026-10", "a", "feat/a", merged=True)
    broken = _feature(top, "2026-11", "a", "feat/a", merged=False)
    (broken / "feature.yaml").write_text("fr_schema: 1\nbranch: [not, a, branch]\n")
    _push_fr(top, "a feature of feat/a that cannot be read")

    found, why = _run_found(lambda: placement_view(quiet.root), "feat/a")

    assert found is None, found
    assert why is not None
    assert "feature.yaml" in why, why
    assert "fix" in why and "fr validate artifacts" in why, why


class _BranchOf:
    """A view whose two features each hold a cursor naming branch `b`, `fb` being the branch's."""

    def __init__(self, owner: str | None, refuse: str | None = None) -> None:
        self.owner, self.refuse = owner, refuse

    def readable(self, kind: str) -> dict[str, dict[str, str]]:
        cursor = "workflow: fr-goal@1\nbranch: b\nsteps: {}\n"
        return {"fa": {"ra.yaml": f"run: ra\n{cursor}"}, "fb": {"rb.yaml": f"run: rb\n{cursor}"}}

    def names_run(self, served: str, field: object, *, feature: str, commit: object = None) -> bool:
        return field == served

    def feature_of(self, branch: str, *, commit: object = None) -> str | None:
        from fr.settings import SettingsError

        if self.refuse:
            raise SettingsError(self.refuse)
        return self.owner


def test_the_driver_reads_only_the_cursors_of_the_branchs_feature() -> None:
    from fr.triage.wave_driver_items import _run_found

    found, why = _run_found(lambda: _BranchOf("fb"), "b")  # type: ignore[arg-type,return-value]

    assert (found, why) == (("rb", None), None)


def test_the_driver_finds_no_run_when_no_feature_has_the_branch() -> None:
    from fr.triage.wave_driver_items import _run_found

    assert _run_found(lambda: _BranchOf(None), "b") == (None, None)  # type: ignore[arg-type,return-value]


# --- 2. drift re-homes with the checked run id ------------------------------------------------


def test_drift_names_a_misnamed_cursor_by_its_own_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """x's cursor says `run: <y's id>`. The run drift would re-home x's session with (`fr pickup
    --run`) and record the re-home under is x's own, never y's."""
    from fr.placement.view import placement_view
    from fr.triage import drift

    repo = _converted_product(tmp_path, monkeypatch, x_run=RUN_Y)

    got = drift.cursor_for(placement_view(repo), "feat/x")

    assert got is not None
    assert got[0] != RUN_Y, got


def test_drift_keeps_an_honest_converted_cursors_old_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.placement.view import placement_view
    from fr.triage import drift

    repo = _converted_product(tmp_path, monkeypatch)

    got = drift.cursor_for(placement_view(repo), "feat/x")

    assert got is not None and got[0] == RUN, got


def test_drift_under_repo_names_a_cursor_by_its_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.artifacts.view import view_for
    from fr.triage import drift

    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    runs = root / KIND_DIRS["run"]
    runs.mkdir(parents=True)
    (runs / "x.yaml").write_text(_cursor("y", "fix/x"))
    git(root, "add", "-A")
    git(root, "commit", "-qm", "run")
    git(root, "push", "-q", "origin", "main")

    got = drift.cursor_for(view_for(root), "fix/x")

    assert got is not None and got[0] == "x", got


# --- 3. a cursor that names another run is never loaded or saved as it -----------------------


@pytest.fixture
def repo_runs(tmp_path: Path) -> Path:
    runs = tmp_path / KIND_DIRS["run"]
    runs.mkdir(parents=True)
    (runs / "x.yaml").write_text(_cursor("y", "fix/x"))
    (runs / "y.yaml").write_text(_cursor("y", "fix/y"))
    forget_observed_run_states()
    return runs


def test_load_refuses_a_cursor_whose_run_names_another_run_under_repo(repo_runs: Path) -> None:
    """`fr run advance x` loads x's cursor. It says `run: y`: loading it as run x would hand back
    a state that saves to y's cursor. It refuses, naming both."""
    root = repo_runs.parents[len(Path(KIND_DIRS["run"]).parts) - 1]
    before = (repo_runs / "y.yaml").read_text()

    with pytest.raises(RunStateError) as caught:
        load_run_state(root, "x")

    assert "'x'" in str(caught.value) and "'y'" in str(caught.value), caught.value
    assert (repo_runs / "y.yaml").read_text() == before
    assert load_run_state(root, "y").run == "y"  # y's own cursor is still y's run


def test_save_never_writes_a_state_read_from_another_cursor_over_its_run(repo_runs: Path) -> None:
    """A reader that took x's cursor by path (`read_run_state`) holds a state that calls itself
    y. Saving it would overwrite y's cursor, which this command never read: refused, nothing
    written."""
    root = repo_runs.parents[len(Path(KIND_DIRS["run"]).parts) - 1]
    before = (repo_runs / "y.yaml").read_text()
    state = read_run_state(repo_runs / "x.yaml")

    with pytest.raises(RunStateError, match="x.yaml"):
        save_run_state(root, state)

    assert (repo_runs / "y.yaml").read_text() == before


def test_a_run_read_from_its_own_cursor_still_saves(repo_runs: Path) -> None:
    root = repo_runs.parents[len(Path(KIND_DIRS["run"]).parts) - 1]
    state = load_run_state(root, "y")

    assert save_run_state(root, state) == repo_runs / "y.yaml"


def test_load_refuses_a_misnamed_cursor_under_quiet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.placement import quiet as quiet_mod

    repo = _converted_product(tmp_path, monkeypatch, x_run=RUN_Y)
    quiet_mod.ensure_worktree(repo)
    forget_observed_run_states()

    with pytest.raises(RunStateError) as caught:
        load_run_state(repo, RUN)

    assert RUN in str(caught.value) and RUN_Y in str(caught.value), caught.value


def test_load_keeps_an_honest_converted_cursor_under_quiet_and_saves_it_in_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control: a converted cursor whose `run:` is its old id loads by that id and saves
    back to its own file."""
    from fr.placement import quiet as quiet_mod
    from fr.run.model import run_path

    repo = _converted_product(tmp_path, monkeypatch)
    quiet_mod.ensure_worktree(repo)
    forget_observed_run_states()

    state = load_run_state(repo, RUN)

    assert state.run == RUN
    assert save_run_state(repo, state) == run_path(repo, RUN)


# --- 4. the ledger keeps an honest converted cursor's old id ----------------------------------


def test_the_ledger_reads_an_honest_converted_cursor_by_its_old_id_when_two_features_hold_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An older merged feature also named `feat/x`. The branch's feature is still the converted
    one, whose cursor's `run:` is its old id: the ledger reads it under that id, not under the
    name the layout serves the file by."""
    from fr.placement import quiet as quiet_mod
    from fr.placement import refhistory, unconverted
    from fr.triage import ledger
    from fr.triage.gitseam import Checkout

    repo = _converted_product(tmp_path, monkeypatch)
    top = quiet_mod.ensure_worktree(repo)
    _feature(top, "2026-01", "x-old", "feat/x", merged=True)
    _push_fr(top, "an older feature of feat/x")
    refhistory.clear()
    unconverted.clear()

    texts = ledger.read_cursors(Checkout(repo), "origin/main", branch="feat/x")

    runs = [doc["run"] for _, doc in texts if isinstance(doc, dict)]
    assert runs == [RUN], runs


# --- t8's adversarial review of #2063 (findings adv-1 .. adv-5) -------------------------------


def _repo(root: Path, files: dict[str, str]) -> Path:
    runs = root / KIND_DIRS["run"]
    runs.mkdir(parents=True)
    for name, text in files.items():
        (runs / name).write_text(text)
    return root


def test_adv1_a_scan_that_read_both_cursors_still_never_writes_x_over_y(tmp_path: Path) -> None:
    """`fr run claim --open-unit` without `--run` scans every cursor of the branch
    (`runs_on_branch`), so it has read y's cursor too. x's state, which calls itself y, is still
    never saved over y's cursor: it was read from x's file."""
    root = _repo(tmp_path, {"x.yaml": _cursor("y", "fix/x"), "y.yaml": _cursor("y", "fix/y")})
    runs = root / KIND_DIRS["run"]
    forget_observed_run_states()
    states = [read_run_state(p) for p in sorted(runs.glob("*.yaml"))]
    x_state = next(s for s in states if s.branch == "fix/x")

    with pytest.raises(RunStateError, match="x.yaml"):
        save_run_state(root, x_state)

    assert "fix/y" in (runs / "y.yaml").read_text()


def test_adv1_a_state_keeps_where_it_was_read_through_a_copy(tmp_path: Path) -> None:
    """Commands change a cursor by `model_copy`: the copy is still the state read from x."""
    root = _repo(tmp_path, {"x.yaml": _cursor("y", "fix/x"), "y.yaml": _cursor("y", "fix/y")})
    forget_observed_run_states()
    x_state = read_run_state(root / KIND_DIRS["run"] / "x.yaml")
    read_run_state(root / KIND_DIRS["run"] / "y.yaml")

    with pytest.raises(RunStateError):
        save_run_state(root, x_state.model_copy(update={"cursor": "review"}))


def test_adv2_a_read_in_one_repo_never_blocks_a_save_in_another(tmp_path: Path) -> None:
    """Nothing about a read outlives its state: a refused load of x in one repo does not stop
    another repo's y (same run id) from saving, in one process (the long-running driver, a test
    session)."""
    from fr.run.model import parse_run_state

    a = _repo(tmp_path / "a", {"x.yaml": _cursor("y", "fix/x")})
    b = _repo(tmp_path / "b", {"y.yaml": _cursor("y", "fix/y")})
    with pytest.raises(RunStateError):
        load_run_state(a, "x")
    state = parse_run_state((b / KIND_DIRS["run"] / "y.yaml").read_text())

    assert save_run_state(b, state) == b / KIND_DIRS["run"] / "y.yaml"


def test_adv3_a_load_builds_no_second_layout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A converted cursor loaded by its served id has a `run:` (its old id) that differs from
    it: the check reuses the layout that found the file, never a read-only one built per load
    (0.84-1.67 s each under quiet, t8's measure)."""
    from fr.placement import quiet as quiet_mod
    from fr.run import model

    repo = _converted_product(tmp_path, monkeypatch)
    quiet_mod.ensure_worktree(repo)
    served = _served_x(repo)
    real = model.layout_for
    asked: list[bool] = []

    def counting(root: Path, *args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        asked.append(bool(kwargs.get("read_only")))
        return real(root, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(model, "layout_for", counting)
    forget_observed_run_states()

    assert load_run_state(repo, served).run == RUN
    assert asked == [False], asked


def test_adv4_a_layout_refusal_during_the_check_is_a_run_state_error(
    repo_runs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`_load_or_exit` catches `RunStateError` alone: a `SettingsError` (an unfetched or shallow
    clone, `ViewUnreachable`) raised while checking the name comes out as one."""
    from fr.run import cursors
    from fr.settings import SettingsError

    def refusing(*args: object, **kwargs: object) -> None:
        raise SettingsError("origin/fr is not fetched")

    monkeypatch.setattr(cursors, "refuse_misnamed", refusing)
    root = repo_runs.parents[len(Path(KIND_DIRS["run"]).parts) - 1]

    with pytest.raises(RunStateError, match="origin/fr is not fetched"):
        load_run_state(root, "x")


def _served_x(repo: Path) -> str:
    """The name the placement serves feat/x's converted cursor by (not its old id)."""
    from fr.placement.view import placement_view

    view = placement_view(repo)
    fid = view.feature_of("feat/x")
    assert fid is not None
    ((name,),) = [list(view.every("run")[fid])]
    return name.removesuffix(".yaml")


def test_adv5_drift_names_a_misnamed_cursor_by_the_name_it_is_served_by(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.placement.view import placement_view
    from fr.triage import drift

    repo = _converted_product(tmp_path, monkeypatch, x_run=RUN_Y)

    got = drift.cursor_for(placement_view(repo), "feat/x")

    assert got is not None and got[0] == _served_x(repo), got


def test_adv5_an_honest_converted_cursor_loads_by_its_served_id_and_saves_in_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`refuse_misnamed`'s acceptance path: asked by its served id, a cursor whose `run:` is its
    own old id loads as that run and saves back to its own file."""
    from fr.placement import quiet as quiet_mod
    from fr.run.model import run_path

    repo = _converted_product(tmp_path, monkeypatch)
    quiet_mod.ensure_worktree(repo)
    served = _served_x(repo)
    assert served != RUN
    forget_observed_run_states()

    state = load_run_state(repo, served)

    assert state.run == RUN
    assert save_run_state(repo, state) == run_path(repo, served)
