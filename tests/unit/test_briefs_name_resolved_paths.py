"""A brief names the path the placement resolved, never `docs/superpowers/` as a literal
(spec 2026-12-03-metadata-off-product-branch R19): the flat step brief, the phase brief,
`fr pickup`, and the batch dispatch brief, built on a quiet repo.

A resolved path under the `fr` worktree legitimately ends in `docs/superpowers/…`; what must
not appear is that string with no resolved root before it.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, KIND_DIRS
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from typer.testing import CliRunner

from tests.unit.settings_repo import make_repo
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

FEATURE = "feat__q"
SLUG = "2026-12-01-q"


def _fr(cwd: Path, *argv: str) -> tuple[int, str]:
    env = {**os.environ, "FR_REPO_ROOT": str(cwd), "FR_ISOLATION_TARGET": "worktree"}
    result = CliRunner().invoke(app, list(argv), env=env)
    return result.exit_code, result.output


ABSOLUTE = re.compile(rf"(?<![\w.~-])/[^\s\"'`]*{ARTIFACT_ROOT}/")


def _bare(text: str) -> str:
    """*text* with every absolute path through `docs/superpowers/` taken out: a path the
    placement resolved. What is left holds a literal only if a brief wrote one."""
    return ABSOLUTE.sub("<resolved>/", text)


@pytest.fixture
def quiet_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, str]:
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    monkeypatch.chdir(state.worktree)
    fr_root = Path(os.environ["HOME"]) / ".cache" / "fr" / "worktrees" / "work" / "fr"
    code, out = _fr(state.worktree, "run", "start", "fr-goal", "--branch", "feat/q")
    assert code == 0, out
    (cursor,) = (fr_root / "features" / FEATURE / KIND_DIRS["run"]).glob("*.yaml")
    return state.worktree, fr_root, cursor.stem


def test_the_step_brief_names_no_literal_path(quiet_run: tuple[Path, Path, str]) -> None:
    worktree, _, run_id = quiet_run
    code, out = _fr(worktree, "run", "advance", run_id)
    assert code == 0, out
    brief = json.loads(out[out.index("{") :])
    assert brief["record"] is not None
    assert f"{ARTIFACT_ROOT}/" not in _bare(out), out
    assert "<resolved>/" in _bare(out)  # the path was there, resolved


def test_the_phase_dispatch_brief_names_no_literal_path(
    quiet_run: tuple[Path, Path, str],
) -> None:
    """The `implement-phase` member brief (what fr-goal hands a phase executor): its `record`
    path and every other path in it is the one the placement resolved (review p7-r8)."""
    from fr.run.brief import build_member_brief
    from fr.run.model import load_run_state
    from fr.run.steps import resolve_manifest_for_state

    worktree, _, run_id = quiet_run
    state = load_run_state(worktree, run_id)
    manifest = resolve_manifest_for_state(worktree, state)
    group = next(s for s in manifest.steps if any(m.id == "implement-phase" for m in s.steps))
    member = next(m for m in group.steps if m.id == "implement-phase")
    brief = build_member_brief(member, group, "phase/1", state, "standard", repo_root=worktree)
    text = json.dumps(brief, sort_keys=True)
    assert brief["step"] == "implement-phase" and brief["item"] == "phase/1"
    assert brief["record"] is not None
    assert f"{ARTIFACT_ROOT}/" not in _bare(text), text
    assert "<resolved>/" in _bare(text)  # the record path was there, resolved


def test_pickup_names_no_literal_path(quiet_run: tuple[Path, Path, str], tmp_path: Path) -> None:
    worktree, fr_root, _ = quiet_run
    phases = tmp_path / "phases.yaml"
    phases.write_text(
        "- number: 1\n  title: One\n  tier: standard\n"
        "  tasks:\n    - number: 1\n      title: t\n"
        "      steps:\n        - id: P1.T1.S1\n          text: s\n"
    )
    spec = fr_root / "features" / FEATURE / KIND_DIRS["spec"] / f"{SLUG}-design.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(
        "# Q\n\n## Implementation Plans\n\n| Plan | Repo | File | Depends on |\n|--|--|--|--|\n"
    )
    code, out = _fr(
        worktree, "plan", "create", "--slug", SLUG, "--target-repo", "o/r",
        "--spec", str(spec), "--phases-file", str(phases),
    )  # fmt: skip
    assert code == 0, out
    plan = fr_root / "features" / FEATURE / KIND_DIRS["plan"] / SLUG
    code, out = _fr(worktree, "pickup", str(plan), "--phase", "1")
    assert code == 0, out
    assert f"{ARTIFACT_ROOT}/" not in _bare(out), out


def test_the_bare_filter_leaves_a_literal_path_in_place() -> None:
    assert f"{ARTIFACT_ROOT}/" in _bare(f"read {ARTIFACT_ROOT}/specs/x.md")
    assert f"{ARTIFACT_ROOT}/" in _bare(f'{{"p": "{ARTIFACT_ROOT}/x"}}')
    assert f"{ARTIFACT_ROOT}/" not in _bare(f"read /home/u/.cache/fr/fr/{ARTIFACT_ROOT}/x")


def test_the_batch_dispatch_brief_names_no_literal_path() -> None:
    from tests.unit.test_triage_batch_dispatch import _brief

    assert f"{ARTIFACT_ROOT}/" not in _brief()
