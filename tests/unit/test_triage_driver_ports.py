"""The wave driver's ports (spec 2026-11-28-arch-triage-ports R1, R10)."""

from __future__ import annotations

import dataclasses
from contextlib import nullcontext
from dataclasses import fields, replace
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

    SILENT: frozenset[str] = frozenset({"event_writer", "publish"})
    """Ports a pass may call whose answer is None: named, so a port nobody declared fails
    the test instead of silently answering None (l-tests-r2)."""

    def __init__(self, target: Path, world: World, plan: Pass) -> None:
        self.answered: set[str] = set()
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.said: list[str] = []
        self.printed: list[str] = []
        self.target, self.world, self.plan = target, world, plan

    def _record(self, name: str, result: Any = None) -> Any:
        def call(*args: Any, **kwargs: Any) -> Any:
            self.calls.append((name, args))
            if name not in self.answered:
                raise AssertionError(
                    f"the pass reached port {name!r}, which this fake does not answer"
                )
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
            "act_loose": lambda driver, action, facts: ("acted on the loose PR", True),
            "loose_ledgers": lambda *a: (),
            "write_board": lambda *a, **k: SimpleNamespace(
                path=self.target / "operations.html", cards=0, copy=lambda: ""
            ),
            "write_overview": lambda *a, **k: SimpleNamespace(snapshot=None),
            "write_history": lambda *a, **k: SimpleNamespace(snapshot=None),
            "say": lambda line: self.said.append(line),
            "emit": lambda kind, line: self.said.append(f"{kind} {line}"),
            "err_console": lambda *a, **k: self.printed.append(" ".join(map(str, a))),
            "one_line": str,
            "session_supports": lambda session, kind: False,
            "capture_console": nullcontext,
        }
        answers.update(dict.fromkeys(self.SILENT))
        self.answered = set(answers)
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


def test_a_pass_collects_with_the_drive_s_own_clones(tmp_path: Path) -> None:
    """They resolve a ranked chart no index names (roadmap-priority R20)."""
    world = World()
    world.issues = {1: "open"}
    state = _state(tmp_path, world)
    plan = Pass(actions=(), summary=Summary(in_flight=0, merged=0, pending=0, closing=0))
    asked: list[dict[str, Any]] = []
    ports = replace(
        FakePorts(state, world, plan).build(), recollect=lambda *a, **k: asked.append(k) or {}
    )
    clones = {REPO: tmp_path / "clone"}
    make_driver(
        Scope(kind="repo", target=REPO), state, named=None, checkouts=clones, max_inflight=1,
        yes=False, ports=ports,
    ).run_pass()  # fmt: skip
    assert [k["checkouts"] for k in asked] == [clones]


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
        if isinstance(call.func, ast.Name) and call.func.id == "cast" and len(call.args) == 2:
            inner = call.args[1]  # cast("SessionSupports", _late(...)): the wiring is inside
            call = inner if isinstance(inner, ast.Call) else call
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


class _RefusedError(Exception):
    """What the fake `fail` port raises: the command layer's `typer.Exit` is not reachable."""


def test_a_pass_refuses_an_unknown_batch_through_the_fail_port(tmp_path: Path) -> None:
    """l-tests-r2: an action naming a batch judgements do not hold reaches the execute
    mixin's `_find`, which refuses through `ports.fail` alone — never the command layer."""
    world = World()
    world.issues = {1: "open"}
    state = _state(tmp_path, world)
    gone = Action(kind="post-merge", batch="no-such-batch", detail="merged", repo=REPO)
    plan = Pass(actions=(gone,), summary=Summary(in_flight=0, merged=0, pending=0, closing=0))
    fake = FakePorts(state, world, plan)
    ports = fake.build()

    def fail(message: str, code: int = 2) -> Any:
        fake.calls.append(("fail", (message,)))
        raise _RefusedError(message)

    driver = make_driver(
        Scope(kind="repo", target=REPO), state, named=None, checkouts={}, max_inflight=1,
        yes=True, ports=dataclasses.replace(ports, fail=fail),
    )  # fmt: skip
    try:
        driver.run_pass()
    except _RefusedError as exc:
        refused = str(exc)
    else:
        refused = ""
    assert ("fail", ("no batch 'no-such-batch' in judgements.yaml",)) in fake.calls, fake.names()
    assert refused == "no batch 'no-such-batch' in judgements.yaml"


# ------------------------------------------- l-tests-r1: each port is wired to its own name

# A port whose command-module name is not `<field>` or `_<field>`: the one place it is said.
_WIRED_ELSEWHERE = {
    "console": ("console", "print"),
    "err_console": ("err_console", "print"),
    "capture_console": ("console", "capture"),
    "installed_code": ("installed_identity",),  # binary_identity's, imported by name
    "visibility_client": ("triage_cmd", "make_visibility_client"),
}
# A port built without `_late`/`_page` (tested by behaviour below).
_NOT_LATE = {"is_refusal", "authority"}


def test_each_port_is_wired_to_its_own_name() -> None:
    """A port wired to a wrong name that still resolves (`now=_late("_now_after")`) passes
    the resolution check; this pins each field to the name its own spelling implies."""
    wired = {field.split(":")[1]: (field.split(":")[0], path) for field, path in _wired_paths()}
    wrong = []
    for field, (kind, path) in wired.items():
        if kind == "_page":
            continue  # a page writer names its module and writer, checked by resolution
        expected = _WIRED_ELSEWHERE.get(field)
        if expected is not None:
            ok = path == expected
        else:
            ok = path[-1] in (field, f"_{field}")  # `_now`, or `triage_cmd.write_overview`
        if not ok:
            wrong.append(f"{field} -> {'.'.join(path)}")
    assert not wrong, wrong
    every = {f.name for f in fields(DriverPorts)}
    assert every - set(wired) == _NOT_LATE, "a port is neither wired by name nor tested here"


def test_a_late_port_calls_its_name_on_the_module_at_call_time(monkeypatch: Any) -> None:
    """Every single-name `_late` port reaches whatever the module holds when it is called,
    with the arguments it was given: the property every existing monkeypatch relies on."""
    from fr.commands import triage_batch_cmd

    ports = triage_batch_cmd.command_ports()
    seen: list[tuple[str, tuple[Any, ...]]] = []
    for field, path in _wired_paths():
        kind, name = field.split(":")
        if kind != "_late" or len(path) != 1:
            continue
        monkeypatch.setattr(
            triage_batch_cmd, path[0],
            lambda *a, _n=name, **k: seen.append((_n, a)) or f"sentinel:{_n}",
        )  # fmt: skip
        assert getattr(ports, name)(1, "two") == f"sentinel:{name}", name
    assert len(seen) > 30 and all(args == (1, "two") for _, args in seen)


# ------------------------------------------------- l-tests-r3: the is_refusal port


def test_is_refusal_is_true_for_every_exit_and_false_for_anything_else() -> None:
    import typer
    from fr.commands import triage_batch_cmd

    is_refusal = triage_batch_cmd.command_ports().is_refusal
    assert is_refusal(typer.Exit(code=0)) and is_refusal(typer.Exit(code=2))
    assert not is_refusal(RuntimeError("boom"))
    assert not is_refusal(SystemExit(2))
