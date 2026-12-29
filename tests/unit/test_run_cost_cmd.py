"""`fr run cost` — a run's cost read from its usage file (spec
`2026-09-25-lean-cost-aware-process-design.md` §5.B.4).

Numbers are asserted on the pure summarizer (`fr.run.cost`), because a rich
table folds cells at the runner's width; the CLI tests assert what the operator
must see: per-step rows, `—` for an unobserved figure (never `0`), a checkout
that never ran the run, the archive fallback, and `--recompute`.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest
from fr.cli import app
from fr.run.cost import effective_entries, summarize
from fr.run.model import RunState, StepRecord, run_paths, save_run_state
from fr.usage.file import (
    Capture,
    Figure,
    ModelFigures,
    SessionEntry,
    UsageFile,
    archived_usage_path,
    dump_usage,
    host_label,
    usage_path,
)
from typer.testing import CliRunner

from tests.unit.opencode_fixture import DB as OPENCODE_DB

runner = CliRunner()
RUN = "r1"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "usage"
CC_SESSION = "145101c9-bdfc-4f5d-a8be-617eeced7485"


def _entry(session: str, usd: float | None, turns: int | None, step: str = "brainstorm"):
    return SessionEntry(
        session=session,
        role="main",
        models={
            "claude-opus-5-5": ModelFigures(
                input=1,
                cache_write=2,
                cache_read=30,
                output=4,
                usd=usd,
                usd_source="exact" if usd is not None else "none",
            )
        },
        steps={step: Figure(usd=usd, turns=turns)},
    )


def _capture(host: str, at: str, *sessions: SessionEntry) -> Capture:
    return Capture(
        host=host_label(RUN, host),
        harness="claude-code",
        mode="host-worktree",
        captured_at="2026-09-25T00:00:00+00:00",
        at=(at,),
        sessions=sessions,
    )


def _file(*captures: Capture) -> UsageFile:
    return UsageFile(run=RUN, captures=captures)


def _write(path: Path, file: UsageFile) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_usage(file))
    return path


def _invoke(repo: Path, *argv: str):
    return runner.invoke(app, ["run", "cost", *argv], env={**os.environ, "FR_REPO_ROOT": str(repo)})


# --- the summarizer ---------------------------------------------------------


def test_steps_and_models_sum_across_sessions_and_keep_cursor_order() -> None:
    entries, replayed, _ = effective_entries(
        _file(
            _capture("a", "deliver", _entry("s1", 1.0, 3), _entry("s2", 0.5, 2, step="plan")),
        )
    )
    summary = summarize(entries, ["plan", "brainstorm", "deliver"])
    assert not replayed
    assert [(r.step, r.usd, r.turns) for r in summary.steps] == [
        ("plan", 0.5, 2),
        ("brainstorm", 1.0, 3),
        ("deliver", None, None),
    ]
    (model,) = summary.models
    assert model.cache_read == 60 and model.usd == pytest.approx(1.5)
    assert summary.total == pytest.approx(1.5)


def test_an_unpriced_session_is_none_never_zero() -> None:
    summary = summarize([_entry("s1", None, None)])
    assert summary.steps[0].usd is None and summary.steps[0].turns is None
    assert summary.total is None


def test_a_reading_beats_another_hosts_absence() -> None:
    entries, _, _ = effective_entries(
        _file(
            _capture("a", "deliver", _entry("s1", 1.0, 3)),
            _capture("b", "resolve:review", SessionEntry(session="s1", unavailable="elsewhere")),
        )
    )
    assert [e.unavailable for e in entries] == [None]


def test_live_captures_supersede_migrated_figures_of_the_steps_they_cover() -> None:
    migrated = _capture("(migrated)", "migrated", _entry("(main)", None, 9))
    live = _capture("a", "deliver", _entry("s1", 2.0, 4))
    entries, replayed, ignored = effective_entries(_file(migrated, live))
    assert [e.session for e in entries] == ["s1"] and not replayed and ignored == 1
    entries, replayed, ignored = effective_entries(_file(migrated))
    assert [e.session for e in entries] == ["(main)"] and replayed and ignored == 0


def test_a_live_capture_of_an_unrelated_session_keeps_the_migrated_figures() -> None:
    """p2-r22: supersede per session and per step, never wholesale — a live
    closeout session that covers no migrated step drops no migrated figure."""
    migrated = _capture(
        "(migrated)",
        "migrated",
        _entry("(main)", None, 9),
        _entry("agent-x", None, 5, step="plan"),
    )
    live = _capture("a", "closeout", _entry("closeout-session", 0.5, 2, step="deliver"))
    entries, replayed, ignored = effective_entries(_file(migrated, live))
    assert {e.session for e in entries} == {"(main)", "agent-x", "closeout-session"}
    assert not replayed and ignored == 0
    summary = summarize(entries, ["brainstorm", "plan", "deliver"])
    assert [(r.step, r.turns) for r in summary.steps] == [
        ("brainstorm", 9),
        ("plan", 5),
        ("deliver", 2),
    ]


def test_a_migrated_entry_is_superseded_by_a_live_reading_of_its_session() -> None:
    migrated = _capture("(migrated)", "migrated", _entry("agent-x", None, 5, step="plan"))
    live = _capture("a", "deliver", _entry("agent-x", 1.0, 0, step="deliver"))
    entries, _, ignored = effective_entries(_file(migrated, live))
    assert [(e.session, e.models["claude-opus-5-5"].usd) for e in entries] == [("agent-x", 1.0)]
    assert ignored == 1


def test_a_migrated_entry_is_trimmed_to_the_steps_no_live_reading_covers() -> None:
    main = SessionEntry(
        session="(main)",
        role="main",
        models={"unknown": ModelFigures(input=10)},
        steps={"brainstorm": Figure(turns=9), "plan": Figure(turns=3)},
    )
    migrated = _capture("(migrated)", "migrated", main)
    live = _capture("a", "resolve:brainstorm", _entry("s1", 1.0, 4))
    entries, _, ignored = effective_entries(_file(migrated, live))
    by_session = {e.session: e for e in entries}
    assert set(by_session["(main)"].steps) == {"plan"}
    # its tokens span a covered step and cannot be apportioned: not counted twice
    assert by_session["(main)"].models == {}
    assert ignored == 0


def test_the_command_says_how_many_migrated_entries_it_ignored(tmp_path: Path) -> None:
    migrated = _capture("(migrated)", "migrated", _entry("(main)", None, 9))
    live = _capture("a", "deliver", _entry("s1", 2.0, 4))
    _write(usage_path(tmp_path, RUN), _file(migrated, live))
    result = _invoke(tmp_path, RUN)
    assert result.exit_code == 0, result.output
    assert "1 migrated entries ignored" in " ".join(result.output.split())


# --- the command ------------------------------------------------------------


def test_the_command_reads_the_usage_file_on_a_checkout_that_never_ran_it(tmp_path: Path) -> None:
    path = _write(usage_path(tmp_path, RUN), _file(_capture("a", "deliver", _entry("s1", 1.25, 3))))
    before = path.read_bytes()

    result = _invoke(tmp_path, RUN)

    assert result.exit_code == 0, result.output
    for needle in ("brainstorm", "claude-opus-5-5", "$1.25", "1 read, 0 unavailable", "deliver@"):
        assert needle in result.output, needle
    assert path.read_bytes() == before, "read-only"


def test_the_archived_usage_file_is_read_when_the_active_one_is_gone(tmp_path: Path) -> None:
    _write(archived_usage_path(tmp_path, RUN), _file(_capture("a", "closeout", _entry("s", 2, 1))))
    result = _invoke(tmp_path, RUN)
    assert result.exit_code == 0, result.output
    assert "$2.00" in result.output


def test_an_unobserved_figure_prints_a_dash(tmp_path: Path) -> None:
    _write(usage_path(tmp_path, RUN), _file(_capture("a", "deliver", _entry("s1", None, None))))
    result = _invoke(tmp_path, RUN)
    assert result.exit_code == 0, result.output
    assert "—" in result.output
    assert "$0.00" not in result.output


def test_a_no_session_placeholder_prints_a_dash_and_counts_unavailable(tmp_path: Path) -> None:
    """#636: a capture that found no session reads as unavailable, never as free."""
    from fr.usage.file import NO_SESSION_FOUND

    placeholder = SessionEntry(session="", unavailable=NO_SESSION_FOUND)
    _write(usage_path(tmp_path, RUN), _file(_capture("a", "deliver", placeholder)))
    result = _invoke(tmp_path, RUN)
    assert result.exit_code == 0, result.output
    out = " ".join(result.output.split())
    assert "—" in out
    assert "0 read, 1 unavailable" in out
    assert "$0.00" not in out


