"""validate-plans.sh's read of `fr settings paths --shell` (review p2-r1): fall back to the
repo literals only for an absent or too-old `fr`; a refusal from `fr` is the script's own."""

from __future__ import annotations

import json
import os
import shlex
import stat
import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, OLD_ARTIFACT_ROOT

pytestmark = pytest.mark.own_artifacts

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "validate-plans.sh"


def _fake_fr(bindir: Path, body: str) -> None:
    bindir.mkdir(exist_ok=True)
    fr = bindir / "fr"
    fr.write_text("#!/bin/sh\n" + body)
    fr.chmod(fr.stat().st_mode | stat.S_IEXEC)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / f"{ARTIFACT_ROOT}/plans").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    return root


def _run(repo: Path, bindir: Path | None) -> subprocess.CompletedProcess[str]:
    path = f"{bindir}:" if bindir else ""
    # /usr/bin:/bin keeps git/sed; a real `fr` is never on it.
    env = {"PATH": path + "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin", "HOME": str(repo)}
    env.pop("FR_REPO_ROOT", None)
    return subprocess.run(
        ["bash", str(SCRIPT)], cwd=repo, env=env, capture_output=True, text=True, check=False
    )


def test_fr_absent_falls_back_to_the_literals(repo: Path) -> None:
    res = _run(repo, None)
    assert res.returncode == 0, res.stderr


def test_an_old_fr_without_the_subcommand_falls_back(repo: Path, tmp_path: Path) -> None:
    _fake_fr(tmp_path / "bin", "echo \"Error: No such command 'paths'.\" >&2\nexit 2\n")
    res = _run(repo, tmp_path / "bin")
    assert res.returncode == 0, res.stderr


def test_a_refusing_fr_fails_the_script_with_its_message(repo: Path, tmp_path: Path) -> None:
    _fake_fr(
        tmp_path / "bin",
        "echo 'fr settings paths: refused: placement: quiet is not yet available' >&2\nexit 2\n",
    )
    res = _run(repo, tmp_path / "bin")
    assert res.returncode != 0
    assert "placement: quiet is not yet available" in res.stderr


def test_a_working_fr_supplies_the_directories(repo: Path, tmp_path: Path) -> None:
    other = tmp_path / "elsewhere"
    (other / "plans").mkdir(parents=True)
    (other / "plans" / "2026-01-01-x").mkdir()
    _fake_fr(
        tmp_path / "bin",
        f"echo \"FR_PLANS_DIR='{other}/plans'\"\n"
        f"echo \"FR_PLAN_CONFIG_FILE='{other}/none.yaml'\"\n"
        "if [ -n \"${FR_REPO_ROOT:-}\" ]; then echo 'FR_REPO_ROOT leaked' >&2; exit 5; fi\n",
    )
    res = _run(repo, tmp_path / "bin")
    assert res.returncode == 0, res.stderr
    assert os.path.isdir(other / "plans")


# --- review pr1431-r7: only an explicit placement refusal is fatal ------------------


def _repo_with_a_plan(root: Path) -> Path:
    """A repo-placement checkout holding one plan with no header, so the validator must
    actually read the literal plans dir to fail: `exit 1` proves it validated."""
    plan = root / f"{ARTIFACT_ROOT}/plans/2026-01-01-x.md"
    plan.write_text("# x\n")
    return plan


@pytest.mark.parametrize(
    "body",
    [
        "echo 'Traceback (most recent call last): garbage' >&2\necho 'FR_PLANS_DIR=$(touch /x)'\n"
        "exit 1\n",
        "echo 'fr: refusing — two fr binaries serve this session (super-fr#746).' >&2\nexit 2\n",
        "echo 'Usage: fr settings paths [OPTIONS]' >&2\necho \"No such option: --no-create\" >&2\n"
        "exit 2\n",
    ],
    ids=["broken", "identity-refusing", "unknown-option"],
)
def test_an_fr_that_gives_no_answer_still_validates_the_literals(
    repo: Path, tmp_path: Path, body: str
) -> None:
    _repo_with_a_plan(repo)
    _fake_fr(tmp_path / "bin", body)
    res = _run(repo, tmp_path / "bin")
    assert res.returncode == 1, (res.returncode, res.stdout, res.stderr)
    assert "2026-01-01-x" in res.stdout + res.stderr


