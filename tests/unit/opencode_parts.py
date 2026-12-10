"""Move a test store's message items into OpenCode's `session_part` table, in place.

OpenCode's migration `20261029002625_session_part` added `session_part`: from it
on, a message's `reasoning`/`text`/`tool` items are one row each, ordered by
`ordinal`, and the message row's `data.content` is `[]`. Messages written before
it keep their items inline and have no part rows; no message holds both.
Measured 2026-12-09 on a read-only open of a live OpenCode 2.4.4 store (54
messages, 133 parts, every part's `data` the very object the old `content` list
held, every message's `time_updated` at or after its parts'). The DDL below is
that store's `.schema session_part`, verbatim.

`to_parts(db, sessions)` does that fold for `sessions` (every session when
`None`), so a test can hold a current session beside an older one.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from pathlib import Path

SESSION_PART_DDL = """CREATE TABLE IF NOT EXISTS `session_part` (
          `message_id` text NOT NULL,
          `session_id` text NOT NULL,
          `ordinal` integer NOT NULL,
          `type` text NOT NULL,
          `call_id` text,
          `time_created` integer NOT NULL,
          `time_updated` integer NOT NULL,
          `data` text NOT NULL,
          CONSTRAINT `session_part_pk` PRIMARY KEY(`message_id`, `ordinal`)
        )"""


def add_part_table(db: Path) -> Path:
    """`db` with an empty `session_part` table: a current store whose sessions
    all predate the migration."""
    with closing(sqlite3.connect(db)) as con:
        con.execute(SESSION_PART_DDL)
        con.commit()
    return db


def to_parts(db: Path, sessions: Iterable[str] | None = None) -> Path:
    """Move `sessions`' inline `data.content` items into `session_part` rows."""
    wanted = None if sessions is None else set(sessions)
    with closing(sqlite3.connect(db)) as con:
        con.execute(SESSION_PART_DDL)
        rows = con.execute(
            "SELECT id, session_id, time_created, time_updated, data FROM session_message"
        ).fetchall()
        for mid, sid, created, updated, raw in rows:
            if wanted is not None and sid not in wanted:
                continue
            data = json.loads(raw)
            items = data.get("content") or []
            for ordinal, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                times = item.get("time") if isinstance(item.get("time"), dict) else {}
                con.execute(
                    "INSERT INTO session_part VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        mid,
                        sid,
                        ordinal,
                        item.get("type", "tool"),
                        item.get("id") if item.get("type") == "tool" else None,
                        times.get("created", created),
                        times.get("completed", updated),
                        json.dumps(item),
                    ),
                )
            data["content"] = []
            con.execute("UPDATE session_message SET data = ? WHERE id = ?", (json.dumps(data), mid))
        con.commit()
    return db
