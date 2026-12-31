"""An agent asked how to do a manual step answers with the op and its `fr ops` command,
corrects the op when it is wrong, and hands over no loose commands (spec
2026-12-batch-premerge-ops-coverage R27). The five canonical skills say so; the mirror
tripwires carry the text to the OpenCode and Hermes copies."""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

SKILLS = Path(__file__).resolve().parents[2] / "plugins" / "super-fr" / "skills"
FIVE = ("fr-brainstorming", "fr-plan", "fr-goal", "fr-debugging", "fr-devops-gate")


def _text(skill: str) -> str:
    return " ".join((SKILLS / skill / "SKILL.md").read_text().split())


@pytest.mark.parametrize("skill", FIVE)
@pytest.mark.parametrize(
    "phrase",
    [
        "**Asked how to do a manual step?** Answer with its op and the `fr ops` command",
        "When the op is wrong, correct the op",
        "`fr ops publish --run <id>`",
        "Never hand over loose commands",
    ],
)
def test_each_skill_answers_a_manual_step_with_its_op(skill: str, phrase: str) -> None:
    assert phrase in _text(skill), f"{skill}/SKILL.md lacks: {phrase}"
