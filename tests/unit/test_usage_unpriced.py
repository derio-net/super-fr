"""`fr.usage.unpriced` — the one place that says why a session has no price
(super-fr#2288, R4 to R7, R9)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fr.usage import unpriced
from fr.usage.file import Figure, ModelFigures, SessionEntry

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "usage"
CC_SESSION = "145101c9-bdfc-4f5d-a8be-617eeced7485"
REASONS = ("no-price-record", "price-unusable", "price-incomplete", "model-unpriced")


def _entry(session: str, usd: float | None, reason: str | None = None) -> SessionEntry:
    return SessionEntry(
        session=session,
        models={
            "m": ModelFigures(
                input=1, output=2, usd=usd, usd_source="exact" if usd is not None else "none"
            )
        },
        activity={"other": Figure(usd=usd, turns=1)},
        unpriced=reason,
    )


def test_each_reason_and_no_reason_have_their_own_words() -> None:
    texts = [unpriced.reason_text(r) for r in (*REASONS, None)]
    labels = [unpriced.reason_label(r) for r in (*REASONS, None)]
    assert len(set(texts)) == len(texts)
    assert len(set(labels)) == len(labels)
    assert unpriced.reason_label(None) == "no reason recorded"


def test_no_price_record_says_an_open_session_and_an_unpriced_one_look_alike() -> None:
    text = unpriced.reason_text("no-price-record")
    assert "cannot tell" in text and "still open" in text and "never priced" in text


@pytest.mark.parametrize(
    ("same_host", "here", "named", "answer"),
    [
        (True, True, True, "later-capture"),
        (True, True, False, "later-capture"),
        (False, True, True, "recompute-here"),
        (False, True, False, "report-here"),
        (True, False, True, "original-host"),
        (False, False, True, "original-host"),
    ],
)
def test_the_recovery_answers(same_host: bool, here: bool, named: bool, answer: str) -> None:
    got = unpriced.recovery(same_host=same_host, transcript_here=here, run_names_it=named)
    assert got == answer


def test_each_recovery_answer_reads_differently_and_promises_no_stored_price() -> None:
    texts = {
        a: unpriced.recovery_text(unpriced.Gap("s1", None, a, "omp"), "r1")
        for a in unpriced.Recovery.__args__
    }
    assert len(set(texts.values())) == 4
    assert "fr usage report --session s1 --harness omp" in texts["report-here"]
    assert "fr run cost r1 --recompute" in texts["recompute-here"]
    assert "not on this host" in texts["original-host"]
    assert "only while it keeps the transcript" in texts["original-host"]
    assert "stor" not in texts["recompute-here"]


def test_coverage_counts_priced_unpriced_and_unread() -> None:
    entries = [
        _entry("a", 1.0),
        _entry("b", None, "no-price-record"),
        SessionEntry(session="c", unavailable="no transcript found"),
    ]
    cov = unpriced.coverage(entries)
    assert (cov.priced, cov.unpriced, cov.unread) == (1, 1, 1)
    assert not cov.complete
    assert unpriced.total_text("$1.00", cov) == "$1.00 (partial)"
    assert unpriced.total_text("$1.00", unpriced.coverage([_entry("a", 1.0)])) == "$1.00"
    text = unpriced.coverage_text(cov)
    assert text.startswith("No price for 2 of 3 sessions:")
    assert "1 read with tokens but no dollars" in text and "1 could not be read" in text
    assert "The total covers only the priced 1 session." in text


def test_a_fully_priced_run_has_no_notice() -> None:
    entries = [_entry("a", 1.0)]
    cov = unpriced.coverage(entries)
    assert cov.complete
    assert unpriced.report_lines([], cov, "r1") == []
    assert unpriced.pr_note(entries) == ""


def test_the_pr_note_counts_per_reason_and_names_no_session() -> None:
    entries = [
        _entry("sess-priced", 1.0),
        _entry("sess-one", None, "no-price-record"),
        _entry("sess-two", None, "no-price-record"),
        _entry("sess-three", None, "price-incomplete"),
        _entry("sess-four", None),
    ]
    note = unpriced.pr_note(entries)
    assert "- no price record: 2" in note
    assert "- work after last price: 1" in note
    assert "- no reason recorded: 1" in note
    assert "sess-" not in note
    assert unpriced.BUDGET in note
    assert "Only the host that ran a session can add its price later" in note
    assert "fr run cost" not in note
    assert "$0" not in note


def test_an_unpriced_run_never_reads_zero() -> None:
    entries = [_entry("a", None, "model-unpriced")]
    cov = unpriced.coverage(entries)
    gaps = [unpriced.Gap("a", "model-unpriced", "original-host")]
    out = "\n".join(unpriced.report_lines(gaps, cov, "r1")) + unpriced.pr_note(entries)
    assert "$0" not in out and " 0 " not in out
    assert unpriced.total_text("—", cov) == "—"


def test_figures_carried_over_from_a_cursor_are_not_unpriced_sessions() -> None:
    """R10, whichever capture holds them: `fr usage backfill` stores an old
    cursor's attempt figures too, under an agent id."""
    carried = _entry("a-gone", None).model_copy(update={"activity": {}})
    assert not unpriced.is_unpriced(carried)
    assert unpriced.coverage([carried]).complete
    assert unpriced.pr_note([carried]) == ""


@pytest.fixture
def transcript(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    project = tmp_path / "projects" / "-work-example"
    project.mkdir(parents=True)
    shutil.copy(FIXTURES / "claude-code" / f"{CC_SESSION}.jsonl", project)
    monkeypatch.setenv("FR_TRANSCRIPT_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("FR_HERMES_DB", str(tmp_path / "no-hermes.db"))
    monkeypatch.setenv("FR_OPENCODE_DB", str(tmp_path / "no-opencode.db"))
    return project / f"{CC_SESSION}.jsonl"


def test_a_transcript_is_found_by_its_exact_id_only(
    transcript: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    env = dict(os.environ)
    assert unpriced.transcript_here(CC_SESSION, env) == "claude-code"
    assert not unpriced.transcript_here("some-other-session", env)
    # the no-session placeholder never stands for the calling session
    env["CLAUDE_CODE_SESSION_ID"] = CC_SESSION
    assert not unpriced.transcript_here("", env)


def test_a_database_harness_counts_only_when_its_reader_finds_the_session(
    transcript: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    from tests.unit.opencode_fixture import DB

    monkeypatch.setenv("FR_OPENCODE_DB", str(DB))
    env = dict(os.environ)
    assert unpriced.transcript_here("ses_paid", env) == "opencode"
    assert not unpriced.transcript_here("ses_absent", env)
