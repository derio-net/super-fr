"""What an agent answered, and when it was first dispatched (spec
2026-12-batch-review-convergence R11, R12), over captured resumes: omp 19.8.14's
`tests/fixtures/omp/resume/` and Claude Code 2.1.336's
`tests/fixtures/transcripts/claude-code-resume/` (each note says where they came from),
and the OpenCode run-tree fixture with a second dispatch of one child, as OpenCode records
a resume."""

from __future__ import annotations

import datetime as _dt
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fr.run import observed

from tests.unit.opencode_fixture import DB
from tests.unit.opencode_v2 import to_v2

pytestmark = pytest.mark.own_artifacts

ROOT = Path(__file__).resolve().parents[2]
OMP = ROOT / "tests" / "fixtures" / "omp" / "resume"
CLAUDE = ROOT / "tests" / "fixtures" / "transcripts" / "claude-code-resume"
CLAUDE_SESSION = "77261dce-ad64-43c5-9e1c-4a7a286f3342"
CLAUDE_AGENT = "a466e2c9a48423537"
OMP_STEM = "2026-12-26T16-29-56-668Z_862cf75c-824b-47da-b547-90cc9c9e469e"
EPOCH = _dt.datetime(2026, 1, 1, tzinfo=_dt.UTC)


def _at(text: str) -> _dt.datetime:
    return _dt.datetime.fromisoformat(text.replace("Z", "+00:00"))


def lay_out_omp(home: Path, *, drop_last_answer: bool = False) -> observed.OmpSession:
    """The captured pair under *home*, the child's header pointed at the laid-out parent."""
    main = home / f"{OMP_STEM}.jsonl"
    child = home / OMP_STEM / "SpecReview1.jsonl"
    child.parent.mkdir(parents=True)
    shutil.copy(OMP / "main.jsonl", main)
    rows = [json.loads(line) for line in (OMP / "SpecReview1.jsonl").read_text().splitlines()]
    for row in rows:
        if row.get("type") == "session":
            row["parentSession"] = str(main)
    if drop_last_answer:
        rows = rows[:-1]
    child.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return observed.OmpSession(main, "862cf75c-824b-47da-b547-90cc9c9e469e")


def lay_out_claude(home: Path, *, drop_last_answer: bool = False) -> observed.ClaudeCodeSession:
    target = home / "claude-code-resume"
    shutil.copytree(CLAUDE, target)
    if drop_last_answer:
        sub = target / CLAUDE_SESSION / "subagents" / f"agent-{CLAUDE_AGENT}.jsonl"
        sub.write_text("".join(sub.read_text().splitlines(keepends=True)[:-2]))
    return observed.ClaudeCodeSession(target / f"{CLAUDE_SESSION}.jsonl", CLAUDE_SESSION)


# --- omp -------------------------------------------------------------------------


def test_omp_gives_each_answer_with_its_time_and_the_message_that_woke_it(
    tmp_path: Path,
) -> None:
    view = lay_out_omp(tmp_path)
    found = view.answers("SpecReview1", EPOCH)
    assert found is not None
    assert [(a.began, a.at) for a in found] == [
        (_at("2026-12-26T17:58:37.997Z"), _at("2026-12-26T18:06:31.967Z")),
        (_at("2026-12-26T18:12:39.992Z"), _at("2026-12-26T18:14:07.284Z")),
    ]
    assert found[0].text.startswith("```yaml")
    assert found[1].text.startswith("Of the 18 findings")


def test_omp_answers_since_a_moment_leave_the_earlier_one_out(tmp_path: Path) -> None:
    found = lay_out_omp(tmp_path).answers("SpecReview1", _at("2026-12-26T18:10:00Z"))
    assert found is not None
    assert [a.text[:10] for a in found] == ["Of the 18 "]


def test_omp_an_agent_still_at_work_gives_no_answer(tmp_path: Path) -> None:
    view = lay_out_omp(tmp_path, drop_last_answer=True)
    assert view.answers("SpecReview1", _at("2026-12-26T18:10:00Z")) == []
    assert len(view.answers("SpecReview1", EPOCH) or []) == 1


def test_omp_an_unreadable_session_gives_none(tmp_path: Path) -> None:
    view = observed.OmpSession(tmp_path / "gone.jsonl", "x")
    assert view.answers("SpecReview1", EPOCH) is None


def test_omp_a_child_whose_file_is_gone_gives_none(tmp_path: Path) -> None:
    view = lay_out_omp(tmp_path)
    (tmp_path / OMP_STEM / "SpecReview1.jsonl").unlink()
    assert view.answers("SpecReview1", EPOCH) is None


