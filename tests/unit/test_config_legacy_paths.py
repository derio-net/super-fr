"""The transition (spec 2026-11-19-event-driven-a-la-carte S1 R13; plan
2026-11-24-s1-configuration-homes P4.T3.S1).

Until the release the owed entry `s1-refuse-old-paths` names (R14), a reader of a moved
kind that finds the file only at its old path uses it, and prints one notice per process
naming `fr migrate artifacts --yes`. A file at its new path is read without a word.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, OLD_ARTIFACT_ROOT
from fr.config import space

# S1's transition behaviour, before fr 9.2 (spec 2026-11-28-s1-followups R10).
pytestmark = [pytest.mark.own_artifacts, pytest.mark.s1_open]

REPO = Path(__file__).resolve().parents[2]
NOTICE = "is at its old location; run fr migrate artifacts --yes"


@pytest.fixture(autouse=True)
def _fresh_notices() -> None:
    space._OLD_NOTICED.clear()


@pytest.fixture
def root(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    return tmp_path


def _put(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _read_models(root: Path) -> object:
    from fr.models import load_models, repo_models_path

    return load_models(repo_models_path(root))


def _read_trackers(root: Path) -> object:
    from fr.tracker.model import load_trackers, repo_trackers_path

    return load_trackers(repo_trackers_path(root))


def _read_plan_config(root: Path) -> object:
    from fr.repair import plan_config_path

    return plan_config_path(root).read_text()


def _read_profiles(root: Path) -> object:
    from fr.isolation.types import profiles_config

    return profiles_config(root)


def _read_workflow(root: Path) -> object:
    from fr.workflow.resolve import resolve_workflow

    return resolve_workflow("mine", root, shipped_root=root / "no-shipped").workflow


def _read_strategy(root: Path) -> object:
    from fr.verification.resolve import resolved_strategy_path

    return resolved_strategy_path("candidate", root, shipped_root=root / "no-shipped").name


WORKFLOW = (REPO / "plugins/super-fr/defaults/workflows/fr-goal-light.yaml").read_text()
STRATEGY = (REPO / "plugins/super-fr/defaults/verifications/candidate.yaml").read_text()

READERS = {
    "models": (
        f"{OLD_ARTIFACT_ROOT}/models.yaml",
        ".fr/models.yaml",
        "opencode:\n  hard: m\n",
        _read_models,
    ),
    "trackers": (
        f"{OLD_ARTIFACT_ROOT}/trackers.yaml",
        ".fr/trackers.yaml",
        "github: {}\n",
        _read_trackers,
    ),
    "plan-config": (
        f"{OLD_ARTIFACT_ROOT}/plan-config.yaml",
        ".fr/plan-config.yaml",
        "plan: {}\n",
        _read_plan_config,
    ),
    "profiles": (
        ".devcontainer/fr-profiles.yaml",
        ".fr/profiles.yaml",
        "schema_version: 2\nprofiles: {}\n",
        _read_profiles,
    ),
    "workflow": (
        f"{OLD_ARTIFACT_ROOT}/workflows/mine.yaml",
        ".fr/workflows/mine.yaml",
        WORKFLOW,
        _read_workflow,
    ),
    "verification": (
        f"{OLD_ARTIFACT_ROOT}/verifications/candidate.yaml",
        ".fr/verifications/candidate.yaml",
        STRATEGY,
        _read_strategy,
    ),
}


@pytest.mark.parametrize("kind", sorted(READERS))
def test_a_file_only_at_its_old_path_is_read_with_one_notice(
    root: Path, kind: str, capsys: pytest.CaptureFixture[str]
) -> None:
    old, new, text, read = READERS[kind]
    _put(root, old, text)
    first = read(root)
    second = read(root)
    assert first == second and first not in (None, {}, "")
    err = capsys.readouterr().err
    # a directory kind names its directory, a file kind its file
    assert (
        err.count(NOTICE) == 1 and str(root / old.split("/mine")[0].split("/candidate")[0]) in err
    )


@pytest.mark.parametrize("kind", sorted(READERS))
def test_a_file_at_its_new_path_is_read_silently_and_wins(
    root: Path, kind: str, capsys: pytest.CaptureFixture[str]
) -> None:
    old, new, text, read = READERS[kind]
    _put(root, new, text)
    read(root)
    assert NOTICE not in capsys.readouterr().err


def test_located_prefers_the_new_path_when_both_exist(root: Path) -> None:
    _put(root, f"{OLD_ARTIFACT_ROOT}/models.yaml", "a: {}\n")
    new = _put(root, ".fr/models.yaml", "b: {}\n")
    assert space.located(root, "models") == new


def _validate(root: Path, plan: Path, env: dict[str, str] | None = None) -> Any:
    return subprocess.run(
        ["bash", str(REPO / "scripts/validate-plans.sh"), str(plan)],
        cwd=root,
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin", "HOME": str(root), **(env or {})},
        check=False,
    )


OWNER_MISSING = "missing **Owner:** line in header"


def _old_plan_config(root: Path) -> Path:
    """An old-path plan format that requires an `Owner` header, which the shipped default
    does not: the verdict on a plan without one shows which format was read."""
    _put(
        root,
        f"{OLD_ARTIFACT_ROOT}/plan-config.yaml",
        "header:\n  required:\n    - Status\n    - Owner\n",
    )
    return _put(root, f"{ARTIFACT_ROOT}/plans/2026-01-01-x.md", "# X\n\n**Status:** Not Started\n")


def _open_side_fr(bin_dir: Path, *lines: str) -> Path:
    """A stub `fr` whose `settings paths --shell` says the transition is still open
    (`FR_OLD_PATHS_ENDED=0`, spec 2026-11-28-s1-followups R7): the validator's version
    source, so these tests stay on the pre-9.2 side whatever fr's own version."""
    stub = bin_dir / "fr"
    stub.write_text("#!/bin/sh\n" + "".join(f"echo {line}\n" for line in lines))
    stub.chmod(0o755)
    return stub


