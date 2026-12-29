"""Tripwire: the looping driver has one error boundary (spec 2026-11-19-batch-train-truth R7).

A `_fail(...)` or a `raise typer.Exit` inside the driver's pass, the loop or its waits ends
the process directly, past the boundary that decides refusal from transient. Earlier fixes
(gh#910, gh#921, gh#998) each moved one such site inside the boundary and the shape stayed;
this test keeps it gone. The loop's deliberate ends leave `_host_loop` as a `LoopEnd`.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

COMMANDS = Path(__file__).resolve().parents[2] / "packages" / "fr" / "src" / "fr" / "commands"
# The driver and its pass live in the command module; the loop, its waits and its failure
# boundary in `triage_drive_loop`. The guard reads both, as one.
TRIAGE = COMMANDS.parent / "triage"
SOURCES = (
    COMMANDS / "triage_batch_cmd.py",
    COMMANDS / "triage_drive_loop.py",
    *sorted(TRIAGE.glob("wave_driver*.py")),
    TRIAGE / "operator_entries.py",
    # the session watch runs beside the pass, inside drive.lock (wait-alerts R18): it never
    # ends the driver, and reads its clock from its argument
    TRIAGE / "session_watch.py",
)
# The driver's own modules: every time they write comes from the clock port.
CLOCKED = tuple(s for s in SOURCES if s.parent == TRIAGE)
GUARDED_FUNCTIONS = frozenset(
    {
        "one_pass",
        "_host_loop",
        "wait_out",
        # the loop proper and what its iteration and handler call (p1a-r6)
        "_loop",
        "_wait",
        "_error",
        "_ledger",
        "_ledger_failure",
        "_driver_pass",
        "_stop",
        "_report_read_failure",
        "backoff",
        "pass_exit",
        "_stalled_line",
        "_say",
    }
)
GUARDED_CLASSES = frozenset(
    {
        "WaveDriver",
        "ArchiveConflictMixin",
        "ReachMixin",
        "SnapshotMixin",
        "ReadsMixin",
        "ExecuteMixin",
        "RecoveryMixin",
        "QueueMixin",
        "SessionWatch",
    }
)


def _is_exit(node: ast.expr | None) -> bool:
    target = node.func if isinstance(node, ast.Call) else node
    return (
        isinstance(target, ast.Attribute)
        and target.attr == "Exit"
        and isinstance(target.value, ast.Name)
        and target.value.id == "typer"
    )


def _is_ports_fail(func: ast.expr) -> bool:
    """`ports.fail`, `self.ports.fail` or `driver.ports.fail`: the driver's refusal through its
    ports (spec 2026-11-28-arch-triage-ports R12)."""
    if not (isinstance(func, ast.Attribute) and func.attr == "fail"):
        return False
    owner = func.value
    if isinstance(owner, ast.Name):
        return owner.id == "ports"
    return (
        isinstance(owner, ast.Attribute)
        and owner.attr == "ports"
        and isinstance(owner.value, ast.Name)
        and owner.value.id in ("self", "driver")
    )


def _takes_driver(top: ast.stmt) -> bool:
    """A top-level function with a parameter named `driver` runs inside the driver's pass
    (`operator_entries.py`), so a new one is guarded without a list."""
    if not isinstance(top, ast.FunctionDef):
        return False
    args = top.args
    return any(a.arg == "driver" for a in (*args.posonlyargs, *args.args, *args.kwonlyargs))


def _offences(tree: ast.Module, *, by_driver: bool = False) -> list[str]:
    """The direct exits in *tree*'s guarded bodies; with *by_driver*, in those of the
    functions that take the driver too."""
    out: list[str] = []
    for top in tree.body:
        name = getattr(top, "name", None)
        if not (
            (isinstance(top, ast.ClassDef) and name in GUARDED_CLASSES)
            or (isinstance(top, ast.FunctionDef) and name in GUARDED_FUNCTIONS)
            or (by_driver and _takes_driver(top))
        ):
            continue
        for node in ast.walk(top):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "_fail"
            ):
                out.append(f"{name}:{node.lineno}: _fail(...)")
            elif isinstance(node, ast.Call) and _is_ports_fail(node.func):
                out.append(f"{name}:{node.lineno}: {ast.unparse(node.func)}(...)")
            elif isinstance(node, ast.Raise) and _is_exit(node.exc):
                out.append(f"{name}:{node.lineno}: raise typer.Exit")
    return out


def test_no_direct_exit_inside_the_driver_the_loop_or_its_waits() -> None:
    offences = [
        o
        for s in SOURCES
        for o in _offences(
            ast.parse(s.read_text(encoding="utf-8")), by_driver=s.name == "operator_entries.py"
        )
    ]
    assert offences == [], (
        "these end the looping driver past its one boundary; raise DriverRefusal or "
        "TransientPassFailure (fr.triage.drive_errors), or let the error propagate, and "
        "return a LoopEnd from _host_loop:\n" + "\n".join(offences)
    )


def test_the_tripwire_sees_both_shapes() -> None:
    sample = ast.parse(
        "class WaveDriver:\n"
        "    def a(self):\n"
        "        _fail('x')\n"
        "def wait_out():\n"
        "    raise typer.Exit(code=2)\n"
        "def elsewhere():\n"
        "    _fail('fine here')\n"
    )
    assert _offences(sample) == ["WaveDriver:3: _fail(...)", "wait_out:5: raise typer.Exit"]


def test_the_tripwire_sees_a_refusal_through_the_ports() -> None:
    sample = ast.parse(
        "class WaveDriver:\n"
        "    def a(self):\n"
        "        self.ports.fail('x')\n"
        "    def b(self, ports):\n"
        "        ports.fail('y')\n"
        "        self.other.fail('not a port')\n"
        "        self.ports.failed('not fail')\n"
        "def elsewhere(ports):\n"
        "    ports.fail('fine here')\n"
    )
    assert _offences(sample) == [
        "WaveDriver:3: self.ports.fail(...)",
        "WaveDriver:5: ports.fail(...)",
    ]


def test_the_tripwire_sees_a_refusal_in_a_function_that_takes_the_driver() -> None:
    sample = ast.parse(
        "def reads(driver, facts):\n"
        "    driver.ports.fail('x')\n"
        "    driver.other.fail('not a port')\n"
        "def named(*, driver):\n"
        "    raise typer.Exit(code=2)\n"
        "def elsewhere(other):\n"
        "    other.ports.fail('fine here')\n"
    )
    assert _offences(sample, by_driver=True) == [
        "reads:2: driver.ports.fail(...)",
        "named:5: raise typer.Exit",
    ]


def test_operator_entries_functions_that_take_the_driver_are_guarded() -> None:
    source = next(s for s in SOURCES if s.name == "operator_entries.py")
    tree = ast.parse(source.read_text(encoding="utf-8"))
    assert {"operator_reads", "carry_hand_back"} <= {
        getattr(top, "name", "") for top in tree.body if _takes_driver(top)
    }


def _clock_reads(tree: ast.Module) -> list[str]:
    """Every read of the system clock in *tree*: `datetime.now`, `datetime.utcnow` (through the
    module too) and `time.time`, called or handed on."""
    banned = {("datetime", "now"), ("datetime", "utcnow"), ("time", "time")}
    out: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute):
            continue
        owner = node.value
        name = owner.attr if isinstance(owner, ast.Attribute) else getattr(owner, "id", "")
        if (name, node.attr) in banned:
            out.append(f"{node.lineno}: {ast.unparse(node)}")
    return out


def test_no_driver_module_reads_the_system_clock() -> None:
    found = [
        f"{s.name}:{read}"
        for s in CLOCKED
        for read in _clock_reads(ast.parse(s.read_text(encoding="utf-8")))
    ]
    assert found == [], "read the driver's clock port, `self.ports.now()`, instead"


def test_the_clock_tripwire_sees_every_shape() -> None:
    sample = ast.parse(
        "a = datetime.now(UTC)\n"
        "b = datetime.datetime.utcnow()\n"
        "c = time.time()\n"
        "d = field(default_factory=datetime.now)\n"
        "e = self.ports.now()\n"
        "f = datetime.fromisoformat(x)\n"
    )
    assert [r.split(":")[0] for r in _clock_reads(sample)] == ["1", "2", "3", "4"]


def test_every_guarded_name_is_still_defined() -> None:
    """A rename moves a body out from under the guard silently (p1a-r6): every guarded name
    must be a top-level function or class of one of the modules."""
    defined = {
        getattr(top, "name", None)
        for s in SOURCES
        for top in ast.parse(s.read_text(encoding="utf-8")).body
    }
    assert sorted((GUARDED_FUNCTIONS | GUARDED_CLASSES) - defined) == []
