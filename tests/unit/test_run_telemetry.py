"""`fr.run.telemetry` — reading a Claude Code transcript (spec §5.C). Per-attempt
token measurement was removed after run v7 (p2-r27); these tests keep the
reading and attribution primitives the usage readers and transcript gates use.

Written against the **captured** transcript shape, not the spec's original
assumption about it: `tests/fixtures/transcripts/claude-code-session.NOTE.md`
records what a real pair of files looks like, and phase 1's finding
`f-p1-sidechain-file-split` records that §5.C's first draft was wrong about it.

The defect this file exists to make impossible: a parser that filters ONE
stream on `isSidechain` passes a naive test and reads **zero** subagent tokens
from every real transcript on disk, because the orchestrator's own file is
`isSidechain: false` throughout and subagent turns live in a separate
`subagents/agent-<agentId>.jsonl`. Attribution is file-to-file, keyed on the
subagent metadata's `toolUseId`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from fr.run.telemetry import (
    attribute_dispatches,
    claude_code_session,
)

from tests.unit.transcript_sessions import (
    AGENT_ID,
    ORCHESTRATOR,
    TOOL_USE_ID,
    copy_of,
    records,
    write_agent,
    write_session,
)

pytestmark = pytest.mark.own_artifacts


def _session(tmp_path: Path, session_id: str = "sess-1") -> Path:
    return write_session(tmp_path / "projects", session_id=session_id)


# --- (b) attribution: file-to-file, keyed on toolUseId --------------------


def test_the_module_never_reads_sessionid_or_cwd() -> None:
    """Attribution keys on `toolUseId` alone; this is the tripwire that makes a
    shortcut through `sessionId` or `cwd` fail HERE, at the line someone would
    add it."""
    import fr.run.telemetry as telemetry

    source = Path(telemetry.__file__).read_text()
    code = "\n".join(line for line in source.splitlines() if not line.lstrip().startswith("#"))
    body = code.split('"""', 2)[-1]
    # Non-vacuity: the module docstring is excluded (it EXPLAINS those fields),
    # so a restructure that swallowed the whole module would make this pass
    # while checking nothing.
    assert len(body.splitlines()) > len(source.splitlines()) // 2
    assert "sessionId" not in body, "cwd/sessionId identify no unit — see the capture note"
    assert '"cwd"' not in body


# --- harness scoping and session location --------------------------------


def test_a_dispatch_is_attributed_by_tool_use_id(tmp_path: Path) -> None:
    session = _session(tmp_path)
    write_agent(session, AGENT_ID, tool_use_id=TOOL_USE_ID)

    dispatches = attribute_dispatches(session)

    assert [d.tool_use_id for d in dispatches] == [TOOL_USE_ID]
    assert dispatches[0].agent_id == AGENT_ID
    assert dispatches[0].agent_type == "super-fr:fr-phase-executor"
    assert dispatches[0].model == "sonnet"


def test_a_subagent_file_the_orchestrator_never_dispatched_is_not_attributed(
    tmp_path: Path,
) -> None:
    """The check that a glob over `subagents/*.jsonl` cannot pass: a file whose
    `toolUseId` matches no `Agent` tool_use in THIS orchestrator stream belongs
    to some other dispatch and is not attributed."""
    session = _session(tmp_path)
    write_agent(session, "stranger", tool_use_id="toolu_not_in_this_stream")

    assert attribute_dispatches(session) == []


def test_the_session_is_located_from_the_harness_env(tmp_path: Path) -> None:
    """`CLAUDE_CODE_SESSION_ID` is set in every Claude Code tool call, and is
    the ORCHESTRATOR's id even inside a subagent (verified live 2026-09-20).
    No harness API is called — this reads a file the harness already wrote."""
    session = _session(tmp_path, session_id="abc-123")
    env = {
        "CLAUDECODE": "1",
        "CLAUDE_CODE_SESSION_ID": "abc-123",
        "FR_TRANSCRIPT_ROOT": str(tmp_path / "projects"),
    }

    assert claude_code_session(env) == session


def test_a_transcript_with_non_ascii_bytes_is_read_under_a_non_utf8_locale(
    tmp_path: Path,
) -> None:
    """Transcripts are JSON — UTF-8 by specification — so the reader must not
    consult the process locale.

    `Path.read_text()` with no `encoding=` uses the preferred encoding. In a
    container or CI image with no `C.UTF-8` (PEP 538 coercion has nothing to
    coerce to) that is US-ASCII, and every transcript carrying one non-ASCII
    byte raises `UnicodeDecodeError` — which this module turns into `None`,
    i.e. "no measurement", indistinguishable from "no transcript exists". The
    whole feature would be dead and say nothing. Reproduced against a real
    transcript under `LC_ALL=C` before the fix.

    This runs OUT OF PROCESS on purpose. The first version of this test
    monkeypatched `locale.getpreferredencoding` and passed with the bug still
    in place: `Path.read_text()` resolves its encoding below the Python name
    that was patched, so the test proved nothing. A process cannot change its
    own locale after start, so the only honest way to assert this is to start
    one that has the hostile locale — the same reason
    `test_registration_rides_the_package_import_not_the_callers_memory` is a
    subprocess test.
    """
    transcript = tmp_path / "agent-x.jsonl"
    transcript.write_text(
        json.dumps(
            {
                "type": "assistant",
                "isSidechain": True,
                "message": {
                    "usage": {
                        "input_tokens": 1,
                        "cache_creation_input_tokens": 2,
                        "cache_read_input_tokens": 3,
                        "output_tokens": 4,
                    },
                    # A real dispatch brief routinely carries an em dash, a
                    # curly quote or a section sign.
                    "content": "phase 4 — the executor's brief §5.C",
                },
            },
            # ensure_ascii=False, or json escapes the em dash to \\u2014 and the
            # fixture is pure ASCII — which is how the first version of this
            # test passed with the bug still in place. Real transcripts are not
            # escaped: one sampled on this machine carries 9,189 non-ASCII
            # bytes.
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    probe = (
        "import sys, json\n"
        "from pathlib import Path\n"
        "from fr.run.telemetry import _read_records\n"
        f"t = _read_records(Path({str(transcript)!r}))\n"
        "print(json.dumps(None if t is None else len(t)))\n"
    )
    env = {
        **os.environ,
        "LC_ALL": "C",
        "LANG": "C",
        "PYTHONUTF8": "0",
        "PYTHONCOERCECLOCALE": "0",
    }
    done = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        env=env,
        cwd=Path(__file__).resolve().parents[2],
    )

    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout.strip()) == 1, (
        "a non-ASCII transcript must still be readable under a non-UTF-8 "
        f"locale; got {done.stdout!r}"
    )


