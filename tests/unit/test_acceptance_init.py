"""Phase 5 — fr acceptance init (scaffold) + backfill emitter + trap-7 gate."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.acceptance_helpers import make_repo, row, write_fragments
from tests.unit.config_paths import profiles_file

runner = CliRunner()


def _repo(tmp_path: Path) -> Path:
    root = tmp_path / "own"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(
        ["git", "remote", "add", "origin", "https://github.com/derio-net/own.git"],
        cwd=root,
        check=True,
    )
    return root


def _invoke(root: Path, monkeypatch: pytest.MonkeyPatch, *args: str):
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    return runner.invoke(app, ["acceptance", *args])


# ── T1: init scaffolding ───────────────────────────────────────────────────


def test_init_scaffolds_all_artifacts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The fragments directory (no fragment: `add` writes the first; spec 2026-11-04
    R16), the rule, the workflow, the gitignore line — and no matrix, no report (R19,
    R20)."""
    root = _repo(tmp_path)
    result = _invoke(root, monkeypatch, "init", "--with-ci")
    assert result.exit_code == 0, result.output

    features = root / "docs" / "acceptance" / "features"
    assert features.is_dir() and (features / ".gitkeep").is_file()
    assert not list(features.glob("*.yaml"))
    assert not (root / "docs" / "acceptance" / "matrix.yaml").exists()

    rule = (root / ".claude" / "rules" / "acceptance-matrix.md").read_text()
    assert "SAME PR" in rule
    assert "not-implemented" in rule and "unwired" in rule  # the status ladder
    assert "docs/acceptance/features/" in rule

    d = root / "docs" / "acceptance"
    assert not list(d.glob("report*")), "reports are derived, never committed"
    gi = (root / ".gitignore").read_text()
    assert "docs/acceptance/report.html" in gi  # ad-hoc report.html is gitignored

    assert (root / ".github" / "workflows" / "acceptance-report.yml").exists()


def test_init_skeleton_passes_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _repo(tmp_path)
    assert _invoke(root, monkeypatch, "init").exit_code == 0
    result = _invoke(root, monkeypatch, "check")
    assert result.exit_code == 0, result.output


def test_init_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _repo(tmp_path)
    # The re-run carries no flag: the workflow the first run wrote is CI now.
    assert _invoke(root, monkeypatch, "init", "--with-ci").exit_code == 0
    snapshot = {
        p: (root / p).read_text()
        for p in (
            "docs/acceptance/features/.gitkeep",
            ".claude/rules/acceptance-matrix.md",
            ".gitignore",
            ".github/workflows/acceptance-report.yml",
        )
    }
    result = _invoke(root, monkeypatch, "init")
    assert result.exit_code == 0
    for p, text in snapshot.items():
        assert (root / p).read_text() == text, f"{p} changed on re-run"


def test_init_leaves_user_fragments_alone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _repo(tmp_path)
    assert _invoke(root, monkeypatch, "init").exit_code == 0
    (matrix_path,) = write_fragments(root, row(id="user-row"), repo="derio-net/own")
    edited = matrix_path.read_text()
    assert _invoke(root, monkeypatch, "init").exit_code == 0
    assert matrix_path.read_text() == edited


