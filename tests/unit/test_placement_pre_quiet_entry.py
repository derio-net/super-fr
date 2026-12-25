"""The CLI-entry migration on a branch cut before its repo went quiet (super-fr#2198): it leaves
`fr placement migrate-branch` to judge the old files, takes no file the branch only inherited for
its own, and adds no conflict with the default branch."""

from __future__ import annotations

from pathlib import Path

import pytest
import typer
from fr.acceptance.ci import SCAFFOLD_PATHS
from fr.artifacts import is_stale
from fr.artifacts.trigger import ensure_artifacts_current
from fr.config import migrate as config
from fr.placement import drift
from fr.placement.move import record_placement

from tests.unit.settings_repo import git, make_repo
from tests.unit.test_placement_drift import _home  # noqa: F401
from tests.unit.test_placement_pre_split_branch import (
    NEW_PROFILES,
    PROFILES,
    PROFILES_TEXT,
    _branch,
    _v3,
    proposed,  # noqa: F401
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "consumer-pipeline"
PIPELINE = SCAFFOLD_PATHS["github-actions"]


def _gate(ws: Path, sub: str, verb: str, said: list[str] | None = None) -> None:
    ensure_artifacts_current(
        argv=[sub, verb], invoked_subcommand=sub, invoked_verb=verb,
        env={"OMP_BASH_SESSION": "x"}, repo_root=ws, err=(said if said is not None else []).append,
    )  # fmt: skip


def _pre_quiet(tmp_path: Path, wip: dict[str, str]) -> tuple[Path, Path]:
    """A fresh quiet workspace of a branch cut before the switch; the default branch gave its
    profiles file to `fr-config` since."""
    origin, ws = _branch(
        tmp_path, wip, base={PROFILES: PROFILES_TEXT}, config={NEW_PROFILES: _v3(PROFILES_TEXT)}
    )
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(origin), str(other))
    git(other, "rm", "-q", PROFILES)
    git(other, "commit", "-qm", "moved to fr-config")
    git(other, "push", "-q", "origin", "HEAD:main")
    git(ws, "fetch", "-q", "origin")
    record_placement(ws, "quiet")
    return origin, ws


def test_migrate_branch_judges_a_changed_profiles_file_itself(
    tmp_path: Path,
    proposed: list[str],  # noqa: F811
) -> None:
    mine = PROFILES_TEXT.replace("old", "new")
    origin, ws = _pre_quiet(tmp_path, {PROFILES: mine})
    head = git(ws, "rev-parse", "HEAD")
    _gate(ws, "placement", "migrate-branch")
    assert git(ws, "rev-parse", "HEAD") == head
    drift.migrate_branch(ws, emit=lambda _: None)
    assert git(origin, "show", f"{proposed[0]}:{NEW_PROFILES}") == _v3(mine)
    git(origin, "update-ref", "refs/heads/fr-config", f"refs/heads/{proposed[0]}")  # it merges
    _gate(ws, "placement", "migrate-branch")
    drift.migrate_branch(ws, emit=lambda _: None)
    assert git(ws, "diff", "--name-only", "origin/main...HEAD") == ""
    _gate(ws, "run", "start")  # and the branch is usable


def test_a_changed_profiles_file_still_stops_every_other_command(tmp_path: Path) -> None:
    _, ws = _pre_quiet(tmp_path, {PROFILES: PROFILES_TEXT.replace("old", "new")})
    said: list[str] = []
    with pytest.raises(typer.Exit):
        _gate(ws, "run", "start", said)
    assert "fr placement migrate-branch" in "\n".join(said)  # the remedy that keeps the change


def test_an_inherited_profiles_file_the_default_branch_moved_is_not_stale(tmp_path: Path) -> None:
    _, ws = _pre_quiet(tmp_path, {"x.txt": "x\n"})
    head = git(ws, "rev-parse", "HEAD")
    assert not is_stale(ws)
    _gate(ws, "run", "start")
    assert git(ws, "rev-parse", "HEAD") == head
    git(ws, "merge", "-q", "--no-edit", "origin/main")  # and it goes with the default branch
    assert not (ws / PROFILES).exists()