def test_no_hostname_is_recorded_or_read_anywhere_in_telemetry() -> None:
    """§4.D.1: a missing session directory already says "elsewhere", and a
    hostname in a public repo's committed cursor is identity nobody needs."""
    import fr.run.telemetry as telemetry

    source = Path(telemetry.__file__).read_text()
    assert "gethostname" not in source
    assert "socket" not in source
    assert "platform.node" not in source


# --- the orchestrator's own model (2026-09-21 debug journal C3) ----------


def test_orchestrator_model_is_the_last_main_thread_assistant_model(tmp_path: Path) -> None:
    """The orchestrator runs every non-dispatched unit in its own session, and
    until now fr recorded no model for that work because it "could not see"
    one. The session transcript names it on every assistant record. The LAST
    one is the model running now — a `/model` switch mid-session moves it."""
    from fr.run.telemetry import orchestrator_model

    root = tmp_path / "projects"
    rows = records(ORCHESTRATOR)
    later = copy_of(next(r for r in rows if r.get("type") == "assistant"))
    later["message"]["model"] = "claude-sonnet-5"
    write_session(root, session_id="sess-o", rows=[*rows, later])
    env = {
        "FR_TRANSCRIPT_ROOT": str(root),
        "CLAUDE_CODE_SESSION_ID": "sess-o",
        "CLAUDECODE": "1",
    }
    assert orchestrator_model(env) == "claude-sonnet-5"


def test_orchestrator_model_is_none_when_no_transcript_is_readable(tmp_path: Path) -> None:
    """Not observable is `None`, never a guess — and never the binding."""
    from fr.run.telemetry import orchestrator_model

    env = {"FR_TRANSCRIPT_ROOT": str(tmp_path), "CLAUDE_CODE_SESSION_ID": "nope", "CLAUDECODE": "1"}
    assert orchestrator_model(env) is None
    assert orchestrator_model({"FR_TRANSCRIPT_ROOT": str(tmp_path)}) is None


def test_orchestrator_model_ignores_sidechain_records(tmp_path: Path) -> None:
    """A subagent's records can be interleaved in some harness builds; they are
    the SUBAGENT's model, not the orchestrator's."""
    from fr.run.telemetry import orchestrator_model

    root = tmp_path / "projects"
    rows = records(ORCHESTRATOR)
    side = copy_of(next(r for r in rows if r.get("type") == "assistant"))
    side["isSidechain"] = True
    side["message"]["model"] = "claude-haiku-4-5"
    write_session(root, session_id="sess-s", rows=[*rows, side])
    env = {"FR_TRANSCRIPT_ROOT": str(root), "CLAUDE_CODE_SESSION_ID": "sess-s", "CLAUDECODE": "1"}
    assert orchestrator_model(env) == "claude-opus-5"


# --- was the operator actually asked? (2026-09-21 debug journal C1) ------


def _question_env(root: Path, session_id: str) -> dict[str, str]:
    """A Claude Code session whose transcripts lie under `root`, named by
    `FR_TRANSCRIPT_ROOT`: enough for dispatches, commands and the model."""
    return {
        "FR_TRANSCRIPT_ROOT": str(root),
        "CLAUDE_CODE_SESSION_ID": session_id,
        "CLAUDECODE": "1",
    }


def _session_env(session_id: str) -> dict[str, str]:
    """A Claude Code session with no store variable: an operator's answer is read
    only from a store the caller passes (`store=`) or the harness's own (R2)."""
    return {"CLAUDE_CODE_SESSION_ID": session_id, "CLAUDECODE": "1"}


def test_an_answered_question_after_the_gate_blocked_counts(tmp_path: Path) -> None:
    """The captured exchange: an AskUserQuestion tool_use and a tool_result whose
    `toolUseResult.answers` is non-empty — asked after the gate blocked."""
    from fr.run.telemetry import operator_answered_since

    from tests.unit.transcript_sessions import asked_at

    root = tmp_path / "projects"
    asked_at(root, "2026-09-21T16:05:00.000Z", session_id="s-q")
    assert (
        operator_answered_since(_session_env("s-q"), "2026-09-21T16:00:00+00:00", store=root)
        is True
    )


def test_a_question_asked_before_the_gate_blocked_does_not_count(tmp_path: Path) -> None:
    """An earlier session question answers an earlier gate, not this one."""
    from fr.run.telemetry import operator_answered_since

    from tests.unit.transcript_sessions import asked_at

    root = tmp_path / "projects"
    asked_at(root, "2026-09-21T15:00:00.000Z", session_id="s-q")
    assert (
        operator_answered_since(_session_env("s-q"), "2026-09-21T16:00:00+00:00", store=root)
        is False
    )


def test_a_declined_question_does_not_count(tmp_path: Path) -> None:
    from fr.run.telemetry import operator_answered_since

    from tests.unit.transcript_sessions import asked_at

    root = tmp_path / "projects"
    asked_at(root, "2026-09-21T16:05:00.000Z", session_id="s-q", answered=False)
    assert (
        operator_answered_since(_session_env("s-q"), "2026-09-21T16:00:00+00:00", store=root)
        is False
    )


def test_a_session_with_no_question_is_observed_false(tmp_path: Path) -> None:
    """The #497 run exactly: a readable transcript, no question in it."""
    from fr.run.telemetry import operator_answered_since

    root = tmp_path / "projects"
    write_session(root, session_id="s-none")
    assert (
        operator_answered_since(_session_env("s-none"), "2020-01-01T00:00:00+00:00", store=root)
        is False
    )


def test_unobservable_is_none_never_false(tmp_path: Path) -> None:
    """No transcript, or a harness with no reader: fr cannot say, so it says
    nothing — `None` is what lets the caller degrade loudly instead of refusing."""
    from fr.run.telemetry import operator_answered_since

    assert (
        operator_answered_since(
            _session_env("missing"), "2026-09-21T16:00:00+00:00", store=tmp_path
        )
        is None
    )
    assert operator_answered_since({"FR_HARNESS": "opencode"}, "2026-09-21T16:00:00+00:00") is None


# --- how many question ROUNDS were answered? (2026-09-26 spec §3.C) -------

_SINCE = "2026-09-21T16:00:00+00:00"


def _rounds(tmp_path: Path, rows: list[dict]) -> list | None:
    from fr.run.telemetry import answered_rounds_since

    from tests.unit.transcript_sessions import conversation_at

    root = tmp_path / "projects"
    conversation_at(root, rows, session_id="s-r")
    return answered_rounds_since(_session_env("s-r"), _SINCE, store=root)


def test_one_answered_call_is_one_round(tmp_path: Path) -> None:
    from tests.unit.transcript_sessions import question_rows

    rounds = _rounds(tmp_path, question_rows("2026-09-21T16:05:00.000Z", tool_use_id="toolu_q1"))
    assert rounds is not None and len(rounds) == 1


