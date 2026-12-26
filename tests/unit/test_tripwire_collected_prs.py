"""R12 (spec 2026-12-01-restart-fresh-sessions): a collected PR is read through
`Facts.collected_prs` / `Facts.find_pr`, never one list at a time, in `fr.triage` and in the
command modules (super-fr#1894).

A raw `.prs`, `.batch_prs`, `.judged_prs` or `.gated_prs` on any expression whose last name
is `facts` (`facts.prs`, `self.facts.prs`), or an `.prs` read on `facts.issues[<n>]`, on the
target of a loop or comprehension iterating `facts.issues`, or on one iterating a local name
assigned from `facts.issues` in the same function, is how an operator entry for a PR that
closes an issue was refused as never read (#1857). Each allowed read is a
`(module, function, attribute)` with its reason; an entry that matches no read fails too.

Limit, stated: the scan is syntactic. It never infers the type of an arbitrary name, so a
`Facts` handed in as a parameter called `f` (`f.prs`), or an issue reached through a helper's
return value, is not seen. Name the parameter `facts`, or read through the accessor.
"""

from __future__ import annotations

import ast
from pathlib import Path

import fr.commands
import fr.triage

_LISTS = {"prs", "batch_prs", "judged_prs", "gated_prs"}

# (module, function, attribute); "*" in the function or attribute place matches any.
ALLOWED: dict[tuple[str, str, str], str] = {
    ("check.py", "classify", "prs"): "the unranked PR set means top-level unanchored PRs",
    ("check.py", "classify", "judged_prs"): "settled PRs: the judged list is the ones judged",
    (
        "check.py",
        "stale_dispatches",
        "prs",
    ): "asks whether this issue's own linked PRs show progress",
    ("render.py", "_sections", "prs"): "the board's PR section lists top-level unanchored PRs",
    ("lanes.py", "unlisted_gated_prs", "gated_prs"): "means the gate-labelled merged set",
    ("pr_gates.py", "loose_prs", "gated_prs"): "means the gate-labelled merged set",
    ("wave_driver_landing.py", "LandingMixin._keep_baselines", "gated_prs"): (
        "means the gate-labelled merged set: another copy of a PR has no labels"
    ),
    ("wave_driver_landing.py", "_gated_copy", "gated_prs"): (
        "the gate-labelled copy carries the forge's merge time an issue's or a judgement's may lack"
    ),
    ("batch.py", "dependency_labels", "gated_prs"): "means the gate-labelled merged set",
    # gates-and-queue R36a: the merge queue's waiting list is the gate-labelled merged set
    ("gated_merged.py", "gated_reads", "gated_prs"): "means the gate-labelled merged set",
    ("collect.py", "*", "*"): "collect writes each list",
    ("approval.py", "*", "*"): "the label drop rewrites each list",
    ("origins.py", "*", "*"): "OriginsFacts, another model",
    ("components.py", "Linker.from_origins.held", "prs"): "OriginsFacts, another model",
}
# `Facts.collected_prs` itself reads `self.<list>`, a name the scanner never judges.

Hit = tuple[str, str, str]


