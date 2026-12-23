"""Where one decision reads its inputs: a checkout, or one published commit of each branch."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fr.run import steps, tickets
from fr.run.model import load_run_state
from fr.run.ticket_source import checkout

from tests.unit.shipped_env import defaults_root
from tests.unit.test_run_cli import (
    _brief_of,
    _invoke,
    _repo,
    _walk_grouped_with_plan,
    _write_shape,
)
from tests.unit.test_solo_tickets import start

GROUPED = """workflow: grouped
schema: 2
unit: run
steps:
  - {id: plan, kind: agent, station: architect, skill: plan, emits: [plan]}
  - {id: edit, kind: agent, station: developer, skill: edit, for_each: phase, needs: [plan]}
"""


def _shape_env(monkeypatch: pytest.MonkeyPatch, shipped: Path) -> None:
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(defaults_root(shipped, "workflows")))


def _only_the_source(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every module's own binding of `layout_for` refuses: a decision over a source whose
    layout is handed in must never build a second one."""
    from fr.artifacts import layout as layout_module

    original = layout_module.layout_for

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("a layout other than the source's was read")

    for module in list(sys.modules.values()):
        if getattr(module, "layout_for", None) is original:
            monkeypatch.setattr(module, "layout_for", refuse)


def _decide(root: Path, run: str, monkeypatch: pytest.MonkeyPatch) -> dict:
    source = checkout(root)
    state = load_run_state(root, run, read_only=True)
    shape = steps.resolve_manifest_for_state(root, state)
    with monkeypatch.context() as patch:
        _only_the_source(patch)
        return tickets.decide(source, state, shape).terms


def test_the_decision_over_a_checkout_is_the_projected_unit(tmp_path: Path, monkeypatch) -> None:
    root, shipped, _ = start(tmp_path)
    _shape_env(monkeypatch, shipped)
    terms = _decide(root, "r", monkeypatch)
    unit = tickets.project(checkout(root), "r")
    assert terms["action"] == "driver" and terms["step"] == "edit"
    assert {k: tickets.public(v) for k, v in terms.items()} == {k: unit[k] for k in terms}


def test_an_issued_ticket_is_verified_through_the_source(tmp_path: Path, monkeypatch) -> None:
    root, shipped, run = start(tmp_path)
    _shape_env(monkeypatch, shipped)
    issued = _brief_of(run("run", "advance", "r").output)["unit"]
    terms = _decide(root, "r", monkeypatch)
    assert terms["ticket"] == issued["ticket"] and terms["wake"] == "return or abandon"
    assert not [b for b in terms["blockers"] if "cursor" in b]


def test_a_phase_member_reads_its_plan_through_the_source(tmp_path: Path, monkeypatch) -> None:
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "grouped", GROUPED)
    _walk_grouped_with_plan(root, shipped)
    _shape_env(monkeypatch, shipped)
    terms = _decide(root, "r1", monkeypatch)
    assert terms["item"] == "phase/1" and not terms["blockers"]
    issued = _brief_of(_invoke(root, shipped, ["run", "advance", "r1"]).output)["unit"]
    held = _decide(root, "r1", monkeypatch)
    assert held["ticket"] == issued["ticket"] and held["item"] == "phase/1"
