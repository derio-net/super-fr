"""A patch of the command module must reach the code it is meant to (spec
2026-11-28-arch-triage-ports R9, lens finding l-tests-r1..r4).

The driver, dispatch and adopt moved into `fr/triage/`. A name the moved code imports
itself is read there, not on `fr.commands.triage_batch_cmd`, so `monkeypatch.setattr(
triage_batch_cmd, "<name>", ...)` alone silently patches nothing the moved code runs.
This guard reads every test module: each name patched on the command module is either
read by the command module itself (a bare name in its code, or a `_late("<name>")` port),
read off it by another package module (`batch.one_pass`), or the same test module also
patches it on another module.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest
from fr.commands import triage_batch_cmd

pytestmark = pytest.mark.own_artifacts

ROOT = Path(__file__).resolve().parents[2]
CMD = "fr.commands.triage_batch_cmd"


def read_by_command_module(source: str) -> set[str]:
    """The names the command module's own code reads: a bare-name load anywhere outside an
    import, and every string a `_late(...)` port looks up at call time."""
    tree = ast.parse(source)
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            names.add(node.id)
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_late"
        ):
            names.update(a.value for a in node.args if isinstance(a, ast.Constant))
    return names


def read_through_an_alias(source: str) -> set[str]:
    """The attributes another module reads off the command module (`batch.one_pass`, where
    `batch` is its local name for `triage_batch_cmd`): those reach the patched name too."""
    tree = ast.parse(source)
    aliases = _aliases(tree)
    return {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id in aliases
        and isinstance(node.ctx, ast.Load)
    }


def _aliases(tree: ast.Module) -> set[str]:
    """The local names a test module binds to the command module."""
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "fr.commands":
            out |= {a.asname or a.name for a in node.names if a.name == "triage_batch_cmd"}
        elif isinstance(node, ast.Import):
            out |= {a.asname for a in node.names if a.name == CMD and a.asname}
    return out


def patches(source: str) -> tuple[set[str], set[str]]:
    """(names patched on the command module, names patched on any other module) in one
    test module's `setattr` calls, the object or the dotted-string form."""
    tree = ast.parse(source)
    aliases = _aliases(tree)
    on_cmd: set[str] = set()
    elsewhere: set[str] = set()
    for node in ast.walk(tree):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "setattr"
            and node.args
        ):
            continue
        first = node.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            module, _, name = first.value.rpartition(".")
            (on_cmd if module == CMD else elsewhere).add(name)
            continue
        if len(node.args) < 2 or not isinstance(node.args[1], ast.Constant):
            continue
        name = node.args[1].value
        if not isinstance(name, str):
            continue
        if isinstance(first, ast.Name) and first.id in aliases:
            on_cmd.add(name)
        else:
            elsewhere.add(name)
    return on_cmd, elsewhere


def unreached(test_source: str, read: set[str]) -> list[str]:
    on_cmd, elsewhere = patches(test_source)
    return sorted(n for n in on_cmd if n not in read and n not in elsewhere)


def test_every_patch_of_the_command_module_reaches_code_that_reads_it() -> None:
    read = read_by_command_module(inspect.getsource(triage_batch_cmd))
    for module in sorted((ROOT / "packages").rglob("*.py")):
        source = module.read_text(encoding="utf-8")
        if "triage_batch_cmd" in source:
            read |= read_through_an_alias(source)
    bad: list[str] = []
    for path in sorted((ROOT / "tests").rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        if "triage_batch_cmd" not in source:
            continue
        bad += [f"{path.relative_to(ROOT)}: {name}" for name in unreached(source, read)]
    assert not bad, (
        "these names are patched on triage_batch_cmd, which no longer reads them; patch "
        "them where the moved code reads them (spec R9):\n" + "\n".join(bad)
    )


PLANTED_CMD = """
from fr.triage.batch_adopt import derive_batch_stage
def command_ports():
    return dict(now=_late("_now"))
def verb():
    return _helper()
"""


@pytest.mark.parametrize(
    ("test_source", "expected"),
    [
        # patched only on the command module, read only by moved code: reported
        ("from fr.commands import triage_batch_cmd\n"
         "def t(monkeypatch):\n"
         "    monkeypatch.setattr(triage_batch_cmd, 'derive_batch_stage', 1)\n",
         ["derive_batch_stage"]),
        # the dotted-string form, under an alias import
        ("import fr.commands.triage_batch_cmd as c\n"
         "def t(monkeypatch):\n"
         "    monkeypatch.setattr('fr.commands.triage_batch_cmd.derive_batch_stage', 1)\n",
         ["derive_batch_stage"]),
        # a second patch where the moved code reads it: fine
        ("from fr.commands import triage_batch_cmd as cmd\n"
         "from fr.triage import batch_adopt\n"
         "def t(monkeypatch):\n"
         "    monkeypatch.setattr(cmd, 'derive_batch_stage', 1)\n"
         "    monkeypatch.setattr(batch_adopt, 'derive_batch_stage', 1)\n",
         []),
        # read by the command module (a call, a `_late` port): fine
        ("from fr.commands import triage_batch_cmd\n"
         "def t(monkeypatch):\n"
         "    monkeypatch.setattr(triage_batch_cmd, '_helper', 1)\n"
         "    monkeypatch.setattr(triage_batch_cmd, '_now', 1)\n",
         []),
    ],
)  # fmt: skip
def test_the_guard_reports_a_patch_nothing_reads(test_source: str, expected: list[str]) -> None:
    assert unreached(test_source, read_by_command_module(PLANTED_CMD)) == expected