def test_no_usage_recorded_exits_two_and_names_recompute(tmp_path: Path) -> None:
    result = _invoke(tmp_path, "nope")
    assert result.exit_code == 2
    assert "--recompute" in " ".join(result.output.split())


def test_recompute_reads_this_hosts_transcripts_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "projects" / "-work-example"
    root.mkdir(parents=True)
    shutil.copy(FIXTURES / "claude-code" / f"{CC_SESSION}.jsonl", root)
    monkeypatch.setenv("FR_TRANSCRIPT_ROOT", str(tmp_path / "projects"))
    save_run_state(tmp_path, _run_with_attempt_session(CC_SESSION))

    result = _invoke(tmp_path, RUN, "--recompute")

    assert result.exit_code == 0, result.output
    assert "recomputed" in result.output and "1 read" in result.output
    assert not usage_path(tmp_path, RUN).exists()


# --- positive-evidence attribution (spec 2026-10-02-opencode-observe-2 §C, R3) --


def _run_with_attempt_session(session: str | None, harness: str = "claude-code") -> RunState:
    """A run whose one agent attempt records `session` (`None`: records none)."""
    from fr.run.model import Attempt, UnitRecord

    attempt = Attempt(
        dispatched="2026-09-21T12:00:00+00:00",
        harness=harness,
        session=session,
        returned="2026-09-21T13:00:00+00:00",
        outcome="done",
    )
    return RunState(
        run=RUN,
        workflow="fr-goal@1",
        branch="b",
        started="2026-09-21T11:00:00+00:00",
        cursor="deliver",
        steps={
            "brainstorm": StepRecord(
                state="done",
                at="2026-09-21T13:00:00+00:00",
                units={"step/brainstorm": UnitRecord(attempts=(attempt,))},
            )
        },
    )