def test_an_inherited_file_that_was_edited_is_still_the_branchs(tmp_path: Path) -> None:
    _, ws = _pre_quiet(tmp_path, {"x.txt": "x\n"})
    (ws / PROFILES).write_text(PROFILES_TEXT.replace("old", "edited"))
    assert not config.left_behind(ws / PROFILES)
    assert is_stale(ws)


def test_a_committed_change_is_the_branchs_even_when_the_file_was_put_back(tmp_path: Path) -> None:
    _, ws = _pre_quiet(tmp_path, {PROFILES: PROFILES_TEXT.replace("old", "new")})
    (ws / PROFILES).write_text(PROFILES_TEXT)
    assert not config.left_behind(ws / PROFILES)
    assert is_stale(ws)


@pytest.mark.parametrize("mine", [False, True], ids=["inherited", "changed"])
def test_a_config_file_the_configuration_branch_changed_since(tmp_path: Path, mine: bool) -> None:
    old, new = "gate_checks: [a]\n", "gate_checks: [a, b]\n"
    wip = {".fr/ci.yaml": "gate_checks: [c]\n"} if mine else {"x.txt": "x\n"}
    origin, ws = _branch(tmp_path, wip, base={".fr/ci.yaml": old}, config={".fr/ci.yaml": new})
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(origin), str(other))
    git(other, "rm", "-q", ".fr/ci.yaml")
    git(other, "commit", "-qm", "moved to fr-config")
    git(other, "push", "-q", "origin", "HEAD:main")
    git(ws, "fetch", "-q", "origin")
    record_placement(ws, "quiet")
    assert is_stale(ws) is mine
    if mine:  # migrate-branch carries no such file, so the refusal must not name it
        said: list[str] = []
        with pytest.raises(typer.Exit):
            _gate(ws, "run", "start", said)
        assert "pull request to the configuration branch" in "\n".join(said)
        assert "migrate-branch" not in "\n".join(said)


# --- the acceptance pipeline ----------------------------------------------------------------


def _pipeline_repo(tmp_path: Path, *, theirs: bool) -> tuple[Path, str]:
    """A branch with the version-1 pipeline it was cut with; the default branch's is migrated
    and pinned to a release of its own when *theirs*."""
    from fr.artifacts.consumer_pipeline import migrated_text

    root = make_repo(tmp_path)
    old = (FIXTURES / "github-2026-main.yml").read_text()
    path = root / PIPELINE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(old)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "pipeline")
    git(root, "push", "-q", "origin", "HEAD:main")
    git(root, "checkout", "-q", "-b", "feat/x")
    new = migrated_text(path, old, PIPELINE)
    assert new is not None
    new += "# migrated on the default branch\n"
    if theirs:
        git(root, "checkout", "-q", "main")
        path.write_text(new)
        git(root, "commit", "-qam", "migrated")
        git(root, "push", "-q", "origin", "HEAD:main")
        git(root, "checkout", "-q", "feat/x")
    git(root, "fetch", "-q", "origin")
    return path, new


def test_an_inherited_pipeline_takes_the_default_branchs_migrated_one(tmp_path: Path) -> None:
    from fr.artifacts.consumer_pipeline import migrate_1_to_2

    path, new = _pipeline_repo(tmp_path, theirs=True)
    migrate_1_to_2(path)
    assert path.read_text() == new


@pytest.mark.parametrize("theirs", [True, False], ids=["branch-changed", "default-not-migrated"])
def test_any_other_pipeline_is_migrated_as_before(tmp_path: Path, theirs: bool) -> None:
    from fr.artifacts.consumer_pipeline import migrate_1_to_2, migrated_text

    path, new = _pipeline_repo(tmp_path, theirs=theirs)
    if theirs:
        path.write_text(path.read_text() + "# mine\n")
        git(path.parent, "commit", "-qam", "mine")
    expected = migrated_text(path, path.read_text(), PIPELINE)
    migrate_1_to_2(path)
    assert path.read_text() == expected != new
