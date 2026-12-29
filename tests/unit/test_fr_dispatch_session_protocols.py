"""SessionStatus, SessionInspector and SessionFocuser (spec 2026-10-05 §A)."""

from __future__ import annotations

from typing import Any, get_args

import pytest
from fr_dispatch.protocols import (
    Runner,
    SessionFocuser,
    SessionInspector,
    SessionMessenger,
    SessionObservation,
    SessionObserver,
    SessionStatus,
)


def test_session_status_is_exactly_the_six_values() -> None:
    assert get_args(SessionStatus) == (
        "working",
        "blocked",
        "idle",
        "done",
        "unknown",
        "absent",
    )


class _Inspects:
    def session_statuses(self, items: Any) -> dict[str, str]:
        return {}


class _Focuses:
    def focus(self, item: Any) -> bool:
        return True


class _Neither:
    pass


def test_session_inspector_is_structural() -> None:
    assert isinstance(_Inspects(), SessionInspector)
    assert not isinstance(_Neither(), SessionInspector)
    assert not isinstance(_Focuses(), SessionInspector)


def test_session_focuser_is_structural() -> None:
    assert isinstance(_Focuses(), SessionFocuser)
    assert not isinstance(_Neither(), SessionFocuser)
    assert not isinstance(_Inspects(), SessionFocuser)


def test_neither_is_a_member_of_runner() -> None:
    # `__protocol_attrs__` exists from Python 3.12; without it the check would be vacuous.
    if not hasattr(Runner, "__protocol_attrs__"):
        pytest.skip("typing.Protocol exposes no __protocol_attrs__ before Python 3.12")
    members = set(Runner.__protocol_attrs__)
    assert "dispatch" in members  # the check reads real members
    assert not {"session_statuses", "focus"} & members


class _Messages:
    def message(self, item: Any, text: str) -> None:
        return None


def test_session_messenger_is_structural() -> None:
    """Spec 2026-10-06-verification-strategies §G, R23: an optional protocol."""
    assert isinstance(_Messages(), SessionMessenger)
    assert not isinstance(_Neither(), SessionMessenger)
    assert not isinstance(_Inspects(), SessionMessenger)


def test_session_messenger_is_no_member_of_runner_and_no_capability() -> None:
    from fr_dispatch.capabilities import CAPABILITIES

    assert CAPABILITIES == frozenset({"git", "tests", "scm", "browser", "network", "devcontainer"})
    if not hasattr(Runner, "__protocol_attrs__"):
        pytest.skip("typing.Protocol exposes no __protocol_attrs__ before Python 3.12")
    assert "message" not in set(Runner.__protocol_attrs__)


class _Observes:
    def observe_sessions(self, items: Any) -> dict[str, SessionObservation]:
        return {}


def test_session_observer_is_structural_and_no_member_of_runner() -> None:
    """Spec 2026-12-batch-operator-wait-alerts, What a runner can say: an optional protocol."""
    assert isinstance(_Observes(), SessionObserver)
    assert not isinstance(_Inspects(), SessionObserver)
    if not hasattr(Runner, "__protocol_attrs__"):
        pytest.skip("typing.Protocol exposes no __protocol_attrs__ before Python 3.12")
    assert "observe_sessions" not in set(Runner.__protocol_attrs__)


class _Alerts:
    def alert_orchestrator(self, scope_id: str, text: str) -> Any:
        return None


def test_orchestrator_alerter_is_structural_and_no_member_of_runner() -> None:
    """Spec 2026-12-batch-operator-wait-alerts R11: an optional protocol."""
    from fr_dispatch.protocols import OrchestratorAlerter

    assert isinstance(_Alerts(), OrchestratorAlerter)
    assert not isinstance(_Observes(), OrchestratorAlerter)
    if not hasattr(Runner, "__protocol_attrs__"):
        pytest.skip("typing.Protocol exposes no __protocol_attrs__ before Python 3.12")
    assert "alert_orchestrator" not in set(Runner.__protocol_attrs__)


def test_an_observation_carries_no_text_of_the_session() -> None:
    """R17: the status, the reason, the time, the handle, where to read it, how to reach it
    and background work; no field holds what the session says."""
    from dataclasses import FrozenInstanceError, fields

    assert [f.name for f in fields(SessionObservation)] == [
        "status",
        "reason",
        "changed_at",
        "handle",
        "where",
        "reach",
        "background",
    ]
    seen = SessionObservation(status="idle")
    assert (seen.reason, seen.changed_at, seen.handle, seen.background) == (
        None,
        None,
        None,
        False,
    )
    with pytest.raises(FrozenInstanceError):
        seen.status = "working"  # type: ignore[misc]