def test_a_missing_fr_still_validates_the_literals(repo: Path) -> None:
    _repo_with_a_plan(repo)
    res = _run(repo, None)
    assert res.returncode == 1, (res.stdout, res.stderr)


def test_fr_is_asked_with_no_create(repo: Path, tmp_path: Path) -> None:
    log = tmp_path / "argv.log"
    _fake_fr(tmp_path / "bin", f'echo "$*" >> "{log}"\n')
    assert _run(repo, tmp_path / "bin").returncode == 0
    assert log.read_text().strip() == "settings paths --shell --no-create"


def test_a_relative_path_fr_is_never_run(repo: Path, tmp_path: Path) -> None:
    """Resolved like the hooks: only absolute PATH entries (or an absolute pin) count."""
    ran = tmp_path / "ran"
    (repo / "bin").mkdir()
    planted = repo / "bin" / "fr"
    planted.write_text(f'#!/bin/sh\ntouch "{ran}"\n')
    planted.chmod(0o755)
    env = {"PATH": "bin:/usr/bin:/bin", "HOME": str(repo)}
    res = subprocess.run(
        ["bash", str(SCRIPT)], cwd=repo, env=env, capture_output=True, text=True, check=False
    )
    assert res.returncode == 0, res.stderr
    assert not ran.exists()


def test_an_absolute_fr_harness_pin_is_used(repo: Path, tmp_path: Path) -> None:
    log = tmp_path / "pin.log"
    _fake_fr(tmp_path / "pin", f'echo pinned >> "{log}"\n')
    env = {"PATH": "/usr/bin:/bin", "HOME": str(repo), "FR_HARNESS_FR": str(tmp_path / "pin/fr")}
    res = subprocess.run(
        ["bash", str(SCRIPT)], cwd=repo, env=env, capture_output=True, text=True, check=False
    )
    assert res.returncode == 0, res.stderr
    assert log.read_text().strip() == "pinned"


def test_a_real_placement_refusal_is_recognised(repo: Path, tmp_path: Path) -> None:
    """The real `fr`'s refusal starts with the stable prefix the validator keys on."""
    from fr.commands.settings_cmd import PATHS_REFUSAL_PREFIX

    _fake_fr(
        tmp_path / "bin",
        f"echo '{PATHS_REFUSAL_PREFIX}placement stealth: no' >&2\nexit 2\n",
    )
    res = _run(repo, tmp_path / "bin")
    assert res.returncode == 2
    assert "placement stealth: no" in res.stderr
    assert PATHS_REFUSAL_PREFIX.startswith("fr settings paths: refused")


def test_under_quiet_the_validator_creates_no_fr_branch_or_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real fr, asked with --no-create: no local `fr` branch, no `fr` worktree. The
    validator exits 0 after an fr that crashed too, so fr is asked through a recorder and the
    test reads fr's own answer: it ran, exited 0 and said quiet (gh#1966)."""
    import sys

    from tests.unit.settings_repo import git, make_repo
    from tests.unit.test_placement_quiet import QUIET, push_quiet_switch

    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    git(root, "checkout", "-q", "-b", "feat/q")
    # a plan the validator would refuse, at the repo layout's literal directory: under quiet
    # an empty answer must not send the validator back to the product checkout (t8-5)
    stray = root / ARTIFACT_ROOT / "plans"
    stray.mkdir(parents=True)
    (stray / "broken.md").write_text("not a plan\n")
    fr_bin = Path(sys.executable).parent / "fr"
    assert fr_bin.is_file()
    answer, code = tmp_path / "answer", tmp_path / "code"
    _fake_fr(
        tmp_path / "bin",
        f'"{fr_bin}" "$@" >"{answer}"\nrc=$?\necho "$rc" >>"{code}"\ncat "{answer}"\nexit "$rc"\n',
    )
    env = {
        "PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin",
        "HOME": str(home),
        "FR_SKIP_IDENTITY": "1",
        "FR_SKIP_MIGRATION": "1",
        # The built-from-scratch env must still carry the side of S1's gate the session
        # tests (`--fr-ended`), or the child fr runs the open side until the release bumps it.
        **{k: v for k, v in os.environ.items() if k == "FR_OLD_PATHS"},
    }
    res = subprocess.run(
        ["bash", str(SCRIPT)], cwd=root, env=env, capture_output=True, text=True, check=False
    )
    assert res.returncode == 0, (res.stdout, res.stderr)
    assert code.read_text().split() == ["0"]  # fr was asked once, and did not fail
    said = answer.read_text().splitlines()
    assert "FR_PLACEMENT=quiet" in said, said
    plans = next(ln for ln in said if ln.startswith("FR_PLANS_DIR="))
    # the branch has no feature yet, so fr names no plans directory (t8-5), and the
    # validator reads none: not the repo literal, where the broken plan sits
    assert plans == "FR_PLANS_DIR=''", plans
    assert "broken.md" not in res.stderr + res.stdout
    branches = git(root, "branch", "--list", "fr").strip()
    assert branches == ""
    assert not (home / ".cache" / "fr" / "worktrees").exists()
    assert len(git(root, "worktree", "list", "--porcelain").split("worktree ")) == 2


