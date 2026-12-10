"""`fr.epic.close`: the close invariant's offline half (spec 2026-11-29-epics-architect R19)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.epic.close import apply_close, close_plan
from fr.epic.model import EpicError
from fr.epic.ready import OfflineIssues

from tests.unit.epic_helpers import (
    EPIC,
    add_entries,
    decision,
    git_repo,
    write_epic,
    write_spec,
)

NO_SUB = EPIC.split("## Sub-features")[0] + (
    "## Sub-features\n| ID | Slug | Issue | Needs | Builds |\n"
    "|----|------|-------|-------|--------|\n"
    "\n## Open questions\n| ID | Question | Blocks |\n|----|----------|--------|\n\n"
    "## Non-goals\nNone.\n"
)


def _delivered(root: Path) -> None:
    write_spec(root, "2026-10-01-a", "demo#S1", archived=True)
    write_spec(root, "2026-10-02-b", "demo#S2", archived=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git_repo(tmp_path)
    write_epic(tmp_path)
    add_entries(tmp_path, "demo", decision("d1"), decision("d2"))
    return tmp_path


def test_it_refuses_while_a_sub_feature_is_undelivered(repo: Path) -> None:
    write_spec(repo, "2026-10-01-a", "demo#S1", archived=True)
    plan = close_plan(repo, "demo", OfflineIssues())
    assert plan.moves == ()
    assert plan.refusals == ("S2 (second) is not delivered",)


def test_it_refuses_while_a_question_is_open(repo: Path) -> None:
    _delivered(repo)
    write_epic(
        repo,
        text=EPIC.replace(
            "|----|----------|--------|\n", "|----|----------|--------|\n| Q1 | Why? | S2 |\n"
        ),
    )
    plan = close_plan(repo, "demo", OfflineIssues())
    assert [r.split(":")[0] for r in plan.refusals] == ["Q1 is open"]


def test_it_refuses_an_epic_with_no_sub_feature(repo: Path) -> None:
    write_epic(repo, text=NO_SUB)
    assert close_plan(repo, "demo", OfflineIssues()).refusals == (
        "the epic has no sub-feature: there is nothing it delivered",
    )


def test_it_refuses_an_archived_epic(repo: Path) -> None:
    write_epic(repo, "gone", archived=True)
    assert "already archived" in close_plan(repo, "gone", OfflineIssues()).refusals[0]


def test_a_delivered_epic_plans_the_two_moves(repo: Path) -> None:
    _delivered(repo)
    plan = close_plan(repo, "demo", OfflineIssues())
    assert plan.refusals == ()
    assert [
        (m.src.relative_to(repo).as_posix(), m.dst.relative_to(repo).as_posix()) for m in plan.moves
    ] == [
        (f"{ARTIFACT_ROOT}/epics/demo.md", f"{ARTIFACT_ROOT}/implemented/epics/demo.md"),
        (
            f"{ARTIFACT_ROOT}/journals/epics/demo.md",
            f"{ARTIFACT_ROOT}/implemented/journals/epics/demo.md",
        ),
    ]


def test_apply_performs_the_moves_through_the_mover(repo: Path) -> None:
    _delivered(repo)
    done: list[tuple[Path, Path]] = []
    apply_close(close_plan(repo, "demo", OfflineIssues()), lambda s, d: done.append((s, d)))
    assert len(done) == 2


def test_apply_moves_nothing_on_a_refusal(repo: Path) -> None:
    done: list[tuple[Path, Path]] = []
    with pytest.raises(EpicError, match="S1"):
        apply_close(close_plan(repo, "demo", OfflineIssues()), lambda s, d: done.append((s, d)))
    assert done == []
