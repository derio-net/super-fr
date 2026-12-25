"""Under quiet, a plan lives in the fr worktree's feature root, but it still belongs to
the product checkout: `Plan.repo_root` is that checkout and `Plan.spec_path` is relative
to the plan's artifact root, the run cursor's convention (live walk of 7.0.0rc4: plan
self-review refused every plan whose rows cite their spec logically, debug journal
2026-11-13-placement-plan-paths)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import KIND_DIRS
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from typer.testing import CliRunner

from tests.unit.settings_repo import feature_id_of, feature_path, git, make_repo, plant
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

SPEC = feature_id_of("q")
PLAN = f"{SPEC}--q"
SPEC_TEXT = """# Q

## Requirements

R1. The tool says hello.

## Test Plan

- unit: hello is printed.

## Verification

strategy: none
- q-hello: none — proven by its unit test
"""
PHASES = [
    {
        "number": 1,
        "title": "Hello",
        "tag": "agentic",
        "tier": "mechanical",
        "acceptance": ["q-hello"],
        "tasks": [
            {"number": 1, "title": "say hello", "steps": [{"id": "P1.T1.S1", "text": "Write it"}]}
        ],
    }
]


def _fr(cwd: Path, *argv: str) -> tuple[int, str]:
    env = {**os.environ, "FR_REPO_ROOT": str(cwd), "FR_ISOLATION_TARGET": "worktree"}
    result = CliRunner().invoke(app, list(argv), env=env)
    if result.exception is not None and not isinstance(result.exception, SystemExit):
        raise result.exception
    return result.exit_code, result.output


def _fr_top() -> Path:
    return Path(os.environ["HOME"]) / ".cache/fr/worktrees/work/fr"


@pytest.fixture
def quiet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A quiet workspace with a spec below its feature root and one acceptance row
    citing it logically, the state brainstorm leaves."""
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    monkeypatch.chdir(state.worktree)
    feature = plant(_fr_top(), "q", "feat/q", {"spec.md": SPEC_TEXT})
    code, out = _fr(
        state.worktree, "acceptance", "add", "--id", "q-hello", "--capability", "hello",
        "--acceptance", "the tool says hello", "--origin", f"spec:{SPEC}#R1",
        "--status", "not-implemented", "--notes", "n", "--repo", "derio-net/q",
    )  # fmt: skip
    assert code == 0, out
    return state.worktree, feature


def _create(worktree: Path, tmp_path: Path, spec_arg: str) -> Path:
    phases = tmp_path / "phases.yaml"
    phases.write_text(yaml.safe_dump(PHASES))
    code, out = _fr(
        worktree, "plan", "create", "--slug", "q", "--target-repo", "derio-net/q",
        "--spec", spec_arg, "--phases-file", str(phases),
    )  # fmt: skip
    assert code == 0, out
    return _fr_top() / feature_path("q") / "plans/q"


@pytest.mark.parametrize("spelling", ["absolute", "logical", "bare"])
def test_plan_create_stores_the_bare_spec_id_under_quiet(
    quiet: tuple[Path, Path], tmp_path: Path, spelling: str
) -> None:
    worktree, feature = quiet
    value = {
        "absolute": str(feature / "spec.md"),
        "logical": f"{KIND_DIRS['spec']}/{SPEC}.md",
        "bare": SPEC,
    }[spelling]
    plan_dir = _create(worktree, tmp_path, value)
    meta = yaml.safe_load((plan_dir / "_meta.yaml").read_text())
    assert (meta["plan"], meta["spec"]) == (PLAN, SPEC), meta