# --- spec 2026-11-28-s1-followups R7: the old plan-config past S1's transition ------------

OLD_PROFILE = 'plan:\n  filename: "YYYY-MM-DD--{layer}--{details}.md"\n'


def _repo_with_only_the_old_plan_config(root: Path) -> None:
    """A plan whose name passes the default profile and fails the old file's `{layer}` one,
    so the exit code says which profile validated it."""
    # The configuration kinds lived below the OLD root (LEGACY_CONFIG).
    (root / f"{OLD_ARTIFACT_ROOT}").mkdir(parents=True, exist_ok=True)
    (root / f"{OLD_ARTIFACT_ROOT}/plan-config.yaml").write_text(OLD_PROFILE)
    (root / f"{ARTIFACT_ROOT}/plans/2026-01-01-x.md").write_text("# x\n\n**Status:** Draft\n")


def _paths_fr(bindir: Path, ended: str | None) -> None:
    line = "" if ended is None else f"echo FR_OLD_PATHS_ENDED={ended}\n"
    _fake_fr(bindir, "echo FR_PLACEMENT=repo\n" + line)


@pytest.mark.parametrize("ended", ["1", None], ids=["ended", "key-absent"])
def test_past_the_end_the_old_plan_config_is_ignored_with_one_line(
    repo: Path, tmp_path: Path, ended: str | None
) -> None:
    _repo_with_only_the_old_plan_config(repo)
    _paths_fr(tmp_path / "bin", ended)
    res = _run(repo, tmp_path / "bin")
    assert res.returncode == 0, (res.stdout, res.stderr)
    lines = [ln for ln in res.stderr.splitlines() if "plan-config.yaml" in ln]
    assert len(lines) == 1, res.stderr
    assert "fr migrate artifacts --yes" in lines[0]
    assert "ignored" in lines[0]


def test_before_the_end_the_old_plan_config_is_read(repo: Path, tmp_path: Path) -> None:
    _repo_with_only_the_old_plan_config(repo)
    _paths_fr(tmp_path / "bin", "0")
    res = _run(repo, tmp_path / "bin")
    assert res.returncode == 1, (res.stdout, res.stderr)
    assert "malformed filename" in res.stderr
    assert "old location" in res.stderr


def test_without_a_usable_fr_the_transition_counts_as_ended(repo: Path) -> None:
    _repo_with_only_the_old_plan_config(repo)
    res = _run(repo, None)
    assert res.returncode == 0, (res.stdout, res.stderr)
    assert "fr migrate artifacts --yes" in res.stderr


# --- R48: the fr-absent fallback reads the new root, and the old one while only it exists ---


def test_without_fr_the_validator_reads_the_new_root(repo: Path) -> None:
    _repo_with_a_plan(repo)  # below docs/fr
    res = _run(repo, None)
    assert res.returncode == 1, (res.stdout, res.stderr)
    assert "2026-01-01-x" in res.stdout + res.stderr


