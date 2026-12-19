"""The release workflow checks and tags trains; CI tests the code before landing."""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.own_artifacts
WORKFLOWS = Path(__file__).resolve().parents[2] / ".github/workflows"


def _workflow() -> dict[Any, Any]:
    return yaml.safe_load((WORKFLOWS / "release.yml").read_text())


def test_main_and_daily_run_the_guarded_train_checker() -> None:
    workflow = _workflow()
    triggers = workflow.get("on") or workflow[True]
    assert triggers["push"] == {"branches": ["main"]}
    assert re.fullmatch(r"\d+ \d+ \* \* \*", triggers["schedule"][0]["cron"])
    assert triggers["workflow_dispatch"]["inputs"]["version"]["required"] is False
    assert workflow["concurrency"]["cancel-in-progress"] is False
    assert "github.run_id" in workflow["concurrency"]["group"]

    jobs = workflow["jobs"]
    assert set(jobs) == {"guard", "mode", "check"}
    assert jobs["guard"]["needs"] == "mode"
    assert set(jobs["check"]["needs"]) == {"guard", "mode"}
    assert jobs["check"]["if"] == "needs.mode.outputs.release == 'train'"
    guard = next(s for s in jobs["guard"]["steps"] if "release_guard.py" in s.get("run", ""))
    assert '--ref "$GITHUB_REF" --repo "$GITHUB_REPOSITORY"' in guard["run"]
    mode = next(s for s in jobs["mode"]["steps"] if s.get("id") == "mode")
    assert "release_check.py mode" in mode["run"]
    assert set(jobs["mode"]["outputs"]) == {"release", "owed_hours"}
    check, owed = [s for s in jobs["check"]["steps"] if "run" in s]
    assert "if" not in check and "release_check.py check" in check["run"]
    assert owed["if"] == "!cancelled() && github.event_name == 'schedule'"
    assert 'release_check.py owed --hours "${OWED_HOURS}"' in owed["run"]


def test_manual_version_request_refuses_before_tagging_even_when_disabled() -> None:
    guard = _workflow()["jobs"]["guard"]
    assert "|| (github.event_name == 'workflow_dispatch' && inputs.version != '')" in guard["if"]
    refuse = guard["steps"][0]
    assert refuse["if"] == "github.event_name == 'workflow_dispatch' && inputs.version != ''"
    assert "fr triage queue release --version" in refuse["run"] and "exit 1" in refuse["run"]
    assert refuse["env"]["ASKED"] == "${{ inputs.version }}"
    assert "${{" not in refuse["run"]


def test_only_tagging_needs_write_permissions_and_no_job_gets_an_app_key() -> None:
    workflow = _workflow()
    assert workflow["permissions"] == {}
    jobs = workflow["jobs"]
    assert jobs["mode"]["permissions"] == {"contents": "read"}
    assert jobs["guard"]["permissions"] == {"contents": "read", "actions": "read"}
    assert jobs["check"]["permissions"] == {
        "contents": "write",
        "issues": "write",
        "pull-requests": "read",
    }
    for name, job in jobs.items():
        assert "environment" not in job
        assert job["timeout-minutes"] > 0
        for step in job["steps"]:
            if "uses" in step:
                assert re.fullmatch(
                    r"(?:actions/checkout|astral-sh/setup-uv)@[a-f0-9]{40}", step["uses"]
                )
            if step.get("uses", "").startswith("actions/checkout@"):
                assert step["with"]["persist-credentials"] is False
                assert step["with"]["ref"] == "main"
                if name != "guard":
                    assert step["with"]["fetch-depth"] == 0
            assert all(
                value
                in (
                    "${{ github.token }}",
                    "${{ inputs.version }}",
                    "${{ needs.mode.outputs.owed_hours }}",
                )
                for value in step.get("env", {}).values()
            )
            assert not any(
                command in step.get("run", "")
                for command in ("git push", "pytest", "release_forge.py")
            )
    (decision,) = [
        s for s in jobs["check"]["steps"] if "release_check.py check" in s.get("run", "")
    ]
    assert decision["env"] == {
        "GH_TOKEN": "${{ github.token }}",
        "FR_RELEASE_STATUS_TOKEN": "${{ github.token }}",
    }


def test_no_workflow_uses_the_retired_release_app_key_or_environment() -> None:
    for path in WORKFLOWS.glob("*.yml"):
        text = path.read_text()
        assert "FR_AUTOMATION_APP_KEY" not in text, path.name
        for job in yaml.safe_load(text).get("jobs", {}).values():
            env = job.get("environment")
            assert (env.get("name") if isinstance(env, dict) else env) != "release", path.name