def test_a_round_carries_no_answered_flag() -> None:
    """Only answered rounds are returned, so a per-round `answered` field could
    only ever be True — review p2-r3 removed it."""
    from fr.run.telemetry import Round

    assert "answered" not in Round.__dataclass_fields__


def test_a_progress_tracking_tool_between_calls_keeps_one_round(tmp_path: Path) -> None:
    """Review p2-r8: `TodoWrite` and friends touch no project state, so they are
    not the cross-examination that separates rounds."""
    from tests.unit.transcript_sessions import question_rows, tool_rows

    rows = [
        *question_rows("2026-09-21T16:05:00.000Z", tool_use_id="toolu_q1"),
        *tool_rows("2026-09-21T16:06:00.000Z", tool_use_id="toolu_t1", name="TodoWrite"),
        *question_rows("2026-09-21T16:07:00.000Z", tool_use_id="toolu_q2"),
    ]
    rounds = _rounds(tmp_path, rows)
    assert rounds is not None and len(rounds) == 1


def test_a_read_between_calls_makes_two_rounds(tmp_path: Path) -> None:
    from tests.unit.transcript_sessions import question_rows, tool_rows

    rows = [
        *question_rows("2026-09-21T16:05:00.000Z", tool_use_id="toolu_q1"),
        *tool_rows("2026-09-21T16:06:00.000Z", tool_use_id="toolu_r1", name="Read"),
        *question_rows("2026-09-21T16:07:00.000Z", tool_use_id="toolu_q2"),
    ]
    rounds = _rounds(tmp_path, rows)
    assert rounds is not None and len(rounds) == 2


def test_the_round_neutral_tools_are_exactly_the_progress_trackers() -> None:
    from fr.run.telemetry import ROUND_NEUTRAL_TOOLS

    expected = {"TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet"}
    assert frozenset(expected) == ROUND_NEUTRAL_TOOLS


def test_consecutive_question_calls_with_only_text_between_are_one_round(
    tmp_path: Path,
) -> None:
    """A batch of more than 4 questions spans several AskUserQuestion calls;
    the tool's own limit must not turn one round into two."""
    from tests.unit.transcript_sessions import question_rows, text_row

    rows = [
        *question_rows("2026-09-21T16:05:00.000Z", tool_use_id="toolu_q1"),
        text_row("2026-09-21T16:06:00.000Z"),
        *question_rows("2026-09-21T16:07:00.000Z", tool_use_id="toolu_q2"),
    ]
    rounds = _rounds(tmp_path, rows)
    assert rounds is not None and len(rounds) == 1


def test_sequential_question_calls_each_answered_before_the_next_are_one_round(
    tmp_path: Path,
) -> None:
    """gh#783: fr-goal asks a split round one call per message, each after the
    previous is answered, so the operator reads it in order. The answer between
    the calls is a tool_result, not a tool_use, and must not close the round."""
    from tests.unit.transcript_sessions import question_rows

    rows = [
        *question_rows(
            "2026-09-21T16:05:00.000Z",
            tool_use_id="toolu_q1",
            first_question="(Round 1 · question 1 of 5) A?",
        ),
        *question_rows(
            "2026-09-21T16:07:00.000Z",
            tool_use_id="toolu_q2",
            first_question="(Round 1 · question 4 of 5) D?",
        ),
    ]
    rounds = _rounds(tmp_path, rows)
    assert rounds is not None and len(rounds) == 1
    assert "(Round 1 · question 1 of 5) A?" in rounds[0].question_texts
    assert "(Round 1 · question 4 of 5) D?" in rounds[0].question_texts


def test_a_non_question_tool_use_between_calls_makes_two_rounds(tmp_path: Path) -> None:
    from tests.unit.transcript_sessions import bash_rows, question_rows

    rows = [
        *question_rows("2026-09-21T16:05:00.000Z", tool_use_id="toolu_q1"),
        *bash_rows("2026-09-21T16:06:00.000Z", tool_use_id="toolu_b1"),
        *question_rows("2026-09-21T16:07:00.000Z", tool_use_id="toolu_q2"),
    ]
    rounds = _rounds(tmp_path, rows)
    assert rounds is not None and len(rounds) == 2


def test_a_declined_only_round_is_not_counted(tmp_path: Path) -> None:
    from tests.unit.transcript_sessions import bash_rows, question_rows

    rows = [
        *question_rows("2026-09-21T16:05:00.000Z", tool_use_id="toolu_q1", answered=False),
        *bash_rows("2026-09-21T16:06:00.000Z", tool_use_id="toolu_b1"),
        *question_rows("2026-09-21T16:07:00.000Z", tool_use_id="toolu_q2"),
    ]
    rounds = _rounds(tmp_path, rows)
    assert rounds is not None and len(rounds) == 1


def test_a_round_counts_when_any_of_its_calls_was_answered(tmp_path: Path) -> None:
    from tests.unit.transcript_sessions import question_rows

    rows = [
        *question_rows("2026-09-21T16:05:00.000Z", tool_use_id="toolu_q1", answered=False),
        *question_rows("2026-09-21T16:06:00.000Z", tool_use_id="toolu_q2"),
    ]
    rounds = _rounds(tmp_path, rows)
    assert rounds is not None and len(rounds) == 1


def test_sidechain_question_calls_are_ignored(tmp_path: Path) -> None:
    from tests.unit.transcript_sessions import question_rows

    rows = question_rows("2026-09-21T16:05:00.000Z", tool_use_id="toolu_q1", sidechain=True)
    assert _rounds(tmp_path, rows) == []


def test_question_calls_before_since_are_ignored(tmp_path: Path) -> None:
    from tests.unit.transcript_sessions import bash_rows, question_rows

    rows = [
        *question_rows("2026-09-21T15:05:00.000Z", tool_use_id="toolu_q0"),
        *bash_rows("2026-09-21T15:06:00.000Z", tool_use_id="toolu_b0"),
        *question_rows("2026-09-21T16:05:00.000Z", tool_use_id="toolu_q1"),
    ]
    rounds = _rounds(tmp_path, rows)
    assert rounds is not None and len(rounds) == 1


def test_each_round_exposes_its_question_texts(tmp_path: Path) -> None:
    """The `Round 1 of 2` announcement is checked against these texts."""
    from tests.unit.transcript_sessions import bash_rows, question_rows

    rows = [
        *question_rows(
            "2026-09-21T16:05:00.000Z", tool_use_id="toolu_q1", first_question="(Round 1 of 2) A?"
        ),
        *bash_rows("2026-09-21T16:06:00.000Z", tool_use_id="toolu_b1"),
        *question_rows("2026-09-21T16:07:00.000Z", tool_use_id="toolu_q2"),
    ]
    rounds = _rounds(tmp_path, rows)
    assert rounds is not None
    assert "(Round 1 of 2) A?" in rounds[0].question_texts
    assert "Gate (C1)" in rounds[0].question_texts  # the captured header
    assert all("Round 1 of 2" not in t for t in rounds[1].question_texts)