def test_a_quiet_plan_belongs_to_the_product_checkout(
    quiet: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.parser import parse

    worktree, feature = quiet
    plan_dir = _create(worktree, tmp_path, SPEC)
    for cwd in (worktree, plan_dir, tmp_path):  # the workspace, the fr worktree, elsewhere
        monkeypatch.chdir(cwd)
        monkeypatch.delenv("FR_REPO_ROOT", raising=False)
        plan = parse(plan_dir)
        assert plan.repo_root == worktree.resolve(), cwd
        assert plan.spec_file == feature / "spec.md"
        # Review F1: the Issue body's `📋 Plan:` line names the plan by this path; it is
        # the one on the placement branch, never the operator's absolute one.
        assert plan.repo_relative_dir == Path(feature_path("q")) / "plans/q"


def test_plan_self_review_passes_a_quiet_plan_whose_rows_cite_the_spec_logically(
    quiet: tuple[Path, Path], tmp_path: Path
) -> None:
    worktree, _ = quiet
    plan_dir = _create(worktree, tmp_path, SPEC)
    code, out = _fr(worktree, "plan", "self-review", str(plan_dir))
    assert "serves no ask" not in out, out
    assert "no matrix row citing the spec" not in out, out
    assert "unknown acceptance row" not in out, out
    assert "features/" not in out, out
    assert code == 0, out


def _delivered(worktree: Path) -> str:
    """A run on feat/q whose deliver is done and whose spec is the quiet feature's."""
    from fr.run.model import load_run_state, save_run_state

    code, out = _fr(worktree, "run", "start", "fr-goal", "--branch", "feat/q")
    assert code == 0, out
    state = load_run_state(worktree, SPEC)
    steps = dict(state.steps)
    steps["brainstorm"] = steps["brainstorm"].model_copy(
        update={"state": "done", "emitted": {"spec": f"{KIND_DIRS['spec']}/{SPEC}.md"}}
    )
    steps["deliver"] = steps["deliver"].model_copy(
        update={"state": "done", "emitted": {"pr": "https://github.com/derio-net/q/pull/1"}}
    )
    save_run_state(worktree, state.model_copy(update={"steps": steps}))
    return SPEC


@pytest.mark.legacy_workflows  # `_delivered` writes an `@1` cursor itself; schema 2 seals it
def test_pickup_run_from_the_base_clone_finds_a_quiet_features_run(
    quiet: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`deliver` tells the operator to run `fr pickup --run <id>` in the base clone; under
    quiet the base clone's own feature is its default branch, which holds no run."""
    worktree, _ = quiet
    run_id = _delivered(worktree)
    base = tmp_path / "work"
    monkeypatch.chdir(base)
    code, out = _fr(base, "pickup", "--run", run_id)
    assert code == 0, out
    assert f"spec: {feature_path('q')}/spec.md" in " ".join(out.split()), out
    assert "run the spec's Test Plan" in out, out  # the spec was read where it lives
    assert "fr closeout feature --feature feat/q" in out
    # Under quiet the close-out records the merge on `fr` and pushes it: no housekeeping
    # workspace, no product commit, no housekeeping PR.
    assert "fr isolation up --branch chore/" not in out, out
    assert "git add -A" not in out, out
    assert "housekeeping PR" not in out, out
    assert "fr isolation down --branch feat/q" in out


def test_a_pending_rows_origin_is_corrected_in_place(
    quiet: tuple[Path, Path],
) -> None:
    """A row this feature just created with a wrong origin (the live walk's typo) had no
    supported correction: `add` creates only, `set-status` moves status and evidence, and
    no amendment op carries an origin. `amend --op reword --origin` rewrites a pending
    row where it is: a feature has one fragment."""
    worktree, feature = quiet
    code, out = _fr(
        worktree, "acceptance", "add", "--id", "q-typo", "--capability", "hello",
        "--acceptance", "a typo'd origin", "--origin", "spec:2026-11-qq#R1",
        "--status", "not-implemented", "--notes", "n",
    )  # fmt: skip
    assert code == 0, out
    code, out = _fr(
        worktree, "acceptance", "amend", "--id", "q-typo", "--op", "reword",
        "--origin", f"spec:{SPEC}#R1", "--why", "the origin was mistyped",
    )  # fmt: skip
    assert code == 0, out
    fragment = yaml.safe_load((feature / "acceptance.yaml").read_text())
    rows = fragment["rows"]
    assert [r["id"] for r in rows] == ["q-hello", "q-typo"]
    fixed = next(r for r in rows if r["id"] == "q-typo")
    assert fixed["origin"] == [f"spec:{SPEC}#R1"]
    assert fixed["acceptance"] == "a typo'd origin"
    assert not fragment.get("amendments")
    code, out = _fr(worktree, "acceptance", "check", "--no-fetch")
    assert code == 0, out


def test_origin_correction_is_refused_for_any_op_but_reword(quiet: tuple[Path, Path]) -> None:
    worktree, _ = quiet
    code, out = _fr(
        worktree, "acceptance", "amend", "--id", "q-hello", "--op", "set-status",
        "--status", "unwired", "--notes", "n", "--origin", f"spec:{SPEC}#R1", "--why", "w",
    )  # fmt: skip
    assert code == 2, out
    assert "only with `--op reword`" in out


def test_the_staleness_guard_sees_a_quiet_features_uncited_spec(
    quiet: tuple[Path, Path],
) -> None:
    """`fr acceptance check` refuses a spec with a Test Plan that no row cites; under
    quiet it globbed the product checkout's specs dir, which holds none, so it never
    fired."""
    worktree, feature = quiet
    code, out = _fr(worktree, "acceptance", "check", "--no-fetch")
    assert code == 0, out  # the fixture's spec is cited by q-hello
    rows = feature / "acceptance.yaml"
    rows.write_text(rows.read_text().replace(f"spec:{SPEC}#R1", "spec:2026-11-qq#R1"))
    code, out = _fr(worktree, "acceptance", "check", "--no-fetch")
    assert code != 0, out
    assert f"staleness: {feature_path('q')}/spec.md" in out, out


def test_a_quiet_issue_body_names_no_local_path(quiet: tuple[Path, Path], tmp_path: Path) -> None:
    """Review F1: `fr apply --yes` (tracking, allowed under quiet) renders `📋 Plan:` from
    `repo_relative_dir`, which fell back to the absolute plan dir."""
    from fr import render
    from fr.parser import parse

    worktree, _ = quiet
    plan = parse(_create(worktree, tmp_path, SPEC))
    body = render.render_body(plan.phases[0], plan)
    plan_line = next(line for line in body.splitlines() if "Plan:" in line)
    assert str(Path.home()) not in plan_line and str(tmp_path) not in plan_line, plan_line
    assert f"{feature_path('q')}/plans/q" in plan_line, plan_line


def test_pickup_names_a_quiet_plans_prose_by_a_readable_path(
    quiet: tuple[Path, Path], tmp_path: Path
) -> None:
    worktree, _ = quiet
    plan_dir = _create(worktree, tmp_path, SPEC)
    code, out = _fr(worktree, "pickup", str(plan_dir), "--phase", "1")
    assert code == 0, out
    flat = " ".join(out.split())
    assert f"read `{plan_dir}/_prose.md`" in flat.replace("\n", ""), out
    assert (plan_dir / "_prose.md").is_file()


def test_pickup_run_refuses_a_run_id_two_features_hold(
    quiet: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review F8: the base clone took whichever feature root sorted first."""
    import shutil

    worktree, feature = quiet
    _delivered(worktree)
    for name, old in (("other", "rq"), ("third", "rq")):
        here = plant(feature.parents[2], name, f"feat/{name}")
        claim = here / "feature.yaml"
        claim.write_text(f"{claim.read_text()}formerly:\n  runs: {{{name}: {old}}}\n")
        shutil.copytree(feature / "runs/q", here / "runs" / name)
    base = tmp_path / "work"
    monkeypatch.chdir(base)
    for argv in (
        ("pickup", "--run", "rq"),
        ("closeout", "outcome", "--run", "rq", "--step", "1", "--na", "--reason", "r"),
    ):
        code, out = _fr(base, *argv)
        flat = " ".join(out.split())
        assert code == 2, out
        assert feature_id_of("third") in flat and feature_id_of("other") in flat, out


def test_parsing_a_quiet_plan_from_a_deleted_cwd_does_not_raise(
    quiet: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review F7: `parse` asks the working directory for a product-checkout candidate,
    and a deleted one raised `FileNotFoundError` from inside the lookup."""
    from fr.parser import parse

    worktree, _ = quiet
    plan_dir = _create(worktree, tmp_path, SPEC)
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    monkeypatch.delenv("FR_REPO_ROOT", raising=False)
    plan = parse(plan_dir)  # the isolation states still name the workspace
    assert plan.repo_root == worktree.resolve()


# --- gh#1438: an unnamed product checkout is said, never silently substituted ---------


def test_a_quiet_plan_with_no_nameable_checkout_is_marked_and_warned(
    quiet: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """With the feature's workspace gone, `parse` can name no product checkout. It still
    falls back to the `fr` worktree (the plan must stay readable), but the `Plan` says
    so and the reader is told once, naming the plan."""
    import shutil

    from fr.parser import parse

    worktree, feature = quiet
    plan_dir = _create(worktree, tmp_path, SPEC)
    monkeypatch.delenv("FR_REPO_ROOT", raising=False)
    monkeypatch.chdir(worktree)
    assert parse(plan_dir).checkout_unnamed is False
    capsys.readouterr()
    monkeypatch.chdir(tmp_path)
    shutil.rmtree(worktree)
    plan = parse(plan_dir)
    fr_top = _fr_top().resolve()
    assert plan.repo_root == fr_top
    assert plan.checkout_unnamed is True
    assert plan.spec_file == feature / "spec.md"
    err = " ".join(capsys.readouterr().err.split())
    assert "no product checkout" in err and PLAN in err, err
    parse(plan_dir)
    assert "no product checkout" not in capsys.readouterr().err  # said once per process


def test_structural_validation_of_an_unnamed_plan_says_nothing_other_readers_still_warn(
    quiet: tuple[Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Review p8-r7 (spec 2026-12-09-quiet-cutover R25): `fr validate artifacts` reads a
    plan's structure only, so gh#1438's advice to run from the feature's workspace is wrong
    there, and a fresh quiet clone (CI's validate-artifacts job) printed it once per plan.
    The structure read says nothing; `parse` itself still warns, in the same process."""
    import shutil

    from fr.artifacts.structure import validate_plan
    from fr.parser import parse

    worktree, _ = quiet
    plan_dir = _create(worktree, tmp_path, SPEC)
    monkeypatch.delenv("FR_REPO_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)
    shutil.rmtree(worktree)
    capsys.readouterr()
    assert validate_plan(plan_dir / "_meta.yaml") == []
    assert "no product checkout" not in capsys.readouterr().err
    assert parse(plan_dir).checkout_unnamed is True
    err = " ".join(capsys.readouterr().err.split())
    assert "no product checkout" in err and PLAN in err, err


def test_the_product_checkout_lookup_is_cached_per_process(
    quiet: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of #1437: every parse asked `space_for` once per recorded workspace. A
    checkout already named is re-confirmed with ONE `space_for`, not searched again."""
    from fr.artifacts import paths
    from fr.parser import parse

    worktree, _ = quiet
    plan_dir = _create(worktree, tmp_path, SPEC)
    base = Path(git(worktree, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    for other in ("feat/a", "feat/b", "feat/c"):  # more recorded workspaces to search
        HostWorktreeTarget(base.parent).up(profile=None, branch=other)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FR_REPO_ROOT", raising=False)
    layout = paths.plan_layout_root(plan_dir)
    assert layout is not None
    fr_top = _fr_top()
    calls: list[Path] = []
    real = paths.space_for

    def counting(root, *a, **k):  # type: ignore[no-untyped-def]
        calls.append(Path(root))
        return real(root, *a, **k)

    monkeypatch.setattr(paths, "space_for", counting)
    paths.clear_checkout_cache()  # `fr plan create` already named it in this process
    assert parse(plan_dir).repo_root == worktree.resolve()
    searched = len(calls)
    assert searched > 1, calls  # the uncached lookup searches the recorded workspaces
    calls.clear()
    assert paths.product_checkout_for(layout, fr_top) == worktree.resolve()
    assert parse(plan_dir).repo_root == worktree.resolve()
    assert len(calls) == 2 < 2 * searched, (searched, calls)  # one re-confirmation each
