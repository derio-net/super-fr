"""The one pinned TypeScript build (spec 2026-12-15-omp-harness R5, §C).

`.bun-version` at the repo root pins bun; `scripts/build-ts.sh` reads it and refuses any
other installed bun, and CI's setup-bun steps read the same file. No workflow names a bun
version of its own, so the pin cannot drift between the script and CI.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.own_artifacts

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "build-ts.sh"
PIN = REPO_ROOT / ".bun-version"
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
BASH = shutil.which("bash") or "/bin/bash"


def _stub_bun(tmp_path: Path, version: str) -> Path:
    """A `bun` on PATH that reports *version* and records any other call."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    bun = bin_dir / "bun"
    log = tmp_path / "bun-calls"
    bun.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = "--version" ]; then echo {version}; exit 0; fi\n'
        f'echo "$@" >> "{log}"\n'
        "exit 0\n"
    )
    bun.chmod(0o755)
    return bin_dir


def _run(*args: str, path: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [BASH, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": path, "HOME": "/nonexistent"},
    )


def test_the_pin_is_one_exact_version() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+\n", PIN.read_text()), PIN.read_text()


def test_another_bun_version_is_refused_before_anything_is_built(tmp_path: Path) -> None:
    pinned = PIN.read_text().strip()
    stub = _stub_bun(tmp_path, "0.0.1")
    out = tmp_path / "out"
    result = _run("opencode", "--out", str(out), path=f"{stub}:/usr/bin:/bin")
    assert result.returncode != 0
    assert ".bun-version" in result.stderr
    assert pinned in result.stderr and "0.0.1" in result.stderr
    assert not out.exists()
    assert not (tmp_path / "bun-calls").exists(), "bun build ran despite the refusal"


def test_no_bun_at_all_is_refused(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    for tool in ("dirname", "cat", "tr", "mktemp", "rm", "mkdir", "cp", "cmp", "basename"):
        found = shutil.which(tool)
        if found:
            (empty / tool).symlink_to(found)
    result = _run("opencode", "--out", str(tmp_path / "out"), path=str(empty))
    assert result.returncode != 0
    assert "bun" in result.stderr


@pytest.mark.parametrize(
    "args", [(), ("frobnicate",), ("opencode", "--frobnicate"), ("opencode", "--out")]
)
def test_a_bad_invocation_fails_loudly(tmp_path: Path, args: tuple[str, ...]) -> None:
    stub = _stub_bun(tmp_path, PIN.read_text().strip())
    result = _run(*args, path=f"{stub}:/usr/bin:/bin")
    assert result.returncode != 0
    assert "usage" in result.stderr


def _setup_bun_steps() -> list[tuple[str, dict[str, object]]]:
    steps = []
    for workflow in sorted(WORKFLOWS.glob("*.yml")):
        data = yaml.safe_load(workflow.read_text())
        for job in (data.get("jobs") or {}).values():
            for step in job.get("steps") or []:
                if str(step.get("uses", "")).startswith("oven-sh/setup-bun@"):
                    steps.append((workflow.name, step))
    return steps


def test_every_setup_bun_step_reads_the_pin_file() -> None:
    steps = _setup_bun_steps()
    assert steps, "CI installs bun somewhere"
    for name, step in steps:
        assert step.get("with") == {"bun-version-file": ".bun-version"}, (name, step)


def test_no_workflow_names_a_bun_version_itself() -> None:
    for workflow in sorted(WORKFLOWS.glob("*.yml")):
        assert not re.search(r"^\s*bun-version\s*:", workflow.read_text(), re.M), workflow.name


def _uses(workflow: str, job: str) -> list[str]:
    data = yaml.safe_load((WORKFLOWS / workflow).read_text())
    return [str(s.get("uses", "")) for s in data["jobs"][job]["steps"]]


def _runs(workflow: str, job: str) -> list[str]:
    data = yaml.safe_load((WORKFLOWS / workflow).read_text())
    return [str(s.get("run", "")) for s in data["jobs"][job]["steps"]]


def test_ci_bun_job_rebuilds_the_committed_opencode_bundles() -> None:
    """The committed dist/ is byte-checked against a fresh build on the pinned bun (p2-r1)."""
    assert any(u.startswith("oven-sh/setup-bun@") for u in _uses("ci.yml", "opencode-plugin-test"))
    assert any(
        "scripts/build-ts.sh opencode --check" in r for r in _runs("ci.yml", "opencode-plugin-test")
    )


def test_ci_bun_job_tests_the_omp_extension_and_rebuilds_its_bundle() -> None:
    """The omp extension is typechecked and tested, and the committed fr-omp.js is byte-checked
    against a fresh build (spec 2026-12-15-omp-harness R5)."""
    data = yaml.safe_load((WORKFLOWS / "ci.yml").read_text())
    steps = data["jobs"]["opencode-plugin-test"]["steps"]
    omp_dir = "packages/fr-omp-extension"
    in_omp = [str(s.get("run", "")) for s in steps if s.get("working-directory") == omp_dir]
    assert "bun install --frozen-lockfile" in in_omp
    assert "bunx tsc --noEmit" in in_omp
    assert "bun test" in in_omp
    assert any(
        "scripts/build-ts.sh omp --check" in r for r in _runs("ci.yml", "opencode-plugin-test")
    )


def test_ci_bun_job_runs_the_approval_guard_scenario_and_never_skips_it() -> None:
    steps = yaml.safe_load((WORKFLOWS / "ci.yml").read_text())["jobs"]["opencode-plugin-test"]
    (step,) = [s for s in steps["steps"] if "approval_shell_guard" in str(s.get("run", ""))]
    assert "-m scenario" in step["run"] and step["env"] == {"FR_REQUIRE_BUN": "1"}
    # `.fr/candidate-install` is on origin/fr-config, which a shallow checkout does not fetch
    assert steps["steps"][0]["with"]["fetch-depth"] == 0


def test_python_test_jobs_need_no_bun() -> None:
    """Delivery copies the committed bundles, so no Python test job installs bun for it."""
    for workflow, job in (("ci.yml", "test"), ("ci.yml", "scoped-tests")):
        assert not any(u.startswith("oven-sh/setup-bun@") for u in _uses(workflow, job)), (
            workflow,
            job,
        )
