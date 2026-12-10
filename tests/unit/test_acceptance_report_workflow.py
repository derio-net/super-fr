"""`acceptance-report.yml` with artifacts and configuration off `main` (spec
2026-12-09-quiet-cutover R25): the debt job runs on pushes to `main` and on the schedule
(a push cannot name a path on the `fr` branch), it no longer opens the archive sweep PR,
and no workflow uploads a path below `docs/acceptance/` (the report is written outside
the checkout, where the artifact tree is not)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.own_artifacts

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
REPORT = WORKFLOWS / "acceptance-report.yml"


def _doc() -> dict:
    return yaml.safe_load(REPORT.read_text())


def test_the_debt_job_runs_on_pushes_to_main_and_on_the_schedule() -> None:
    cond = _doc()["jobs"]["debt"]["if"]
    assert "github.event_name == 'schedule'" in cond
    assert "github.event_name == 'push' && github.ref == 'refs/heads/main'" in cond
    assert "inputs.debt" in cond


def test_the_debt_job_no_longer_opens_the_archive_sweep_pr() -> None:
    steps = _doc()["jobs"]["debt"]["steps"]
    assert not any("archive-pr" in s.get("run", "") for s in steps)
    assert "archive-pr" not in REPORT.read_text().replace("`fr debt archive-pr`", "")
    assert any("fr debt issue --yes" in s.get("run", "") for s in steps)


def test_the_debt_job_holds_no_scope_it_no_longer_needs() -> None:
    perms = _doc()["jobs"]["debt"]["permissions"]
    assert perms == {"contents": "read", "issues": "write"}


def test_no_workflow_uploads_a_path_below_docs_acceptance() -> None:
    for wf in sorted(WORKFLOWS.glob("*.yml")):
        doc = yaml.safe_load(wf.read_text())
        for job in doc["jobs"].values():
            for step in job.get("steps", []):
                if "upload-artifact" in step.get("uses", "") or "upload-pages" in step.get(
                    "uses", ""
                ):
                    path = str(step.get("with", {}).get("path", ""))
                    assert "docs/acceptance" not in path, (wf.name, path)


def test_the_report_is_written_outside_the_checkout() -> None:
    steps = _doc()["jobs"]["matrix"]["steps"]
    build = next(s for s in steps if "fr acceptance report" in s.get("run", ""))
    assert "--out" in build["run"] and "RUNNER_TEMP" in build["run"]
    upload = next(s for s in steps if "upload-artifact" in s.get("uses", ""))
    assert upload["with"]["path"].startswith("${{ runner.temp }}/")
