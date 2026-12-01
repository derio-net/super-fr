"""The leftovers gate (spec 2026-12-01-run-leftovers-phase, R1–R5)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.journal.model import (
    JournalEntry,
    effective_finding_states,
    leftover_ids,
    resolution_entry,
)


def test_an_empty_journal_folds_to_nothing() -> None:
    assert effective_finding_states([]) == {}


# --- R1: leftover_ids, the one definition ---------------------------------

_T = "2026-12-01T10:00:00Z"


def _finding(fid: str, scope_tag: str | None = None, *, state: str = "open") -> JournalEntry:
    return JournalEntry(
        kind="finding",
        scope="plan",
        id=fid,
        created=_T,
        phase=1,
        title=f"finding {fid}",
        state=state,  # type: ignore[arg-type]
        review_scope=scope_tag,  # type: ignore[arg-type]
    )


def _resolve(
    entries: list[JournalEntry], fid: str, state: str, *, operator: bool = False, **kw: str
) -> JournalEntry:
    target = next(e for e in entries if e.id == fid)
    return resolution_entry(
        target=target,
        scope="plan",
        taken={e.id for e in entries},
        created=_T,
        state=state,
        body="why",
        answered_by="operator" if operator else None,
        **kw,  # type: ignore[arg-type]
    )


def _journal(*specs: tuple[str, str | None, list[tuple[str, bool]]]) -> list[JournalEntry]:
    """Each spec: (id, review_scope tag, [(state, operator), ...] records)."""
    entries: list[JournalEntry] = []
    for fid, tag, records in specs:
        entries.append(_finding(fid, tag))
        for state, operator in records:
            extra = {"tracked_by": "#1"} if state == "deferred" else {}
            entries.append(_resolve(entries, fid, state, operator=operator, **extra))
    return entries


def test_a_reviewer_in_finding_moved_out_of_scope_without_the_operator_is_a_leftover() -> None:
    assert leftover_ids(_journal(("p1-r2", "in", [("out-of-scope", False)]))) == ["p1-r2"]


def test_the_operator_on_the_out_of_scope_record_lets_it_stand() -> None:
    assert leftover_ids(_journal(("p1-r2", "in", [("out-of-scope", True)]))) == []


def test_a_reviewer_out_finding_out_of_scope_is_not_a_leftover() -> None:
    assert leftover_ids(_journal(("p1-r3", "out", [("out-of-scope", False)]))) == []


@pytest.mark.parametrize("tag", [None, "in", "out"])
def test_a_run_authored_note_out_of_scope_is_a_leftover(tag: str | None) -> None:
    assert leftover_ids(_journal(("followup-x", tag, [("out-of-scope", False)]))) == ["followup-x"]


@pytest.mark.parametrize("fid", ["d-r1", "s2", "l-tests-r1", "p3a-r1"])
def test_every_reviewer_grammar_tagged_out_is_not_a_leftover(fid: str) -> None:
    assert leftover_ids(_journal((fid, "out", [("out-of-scope", False)]))) == []


@pytest.mark.parametrize("later", ["fixed", "refuted", "deferred"])
def test_a_leftover_later_closed_another_way_is_not_one(later: str) -> None:
    operator = later == "fixed"  # a fix out of out-of-scope needs the operator anyway
    entries = _journal(
        ("p1-r2", "in", [("out-of-scope", False), (later, operator)]),
        ("followup-x", None, [("out-of-scope", False), (later, operator)]),
    )
    assert leftover_ids(entries) == []


def test_an_open_finding_is_not_a_leftover() -> None:
    assert leftover_ids(_journal(("p1-r2", "in", []), ("followup-x", None, []))) == []


def test_the_last_out_of_scope_record_decides() -> None:
    # operator once, then reopened and moved out again without the operator
    entries = _journal(
        ("p1-r2", "in", [("out-of-scope", True), ("open", False), ("out-of-scope", False)])
    )
    assert leftover_ids(entries) == ["p1-r2"]


def test_leftovers_come_in_first_appearance_order() -> None:
    entries = _journal(
        ("followup-b", None, []),
        ("p1-r2", "in", [("out-of-scope", False)]),
    )
    entries.append(_resolve(entries, "followup-b", "out-of-scope"))
    assert leftover_ids(entries) == ["followup-b", "p1-r2"]


# --- R2: an out-of-scope operator claim is verified on every write path ----
#
# Pins existing behaviour: `fr.record.apply._verify` checks `answered_by:
# operator` on an out-of-scope record too, in the window that opens at the
# finding's LAST out-of-scope record, else at the finding itself.


@pytest.fixture
def _no_orphan_check(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.commands import journal_cmd

    monkeypatch.setattr(journal_cmd, "_orphan_refusal", lambda *a, **k: None)


def _repo_with(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *entries: JournalEntry) -> Path:
    from fr.journal.model import append_journal_entry

    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    monkeypatch.chdir(root)
    path = root / "docs/superpowers/journals/plans/S.md"
    for e in entries:
        append_journal_entry(path, "S", e)
    return path


def _at(stamp: str, fid: str = "f1", **kw: object) -> JournalEntry:
    base: dict[str, object] = {
        "kind": "finding",
        "scope": "plan",
        "created": stamp,
        "phase": 1,
        "state": "open",
    }
    base.update(kw)
    if "resolves" in base:
        base.setdefault("id", f"{fid}-resolved-{stamp[:4]}")
        base.setdefault("title", f"resolves {fid}")
    else:
        base.setdefault("id", fid)
        base.setdefault("title", "a leftover")
        base.setdefault("review_scope", "in")
    return JournalEntry(**base)  # type: ignore[arg-type]


def _out_with_operator(env: dict[str, str]):  # type: ignore[no-untyped-def]
    from fr.cli import app
    from typer.testing import CliRunner

    return CliRunner().invoke(
        app,
        [
            *("journal", "resolve", "--scope", "plan", "--slug", "S", "--id", "f1"),
            *("--state", "out-of-scope", "--note", "the operator said so"),
            *("--answered-by", "operator"),
        ],
        env=env,
    )


def _claude(tmp_path: Path, session: str) -> dict[str, str]:
    return {
        "FR_HARNESS": "claude-code",
        "FR_TRANSCRIPT_ROOT": str(tmp_path / "projects"),
        "CLAUDE_CODE_SESSION_ID": session,
    }


@pytest.mark.usefixtures("_no_orphan_check")
class TestOutOfScopeOperatorClaim:
    def test_no_answer_since_the_last_out_of_scope_record_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from tests.unit.transcript_sessions import asked_at

        # finding 2001, out-of-scope 2050, reopened 2051; the answer (2030) sits
        # after the finding but before its last out-of-scope record.
        path = _repo_with(
            tmp_path,
            monkeypatch,
            _at("2001-01-01T00:00:00Z"),
            _at("2050-01-01T00:00:00Z", resolves="f1", out_of_scope=True),
            _at("2051-01-01T00:00:00Z", resolves="f1"),
        )
        asked_at(tmp_path / "projects", "2030-01-01T00:00:00.000Z", session_id="s-q")
        before = path.read_text()
        res = _out_with_operator(_claude(tmp_path, "s-q"))
        assert res.exit_code == 2, res.output
        assert "no answered question" in " ".join(res.output.split())
        assert path.read_text() == before

    def test_with_no_out_of_scope_record_the_window_opens_at_the_finding(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from tests.unit.transcript_sessions import asked_at

        path = _repo_with(tmp_path, monkeypatch, _at("2001-01-01T00:00:00Z"))
        asked_at(tmp_path / "projects", "2000-01-01T00:00:00.000Z", session_id="s-q")
        before = path.read_text()
        res = _out_with_operator(_claude(tmp_path, "s-q"))
        assert res.exit_code == 2, res.output
        assert path.read_text() == before

    def test_an_answer_since_is_accepted_and_the_leftover_stands(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from fr.journal.model import parse_journal

        from tests.unit.transcript_sessions import asked_at

        path = _repo_with(tmp_path, monkeypatch, _at("2001-01-01T00:00:00Z"))
        asked_at(tmp_path / "projects", "2030-01-01T00:00:00.000Z", session_id="s-q")
        res = _out_with_operator(_claude(tmp_path, "s-q"))
        assert res.exit_code == 0, res.output
        assert "answered_by=operator" in path.read_text()
        assert leftover_ids(parse_journal(path.read_text())) == []

    def test_an_unobservable_answer_is_recorded_with_the_advisory_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        path = _repo_with(tmp_path, monkeypatch, _at("2001-01-01T00:00:00Z"))
        res = _out_with_operator(_claude(tmp_path, "no-such-session"))
        assert res.exit_code == 0, res.output
        assert "could not verify" in res.output
        assert "answered_by=operator" in path.read_text()
