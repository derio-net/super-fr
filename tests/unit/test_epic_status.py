"""`fr.epic.status`: four derived facts per sub-feature, stored nowhere (R11)."""

from __future__ import annotations

from pathlib import Path

from fr.artifacts.paths import ARTIFACT_ROOT
from fr.epic.ready import OfflineIssues
from fr.epic.status import status

from tests.unit.epic_helpers import EPIC, git_repo, write, write_epic, write_spec

WITH_ISSUES = EPIC.replace("| S1 | first | |", "| S1 | first | #11 |")


class Closed:
    def state(self, ref: str):  # type: ignore[no-untyped-def]
        return "closed" if ref == "#11" else None


def test_the_four_facts_per_sub_feature(tmp_path: Path) -> None:
    git_repo(tmp_path)
    write_epic(tmp_path, text=WITH_ISSUES)
    spec = write_spec(tmp_path, "2026-11-30-first", "demo#S1")
    spec.write_text(
        spec.read_text()
        + "| Plan | Repo | File | Depends on |\n|---|---|---|---|\n"
        + "| 2026-11-30-first | super-fr | plans/2026-11-30-first | — |\n"
    )
    write(
        tmp_path,
        f"{ARTIFACT_ROOT}/runs/2026-11-30-feat-first.yaml",
        "run: 2026-11-30-feat-first\nsteps:\n  brainstorm:\n    state: done\n    emitted:\n"
        f"      spec: {ARTIFACT_ROOT}/specs/{spec.name}\n",
    )
    found = status(tmp_path, "demo", Closed())
    first, second = found.rows
    assert found.unreadable == []
    assert (first.id, first.issue, first.spec, first.archived) == (
        "S1",
        "closed",
        spec.name,
        False,
    )
    assert first.plan == "2026-11-30-first" and first.run == "2026-11-30-feat-first"
    assert (second.id, second.issue, second.spec, second.plan, second.run) == (
        "S2",
        "no issue",
        None,
        None,
        None,
    )


def test_offline_prints_a_dash_for_the_issue_state(tmp_path: Path) -> None:
    git_repo(tmp_path)
    write_epic(tmp_path, text=WITH_ISSUES)
    rows = status(tmp_path, "demo", OfflineIssues()).rows
    assert [r.issue for r in rows] == ["—", "no issue"]


def test_an_unreadable_issue_says_so(tmp_path: Path) -> None:
    git_repo(tmp_path)
    write_epic(tmp_path, text=WITH_ISSUES)

    class Blind:
        def state(self, ref: str):  # type: ignore[no-untyped-def]
            return None

    assert status(tmp_path, "demo", Blind()).rows[0].issue == "unreadable"


def test_an_archived_spec_is_reported_as_archived_and_the_run_still_matches(
    tmp_path: Path,
) -> None:
    git_repo(tmp_path)
    write_epic(tmp_path)
    spec = write_spec(tmp_path, "2026-10-01-old", "demo#S1", archived=True)
    write(
        tmp_path,
        f"{ARTIFACT_ROOT}/implemented/runs/old-run.yaml",
        f"steps:\n  brainstorm:\n    emitted:\n      spec: {ARTIFACT_ROOT}/specs/{spec.name}\n",
    )
    row = status(tmp_path, "demo", OfflineIssues()).rows[0]
    assert row.archived and row.spec == spec.name and row.run == "old-run"


def test_status_writes_nothing(tmp_path: Path) -> None:
    git_repo(tmp_path)
    write_epic(tmp_path)
    before = sorted(p for p in tmp_path.rglob("*") if ".git" not in p.parts)
    status(tmp_path, "demo", OfflineIssues())
    assert sorted(p for p in tmp_path.rglob("*") if ".git" not in p.parts) == before
