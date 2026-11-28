"""The wave driver's ports (spec 2026-11-28-arch-triage-ports R1, R10)."""

from __future__ import annotations

import dataclasses
from contextlib import nullcontext
from dataclasses import fields
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fr.triage.batch_drive import Pass, Summary
from fr.triage.batch_drive_types import Action
from fr.triage.claim_sync import ClaimEnv
from fr.triage.model import Facts, Judgements, Scope, load_facts, load_judgements
from fr.triage.scope_config import ScopeConfig, scope_id
from fr.triage.wave_driver_ports import DriverPorts

from tests.unit.test_triage_batch_drive_cmd import NOW, REPO, World, _state
from tests.unit.triage_driver_helpers import make_driver


def test_driver_ports_is_a_frozen_dataclass() -> None:
    assert dataclasses.is_dataclass(DriverPorts)
    assert DriverPorts.__dataclass_params__.frozen  # type: ignore[attr-defined]


# ------------------------------------------------------------ R10: a pass on fake ports


class FakePorts:
    """Every port a fake: each call is recorded as (field, args); the ones a pass needs an
    answer from are given one. No `monkeypatch` anywhere: what the pass reaches it reaches
    through these, or it reaches the real command layer (and the forge) and fails."""

    def __init__(self, target: Path, world: World, plan: Pass) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.said: list[str] = []
        self.printed: list[str] = []
        self.target, self.world, self.plan = target, world, plan

    def _record(self, name: str, result: Any = None) -> Any:
        def call(*args: Any, **kwargs: Any) -> Any:
            self.calls.append((name, args))
            return result(*args, **kwargs) if callable(result) else result

        return call

    def _state(self, *_: Any, **__: Any) -> tuple[Path, Facts, Judgements]:
        facts = load_facts(self.target / "facts.json")
        return self.target, facts, load_judgements(self.target / "judgements.yaml")

    def build(self) -> DriverPorts:
        answers: dict[str, Any] = {
            "make_client": lambda url: self.world,
            "now": lambda: NOW,
            "now_after": lambda batch: NOW,
            "recollect": lambda *a, **k: {},
            "load_state": self._state,
            "drive_pass": lambda snap: self.plan,
            "claim_env": lambda target, facts: ClaimEnv(
                me=scope_id(facts.scope),
                config=ScopeConfig(),
                facts=facts,
                client_for=lambda repo: self.world,
            ),
            "act_loose": lambda driver, action, facts, n: ("acted on the loose PR", True, n),
            "loose_ledgers": lambda *a: (),
            "write_board": lambda *a, **k: (self.target / "batches.html", 0),
            "write_backlog": lambda *a, **k: SimpleNamespace(snapshot=None),
            "write_history": lambda *a, **k: SimpleNamespace(snapshot=None),
            "say": lambda line: self.said.append(line),
            "emit": lambda kind, line: self.said.append(f"{kind} {line}"),
            "err_console": lambda *a, **k: self.printed.append(" ".join(map(str, a))),
            "one_line": str,
            "session_supports": lambda session, kind: False,
            "capture_console": nullcontext,
        }
        return DriverPorts(
            **{f.name: self._record(f.name, answers.get(f.name)) for f in fields(DriverPorts)}
        )

    def names(self) -> list[str]:
        return [name for name, _ in self.calls]


def test_a_pass_reads_plans_and_acts_through_explicit_ports_alone(tmp_path: Path) -> None:
    world = World()
    world.issues = {1: "open"}
    state = _state(tmp_path, world)
    loose = Action(kind="awaiting-live", batch="", detail="a PR outside every batch", pr=7,
                   repo=REPO)  # fmt: skip
    plan = Pass(actions=(loose,), summary=Summary(in_flight=0, merged=0, pending=0, closing=0))
    fake = FakePorts(state, world, plan)
    driver = make_driver(
        Scope(kind="repo", target=REPO), state, named=None, checkouts={}, max_inflight=1,
        yes=True, ports=fake.build(),
    )  # fmt: skip
    acted, summary, stuck = driver.run_pass()
    names = fake.names()
    # the read, the plan and the act, in that order, all through the ports
    assert names.index("recollect") < names.index("load_state") < names.index("drive_pass")
    assert names.index("drive_pass") < names.index("act_loose")
    (snap,) = [args[0] for name, args in fake.calls if name == "drive_pass"]
    assert snap.now == NOW
    assert acted and summary == plan.summary and stuck == []
    assert any("acted on the loose PR" in line for line in fake.said), fake.said
    assert any(line.startswith("pass ") for line in fake.said), fake.said


