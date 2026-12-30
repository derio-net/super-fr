"""`run(gate, "ops-pre")` in a real quiet checkout (spec 2026-12-batch-premerge-ops-coverage R10,
R14, R21): `tests.unit.ops_unit_support` says what is real."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.layout import layout_for, repo_rel
from fr.ops.gate import run
from fr.run.model import RunState, StepRecord, dump_run_state

from tests.fixture_loader import unit_fixture
from tests.unit.ops_unit_support import (
    Answers,
    commit,
    debug_run,
    elsewhere,
    gate_of,
    operator,
    pr_forge,
    publish,
    quiet_repo,
    workspace,
)
from tests.unit.settings_repo import git, write_own
from tests.unit.test_ops_gate import REPO, _labelled

__all__ = ["operator"]

SPEC = """# X

## Requirements

R1. It holds.

## Verification

strategy: candidate
- live: prerelease — a person walks it
"""


@pytest.fixture
def feature(tmp_path: Path, operator: None) -> tuple[Path, Path, Path, str]:
    """(the quiet base clone, the workspace of `feat/x` with its code pushed, the feature's
    directory in the `fr` worktree, the feature's id); its row `live` is owed a walk."""
    primary = quiet_repo(tmp_path)
    ws = workspace(primary, "feat/x")
    commit(ws, {"app.txt": "done\n"}, "feat: x")
    git(ws, "push", "-q", "-u", "origin", "feat/x")
    fid = layout_for(ws).start()
    row = {"id": "live", "capability": "c", "acceptance": "it holds", "status": "walk-owed",
           "origin": [f"spec:{fid}#R1"], "verify": "prerelease"}  # fmt: skip
    fragment = {"schema_version": 2, "feature": fid, "repo": REPO, "rows": [row]}
    here = write_own(ws, {"spec.md": SPEC, "acceptance.yaml": yaml.safe_dump(fragment)})
    return primary, ws, here, fid


def _check(marker: Path) -> dict[str, Any]:
    return {"id": "enable", "phase": "pre-merge", "summary": "Enable the flag", "rows": ["live"],
            "check": f"test -f {marker}", "apply": f"touch {marker}"}  # fmt: skip


def _planned(ws: Path, here: Path, fid: str, ops: list[dict[str, Any]]) -> None:
    """The feature's planned run, written with the plan `p` and its *ops*."""
    plan = unit_fixture("v2_plan_minimal")
    steps = {
        "design": StepRecord(state="done", emitted={"spec": repo_rel("spec", fid)}),
        "plan": StepRecord(state="done", emitted={"plan": repo_rel("plan", f"{fid}--p")}),
    }
    state = RunState(run=fid, workflow="fr-goal@2", branch="feat/x", cursor="deliver",
                     started="2026-12-01T00:00:00+00:00", steps=steps)  # fmt: skip
    write_own(ws, {
        "plans/p/_meta.yaml": (plan / "_meta.yaml").read_text(),
        "plans/p/01.yaml": (plan / "01.yaml").read_text().replace('state: " "', "state: x"),
        "plans/p/ops.yaml": _ops(ops),
        layout_for(ws).path("run", fid).relative_to(here).as_posix(): dump_run_state(state),
    })  # fmt: skip


def _ops(ops: list[dict[str, Any]]) -> str:
    return yaml.safe_dump({"schema_version": 4, "ops": ops}, sort_keys=False)


def _walks(here: Path) -> list[str]:
    (row,) = yaml.safe_load((here / "acceptance.yaml").read_text())["rows"]
    return [w["evidence"] for w in row.get("walks") or [] if w["outcome"] == "pass"]


def _files_of(here: Path, entry: str) -> set[str]:
    """The files of the one commit that brought the record *entry*, by name."""
    (sha,) = git(here, "log", "--format=%H", f"-Sid={entry} ", "--", ".").split()
    shown = git(here, "show", "--name-only", "--format=", sha).split()
    return {Path(p).name for p in shown}


def test_a_debug_run_applies_its_op_and_passes_after_another_features_push(
    tmp_path: Path, feature: tuple[Path, Path, Path, str]
) -> None:
    """p2-r1: the artifact branch moves while stage 1 runs, and a debug run has no plan to
    compare: stage 2 gives its answer."""
    primary, ws, here, fid = feature
    marker = tmp_path / "applied"
    debug_run(ws, fid, _check(marker))
    commit(here, {}, "chore(fr): the fix is delivered")
    git(here, "push", "-q", "origin", "fr")
    forge = pr_forge(primary, "feat/x")
    publish(ws, fid, forge)
    other = elsewhere(tmp_path)
    commit(other, {"features/2026-12/other/spec.md": "# another feature\n"})
    prompt = Answers(when="apply enable", during=lambda: git(other, "push", "-q", "origin", "fr"))
    gate, said = gate_of(primary, fid, forge, prompt)

    result = run(gate, "ops-pre")

    assert result.ok and result.ran == (1, 2), (result, said)
    assert prompt.during is None and marker.exists()
    assert git(here, "ls-files", ":/features/2026-12/other/spec.md")  # its push is in ours
    assert _walks(here) == ["ops: enable (op-enable-1)"]
    assert _files_of(here, "op-enable-1") == {"bug.md", "acceptance.yaml"}
    assert git(here, "status", "--porcelain").strip() == ""
    assert _labelled(forge, "gate:ops-pre-passed")


@pytest.mark.scenario  # some 40 s on a loaded laptop: two passes of stage 1 and two of stage 2
def test_a_plan_run_goes_back_to_stage_1_for_a_changed_op_and_passes(
    tmp_path: Path, feature: tuple[Path, Path, Path, str]
) -> None:
    """R21: an op changed on the artifact branch while it runs, so beside a record that stage 1
    has not pushed. Stage 2 says so, opens it again and goes back: it is applied again and walks
    its row again, and the op that did not change is not run twice."""
    primary, ws, here, fid = feature
    first, second, runs = tmp_path / "first", tmp_path / "second", tmp_path / "runs"
    kept = {"id": "kept", "phase": "pre-merge", "summary": "Stays", "check": f"test -f {runs}",
            "apply": f"echo once >> {runs}"}  # fmt: skip
    clone = tmp_path / "elsewhere"
    before = _check(first)
    before["apply"] += f" && git -C {clone} pull -q --rebase && git -C {clone} push -q origin fr"
    _planned(ws, here, fid, [kept, before])
    git(here, "push", "-q", "origin", "fr")
    plan = here.relative_to(here.parents[2]) / "plans/p/ops.yaml"
    changed = {plan.as_posix(): _ops([kept, _check(second)])}
    commit(elsewhere(tmp_path), changed, "the op is corrected")
    forge = pr_forge(primary, "feat/x")
    # once the changed op is asked about, `publish` puts the ops as they now are on the PR
    prompt = Answers(when="apply enable", during=lambda: setattr(
        prompt, "during", lambda: publish(ws, fid, forge)))  # fmt: skip
    gate, said = gate_of(primary, fid, forge, prompt)

    result = run(gate, "ops-pre")

    assert result.ok and result.ran == (1, 1, 2), (result, said)
    assert any("back to stage 1" in line for line in said), said
    (asked,) = [q for q in prompt.asked if q.startswith("UPDATE")]
    assert "changed: enable)" in asked
    assert first.exists() and second.exists() and runs.read_text() == "once\n"
    assert _walks(here) == ["ops: enable (op-enable-1)", "ops: enable (op-enable-2)"]
    assert _files_of(here, "op-enable-2") == {"journal.md", "acceptance.yaml"}
    assert _labelled(forge, "gate:ops-pre-passed")