@pytest.fixture
def unrelated_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """A readable Claude Code transcript the CALLING process owns, which no
    attempt of the run records — #848's operator session."""
    root = tmp_path / "projects" / "-work-example"
    root.mkdir(parents=True)
    shutil.copy(FIXTURES / "claude-code" / f"{CC_SESSION}.jsonl", root)
    monkeypatch.setenv("FR_TRANSCRIPT_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("FR_HARNESS", "claude-code")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CC_SESSION)
    return CC_SESSION


def test_recompute_never_adds_the_callers_session(tmp_path: Path, unrelated_session: str) -> None:
    """#848: `--recompute` from an unrelated session, on a run whose attempts
    record none, reports no session found — never the caller's figures."""
    save_run_state(tmp_path, _run_with_attempt_session(None))

    result = _invoke(tmp_path, RUN, "--recompute")

    assert result.exit_code == 0, result.output
    out = " ".join(result.output.split())
    assert "0 read, 1 unavailable" in out
    assert "unavailable: no session found" in out
    assert "$" not in out


def test_recompute_reads_exactly_the_attempts_session(
    tmp_path: Path, unrelated_session: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "another-callers-session")
    save_run_state(tmp_path, _run_with_attempt_session(unrelated_session))

    result = _invoke(tmp_path, RUN, "--recompute")

    assert result.exit_code == 0, result.output
    assert "1 read, 0 unavailable" in " ".join(result.output.split())


def test_the_archive_capture_adds_no_ambient_session(
    tmp_path: Path, unrelated_session: str
) -> None:
    """`fr archive`'s closeout capture runs from whoever closes the run out."""
    import subprocess

    from fr.archive import _archive_usage
    from fr.run.model import run_path
    from fr.usage.file import load_usage

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    cursor = save_run_state(tmp_path, _run_with_attempt_session(None))
    assert cursor == run_path(tmp_path, RUN)

    _archive_usage(tmp_path, cursor, RUN)

    archived = load_usage(archived_usage_path(tmp_path, RUN))
    assert archived is not None
    sessions = [s for c in archived.captures for s in c.sessions]
    assert [(s.session, s.unavailable) for s in sessions] == [("", "no session found")]


def test_a_step_resolve_capture_still_adds_its_own_session(
    tmp_path: Path, unrelated_session: str
) -> None:
    from fr.run.writes import capture_usage
    from fr.usage.file import load_usage

    state = _run_with_attempt_session(None)
    save_run_state(tmp_path, state)

    capture_usage(tmp_path, state, "resolve:brainstorm")

    usage = load_usage(usage_path(tmp_path, RUN))
    assert usage is not None
    assert [s.session for c in usage.captures for s in c.sessions] == [unrelated_session]


@pytest.mark.parametrize("exported", ["ses_run", "ses_gen1"])
def test_an_opencode_runs_own_session_fills_the_cost_table(tmp_path: Path, exported: str) -> None:
    """R2 (spec 2026-10-02-opencode-observe-2 §B): the plugin's `shell.env`
    export names the run session, so a step resolve's capture reads it — and
    its children — from opencode.db, and the Cost table prints real figures,
    not dashes. The stale Claude Code key an OpenCode started from a Claude
    Code shell inherits is never read (gh#537). A CHILD's id (a subagent ran
    the command) captures as the run session it belongs to: one session read
    whole, never the child a second time on top of it."""
    from fr.usage.capture import capture
    from fr.usage.file import load_usage

    env = {
        "FR_HARNESS": "opencode",
        "FR_OPENCODE_DB": str(OPENCODE_DB),
        "FR_OPENCODE_SESSION_ID": exported,
        "CLAUDE_CODE_SESSION_ID": "stale-claude-session",
    }
    state = _run_with_attempt_session(None)
    save_run_state(tmp_path, state)

    assert capture(tmp_path, state, "deliver", env, ambient=True) is not None
    result = _invoke(tmp_path, RUN)

    assert result.exit_code == 0, result.output
    # ses_run $0.25 + its children $0.125 + $0.0625 + $0.0625 + $0.50
    assert "$1.00" in result.output
    usage = load_usage(usage_path(tmp_path, RUN))
    assert usage is not None
    assert [s.session for c in usage.captures for s in c.sessions] == ["ses_run"]


def test_recompute_on_the_opencode_run_reads_its_attempt_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`advance` recorded `ses_run` on the attempt, so a post-hoc `--recompute`
    from any process prints the run's real figures."""
    monkeypatch.setenv("FR_OPENCODE_DB", str(OPENCODE_DB))
    save_run_state(tmp_path, _run_with_attempt_session("ses_run", harness="opencode"))

    result = _invoke(tmp_path, RUN, "--recompute")

    assert result.exit_code == 0, result.output
    assert "$1.00" in result.output
    assert "1 read, 0 unavailable" in " ".join(result.output.split())


# --- why a session has no price (super-fr#2288, R4 to R6, R10) ---------------


def _unpriced(session: str, reason: str | None = "no-price-record") -> SessionEntry:
    read = {"other": Figure(turns=2)}
    return _entry(session, None, 2).model_copy(update={"unpriced": reason, "activity": read})


def _recovery(answer: str, session: str = "", harness: str | None = None) -> str:
    from fr.usage import unpriced

    return unpriced.recovery_text(unpriced.Gap(session, None, answer, harness), RUN)


def _out(result) -> str:
    return " ".join(result.output.split())


def _invoke_on(repo: Path, host: str, *argv: str, **env: str):
    """`fr run cost` as host `host`, finding no transcript anywhere but where a
    fixture put one."""
    nowhere = {
        "FR_TRANSCRIPT_ROOT": str(repo / "no-transcripts"),
        "FR_OPENCODE_DB": str(repo / "no-opencode.db"),
        "FR_HERMES_DB": str(repo / "no-hermes.db"),
    }
    return runner.invoke(
        app,
        ["run", "cost", *argv],
        env={**nowhere, **os.environ, "FR_REPO_ROOT": str(repo), "FR_HOSTNAME": host, **env},
    )


def test_live_readings_carry_the_host_label_and_leave_out_migrated_figures() -> None:
    from fr.run.cost import live_readings

    file = _file(
        _capture("(migrated)", "migrated", _entry("(main)", None, 9)),
        _capture("a", "deliver", _entry("s1", 1.0, 3)),
        _capture("b", "resolve:review", _unpriced("s2")),
    )
    readings = live_readings(file)
    assert [(host, e.session) for host, e in readings] == [
        (host_label(RUN, "a"), "s1"),
        (host_label(RUN, "b"), "s2"),
    ]
    entries, _, _ = effective_entries(file)
    assert [e.session for e in entries][:2] == ["s1", "s2"]


def test_a_partly_priced_run_says_what_is_missing_and_why(tmp_path: Path) -> None:
    from fr.usage import unpriced

    file = _file(_capture("a", "deliver", _entry("s1", 1.0, 3), _unpriced("s2")))
    _write(usage_path(tmp_path, RUN), file)

    out = _out(_invoke_on(tmp_path, "a", RUN))

    assert "$1.00 (partial)" in out
    assert "No price for 1 of 2 sessions" in out
    assert f"s2: no price. {unpriced.reason_text('no-price-record')}" in out
    # the transcript is not here, whatever the label says
    assert _recovery("original-host") in out
    assert unpriced.BUDGET in out
    assert "$0" not in out


def test_a_fully_priced_run_carries_no_notice(tmp_path: Path) -> None:
    from fr.usage import unpriced

    _write(usage_path(tmp_path, RUN), _file(_capture("a", "deliver", _entry("s1", 1.0, 3))))

    out = _out(_invoke_on(tmp_path, "a", RUN))

    assert "partial" not in out and "No price for" not in out
    assert unpriced.BUDGET not in out


def test_an_unread_session_keeps_its_line_and_adds_the_budget_line(tmp_path: Path) -> None:
    from fr.usage import unpriced

    gone = SessionEntry(session="s2", unavailable="no transcript found for this session")
    _write(usage_path(tmp_path, RUN), _file(_capture("a", "deliver", _entry("s1", 1.0, 3), gone)))

    out = _out(_invoke_on(tmp_path, "a", RUN))

    assert "s2: unavailable: no transcript found for this session" in out
    assert "s2: no price." not in out
    assert "1 could not be read" in out
    assert unpriced.BUDGET in out


@pytest.fixture
def unpriced_transcript(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """CC_SESSION on this host, its price records stripped."""
    project = tmp_path / "projects" / "-work-example"
    project.mkdir(parents=True)
    text = (FIXTURES / "claude-code" / f"{CC_SESSION}.jsonl").read_text()
    kept = "".join(line for line in text.splitlines(True) if '"cost-state"' not in line)
    (project / f"{CC_SESSION}.jsonl").write_text(kept)
    monkeypatch.setenv("FR_TRANSCRIPT_ROOT", str(tmp_path / "projects"))
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    return CC_SESSION


@pytest.mark.parametrize(
    ("host", "answer"), [("a", "later-capture"), ("elsewhere", "recompute-here")]
)
def test_the_recovery_answer_follows_the_host_label_when_the_transcript_is_here(
    tmp_path: Path, unpriced_transcript: str, host: str, answer: str
) -> None:
    save_run_state(tmp_path, _run_with_attempt_session(CC_SESSION))
    _write(usage_path(tmp_path, RUN), _file(_capture("a", "deliver", _unpriced(CC_SESSION))))

    out = _out(_invoke_on(tmp_path, host, RUN))

    assert _recovery(answer) in out


def test_a_session_the_run_does_not_name_gets_a_command_that_reads_it(
    tmp_path: Path, unpriced_transcript: str
) -> None:
    """Captured only as the calling session at `deliver`: `--recompute` reads
    just what the cursor or the workspace names, so it would find nothing."""
    save_run_state(tmp_path, _run_with_attempt_session("some-other-session"))
    _write(usage_path(tmp_path, RUN), _file(_capture("a", "deliver", _unpriced(CC_SESSION))))

    out = _out(_invoke_on(tmp_path, "elsewhere", RUN))

    assert _recovery("report-here", CC_SESSION, "claude-code") in out
    assert "--recompute" not in out


def test_recompute_reads_an_archived_run_too(tmp_path: Path, unpriced_transcript: str) -> None:
    """The plain command recommends it for one, so it must work there."""
    save_run_state(tmp_path, _run_with_attempt_session(CC_SESSION))
    live, archived = run_paths(tmp_path, RUN)
    archived.parent.mkdir(parents=True, exist_ok=True)
    live.rename(archived)

    result = _invoke_on(tmp_path, "elsewhere", RUN, "--recompute")

    assert result.exit_code == 0, result.output
    assert f"{CC_SESSION}: no price." in _out(result)


def test_under_recompute_the_recovery_is_always_a_later_capture(
    tmp_path: Path, unpriced_transcript: str
) -> None:
    from fr.usage import unpriced

    save_run_state(tmp_path, _run_with_attempt_session(CC_SESSION))

    out = _out(_invoke_on(tmp_path, "elsewhere", RUN, "--recompute"))

    assert f"{CC_SESSION}: no price. {unpriced.reason_text('no-price-record')}" in out
    assert _recovery("later-capture") in out
    assert unpriced.BUDGET in out
    assert "$0" not in out


def test_migrated_figures_add_nothing_to_the_notice(tmp_path: Path) -> None:
    from fr.usage import unpriced

    migrated = _capture("(migrated)", "migrated", _entry("(unattributed)", None, 9, step="plan"))
    live = _capture("a", "deliver", _entry("s1", 2.0, 4))
    _write(usage_path(tmp_path, RUN), _file(migrated, live))

    out = _out(_invoke_on(tmp_path, "a", RUN))

    assert "No price for" not in out and unpriced.BUDGET not in out
    assert "(unattributed): no price" not in out

    _write(usage_path(tmp_path, RUN), _file(migrated))
    only = _out(_invoke_on(tmp_path, "a", RUN))
    assert "only figures migrated from the run 6 cursor" in only
    assert "No price for" not in only


# --- whose figures and whose sessions (super-fr#2293 review) ------------------


@pytest.mark.parametrize("at", ["deliver", "closeout", "resolve:plan"])
def test_a_legacy_reading_without_activity_beside_a_priced_one_is_named(
    tmp_path: Path, at: str
) -> None:
    """Only a migration or a backfill carries cursor figures over: in any other
    capture an entry with tokens is a session, and hiding it hides its share."""
    from fr.usage import unpriced

    bare = _entry("s2", None, 2)
    assert not bare.activity
    _write(usage_path(tmp_path, RUN), _file(_capture("a", at, _entry("s1", 1.0, 3), bare)))

    out = _out(_invoke_on(tmp_path, "a", RUN))

    assert "s2: no price." in out and "$1.00 (partial)" in out
    assert unpriced.BUDGET in out


def test_cursor_figures_beside_a_legacy_live_reading_stay_out_of_the_count(tmp_path: Path) -> None:
    file = _file(
        _capture("(migrated)", "migrated", _entry("(main)", None, 9, step="plan")),
        _capture("old", "backfill", _entry("a-gone", None, None, step="implement")),
        _capture("a", "deliver", _entry("s1", 1.0, 3), _entry("s2", None, 2)),
    )
    _write(usage_path(tmp_path, RUN), file)

    out = _out(_invoke_on(tmp_path, "a", RUN))

    assert "No price for 1 of 2 sessions" in out
    assert "s2: no price." in out
    assert "a-gone: no price" not in out and "(main): no price" not in out


def _file_as(repo: Path, state: RunState, name: str, *, archived: bool) -> None:
    live, old = run_paths(repo, name)
    saved = save_run_state(repo, state)
    target = old if archived else live
    target.parent.mkdir(parents=True, exist_ok=True)
    saved.rename(target)


@pytest.mark.parametrize("archived", [False, True])
def test_a_cursor_that_names_another_run_is_never_charged(
    tmp_path: Path, unpriced_transcript: str, archived: bool
) -> None:
    other = _run_with_attempt_session(CC_SESSION).model_copy(update={"run": "r-other"})
    _file_as(tmp_path, other, RUN, archived=archived)

    result = _invoke_on(tmp_path, "a", RUN, "--recompute")

    assert result.exit_code == 2, result.output
    assert "r-other" in result.output and CC_SESSION not in result.output


def _session_of(run: str, repo: Path, session: str) -> bool:
    out = _out(_invoke_on(repo, "elsewhere", run, "--recompute"))
    return f"{session}: no price." in out


def _bind(repo: Path, branch: str, session: str, attached_at: str) -> None:
    from fr.isolation.types import IsolationState, SessionBinding, save_state

    binding = SessionBinding(session_id=session, harness="claude", attached_at=attached_at)
    save_state(
        IsolationState(
            repo_root=repo,
            branch=branch,
            worktree=repo,
            profile="dev",
            created_at=attached_at,
            sessions=[binding],
        ),
    )


def test_an_archived_run_never_takes_the_sessions_of_a_reused_branch(
    tmp_path: Path, unpriced_transcript: str
) -> None:
    """The workspace is found by branch name, which a later run may use again."""
    _file_as(tmp_path, _run_with_attempt_session("gone"), RUN, archived=True)
    _bind(tmp_path, "b", CC_SESSION, "2026-09-21T12:00:00+00:00")
    _write(usage_path(tmp_path, RUN), _file(_capture("a", "deliver", _unpriced(CC_SESSION))))

    recomputed = _out(_invoke_on(tmp_path, "elsewhere", RUN, "--recompute"))
    advised = _out(_invoke_on(tmp_path, "elsewhere", RUN))

    assert "gone: unavailable" in recomputed and CC_SESSION not in recomputed
    assert _recovery("report-here", CC_SESSION, "claude-code") in advised


@pytest.mark.parametrize(
    ("attached", "counted"),
    [("2026-09-21T12:00:00+00:00", True), ("2026-09-22T12:00:00+00:00", False)],
)
def test_a_finished_run_counts_only_sessions_bound_before_its_last_step(
    tmp_path: Path, unpriced_transcript: str, attached: str, counted: bool
) -> None:
    done = StepRecord(state="done", at="2026-09-21T13:00:00+00:00")
    state = _run_with_attempt_session("gone")
    finished = state.model_copy(update={"steps": {**state.steps, "deliver": done}})
    save_run_state(tmp_path, finished)
    _bind(tmp_path, "b", CC_SESSION, attached)

    out = _out(_invoke_on(tmp_path, "elsewhere", RUN, "--recompute"))

    assert (f"{CC_SESSION}: no price." in out) is counted


def test_an_unfinished_run_counts_every_session_bound_to_its_workspace(
    tmp_path: Path, unpriced_transcript: str
) -> None:
    save_run_state(tmp_path, _run_with_attempt_session("gone"))
    _bind(tmp_path, "b", CC_SESSION, "2026-09-22T12:00:00+00:00")

    out = _out(_invoke_on(tmp_path, "elsewhere", RUN, "--recompute"))

    assert f"{CC_SESSION}: no price." in out


def _finished(state: RunState, at: str | None = "2026-09-21T13:00:00+00:00") -> RunState:
    steps = {k: r.model_copy(update={"at": at}) for k, r in state.steps.items()}
    return state.model_copy(update={"steps": {**steps, "deliver": StepRecord(state="done", at=at)}})


def test_a_session_bound_again_after_the_run_stays_the_runs(
    tmp_path: Path, unpriced_transcript: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`fr isolation exec` attaches again on every call; the first binding counts."""
    from fr.isolation.sessions import attach

    monkeypatch.setenv("FR_SESSIONS_DIR", str(tmp_path / "sessions"))
    save_run_state(tmp_path, _finished(_run_with_attempt_session("gone")))
    _bind(tmp_path, "b", CC_SESSION, "2026-09-21T12:00:00+00:00")

    for _ in range(2):
        attach(tmp_path, "b", CC_SESSION, harness="claude")

    assert _session_of(RUN, tmp_path, CC_SESSION)


@pytest.mark.parametrize("state", ["running", "failed", "blocked"])
@pytest.mark.parametrize("later_archived", [False, True])
def test_an_unfinished_run_stops_at_the_next_run_of_its_branch(
    tmp_path: Path, unpriced_transcript: str, state: str, later_archived: bool
) -> None:
    first = _run_with_attempt_session("gone")
    stuck = {**first.steps, "deliver": StepRecord(state=state)}
    save_run_state(tmp_path, first.model_copy(update={"steps": stuck}))
    later = first.model_copy(update={"run": "r2", "started": "2026-10-01T00:00:00+00:00"})
    _file_as(tmp_path, later, "r2", archived=later_archived)
    _bind(tmp_path, "b", CC_SESSION, "2026-10-01T00:00:01+00:00")

    assert not _session_of(RUN, tmp_path, CC_SESSION)
    if not later_archived:
        assert _session_of("r2", tmp_path, CC_SESSION)


def test_an_old_cursor_beside_the_run_does_not_cost_it_its_sessions(
    tmp_path: Path, unpriced_transcript: str
) -> None:
    save_run_state(tmp_path, _run_with_attempt_session("gone"))
    _, archived = run_paths(tmp_path, "r0")
    archived.parent.mkdir(parents=True, exist_ok=True)
    archived.write_text("run: r0\nbranch: b\nstarted: '2026-01-01T00:00:00+00:00'\nold: 1\n")
    _bind(tmp_path, "b", CC_SESSION, "2026-09-21T12:00:00+00:00")

    assert _session_of(RUN, tmp_path, CC_SESSION)


def test_a_finished_run_with_no_step_times_counts_its_cursor_only(
    tmp_path: Path, unpriced_transcript: str
) -> None:
    save_run_state(tmp_path, _finished(_run_with_attempt_session("gone"), at=None))
    _bind(tmp_path, "b", CC_SESSION, "2026-12-21T12:00:00+00:00")

    assert not _session_of(RUN, tmp_path, CC_SESSION)


def test_carried_figures_stay_out_after_a_later_capture_joined_the_backfill() -> None:
    from fr.run.cost import live_readings

    carried = _entry("a-gone", None, None, step="implement")
    joined = _capture("a", "backfill", carried, _entry("s1", 1.0, 3))
    joined = joined.model_copy(update={"at": ("backfill", "deliver")})
    refreshed = _capture("b", "deliver", _entry("s2", None, 2))
    refreshed = refreshed.model_copy(update={"at": ("deliver", "backfill")})

    found = {e.session for _host, e in live_readings(_file(joined, refreshed))}
    assert "a-gone" not in found and "s2" in found


@pytest.mark.parametrize(
    ("bound", "counted"),
    [("2026-09-21T12:00:00+00:00", False), ("2026-10-01T00:00:01+00:00", True)],
)
def test_a_later_run_never_takes_the_sessions_of_the_one_before(
    tmp_path: Path, unpriced_transcript: str, bound: str, counted: bool
) -> None:
    first = _run_with_attempt_session("gone")
    _file_as(tmp_path, _finished(first), RUN, archived=False)
    later = first.model_copy(update={"run": "r2", "started": "2026-10-01T00:00:00+00:00"})
    save_run_state(tmp_path, later)
    _bind(tmp_path, "b", CC_SESSION, bound)

    assert _session_of("r2", tmp_path, CC_SESSION) is counted


def test_two_runs_started_at_once_count_their_cursors_only(
    tmp_path: Path, unpriced_transcript: str
) -> None:
    first = _run_with_attempt_session("gone")
    save_run_state(tmp_path, first)
    save_run_state(tmp_path, first.model_copy(update={"run": "r2"}))
    _bind(tmp_path, "b", CC_SESSION, first.started)

    assert not _session_of(RUN, tmp_path, CC_SESSION)


@pytest.mark.parametrize("bad", [b"branch: b\n\xff", b"branch: b\nstarted: 2026-13-45\n"])
def test_a_broken_cursor_beside_the_run_never_stops_the_command(
    tmp_path: Path, unpriced_transcript: str, bad: bytes
) -> None:
    save_run_state(tmp_path, _run_with_attempt_session(CC_SESSION))
    _write(usage_path(tmp_path, RUN), _file(_capture("a", "deliver", _unpriced(CC_SESSION))))
    run_paths(tmp_path, "r0")[0].write_bytes(bad)

    for flags in ((), ("--recompute",)):
        result = _invoke_on(tmp_path, "elsewhere", RUN, *flags)
        assert result.exit_code == 0, result.output
        assert f"{CC_SESSION}: no price." in _out(result)
