import re
from pathlib import Path

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT

from tests.fixture_loader import unit_fixture

pytestmark = pytest.mark.own_artifacts


def test_v2_plan_cross_repo_fixture_exists():
    """
    GIVEN the repo
    THEN  tests/unit/fixtures/v2_plan_cross_repo/_meta.yaml exists
    AND   at least one phase yaml has tracking_issue pointing at a
          repo different from _meta.target_repo
    AND   at least one phase yaml has tracking_issue=null (undispatched)
    """
    fx = unit_fixture("v2_plan_cross_repo")
    meta = yaml.safe_load((fx / "_meta.yaml").read_text())
    assert meta["target_repo"] == "derio-net/repo-a"
    phases = [yaml.safe_load(p.read_text()) for p in sorted(fx.glob("0*.yaml"))]
    foreign = [
        p
        for p in phases
        if (p["phase"].get("tracking_issue") or "").startswith(
            "https://github.com/derio-net/repo-b"
        )
    ]
    undispatched = [p for p in phases if p["phase"].get("tracking_issue") is None]
    assert foreign, "no foreign-repo phase in fixture"
    assert undispatched, "no undispatched phase in fixture"


def test_agents_md_has_bridge_audit_rule():
    """
    GIVEN AGENTS.md in the repo root (the canonical internal-agent-instructions
          file; CLAUDE.md is a thin `@AGENTS.md` import so Claude Code sessions
          see the same content)
    WHEN  searching its content
    THEN  it contains a section/paragraph mentioning 'bridge audit rule'
          AND references fr_dispatch.* as the canonical read-target post-rebuild
    AND   CLAUDE.md still imports AGENTS.md, so the two never drift apart
    """
    body = Path("AGENTS.md").read_text()
    assert re.search(r"bridge audit rule", body, re.IGNORECASE), (
        "AGENTS.md is missing a 'bridge audit rule' section"
    )
    assert "fr_dispatch" in body, (
        "AGENTS.md's bridge audit rule must reference `fr_dispatch.*` as the canonical "
        "read-target after the v2 rebuild"
    )
    claude_md = Path("CLAUDE.md").read_text()
    assert "@AGENTS.md" in claude_md, (
        "CLAUDE.md must import AGENTS.md (`@AGENTS.md`) so Claude Code sessions see "
        "the same agent instructions"
    )


@pytest.mark.own_artifacts
def test_v2_bridge_rebuild_spec_has_architectural_ownership_section(own_artifact_root: Path):
    """
    GIVEN this spec doc on disk
    WHEN  searching for the '## Architectural ownership' section
    THEN  the section exists
    AND   contains a table mapping every contract-level invariant to one
          owner module + the signature that lets it enforce
    (Regression guard so the pattern isn't dropped from future specs that
    copy this one as a template.)
    """
    specs = own_artifact_root / ARTIFACT_ROOT / "implemented/specs"
    # the clean layout keeps the spec's id, and not the `-design` its file's name ended in
    (file,) = specs.glob("2026-05-17-v2-bridge-rebuild*.md")
    spec = file.read_text()
    # Heading present (case-insensitive on "ownership" because the section
    # header in the spec is "## Architectural ownership ...").
    assert re.search(r"^##\s+Architectural ownership", spec, re.MULTILINE), (
        "spec is missing the '## Architectural ownership' section"
    )
    # The section must contain a markdown table with an "Invariant" header
    # column — that's the load-bearing structure the pattern relies on.
    section_start = spec.index("## Architectural ownership")
    section = spec[section_start:]
    # Cut at the next top-level heading.
    next_h = re.search(r"\n##\s+", section[2:])
    if next_h:
        section = section[: 2 + next_h.start()]
    assert re.search(r"^\|\s*Invariant\s*\|", section, re.MULTILINE), (
        "Architectural ownership section must contain a markdown table with an "
        "'Invariant' header column"
    )
    # The table must have at least one body row (a line starting with "| ...").
    body_rows = [
        line
        for line in section.splitlines()
        if line.startswith("| ") and "---" not in line and "Invariant" not in line
    ]
    assert body_rows, "Architectural ownership table must contain at least one invariant row"


_OWN_DIRS = ("docs/triage", ".changes")
"""This repo's own directories that leave the product branch at its cut-over (spec
2026-12-09-quiet-cutover R43, R46): fr's check does not hold them, since a consumer may keep
a directory of either name."""


def own_dir_problems(quiet: bool, tracked: list[str]) -> list[str]:
    """What breaks R46 for this repo: under quiet, a tracked file below `docs/triage/` or
    `.changes/`."""
    if not quiet:
        return []
    return [p for p in tracked if any(p.startswith(f"{d}/") for d in _OWN_DIRS)]


def test_own_dir_problems_holds_only_a_quiet_checkout():
    tracked = ["docs/triage/README.md", ".changes/README.md", "packages/x.py"]
    assert own_dir_problems(False, tracked) == []
    assert own_dir_problems(True, tracked) == ["docs/triage/README.md", ".changes/README.md"]
    assert own_dir_problems(True, ["packages/x.py", "docs/triager.md"]) == []


@pytest.mark.own_artifacts
def test_a_quiet_switch_means_this_branch_adds_nothing_below_docs_triage_or_changes():
    """R46 for this repo's own directories: once its switch reads quiet, a branch adds no
    file below `docs/triage/` or `.changes/` (the removal PR deletes both). A tripwire on
    what the branch adds since it left the default branch, never on the default branch's
    own tree (review p4-r8): `main` between the switch and the removal PR stays green."""
    import subprocess

    from fr.placement.quiet import read_switch
    from fr.settings import SettingsError

    root = Path(__file__).resolve().parents[2]
    try:
        quiet = read_switch(root) is not None
    except SettingsError:
        pytest.skip("this checkout cannot read its switch")
    base = subprocess.run(
        ["git", "-C", str(root), "merge-base", "HEAD", "refs/remotes/origin/HEAD"],
        capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip
    if not base:
        pytest.skip("this checkout has no default ref to diff against")
    added = subprocess.run(
        ["git", "-C", str(root), "diff", "--name-only", "--no-renames", "--diff-filter=A",
         base, "HEAD", "--", *_OWN_DIRS],
        capture_output=True, text=True, check=True,
    ).stdout.split()  # fmt: skip
    assert own_dir_problems(quiet, added) == []
