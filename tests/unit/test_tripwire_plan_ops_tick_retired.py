"""Tripwire: `fr.plan_ops.tick` / `complete_phase` stay retired.

The step-record engine (`fr.record.apply`) is the one writer of a plan's ticks
and completions (spec 2026-11-28-retire-plan-ops-tick, R1, R2, R8). A second
writer re-opens the divergence the engine closed: a write-then-reparse that can
leave a phase file changed behind a refusal, and no refactor gate. A test that
needs a ticked plan goes through `tests/plan_state.py`.

Read from the syntax tree, so an alias, a nested import or a module attribute is
seen. Dynamic imports are not judged.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

REPO_ROOT = Path(__file__).resolve().parents[2]
RETIRED = frozenset({"tick", "complete_phase"})
PLAN_OPS_SOURCE = Path("packages/fr/src/fr/plan_ops.py")


def violations(source: str, *, is_plan_ops: bool = False) -> list[tuple[int, str]]:
    tree = ast.parse(source)
    found: list[tuple[int, str]] = []
    aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module == "fr.plan_ops":
                found += [
                    (node.lineno, f"imports {a.name} from fr.plan_ops")
                    for a in node.names
                    if a.name in RETIRED
                ]
            elif node.module == "fr":
                aliases |= {a.asname or a.name for a in node.names if a.name == "plan_ops"}
        elif isinstance(node, ast.Import):
            aliases |= {a.asname for a in node.names if a.name == "fr.plan_ops" and a.asname}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and node.attr in RETIRED
            and isinstance(node.value, ast.Name)
            and node.value.id in aliases
        ):
            found.append((node.lineno, f"uses plan_ops.{node.attr}"))
    if is_plan_ops:
        found += [
            (n.lineno, f"defines {n.name}")
            for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name in RETIRED
        ]
    return sorted(found)


def test_the_walker_finds_each_kind_of_violation() -> None:
    planted = (
        "from fr.plan_ops import tick as t\n"
        "from fr import plan_ops as po\n"
        "po.complete_phase(1)\n"
        "def tick():\n    pass\n"
    )
    found = violations(planted, is_plan_ops=True)
    assert [m for _, m in found] == [
        "imports tick from fr.plan_ops",
        "uses plan_ops.complete_phase",
        "defines tick",
    ]


def test_no_plan_state_writer_but_the_record_engine_remains() -> None:
    bad: list[str] = []
    for root in ("packages", "tests"):
        for path in sorted((REPO_ROOT / root).rglob("*.py")):
            rel = path.relative_to(REPO_ROOT)
            if ".venv" in rel.parts or "node_modules" in rel.parts:
                continue
            for line, what in violations(path.read_text(), is_plan_ops=rel == PLAN_OPS_SOURCE):
                bad.append(f"{rel}:{line}: {what}")
    assert not bad, (
        "plan_ops.tick/complete_phase are retired; use the record engine:\n" + "\n".join(bad)
    )
