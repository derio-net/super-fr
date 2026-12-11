"""Skills, agents, docs and rules name the resolved path, not a repo-relative literal
(spec 2026-12-03-metadata-off-product-branch R19, R20).

Under quiet and stealth a spec, a plan or a fragment is not at `docs/superpowers/…` in the
checkout: a skill that says so sends an agent to a path that does not exist. A skill names
the variable `fr settings paths --shell` prints, or an fr command that resolves the path
(`fr spec show <slug>`, `fr archive --branch`).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT, OLD_ARTIFACT_ROOT

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.own_artifacts

_ROOTS = f"(?:{ARTIFACT_ROOT}|{OLD_ARTIFACT_ROOT})"
PLACEMENT_BOUND = re.compile(rf"{_ROOTS}/|docs/acceptance/")
SHARED_PARAGRAPH = "**Where the files go (quiet and stealth).**"
SPEC_BY_PATH = re.compile(rf"{_ROOTS}/(?:implemented/)?specs/")

PROSE = (
    "plugins/super-fr/agents/fr-spec-reviewer.md",
    "plugins/super-fr/skills/fr-progress/SKILL.md",
    "plugins/super-fr/skills/fr-acceptance/SKILL.md",
    "plugins/super-fr-dispatch/skills/fr-dispatch/SKILL.md",
)


def _outside_shared_paragraph(text: str) -> list[tuple[int, str]]:
    """The (line number, line) pairs of *text* that sit outside the shared paragraph."""
    kept: list[tuple[int, str]] = []
    skipping = False
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            skipping = False
        elif line.startswith(SHARED_PARAGRAPH):
            skipping = True
        if not skipping:
            kept.append((n, line))
    return kept


@pytest.mark.parametrize("rel", PROSE)
def test_the_prose_names_no_placement_bound_path(rel: str) -> None:
    text = (ROOT / rel).read_text()
    bad = [f"{rel}:{n}: {line.strip()}" for n, line in _outside_shared_paragraph(text)
           if PLACEMENT_BOUND.search(line)]  # fmt: skip
    assert not bad, "\n".join(bad)


def _cited_files(config_root: Path) -> list[Path]:
    pages = yaml.safe_load((config_root / ".fr/docs.yaml").read_text())["pages"]
    files = {p for pattern in pages for p in ROOT.glob(pattern) if p.is_file()}
    files |= set((ROOT / ".claude/rules").glob("*.md"))
    files |= set((ROOT / "plugins/super-fr/rules").glob("*.md"))
    files.add(ROOT / "AGENTS.md")
    return sorted(files)


def test_no_page_or_rule_cites_a_spec_by_path(own_config_root: Path) -> None:
    files = _cited_files(own_config_root)
    assert len(files) > 10  # the globs found the pages
    bad = [
        f"{f.relative_to(ROOT)}:{n}: {line.strip()}"
        for f in files
        for n, line in enumerate(f.read_text().splitlines(), 1)
        if SPEC_BY_PATH.search(line)
    ]
    assert not bad, "a spec is named by its slug (`fr spec show <slug>` prints the path):\n" + (
        "\n".join(bad)
    )


def test_the_shared_paragraph_is_skipped_but_nothing_else() -> None:
    old = OLD_ARTIFACT_ROOT
    text = f"{SHARED_PARAGRAPH} {ARTIFACT_ROOT}/x\nstill {old}/y\n\nafter {ARTIFACT_ROOT}/z\n"
    kept = [line for _, line in _outside_shared_paragraph(text)]
    assert kept == ["", f"after {ARTIFACT_ROOT}/z"]
