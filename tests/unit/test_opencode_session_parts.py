"""OpenCode's `session_part` table: message items read from part rows.

A current OpenCode store (migration `20261029002625_session_part`) keeps every
new message's items as `session_part` rows and leaves the message's
`data.content` empty. fr 9.1.0 read only `data.content`, so a genuine reviewer
was refused as "names no subagent this session dispatched since the review
opened": the child session was visible, its dispatch was not. These tests pin
that every reader behind `fr.run.opencode_store` — dispatches, the reviewer's
returned text, question rounds, shell windows, usage — reads part rows, keeps
reading older inline messages, and still reads an unreadable part as
unobservable, never as "nothing happened".
"""

from __future__ import annotations

import datetime as _dt
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fr.run import observed
from fr.run.evidence.review import dispatches_since
from fr.run.opencode_store import rows_state

from tests.unit.opencode_parts import add_part_table, to_parts

FIXTURE = Path(__file__).parents[1] / "fixtures" / "opencode" / "two-sessions.db"
T0 = 1792400000000
SINCE = _dt.datetime.fromtimestamp(T0 / 1000, tz=_dt.UTC)
SINCE_ISO = SINCE.isoformat().replace("+00:00", "Z")


def _copy(tmp_path: Path, name: str = "opencode.db") -> Path:
    db = tmp_path / name
    shutil.copy(FIXTURE, db)
    return db


def _view(db: Path, session: str = "ses_v2demo") -> observed.OpenCodeSession:
    view = observed.observed_session(
        {"FR_HARNESS": "opencode", "FR_OPENCODE_DB": str(db), "OPENCODE_SESSION_ID": session}
    )
    assert isinstance(view, observed.OpenCodeSession)
    return view


def _observe_env(monkeypatch: pytest.MonkeyPatch, db: Path, session: str) -> None:
    monkeypatch.setenv("FR_HARNESS", "opencode")
    monkeypatch.setenv("FR_OPENCODE_DB", str(db))
    monkeypatch.setenv("OPENCODE_SESSION_ID", session)


def _sql(db: Path, *statements: tuple[str, tuple[object, ...]]) -> None:
    with closing(sqlite3.connect(db)) as con:
        for sql, params in statements:
            con.execute(sql, params)
        con.commit()


def _summary(view: observed.OpenCodeSession) -> list[tuple[str, str | None, str | None]]:
    dispatches = view.dispatches(SINCE)
    assert dispatches is not None
    return [(d.agent_id, d.agent_type, d.returned) for d in dispatches]


# --- current messages: items in `session_part` ---------------------------------