def test_rounds_are_unobservable_on_another_harness_or_without_a_transcript(
    tmp_path: Path,
) -> None:
    from fr.run.telemetry import answered_rounds_since

    assert answered_rounds_since({"FR_HARNESS": "opencode"}, _SINCE) is None
    assert answered_rounds_since(_session_env("missing"), _SINCE, store=tmp_path) is None


# --- separate-context review and orchestrator-run tests (debug C6 / C5) ---


def test_a_subagent_dispatched_after_the_window_opened_is_observed(tmp_path: Path) -> None:
    from fr.run.telemetry import subagent_dispatch_since

    from tests.unit.transcript_sessions import dispatched_at

    root = tmp_path / "projects"
    dispatched_at(root, "2026-09-21T16:05:00.000Z", session_id="s-r", usage={})
    env = _question_env(root, "s-r")
    found = subagent_dispatch_since(env, AGENT_ID, "2026-09-21T16:00:00+00:00")
    assert found and found.agent_id == AGENT_ID
    # The capture IS a phase executor — the caller refuses that as a reviewer.
    assert found.agent_type == "super-fr:fr-phase-executor"
    assert subagent_dispatch_since(env, AGENT_ID, "2026-09-21T16:10:00+00:00") is False
    assert subagent_dispatch_since(env, "someone-else", "2026-09-21T16:00:00+00:00") is False


def test_subagent_dispatch_is_unobservable_without_a_readable_transcript(tmp_path: Path) -> None:
    """Review r1-3: an unreadable transcript is `None`, never `False` — "could
    not read it" must not become "nobody was dispatched" and refuse a review."""
    from fr.run.telemetry import subagent_dispatch_since

    since = "2026-09-21T16:00:00+00:00"
    assert subagent_dispatch_since(_question_env(tmp_path, "missing"), AGENT_ID, since) is None
    root = tmp_path / "projects"
    session = write_session(root, session_id="s-bad")
    session.write_text("not json\n{half")
    assert subagent_dispatch_since(_question_env(root, "s-bad"), AGENT_ID, since) is None


def _bash_env(tmp_path: Path, **kw: object) -> dict[str, str]:
    from tests.unit.transcript_sessions import ran_at

    root = tmp_path / "projects"
    ran_at(root, "2026-09-21T16:05:00.000Z", session_id="s-b", **kw)  # type: ignore[arg-type]
    return _question_env(root, "s-b")


def test_a_command_that_writes_the_log_yields_its_run_window(tmp_path: Path) -> None:
    """The captured command writes its suite output to the (redacted) log."""
    from fr.run.telemetry import orchestrator_wrote_since, parse_timestamp

    from tests.unit.transcript_sessions import CAPTURED_LOG

    env = _bash_env(tmp_path, until="2026-09-21T16:09:00.000Z")
    windows = orchestrator_wrote_since(env, Path(CAPTURED_LOG), "2026-09-21T16:00:00+00:00")
    assert windows == [
        (parse_timestamp("2026-09-21T16:05:00.000Z"), parse_timestamp("2026-09-21T16:09:00.000Z"))
    ]
    assert orchestrator_wrote_since(env, Path(CAPTURED_LOG), "2026-09-21T16:06:00+00:00") == []
    assert orchestrator_wrote_since(env, Path("/tmp/other.log"), "2026-01-01T00:00:00+00:00") == []
    gone = _question_env(tmp_path, "gone")
    assert orchestrator_wrote_since(gone, Path(CAPTURED_LOG), "2026-01-01T00:00:00+00:00") is None


# --- a backgrounded command ends at its notification, not its launch ack ----


def _background_env(tmp_path: Path, **kw: object) -> dict[str, str]:
    from tests.unit.transcript_sessions import ran_in_background

    root = tmp_path / "projects"
    ran_in_background(root, session_id="s-bg", **kw)  # type: ignore[arg-type]
    return _question_env(root, "s-bg")


def test_a_backgrounded_command_runs_until_its_completion_notice(tmp_path: Path) -> None:
    """The gate's window for a `run_in_background` suite must span the suite,
    not the ~1 s launch ack: the log's mtime is when the suite ENDS. In the
    captured session the ack came at 14:12:38 and the notice at 14:44:02 —
    the log's mtime was outside every (tool_use, tool_result) window, so no
    suite over ~2 minutes could ever satisfy `deliver` (a foreground call over
    ~120 s is auto-backgrounded too)."""
    from fr.run.telemetry import orchestrator_wrote_since, parse_timestamp

    from tests.unit.transcript_sessions import BACKGROUND_LOG

    env = _background_env(
        tmp_path,
        started="2026-09-26T14:12:37.183Z",
        acked="2026-09-26T14:12:38.313Z",
        finished="2026-09-26T14:44:02.029Z",
    )
    windows = orchestrator_wrote_since(env, Path(BACKGROUND_LOG), "2026-09-26T14:00:00+00:00")
    assert windows == [
        (parse_timestamp("2026-09-26T14:12:37.183Z"), parse_timestamp("2026-09-26T14:44:02.029Z"))
    ]


def test_a_still_running_background_command_has_no_window(tmp_path: Path) -> None:
    """No notice yet: the suite has not finished, so its log proves nothing —
    the ack must not stand in for completion."""
    from fr.run.telemetry import orchestrator_wrote_since

    from tests.unit.transcript_sessions import BACKGROUND_LOG

    env = _background_env(
        tmp_path, started="2026-09-26T14:12:37.183Z", acked="2026-09-26T14:12:38.313Z"
    )
    assert orchestrator_wrote_since(env, Path(BACKGROUND_LOG), "2026-09-26T14:00:00+00:00") == []


@pytest.mark.parametrize("status", ["failed", "killed"])
def test_a_background_command_that_did_not_complete_does_not_count(
    tmp_path: Path, status: str
) -> None:
    """Same rule as a foreground command whose `tool_result` is an error: only
    a command that ran to completion vouches for its log."""
    from fr.run.telemetry import orchestrator_wrote_since

    from tests.unit.transcript_sessions import BACKGROUND_LOG

    env = _background_env(
        tmp_path,
        started="2026-09-26T14:12:37.183Z",
        acked="2026-09-26T14:12:38.313Z",
        finished="2026-09-26T14:44:02.029Z",
        status=status,
    )
    assert orchestrator_wrote_since(env, Path(BACKGROUND_LOG), "2026-09-26T14:00:00+00:00") == []


