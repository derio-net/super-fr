"""Fresh sessions are spared by the post-merge restart (spec 2026-12-01-restart-fresh-sessions
R1, R2)."""

from __future__ import annotations

import ast
import inspect
from datetime import UTC, datetime, timedelta
from typing import Any

import fr.session_age
import pytest
from fr.triage.fresh_sessions import fresh_handles
from fr.triage.model import (
    ArchiveConflictEvent,
    Batch,
    CloseoutEvent,
    CollectedCloseout,
    ConflictEvent,
    DispatchEvent,
    Judgement,
    Judgements,
    Launch,
    ReplacementEvent,
    Tier,
)


def test_the_fresh_session_grace_is_ten_minutes_in_a_non_triage_module() -> None:
    assert fr.session_age.FRESH_SESSION_GRACE == timedelta(minutes=10)
    tree = ast.parse(inspect.getsource(fr.session_age))
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.append(node.module)
    assert not [m for m in imported if m.startswith(("fr.triage", "fr_dispatch"))]


# ------------------------------------------------------------- fresh_handles (R1)

REPO = "derio-net/super-fr"
CUTOFF = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
AFTER = CUTOFF + timedelta(seconds=1)
BEFORE = CUTOFF - timedelta(seconds=1)


def _judgements(events: list[Any] = (), closeouts: list[CollectedCloseout] = ()) -> Judgements:  # type: ignore[assignment]
    batch = Batch(id="b", title="b", ids=["super-fr#1"], events=list(events))
    return Judgements(
        schema=16,
        tiers=[Tier(n=1, title="now")],
        issues={"super-fr#1": Judgement(tier=1)},
        batches=[batch],
        closeouts=list(closeouts),
    )


def _dispatch(at: datetime, handle: str = "w1:p1") -> DispatchEvent:
    return DispatchEvent(kind="dispatch", at=at, runner="herdr", handle=handle, branch="feat/b")


def _closeout(at: datetime, handle: str = "w1:p2") -> CloseoutEvent:
    return CloseoutEvent(kind="closeout", at=at, runner="herdr", handle=handle)


def _conflict(
    at: datetime, delivered: Any = "fresh", handle: str | None = "w1:p3"
) -> ConflictEvent:
    return ConflictEvent(
        kind="conflict", at=at, head="abc", paths=["x"], delivered=delivered, handle=handle
    )


def _archive_conflict(at: datetime, delivered: Any = "fresh") -> ArchiveConflictEvent:
    return ArchiveConflictEvent(
        kind="archive_conflict", at=at, head="abc", pr=7, delivered=delivered, handle="w1:p4"
    )


def _replacement(at: datetime, target_pane: str | None = None, **kw: Any) -> ReplacementEvent:
    fields: dict[str, Any] = {
        "kind": "replacement", "at": at, "attempt": "a1", "result": "success",
        "reason": "model", "old": Launch(), "new": Launch(), "handle": "h-repl",
        "pane": "w1:p5", "name": "batch-b", "branch": "feat/b", "target_pane": target_pane,
    }  # fmt: skip
    fields.update(kw)
    return ReplacementEvent(**fields)


def _marker(at: datetime, handle: str = "w1:p6") -> CollectedCloseout:
    return CollectedCloseout(
        repo=REPO, item=f"{REPO}/run/closeout-1", branch="chore/closeout-1", at=at, handle=handle
    )


@pytest.mark.parametrize(
    ("event", "handle"),
    [
        (_dispatch, "w1:p1"),
        (_closeout, "w1:p2"),
        (_conflict, "w1:p3"),
        (_archive_conflict, "w1:p4"),
        (_replacement, "w1:p5"),
    ],
)
def test_each_batch_event_kind_is_fresh_at_or_after_the_cutoff_only(
    event: Any, handle: str
) -> None:
    assert fresh_handles(_judgements([event(AFTER)]), CUTOFF) == {handle}
    assert fresh_handles(_judgements([event(CUTOFF)]), CUTOFF) == {handle}
    assert fresh_handles(_judgements([event(BEFORE)]), CUTOFF) == frozenset()


def test_a_collected_closeout_marker_is_fresh_at_or_after_the_cutoff_only() -> None:
    assert fresh_handles(_judgements(closeouts=[_marker(AFTER)]), CUTOFF) == {"w1:p6"}
    assert fresh_handles(_judgements(closeouts=[_marker(BEFORE)]), CUTOFF) == frozenset()


@pytest.mark.parametrize("delivered", ["session", "held"])
def test_a_conflict_not_started_fresh_names_no_new_session(delivered: str) -> None:
    held = None if delivered == "held" else "w1:p3"
    assert fresh_handles(_judgements([_conflict(AFTER, delivered, held)]), CUTOFF) == frozenset()
    archive = _archive_conflict(AFTER, delivered)
    assert fresh_handles(_judgements([archive]), CUTOFF) == frozenset()


def test_an_empty_handle_is_never_fresh() -> None:
    j = _judgements([_dispatch(AFTER, handle="")], closeouts=[_marker(AFTER, handle="")])
    assert fresh_handles(j, CUTOFF) == frozenset()


def test_a_recovery_replacement_names_its_target_pane_and_an_in_place_one_its_pane() -> None:
    recovered = _replacement(AFTER, target_pane="w2:p9", recover=True, session="s-1")
    assert fresh_handles(_judgements([recovered]), CUTOFF) == {"w2:p9"}
    assert fresh_handles(_judgements([_replacement(AFTER)]), CUTOFF) == {"w1:p5"}
