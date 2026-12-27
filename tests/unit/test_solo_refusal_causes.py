"""A refusal over a solo ticket names its cause (l-errors-r11, l-errors-r13): the unreadable
cursors and the open planning tickets, which of the three spec checks failed and what moved,
and an input that could not be read is said as unreadable, never as changed."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.run import liveness, plan_table, returns, running, steps, tickets, units
from fr.run.adopt import AdoptError
from fr.run.model import RunStateError
from fr.run.ticket_inputs import Drift, Inputs, digest

MOVED = Drift((), False, False, ("spec (aaaaaaaaaaaa -> bbbbbbbbbbbb)",))
UNREADABLE = Drift(("spec: missing input",), False, False, ("spec (aaaaaaaaaaaa -> none)",))


def _planning(monkeypatch: pytest.MonkeyPatch, runs: list[str]) -> None:
    states = [SimpleNamespace(run=name, cursor="plan") for name in runs]
    monkeypatch.setattr(running, "runs_on_branch", lambda root: (states, []))
    monkeypatch.setattr(
        liveness,
        "open_attempts",
        lambda run: [("plan", f"step/plan-{run.run}", SimpleNamespace(ticket=_Ticket()))],
    )


class _Ticket(SimpleNamespace):
    inputs = {"spec": "spec:s"}
    revision = "v1"


def test_unreadable_cursors_are_named_with_their_cause(tmp_path, monkeypatch) -> None:
    bad = tmp_path / "runs" / "r.yaml"
    monkeypatch.setattr(
        running, "runs_on_branch", lambda root: ([], [(bad, "RunStateError: not YAML")])
    )
    with pytest.raises(RunStateError) as refused:
        plan_table.before_create(tmp_path, Path("spec.md"), "t", "v1")
    assert f"{bad} (RunStateError: not YAML)" in str(refused.value)


def test_the_open_planning_tickets_are_counted_and_named(tmp_path, monkeypatch) -> None:
    _planning(monkeypatch, ["r1", "r2"])
    with pytest.raises(RunStateError) as refused:
        plan_table.before_create(tmp_path, Path("spec.md"), "t", "v1")
    assert "found 2: r1 step/plan-r1, r2 step/plan-r2" in str(refused.value)


def _decided(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, files: dict[str, Any],
             stale: bool = False) -> None:  # fmt: skip
    _planning(monkeypatch, ["r1"])
    monkeypatch.setattr(returns, "current", lambda *a: _Ticket())
    monkeypatch.setattr(returns, "require_revision", lambda *a: None)
    monkeypatch.setattr(steps, "resolve_manifest_for_state", lambda *a: None)
    decision = SimpleNamespace(
        stale=stale,
        terms={"blockers": ["changed inputs"]},
        inputs=SimpleNamespace(files=files, drift=lambda ticket: MOVED),
    )
    monkeypatch.setattr(tickets, "decide", lambda *a: decision)


def test_each_spec_check_says_which_one_failed(tmp_path, monkeypatch) -> None:
    issued, other = tmp_path / "issued.md", tmp_path / "other.md"
    issued.write_text("x")
    other.write_text("y")
    _decided(tmp_path, monkeypatch, files={})
    with pytest.raises(RunStateError, match="planning ticket step/plan-r1 was issued no spec"):
        plan_table.before_create(tmp_path, Path("other.md"), "t", "v1")
    spec = SimpleNamespace(path=issued, name="issued")
    _decided(tmp_path, monkeypatch, files={"spec": spec})
    with pytest.raises(RunStateError, match=r"other\.md is not the spec .* \(issued\)"):
        plan_table.before_create(tmp_path, Path("other.md"), "t", "v1")
    _decided(tmp_path, monkeypatch, files={"spec": spec}, stale=True)
    with pytest.raises(RunStateError) as refused:
        plan_table.before_create(tmp_path, Path("issued.md"), "t", "v1")
    why = str(refused.value)
    assert "is stale (changed inputs; moved: spec (aaaaaaaaaaaa -> bbbbbbbbbbbb))" in why, why
    assert tickets.WAKE_RESTORE in why


@pytest.mark.parametrize(
    ("drift", "said"),
    [
        (MOVED, "inputs changed before claim (moved: spec (aaaaaaaaaaaa -> bbbbbbbbbbbb))"),
        (UNREADABLE, "inputs cannot be read before claim (unreadable: spec: missing input"),
    ],
)
def test_a_transition_says_what_moved_or_could_not_be_read(monkeypatch, drift, said) -> None:
    ticket = SimpleNamespace(revision="v1")
    monkeypatch.setattr(returns, "current", lambda *a: ticket)
    monkeypatch.setattr(steps, "resolve_manifest_for_state", lambda *a: None)
    decision = SimpleNamespace(key="k", inputs=SimpleNamespace(drift=lambda t: drift))
    monkeypatch.setattr(tickets, "decide", lambda *a: decision)
    state = SimpleNamespace(cursor="edit")
    with pytest.raises(RunStateError) as refused:
        returns.transition(Path("."), state, "k", None, token="t", predecessor="v1",  # type: ignore[arg-type]
                           event="claim", results={})  # fmt: skip
    assert said in str(refused.value)


@pytest.mark.parametrize(
    ("problems", "revisions", "said"),
    [
        (("spec: missing input",), {}, "inputs cannot be read (spec: missing input)"),
        ((), {"spec": "b" * 64}, "inputs changed (spec (aaaaaaaaaaaa -> bbbbbbbbbbbb))"),
    ],
)
def test_supersession_says_what_moved_or_could_not_be_read(
    monkeypatch, problems, revisions, said
) -> None:
    ticket = SimpleNamespace(
        contract=digest({}), expected_inputs={"spec": "a" * 64}, results=None,
        station="writer", effect="agent",
    )  # fmt: skip
    attempt = SimpleNamespace(ticket=ticket, outcome="done", returned="now")
    monkeypatch.setattr(tickets, "execution", lambda shape: {})
    monkeypatch.setattr(units, "unit_keys", lambda step: ["step/edit"])
    monkeypatch.setattr(units, "attempts", lambda step, key: [attempt])
    monkeypatch.setattr(
        tickets,
        "collect",
        lambda *a: Inputs(None, "r", "f", "h", "t", revisions, {}, problems),  # type: ignore[arg-type]
    )
    state = SimpleNamespace(steps={"edit": object()})
    with pytest.raises(AdoptError) as refused:
        tickets.check_supersession(Path("."), state, None)  # type: ignore[arg-type]
    assert said in str(refused.value)
