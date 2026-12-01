"""A reviewer-grammar finding id is written only by the review step that owns it
(spec 2026-12-01-run-leftovers-phase R1a; review p1-r2, p1-r3).

R1a judges ids journaled inside a review step's window; an id minted at any other
time escaped it. The record engine closes that at write time: a `journal:` finding
whose id matches a reviewer grammar is refused unless the record's own step is a
review step owning that grammar. `fr journal add` applies the same rule against the
branch's running review unit, and with no run on the branch has nothing to judge."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.journal.model import journal_path, parse_journal

from tests.unit.record_support import (
    RUN,
    SLUG,
    commit_all,
    fr,
    implement_record,
    snapshot,
    started_run,
    write_record,
)

pytestmark = pytest.mark.own_artifacts


def _resolve(root: Path, record: Path, step: str = "implement-phase"):
    return fr(
        root,
        ["run", "resolve", RUN, "--step", step, "--item", "phase/1", "--record", str(record),
         "--no-advance"],
    )  # fmt: skip


def _finding(fid: str, scope: str = "out") -> dict[str, object]:
    return {"kind": "finding", "id": fid, "title": f"finding {fid}", "body": "b",
            "review_scope": scope}  # fmt: skip


def _journal_ids(root: Path) -> set[str]:
    path = journal_path(root, "plan", SLUG)
    return {e.id for e in parse_journal(path.read_text())} if path.is_file() else set()


@pytest.mark.parametrize("fid", ["p1-r9", "p2a-r1", "s3", "s-r1-13", "d-r1", "l-tests-r1"])
def test_an_implement_record_journaling_a_reviewer_id_is_refused_with_nothing_written(
    tmp_path: Path, fid: str
) -> None:
    root = started_run(tmp_path)
    record = write_record(root, implement_record(journal=[_finding(fid)], resolves=None))
    commit_all(root, "record")
    files = snapshot(root)

    out = _resolve(root, record)

    assert out.exit_code == 2, out.output
    flat = " ".join(out.output.split())
    assert fid in flat
    assert "outside the reviewer grammars" in flat
    assert snapshot(root) == files
    assert fid not in _journal_ids(root)


def test_an_implement_record_journaling_its_own_note_id_still_applies(tmp_path: Path) -> None:
    root = started_run(tmp_path)
    record = write_record(root, implement_record())  # its finding is `p1-f1`
    commit_all(root, "record")

    assert _resolve(root, record).exit_code == 0


def _implemented(tmp_path: Path) -> Path:
    root = started_run(tmp_path)
    record = write_record(root, implement_record())
    commit_all(root, "record")
    assert _resolve(root, record).exit_code == 0
    adv = fr(root, ["run", "advance", RUN])
    assert adv.exit_code == 0, adv.output
    return root


def _review_record(*journal: dict[str, object]) -> dict[str, object]:
    from fr.record.model import RECORD_SCHEMA_VERSION

    return {
        "schema_version": RECORD_SCHEMA_VERSION,
        "run": RUN,
        "step": "review-phase",
        "item": "phase/1",
        "outcome": "done",
        "journal": [
            {"kind": "review", "id": "r-p1", "title": "phase 1 review", "body": "clean"},
            *journal,
        ],
        "resolves": [{"id": "p1-r1", "state": "out-of-scope", "body": "not this change's"}],
        "evidence": {"review": "r-p1", "reviewer": "reviewer-1"},
    }


def test_a_review_phase_record_journaling_its_reviewers_id_passes(tmp_path: Path) -> None:
    root = _implemented(tmp_path)
    record = write_record(root, _review_record(_finding("p1-r1")))
    commit_all(root, "review record")

    out = _resolve(root, record, step="review-phase")

    assert out.exit_code == 0, out.output
    assert "p1-r1" in _journal_ids(root)


def test_a_review_phase_record_may_not_journal_another_reviews_grammar(tmp_path: Path) -> None:
    root = _implemented(tmp_path)
    record = write_record(root, _review_record(_finding("p1-r1"), _finding("s-r1-13")))
    commit_all(root, "review record")
    files = snapshot(root)

    out = _resolve(root, record, step="review-phase")

    assert out.exit_code == 2, out.output
    flat = " ".join(out.output.split())
    assert "may not journal finding(s) under a reviewer's id: s-r1-13" in flat
    assert snapshot(root) == files


# --- the verb ----------------------------------------------------------------


def _add(root: Path, fid: str):
    return fr(
        root,
        ["journal", "add", "--scope", "plan", "--slug", SLUG, "--kind", "finding",
         "--state", "open", "--phase", "1", "--id", fid, "--review-scope", "out",
         "--title", f"finding {fid}"],
    )  # fmt: skip


def test_the_verb_with_a_running_implement_unit_refuses_a_reviewer_id(tmp_path: Path) -> None:
    root = started_run(tmp_path)  # implement-phase phase/1 is running
    files = snapshot(root)

    out = _add(root, "p1-r9")

    assert out.exit_code == 2, out.output
    assert "outside the reviewer grammars" in " ".join(out.output.split())
    assert snapshot(root) == files


def test_the_verb_with_a_running_review_unit_journals_its_grammar(tmp_path: Path) -> None:
    root = _implemented(tmp_path)  # review-phase phase/1 is running

    out = _add(root, "p1-r1")

    assert out.exit_code == 0, out.output
    assert "p1-r1" in _journal_ids(root)


def test_the_verb_journals_a_note_id_while_any_unit_runs(tmp_path: Path) -> None:
    root = started_run(tmp_path)

    assert _add(root, "note-cache").exit_code == 0
