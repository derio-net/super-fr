"""No workflow of this repository starts on a push to fr's run-state refs (spec
2026-11-29-run-state-ci-cost R1).

Under quiet and stealth, fr pushes its run state to `fr`, `fr-config` and `fr-triage/**`.
Those pushes must start no CI. `push_starts_on` is GitHub's own rule for a branch push,
proven on the fixture workflows under `tests/fixtures/workflow_triggers/`, then applied to
every `.github/workflows/*.yml` of this checkout.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.own_artifacts

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
FIXTURES = ROOT / "tests" / "fixtures" / "workflow_triggers"
STATE_REFS = ("fr", "fr-config", "fr-triage/derio-net--super-fr")


def _glob_regex(pattern: str) -> re.Pattern[str]:
    """GitHub's branch glob: `**` spans `/`, `*` stops at it, `?` is one non-`/` char."""
    out: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def _admitted(patterns: list[str], branch: str) -> bool:
    """Patterns in order, `!p` negating: the last pattern that matches decides."""
    admitted = False
    for pattern in patterns:
        negated = pattern.startswith("!")
        if _glob_regex(pattern[1:] if negated else pattern).match(branch):
            admitted = not negated
    return admitted


def _as_list(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    return [str(v) for v in value] if isinstance(value, list) else []


def push_starts_on(on_block: object, branch: str) -> bool:
    """Would a push to `branch` start a workflow with this `on:` block (R1)?

    An unscoped `push` starts; `branches` admits when a glob matches, `branches-ignore`
    when none does; `tags` with no branch key does not start. `paths` filters are ignored:
    a state push may touch any path.
    """
    if isinstance(on_block, str):
        return on_block == "push"
    if isinstance(on_block, list):
        return "push" in on_block
    if not isinstance(on_block, dict) or "push" not in on_block:
        return False
    push = on_block["push"]
    if not isinstance(push, dict):
        return True  # `push:` with no filters (null)
    if "branches" in push:
        return _admitted(_as_list(push["branches"]), branch)
    if "branches-ignore" in push:
        return not _admitted(_as_list(push["branches-ignore"]), branch)
    return "tags" not in push and "tags-ignore" not in push


def _on_block(path: Path) -> object:
    doc = yaml.safe_load(path.read_text("utf-8"))
    # PyYAML (YAML 1.1) reads the bare key `on` as the boolean True.
    return doc.get("on", doc.get(True))


CASES = [
    ("unscoped.yml", "fr", True),
    ("all_branches.yml", "fr", True),
    ("ignore_admits.yml", "fr", True),
    *[("tags_only.yml", ref, False) for ref in STATE_REFS],
    *[("main_only.yml", ref, False) for ref in STATE_REFS],
]


@pytest.mark.parametrize(("fixture", "branch", "expected"), CASES)
def test_the_rule_on_fixture_workflows(fixture: str, branch: str, expected: bool) -> None:
    assert push_starts_on(_on_block(FIXTURES / fixture), branch) is expected


def test_no_workflow_of_this_repo_starts_on_a_state_ref() -> None:
    workflows = sorted(WORKFLOWS.glob("*.yml"))
    assert workflows, "no workflow files found"
    starts = [
        f"{wf.name} starts on a push to {ref}"
        for wf in workflows
        for ref in STATE_REFS
        if push_starts_on(_on_block(wf), ref)
    ]
    assert not starts, starts
