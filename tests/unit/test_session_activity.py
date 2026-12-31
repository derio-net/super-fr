"""Background work behind the Batches page's `waits for background` (spec
2026-11-27-board-session-state R3, §B).

The herdr CLI is faked at its seams; the screens are captures under `tests/fixtures/herdr/restart/`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import fr.cli  # noqa: F401  (the commands import each other; load them in the CLI order)
import pytest
from fr.commands.triage_kanban_cmd import read_sessions
from fr.triage.page_notes import Unread
from fr_dispatch.protocols import SessionInspector, SessionObservation, SessionObserver
from fr_dispatch.testing import run_item
from fr_herdr import runner as herdr_runner
from fr_herdr.runner import HerdrRunner

from tests.unit.test_triage_batch_drive_cmd import REPO, _dispatch_event
from tests.unit.test_triage_kanban_cmd import _Inspector, _loaded, _setup, _use

SCREENS = Path(__file__).resolve().parent.parent / "fixtures" / "herdr" / "restart"


def _screen(name: str) -> str:
    return str(json.loads((SCREENS / name).read_text())["raw"])


# ------------------------------------------------------------------ the protocol


def test_the_classic_runner_inspects_and_observes_its_sessions() -> None:
    assert isinstance(HerdrRunner(), SessionInspector)
    assert isinstance(HerdrRunner(), SessionObserver)  # l-errors-r8, r9


# ------------------------------------------------------------- the herdr runner


class _Herdr:
    def __init__(self, tabs: list[dict[str, Any]], agents: list[dict[str, Any]],
                 screens: dict[str, str]) -> None:  # fmt: skip
        self.tabs, self.agents, self.screens = tabs, agents, screens
        self.reads: list[str] = []

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(herdr_runner, "_list_tabs", lambda: self.tabs)
        monkeypatch.setattr(herdr_runner, "_list_agents", lambda: self.agents)
        monkeypatch.setattr(herdr_runner, "_run_herdr", self)

    def __call__(self, args: list[str], **kwargs: Any) -> dict[str, Any]:
        assert args[:2] == ["pane", "read"], args
        assert "--source" in args and "visible" in args and "--ansi" in args
        self.reads.append(args[2])
        if self.screens[args[2]] == "RAISE":
            raise RuntimeError("pane read failed")
        return {"raw": self.screens[args[2]]}


def _tab(item_id: str, tab: str, status: str) -> dict[str, Any]:
    return {"tab_id": tab, "label": item_id, "agent_status": status, "workspace_id": "w1"}


def _agent(tab: str, pane: str, kind: str = "claude") -> dict[str, Any]:
    return {"agent": kind, "tab_id": tab, "pane_id": pane, "agent_status": "idle"}


def test_an_idle_claude_pane_with_a_shell_is_background_and_nothing_else_is_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    items = [run_item(run_id=r) for r in ("a", "b", "c", "d", "e")]
    ids = [i.id for i in items]
    herdr = _Herdr(
        tabs=[
            _tab(ids[0], "t0", "idle"),  # a shell runs: background
            _tab(ids[1], "t1", "working"),  # never read
            _tab(ids[2], "t2", "idle"),  # opencode: never read
            _tab(ids[3], "t3", "done"),  # only the `← 1 agent` line: not background
            # ids[4] has no tab at all
        ],
        agents=[
            _agent("t0", "p0"),
            _agent("t1", "p1"),
            _agent("t2", "p2", kind="opencode"),
            _agent("t3", "p3"),
        ],
        screens={"p0": _screen("screen-background.json"), "p3": _screen("screen-empty.json")},
    )
    herdr.install(monkeypatch)
    got = HerdrRunner().observe_sessions(items)
    assert {k for k, v in got.items() if isinstance(v, SessionObservation) and v.background} == {
        ids[0]
    }
    assert sorted(herdr.reads) == ["p0", "p3"]


def test_r1_an_idle_pane_showing_the_manage_hint_is_background(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """spec 2026-11-30-herdr-restart-truth R1: the board reads `↓ to manage` too."""
    items = [run_item(run_id="a")]
    herdr = _Herdr(
        tabs=[_tab(items[0].id, "t0", "idle")],
        agents=[_agent("t0", "p0")],
        screens={"p0": _manage_hint_only()},
    )
    herdr.install(monkeypatch)
    assert HerdrRunner().observe_sessions(items) == {
        items[0].id: SessionObservation(status="idle", background=True)
    }


def _manage_hint_only() -> str:
    """screen-manage.json without what the old reading already caught (review p1-r5): no
    `1 shell` segment and no agent panel, only the `↓ to manage` hint on the status line."""
    text = re.sub(r"\x1b\[[0-9;:?]*[A-Za-z]", "", _screen("screen-manage.json"))
    lines = text.replace("1 shell · ", "").split("\n")
    last = max(i for i, line in enumerate(lines) if "↓ to manage" in line)
    bare = "\n".join(lines[: last + 1])
    assert "shell" not in bare.split("❯")[-1] and "◯" not in bare
    return bare


def test_one_unreadable_pane_never_loses_another_items_background_mark(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    items = [run_item(run_id=r) for r in ("a", "b", "c")]
    ids = [i.id for i in items]
    herdr = _Herdr(
        tabs=[_tab(ids[0], "t0", "idle"), _tab(ids[1], "t1", "idle"), _tab(ids[2], "t2", "idle")],
        agents=[
            _agent("t0", "p0"),
            _agent("t1", "p1"),
            {"agent": "claude", "tab_id": "t2", "agent_status": "idle"},  # no pane_id
        ],
        screens={"p0": "RAISE", "p1": _screen("screen-background.json")},
    )
    herdr.install(monkeypatch)
    assert HerdrRunner().observe_sessions(items) == {
        ids[0]: "herdr pane read failed (RuntimeError)",
        ids[1]: SessionObservation(status="idle", background=True),
        ids[2]: SessionObservation(status="idle"),
    }


def test_the_classic_runner_observes_each_status_its_background_and_an_unreadable_pane(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-errors-r8, r9: each status as `session_statuses` gives it, with no reason and no
    time; an idle or done one with its background work; one whose pane cannot be read with
    the cause, hiding no other."""
    items = [run_item(run_id=r) for r in ("a", "b", "c", "d", "e")]
    ids = [i.id for i in items]
    herdr = _Herdr(
        tabs=[_tab(ids[0], "t0", "working"), _tab(ids[1], "t1", "blocked"),
              _tab(ids[2], "t2", "idle"), _tab(ids[3], "t3", "idle"), _tab(ids[4], "t4", "done")],
        agents=[_agent(f"t{n}", f"p{n}") for n in range(5)],
        screens={"p2": _screen("screen-background.json"), "p3": "RAISE",
                 "p4": _screen("screen-empty.json")},
    )  # fmt: skip
    herdr.install(monkeypatch)
    assert HerdrRunner().observe_sessions(items) == {
        ids[0]: SessionObservation(status="working"),
        ids[1]: SessionObservation(status="blocked"),
        ids[2]: SessionObservation(status="idle", background=True),
        ids[3]: "herdr pane read failed (RuntimeError)",
        ids[4]: SessionObservation(status="done"),
    }
    assert sorted(herdr.reads) == ["p2", "p3", "p4"], "a working or blocked tab is never read"