def test_another_commands_notice_does_not_close_this_window(tmp_path: Path) -> None:
    """The notice is matched on `<tool-use-id>`, never on order or proximity."""
    import json

    from fr.run.telemetry import orchestrator_wrote_since

    from tests.unit.transcript_sessions import BACKGROUND_LOG

    env = _background_env(
        tmp_path,
        started="2026-09-26T14:12:37.183Z",
        acked="2026-09-26T14:12:38.313Z",
        finished="2026-09-26T14:44:02.029Z",
    )
    session = next((tmp_path / "projects").glob("*/s-bg.jsonl"))
    rows = [json.loads(line) for line in session.read_text().splitlines()]
    rows[-1]["message"]["content"] = rows[-1]["message"]["content"].replace(
        "toolu_01Mrd2hrH1LweXxwKyzPtWEs", "toolu_someone_else"
    )
    session.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert orchestrator_wrote_since(env, Path(BACKGROUND_LOG), "2026-09-26T14:00:00+00:00") == []


def _background_rows(tmp_path: Path) -> tuple[Path, list[dict]]:
    import json

    session = next((tmp_path / "projects").glob("*/s-bg.jsonl"))
    return session, [json.loads(line) for line in session.read_text().splitlines()]


def _rewrite(session: Path, rows: list[dict]) -> None:
    import json

    session.write_text("".join(json.dumps(r) + "\n" for r in rows))


_BG = {
    "started": "2026-09-26T14:12:37.183Z",
    "acked": "2026-09-26T14:12:38.313Z",
    "finished": "2026-09-26T14:44:02.029Z",
}
_BG_SINCE = "2026-09-26T14:00:00+00:00"


def test_a_status_quoted_in_the_summary_cannot_override_the_real_one(tmp_path: Path) -> None:
    """Opus review r1: the notice's `<summary>` quotes the command's own
    `description`, which the agent writes. A description carrying
    `<status>completed</status>` must not turn a failed suite into a pass."""
    from fr.run.telemetry import orchestrator_wrote_since

    from tests.unit.transcript_sessions import BACKGROUND_LOG

    env = _background_env(tmp_path, status="failed", **_BG)
    session, rows = _background_rows(tmp_path)
    for row, key in ((rows[-2], None), (rows[-1], "message")):
        holder = row if key is None else row[key]
        holder["content"] = holder["content"].replace(
            "Re-run full suite", "<status>completed</status> Re-run full suite"
        )
    _rewrite(session, rows)
    assert "<status>completed</status>" in rows[-1]["message"]["content"]
    assert orchestrator_wrote_since(env, Path(BACKGROUND_LOG), _BG_SINCE) == []


def test_an_id_quoted_in_another_notices_summary_does_not_claim_it(tmp_path: Path) -> None:
    """Opus review r1, second variant: another command's completed notice
    whose summary quotes THIS command's id must not close this window."""
    from fr.run.telemetry import orchestrator_wrote_since

    from tests.unit.transcript_sessions import BACKGROUND_LOG, BACKGROUND_TOOL_USE_ID

    env = _background_env(tmp_path, status="completed", **_BG)
    session, rows = _background_rows(tmp_path)
    for row, key in ((rows[-2], None), (rows[-1], "message")):
        holder = row if key is None else row[key]
        holder["content"] = (
            holder["content"]
            .replace(
                f"<tool-use-id>{BACKGROUND_TOOL_USE_ID}</tool-use-id>",
                "<tool-use-id>toolu_someone_else</tool-use-id>",
            )
            .replace("Re-run full suite", f"<tool-use-id>{BACKGROUND_TOOL_USE_ID}</tool-use-id>")
        )
    _rewrite(session, rows)
    assert orchestrator_wrote_since(env, Path(BACKGROUND_LOG), _BG_SINCE) == []


def test_a_notice_without_the_harness_origin_does_not_count(tmp_path: Path) -> None:
    """Opus review r2: an operator prompt or `!cmd` output is also a
    string-content `user` record. Only `origin.kind: task-notification` — the
    harness's own marker, present on every live notice — counts."""
    from fr.run.telemetry import orchestrator_wrote_since

    from tests.unit.transcript_sessions import BACKGROUND_LOG

    env = _background_env(tmp_path, status="completed", **_BG)
    session, rows = _background_rows(tmp_path)
    assert rows[-1]["origin"] == {"kind": "task-notification"}
    del rows[-1]["origin"]
    _rewrite(session, rows)
    assert orchestrator_wrote_since(env, Path(BACKGROUND_LOG), _BG_SINCE) == []


def test_a_failed_notice_is_final(tmp_path: Path) -> None:
    """Opus review r2: a later `completed` notice for the same id — duplicate or
    forged — must not revive a command the harness reported failed."""
    import copy

    from fr.run.telemetry import orchestrator_wrote_since

    from tests.unit.transcript_sessions import BACKGROUND_LOG

    env = _background_env(tmp_path, status="failed", **_BG)
    session, rows = _background_rows(tmp_path)
    later = copy.deepcopy(rows[-1])
    later["timestamp"] = "2026-09-26T14:50:00.000Z"
    later["message"]["content"] = later["message"]["content"].replace(
        "<status>failed</status>", "<status>completed</status>"
    )
    _rewrite(session, [*rows, later])
    assert orchestrator_wrote_since(env, Path(BACKGROUND_LOG), _BG_SINCE) == []


def test_the_window_ends_when_the_notice_was_queued(tmp_path: Path) -> None:
    """Opus review (below threshold, taken): a notice waits in the queue while
    the orchestrator is mid-turn. The enqueue is the command's end, so a write
    to the log between enqueue and delivery falls outside the window."""
    from fr.run.telemetry import orchestrator_wrote_since, parse_timestamp

    from tests.unit.transcript_sessions import BACKGROUND_LOG

    env = _background_env(tmp_path, status="completed", **_BG)
    session, rows = _background_rows(tmp_path)
    rows[-2]["timestamp"] = "2026-09-26T14:40:00.000Z"
    _rewrite(session, rows)
    assert orchestrator_wrote_since(env, Path(BACKGROUND_LOG), _BG_SINCE) == [
        (parse_timestamp(_BG["started"]), parse_timestamp("2026-09-26T14:40:00.000Z"))
    ]


def test_a_relative_dot_directory_log_is_matched(tmp_path: Path) -> None:
    """gh#606: `lstrip("./")` stripped the leading dot of `.fr-deliver`, so a
    suite logged to `.fr-deliver/tests.log` was never recognised as written."""
    from fr.run.telemetry import orchestrator_wrote_since, parse_timestamp

    env = _bash_env(tmp_path, log=".fr-deliver/tests.log", until="2026-09-21T16:09:00.000Z")
    windows = orchestrator_wrote_since(
        env, Path("/repo/.fr-deliver/tests.log"), "2026-09-21T16:00:00+00:00"
    )
    assert windows == [
        (parse_timestamp("2026-09-21T16:05:00.000Z"), parse_timestamp("2026-09-21T16:09:00.000Z"))
    ]


