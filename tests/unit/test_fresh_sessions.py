"""Fresh sessions are spared by the post-merge restart (spec 2026-12-01-restart-fresh-sessions
R1, R2)."""

from __future__ import annotations

import ast
import inspect
from datetime import UTC, datetime, timedelta
from pathlib import Path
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


def test_mixed_restart_spares_old_sessions_of_a_refused_repo_only() -> None:
    from fr.triage.batch_drive import Snapshot
    from fr.triage.fresh_sessions import refused_handles

    held = _judgements([_dispatch(BEFORE)]).batches[0]
    other = held.model_copy(update={"id": "other", "events": [_dispatch(BEFORE, "w1:p2")]})
    snap = Snapshot(
        batches=(held, other),
        stages={"b": "pr-open", "other": "pr-open"},
        queue=(),
        live={},
        repos={"b": REPO, "other": "example-org/other"},
        now=AFTER,
        closeouts=(_marker(BEFORE),),
    )
    assert set(refused_handles(snap, {REPO})) == {"w1:p1", "w1:p6"}


def test_the_drivers_restart_spares_a_release_refused_repos_old_sessions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-tests-r7: the driver itself hands the refused repo's handles to the runner,
    beside the fresh ones; only the other repo's old session may be restarted."""
    from types import SimpleNamespace

    from fr.triage import wave_driver_execute
    from fr.triage.batch_drive import Snapshot
    from fr.triage.wave_driver import WaveDriver
    from fr_dispatch.protocols import RestartSummary

    held = _judgements([_dispatch(BEFORE)]).batches[0]
    other = held.model_copy(update={"id": "other", "events": [_dispatch(BEFORE, "w1:p2")]})
    snap = Snapshot(
        batches=(held, other),
        stages={"b": "pr-open", "other": "pr-open"},
        queue=(),
        live={},
        repos={"b": REPO, "other": "example-org/other"},
        now=AFTER,
    )
    excludes: list[tuple[str, ...]] = []

    class Runner:
        def preflight(self, items: Any) -> None:
            return None

        def restart_idle(self, *, exclude: Any = ()) -> RestartSummary:
            excludes.append(tuple(exclude))
            return RestartSummary(ok=1, skipped=0)

    runner = Runner()
    monkeypatch.setattr(wave_driver_execute, "restart_exclude", lambda *args: ["w9:fresh"])
    driver = SimpleNamespace(
        _restart={"herdr": object()},
        target=Path("."),
        _pass_started=AFTER,
        ports=SimpleNamespace(
            now=lambda: AFTER,
            session_supports=lambda r, capability: True,
            say=lambda line: None,
        ),
        _try_runner=lambda name: runner,
        _report_once=lambda key, line: pytest.fail(line),
        _kept_sessions=lambda snap: [],  # no branch here has a record of landings (R15)
    )
    facts = SimpleNamespace(release_refusals=lambda: {REPO: "retired queue.release: workflow"})
    WaveDriver._restart_sessions(driver, facts, snap)  # type: ignore[arg-type]
    assert excludes == [("w9:fresh", "w1:p1")]


# ---------------------------------------------------------- restart_exclude (R1)


def _exclude(
    monkeypatch: pytest.MonkeyPatch,
    event_at: datetime,
    pass_started: datetime,
    now: datetime,
) -> list[str]:
    import fr.triage.fresh_sessions as mod

    j = _judgements([_dispatch(event_at)])
    monkeypatch.setattr(mod, "load_judgements", lambda path: j)
    return mod.restart_exclude(Path("."), pass_started, now)


def test_a_short_pass_spares_what_started_within_the_grace_before_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started = CUTOFF
    now = started + timedelta(minutes=1)
    # `now - grace` is the earlier cutoff: 5 minutes before the pass is inside the grace
    assert _exclude(monkeypatch, started - timedelta(minutes=5), started, now) == ["w1:p1"]
    assert _exclude(monkeypatch, started - timedelta(minutes=15), started, now) == []


def test_a_long_pass_spares_what_it_started_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    started = CUTOFF
    now = started + timedelta(minutes=20)  # now - grace is 10 minutes after the pass began
    assert _exclude(monkeypatch, started, started, now) == ["w1:p1"]


def test_restart_lines_say_a_lost_name_once() -> None:
    from fr.triage.fresh_sessions import restart_lines

    assert restart_lines(2, 0, [], [("w1:p2", "name still other")]) == [
        "restart: 2 ok, 0 skipped, 0 failed, 1 name(s) not restored",
        "restart: name not restored w1:p2: name still other",
    ]
