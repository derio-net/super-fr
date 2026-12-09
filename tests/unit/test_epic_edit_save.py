"""`fr epic edit` and `fr epic save`: a hand edit made on a copy outside every checkout (spec
2026-12-09-epics-off-repo R6; plan phase 1, task 5). Real quiet and stealth fixtures, HOME
in tmp_path; git is never mocked."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.artifacts import paths
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.epic_helpers import EPIC
from tests.unit.epic_root_repos import (
    Placed,
    commit_placement,
    placed,
    placement_worktree,
    push_from,
    second_clone,
)
from tests.unit.settings_repo import git
from tests.unit.stealth_repo import stealth_home

__all__ = ["stealth_home"]

KINDS = [paths.QUIET, paths.STEALTH]
EPIC_REL = f"{paths.KIND_DIRS['epic']}/demo.md"


def _fr(fixture: Placed, monkeypatch: pytest.MonkeyPatch, *argv: str):
    monkeypatch.chdir(fixture.root)
    env = {**os.environ, "FR_REPO_ROOT": str(fixture.root)}
    return CliRunner().invoke(app, list(argv), env=env)


def _seeded(fixture: Placed, monkeypatch: pytest.MonkeyPatch) -> None:
    created = _fr(fixture, monkeypatch, "epic", "create", "demo")
    assert created.exit_code == 0, created.output
    for did in ("d1", "d2"):
        added = _fr(
            fixture, monkeypatch, "journal", "add", "--scope", "epic", "--slug", "demo",
            "--kind", "decision", "--id", did, "--title", did, "--body", "b",
            "--answered-by", "operator",
        )  # fmt: skip
        assert added.exit_code == 0, added.output


def _edit(fixture: Placed, monkeypatch: pytest.MonkeyPatch) -> Path:
    result = _fr(fixture, monkeypatch, "epic", "edit", "demo")
    assert result.exit_code == 0, result.output
    copy = Path(result.output.strip().splitlines()[-1].split()[-1])
    assert copy.is_file()
    return copy


def _clean(fixture: Placed) -> bool:
    return git(placement_worktree(fixture), "status", "--porcelain").strip() == ""


@pytest.mark.parametrize("kind", KINDS)
def test_edit_writes_a_copy_and_its_base_outside_every_checkout(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    _seeded(fixture, monkeypatch)
    copy = _edit(fixture, monkeypatch)
    home = Path(os.environ["HOME"])
    assert copy.parent.parent == home / ".cache" / "fr" / "epic-edits"
    assert copy.name == "demo.md"
    assert copy.read_text() == fixture.show(fixture.rel(EPIC_REL))
    assert copy.with_suffix(".base").read_text().strip() == fixture.tip()
    assert _clean(fixture)


@pytest.mark.parametrize("kind", KINDS)
def test_save_lands_a_valid_edit_and_deletes_the_copy(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    _seeded(fixture, monkeypatch)
    copy = _edit(fixture, monkeypatch)
    copy.write_text(EPIC)
    # An unrelated spec with a malformed key does not block a save (check_epic only).
    froot = paths.space_for(fixture.root).root / paths.FEATURES_DIR / "feat__y"
    bad = froot / paths.KIND_DIRS["spec"] / "2026-01-01-y-design.md"
    commit_placement(fixture, {bad: "---\nfr_schema: 2\nepic: nonsense\n---\n# y\n"})
    result = _fr(fixture, monkeypatch, "epic", "save", "demo")
    assert result.exit_code == 0, result.output
    assert fixture.show(fixture.rel(EPIC_REL)) == EPIC
    changed = git(fixture.remote, "show", "--name-only", "--format=", fixture.branch).split()
    assert changed == [fixture.rel(EPIC_REL)]
    assert not copy.exists() and not copy.with_suffix(".base").exists()
    assert _clean(fixture)


def _refused(fixture: Placed, monkeypatch: pytest.MonkeyPatch, copy: Path, needle: str) -> None:
    before = copy.read_bytes(), copy.with_suffix(".base").read_bytes()
    tip = fixture.tip()
    result = _fr(fixture, monkeypatch, "epic", "save", "demo")
    assert result.exit_code == 2, result.output
    assert needle in result.output, result.output
    assert (copy.read_bytes(), copy.with_suffix(".base").read_bytes()) == before
    assert fixture.tip() == tip
    assert _clean(fixture)


@pytest.mark.parametrize("kind", KINDS)
def test_save_refuses_a_structure_problem_and_an_unbacked_decision(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    _seeded(fixture, monkeypatch)
    copy = _edit(fixture, monkeypatch)
    copy.write_text(EPIC.replace("| ID | Decision | Journal |", "| ID | Decision |"))
    _refused(fixture, monkeypatch, copy, "structure")
    copy.write_text(EPIC.replace("| D2 | Two. | d2 |", "| D2 | Two. | d2 |\n| D3 | Three. | d3 |"))
    _refused(fixture, monkeypatch, copy, "decision-entry-missing")


@pytest.mark.parametrize("kind", KINDS)
def test_save_refuses_when_the_epic_moved_on_the_tip(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    _seeded(fixture, monkeypatch)
    copy = _edit(fixture, monkeypatch)
    copy.write_text(EPIC)
    other = second_clone(fixture, tmp_path)
    theirs = push_from(other, fixture, {EPIC_REL: EPIC.replace("The brief.", "Theirs.")})
    _refused(fixture, monkeypatch, copy, theirs[:7])


@pytest.mark.parametrize("kind", KINDS)
def test_save_refuses_a_refused_push_without_retry(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = placed(kind, tmp_path)
    _seeded(fixture, monkeypatch)
    copy = _edit(fixture, monkeypatch)
    copy.write_text(EPIC)
    hook = fixture.remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'declined by policy' >&2\nexit 1\n")
    hook.chmod(0o755)
    _refused(fixture, monkeypatch, copy, "declined by policy")


def test_under_repo_both_verbs_refuse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.settings_repo import make_repo

    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    env = {**os.environ, "FR_REPO_ROOT": str(root)}
    for verb in ("edit", "save"):
        result = CliRunner().invoke(app, ["epic", verb, "demo"], env=env)
        assert result.exit_code == 2, result.output
        assert "edit and commit the epic on the branch" in result.output


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("verb", ["edit", "save"])
@pytest.mark.parametrize("slug", ["../escape", "a/b", "2026-12-09-dated"])
def test_edit_and_save_refuse_a_slug_that_is_no_epic_slug(
    kind: str, verb: str, slug: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r3: the slug names a path below the edits directory and the epic root, so
    it is checked as `create` checks it, before any path is built."""
    fixture = placed(kind, tmp_path)
    result = _fr(fixture, monkeypatch, "epic", verb, slug)
    assert result.exit_code == 2, result.output
    assert "slug" in result.output
    edits = Path(os.environ["HOME"]) / ".cache" / "fr" / "epic-edits"
    assert (
        not any(p.name.startswith("escape") for p in edits.rglob("*")) if edits.exists() else True
    )


@pytest.mark.parametrize("kind", KINDS)
def test_save_refuses_a_copy_whose_base_commit_is_unknown(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review l-errors-r3: a base commit this checkout cannot read is named as such, not as
    "the epic changed on the tip", and the copy is kept."""
    fixture = placed(kind, tmp_path)
    _seeded(fixture, monkeypatch)
    copy = _edit(fixture, monkeypatch)
    copy.with_suffix(".base").write_text("f" * 40 + "\n")
    text = copy.read_text()
    result = _fr(fixture, monkeypatch, "epic", "save", "demo")
    assert result.exit_code == 2, result.output
    assert "is not in" in result.output and "changed on the tip" not in result.output
    assert copy.read_text() == text
    assert _clean(fixture)
