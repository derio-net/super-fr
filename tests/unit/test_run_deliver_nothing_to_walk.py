"""`deliver` records "not applicable" for a Test Plan step that declares nothing to walk
(spec 2026-12-03-metadata-off-product-branch R10; plan 2026-12-07-readers-and-closeout
phase 5, task 2).

The rule: a step whose text, after its gate tag and its pointers, starts with `Nothing to
walk` gets the outcome `n/a` in the spec journal, in the deliver resolve's own commit, so
the close-out never holds on it. Every other step is left to the walker.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.journal.model import parse_journal
from fr.spec import declares_nothing_to_walk, test_plan_steps

from tests.unit.record_support import commit_all, git, suite_ran_last
from tests.unit.test_deliver_local_stamp import _at_deliver, _deliver_twice, live

__all__ = ["live"]

pytestmark = pytest.mark.own_artifacts

JOURNAL = Path("docs/superpowers/journals/specs/spec.md")


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        ("Nothing to walk: the change is internal.", True),
        ("(rows: r1) nothing to walk here.", True),
        ("Nothing to walk.", True),
        # a step a gate owns is that gate's to walk: deliver never discharges it (p5-r2)
        ("[tester] Nothing to walk, the page is unchanged.", False),
        ("[devops@prod] Nothing to walk.", False),
        ("(op: o1) Nothing to walk.", False),
        # a word boundary: a walkthrough is something to walk
        ("Nothing to walkthrough the page.", False),
        ("Walk the page; nothing to walk elsewhere.", False),
        ("Run the widget.", False),
    ],
)
def test_the_detector_reads_the_step_text_after_its_tag_and_pointers(
    item: str, expected: bool
) -> None:
    (step,) = test_plan_steps(f"# S\n\n## Test Plan\n\n1. {item}\n")
    assert declares_nothing_to_walk(step) is expected


def test_deliver_records_not_applicable_for_a_step_with_nothing_to_walk(
    tmp_path: Path, live: dict[str, str]
) -> None:
    root = _at_deliver(tmp_path)
    spec = root / "docs" / "spec.md"
    spec.write_text(
        spec.read_text() + "\n## Test Plan\n\n1. Run the widget and see it spin.\n"
        "2. Nothing to walk: the change is internal.\n"
    )
    commit_all(root, "test plan")
    suite_ran_last(root)

    out = _deliver_twice(root, live)

    assert out.exit_code == 0, out.output
    entries = {e.id: e for e in parse_journal((root / JOURNAL).read_text())}
    assert "test-plan-step-1" not in entries
    step2 = entries["test-plan-step-2"]
    assert step2.kind == "discovery" and step2.title == "Test Plan step 2: n/a"
    assert "Nothing to walk" in step2.body and "Reason:" in step2.body
    # in the resolve's own commit
    assert git(root, "status", "--porcelain", "--", str(JOURNAL)).strip() == ""
    touched = git(root, "show", "--name-only", "--format=%s", "HEAD").splitlines()
    assert "deliver" in touched[0] and str(JOURNAL) in touched


def test_a_step_already_recorded_is_left_alone(tmp_path: Path, live: dict[str, str]) -> None:
    from fr.journal.model import JournalEntry, append_journal_entry

    root = _at_deliver(tmp_path)
    spec = root / "docs" / "spec.md"
    spec.write_text(spec.read_text() + "\n## Test Plan\n\n1. Nothing to walk: internal.\n")
    append_journal_entry(
        root / JOURNAL, "spec",
        JournalEntry(kind="discovery", scope="spec", id="test-plan-step-1",
                     created="2026-12-01T10:00:00+00:00", title="Test Plan step 1: ran",
                     body="Step: x\n\nEvidence: walked anyway"),
    )  # fmt: skip
    commit_all(root, "test plan")
    suite_ran_last(root)

    out = _deliver_twice(root, live)

    assert out.exit_code == 0, out.output
    ids = [e.id for e in parse_journal((root / JOURNAL).read_text())]
    assert ids.count("test-plan-step-1") == 1 and "test-plan-step-1-2" not in ids
