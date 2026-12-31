"""The wave driver's modules stay below the command layer (spec 2026-11-28-arch-triage-ports R8).

Every module the driver's move creates or changes under `fr/triage/` reads its effects
through `DriverPorts`: none imports `fr.commands`, `fr_dispatch` or `typer`, at any nesting
level (under `TYPE_CHECKING` too) and in any spelling. Each stays at most 1,000 lines.
Relative imports are resolved against the module's own package. Modelled on
`test_run_writes_layering.py`.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

TRIAGE_DIR = Path(__file__).resolve().parents[2] / "packages/fr/src/fr/triage"
NAMED = (
    "operator_entries.py",
    "batch_preflight.py",
    "batch_dispatch.py",
    "batch_adopt.py",
    "session_tabs.py",
    "prerequisites.py",
    "recovery_tests.py",  # spec 2026-12-batch-handback-test-policy: the briefs' check words
)
MAX_LINES = 1000
BANNED = ("fr.commands", "fr_dispatch", "typer")


def _under(name: str, package: str) -> bool:
    return name == package or name.startswith(f"{package}.")


def _banned(name: str) -> bool:
    return any(_under(name, package) for package in BANNED)


def forbidden_imports(source: str, package: str = "fr.triage") -> list[str]:
    """Every banned module an import in `source` names, at any nesting level."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.extend(a.name for a in node.names if _banned(a.name))
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                base = package.split(".")
                base = base[: len(base) - (node.level - 1)]
                module = ".".join([*base, module] if module else base)
            if _banned(module):
                found.append(module)
                continue
            for alias in node.names:
                joined = f"{module}.{alias.name}"
                if _banned(joined):
                    found.append(joined)
    return found


def checked_modules() -> list[Path]:
    """`wave_driver*.py`, and each named module that exists."""
    named = [TRIAGE_DIR / name for name in NAMED if (TRIAGE_DIR / name).exists()]
    return sorted({*TRIAGE_DIR.glob("wave_driver*.py"), *named})


def test_the_driver_modules_import_no_command_layer() -> None:
    modules = checked_modules()
    assert TRIAGE_DIR / "wave_driver_ports.py" in modules
    assert TRIAGE_DIR / "operator_entries.py" in modules
    assert TRIAGE_DIR / "batch_preflight.py" in modules  # #1520 step 5: the shared preflight
    assert TRIAGE_DIR / "batch_dispatch.py" in modules
    assert TRIAGE_DIR / "batch_adopt.py" in modules  # #1520 step 6: `batch adopt`
    assert TRIAGE_DIR / "session_tabs.py" in modules  # #2290: the show step the driver runs
    assert TRIAGE_DIR / "prerequisites.py" in modules  # #2351: the proof the dispatch asks
    found = [
        (module.name, name)
        for module in modules
        for name in forbidden_imports(module.read_text(encoding="utf-8"))
    ]
    assert found == []


def test_the_helper_reports_planted_imports_and_accepts_clean_ones() -> None:
    # Each spelling alone, so one that stops firing cannot hide behind another's hit.
    planted = {
        "import typer": ["typer"],
        "import typer as t": ["typer"],
        "import os, fr_dispatch.work_item": ["fr_dispatch.work_item"],
        "from fr_dispatch.protocols import SessionInspector": ["fr_dispatch.protocols"],
        "from fr_dispatch import protocols, work_item": ["fr_dispatch"],
        "def f():\n    from fr.commands import triage_batch_cmd as cmd": ["fr.commands"],
        "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from fr_dispatch.work_item"
        " import WorkItem": ["fr_dispatch.work_item"],
        "from fr import commands": ["fr.commands"],
        "from fr import batch, commands as c": ["fr.commands"],
        "from ..commands import triage_cmd": ["fr.commands"],
        "from .. import commands": ["fr.commands"],
        "import fr.commands.triage_cmd as c": ["fr.commands.triage_cmd"],
        "from typer import Exit": ["typer"],
    }
    for source, expected in planted.items():
        assert forbidden_imports(source) == expected, source
    clean = (
        "from fr.triage import batch\nfrom fr.triage.wave_driver_ports import DriverPorts\n"
        "import fr.triage.gitseam\nfrom . import model\nfrom fr import ghclient\n"
        "import typing_extensions\nimport fr_dispatcher_lookalike\n"
    )
    assert forbidden_imports(clean) == []


def test_no_driver_module_grows_past_its_cap() -> None:
    capped = [m for m in checked_modules() if m.name != "operator_entries.py"]
    long = {
        module.name: n
        for module in capped
        if (n := len(module.read_text(encoding="utf-8").splitlines())) > MAX_LINES
    }
    assert long == {}


@pytest.mark.parametrize(
    ("module", "name"),
    [
        ("archive", "ArchiveConflictMixin"),
        ("reach", "ReachMixin"),
        ("snapshot", "SnapshotMixin"),
        ("reads", "ReadsMixin"),
        ("execute", "ExecuteMixin"),
        ("recovery", "RecoveryMixin"),
        ("queue", "QueueMixin"),
        ("slots", "SlotsMixin"),
    ],
)
def test_each_mixin_lives_in_the_triage_package_and_the_driver_uses_it(
    module: str, name: str
) -> None:
    import importlib

    from fr.triage.wave_driver import WaveDriver

    mixin = getattr(importlib.import_module(f"fr.triage.wave_driver_{module}"), name)
    assert issubclass(WaveDriver, mixin)
    assert (TRIAGE_DIR / f"wave_driver_{module}.py") in checked_modules()


def test_the_wave_driver_composes_the_mixins_in_order() -> None:
    from fr.triage.wave_driver import WaveDriver
    from fr.triage.wave_driver_archive import ArchiveConflictMixin
    from fr.triage.wave_driver_execute import ExecuteMixin
    from fr.triage.wave_driver_landing import LandingMixin
    from fr.triage.wave_driver_queue import QueueMixin
    from fr.triage.wave_driver_reach import ReachMixin
    from fr.triage.wave_driver_reads import ReadsMixin
    from fr.triage.wave_driver_recovery import RecoveryMixin
    from fr.triage.wave_driver_slots import SlotsMixin
    from fr.triage.wave_driver_snapshot import SnapshotMixin

    assert WaveDriver.__bases__ == (
        ReachMixin,
        SnapshotMixin,
        LandingMixin,
        ReadsMixin,
        ExecuteMixin,
        RecoveryMixin,
        QueueMixin,
        ArchiveConflictMixin,
        SlotsMixin,
    )
    assert (TRIAGE_DIR / "wave_driver.py") in checked_modules()
    assert (TRIAGE_DIR / "wave_driver_items.py") in checked_modules()