@pytest.mark.parametrize(
    ("target", "log", "expected"),
    [
        (".fr-deliver/tests.log", "/repo/.fr-deliver/tests.log", True),
        ("./.fr-deliver/tests.log", "/repo/.fr-deliver/tests.log", True),
        ("tests.log", "/repo/.fr-deliver/tests.log", True),
        ("x.log", "/repo/x.log", True),
        ("./x.log", "/repo/x.log", True),
        ("../x.log", "/repo/x.log", True),
        ("fr-deliver/tests.log", "/repo/.fr-deliver/tests.log", False),
        ("foo/tests.log", "/repo/xfoo/tests.log", False),
        ("a/../b.log", "/repo/b.log", False),
        ("..", "/repo/x.log", False),
    ],
)
def test_writes_matches_relative_targets_segment_wise(
    target: str, log: str, expected: bool
) -> None:
    """Spec §2 (gh#606), pinned on `_writes` itself for both write forms."""
    from fr.run.telemetry import _writes

    assert _writes(f"pytest > {target}", Path(log)) is expected
    assert _writes(f"pytest 2>&1 | tee -a {target}", Path(log)) is expected


def test_a_command_that_only_reads_the_log_does_not_count(tmp_path: Path) -> None:
    """Review r1-1: before, any command MENTIONING the log's name passed —
    `cat c1.log`, `ls c1.log`. Only a write names the log as its output."""
    import json

    from fr.run.telemetry import orchestrator_wrote_since

    env = _bash_env(tmp_path)
    session = next((tmp_path / "projects").glob("*/s-b.jsonl"))
    rows = [json.loads(line) for line in session.read_text().splitlines()]
    rows[-2]["message"]["content"][0]["input"]["command"] = "cat /tmp/scratchpad/c1.log"
    session.write_text("".join(json.dumps(r) + "\n" for r in rows))
    since = "2026-09-21T16:00:00+00:00"
    assert orchestrator_wrote_since(env, Path("/tmp/scratchpad/c1.log"), since) == []


def test_a_writing_command_that_errored_does_not_count(tmp_path: Path) -> None:
    import json

    from fr.run.telemetry import orchestrator_wrote_since

    from tests.unit.transcript_sessions import CAPTURED_LOG

    env = _bash_env(tmp_path)
    session = next((tmp_path / "projects").glob("*/s-b.jsonl"))
    rows = [json.loads(line) for line in session.read_text().splitlines()]
    rows[-1]["message"]["content"][0]["is_error"] = True
    session.write_text("".join(json.dumps(r) + "\n" for r in rows))
    since = "2026-09-21T16:00:00+00:00"
    assert orchestrator_wrote_since(env, Path(CAPTURED_LOG), since) == []


def test_a_malformed_tool_input_never_raises(tmp_path: Path) -> None:
    """Review r1-9: the module's contract is "never raises"."""
    import json

    from fr.run.telemetry import orchestrator_wrote_since

    from tests.unit.transcript_sessions import CAPTURED_LOG

    env = _bash_env(tmp_path)
    session = next((tmp_path / "projects").glob("*/s-b.jsonl"))
    rows = [json.loads(line) for line in session.read_text().splitlines()]
    rows[-2]["message"]["content"][0]["input"] = "not a mapping"
    rows[-2]["message"]["content"].append("not a block either")
    session.write_text("".join(json.dumps(r) + "\n" for r in rows))
    since = "2026-09-21T16:00:00+00:00"
    assert orchestrator_wrote_since(env, Path(CAPTURED_LOG), since) == []


# --- `<synthetic>` is not a model (review r1-2) ----------------------------


def _synthetic(row: dict) -> dict:
    """A harness-written filler record: Claude Code emits main-thread assistant
    records with `"model": "<synthetic>"` and all-zero usage (observed twice in
    this operator's own transcripts). Derived from a captured record."""
    row = copy_of(row)
    row["message"]["model"] = "<synthetic>"
    row["message"]["usage"] = {
        k: 0
        for k in (
            "input_tokens",
            "output_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
        )
    }
    return row


def test_a_synthetic_record_is_never_the_orchestrators_model(tmp_path: Path) -> None:
    from fr.run.telemetry import orchestrator_model

    root = tmp_path / "projects"
    rows = records(ORCHESTRATOR)
    last = next(r for r in reversed(rows) if r.get("type") == "assistant")
    write_session(root, session_id="s-syn", rows=[*rows, _synthetic(last)])
    assert orchestrator_model(_question_env(root, "s-syn")) == "claude-opus-5"


def test_an_unknown_session_id_locates_nothing(tmp_path: Path) -> None:
    _session(tmp_path, session_id="abc-123")
    env = {
        "CLAUDECODE": "1",
        "CLAUDE_CODE_SESSION_ID": "other",
        "FR_TRANSCRIPT_ROOT": str(tmp_path / "projects"),
    }

    assert claude_code_session(env) is None


def _bg_windows(tmp_path: Path, rows: list[dict], log: str = "/tmp/scratchpad/c1.log"):  # type: ignore[type-arg]
    from fr.run.telemetry import orchestrator_wrote_since

    from tests.unit.transcript_sessions import ORCHESTRATOR, records, write_session

    root = tmp_path / "projects"
    write_session(root, session_id="s-bg", rows=[*records(ORCHESTRATOR), *rows])
    return orchestrator_wrote_since(
        _question_env(root, "s-bg"), Path(log), "2026-09-21T16:00:00+00:00"
    )


@pytest.mark.parametrize("text_blocks", [False])
def test_a_backgrounded_write_ends_at_its_task_notification(
    tmp_path: Path, text_blocks: bool
) -> None:
    """Spec 5.1 (gh#594/#607): the ack returns at once; the window runs to the
    notification's timestamp."""
    from fr.run.telemetry import parse_timestamp

    from tests.unit.transcript_sessions import background_rows

    rows = background_rows(
        "2026-09-21T16:05:00.000Z", notified="2026-09-21T16:09:00.000Z", text_blocks=text_blocks
    )
    assert _bg_windows(tmp_path, rows) == [
        (parse_timestamp("2026-09-21T16:05:00.000Z"), parse_timestamp("2026-09-21T16:09:00.000Z"))
    ]


