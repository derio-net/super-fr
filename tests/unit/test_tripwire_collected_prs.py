"""R12 (spec 2026-12-01-restart-fresh-sessions): a collected PR is read through
`Facts.collected_prs` / `Facts.find_pr`, never one list at a time.

A raw `facts.prs`, `.batch_prs`, `.judged_prs` or `.gated_prs`, or an `.prs` read on a name
bound by iterating `facts.issues`, is how an operator entry for a PR that closes an issue was
refused as never read (#1857). Each allowed read is a `(module, function)` with its reason;
an entry that matches no read fails too.
"""

from __future__ import annotations

import ast
from pathlib import Path

import fr.triage

_LISTS = {"prs", "batch_prs", "judged_prs", "gated_prs"}

ALLOWED: dict[tuple[str, str], str] = {
    ("check.py", "classify"): "the unranked PR set means top-level unanchored PRs",
    ("check.py", "stale_dispatches"): "asks whether this issue's own linked PRs show progress",
    ("render.py", "_sections"): "the board's PR section lists top-level unanchored PRs",
    ("lanes.py", "unlisted_gated_prs"): "means the gate-labelled merged set, not every PR",
    ("pr_gates.py", "loose_prs"): "means the gate-labelled merged set, not every PR",
    ("collect.py", "*"): "collect writes each list",
    ("approval.py", "*"): "the label drop rewrites each list",
    ("origins.py", "*"): "OriginsFacts, another model",
    ("components.py", "Linker.from_origins.held"): "OriginsFacts, another model",
}
# `Facts.collected_prs` itself reads `self.<list>`, a name the scanner never judges.


def _scan(source: str, module: str) -> set[tuple[str, str]]:
    """The `(module, function)` of every forbidden read in *source*."""
    tree = ast.parse(source)
    hits: set[tuple[str, str]] = set()

    def walk(node: ast.AST, scope: str, issue_names: frozenset[str]) -> None:
        for child in ast.iter_child_nodes(node):
            inner, names = scope, issue_names
            if isinstance(child, ast.ClassDef):
                inner = f"{scope}.{child.name}" if scope else child.name
            elif isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                inner = f"{scope}.{child.name}" if scope else child.name
            if isinstance(child, ast.comprehension | ast.For):
                if _iterates_issues(child.iter) and isinstance(child.target, ast.Name):
                    names = names | {child.target.id}
            if isinstance(child, ast.ListComp | ast.SetComp | ast.GeneratorExp | ast.DictComp):
                bound = {
                    g.target.id
                    for g in child.generators
                    if _iterates_issues(g.iter) and isinstance(g.target, ast.Name)
                }
                names = names | bound
            if isinstance(child, ast.For) and _iterates_issues(child.iter):
                if isinstance(child.target, ast.Name):
                    names = names | {child.target.id}
            if isinstance(child, ast.Attribute) and isinstance(child.value, ast.Name):
                if child.value.id == "facts" and child.attr in _LISTS:
                    hits.add((module, inner))
                if child.attr == "prs" and child.value.id in issue_names:
                    hits.add((module, inner))
            walk(child, inner, names)

    walk(tree, "", frozenset())
    return hits


def _iterates_issues(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "issues"
        and isinstance(node.value, ast.Name)
        and node.value.id == "facts"
    )


def _allowed(hit: tuple[str, str]) -> bool:
    module, fn = hit
    return (module, fn) in ALLOWED or (module, "*") in ALLOWED


def _hits() -> set[tuple[str, str]]:
    root = Path(fr.triage.__file__).parent
    found: set[tuple[str, str]] = set()
    for path in sorted(root.rglob("*.py")):
        found |= _scan(path.read_text(), path.relative_to(root).as_posix())
    return found


def test_a_collected_pr_is_read_only_through_the_accessors() -> None:
    bad = sorted(h for h in _hits() if not _allowed(h))
    assert not bad, f"read Facts' PR lists directly, use facts.collected_prs/find_pr: {bad}"


def test_every_allowlist_entry_matches_a_read_and_has_a_reason() -> None:
    hits = _hits()
    assert all(reason.strip() for reason in ALLOWED.values())
    stale = [
        key
        for key in ALLOWED
        if not any(h == key or (key[1] == "*" and h[0] == key[0]) for h in hits)
    ]
    assert not stale, f"allowlist entries that match no read: {stale}"


def test_the_scanner_flags_each_forbidden_shape() -> None:
    shapes = [
        "def f(facts):\n    return facts.prs\n",
        "def f(facts):\n    return facts.batch_prs\n",
        "def f(facts):\n    return facts.judged_prs\n",
        "def f(facts):\n    return facts.gated_prs\n",
        "def f(facts):\n    return [p for i in facts.issues for p in i.prs]\n",
        "def f(facts):\n    for i in facts.issues:\n        print(i.prs)\n",
    ]
    for source in shapes:
        assert _scan(source, "x.py") == {("x.py", "f")}, source
    clean = "def f(facts, issue):\n    return facts.collected_prs(), issue.prs\n"
    assert _scan(clean, "x.py") == set()
