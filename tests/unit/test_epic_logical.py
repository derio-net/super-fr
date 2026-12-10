"""`epic:` as a logical reference kind with checked anchors (spec 2026-11-29-epics-architect R8)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.acceptance.logical import (
    LOGICAL_KINDS,
    epic_dirs,
    is_logical,
    parse_logical,
    resolution_problem,
    resolve_logical,
)
from fr.artifacts.paths import ARTIFACT_ROOT

from tests.unit.epic_helpers import EPIC, write, write_epic


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    write_epic(tmp_path, "demo")
    write_epic(tmp_path, "old", archived=True)
    return tmp_path


def test_epic_is_a_logical_kind() -> None:
    assert "epic" in LOGICAL_KINDS
    assert is_logical("epic:demo") and is_logical("epic:demo#D1")
    assert parse_logical("epic:demo#S1").kind == "epic"
    assert epic_dirs() == (f"{ARTIFACT_ROOT}/epics/", f"{ARTIFACT_ROOT}/implemented/epics/")


def test_a_slug_resolves_live_then_archived(repo: Path) -> None:
    assert resolve_logical("epic:demo", repo) == Path(f"{ARTIFACT_ROOT}/epics/demo.md")
    assert resolve_logical("epic:old", repo) == Path(f"{ARTIFACT_ROOT}/implemented/epics/old.md")


@pytest.mark.parametrize("anchor", ["D1", "D2", "S1", "S2"])
def test_a_held_anchor_resolves(repo: Path, anchor: str) -> None:
    assert resolve_logical(f"epic:demo#{anchor}", repo) is not None
    assert resolution_problem(f"epic:old#{anchor}", repo) is None


@pytest.mark.parametrize("anchor", ["D9", "S9", "X1", "Q1", "R1"])
def test_an_anchor_the_epic_does_not_hold_does_not_resolve(repo: Path, anchor: str) -> None:
    assert resolve_logical(f"epic:demo#{anchor}", repo) is None
    problem = resolution_problem(f"epic:demo#{anchor}", repo)
    assert problem is not None and anchor in problem


def test_an_unknown_epic_does_not_resolve(repo: Path) -> None:
    assert resolve_logical("epic:nope", repo) is None
    assert "nope" in (resolution_problem("epic:nope", repo) or "")


def test_an_unparseable_epic_resolves_nothing_and_says_so(tmp_path: Path) -> None:
    write(tmp_path, f"{ARTIFACT_ROOT}/epics/bad.md", "no front matter\n")
    assert resolve_logical("epic:bad#D1", tmp_path) is None
    assert "bad" in (resolution_problem("epic:bad#D1", tmp_path) or "")


def test_spec_and_plan_refs_are_unchanged(tmp_path: Path) -> None:
    write(tmp_path, f"{ARTIFACT_ROOT}/specs/s-design.md", "x\n")
    write(tmp_path, f"{ARTIFACT_ROOT}/plans/p/_meta.yaml", "x\n")
    assert resolve_logical("spec:s#R99", tmp_path) == Path(f"{ARTIFACT_ROOT}/specs/s-design.md")
    assert resolve_logical("plan:p", tmp_path) == Path(f"{ARTIFACT_ROOT}/plans/p")
    assert resolution_problem("spec:nope", tmp_path) is not None


def test_the_epic_fixture_is_what_the_anchors_read() -> None:
    assert "| D1 |" in EPIC and "| S2 |" in EPIC
