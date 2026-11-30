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


def _package_of(rel: Path) -> list[str]:
    """The dotted package a repo-relative `.py` file belongs to, as parts:
    `packages/fr/src/fr/record/apply.py` is in `fr.record`, `tests/unit/x.py` in
    `tests.unit`."""
    parts = list(rel.parts[:-1])
    if "src" in parts:
        parts = parts[parts.index("src") + 1 :]
    return parts


def _absolute(node: ast.ImportFrom, package: list[str]) -> str:
    if not node.level:
        return node.module or ""
    base = package[: len(package) - (node.level - 1)]
    return ".".join([*base, *([node.module] if node.module else [])])


def _dotted(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        head = _dotted(node.value)
        return f"{head}.{node.attr}" if head else None
    return None


def _binds_retired(node: ast.stmt) -> list[str]:
    """Names in RETIRED that a top-level statement of plan_ops.py binds."""
    names: list[str] = []
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        names.append(node.name)
    elif isinstance(node, ast.Assign):
        names += [t.id for t in node.targets if isinstance(t, ast.Name)]
    elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        names.append(node.target.id)
    elif isinstance(node, ast.Import | ast.ImportFrom):
        names += [(a.asname or a.name).split(".")[0] for a in node.names]
    return [n for n in names if n in RETIRED]


def violations(
    source: str, *, package: list[str] | None = None, is_plan_ops: bool = False
) -> list[tuple[int, str]]:
    tree = ast.parse(source)
    pkg = package or []
    found: list[tuple[int, str]] = []
    # Every dotted name that refers to the `fr.plan_ops` module in this file. The full
    # dotted path always does, whatever was imported (`import fr` then `fr.plan_ops.tick`).
    module_names: set[str] = {"fr.plan_ops"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = _absolute(node, pkg)
            if module == "fr.plan_ops":
                found += [
                    (node.lineno, f"imports {a.name} from fr.plan_ops")
                    for a in node.names
                    if a.name in RETIRED
                ]
            elif module == "fr":
                module_names |= {a.asname or a.name for a in node.names if a.name == "plan_ops"}
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name == "fr.plan_ops":
                    module_names.add(a.asname or "fr.plan_ops")
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and node.attr in RETIRED
            and _dotted(node.value) in module_names
        ):
            found.append((node.lineno, f"uses plan_ops.{node.attr}"))
    if is_plan_ops:
        found += [(n.lineno, f"binds {name}") for n in tree.body for name in _binds_retired(n)]
    return sorted(found)


@pytest.mark.parametrize(
    ("source", "package", "expected"),
    [
        ("from fr.plan_ops import tick as t\n", [], "imports tick from fr.plan_ops"),
        (
            "from fr import plan_ops as po\npo.complete_phase(1)\n",
            [],
            "uses plan_ops.complete_phase",
        ),
        ("import fr.plan_ops as q\nq.tick()\n", [], "uses plan_ops.tick"),
        ("import fr.plan_ops\nfr.plan_ops.tick()\n", [], "uses plan_ops.tick"),
        ("import fr\nfr.plan_ops.tick()\n", [], "uses plan_ops.tick"),
        ("def f():\n    from fr import plan_ops\n    plan_ops.tick()\n", [], "uses plan_ops.tick"),
        ("from .plan_ops import tick\n", ["fr"], "imports tick from fr.plan_ops"),
        (
            "from ..plan_ops import complete_phase\n",
            ["fr", "record"],
            "imports complete_phase from fr.plan_ops",
        ),
        ("from . import plan_ops\nplan_ops.tick()\n", ["fr"], "uses plan_ops.tick"),
        (
            "from .. import plan_ops\nplan_ops.complete_phase()\n",
            ["fr", "record"],
            "uses plan_ops.complete_phase",
        ),
    ],
)
def test_the_walker_sees_every_spelling_of_a_use(
    source: str, package: list[str], expected: str
) -> None:
    assert [m for _, m in violations(source, package=package)] == [expected]


@pytest.mark.parametrize(
    "source",
    [
        "def tick():\n    pass\n",
        "async def complete_phase():\n    pass\n",
        "tick = None\n",
        "complete_phase: object = None\n",
        "from fr.somewhere import tick\n",
        "from fr.somewhere import other as complete_phase\n",
    ],
)
def test_the_walker_sees_plan_ops_binding_a_retired_name(source: str) -> None:
    assert violations(source, package=["fr"], is_plan_ops=True), source


def test_the_walker_leaves_other_ticks_alone() -> None:
    source = (
        "from fr_dispatch import tick\n"
        "import fr_dispatch\n"
        "fr_dispatch.tick()\n"
        "from fr.plan_ops import create\n"
        "from fr import plan_ops\n"
        "plan_ops.set_tracking_issue()\n"
        "tick = 1\n"
    )
    assert violations(source, package=["fr"]) == []


def test_no_plan_state_writer_but_the_record_engine_remains() -> None:
    bad: list[str] = []
    for root in ("packages", "tests"):
        for path in sorted((REPO_ROOT / root).rglob("*.py")):
            rel = path.relative_to(REPO_ROOT)
            if ".venv" in rel.parts or "node_modules" in rel.parts:
                continue
            for line, what in violations(
                path.read_text(), package=_package_of(rel), is_plan_ops=rel == PLAN_OPS_SOURCE
            ):
                bad.append(f"{rel}:{line}: {what}")
    assert not bad, (
        "plan_ops.tick/complete_phase are retired; use the record engine:\n" + "\n".join(bad)
    )