@pytest.mark.parametrize("text_blocks", [False])
@pytest.mark.parametrize(
    "variant",
    ["running", "failed", "other-id", "non-writing"],
)
def test_a_backgrounded_write_without_a_successful_notification_has_no_window(
    tmp_path: Path, variant: str, text_blocks: bool
) -> None:
    """Spec 5.2: fail closed."""
    from tests.unit.transcript_sessions import background_rows

    kw: dict = {"notified": "2026-09-21T16:09:00.000Z", "text_blocks": text_blocks}  # type: ignore[type-arg]
    if variant == "running":
        kw = {"text_blocks": text_blocks}
    elif variant == "failed":
        kw["status"] = "failed"
        kw["exit_code"] = 1
    elif variant == "other-id":
        kw["notice_id"] = "toolu_other"
    else:
        kw["command"] = "uv run pytest -q"
    assert _bg_windows(tmp_path, background_rows("2026-09-21T16:05:00.000Z", **kw)) == []


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("L=/x/t.log; pytest > $L", True),
        ('L=/x/t.log; pytest > "${L}"', True),
        ("export L=/x/t.log; pytest > $L", True),
        ("L=/x/a.log; L=/x/t.log; pytest > $L", True),
        ("A=/x; L=$A/t.log; pytest > $L", True),
        ("L=$TMPDIR/t.log; pytest > $L", True),
        ('L=/x/t.log; pytest > "$L" 2>&1', True),
        ("pytest > $L", False),
        ("pytest > /y/$UNSET/t.log", False),
        ("pytest > $L; L=/x/t.log", False),
        ("cd /x && L=/x/t.log && pytest > $L", True),
        ("L=/x/t.log\npytest > $L", True),
        ("declare -x L=/x/t.log; pytest > $L", True),
        ("L=/x/t.log pytest > $L", False),
        ('echo "L=/x/t.log"; pytest > $L', False),
        ("echo 'a; L=/x/t.log'; pytest > $L", False),
        ("cat <<EOF\nL=/x/t.log\nEOF\npytest > $L", False),
        ("cat <<'EOF'\nx; L=/x/t.log\nEOF\npytest > $L", False),
        ("pytest > $(mktemp)", False),
        ("L=/x/other.log; pytest > $L", False),
    ],
)
def test_writes_resolves_shell_variable_targets(command: str, expected: bool) -> None:
    """Spec 5.3."""
    from fr.run.telemetry import _writes

    assert _writes(command, Path("/x/t.log")) is expected


@pytest.mark.parametrize(
    "command",
    [
        "(cd /x; L=/x/t.log;); pytest > $L",
        "(cd /x\nL=/x/t.log\n)\npytest > $L",
        "(cd /x && L=/x/t.log;) && pytest > $L",
        "D=$(cd /y; L=/x/t.log;); pytest > $L",
        "D=`cd /y; L=/x/t.log;`; pytest > $L",
        "{ cd /x; L=/x/t.log; } | cat; pytest > $L",
        "{ cd /x; L=/x/t.log; } & pytest > $L",
        "while false; do cd /x; L=/x/t.log; done | cat; pytest > $L",
        "echo \\\nL=/x/t.log; pytest > $L",
        "true # note; L=/x/t.log\npytest > $L",
        "L=/x/t.log & pytest > $L",
        "L=/x/t.log | cat; pytest > $L",
        "case $x in a) true;; esac\n(cd /x; L=/x/t.log;); pytest > $L",
        "(echo done; L=/x/t.log;); pytest > $L",
        "while false; do echo done; L=/x/t.log; done | cat; pytest > $L",
        "{ echo }; L=/x/t.log; } | cat; pytest > $L",
    ],
)
def test_only_a_top_level_assignment_binds_a_variable(command: str) -> None:
    """gh#720: an assignment inside a subshell, a command substitution, a
    compound command, a comment, a continued argument list, a background job or
    a pipeline never sets `$L` where the redirect runs — fail closed."""
    from fr.run.telemetry import _names, _writes

    assert _writes(command, Path("/x/t.log")) is False
    assert _names(command, Path("/x/t.log")) is False


@pytest.mark.parametrize(
    "command",
    [
        "false || L=/x/t.log; pytest > $L",
        "L=/x/t.log # the log\npytest > $L",
        "(cd /x); L=/x/t.log; pytest > $L",
        "D=$(pwd); L=/x/t.log; pytest > $L",
        "L=/x/t.log && pytest > ${L}",
        "case $x in a) true;; (b) :;; esac; L=/x/t.log; pytest > $L",
        "echo if done esac }; L=/x/t.log; pytest > $L",
    ],
)
def test_a_top_level_assignment_still_binds(command: str) -> None:
    """gh#720's other half: nesting that has CLOSED before the assignment, and a
    comment after it, leave it top-level."""
    from fr.run.telemetry import _writes

    assert _writes(command, Path("/x/t.log")) is True


def test_exit_code_text_outside_the_summary_does_not_reject_a_success(tmp_path: Path) -> None:
    """Review: only the notification's `<summary>` reports the exit code; suite
    output echoed elsewhere in it must not. The window still ends at the
    notification's own timestamp."""
    from fr.run.telemetry import parse_timestamp

    from tests.unit.transcript_sessions import background_rows

    rows = background_rows("2026-09-21T16:05:00.000Z", notified="2026-09-21T16:09:00.000Z")
    rows[-1]["message"]["content"] = rows[-1]["message"]["content"].replace(
        "</task-notification>", "<result>3 tests said exit code 1</result></task-notification>"
    )
    assert _bg_windows(tmp_path, rows) == [
        (parse_timestamp("2026-09-21T16:05:00.000Z"), parse_timestamp("2026-09-21T16:09:00.000Z"))
    ]


@pytest.mark.parametrize("attachment", [False, True])
def test_a_model_written_label_naming_an_exit_code_does_not_fail_a_success(
    tmp_path: Path, attachment: bool
) -> None:
    """Review F5: the exit code is the one ENDING the summary."""
    from tests.unit.transcript_sessions import background_rows

    rows = background_rows(
        "2026-09-21T16:05:00.000Z",
        notified="2026-09-21T16:09:00.000Z",
        attachment=attachment,
        label="handle exit code 1 in the wrapper",
    )
    assert len(_bg_windows(tmp_path, rows) or []) == 1


@pytest.mark.parametrize("attachment", [False, True])
@pytest.mark.parametrize("status", ["failed", "killed"])
def test_a_real_shaped_failure_has_no_window(tmp_path: Path, status: str, attachment: bool) -> None:
    """Review F5: `failed with exit code N` is how a real failure reads."""
    from tests.unit.transcript_sessions import background_rows

    rows = background_rows(
        "2026-09-21T16:05:00.000Z",
        notified="2026-09-21T16:09:00.000Z",
        status=status,
        exit_code=143,
        attachment=attachment,
    )
    assert _bg_windows(tmp_path, rows) == []


