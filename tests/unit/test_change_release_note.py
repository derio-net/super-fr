"""The PR body's `## Release note` (spec 2026-12-09-quiet-cutover R54): the bump and the
summary of the feature's change fragment, read where the placement keeps it."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from fr.change import model
from fr.change.read import fragment_of
from fr.record.pr_body import HEADING_RELEASE_NOTE, REQUIRED_SECTIONS, render_pr_body

from tests.unit.lens_repo import lens_repo
from tests.unit.record_support import RUN
from tests.unit.test_change_cmd import _add, _home, quiet_repo  # noqa: F401  (fixtures)

pytestmark = pytest.mark.own_artifacts


def _state(branch: str) -> SimpleNamespace:
    return SimpleNamespace(run=RUN, steps={}, workflow="fr-goal@1", branch=branch)


def _section(root: Path, branch: str) -> str:
    body = render_pr_body(root, _state(branch))  # type: ignore[arg-type]
    assert HEADING_RELEASE_NOTE in body, body
    return body.split(HEADING_RELEASE_NOTE, 1)[1].split("\n## ", 1)[0].strip()


def test_the_section_is_not_required_so_an_older_body_still_passes() -> None:
    assert HEADING_RELEASE_NOTE not in REQUIRED_SECTIONS


def test_under_repo_it_reads_the_changes_file(tmp_path: Path) -> None:
    root = lens_repo(tmp_path)
    (root / ".changes").mkdir()
    (root / ".changes" / "feat-a.yaml").write_text("bump: minor\nsummary: adds the thing\n")
    assert _section(root, "feat/a") == "**minor**: adds the thing"
    assert fragment_of(root, "feat/a") == model.Fragment("minor", "adds the thing")


def test_with_no_fragment_it_says_how_to_add_one(tmp_path: Path) -> None:
    root = lens_repo(tmp_path)
    text = _section(root, "feat/a")
    assert "No change fragment" in text and "fr change add" in text


def test_under_quiet_it_reads_the_feature_root(
    quiet_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _add(quiet_repo, monkeypatch, "--bump", "patch", "--summary", "fixes it").exit_code == 0
    assert fragment_of(quiet_repo, "feat/a") == model.Fragment("patch", "fixes it")
    assert _section(quiet_repo, "feat/a") == "**patch**: fixes it"


def test_an_invalid_fragment_is_named_not_rendered(tmp_path: Path) -> None:
    root = lens_repo(tmp_path)
    (root / ".changes").mkdir()
    (root / ".changes" / "feat-a.yaml").write_text("bump: huge\nsummary: x\n")
    text = _section(root, "feat/a")
    assert "invalid" in text and "huge" in text