def test_a_reviewer_dispatched_in_a_current_store_is_seen_by_the_review_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reported defect: the reviewer gate's dispatch walk finds the child
    whose dispatch lives in a part row, and reads what it returned."""
    db = to_parts(_copy(tmp_path))
    _observe_env(monkeypatch, db, "ses_v2demo")
    found = dispatches_since(SINCE_ISO)
    assert found is not None
    assert [(d.agent_id, d.agent_type, d.returned) for d in found] == [
        ("ses_v2child", "general", "child final answer")
    ]
    assert found[0].started == _dt.datetime.fromtimestamp(1792400004100 / 1000, tz=_dt.UTC)


def test_every_observation_reads_part_rows(tmp_path: Path) -> None:
    view = _view(to_parts(_copy(tmp_path)))
    rounds = view.answered_rounds(SINCE)
    assert rounds is not None and len(rounds) == 1
    windows = view.ran_windows(lambda c: c.startswith("echo demo"), SINCE)
    assert windows is not None and len(windows) == 1
    legacy = view.ran_windows(lambda c: c.startswith("ls "), SINCE)
    assert legacy is not None and len(legacy) == 1


def test_parts_are_read_in_ordinal_order(tmp_path: Path) -> None:
    """The child's LAST text part is what it returned, whatever order the rows
    were inserted in."""
    db = to_parts(_copy(tmp_path))
    _sql(
        db,
        (
            "INSERT INTO session_part VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "msg_c1",
                "ses_v2child",
                5,
                "text",
                None,
                T0,
                T0,
                json.dumps({"type": "text", "text": "the review's findings"}),
            ),
        ),  # fmt: skip
        (
            "INSERT INTO session_part VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "msg_c1",
                "ses_v2child",
                3,
                "text",
                None,
                T0,
                T0,
                json.dumps({"type": "text", "text": "an earlier draft"}),
            ),
        ),  # fmt: skip
    )
    assert _summary(_view(db)) == [("ses_v2child", "general", "the review's findings")]


def test_the_parent_and_child_checks_still_hold_on_part_rows(tmp_path: Path) -> None:
    """A dispatch item whose child is not a `session_v2` child of this session
    is not a dispatch of it, read from parts as from inline content."""
    db = to_parts(_copy(tmp_path))
    _sql(db, ("UPDATE session_v2 SET parent_id = 'ses_someone_else' WHERE id = 'ses_v2child'", ()))
    assert _summary(_view(db)) == []


def test_a_dispatch_before_the_review_opened_is_not_counted(tmp_path: Path) -> None:
    view = _view(to_parts(_copy(tmp_path)))
    later = SINCE + _dt.timedelta(hours=1)
    assert view.dispatches(later) == []


# --- older supported records: inline `data.content` -----------------------------


def test_an_inline_session_in_a_store_with_a_part_table_is_still_read(tmp_path: Path) -> None:
    """Messages written before the migration keep inline content and no parts."""
    view = _view(add_part_table(_copy(tmp_path)))
    assert _summary(view) == [("ses_v2child", "general", "child final answer")]


def test_a_parent_on_parts_reads_an_inline_child_and_back(tmp_path: Path) -> None:
    only_parent = _view(to_parts(_copy(tmp_path), ["ses_v2demo"]))
    assert _summary(only_parent) == [("ses_v2child", "general", "child final answer")]
    only_child = _view(to_parts(_copy(tmp_path, "child-only.db"), ["ses_v2child"]))
    assert _summary(only_child) == [("ses_v2child", "general", "child final answer")]


# --- resumed subagents ---------------------------------------------------------


def test_a_resumed_subagent_is_one_dispatch_the_latest_wins(tmp_path: Path) -> None:
    """OpenCode resumes a subagent by calling `subagent` again with its
    session id: a second part naming the same child, one dispatch."""
    db = to_parts(_copy(tmp_path))
    with closing(sqlite3.connect(db)) as con:
        (raw,) = con.execute(
            "SELECT data FROM session_part WHERE type = 'tool' "
            "AND json_extract(data, '$.name') = 'subagent'"
        ).fetchone()
    resumed = json.loads(raw)
    resumed["id"] = "call_resume"
    resumed["state"]["input"] = {"agent": "fr-spec-reviewer", "prompt": "look again"}
    resumed["time"] = {"created": T0 + 9000, "ran": T0 + 9100, "completed": T0 + 9200}
    _sql(
        db,
        (
            "INSERT INTO session_part VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "msg_a2",
                "ses_v2demo",
                9,
                "tool",
                "call_resume",
                T0 + 9000,
                T0 + 9200,
                json.dumps(resumed),
            ),
        ),  # fmt: skip
    )
    dispatches = _view(db).dispatches(SINCE)
    assert dispatches is not None and len(dispatches) == 1
    assert dispatches[0].agent_type == "fr-spec-reviewer"
    assert dispatches[0].started == _dt.datetime.fromtimestamp((T0 + 9100) / 1000, tz=_dt.UTC)


# --- missing or unreadable evidence --------------------------------------------


def test_an_unparseable_part_row_makes_the_session_unobservable(tmp_path: Path) -> None:
    """p4-r2 for parts: a part that does not parse could be the dispatch."""
    db = to_parts(_copy(tmp_path))
    _sql(db, ("UPDATE session_part SET data = '{not json' WHERE message_id = 'msg_a1'", ()))
    view = _view(db)
    assert view.dispatches(SINCE) is None
    assert view.answered_rounds(SINCE) is None
    assert rows_state(db, "ses_v2demo") == "partial"
    assert rows_state(to_parts(_copy(tmp_path, "healthy.db")), "ses_v2demo") == "ok"


def test_a_part_table_fr_cannot_query_is_unobservable_not_empty(tmp_path: Path) -> None:
    db = to_parts(_copy(tmp_path))
    _sql(
        db,
        ("ALTER TABLE session_part RENAME COLUMN ordinal TO position", ()),
    )
    view = _view(db)
    assert view.dispatches(SINCE) is None
    assert rows_state(db, "ses_v2demo") == "unreadable"


def test_a_session_with_no_dispatch_is_read_as_none_dispatched(tmp_path: Path) -> None:
    db = to_parts(_copy(tmp_path))
    _sql(
        db,
        (
            "DELETE FROM session_part WHERE type = 'tool' "
            "AND json_extract(data, '$.name') = 'subagent'",
            (),
        ),
    )
    assert _view(db).dispatches(SINCE) == []


# --- the usage reader shares the adapter ---------------------------------------


def test_usage_reads_tool_calls_and_briefs_from_part_rows(tmp_path: Path) -> None:
    from fr.usage.readers import opencode

    inline = opencode.read(FIXTURE, "ses_v2demo")
    current = opencode.read(to_parts(_copy(tmp_path)), "ses_v2demo")
    assert current.unavailable is None
    assert current.cost == inline.cost
    assert current.briefs == inline.briefs and current.briefs
    calls = [[c.name for c in m.tool_calls] for m in current.messages]
    assert calls == [[c.name for c in m.tool_calls] for m in inline.messages]
    assert ["skill", "question", "shell", "subagent"] in calls


def test_usage_refuses_a_session_with_an_unparseable_part(tmp_path: Path) -> None:
    from fr.usage.readers import opencode

    db = to_parts(_copy(tmp_path))
    _sql(db, ("UPDATE session_part SET data = 'nope' WHERE message_id = 'msg_a1'", ()))
    record = opencode.read(db, "ses_v2demo")
    assert record.unavailable is not None and "msg_a1" in record.unavailable