def test_omp_an_agent_this_session_never_dispatched_has_no_answer(tmp_path: Path) -> None:
    assert lay_out_omp(tmp_path).answers("Nobody", EPOCH) == []


def test_omp_first_started_is_the_spawn(tmp_path: Path) -> None:
    (found,) = lay_out_omp(tmp_path).dispatches(EPOCH) or []
    assert found.agent_id == "SpecReview1"
    assert found.first_started == found.started == _at("2026-12-26T17:58:32.395Z")


# --- Claude Code -----------------------------------------------------------------


def test_claude_code_gives_each_handback_with_its_time_and_the_message_that_woke_it(
    tmp_path: Path,
) -> None:
    found = lay_out_claude(tmp_path).answers(CLAUDE_AGENT, EPOCH)
    assert found is not None
    assert [(a.began, a.at) for a in found] == [
        (_at("2026-12-07T21:43:29.054Z"), _at("2026-12-07T23:09:31.075Z")),
        (_at("2026-12-07T23:14:49.980Z"), _at("2026-12-07T23:57:56.735Z")),
    ]
    assert found[0].text.startswith("record:")
    assert found[1].text.startswith("All nine in-scope findings")


def test_claude_code_an_agent_still_at_work_gives_no_answer(tmp_path: Path) -> None:
    view = lay_out_claude(tmp_path, drop_last_answer=True)
    assert view.answers(CLAUDE_AGENT, _at("2026-12-07T23:10:00Z")) == []


def test_claude_code_an_unreadable_session_gives_none(tmp_path: Path) -> None:
    view = observed.ClaudeCodeSession(tmp_path / "gone.jsonl", "gone")
    assert view.answers(CLAUDE_AGENT, EPOCH) is None


def test_claude_code_first_started_is_the_agent_call(tmp_path: Path) -> None:
    (found,) = lay_out_claude(tmp_path).dispatches(EPOCH) or []
    assert found.agent_id == CLAUDE_AGENT
    assert found.first_started == found.started == _at("2026-12-07T21:43:28.514Z")


def test_a_tool_call_after_an_answer_begins_the_next_turn(tmp_path: Path) -> None:
    """An agent that answered and went on working was not idle until it was resumed (R12)."""
    from fr.run.telemetry import _read_records, answer_events

    path = lay_out_claude(tmp_path).transcript
    records = _read_records(observed_child(path)) or []
    handback = next(
        i for i, r in enumerate(records) if '"name": "SubagentHandback"' in json.dumps(r)
    )
    edit = json.loads(json.dumps(records[handback]).replace("SubagentHandback", "Edit"))
    edit["timestamp"] = "2026-12-07T23:10:00.000Z"
    events = answer_events([*records[: handback + 1], edit, *records[handback + 1 :]])
    _first, second = observed.answers_after(events, EPOCH)
    assert second.began == _at("2026-12-07T23:10:00Z")


def observed_child(transcript: Path) -> Path:
    from fr.run.telemetry import witness_transcript

    found = witness_transcript(transcript, CLAUDE_AGENT)
    assert isinstance(found, Path)
    return found


# --- OpenCode --------------------------------------------------------------------

TR = 1790332111802


def _oc(offset_ms: int) -> _dt.datetime:
    return _dt.datetime.fromtimestamp((TR + offset_ms) / 1000, tz=_dt.UTC)


def _resumed_db(tmp_path: Path) -> Path:
    """The run tree with `ses_gen1` dispatched a second time at +200 s: how OpenCode
    records a subagent sent back to work (it reuses the child session)."""
    db = tmp_path / "opencode.db"
    shutil.copy(DB, db)
    with closing(sqlite3.connect(db)) as con:
        (data,) = con.execute("SELECT data FROM part WHERE id = 'prt_run_11'").fetchone()
        part = json.loads(data)
        part["callID"] = "call_task_gen1_again"
        part["state"]["time"] = {"start": TR + 200_000, "end": TR + 210_000}
        con.execute(
            "INSERT INTO part VALUES (?, ?, ?, ?, ?, ?)",
            (
                "prt_run_11b",
                "msg_run",
                "ses_run",
                TR + 200_000,
                TR + 210_000,
                json.dumps(part),
            ),
        )
        con.commit()
    to_v2(db)
    return db


def _opencode(db: Path) -> observed.ObservedSession:
    env = {"FR_HARNESS": "opencode", "FR_OPENCODE_DB": str(db), "FR_OPENCODE_SESSION_ID": "ses_run"}
    view = observed.observed_session(env)
    assert view is not None
    return view