def test_add_works_on_fresh_skeleton(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The first `add` after init writes the repo's first fragment."""
    root = _repo(tmp_path)
    assert _invoke(root, monkeypatch, "init").exit_code == 0
    result = _invoke(
        root,
        monkeypatch,
        "add",
        "--id",
        "first",
        "--capability",
        "C",
        "--acceptance",
        "A",
        "--status",
        "not-implemented",
        "--feature",
        "legacy",
    )
    assert result.exit_code == 0, result.output
    assert _invoke(root, monkeypatch, "status").output.count("first") == 1


# ── T2: workflow content + trap-7 coverage gate ────────────────────────────


def _workflow(root: Path) -> dict:
    doc = yaml.safe_load((root / ".github" / "workflows" / "acceptance-report.yml").read_text())
    # YAML 1.1 parses the `on:` key as boolean True.
    doc["on"] = doc.get("on", doc.get(True))
    return doc


def test_workflow_shape(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _repo(tmp_path)
    assert _invoke(root, monkeypatch, "init", "--with-ci").exit_code == 0
    wf = _workflow(root)
    assert wf["on"]["pull_request"] == {}
    assert "schedule" in wf["on"]
    assert "workflow_dispatch" in wf["on"]
    assert wf["on"]["push"]["branches"] == ["**"]
    assert "paths" not in wf["on"]["push"]

    steps = wf["jobs"]["matrix"]["steps"]
    scripted = "\n".join(s.get("run", "") for s in steps)
    assert "fr acceptance check" in scripted
    assert "GITHUB_STEP_SUMMARY" in scripted
    assert "fr acceptance summary" in scripted
    assert "fr acceptance report --link-mode github" in scripted
    assert "fr debt" not in scripted  # the matrix job, which runs PR code, holds no debt step
    assert wf["permissions"] == {"contents": "read"}
    assert steps[0]["with"]["persist-credentials"] is False
    debt = wf["jobs"]["debt"]
    assert "schedule" in debt["if"] and "inputs.debt" in debt["if"]
    assert "needs" not in debt  # a failing matrix never skips the debt run
    assert debt["permissions"] == {
        "contents": "write",
        "issues": "write",
        "pull-requests": "write",
    }
    debt_run = "\n".join(s.get("run", "") for s in debt["steps"])
    assert "fr debt issue --yes" in debt_run and "fr debt archive-pr --yes" in debt_run
    assert debt["steps"][0]["with"]["fetch-depth"] == 0
    assert "token" not in debt["steps"][0]["with"]  # R11: no token in the checkout
    assert debt["steps"][0]["with"]["persist-credentials"] is False
    assert "debt" in wf["on"]["workflow_dispatch"]["inputs"]
    uploads = [s for s in steps if "upload-artifact" in s.get("uses", "")]
    assert uploads and uploads[0]["with"]["path"] == "docs/acceptance/report.html"
    header = (root / ".github" / "workflows" / "acceptance-report.yml").read_text()
    assert "Sister-repo refs" in header  # trap-7 honesty note


def test_check_warns_on_uncovered_matrix_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Trap 7 code-enforced: a matrix ref outside the workflow's PR path
    filters would only break at the weekly cron — warn at check time."""
    root = make_repo(tmp_path, row(id="a", unit='"own:scripts/x.sh"'))
    (root / "scripts").mkdir()
    (root / "scripts" / "x.sh").write_text("#!/bin/sh\n")
    wf_dir = root / ".github" / "workflows"
    wf_dir.mkdir(parents=True, exist_ok=True)
    wf_dir.joinpath("acceptance-report.yml").write_text(
        "on:\n  pull_request:\n    paths:\n"
        f"      - docs/acceptance/**\n      - {ARTIFACT_ROOT}/specs/**\n"
        f"      - {ARTIFACT_ROOT}/implemented/specs/**\n"
    )
    result = _invoke(root, monkeypatch, "check")
    assert result.exit_code == 0, result.output
    assert "scripts/x.sh" in result.output
    assert "path filters" in result.output


def test_check_no_warning_when_covered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_repo(tmp_path, row(id="a", unit='"own:scripts/x.sh"'))
    (root / "scripts").mkdir()
    (root / "scripts" / "x.sh").write_text("#!/bin/sh\n")
    wf_dir = root / ".github" / "workflows"
    wf_dir.mkdir(parents=True, exist_ok=True)
    wf_dir.joinpath("acceptance-report.yml").write_text(
        "on:\n  pull_request:\n    paths:\n"
        f"      - docs/acceptance/**\n      - {ARTIFACT_ROOT}/specs/**\n"
        f"      - {ARTIFACT_ROOT}/implemented/specs/**\n      - scripts/**\n"
        "      - tests/**\n"
    )
    result = _invoke(root, monkeypatch, "check")
    assert "path filters" not in result.output


def test_check_glob_star_does_not_span_slash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review finding (#352): GitHub Actions' `*` stops at `/` (only `**`
    spans) — fnmatch's `*` spans, which would report "covered" for a path
    Actions would never trigger on. Exactly the false negative trap 7 exists
    to prevent."""
    root = make_repo(tmp_path, row(id="a", unit='"own:docs/sub/x.md"'))
    (root / "docs" / "sub").mkdir(parents=True)
    (root / "docs" / "sub" / "x.md").write_text("x\n")
    wf_dir = root / ".github" / "workflows"
    wf_dir.mkdir(parents=True, exist_ok=True)
    wf_dir.joinpath("acceptance-report.yml").write_text(
        "on:\n  pull_request:\n    paths:\n"
        "      - docs/*.md\n"  # does NOT cover docs/sub/x.md in Actions
        f"      - docs/acceptance/**\n      - {ARTIFACT_ROOT}/**\n      - tests/**\n"
    )
    result = _invoke(root, monkeypatch, "check")
    assert result.exit_code == 0, result.output
    assert "docs/sub/x.md" in result.output
    assert "path filters" in result.output


def test_check_globstar_spans_slash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_repo(tmp_path, row(id="a", unit='"own:docs/sub/x.md"'))
    (root / "docs" / "sub").mkdir(parents=True)
    (root / "docs" / "sub" / "x.md").write_text("x\n")
    wf_dir = root / ".github" / "workflows"
    wf_dir.mkdir(parents=True, exist_ok=True)
    wf_dir.joinpath("acceptance-report.yml").write_text(
        "on:\n  pull_request:\n    paths:\n      - docs/**\n      - tests/**\n"
    )
    result = _invoke(root, monkeypatch, "check")
    assert "path filters" not in result.output


@pytest.mark.parametrize("on", ["push", "[push, pull_request]", "{pull_request: null}"])
def test_check_reads_a_trigger_without_path_filters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, on: str
) -> None:
    root = make_repo(tmp_path, row(id="a"))
    wf_dir = root / ".github" / "workflows"
    wf_dir.mkdir(parents=True, exist_ok=True)
    wf_dir.joinpath("acceptance-report.yml").write_text(f"on: {on}\n")
    result = _invoke(root, monkeypatch, "check")
    assert result.exit_code == 0, result.output
    assert "path filters" not in result.output


def test_check_no_workflow_no_coverage_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path, row(id="a"))
    result = _invoke(root, monkeypatch, "check")
    assert "path filters" not in result.output