def test_validate_plans_reads_the_old_plan_config_with_a_notice(
    root: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Under `repo`, before fr 9.2, the old file is read while only it exists: its rules
    take effect, with the notice."""
    plan = _old_plan_config(root)
    stub = _open_side_fr(
        tmp_path_factory.mktemp("bin"), "FR_PLACEMENT=repo", "FR_OLD_PATHS_ENDED=0"
    )
    env = {"FR_HARNESS_FR": str(stub)}
    done = _validate(root, plan, env)
    assert NOTICE in done.stderr, done.stderr + done.stdout
    assert done.returncode != 0 and OWNER_MISSING in done.stdout + done.stderr
    (root / f"{OLD_ARTIFACT_ROOT}/plan-config.yaml").unlink()
    control = _validate(root, plan, env)  # the shipped default asks for no Owner
    assert control.returncode == 0, control.stdout + control.stderr


@pytest.mark.parametrize("placement", ["quiet", "stealth"])
def test_validate_plans_ignores_the_old_plan_config_under_quiet_and_stealth(
    root: Path, tmp_path_factory: pytest.TempPathFactory, placement: str
) -> None:
    """Lens review l-tests-r1: under quiet and stealth the plan format lives in the
    configuration space, and `fr.config.space.located` never reads the product worktree's
    old file there. With the configuration space's file absent, the validator does not fall
    back to it either: the old file's rules do not take effect."""
    plan = _old_plan_config(root)
    bin_dir = tmp_path_factory.mktemp("bin")
    config_file = bin_dir / "fr-config" / ".fr" / "plan-config.yaml"  # absent
    # from a checkout that is there: the quiet worktree, or the stealth clone above the target
    (bin_dir / "fr-config" / ".git").mkdir(parents=True)
    (bin_dir / ".git").mkdir()
    stub = _open_side_fr(
        bin_dir,
        f"FR_PLACEMENT={placement}",
        f"FR_PLAN_CONFIG_FILE={config_file}",
        "FR_OLD_PATHS_ENDED=0",
    )
    done = _validate(root, plan, {"FR_HARNESS_FR": str(stub)})
    assert NOTICE not in done.stderr, done.stderr
    assert "is ignored under placement " + placement in done.stderr, done.stderr
    assert done.returncode == 0, done.stderr + done.stdout
    assert OWNER_MISSING not in done.stdout + done.stderr


def _remote_ref(root: Path, name: str) -> None:
    """A remote-tracking `origin/<name>` in *root* (one empty commit points it somewhere)."""
    env = {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
        "PATH": "/usr/bin:/bin",
    }
    tree = subprocess.run(
        ["git", "-C", str(root), "mktree"], input="", capture_output=True, text=True, check=True
    ).stdout.strip()
    sha = subprocess.run(
        ["git", "-C", str(root), "commit-tree", tree, "-m", "x"],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    ).stdout.strip()
    subprocess.run(
        ["git", "-C", str(root), "update-ref", f"refs/remotes/origin/{name}", sha], check=True
    )


@pytest.mark.parametrize("branch", ["fr-config", "fr"])
def test_validate_plans_without_fr_reads_no_old_file_beside_a_configuration_branch(
    root: Path, branch: str
) -> None:
    """Verification v-r2: with no `fr` to name the placement, the old file is read only when
    the placement is certainly `repo`. A fetched `origin/fr-config` or `origin/fr` says it
    may be quiet or stealth, so the old file's rules do not take effect. With `origin/fr`
    alone the format itself is not here: the named plan is refused, and the fetch named."""
    plan = _old_plan_config(root)
    _remote_ref(root, branch)
    done = _validate(root, plan)
    assert NOTICE not in done.stderr, done.stderr
    assert "is ignored" in done.stderr, done.stderr
    assert done.returncode == (0 if branch == "fr-config" else 2), done.stderr + done.stdout
    assert ("git fetch origin fr-config" in done.stderr) is (branch == "fr")
    assert OWNER_MISSING not in done.stdout + done.stderr


def test_validate_plans_whose_fr_fails_reads_no_old_file_beside_a_configuration_branch(
    root: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """v-r2: an `fr settings paths` that fails without a refusal names no placement either."""
    plan = _old_plan_config(root)
    _remote_ref(root, "fr-config")
    stub = tmp_path_factory.mktemp("bin") / "fr"
    stub.write_text("#!/bin/sh\necho boom >&2\nexit 1\n")
    stub.chmod(0o755)
    done = _validate(root, plan, {"FR_HARNESS_FR": str(stub)})
    assert NOTICE not in done.stderr, done.stderr
    assert OWNER_MISSING not in done.stdout + done.stderr