@pytest.mark.parametrize("answers", [False, True], ids=["fr-absent", "fr-answers-repo"])
def test_a_repo_still_on_the_old_root_is_refused(tmp_path: Path, answers: bool) -> None:
    """R48, review p2-r1: like every reader, the validator refuses a repo whose artifacts sit
    only below the old root, exit 2, naming `fr migrate artifacts --yes`, whether or not an
    `fr` answered: validating the empty new root would report nothing."""
    root = tmp_path / "old"
    (root / f"{OLD_ARTIFACT_ROOT}/plans").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (root / f"{OLD_ARTIFACT_ROOT}/plans/2026-01-01-x.md").write_text("# x\n")
    bindir = tmp_path / "bin" if answers else None
    if bindir is not None:
        _paths_fr(bindir, "0")
    res = _run(root, bindir)
    assert res.returncode == 2, (res.stdout, res.stderr)
    assert "fr migrate artifacts --yes" in res.stderr
    assert OLD_ARTIFACT_ROOT in res.stderr


def test_an_old_root_holding_only_configuration_is_not_refused(repo: Path) -> None:
    """The configuration kinds' old files below the old root are no artifacts: only their
    movers read them, and the new root exists."""
    _repo_with_only_the_old_plan_config(repo)
    (repo / f"{ARTIFACT_ROOT}").mkdir(exist_ok=True)
    res = _run(repo, None)
    assert res.returncode != 2, (res.stdout, res.stderr)


# --- gh#2071: the repo literals are the `repo` placement's alone ----------------------------

BUNDLED = SCRIPT.parents[1] / "packages/fr/src/fr/data/validate-plans.sh"
LITERAL_DIRS = ("plans", "implemented/plans", "archived-plans")
NO_ANSWER = {
    "fr-missing": None,
    "fr-crashes": "echo 'Traceback: garbage' >&2\nexit 1\n",
    "fr-exits-2-unclassified": "echo 'Usage: fr settings paths [OPTIONS]' >&2\nexit 2\n",
    "fr-answers-nothing": "exit 0\n",
    # fr's own git lookup failed in a repo the script can see (review d-r8)
    "fr-sees-no-repo": "echo FR_PLACEMENT=none\n",
}


@pytest.fixture(params=[SCRIPT, BUNDLED], ids=["canonical", "bundled"])
def script(request: pytest.FixtureRequest) -> Path:
    return request.param


def _stale_plans(root: Path, dirs: tuple[str, ...] = LITERAL_DIRS) -> list[str]:
    """One header-less plan per product directory: validating a directory names its plan."""
    names = []
    for i, rel in enumerate(dirs, 1):
        name = f"2026-01-0{i}-stale"
        directory = root / ARTIFACT_ROOT / rel
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{name}.md").write_text("# x\n")
        names.append(name)
    return names


def _fetched_ref(root: Path, name: str) -> None:
    ident = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(
        ["git", *ident, "commit", "-q", "--allow-empty", "-m", "x"], cwd=root, check=True
    )
    subprocess.run(
        ["git", "update-ref", f"refs/remotes/origin/{name}", "HEAD"], cwd=root, check=True
    )