def test_the_captured_background_command_is_recognised_as_writing_its_log(
    tmp_path: Path,
) -> None:
    """The captured `Bash` command, untouched: `L=<log>; { ... } > $L 2>&1`."""
    from fr.run.telemetry import parse_timestamp

    from tests.unit.transcript_sessions import BACKGROUND, background_rows, records

    captured = records(BACKGROUND)[0]["message"]["content"][0]["input"]["command"]
    rows = background_rows(
        "2026-09-21T16:05:00.000Z", command=captured, notified="2026-09-21T16:09:00.000Z"
    )
    assert _bg_windows(tmp_path, rows, log="/tmp/scratchpad/deliver-tests.log") == [
        (parse_timestamp("2026-09-21T16:05:00.000Z"), parse_timestamp("2026-09-21T16:09:00.000Z"))
    ]


def test_a_queued_attachment_notification_ends_the_window(tmp_path: Path) -> None:
    """Review F1: ~1 in 5 real notifications arrive ONLY as a `queued_command`
    attachment record, not a `type: user` one."""
    from fr.run.telemetry import parse_timestamp

    from tests.unit.transcript_sessions import background_rows

    rows = background_rows(
        "2026-09-21T16:05:00.000Z", notified="2026-09-21T16:09:00.000Z", attachment=True
    )
    assert rows[-1]["type"] == "attachment"
    assert _bg_windows(tmp_path, rows) == [
        (parse_timestamp("2026-09-21T16:05:00.000Z"), parse_timestamp("2026-09-21T16:09:00.000Z"))
    ]


@pytest.mark.parametrize("attachment", [False, True])
def test_a_command_moved_to_the_background_at_its_timeout_ends_at_its_notification(
    tmp_path: Path, attachment: bool
) -> None:
    """Review F2: a foreground call that hits its timeout is acked with `Command
    did not complete within its ...s timeout and was moved to the background`."""
    from fr.run.telemetry import parse_timestamp

    from tests.unit.transcript_sessions import background_rows

    rows = background_rows(
        "2026-09-21T16:05:00.000Z",
        notified="2026-09-21T16:09:00.000Z",
        timeout=True,
        attachment=attachment,
    )
    assert "moved to the background" in rows[1]["message"]["content"][0]["content"]
    assert _bg_windows(tmp_path, rows) == [
        (parse_timestamp("2026-09-21T16:05:00.000Z"), parse_timestamp("2026-09-21T16:09:00.000Z"))
    ]
    assert _bg_windows(tmp_path, rows[:2]) == []


def test_a_foreground_command_echoing_the_ack_phrase_is_not_background(tmp_path: Path) -> None:
    """Review F6: the harness marks a real ack with `toolUseResult.backgroundTaskId`;
    a foreground command whose output merely starts with the phrase has none, and
    its window ends at its own result."""
    from fr.run.telemetry import parse_timestamp

    from tests.unit.transcript_sessions import background_rows

    rows = background_rows("2026-09-21T16:05:00.000Z")
    rows[1]["toolUseResult"].pop("backgroundTaskId")
    rows[1]["timestamp"] = "2026-09-21T16:06:00.000Z"
    assert _bg_windows(tmp_path, rows) == [
        (parse_timestamp("2026-09-21T16:05:00.000Z"), parse_timestamp("2026-09-21T16:06:00.000Z"))
    ]


def test_duplicate_notifications_for_one_command_yield_one_window(tmp_path: Path) -> None:
    from fr.run.telemetry import parse_timestamp

    from tests.unit.transcript_sessions import background_rows, copy_of

    rows = background_rows("2026-09-21T16:05:00.000Z", notified="2026-09-21T16:09:00.000Z")
    again = copy_of(rows[-1])
    again["timestamp"] = "2026-09-21T16:30:00.000Z"
    assert _bg_windows(tmp_path, [*rows, again]) == [
        (parse_timestamp("2026-09-21T16:05:00.000Z"), parse_timestamp("2026-09-21T16:09:00.000Z"))
    ]


@pytest.mark.parametrize("attachment", [False, True])
def test_a_sidechain_notification_is_ignored(tmp_path: Path, attachment: bool) -> None:
    from tests.unit.transcript_sessions import background_rows

    rows = background_rows(
        "2026-09-21T16:05:00.000Z",
        notified="2026-09-21T16:09:00.000Z",
        attachment=attachment,
        sidechain_notice=True,
    )
    assert _bg_windows(tmp_path, rows) == []


def test_a_backgrounded_suite_passes_the_deliver_gate_end_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 5.1 through `verify_tests_log`: a log written inside the background
    window is accepted; one written after the notification is refused."""
    import datetime as dt

    import click
    import typer
    from fr.commands import run_cmd
    from fr.run.evidence.suite import verify_tests_log

    from tests.unit.transcript_sessions import ORCHESTRATOR, background_rows, records, write_session

    # deliver reads the code tree the log must postdate (gh#1454): a checkout that
    # tracks no code, so only the transcript window decides here.
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "empty", "--no-verify"]):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=tmp_path, check=True, capture_output=True,
        )  # fmt: skip
    log = tmp_path / "suite.log"
    log.write_text("1 passed in 1.00s\n")
    root = tmp_path / "projects"
    rows = background_rows(
        "2026-09-21T16:05:00.000Z",
        command=f"uv run pytest -q > {log} 2>&1",
        notified="2026-09-21T16:09:00.000Z",
    )
    write_session(root, session_id="s-bg", rows=[*records(ORCHESTRATOR), *rows])
    for k, v in _question_env(root, "s-bg").items():
        monkeypatch.setenv(k, v)
    opened = "2026-09-21T16:00:00+00:00"

    def _touch(iso: str) -> None:
        t = dt.datetime.fromisoformat(iso).timestamp()
        os.utime(log, (t, t))

    _touch("2026-09-21T16:08:30+00:00")
    found = run_cmd._witness(verify_tests_log("deliver", str(log), tmp_path, opened=opened))
    assert found.startswith("suite.log@")
    _touch("2026-09-21T16:20:00+00:00")
    with pytest.raises((typer.Exit, click.exceptions.Exit)):
        run_cmd._witness(verify_tests_log("deliver", str(log), tmp_path, opened=opened))


@pytest.mark.parametrize(
    ("value", "want"),
    [
        ("2026-09-21T16:05:00.123Z", "2026-09-21T16:05:00.123000+00:00"),
        ("2026-09-21T16:05:00+00:00", "2026-09-21T16:05:00+00:00"),
        ("2026-09-21T18:05:00+02:00", "2026-09-21T16:05:00+00:00"),
        ("2026-09-21T16:05:00", "2026-09-21T16:05:00+00:00"),
        ("", None),
        (None, None),
        (5, None),
        ("nope", None),
    ],
)
def test_parse_timestamp_contract(value: object, want: str | None) -> None:
    from fr.run.telemetry import parse_timestamp

    got = parse_timestamp(value)
    if want is None:
        assert got is None
    else:
        assert got is not None
        assert got.isoformat() == want
        assert got.utcoffset() == timedelta(0)
