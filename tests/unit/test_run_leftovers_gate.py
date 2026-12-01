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


# --- R1a: the reverse reviewer-return check ---------------------------------
#
# A reviewer-grammar id the step's reviewers did not return, journaled since the
# step opened, is the orchestrator's own note wearing a reviewer's id: refused.

_OPENED = "2026-06-01T00:00:00+00:00"
_BEFORE = "2026-05-01T00:00:00+00:00"
_SINCE = "2026-06-02T00:00:00+00:00"


class _View:
    def __init__(self, found: list[object]) -> None:
        self.found = found
        self.session = "s-1"

    def dispatches(self, _start: object) -> list[object]:
        return self.found


def _child(agent: str, returned: str | None) -> object:
    import datetime as dt

    from fr.run.observed import ChildDispatch

    return ChildDispatch(agent, "reviewer", dt.datetime(2026, 6, 1, 1, tzinfo=dt.UTC), returned)


def _block(*rows: str) -> str:
    return "done.\n```review-findings\n" + "\n".join(rows) + "\n```\n"


def _observe(monkeypatch: pytest.MonkeyPatch, view: _View | None) -> None:
    import fr.run.observed as observed

    monkeypatch.setattr(observed, "observed_session", lambda _env: view)
    monkeypatch.setattr(observed, "why_unobservable", lambda _h, _env, what: f"no {what} here")


def _f(fid: str, created: str, *, scope: str = "plan", phase: int | None = None) -> JournalEntry:
    return JournalEntry(
        kind="finding",
        scope=scope,  # type: ignore[arg-type]
        id=fid,
        created=created,
        phase=phase,
        title=f"finding {fid}",
        state="open",
        review_scope="out",
    )


def _check(entries: list[JournalEntry], target: object, reviewer: str = "rev-1") -> list[str]:
    """Run the forward + reverse check; the refusal's lines, or [] when it passes."""
    from fr.run.evidence.review import check_returned_findings
    from fr.run.verdict import RunRefusal

    warned: list[str] = []
    try:
        check_returned_findings(
            "k",
            entries,
            target,  # type: ignore[arg-type]
            _OPENED,
            reviewer,
            warn=lambda s: warned.append(str(s.text)),
        )
    except RunRefusal as r:
        return [line.text for line in r.lines]
    return []


def _flat(lines: list[str]) -> str:
    return " ".join(" ".join(lines).split())


def _target(scope: str, phase: int | None, feature: bool = False) -> object:
    from fr.run.evidence.target import EvidenceTarget

    return EvidenceTarget(scope=scope, phase=phase, feature=feature)  # type: ignore[arg-type]