# ------------------------------------------------- R2: every wired name exists on the module


def _wired_paths() -> list[tuple[str, tuple[str, ...]]]:
    """Each `_late(...)` and `_page(...)` call in `command_ports()`, read from its source:
    the port's field name and the attribute path it looks up at call time."""
    import ast
    import inspect

    from fr.commands import triage_batch_cmd

    tree = ast.parse(inspect.getsource(triage_batch_cmd.command_ports))
    wired: list[tuple[str, tuple[str, ...]]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.keyword) or not isinstance(node.value, ast.Call):
            continue
        call = node.value
        if isinstance(call.func, ast.Name) and call.func.id in {"_late", "_page"}:
            path = tuple(a.value for a in call.args if isinstance(a, ast.Constant))
            wired.append((f"{call.func.id}:{node.arg}", path))
    return wired


def test_every_name_command_ports_wires_resolves_on_its_module() -> None:
    """A port looks its name up only when the pass calls it, so a name the command module
    stopped importing (ruff deletes an import nothing in the module names) would fail
    mid-pass, not at build. This resolves every wired path now (review p1-r3)."""
    import importlib

    from fr.commands import triage_batch_cmd

    wired = _wired_paths()
    assert {field for field, _ in wired} >= {
        "_late:make_client",
        "_late:say",
        "_page:write_origins",
    }
    missing: list[str] = []
    for field, path in wired:
        kind = field.split(":")[0]
        target: Any = (
            importlib.import_module(f"fr.commands.{path[0]}")
            if kind == "_page"
            else triage_batch_cmd
        )
        for name in path[1:] if kind == "_page" else path:
            if not hasattr(target, name):
                missing.append(f"{field} -> {'.'.join(path)}")
                break
            target = getattr(target, name)
        else:
            if not callable(target):
                missing.append(f"{field} -> {'.'.join(path)} is not callable")
    assert not missing, missing


def test_the_wiring_check_reports_a_name_the_module_lacks(monkeypatch: Any) -> None:
    from fr.commands import triage_batch_cmd

    monkeypatch.delattr(triage_batch_cmd, "_say")
    try:
        test_every_name_command_ports_wires_resolves_on_its_module()
    except AssertionError as exc:
        assert "_late:say -> _say" in str(exc)
    else:  # pragma: no cover - the check must fail
        raise AssertionError("a missing wired name went unreported")


# ---------------------------------------- a refusal through ports.fail names its refuser


def test_a_refusal_through_command_ports_names_the_moved_helper_not_the_port() -> None:
    """p5-r1: `ports.fail` is the command module's port forwarder, so the frame that raised
    the Exit is the forwarder's; the cause must name the moved helper that refused."""
    from fr.commands import triage_batch_cmd
    from fr.triage.batch_preflight import _find
    from fr.triage.drive_errors import DriverRefusal, classify

    try:
        _find(triage_batch_cmd.command_ports(), [], "gone")
    except BaseException as exc:  # noqa: BLE001 - the point
        out = classify(exc)
    else:
        raise AssertionError("did not refuse")
    assert isinstance(out, DriverRefusal)
    assert out.cause == "exit:_find"


def test_every_command_port_forwarder_is_a_fail_helper() -> None:
    """Renaming the forwarder without `FAIL_HELPERS` would record `exit:<forwarder>` again."""
    from fr.commands import triage_batch_cmd
    from fr.triage.drive_errors import FAIL_HELPERS

    assert triage_batch_cmd.command_ports().fail.__name__ in FAIL_HELPERS