def _last_name(node: ast.expr) -> str | None:
    """The last name of *node*: `facts` for `facts` and for `self.facts`."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _is_issues(node: ast.expr, aliases: frozenset[str]) -> bool:
    """Whether *node* is `facts.issues` (or `self.facts.issues`), or a local alias of it."""
    if isinstance(node, ast.Name):
        return node.id in aliases
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "issues"
        and _last_name(node.value) == "facts"
    )


def _aliases(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> frozenset[str]:
    """Names this function assigns directly from `facts.issues`."""
    return frozenset(
        t.id
        for n in ast.walk(fn)
        if isinstance(n, ast.Assign) and _is_issues(n.value, frozenset())
        for t in n.targets
        if isinstance(t, ast.Name)
    )


def _bound(node: ast.AST, aliases: frozenset[str]) -> set[str]:
    """The names a loop or a comprehension binds while iterating the issues. A
    comprehension binds for its element too, so it is read at the comprehension node."""
    loops: list[ast.For | ast.AsyncFor | ast.comprehension] = []
    if isinstance(node, ast.For | ast.AsyncFor):
        loops = [node]
    elif isinstance(node, ast.ListComp | ast.SetComp | ast.GeneratorExp | ast.DictComp):
        loops = list(node.generators)
    return {
        loop.target.id
        for loop in loops
        if _is_issues(loop.iter, aliases) and isinstance(loop.target, ast.Name)
    }


def _scan(source: str, module: str) -> set[Hit]:
    """The `(module, function, attribute)` of every forbidden read in *source*."""
    tree = ast.parse(source)
    hits: set[Hit] = set()

    def walk(node: ast.AST, scope: str, names: frozenset[str], aliases: frozenset[str]) -> None:
        for child in ast.iter_child_nodes(node):
            inner, inner_names, inner_aliases = scope, names, aliases
            if isinstance(child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                inner = f"{scope}.{child.name}" if scope else child.name
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                inner_aliases = aliases | _aliases(child)
            inner_names = names | _bound(child, inner_aliases)
            if isinstance(child, ast.Attribute):
                owner = child.value
                if child.attr in _LISTS and _last_name(owner) == "facts":
                    hits.add((module, inner, child.attr))
                elif child.attr == "prs" and (
                    (isinstance(owner, ast.Name) and owner.id in inner_names)
                    or (isinstance(owner, ast.Subscript) and _is_issues(owner.value, inner_aliases))
                ):
                    hits.add((module, inner, "prs"))
            walk(child, inner, inner_names, inner_aliases)

    walk(tree, "", frozenset(), frozenset())
    return hits


def _matches(key: tuple[str, str, str], hit: Hit) -> bool:
    return all(k in ("*", h) for k, h in zip(key, hit, strict=True))


def _hits() -> set[Hit]:
    found: set[Hit] = set()
    for package, prefix in ((fr.triage, ""), (fr.commands, "commands/")):
        root = Path(package.__file__).parent
        for path in sorted(root.rglob("*.py")):
            found |= _scan(path.read_text(), prefix + path.relative_to(root).as_posix())
    return found


def test_a_collected_pr_is_read_only_through_the_accessors() -> None:
    bad = sorted(h for h in _hits() if not any(_matches(k, h) for k in ALLOWED))
    assert not bad, f"read Facts' PR lists directly, use facts.collected_prs/find_pr: {bad}"


def test_every_allowlist_entry_matches_a_read_and_has_a_reason() -> None:
    hits = _hits()
    assert all(reason.strip() for reason in ALLOWED.values())
    stale = [key for key in ALLOWED if not any(_matches(key, h) for h in hits)]
    assert not stale, f"allowlist entries that match no read: {stale}"


def test_the_scanner_flags_each_forbidden_shape() -> None:
    shapes = {
        "def f(facts):\n    return facts.prs\n": "prs",
        "def f(facts):\n    return facts.batch_prs\n": "batch_prs",
        "def f(facts):\n    return facts.judged_prs\n": "judged_prs",
        "def f(facts):\n    return facts.gated_prs\n": "gated_prs",
        "def f(self):\n    return self.facts.prs\n": "prs",
        "def f(self):\n    return self.facts.gated_prs\n": "gated_prs",
        "def f(facts):\n    return [p for i in facts.issues for p in i.prs]\n": "prs",
        "def f(facts):\n    for i in facts.issues:\n        print(i.prs)\n": "prs",
        "def f(facts):\n    return facts.issues[0].prs\n": "prs",
        "def f(self):\n    return self.facts.issues[3].prs\n": "prs",
        "def f(facts):\n    xs = facts.issues\n    return [q for i in xs for q in i.prs]\n": "prs",
        "def f(facts):\n    rows = facts.issues\n    for i in rows:\n        print(i.prs)\n": "prs",
        "def f(self):\n    xs = self.facts.issues\n    return {i: i.prs for i in xs}\n": "prs",
    }
    for source, attr in shapes.items():
        assert _scan(source, "x.py") == {("x.py", "f", attr)}, source
    clean = [
        "def f(facts, issue):\n    return facts.collected_prs(), issue.prs\n",
        "def f(facts):\n    issues = facts.issues\n    return [i.title for i in issues]\n",
        "def f(facts, other):\n    for i in other:\n        print(i.prs)\n",
        "def g(facts):\n    xs = facts.issues\n\n\ndef f(xs):\n    return [i.prs for i in xs]\n",
    ]
    for source in clean:
        assert _scan(source, "x.py") == set(), source


def test_an_allowance_names_its_attribute() -> None:
    allowed = ("x.py", "f", "prs")
    assert _matches(allowed, ("x.py", "f", "prs"))
    assert not _matches(allowed, ("x.py", "f", "judged_prs"))
    assert _matches(("x.py", "*", "*"), ("x.py", "g", "gated_prs"))
