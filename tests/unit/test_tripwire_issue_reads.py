"""The skills that read an issue read it through `fr triage issue show` (forge-text-redaction
R9), and say what to do on a forge it cannot read."""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ("fr-goal", "fr-debugging", "fr-triage")


@pytest.mark.parametrize("skill", SKILLS)
def test_the_skill_reads_issues_through_the_verb(skill: str) -> None:
    text = (ROOT / "plugins/super-fr/skills" / skill / "SKILL.md").read_text()
    assert "`fr triage issue show <ref>`" in text
    assert "never the forge CLI" in text
    assert "owner, member or collaborator as an outside author's" in text
