"""The omp usage reader, its classifier names and its source lookup (spec
2026-12-15-omp-harness R15; Test Plan 10), over omp 19.6.1's CAPTURED session files
(`tests/fixtures/omp/sessions/`, laid out by `tests.unit.omp_fixture`).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fr.cli import app
from fr.usage import sources
from fr.usage.classify import canonical_tool, classify
from fr.usage.model import UsageRecord
from fr.usage.readers import READERS, UsageReader, omp
from typer.testing import CliRunner

from tests.unit.omp_fixture import AGENT, FIXTURES, MAIN_ID, SUB_ID, lay_out


def _dollars(name: str) -> float:
    """Every `cost.total` of a captured file, summed independently of the reader: the
    assistant messages' and the `model_usage` side calls'."""
    total = 0.0
    for line in (FIXTURES / name).read_text().splitlines():
        record = json.loads(line)
        usage = (record.get("message") or {}).get("usage") or record.get("usage")
        if isinstance(usage, dict) and isinstance(usage.get("cost"), dict):
            total += usage["cost"]["total"]
    return total


def test_omp_has_a_reader_behind_the_one_protocol() -> None:
    assert "omp" in READERS
    assert isinstance(READERS["omp"], UsageReader)


def test_the_reader_sums_the_harnesss_own_dollars_side_calls_and_subagents_included(
    tmp_path: Path,
) -> None:
    layout = lay_out(tmp_path)

    record = omp.read(layout.main, MAIN_ID)

    assert record.unavailable is None
    assert (record.harness, record.session, record.role) == ("omp", MAIN_ID, "main")
    assert record.cost.source == "exact"
    expected = _dollars("main.jsonl") + _dollars("subagent.jsonl")
    assert record.cost.usd == pytest.approx(expected)
    assert sum(record.cost.by_model.values()) == pytest.approx(expected)
    assert set(record.cost.by_model) == {m.model for m in record.messages}


def test_the_model_usage_side_call_is_a_message_of_its_session(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    record = omp.read(layout.main, MAIN_ID)

    # main: 4 assistant messages; subagent: 2 assistant messages + 1 `model_usage` (judge)
    mains = [m for m in record.messages if m.agent == "main"]
    subs = [m for m in record.messages if m.agent != "main"]
    assert len(mains) == 4
    assert len(subs) == 3
    assert {m.agent_id for m in subs} == {AGENT}


def test_a_messages_tokens_are_omps_usage_split_by_the_cache_ttl(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    first = omp.read(layout.main, MAIN_ID).messages[0]

    # the first main assistant message: input 10, output 189, cacheRead 12660,
    # cacheWrite 830 of which ephemeral1h 830 (cttl)
    assert first.tokens.input == 10
    assert first.tokens.output == 189
    assert first.tokens.cache_read == 12660
    assert first.tokens.cache_write_1h + first.tokens.cache_write_5m == 830
    assert first.model == "claude-haiku-4-5"
    assert [(c.name, c.target) for c in first.tool_calls] == [
        ("bash", "export FR_REWRITE=1; echo MAIN_SID=$PI_SESSION_ID")
    ]


def test_a_bash_target_is_the_command_without_the_pin_prefix(tmp_path: Path) -> None:
    def pinned(records: list[dict]) -> None:
        from tests.unit.omp_fixture import tool_calls

        for call in tool_calls(records, "bash"):
            call["arguments"]["command"] = "export FR_HARNESS_FR='/x' FR_HARNESS=omp; git status"

    layout = lay_out(tmp_path, edit_main=pinned)

    first = omp.read(layout.main, MAIN_ID).messages[0]

    assert first.tool_calls[0].target == "git status"


def test_the_dispatch_brief_is_measured_under_the_childs_agent_id(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    record = omp.read(layout.main, MAIN_ID)

    assert list(record.briefs) == [AGENT]
    assert record.briefs[AGENT] > 100


def test_a_missing_file_is_unavailable_never_zeros(tmp_path: Path) -> None:
    record = omp.read(tmp_path / "gone.jsonl", "s1")

    assert isinstance(record, UsageRecord)
    assert record.unavailable
    assert record.messages == ()
    assert record.cost.usd is None


def test_an_unreadable_file_is_unavailable(tmp_path: Path) -> None:
    broken = tmp_path / "x.jsonl"
    broken.write_text("not a session\n")

    assert omp.read(broken, "s1").unavailable


def test_an_unreadable_subagent_file_makes_the_session_unavailable(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)
    layout.sub.write_text("garbage\n")

    assert omp.read(layout.main, MAIN_ID).unavailable


def test_a_rejected_parent_path_cannot_attribute_usage_to_a_dispatch(tmp_path: Path) -> None:
    def corrupt_parent(records: list[dict]) -> None:
        header = next(r for r in records if r.get("type") == "session")
        header["parentSession"] += "\0other"

    layout = lay_out(tmp_path, edit_sub=corrupt_parent)
    record = omp.read(layout.main, MAIN_ID)

    assert record.cost.source == "none"
    assert record.messages and all(m.agent == "main" for m in record.messages)
    assert any(m.tokens.output for m in record.messages)


def test_a_session_with_no_cost_anywhere_has_no_dollar_figure(tmp_path: Path) -> None:
    def strip(records: list[dict]) -> None:
        for record in records:
            usage = (record.get("message") or {}).get("usage") or record.get("usage")
            if isinstance(usage, dict):
                usage.pop("cost", None)

    layout = lay_out(tmp_path, edit_main=strip, edit_sub=strip)

    record = omp.read(layout.main, MAIN_ID)

    assert record.unavailable is None
    assert record.cost.usd is None and record.cost.source == "none"
    assert record.messages


# --- classify ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "canonical"),
    [
        ("bash", "Bash"),
        ("read", "Read"),
        ("edit", "Edit"),
        ("write", "Write"),
        ("ast_edit", "Edit"),
        ("grep", "Grep"),
        ("find", "Glob"),
        ("glob", "Glob"),
        ("task", "Agent"),
        ("wait", "Agent"),
        ("todo", "TodoWrite"),
        ("ask", "AskUserQuestion"),
    ],
)
def test_omps_tool_names_classify_onto_the_shared_vocabulary(name: str, canonical: str) -> None:
    assert canonical_tool(name) == canonical


def test_an_omp_edit_of_the_code_is_implementation() -> None:
    assert classify("edit", "packages/fr/src/fr/x.py").activity == "implementation"
    assert classify("task", "").activity == "other"


# --- the source of a session -------------------------------------------------------


def test_the_source_of_an_omp_session_is_found_by_id(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    assert sources.source_of("omp", MAIN_ID, layout.env()) == layout.main
    assert sources.source_of("omp", "nope", layout.env()) is None


def test_read_session_reads_omp_and_reports_a_missing_one(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)

    live = sources.read_session("omp", MAIN_ID, layout.env())
    gone = sources.read_session("omp", "nope", layout.env())

    assert live.unavailable is None and live.cost.usd
    assert gone.unavailable and gone.harness == "omp"


def test_a_cursor_attempt_naming_omp_is_read_as_omp() -> None:
    node = {"attempts": [{"harness": "omp", "session": SUB_ID}]}

    assert list(sources.sessions_of(node)) == [("omp", SUB_ID)]


def test_capture_maps_an_omp_binding_to_the_omp_reader() -> None:
    from fr.usage.capture import _BINDING_TO_HARNESS

    assert _BINDING_TO_HARNESS["omp"] == "omp"


def test_fr_usage_report_shows_the_captured_sessions_dollars(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layout = lay_out(tmp_path)
    monkeypatch.setenv("FR_OMP_SESSIONS_DIR", str(layout.root))
    monkeypatch.setenv("FR_USAGE_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()

    collected = runner.invoke(app, ["usage", "collect", "--harness", "omp", "--session", MAIN_ID])
    report = runner.invoke(
        app, ["usage", "report", "--harness", "omp", "--session", MAIN_ID, "--format", "table"]
    )

    assert collected.exit_code == 0, collected.output
    assert report.exit_code == 0, report.output
    total = _dollars("main.jsonl") + _dollars("subagent.jsonl")
    assert f"{total:.2f}" in report.output or f"{total:.3f}" in report.output
    assert os.path.exists(tmp_path / "cache" / "omp" / f"{MAIN_ID}.json")


# --- review round p4-r3: exact only when every call and every subagent is priced ----------


def _unprice_one(records: list[dict]) -> None:
    for record in records:
        usage = (record.get("message") or {}).get("usage")
        if isinstance(usage, dict) and "cost" in usage:
            del usage["cost"]
            return


def test_p4_r3_an_unpriced_main_call_leaves_the_dollars_unknown_not_exact(tmp_path: Path) -> None:
    layout = lay_out(tmp_path, edit_main=_unprice_one)

    record = omp.read(layout.main, MAIN_ID)

    assert record.cost.source == "none" and record.cost.usd is None
    assert record.messages  # the tokens are still real


def test_p4_r3_an_unpriced_subagent_call_leaves_the_dollars_unknown_not_exact(
    tmp_path: Path,
) -> None:
    layout = lay_out(tmp_path, edit_sub=_unprice_one)

    record = omp.read(layout.main, MAIN_ID)

    assert record.cost.source == "none" and record.cost.usd is None


def test_p4_r3_a_transcript_below_the_subagents_is_walked_and_priced(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)
    nested = layout.sub.with_suffix("") / "Grandchild.jsonl"
    nested.parent.mkdir()
    lines = (FIXTURES / "subagent.jsonl").read_text().splitlines()
    nested.write_text("\n".join(lines) + "\n")

    record = omp.read(layout.main, MAIN_ID)

    assert record.cost.source == "exact"
    assert any(m.agent_id == "Grandchild" for m in record.messages)


def test_p4_r3_a_transcript_the_walk_cannot_reach_makes_the_total_non_exact(
    tmp_path: Path,
) -> None:
    layout = lay_out(tmp_path)
    stray = layout.sub.with_suffix("") / "deeper" / "x" / "y.jsonl"
    stray.parent.mkdir(parents=True)
    stray.write_text((FIXTURES / "subagent.jsonl").read_text())

    record = omp.read(layout.main, MAIN_ID)

    assert record.cost.source == "none" and record.cost.usd is None


def test_p4_r3_a_dispatched_child_with_no_file_makes_the_total_non_exact(tmp_path: Path) -> None:
    layout = lay_out(tmp_path)
    layout.sub.unlink()

    record = omp.read(layout.main, MAIN_ID)

    assert record.cost.source == "none" and record.cost.usd is None
