"""A draft pull request starts no job outside ci.yml's lanes either (gh#1824).

`ci.yml` has the deferred lane. The two other workflows that run on pull requests skip a
draft that does not carry the label asking for CI, and run when it is marked ready.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.own_artifacts

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
JOBS = {"acceptance-report.yml": "matrix", "pinned-clis.yml": "check"}


def _on(doc: dict) -> dict:
    return doc.get("on", doc.get(True))  # YAML 1.1 reads the bare key `on` as true


def _runs(condition: str, event: str, *, draft: bool = False, labels: tuple[str, ...] = ()) -> bool:
    """The job's `if:`, evaluated for one event."""
    expr = condition.replace("github.event.pull_request.labels.*.name", repr(list(labels)))
    expr = expr.replace("github.event.pull_request.draft", repr(draft))
    expr = expr.replace("github.event_name", repr(event)).replace("||", " or ")
    expr = re.sub(r"!(?!=)", " not ", expr.replace("&&", " and "))
    return bool(eval(expr, {"contains": lambda held, one: one in held}))  # noqa: S307


@pytest.mark.parametrize("name", sorted(JOBS))
def test_a_draft_runs_only_when_ci_was_requested(name: str, own_config_root: Path) -> None:
    label = yaml.safe_load((own_config_root / ".fr" / "ci.yaml").read_text())["request_label"]
    condition = yaml.safe_load((WORKFLOWS / name).read_text())["jobs"][JOBS[name]]["if"]

    assert not _runs(condition, "pull_request", draft=True)
    assert not _runs(condition, "pull_request", draft=True, labels=("fr:in-progress",))
    assert _runs(condition, "pull_request", draft=True, labels=("x", label))
    assert _runs(condition, "pull_request", draft=False)
    for event in ("push", "schedule", "workflow_dispatch", "merge_group"):
        assert _runs(condition, event)


@pytest.mark.parametrize("name", sorted(JOBS))
def test_marking_a_draft_ready_runs_it(name: str) -> None:
    types = _on(yaml.safe_load((WORKFLOWS / name).read_text()))["pull_request"]["types"]
    assert set(types) == {"opened", "synchronize", "reopened", "ready_for_review"}


def test_every_workflow_a_pull_request_starts_is_judged_here_or_has_the_lanes() -> None:
    found = {
        p.name for p in WORKFLOWS.glob("*.yml")
        if "pull_request" in (_on(yaml.safe_load(p.read_text())) or {})
    }  # fmt: skip
    assert found == {"ci.yml", *JOBS}