def test_a_failed_agent_listing_leaves_only_the_idle_and_done_sessions_unread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l-errors-r8: a working and a blocked session need no background read."""
    items = [run_item(run_id=r) for r in ("a", "b", "c")]
    ids = [i.id for i in items]
    tabs = [
        _tab(ids[0], "t0", "working"),
        _tab(ids[1], "t1", "blocked"),
        _tab(ids[2], "t2", "idle"),
    ]
    _Herdr(tabs=tabs, agents=[], screens={}).install(monkeypatch)

    def down() -> Any:
        raise RuntimeError("herdr server did not answer")

    monkeypatch.setattr(herdr_runner, "_list_agents", down)
    assert HerdrRunner().observe_sessions(items) == {
        ids[0]: SessionObservation(status="working"),
        ids[1]: SessionObservation(status="blocked"),
        ids[2]: "herdr agent list failed (RuntimeError)",
    }


@pytest.mark.parametrize("answer", [{}, {"result": {}}, {"result": {"agents": "x"}}])
def test_an_agent_list_answer_with_no_list_is_refused(
    monkeypatch: pytest.MonkeyPatch, answer: dict[str, Any]
) -> None:
    """l-errors-r10: read as no agents, it would read no pane and free every idle slot."""
    from fr_herdr._herdr import HerdrError

    monkeypatch.setattr(herdr_runner, "_run_herdr", lambda args, **kw: answer)
    with pytest.raises(HerdrError, match="agent list returned no list"):
        herdr_runner._list_agents()


def test_an_empty_agent_list_is_no_agents(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(herdr_runner, "_run_herdr", lambda args, **kw: {"result": {"agents": []}})
    assert herdr_runner._list_agents() == []


def test_a_failed_tab_listing_is_a_failed_read_of_every_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def down() -> Any:
        raise RuntimeError("herdr server did not answer")

    monkeypatch.setattr(herdr_runner, "_list_tabs", down)
    with pytest.raises(RuntimeError, match="did not answer"):
        HerdrRunner().observe_sessions([run_item(run_id="a")])


# ------------------------------------------------------------------ read_sessions


def _classic(monkeypatch: pytest.MonkeyPatch, status: str, screen: str) -> str:
    """b1 on the classic herdr runner, its tab at *status* and its pane showing *screen*."""
    key = f"{REPO}/run/batch-b1"
    _Herdr(tabs=[_tab(key, "t0", status)], agents=[_agent("t0", "p0")],
           screens={"p0": screen}).install(monkeypatch)  # fmt: skip
    monkeypatch.setattr(HerdrRunner, "preflight", lambda self, items: None)
    _use(monkeypatch, HerdrRunner())
    return key


def test_read_sessions_fills_background_from_the_classic_runner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path, _dispatch_event("b1"))
    key = _classic(monkeypatch, "idle", _screen("screen-background.json"))
    facts, judgements = _loaded(tmp_path)
    assert read_sessions(judgements, facts).background == frozenset({key})


def test_a_blocked_classic_worker_shows_blocked_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path, _dispatch_event("b1"))
    key = _classic(monkeypatch, "blocked", "RAISE")
    facts, judgements = _loaded(tmp_path)
    reads = read_sessions(judgements, facts)
    assert reads.statuses == {key: "blocked"} and reads.notes == () and reads.unread == ()


def test_a_runner_without_the_protocol_reports_no_background(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path, _dispatch_event("b1"))
    _use(monkeypatch, _Inspector())
    facts, judgements = _loaded(tmp_path)
    reads = read_sessions(judgements, facts)
    assert reads.background == frozenset() and reads.notes == ()


def test_an_unreadable_pane_leaves_its_session_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(tmp_path, _dispatch_event("b1"))
    _classic(monkeypatch, "idle", "RAISE")
    facts, judgements = _loaded(tmp_path)
    reads = read_sessions(judgements, facts)
    assert reads.statuses == {} and reads.background == frozenset() and reads.notes == ()
    assert reads.unread == (
        Unread("fake", "could not read the session", ("b1",),
               "herdr pane read failed (RuntimeError)"),
    )  # fmt: skip
