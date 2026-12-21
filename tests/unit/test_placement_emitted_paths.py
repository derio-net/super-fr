"""Under quiet, a step's emitted spec/plan lives in the fr worktree's feature root, so
`fr run resolve --emitted` must resolve it there (live walk of 7.0.0rc3: brainstorm could
never resolve under quiet or stealth)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.artifacts.paths import KIND_DIRS
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from typer.testing import CliRunner

from tests.unit.requirements_support import DESIGN_SHAPE_SECTION
from tests.unit.settings_repo import feature_id_of, feature_path, make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

FID = feature_id_of("q")
SPEC = f"{KIND_DIRS['spec']}/{FID}.md"
"""The spec as a run cursor's reader is given it; its file is `<feature>/spec.md`."""


def _fr(cwd: Path, *argv: str) -> tuple[int, str]:
    env = {**os.environ, "FR_REPO_ROOT": str(cwd), "FR_ISOLATION_TARGET": "worktree"}
    result = CliRunner().invoke(app, list(argv), env=env)
    return result.exit_code, result.output


def _resolve_brainstorm(worktree: Path, run_id: str, spec: str) -> tuple[int, str]:
    """`fr run resolve --step brainstorm --emitted spec=<spec>` on the ticket `advance`
    issued it: a schema-2 run takes no resolve without one."""
    from fr.run import units
    from fr.run.model import load_run_state

    attempt = units.open_attempt(load_run_state(worktree, run_id).steps["brainstorm"],
                                 "step/brainstorm")  # fmt: skip
    ticket = ["--ticket", attempt.ticket.id] if attempt and attempt.ticket else []
    return _fr(
        worktree, "run", "resolve", run_id, "--step", "brainstorm", "--state", "done",
        *ticket, "--answered-by", "agent", "--emitted", f"spec={spec}",
    )  # fmt: skip


@pytest.fixture
def started(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, str]:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    monkeypatch.chdir(state.worktree)
    fr_root = Path(os.environ["HOME"]) / ".cache" / "fr" / "worktrees" / "work" / "fr"
    code, out = _fr(state.worktree, "run", "start", "fr-goal", "--branch", "feat/q")
    assert code == 0, out
    feature = fr_root / feature_path("q")
    assert (feature / "runs/q/run.yaml").is_file()
    (feature / "spec.md").write_text("# Q\n" + DESIGN_SHAPE_SECTION)
    code, out = _fr(state.worktree, "run", "advance", FID)
    assert code == 0, out
    return state.worktree, feature, FID


@pytest.mark.parametrize("spelling", ["logical", "feature-relative", "absolute", "fr-relative"])
def test_brainstorm_resolves_an_emitted_spec_under_quiet(
    started: tuple[Path, Path, str], spelling: str
) -> None:
    worktree, feature, run_id = started
    value = {
        "logical": SPEC,
        "feature-relative": "spec.md",
        "absolute": str(feature / "spec.md"),
        "fr-relative": f"{feature_path('q')}/spec.md",
    }[spelling]
    code, out = _resolve_brainstorm(worktree, run_id, value)
    assert code == 0, out
    cursor = (feature / "runs/q/run.yaml").read_text()
    assert "spec: spec.md" in cursor, cursor


def test_the_brainstorm_brief_carries_a_record_template_under_quiet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The brief went out with `record: null` (the records dir is outside the checkout,
    and `relative_to` raised inside the swallowing `record_brief`)."""
    import json

    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    monkeypatch.chdir(state.worktree)
    code, out = _fr(state.worktree, "run", "start", "fr-goal", "--branch", "feat/q")
    assert code == 0, out
    fr_root = Path(os.environ["HOME"]) / ".cache" / "fr" / "worktrees" / "work" / "fr"
    code, out = _fr(state.worktree, "run", "advance", FID)
    assert code == 0, out
    brief = json.loads(out[out.index("{") :])
    record = brief["record"]
    assert record is not None, brief
    path = Path(record["path"])
    assert path.is_absolute() and path.parent.is_dir(), record
    assert path.is_relative_to(fr_root / feature_path("q")), record
    assert f"--record {path}" in record["template"]


def test_a_spec_in_the_product_checkout_is_refused_under_quiet(
    started: tuple[Path, Path, str],
) -> None:
    worktree, _, run_id = started
    stray = worktree / KIND_DIRS["spec"] / "stray.md"
    stray.parent.mkdir(parents=True)
    stray.write_text("# stray\n")
    code, out = _resolve_brainstorm(worktree, run_id, str(stray))
    assert code == 2, out
    assert "fr settings paths" in out


@pytest.mark.parametrize("escape", ["dotdot", "other-feature", "symlink"])
def test_an_emitted_path_cannot_leave_the_feature_root(
    started: tuple[Path, Path, str], escape: str
) -> None:
    worktree, feature, run_id = started
    other = feature.parent / "other" / "spec.md"
    other.parent.mkdir(parents=True)
    other.write_text("# other\n")
    if escape == "dotdot":
        value = "../other/spec.md"
    elif escape == "other-feature":
        value = f"{feature_path('other')}/spec.md"
    else:
        link = feature / "spec.md"
        link.unlink()
        link.symlink_to(other)
        value = "spec.md"
    code, out = _resolve_brainstorm(worktree, run_id, value)
    assert code == 2, out
    assert f"spec={value!r}" in out, out
    cursor = (feature / "runs/q/run.yaml").read_text()
    assert "spec.md" not in cursor, cursor


@pytest.mark.legacy_workflows  # it writes the cursor itself, which only an `@1` run allows
def test_readers_of_the_emitted_paths_follow_the_artifact_root(
    started: tuple[Path, Path, str],
) -> None:
    """The cli steps' `{{ artifacts.* }}` (they run in the product checkout), a quiet
    plan's own spec, and `fr pickup`'s plan -> run match all read the feature root."""
    from fr.commands.pickup_cmd import _run_unit_record
    from fr.commands.run_cmd import _save_run_state
    from fr.parser import parse
    from fr.run.brief import template_context
    from fr.run.model import load_run_state

    worktree, feature, run_id = started
    code, out = _resolve_brainstorm(worktree, run_id, SPEC)
    assert code == 0, out
    code, out = _fr(
        worktree, "plan", "create", "--slug", "q", "--target-repo", "derio-net/q",
        "--spec", SPEC,
    )  # fmt: skip
    assert code == 0, out
    plan_rel = f"{KIND_DIRS['plan']}/{FID}--q"
    state = load_run_state(worktree, run_id)
    record = state.steps["brainstorm"]
    state = state.model_copy(
        update={
            "steps": {
                **state.steps,
                "brainstorm": record.model_copy(
                    update={"emitted": {**(record.emitted or {}), "plan": plan_rel}}
                ),
            }
        }
    )
    _save_run_state(worktree, state)

    ctx = template_context(state, worktree)
    assert ctx["artifacts.spec"] == str(feature / "spec.md")
    assert ctx["artifacts.plan"] == str(feature / "plans/q")
    assert template_context(state)["artifacts.plan"] == plan_rel  # no root: as recorded

    plan = parse(feature / "plans/q")
    assert plan.artifact_root == feature
    # The plan belongs to the product checkout; its spec path is the cursor's convention
    # (debug journal 2026-11-13-placement-plan-paths).
    assert plan.repo_root == worktree.resolve()
    assert plan.spec_path == SPEC
    assert plan.spec_file is not None and plan.spec_file.is_file()
    code, out = _fr(worktree, "plan", "self-review", str(feature / "plans/q"))
    assert code == 0 and "does not resolve" not in out, out

    brief = _run_unit_record(plan, 1)
    assert brief is not None
