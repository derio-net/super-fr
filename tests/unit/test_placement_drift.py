"""Placement drift and `fr placement migrate-branch` (spec 2026-11-04-repo-feature-settings
R28; plan 2026-11-12-placement-resolver phase 7, task 2).

A workspace branch whose artifacts do not match the repo's current placement must
migrate before it can merge. The CLI-entry gate, `fr push`, `deliver` and `fr validate
artifacts` only detect it and refuse, naming `fr placement migrate-branch`; that command,
in a valid workspace, migrates. Every repo is a local sandbox with a bare origin.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
import typer
import yaml
from fr.artifacts import paths
from fr.artifacts.paths import KIND_DIRS
from fr.artifacts.registry import ARTIFACT_KINDS
from fr.artifacts.trigger import ensure_artifacts_current
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.isolation.marker import marker_at
from fr.placement import drift, quiet, stealth
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit.settings_repo import git, make_repo, write_own
from tests.unit.test_placement_quiet import QUIET

FRAG = f"{KIND_DIRS['acceptance-fragment']}/2026-02-01-live.yaml"
LIVE = "features/2026-02/live"
"""Where the feature of `feat/live` is on `fr`: its fragment names the month."""
FRAG_TEXT = (
    f"schema_version: {ARTIFACT_KINDS['acceptance-fragment'].current_version}\n"
    "feature: 2026-02-01-live\nrepo: derio-net/widgets\nrows: []\n"
)


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("FR_REPO_ROOT", raising=False)
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    stealth.reset_caches()
    yield home
    stealth.reset_caches()


def _switch_to(root: Path, settings_text: str) -> None:
    """Point origin's `fr` at *settings_text* (a new commit, never forced) and fetch it,
    and `fr-config`'s `.fr/settings.yaml` too (created when origin has none), as fr's own
    writer keeps the two in step before fr 9.2 (S1 R6) and the switch is read from
    `fr-config` alone after it (spec 2026-11-28-s1-followups R4, R10)."""
    url = git(root, "remote", "get-url", "origin").strip()
    for branch, rel in (("fr-config", ".fr/settings.yaml"), ("fr", "settings.yaml")):
        probe = subprocess.run(
            ["git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}"], cwd=root,
            check=False, capture_output=True,
        )  # fmt: skip
        scratch = root.parent / f"{branch}-scratch"
        if probe.returncode == 0:
            git(root.parent, "clone", "-q", "-b", branch, url, str(scratch))
        else:
            git(root.parent, "init", "-q", "-b", branch, str(scratch))
            git(scratch, "remote", "add", "origin", url)
        git(scratch, "config", "user.name", "t")
        git(scratch, "config", "user.email", "t@example.invalid")
        (scratch / rel).parent.mkdir(parents=True, exist_ok=True)
        (scratch / rel).write_text(settings_text)
        git(scratch, "add", "-A")
        git(scratch, "commit", "-qm", "chore(fr): switch")
        git(scratch, "push", "-q", "origin", branch)
        subprocess.run(["rm", "-rf", str(scratch)], check=True)
        spec = quiet.CONFIG_FETCH_REFSPEC if branch == "fr-config" else quiet.FETCH_REFSPEC
        git(root, "fetch", "-q", "origin", spec)
    quiet._CACHE.clear()


def drifted(tmp_path: Path) -> tuple[Path, Path]:
    """(base clone, workspace): feat/live was set up under repo and carries a fragment;
    then the repo went quiet."""
    root = make_repo(tmp_path)
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/live").worktree
    (ws / FRAG).parent.mkdir(parents=True, exist_ok=True)
    (ws / FRAG).write_text(FRAG_TEXT)
    git(ws, "add", "--", FRAG)
    git(ws, "commit", "-qm", "chore(fr): acceptance row")
    _switch_to(root, QUIET)
    # A current quiet repo: `fr-config` holds the switch too (S1 R5; an old-switch-only
    # repo is stale until `fr migrate artifacts --yes` creates it).
    quiet.ensure_config_branch(root)
    return root, ws


def _gate(root: Path, sub: str, env: dict[str, str] | None = None) -> list[str]:
    lines: list[str] = []
    ensure_artifacts_current(
        argv=[], invoked_subcommand=sub, env=env or {}, repo_root=root, err=lines.append
    )
    return lines


# --- detection ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "env", [{}, {"CI": "true"}, {"FR_SKIP_MIGRATION": "1"}], ids=["plain", "ci", "skip"]
)
def test_the_gate_refuses_a_drifted_workspace_naming_migrate_branch(
    tmp_path: Path, env: dict[str, str]
) -> None:
    _, ws = drifted(tmp_path)
    head = git(ws, "rev-parse", "HEAD")
    lines: list[str] = []
    with pytest.raises(typer.Exit) as e:
        ensure_artifacts_current(
            argv=[], invoked_subcommand="run", env=env, repo_root=ws, err=lines.append
        )
    assert e.value.exit_code == 2
    text = "\n".join(lines)
    assert "fr placement migrate-branch" in text
    assert "placement: repo" in text and "quiet" in text
    # detection only: nothing moved
    assert git(ws, "rev-parse", "HEAD") == head
    assert git(ws, "status", "--porcelain").strip() == ""
    assert not (quiet.worktree_path(ws) / "features").exists()


def test_the_gate_lets_placement_and_exempt_commands_through(tmp_path: Path) -> None:
    _, ws = drifted(tmp_path)
    assert _gate(ws, "placement") == []
    assert _gate(ws, "status") == []


def test_detection_is_filesystem_only_without_a_marker_or_a_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/plain").worktree

    def no_process(*a: Any, **k: Any) -> Any:
        raise AssertionError(f"drift detection spawned a process: {a[0] if a else k}")

    monkeypatch.setattr(subprocess, "run", no_process)
    monkeypatch.setattr(subprocess, "Popen", no_process)
    assert drift.marker_drift(root) is None  # no marker
    assert drift.marker_drift(ws) is None  # a marker, no switch


def test_fr_push_refuses_a_drifted_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.commands.push_cmd import push_cmd

    root, ws = drifted(tmp_path)
    monkeypatch.setenv("FR_REPO_ROOT", str(ws))
    with pytest.raises(typer.Exit) as e:
        push_cmd()
    assert e.value.exit_code == 2
    assert "fr placement migrate-branch" in capsys.readouterr().err
    assert not git(root, "ls-remote", "origin", "refs/heads/feat/live").strip()


def test_a_serialized_command_turns_only_a_drift_into_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from fr.commands.run_ticket import _serialized
    from fr.placement.drift import DriftError
    from fr.settings import SettingsError

    def raising(error: Exception):  # noqa: ANN202
        def command() -> None:
            raise error

        return _serialized(command, lambda: tmp_path, standalone=True)

    with pytest.raises(typer.Exit) as e:
        raising(DriftError("drifted: run `fr placement migrate-branch`"))()
    assert e.value.exit_code == 2
    assert "fr placement migrate-branch" in capsys.readouterr().err
    other = SettingsError("settings.yaml: unreadable")
    with pytest.raises(SettingsError) as raised:
        raising(other)()
    assert raised.value is other


def test_deliver_refuses_a_drifted_branch(tmp_path: Path) -> None:
    from fr.run.deliver import deliver_placement_gate
    from fr.run.verdict import RunRefusal

    _, ws = drifted(tmp_path)
    with pytest.raises(RunRefusal) as e:
        deliver_placement_gate(ws)
    assert e.value.exit_code == 2


def test_validate_artifacts_refuses_a_drifted_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, ws = drifted(tmp_path)
    monkeypatch.setenv("FR_REPO_ROOT", str(ws))
    result = CliRunner().invoke(app, ["validate", "artifacts"], env={"CI": "true"})
    assert result.exit_code == 2, result.output
    assert "fr placement migrate-branch" in result.output


def test_a_quiet_branch_carrying_fr_files_is_drift_for_validate_and_push(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CI has no marker: there the branch's own tree is the evidence (R28's
    `validate-artifacts` clause)."""
    root = make_repo(tmp_path)
    _switch_to(root, QUIET)
    git(root, "checkout", "-q", "-b", "feat/leak")
    (root / FRAG).parent.mkdir(parents=True, exist_ok=True)
    (root / FRAG).write_text(FRAG_TEXT)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "chore(fr): leaked")
    found = drift.detect(root)
    assert found is not None and FRAG in found.files
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    result = CliRunner().invoke(app, ["validate", "artifacts"], env={"CI": "true"})
    assert result.exit_code == 2, result.output
    assert FRAG in result.output