def _run_script(
    script: Path,
    repo: Path,
    bindir: Path | None,
    *args: str,
    exported: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    path = f"{bindir}:" if bindir else ""
    env = {"PATH": path + "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin", "HOME": str(repo)}
    env |= exported or {}
    return subprocess.run(
        ["bash", str(script), *args], cwd=repo, env=env, capture_output=True, text=True, check=False
    )


def _bindir(tmp_path: Path, body: str | None) -> Path | None:
    if body is None:
        return None
    _fake_fr(tmp_path / "bin", body)
    return tmp_path / "bin"


@pytest.mark.parametrize("ref", ["fr-config", "fr"])
@pytest.mark.parametrize("body", NO_ANSWER.values(), ids=NO_ANSWER.keys())
def test_an_unknown_placement_reads_no_product_plans_and_says_so(
    repo: Path, tmp_path: Path, script: Path, body: str | None, ref: str
) -> None:
    stale = _stale_plans(repo)
    _fetched_ref(repo, ref)
    res = _run_script(script, repo, _bindir(tmp_path, body))
    assert res.returncode == 0, (res.stdout, res.stderr)
    assert not [name for name in stale if name in res.stdout + res.stderr]
    said = [ln for ln in res.stderr.splitlines() if "ignored under placement unknown" in ln]
    assert len(said) == 1, res.stderr
    assert f"origin/{ref} exists" in said[0]


@pytest.mark.parametrize("placement", ["quiet", "stealth"])
@pytest.mark.parametrize("feature", [False, True], ids=["no-feature", "feature"])
def test_a_known_placement_off_the_product_reads_only_the_directories_fr_names(
    repo: Path, tmp_path: Path, script: Path, placement: str, feature: bool
) -> None:
    """fr names no archive directory under quiet and stealth, so none is read there."""
    stale = _stale_plans(repo)
    plans = tmp_path / "space/plans"
    plans.mkdir(parents=True)
    (plans / "2026-02-01-live.md").write_text("# x\n")
    answer = f"echo \"FR_PLANS_DIR='{plans if feature else ''}'\"\n"
    bindir = _bindir(tmp_path, f"echo FR_PLACEMENT={placement}\n" + answer)
    res = _run_script(script, repo, bindir)
    assert res.returncode == (1 if feature else 0), (res.stdout, res.stderr)
    assert ("2026-02-01-live" in res.stderr) is feature
    assert not [name for name in stale if name in res.stdout + res.stderr]


@pytest.mark.parametrize("body", [None, "echo FR_PLACEMENT=repo\n"], ids=["no-fr", "repo"])
def test_the_repo_placement_still_reads_every_product_plans_directory(
    repo: Path, tmp_path: Path, script: Path, body: str | None
) -> None:
    stale = _stale_plans(repo)
    if body is not None:
        # fr's own answer wins over a fetched branch: only an unnamed placement is unknown
        _fetched_ref(repo, "fr")
    res = _run_script(script, repo, _bindir(tmp_path, body))
    assert res.returncode == 1, (res.stdout, res.stderr)
    assert [name for name in stale if name in res.stderr] == stale


def test_outside_a_git_repo_the_directory_s_own_plans_are_read(
    tmp_path: Path, script: Path
) -> None:
    """There fr answers `FR_PLACEMENT=none` and nothing else (review d-r1)."""
    root = tmp_path / "plain"
    stale = _stale_plans(root)
    res = _run_script(script, root, _bindir(tmp_path, "echo FR_PLACEMENT=none\n"))
    assert res.returncode == 1, (res.stdout, res.stderr)
    assert [name for name in stale if name in res.stderr] == stale


@pytest.mark.parametrize("body", [None, "echo FR_PLACEMENT=quiet\n"], ids=["unknown", "quiet"])
def test_exported_directory_variables_do_not_bring_the_product_plans_back(
    repo: Path, tmp_path: Path, script: Path, body: str | None
) -> None:
    """Only fr's answer names a directory, never the caller's environment (review d-r3)."""
    _stale_plans(repo)
    _fetched_ref(repo, "fr")
    keys = ("FR_PLANS_DIR", "FR_ARCHIVED_PLANS_DIR", "FR_LEGACY_ARCHIVED_PLANS_DIR")
    exported = {
        key: str(repo / ARTIFACT_ROOT / rel) for key, rel in zip(keys, LITERAL_DIRS, strict=True)
    }
    res = _run_script(script, repo, _bindir(tmp_path, body), exported=exported)
    assert res.returncode == 0, (res.stdout, res.stderr)


def test_a_refusal_still_fails_with_a_fetched_configuration_branch(
    repo: Path, tmp_path: Path, script: Path
) -> None:
    _stale_plans(repo)
    _fetched_ref(repo, "fr-config")
    bindir = _bindir(tmp_path, "echo 'fr settings paths: refused: no' >&2\nexit 2\n")
    res = _run_script(script, repo, bindir)
    assert res.returncode == 2, (res.stdout, res.stderr)
    assert res.stderr.strip() == "fr settings paths: refused: no"


def test_a_plan_named_on_the_command_line_is_validated_under_an_unknown_placement(
    repo: Path, script: Path
) -> None:
    _stale_plans(repo)
    _fetched_ref(repo, "fr-config")
    named = f"{ARTIFACT_ROOT}/plans/2026-01-01-stale.md"
    res = _run_script(script, repo, None, named)
    assert res.returncode == 1, (res.stdout, res.stderr)
    assert "2026-01-01-stale" in res.stderr
    assert "ignored under placement" not in res.stderr


# --- super-fr#2163, #2164: the workspace marker, and an exported format file -----------------


def _marker(root: Path, placement: str | None, indent: int | None = 2) -> None:
    """The `.fr-isolation` marker `fr isolation up` writes."""
    data = {"toplevel": str(root), "branch": "feat/x", "mode": "worktree", "target": "worktree"}
    if placement is not None:
        data["placement"] = placement
    (root / ".fr-isolation").write_text(json.dumps(data, indent=indent) + "\n")


@pytest.mark.parametrize("placement", ["stealth", "quiet"])
@pytest.mark.parametrize("body", NO_ANSWER.values(), ids=NO_ANSWER.keys())
def test_a_marker_off_the_product_reads_no_product_plans_and_says_so(
    repo: Path, tmp_path: Path, script: Path, body: str | None, placement: str
) -> None:
    """Stealth leaves no ref in the product: only the marker tells (super-fr#2163)."""
    stale = _stale_plans(repo)
    _marker(repo, placement)
    res = _run_script(script, repo, _bindir(tmp_path, body))
    assert res.returncode == 0, (res.stdout, res.stderr)
    assert not [name for name in stale if name in res.stdout + res.stderr]
    said = [ln for ln in res.stderr.splitlines() if "ignored under placement unknown" in ln]
    assert len(said) == 1, res.stderr
    assert ".fr-isolation" in said[0] and placement in said[0]


def test_a_one_line_marker_is_read_too(repo: Path, script: Path) -> None:
    _stale_plans(repo)
    _marker(repo, "stealth", indent=None)
    assert _run_script(script, repo, None).returncode == 0


@pytest.mark.parametrize("placement", ["repo", None], ids=["repo", "no-placement"])
def test_a_marker_of_the_repo_placement_keeps_the_product_plans(
    repo: Path, script: Path, placement: str | None
) -> None:
    stale = _stale_plans(repo)
    _marker(repo, placement)
    res = _run_script(script, repo, None)
    assert res.returncode == 1, (res.stdout, res.stderr)
    assert [name for name in stale if name in res.stderr] == stale


def test_fr_s_answer_wins_over_the_marker(repo: Path, tmp_path: Path, script: Path) -> None:
    _stale_plans(repo)
    _marker(repo, "stealth")
    res = _run_script(script, repo, _bindir(tmp_path, "echo FR_PLACEMENT=repo\n"))
    assert res.returncode == 1, (res.stdout, res.stderr)


@pytest.mark.parametrize("product_branch", [False, True], ids=["no-ref", "product-is-quiet"])
def test_a_plan_named_in_a_stealth_workspace_is_not_judged_by_the_product_s_format(
    repo: Path, tmp_path: Path, script: Path, product_branch: bool
) -> None:
    """The format of a stealth plan is in the tracking repo: without fr it cannot be read."""
    _marker(repo, "stealth")
    if product_branch:
        _fetched_ref(repo, "fr-config")
    (repo / ".fr").mkdir()
    (repo / ".fr/plan-config.yaml").write_text(OLD_PROFILE)
    plan = tmp_path / "2026-01-01-x.md"
    plan.write_text("# x\n\n**Status:** Draft\n")
    res = _run_script(script, repo, None, str(plan))
    assert res.returncode == 2, (res.stdout, res.stderr)
    assert "cannot read the plan format" in res.stderr and "--profile" in res.stderr
    default = tmp_path / "format.yaml"
    default.write_text("header:\n  required:\n    - Status\n")
    res = _run_script(script, repo, None, "--profile", str(default), str(plan))
    assert res.returncode == 0, (res.stdout, res.stderr)  # judged by the named format alone


@pytest.mark.parametrize("told_by", ["marker", "origin/fr"])
def test_a_plan_named_in_a_quiet_workspace_needs_the_fetched_format(
    repo: Path, tmp_path: Path, script: Path, told_by: str
) -> None:
    """The product's own file is not the format under quiet: the fetch is named instead."""
    if told_by == "marker":
        _marker(repo, "quiet")
    else:
        _fetched_ref(repo, "fr")
    (repo / ".fr").mkdir()
    (repo / ".fr/plan-config.yaml").write_text(OLD_PROFILE)
    plan = tmp_path / "2026-01-01-x.md"
    plan.write_text("# x\n\n**Status:** Draft\n")
    res = _run_script(script, repo, None, str(plan))
    assert res.returncode == 2, (res.stdout, res.stderr)
    assert "git fetch origin fr-config" in res.stderr


@pytest.mark.parametrize("name", ["o'brien", "it's 'two' of them", "plain"])
def test_a_path_with_an_apostrophe_is_read_as_fr_names_it(
    repo: Path, tmp_path: Path, script: Path, name: str
) -> None:
    """Review d-r14: such a path was dropped, and the product's format filled in for it."""
    space = tmp_path / name
    (space / ".fr").mkdir(parents=True)
    (space / ".git").mkdir()
    (space / "plans").mkdir()
    (space / ".fr/plan-config.yaml").write_text(OLD_PROFILE)
    (space / "plans/2026-01-01--gitops--x.md").write_text("# x\n\n**Status:** Draft\n")
    (space / "plans/2026-01-01-y.md").write_text("# y\n\n**Status:** Draft\n")
    answer = tmp_path / "answer"
    answer.write_text(
        "FR_PLACEMENT=quiet\n"
        f"FR_PLANS_DIR={shlex.quote(str(space / 'plans'))}\n"
        f"FR_PLAN_CONFIG_FILE={shlex.quote(str(space / '.fr/plan-config.yaml'))}\n"
    )
    res = _run_script(script, repo, _bindir(tmp_path, f"cat '{answer}'\n"))
    assert res.returncode == 1, (res.stdout, res.stderr)
    assert "2026-01-01-y: malformed" in res.stderr and "gitops" not in res.stderr


@pytest.mark.parametrize("marked", [False, True], ids=["no-marker", "quiet-marker"])
def test_a_configuration_branch_without_a_format_means_the_default_one(
    repo: Path, tmp_path: Path, script: Path, marked: bool
) -> None:
    """Review d-r13: a product file left behind does not fill in for it."""
    if marked:
        _marker(repo, "quiet")
    _fetched_ref(repo, "fr-config")
    (repo / ".fr").mkdir()
    (repo / ".fr/plan-config.yaml").write_text(OLD_PROFILE)
    plan = tmp_path / "2026-01-01-x.md"
    plan.write_text("# x\n\n**Status:** Draft\n")
    res = _run_script(script, repo, None, str(plan))
    assert res.returncode == 0, (res.stdout, res.stderr)


@pytest.mark.parametrize("body", NO_ANSWER.values(), ids=NO_ANSWER.keys())
@pytest.mark.parametrize("own", [False, True], ids=["default-format", "own-format"])
def test_an_exported_plan_format_never_selects_the_rules(
    repo: Path, tmp_path: Path, script: Path, body: str | None, own: bool
) -> None:
    """Only fr's answer or this repo's own file names the format (super-fr#2164)."""
    other = tmp_path / "other.yaml"
    other.write_text(OLD_PROFILE)
    name = "2026-01-01-x"
    if own:  # the repo asks for a layer, the exported file does not
        (repo / ".fr").mkdir()
        (repo / ".fr/plan-config.yaml").write_text(OLD_PROFILE)
        other.write_text('plan:\n  filename: "YYYY-MM-DD-{name}.md"\n')
        name = "2026-01-01--gitops--x"
    (repo / ARTIFACT_ROOT / f"plans/{name}.md").write_text("# x\n\n**Status:** Draft\n")
    exported = {"FR_PLAN_CONFIG_FILE": str(other)}
    res = _run_script(script, repo, _bindir(tmp_path, body), exported=exported)
    assert res.returncode == 0, (res.stdout, res.stderr)