# ── T3: backfill emitter ───────────────────────────────────────────────────


def test_backfill_protocol(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_repo(tmp_path, row(id="a"))
    # an uncited spec with a Test Plan
    (root / ARTIFACT_ROOT / "specs" / "uncited.md").write_text("# u\n\n## Test Plan\n\n1. y\n")
    # a live plan with no acceptance links
    plan = root / ARTIFACT_ROOT / "plans" / "2026-01-01-toy"
    plan.mkdir(parents=True)
    (plan / "01.yaml").write_text(
        "schema_version: 2\nphase:\n  number: 1\n  title: T\n  tag: agentic\n"
        "tasks: []\nstate:\n  steps: {}\n  completion:\n    at: null\n"
    )
    result = _invoke(root, monkeypatch, "backfill")
    assert result.exit_code == 0, result.output
    out = result.output
    assert "uncited.md" in out
    assert "2026-01-01-toy" in out
    assert "one row per business acceptance" in out
    assert "choose unwired" in out  # honesty calibration
    assert "fr acceptance check" in out
    assert "tests/" in out  # test-tree hint


def test_backfill_clean_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = make_repo(tmp_path, row(id="a"))
    result = _invoke(root, monkeypatch, "backfill")
    assert result.exit_code == 0
    assert "every Test Plan spec is cited" in result.output


# ── multi-backend: CI template becomes backend-conditional ─────────────────
# (docs/superpowers/specs/2026-07-09-multi-backend-git-host-adapters-design.md §10)


def _repo_with_backend(tmp_path: Path, backend: str) -> Path:
    root = _repo(tmp_path)
    (root / ".devcontainer").mkdir()
    profiles_file(root).write_text(f"backend: {backend}\nprofiles:\n  dev:\n    purpose: x\n")
    return root


def test_init_github_backend_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression guard: backend="github" (the default) still writes
    .github/workflows/acceptance-report.yml, unchanged, when CI is asked for
    (gh#775: a repo with no CI gets none unless it asks)."""
    root = _repo(tmp_path)
    result = _invoke(root, monkeypatch, "init", "--with-ci")
    assert result.exit_code == 0, result.output
    assert (root / ".github" / "workflows" / "acceptance-report.yml").exists()
    assert not (root / ".gitea").exists()
    assert not (root / ".gitlab-ci.yml").exists()


def test_init_gitea_backend_writes_gitea_workflows_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Gitea-backed repo writes .gitea/workflows/acceptance-report.yml —
    NOT .github/ — with tea calls instead of gh (Gitea Actions is
    YAML-schema-compatible with GitHub Actions, but uses its own
    directory, confirmed against Gitea's own docs)."""
    root = _repo_with_backend(tmp_path, "gitea")
    result = _invoke(root, monkeypatch, "init", "--with-ci")
    assert result.exit_code == 0, result.output
    assert not (root / ".github" / "workflows" / "acceptance-report.yml").exists()
    wf = root / ".gitea" / "workflows" / "acceptance-report.yml"
    assert wf.exists()
    text = wf.read_text()
    assert "tea " in text or "tea\n" in text
    assert "gh issue" not in text
    # Same trigger/job/step YAML shape as GitHub Actions.
    doc = yaml.safe_load(text)
    assert "jobs" in doc
    # Mirrors WORKFLOW_TEMPLATE's own simplification (#371): no path
    # filters, and a GITHUB_STEP_SUMMARY write (Gitea Actions supports the
    # GitHub-aliased env var).
    on = doc.get("on", doc.get(True))
    assert on["pull_request"] == {}
    assert on["push"]["branches"] == ["**"]
    assert "paths" not in on["push"]
    scripted = "\n".join(s.get("run", "") for s in doc["jobs"]["matrix"]["steps"])
    assert "GITHUB_STEP_SUMMARY" in scripted
    assert "fr acceptance summary" in scripted


def test_init_gitlab_backend_writes_gitlab_ci_at_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A GitLab-backed repo writes .gitlab-ci.yml at the repo root — a
    genuinely different schema (stages/script), not the GitHub-Actions
    on/jobs/steps shape."""
    root = _repo_with_backend(tmp_path, "gitlab")
    result = _invoke(root, monkeypatch, "init", "--with-ci")
    assert result.exit_code == 0, result.output
    assert not (root / ".github" / "workflows" / "acceptance-report.yml").exists()
    ci_file = root / ".gitlab-ci.yml"
    assert ci_file.exists()
    text = ci_file.read_text()
    assert "fr debt issue --yes" in text and "fr debt archive-pr --yes" in text
    assert "gh issue" not in text
    assert "GITHUB_STEP_SUMMARY" not in text  # no equivalent — GitLab CI has none
    doc = yaml.safe_load(text)
    assert "stages" in doc
    # No `changes:` path filters on any rule (mirrors #371's simplification).
    rules = doc["acceptance-report"]["rules"]
    assert rules and all("changes" not in rule for rule in rules)


def test_the_gitea_matrix_job_has_no_report_build_or_upload_step() -> None:
    from fr.acceptance.pin import FrPin
    from fr.acceptance.scaffold import render_workflow

    pin = FrPin("0123456789abcdef0123456789abcdef01234567", "v8.1.5")
    gitea = yaml.safe_load(render_workflow("gitea-actions", debt=False, fr_pin=pin))
    steps = gitea["jobs"]["matrix"]["steps"]
    assert not [s for s in steps if "upload-artifact" in s.get("uses", "")]
    assert not [s for s in steps if "fr acceptance report" in s.get("run", "")]
    assert [s for s in steps if "fr acceptance summary" in s.get("run", "")]
    github = yaml.safe_load(render_workflow("github-actions", debt=False, fr_pin=pin))
    gh_steps = github["jobs"]["matrix"]["steps"]
    assert [s for s in gh_steps if "upload-artifact" in s.get("uses", "")]