def test_a_repo_branch_with_artifacts_is_not_drift(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/ok").worktree
    (ws / FRAG).parent.mkdir(parents=True, exist_ok=True)
    (ws / FRAG).write_text(FRAG_TEXT)
    git(ws, "add", "-A")
    git(ws, "commit", "-qm", "chore(fr): row")
    assert drift.detect(ws) is None
    assert _gate(ws, "run") == []


# --- migrate-branch --------------------------------------------------------------------


def test_migrate_branch_moves_a_repo_branch_into_quiet_and_pushes_both_sides(
    tmp_path: Path,
) -> None:
    root, ws = drifted(tmp_path)
    head = git(ws, "rev-parse", "HEAD").strip()
    lines: list[str] = []
    drift.migrate_branch(ws, emit=lines.append)

    frwt = quiet.worktree_path(ws)
    assert (frwt / LIVE / "acceptance.yaml").read_text() == FRAG_TEXT
    claim = yaml.safe_load((frwt / LIVE / "feature.yaml").read_text())
    assert claim["branch"] == "feat/live"
    assert claim["base"] == git(ws, "merge-base", "origin/main", head).strip()
    assert not (ws / FRAG).exists()
    # one commit on each side
    assert git(ws, "rev-list", "--count", f"{head}..HEAD").strip() == "1"
    subject = git(ws, "log", "-1", "--format=%s").strip()
    assert not subject.startswith("chore(fr)")
    # then the record of the pushed commit
    assert f"{LIVE}/acceptance.yaml" in git(frwt, "log", "-2", "--name-only", "--format=")
    # pushed where they belong
    origin = git(root, "remote", "get-url", "origin").strip()
    assert (
        git(Path(origin), "rev-parse", "feat/live").strip() == git(ws, "rev-parse", "HEAD").strip()
    )
    listed = git(Path(origin), "ls-tree", "-r", "--name-only", "fr")
    assert f"{LIVE}/acceptance.yaml" in listed
    assert "moved__" not in listed and "feat__live" not in listed
    assert (marker_at(ws) or {}).get("placement") == "quiet"
    assert drift.detect(ws) is None
    assert _gate(ws, "run") == []
    # idempotent
    drift.migrate_branch(ws, emit=lines.append)
    assert git(ws, "rev-list", "--count", f"{head}..HEAD").strip() == "1"


def _drifted_with_changes_fragment(tmp_path: Path, text: str) -> tuple[Path, Path]:
    root = make_repo(tmp_path)
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/live").worktree
    (ws / ".changes").mkdir()
    (ws / ".changes" / "feat-live.yaml").write_text(text)
    git(ws, "add", "--", ".changes/feat-live.yaml")
    git(ws, "commit", "-qm", "feat(x): fragment")
    _switch_to(root, QUIET)
    quiet.ensure_config_branch(root)
    return root, ws


def test_migrate_branch_turns_a_changes_fragment_into_the_feature_roots_fragment(
    tmp_path: Path,
) -> None:
    """R54: under quiet a branch's `.changes/<slug>.yaml` becomes the `change-fragment`
    artifact in its feature root, and the file leaves the branch."""
    root, ws = _drifted_with_changes_fragment(tmp_path, "bump: minor\nsummary: 'one: line'\n")
    drift.migrate_branch(ws, emit=lambda _: None)
    frwt = quiet.worktree_path(ws)
    (here,) = (frwt / "features").glob("*/live")  # a fragment has no month: it is this one's
    rel = (here / "change.yaml").relative_to(frwt).as_posix()
    assert yaml.safe_load((frwt / rel).read_text()) == {
        "schema_version": 1, "bump": "minor", "summary": "one: line",
    }  # fmt: skip
    assert not (ws / ".changes" / "feat-live.yaml").exists()
    assert ".changes/feat-live.yaml" not in git(ws, "ls-files")
    origin = Path(git(root, "remote", "get-url", "origin").strip())
    assert rel in git(origin, "ls-tree", "-r", "--name-only", "fr")
    assert ".changes/feat-live.yaml" not in git(origin, "ls-tree", "-r", "--name-only", "feat/live")
    drift.migrate_branch(ws, emit=lambda _: None)  # idempotent


def test_migrate_branch_leaves_a_foreign_changes_file_alone(tmp_path: Path) -> None:
    """Another tool's file in `.changes/` (not exactly bump and summary) is not fr's."""
    _, ws = _drifted_with_changes_fragment(tmp_path, "kind: Added\nbody: x\n")
    drift.migrate_branch(ws, emit=lambda _: None)
    assert (ws / ".changes" / "feat-live.yaml").is_file()


def test_migrate_branch_refuses_outside_a_valid_workspace(tmp_path: Path) -> None:
    root, _ = drifted(tmp_path)
    with pytest.raises(SettingsError, match="valid workspace"):
        drift.migrate_branch(root, emit=lambda _: None)


def back_of(here: Path) -> str:
    """The path in the product of the acceptance rows of the feature at *here*: it never had an
    older name, so the file is called as the feature is."""
    return f"{KIND_DIRS['acceptance-fragment']}/{here.parent.name}-{here.name}.yaml"


def _pushed(ws: Path) -> Path:
    """feat/q's fragment on `fr`, pushed, as fr wrote it there. Its feature's directory."""
    frwt = quiet.ensure_worktree(ws)
    here = write_own(ws, {"acceptance.yaml": FRAG_TEXT})
    git(ws, "push", "-q", "origin", "feat/q")
    git(frwt, "push", "-q", "origin", "HEAD:fr")
    return here


def test_migrate_branch_moves_a_quiet_branch_back_into_repo(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _switch_to(root, QUIET)
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/q").worktree
    here = _pushed(ws)
    assert (here / "acceptance.yaml").read_text() == FRAG_TEXT
    _switch_to(root, QUIET.replace("placement: quiet", "placement: repo"))
    lines: list[str] = []
    with pytest.raises(typer.Exit):
        ensure_artifacts_current(
            argv=[], invoked_subcommand="run", env={}, repo_root=ws, err=lines.append
        )
    assert "fr placement migrate-branch" in "\n".join(lines)

    drift.migrate_branch(ws, emit=lines.append)

    assert (ws / back_of(here)).read_text() == FRAG_TEXT
    assert git(ws, "status", "--porcelain").strip() == ""
    assert not here.exists()
    assert (marker_at(ws) or {}).get("placement") == "repo"
    assert drift.detect(ws) is None
    origin = Path(git(root, "remote", "get-url", "origin").strip())
    assert back_of(here) in git(origin, "ls-tree", "-r", "--name-only", "feat/q")


# --- security: migrate-branch never follows a link ---------------------------------------


def test_migrate_branch_refuses_a_symlinked_artifact_and_copies_nothing(tmp_path: Path) -> None:
    root, ws = drifted(tmp_path)
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP-SECRET-KEY-MATERIAL\n")
    link = ws / KIND_DIRS["acceptance-fragment"] / "2026-02-02-link.yaml"
    link.symlink_to(secret)
    git(ws, "add", "-A")
    git(ws, "commit", "-qm", "chore(fr): a link")
    with pytest.raises(SettingsError, match="symlink"):
        drift.migrate_branch(ws, emit=lambda _: None)
    frwt = quiet.worktree_path(ws)
    found = [
        p for p in frwt.rglob("*") if p.is_file() and "TOP-SECRET" in p.read_text(errors="ignore")
    ]
    assert found == []


def test_migrate_branch_refuses_to_write_through_a_symlinked_directory(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    _switch_to(root, QUIET)
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/q").worktree
    _pushed(ws)
    _switch_to(root, QUIET.replace("placement: quiet", "placement: repo"))
    outside = tmp_path / "outside"
    outside.mkdir()
    (ws / "docs").symlink_to(outside, target_is_directory=True)
    with pytest.raises(SettingsError, match="symlink"):
        drift.migrate_branch(ws, emit=lambda _: None)
    assert list(outside.iterdir()) == []


# --- R46: below either root name, and on the default branch in CI -----------------------


def _quiet_branch_with(tmp_path: Path, rel: str) -> Path:
    root = make_repo(tmp_path)
    _switch_to(root, QUIET)
    git(root, "checkout", "-q", "-b", "feat/leak")
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text("x\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "chore(x): a file")
    return root


@pytest.mark.parametrize(
    "rel",
    [
        f"{paths.OLD_ARTIFACT_ROOT}/specs/x-design.md",
        f"{paths.ARTIFACT_ROOT}/specs/x-design.md",
        f"{paths.ARTIFACT_ROOT}/brainstorms/x.md",
        "docs/acceptance/evidence/x.txt",
    ],
)
def test_a_quiet_branch_adding_a_file_below_any_artifact_tree_is_drift(
    tmp_path: Path, rel: str
) -> None:
    root = _quiet_branch_with(tmp_path, rel)
    found = drift.branch_drift(root)
    assert found is not None and rel in found.files


@pytest.mark.parametrize("rel", ["docs/triage/README.md", ".changes/feat-x.yaml"])
def test_a_consumers_triage_or_changes_directory_is_not_fr_s_to_refuse(
    tmp_path: Path, rel: str
) -> None:
    root = _quiet_branch_with(tmp_path, rel)
    assert drift.branch_drift(root) is None


def _quiet_main_tracking(tmp_path: Path, rel: str) -> Path:
    root = make_repo(tmp_path)
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text("x\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "chore(x): tracked")
    git(root, "push", "-q", "origin", "main")
    _switch_to(root, QUIET)
    git(root, "fetch", "-q", "origin")
    return root


def test_in_ci_a_quiet_default_branch_that_still_tracks_an_artifact_is_not_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p4-r8: R46's tripwire fails a PR that ADDS such a file. `main` between the
    switch and the merge of the removal PR still tracks its artifacts, and every merge
    there must stay green."""
    monkeypatch.setenv("CI", "true")
    root = _quiet_main_tracking(tmp_path, f"{paths.ARTIFACT_ROOT}/specs/x-design.md")
    assert drift.branch_drift(root) is None


def test_validate_artifacts_in_ci_fails_a_pr_adding_an_artifact_to_a_quiet_repo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rel = f"{paths.ARTIFACT_ROOT}/specs/x-design.md"
    root = _quiet_main_tracking(tmp_path, f"{paths.ARTIFACT_ROOT}/specs/old-design.md")
    git(root, "checkout", "-q", "-b", "feat/leak")
    (root / rel).write_text("x\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "chore(x): a new artifact")
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    result = CliRunner().invoke(app, ["validate", "artifacts"], env={"CI": "true"})
    assert result.exit_code == 2, result.output
    assert rel in result.output
    assert "old-design.md" not in result.output  # main's own file is not the PR's


def test_outside_ci_a_quiet_default_branch_that_tracks_an_artifact_is_not_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The base clone between the move and its removal PR: every command must still run."""
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    root = _quiet_main_tracking(tmp_path, f"{paths.ARTIFACT_ROOT}/specs/x-design.md")
    assert drift.branch_drift(root) is None
