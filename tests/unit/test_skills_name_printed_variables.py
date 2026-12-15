"""A skill, agent or rule that names a path variable of `fr settings paths --shell` names one
fr prints under quiet and stealth (spec 2026-12-12-fr-branch-layout R25): the clean layout gives
the feature's own directory and file, not a directory for each kind, so a variable only the
`repo` placement prints would read as unset exactly where the text says to use it."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fr.artifacts.paths import CONFIG_KINDS, KIND_DIRS, shell_name
from fr.commands.settings_cmd import _CLEAN_DIRS

pytestmark = pytest.mark.own_artifacts

ROOT = Path(__file__).resolve().parents[2]
KNOWN = {("plugins/super-fr/agents/fr-spec-reviewer.md", "FR_SPEC_JOURNALS_DIR")}
"""Named and not printed under quiet. Editing an agent moves the `agents` kind (a version, a
pinned sha, a migration, the wheel copy and the OpenCode mirror): left for its own change, and
this list only shrinks."""
EXTRA = {"FR_FEATURE", "FR_FEATURE_DIR", "FR_SPEC_FILE", "FR_ARTIFACT_ROOT"}


def _printed_under_quiet() -> set[str]:
    kinds = {*CONFIG_KINDS, "epic", *_CLEAN_DIRS}
    return {shell_name(k) for k in kinds} | EXTRA


def test_no_skill_agent_or_rule_names_a_variable_that_only_repo_prints() -> None:
    only_repo = {shell_name(k) for k in KIND_DIRS} - _printed_under_quiet()
    assert only_repo, "the table is empty: the test checks nothing"
    found: set[tuple[str, str]] = set()
    for sub in ("skills", "agents", "rules"):
        for path in (ROOT / "plugins" / "super-fr" / sub).rglob("*.md"):
            for var in set(re.findall(r"FR_[A-Z_]+", path.read_text())) & only_repo:
                found.add((str(path.relative_to(ROOT)), var))
    assert not found - KNOWN, sorted(found - KNOWN)
    assert KNOWN <= found, f"fixed: take {sorted(KNOWN - found)} out of KNOWN"
