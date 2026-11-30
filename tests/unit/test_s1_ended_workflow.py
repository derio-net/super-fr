"""The scheduled run of the whole suite past S1's gate (spec 2026-11-28-s1-followups R10).

`pytest --fr-ended` runs every test with fr's release read as 9.2, which is what proves a
release into 9.2 turns nothing red. CI's own suite runs the open side only, so one scheduled
workflow runs the other. It goes away with the transition code (owed entry
`s1-remove-transition-code`).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "s1-ended.yml"


def _load(path: Path) -> dict[str, Any]:
    doc = yaml.safe_load(path.read_text())
    doc["on"] = doc.pop(True, doc.get("on"))  # YAML reads a bare `on` as True
    return doc


def _steps(doc: dict[str, Any]) -> list[dict[str, Any]]:
    (job,) = doc["jobs"].values()
    return job["steps"]


def test_it_runs_daily_and_on_demand_with_read_only_permissions() -> None:
    doc = _load(WORKFLOW)
    assert set(doc["on"]) == {"schedule", "workflow_dispatch"}
    assert doc["permissions"] == {"contents": "read"}


def test_it_runs_the_whole_suite_past_the_gate_on_main() -> None:
    steps = _steps(_load(WORKFLOW))
    runs = [s["run"] for s in steps if "run" in s]
    assert 'uv run pytest -m "" --fr-ended -n auto -q --no-cov' in runs
    checkout = next(s for s in steps if s.get("uses", "").startswith("actions/checkout@"))
    assert "ref" not in (checkout.get("with") or {}) or checkout["with"]["ref"] == "main"


def test_its_setup_steps_are_ci_ymls_own() -> None:
    ours = _steps(_load(WORKFLOW))
    theirs = _steps({"jobs": {"x": _load(REPO / ".github/workflows/ci.yml")["jobs"]["test"]}})
    for prefix in ("actions/checkout@", "astral-sh/setup-uv@"):
        mine = next(s["uses"] for s in ours if s.get("uses", "").startswith(prefix))
        ci = next(s["uses"] for s in theirs if s.get("uses", "").startswith(prefix))
        assert mine == ci, (mine, ci)
        assert re.search(r"@[0-9a-f]{40}\b", mine)
    assert {"run": "uv sync"} in [{"run": s["run"]} for s in ours if "run" in s]
    assert (
        _load(WORKFLOW)["env"]["UV_PYTHON"]
        == _load(REPO / ".github/workflows/ci.yml")["env"]["UV_PYTHON"]
    )


def test_the_budget_watcher_excludes_it() -> None:
    budget = yaml.safe_load((REPO / ".github" / "ci-budget.yaml").read_text())
    assert budget["workflows"]["s1-ended.yml"] == {"exclude": True}
