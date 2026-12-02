"""Where a post-merge step goes (spec 2026-12-01-post-merge-steps R6, R7): the spec
reviewer flags post-merge prose, and the skills and `docs/ops.md` say it belongs in
`ops.yaml` (or the driver), never in spec or PR-body prose."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

ROOT = Path(__file__).resolve().parents[2]


def _flat(path: str) -> str:
    return " ".join((ROOT / path).read_text(encoding="utf-8").split())


def _check_three(text: str) -> str:
    match = re.search(r"3\. \*\*Internal consistency\.\*\*(.*?)4\. \*\*", text)
    assert match is not None
    return match.group(1)


def test_the_spec_reviewer_flags_post_merge_prose_in_check_three() -> None:
    check = _check_three(_flat("plugins/super-fr/agents/fr-spec-reviewer.md"))
    for part in ("after merge", "Test Plan", "## Verification", "in-scope", "ops.yaml"):
        assert part in check, part


@pytest.mark.parametrize("skill", ["fr-goal", "fr-debugging", "fr-brainstorming"])
def test_each_skill_says_where_a_post_merge_step_goes(skill: str) -> None:
    text = _flat(f"plugins/super-fr/skills/{skill}/SKILL.md")
    assert "ops.yaml" in text
    assert re.search(r"post-merge step[^.]*never[^.]*spec[^.]*PR-body prose", text), skill


def test_docs_ops_has_the_section() -> None:
    text = (ROOT / "docs/ops.md").read_text(encoding="utf-8")
    match = re.search(r"^## Where a post-merge step goes\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert match is not None
    section = " ".join(match.group(1).split())
    for part in ("brainstorm", "spec-review", "deliver", "## Manual operations", "driver"):
        assert part in section, part
    assert "import" in section and "landing" in section