class TestReverseReviewerReturn:
    def test_a_phase_id_no_block_named_journaled_since_open_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _observe(monkeypatch, _View([_child("rev-1", _block("p2-r1 | out | real"))]))
        entries = [_f("p2-r1", _SINCE, phase=2), _f("p2-r2", _SINCE, phase=2)]
        flat = _flat(_check(entries, _target("plan", 2)))
        assert "p2-r2" in flat
        assert "outside the reviewer grammars" in flat

    def test_a_phase_id_from_before_the_unit_opened_is_not_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _observe(monkeypatch, _View([_child("rev-1", _block("p2-r1 | out | real"))]))
        entries = [_f("p2-r2", _BEFORE, phase=2), _f("p2-r1", _SINCE, phase=2)]
        assert _check(entries, _target("plan", 2)) == []

    def test_a_run_authored_id_is_not_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _observe(monkeypatch, _View([_child("rev-1", _block("p2-r1 | out | real"))]))
        entries = [_f("p2-r1", _SINCE, phase=2), _f("note-cache", _SINCE, phase=2)]
        assert _check(entries, _target("plan", 2)) == []

    def test_a_debug_id_no_block_named_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _observe(monkeypatch, _View([_child("rev-1", _block("d-r1 | out | real"))]))
        entries = [_f("d-r1", _SINCE, scope="debug"), _f("d-r2", _SINCE, scope="debug")]
        flat = _flat(_check(entries, _target("debug", None)))
        assert "d-r2" in flat and "outside the reviewer grammars" in flat
        before = [_f("d-r1", _SINCE, scope="debug"), _f("d-r2", _BEFORE, scope="debug")]
        assert _check(before, _target("debug", None)) == []

    def test_a_spec_id_no_block_named_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _observe(monkeypatch, _View([_child("rev-1", _block("s1 | out | real"))]))
        entries = [_f("s1", _SINCE, scope="spec"), _f("s2", _SINCE, scope="spec")]
        flat = _flat(_check(entries, _target("spec", None)))
        assert "s2" in flat and "outside the reviewer grammars" in flat
        before = [_f("s1", _SINCE, scope="spec"), _f("s2", _BEFORE, scope="spec")]
        assert _check(before, _target("spec", None)) == []

    def test_an_unreadable_return_is_noted_and_passes(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from fr.run import unobserved

        noted: list[str] = []
        monkeypatch.setattr(unobserved, "note_unobserved", noted.append)
        import fr.run.evidence.review as review

        monkeypatch.setattr(review, "note_unobserved", noted.append)
        _observe(monkeypatch, _View([_child("rev-1", None)]))
        entries = [_f("p2-r2", _SINCE, phase=2)]
        assert _check(entries, _target("plan", 2)) == []
        assert "reviewer-return" in noted

    def test_a_refuted_minted_id_no_longer_refuses(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _observe(monkeypatch, _View([_child("rev-1", _block("p2-r1 | out | real"))]))
        minted = _f("p2-r2", _SINCE, phase=2)
        entries = [_f("p2-r1", _SINCE, phase=2), minted]
        entries.append(
            resolution_entry(
                target=minted,
                scope="plan",
                taken={e.id for e in entries},
                created=_SINCE,
                state="refuted",
                body="no reviewer returned it; journaled again as note-x",
            )
        )
        assert _check(entries, _target("plan", 2)) == []


class TestReverseLensReturn:
    def _check(self, monkeypatch: pytest.MonkeyPatch, entries: list[JournalEntry]) -> list[str]:
        from fr.lenses.accumulate import LensEntry, LensSet
        from fr.lenses.model import Lens
        from fr.run.evidence.lenses import check_lens_returns
        from fr.run.verdict import RunRefusal

        lenses = LensSet(
            lenses=tuple(
                LensEntry(i, rule=("src/**",), file="src/a.py") for i in ("tests", "security")
            ),
            changed=("src/a.py",),
            definitions={
                i: Lens(id=i, title=f"{i} title", brief=f"look at {i}")
                for i in ("tests", "security")
            },
        )
        lens_block = "```review-lens\nlens: {lens}\nexamined: src/a.py\n```\n"
        _observe(
            monkeypatch,
            _View(
                [
                    _child(
                        "a1", lens_block.format(lens="tests") + _block("l-tests-r1 | out | real")
                    ),
                    _child("a2", lens_block.format(lens="security") + _block("none")),
                ]
            ),
        )
        try:
            check_lens_returns(
                "k",
                Path("."),
                lenses,
                entries,
                {"tests": "a1", "security": "a2"},
                _OPENED,
                warn=lambda _s: None,
            )
        except RunRefusal as r:
            return [line.text for line in r.lines]
        return []

    def test_a_lens_id_its_reviewer_did_not_return_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        entries = [_f("l-tests-r1", _SINCE), _f("l-tests-r2", _SINCE)]
        flat = _flat(self._check(monkeypatch, entries))
        assert "l-tests-r2" in flat and "outside the reviewer grammars" in flat

    def test_another_lens_grammar_is_judged_by_its_own_lens(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        entries = [_f("l-tests-r1", _SINCE), _f("l-security-r1", _SINCE)]
        flat = _flat(self._check(monkeypatch, entries))
        assert "l-security-r1" in flat
        assert "l-tests-r1" not in flat

    def test_a_lens_id_from_before_the_step_opened_is_not_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        entries = [_f("l-tests-r1", _SINCE), _f("l-tests-r2", _BEFORE)]
        assert self._check(monkeypatch, entries) == []