def test_opencode_first_started_is_the_first_dispatch_of_a_resumed_child(tmp_path: Path) -> None:
    view = _opencode(_resumed_db(tmp_path))
    by_id = {d.agent_id: d for d in view.dispatches(_oc(-1)) or []}
    assert by_id["ses_gen1"].started == _oc(200_000)
    assert by_id["ses_gen1"].first_started == _oc(130_000)


def test_opencode_first_started_holds_when_the_first_dispatch_is_before_since(
    tmp_path: Path,
) -> None:
    view = _opencode(_resumed_db(tmp_path))
    by_id = {d.agent_id: d for d in view.dispatches(_oc(140_000)) or []}
    assert by_id["ses_gen1"].first_started == _oc(130_000)


def test_opencode_answers_are_the_childs_final_texts(tmp_path: Path) -> None:
    found = _opencode(_resumed_db(tmp_path)).answers("ses_gen1", _oc(-1))
    assert found is not None
    assert [a.text.splitlines()[0] for a in found] == ["Reviewed phase 2."]


def test_opencode_an_unreadable_store_gives_none(tmp_path: Path) -> None:
    view = observed.OpenCodeSession(tmp_path / "nothing.db", "ses_run")
    assert view.answers("ses_gen1", _oc(-1)) is None


def test_opencode_children_carry_their_answers_and_calls(tmp_path: Path) -> None:
    by_id = {c.agent_id: c for c in _opencode(_resumed_db(tmp_path)).children() or []}
    child = by_id["ses_gen1"]
    assert child.first_started == _oc(130_000)
    assert [a.text.splitlines()[0] for a in child.answers or []] == ["Reviewed phase 2."]
    assert child.calls is not None


# --- every child, read once ----------------------------------------------------------


def test_a_view_reads_the_session_and_each_child_once(tmp_path: Path, monkeypatch) -> None:
    from fr.run import telemetry

    read: list[str] = []
    real = telemetry._read_records
    monkeypatch.setattr(telemetry, "_read_records", lambda p: (read.append(p.name), real(p))[1])
    for home, lay_out, agent in (
        (tmp_path / "omp", lay_out_omp, "SpecReview1"),
        (tmp_path / "claude", lay_out_claude, CLAUDE_AGENT),
    ):
        read.clear()
        view = lay_out(home)
        for _ in range(3):
            (child,) = view.children() or []
            assert child.answers == view.answers(agent, EPOCH) and len(child.answers or []) == 2
            assert [child.dispatch] == view.dispatches(EPOCH)
        assert len(read) == 2, read


def test_the_calls_of_a_child_are_its_own_tool_calls(tmp_path: Path) -> None:
    (omp,) = lay_out_omp(tmp_path / "omp").children() or []
    assert {c.tool for c in omp.calls or []} == {"read"}
    (claude,) = lay_out_claude(tmp_path / "claude").children() or []
    calls = [c for c in claude.calls or [] if c.tool == "Bash"]
    assert len(calls) == 2 and "command" in calls[0].input and calls[0].at is not None


def test_a_child_whose_transcript_is_gone_is_listed_unreadable(tmp_path: Path) -> None:
    omp = lay_out_omp(tmp_path / "omp")
    (tmp_path / "omp" / OMP_STEM / "SpecReview1.jsonl").unlink()
    claude = lay_out_claude(tmp_path / "claude")
    observed_child(claude.transcript).unlink()
    for view, agent in ((omp, "SpecReview1"), (claude, CLAUDE_AGENT)):
        (child,) = view.children() or []
        assert (child.agent_id, child.answers, child.calls) == (agent, None, None)
        assert child.first_started is not None


# --- the table of harnesses whose resume fr reads ----------------------------------

LAID_OUT = {
    "omp": lambda home: (lay_out_omp(home), "SpecReview1"),
    "claude-code": lambda home: (lay_out_claude(home), CLAUDE_AGENT),
}


@pytest.mark.parametrize("harness", sorted(observed.RESUME_READABLE))
def test_each_harness_that_reads_a_resume_has_a_captured_one(harness: str, tmp_path: Path) -> None:
    """Support is never claimed without a capture: the table names its fixture, the
    fixture is there, and reading it gives two answers, the second begun after the first."""
    fixture = ROOT / observed.RESUME_READABLE[harness]
    assert fixture.exists(), fixture
    view, agent = LAID_OUT[harness](tmp_path)
    first, second = view.answers(agent, EPOCH) or []
    assert second.began is not None and second.began > first.at


def test_opencode_and_hermes_offer_fresh_agents_only() -> None:
    assert "opencode" not in observed.RESUME_READABLE
    assert "hermes" not in observed.RESUME_READABLE
