"""`fr.epic.check.check_epic`: decisions, journal linkage and the cross-file rules
(spec 2026-11-29-epics-architect R6, R7, R9)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.epic import check
from fr.epic.check import Problem, check_epic, check_spec_links
from fr.epic.model import EpicError

from tests.unit.epic_helpers import (
    EPIC,
    add_entries,
    charted,
    decision,
    git_repo,
    write_epic,
    write_spec,
)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git_repo(tmp_path)
    write_epic(tmp_path)
    add_entries(tmp_path, "demo", decision("d1"), decision("d2"))
    return tmp_path


def _codes(root: Path) -> list[str]:
    return [p.code for p in check_epic(root, "demo")]


def test_a_clean_epic_has_no_problems(repo: Path) -> None:
    assert check_epic(repo, "demo") == []


def test_a_problem_is_a_code_and_a_message() -> None:
    assert Problem("x", "y").code == "x"


def test_a_row_naming_no_entry(repo: Path) -> None:
    write_epic(repo, text=EPIC.replace("| D2 | Two. | d2 |", "| D2 | Two. | nope |"))
    problems = check_epic(repo, "demo")
    # the entry the row used to name is now named by no row
    assert [p.code for p in problems] == ["decision-entry-missing", "decision-orphan"]
    assert "D2" in problems[0].message and "nope" in problems[0].message


def test_a_row_naming_an_entry_that_is_not_a_decision(tmp_path: Path) -> None:
    git_repo(tmp_path)
    write_epic(tmp_path)
    add_entries(tmp_path, "demo", decision("d1"), decision("d2", kind="discovery"))
    assert _codes(tmp_path) == ["decision-entry-kind"]


def test_a_decision_with_neither_operator_nor_import(tmp_path: Path) -> None:
    git_repo(tmp_path)
    write_epic(tmp_path)
    add_entries(tmp_path, "demo", decision("d1"), decision("d2", operator=False))
    assert _codes(tmp_path) == ["decision-unanswered"]


def test_an_imported_decision_follows_its_reference(tmp_path: Path) -> None:
    git_repo(tmp_path)
    write_epic(tmp_path)
    add_entries(tmp_path, "src", decision("origin-1"), scope="spec")
    add_entries(
        tmp_path,
        "demo",
        decision("d1"),
        decision("d2", imported="spec:src#origin-1"),
    )
    assert _codes(tmp_path) == []


def test_an_import_whose_entry_or_journal_is_missing(tmp_path: Path) -> None:
    git_repo(tmp_path)
    write_epic(tmp_path)
    add_entries(tmp_path, "src", decision("origin-1"), scope="spec")
    add_entries(tmp_path, "demo", decision("d1"), decision("d2", imported="spec:src#nope"))
    assert _codes(tmp_path) == ["decision-import-dangling"]
    (tmp_path / f"{ARTIFACT_ROOT}/journals/epics/demo.md").unlink()
    add_entries(tmp_path, "demo", decision("d1"), decision("d2", imported="plan:absent#x"))
    assert _codes(tmp_path) == ["decision-import-dangling"]


def test_an_import_resolves_through_an_archived_journal(tmp_path: Path) -> None:
    git_repo(tmp_path)
    write_epic(tmp_path)
    src = add_entries(tmp_path, "src", decision("origin-1"), scope="spec")
    archived = tmp_path / f"{ARTIFACT_ROOT}/implemented/journals/specs/src.md"
    archived.parent.mkdir(parents=True)
    src.rename(archived)
    add_entries(tmp_path, "demo", decision("d1"), decision("d2", imported="spec:src#origin-1"))
    assert _codes(tmp_path) == []


def test_a_decision_no_row_names_is_an_orphan(repo: Path) -> None:
    add_entries(repo, "demo", decision("d3"))
    problems = check_epic(repo, "demo")
    assert [p.code for p in problems] == ["decision-orphan"]
    assert "d3" in problems[0].message


def test_a_superseded_entry_no_row_names_is_accepted(repo: Path) -> None:
    write_epic(repo, text=EPIC.replace("| D2 | Two. | d2 |", "| D2 | Two. | d2b |"))
    add_entries(repo, "demo", decision("d2b", supersedes="d2"))
    assert check_epic(repo, "demo") == []


def test_a_withdrawn_row_needs_a_superseding_entry(repo: Path) -> None:
    withdrawn = EPIC.replace("| D2 | Two. | d2 |", "| D2 | withdrawn | d2 |")
    write_epic(repo, text=withdrawn)
    assert _codes(repo) == ["decision-withdrawn-unbacked"]
    write_epic(repo, text=withdrawn.replace("| d2 |", "| d2b |"))
    add_entries(repo, "demo", decision("d2b", supersedes="d2"))
    assert check_epic(repo, "demo") == []


def test_the_structure_problems_come_first(repo: Path) -> None:
    write_epic(repo, text=EPIC.replace("## Non-goals\nNone.\n", ""))
    problems = check_epic(repo, "demo")
    assert problems[0].code == "structure"
    assert "Non-goals" in problems[0].message


def test_an_unreadable_epic_is_one_structure_problem(repo: Path) -> None:
    write_epic(repo, text="no front matter\n")
    assert _codes(repo) == ["structure"]


def test_a_live_and_an_archived_epic_sharing_a_slug(repo: Path) -> None:
    write_epic(repo, archived=True)
    assert "slug-duplicate" in _codes(repo)


def test_a_missing_epic_is_refused(repo: Path) -> None:
    with pytest.raises(EpicError, match="absent"):
        check_epic(repo, "absent")


def test_a_spec_naming_an_unknown_sub_feature(repo: Path) -> None:
    write_spec(repo, "2026-11-30-a", "demo#S9")
    problems = check_epic(repo, "demo")
    assert [p.code for p in problems] == ["spec-link-dangling"]
    assert "S9" in problems[0].message


def test_two_live_specs_naming_one_sub_feature(repo: Path) -> None:
    write_spec(repo, "2026-11-30-a", "demo#S1")
    write_spec(repo, "2026-11-30-b", "demo#S1")
    assert _codes(repo) == ["spec-link-duplicate"]


def test_an_archived_and_a_live_spec_may_name_one_sub_feature(repo: Path) -> None:
    write_spec(repo, "2026-10-01-a", "demo#S1", archived=True)
    write_spec(repo, "2026-11-30-b", "demo#S1")
    assert check_epic(repo, "demo") == []


def test_a_malformed_key_is_reported_once_for_the_repo_and_under_no_epic(repo: Path) -> None:
    write_spec(repo, "2026-11-30-a", "'demo'")
    assert _codes(repo) == []
    assert [p.code for p in check_spec_links(repo)] == ["spec-link-malformed"]


def test_a_live_spec_naming_no_epic_is_refused(repo: Path) -> None:
    write_spec(repo, "2026-11-30-a", "nosuch#S1")
    problems = check_spec_links(repo)
    assert [p.code for p in problems] == ["spec-link-unresolved"]
    assert "2026-11-30-a-design.md" in problems[0].message and "nosuch" in problems[0].message


def test_a_spec_naming_an_archived_epic_resolves(repo: Path) -> None:
    write_epic(repo, "gone", archived=True)
    write_spec(repo, "2026-11-30-a", "gone#S1")
    write_spec(repo, "2026-10-01-old", "nosuch#S1", archived=True)  # frozen: not judged
    assert check_spec_links(repo) == []


def test_the_ready_check_is_a_group_of_not_ready_problems(repo: Path) -> None:
    problems = check_epic(repo, "demo", ready_for="S2")
    assert [p.code for p in problems] == ["not-ready"]
    assert check_epic(repo, "demo", ready_for="S1") == []
    write_spec(repo, "2026-10-01-a", "demo#S1", archived=True)
    assert check_epic(repo, "demo", ready_for="S2") == []
    assert [p.code for p in check_epic(repo, "demo", ready_for="S9")] == ["not-ready"]


# --- relationships across charts (spec 2026-12-batch-epic-relationships R4, R8) -------------

OBSERVE = EPIC.replace("| S2 | second | |", "| S2 | second | #22 |")
BACK = "| L1 | needs | S1 | epic:demo#S1 | Back. | D1 |\n"


@pytest.mark.parametrize(
    ("rows", "others", "code"),
    [
        ("| L1 | needs | S2 | epic:gone#S1 | Why. | D1 |\n", {}, "relationship-target-missing"),
        (
            "| L1 | needs | S2 | epic:observe#S9 | Why. | D1 |\n",
            {"observe": OBSERVE},
            "relationship-child-missing",
        ),
        (
            "| L1 | related | | epic:observe | Why. | |\n",
            {"observe": "no front matter\n"},
            "relationship-target-unreadable",
        ),
        (
            "| L1 | needs | S1 | epic:observe#S1 | Why. | D1 |\n",
            {"observe": charted(OBSERVE, BACK)},
            "relationship-cycle",
        ),
        (
            "| L1 | part-of | | epic:observe | Why. | |\n",
            {"observe": charted(OBSERVE, "| L1 | part-of | | epic:demo | Back. | |\n")},
            "overview-cycle",
        ),
    ],
)
def test_check_refuses_each_broken_reference_and_cycle(
    repo: Path, rows: str, others: dict[str, str], code: str
) -> None:
    write_epic(repo, text=charted(EPIC, rows))
    for slug, text in others.items():
        write_epic(repo, slug, text)
    assert _codes(repo) == [code]


@pytest.mark.parametrize(
    "row",
    [
        "| L1 | needs | S1 | epic:demo#S2 | It. | D1 |\n",
        "| L1 | needs | S1 | epic:demo#S2 | It. | |\n",
        "| L1 | related | | epic:demo#S2 | It. | |\n",
    ],
    ids=["binding", "suggestion", "related"],
)
def test_check_refuses_a_chart_that_lacks_a_child_another_chart_names(repo: Path, row: str) -> None:
    write_epic(repo, "observe", charted(OBSERVE, row))
    assert _codes(repo) == []
    without = repo / "edited" / "demo.md"
    without.parent.mkdir()
    without.write_text(EPIC.replace("| S2 | second | | S1 | The second. |\n", ""))
    problems = check_epic(repo, "demo", path=without)
    assert [p.code for p in problems] == ["relationship-named-child-missing"]
    assert "observe#L1" in problems[0].message


class _States:
    def __init__(self, states: dict[str, str]) -> None:
        self.states = states

    def state(self, ref: str):  # type: ignore[no-untyped-def]
        return self.states.get(ref)


def test_ready_holds_the_child_a_binding_row_names_after_its_own_reasons(repo: Path) -> None:
    rows = "| L1 | needs | S2 | epic:observe#S2 | Reads its contract. | D1 |\n"
    write_epic(repo, text=charted(EPIC, rows))
    write_epic(repo, "observe", OBSERVE)
    issues = _States({"#22": "open"})
    problems = check_epic(repo, "demo", ready_for="S2", issues=issues)
    assert [p.message for p in problems] == [
        "S2 needs S1 (first) is not delivered",
        "L1: S2 needs observe#S2 (Reads its contract.): it is not delivered",
    ]
    assert check_epic(repo, "demo", ready_for="S1", issues=issues) == []
    write_spec(repo, "2026-10-01-a", "demo#S1", archived=True)
    assert check_epic(repo, "demo", ready_for="S2", issues=_States({"#22": "closed"})) == []


def test_a_slug_the_charts_do_not_hold_is_refused_not_skipped(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = "| L1 | needs | S2 | epic:observe#S2 | Reads its contract. | D1 |\n"
    write_epic(repo, text=charted(EPIC, rows))
    write_epic(repo, "observe", OBSERVE)
    # As on a filesystem that ignores case: `Demo` finds the file the charts hold as `demo`.
    found = check.locate_epic
    monkeypatch.setattr(check, "locate_epic", lambda root, slug: found(root, slug.lower()))
    with pytest.raises(EpicError, match="no epic 'Demo'"):
        check_epic(repo, "Demo", ready_for="S2", issues=_States({"#22": "open"}))
    with pytest.raises(EpicError, match="no epic 'Demo'"):
        check_epic(repo, "Demo")


def test_an_unreadable_archived_spec_leaves_a_target_with_no_issue_unknown(repo: Path) -> None:
    rows = "| L1 | needs | S2 | epic:observe#S2 | Reads its contract. | D1 |\n"
    write_epic(repo, text=charted(EPIC, rows))
    write_epic(repo, "observe", EPIC)
    broken = write_spec(repo, "2026-10-01-broken", "observe#S2", archived=True)
    broken.write_text(
        broken.read_text().replace("fr_schema: 2\n", "fr_schema: 2\nmade: 2026-13-45\n")
    )
    problems = check_epic(repo, "demo", ready_for="S2")
    held = [p.message for p in problems if p.message.startswith("L1:")]
    assert held and "no readable spec delivers it" in held[0] and "2026-10-01-broken" in held[0]
