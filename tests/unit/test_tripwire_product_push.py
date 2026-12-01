"""Tripwire: every remote write declares its git-policy posture (spec
2026-11-30-push-settings-gate R9, Design §G), and every product-branch push goes through
ONE function (review pr1431-r1).

`fr.git_policy.product.push_product_branch` runs the placement's guards (stealth's scan
of the paths and messages a push adds, quiet's R23 check and atomic push). A second
place that runs `git push` against a product branch is how `fr placement migrate-branch`
pushed fr's files to a stealth target around that scan.

So the git push sites under `packages/*/src`, and every function that calls a forge
client's `create_pr` / `pr_create` outside the forge clients, are the keys of ONE registry,
`fr.git_policy.sites.WRITE_SITES`, each with its posture: how it honours `git.push` and
`git.pr`. A new site fails until it is declared there, truthfully; a `shared` site lists
every function that references it, each with its own posture.

A "git push site" is a call to a git runner (a callee whose name holds `git`) with the
literal `"push"` among its positional arguments (`_git(root, "push", ...)`), or a list
literal starting `["push", ...]` or `["git", "push", ...]` (an argv).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from fr.git_policy.sites import POSTURE_KINDS, WRITE_SITES, Posture

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]

FORGE_CLIENT_MODULES = {
    "fr.ghclient", "fr.real_ghclient", "fr.real_ghrestclient", "fr.real_glabclient",
    "fr.real_teaclient",
}  # fmt: skip
"""The forge clients themselves: `create_pr`/`pr_create` is defined there, not called."""

PR_CALLS = {"create_pr", "pr_create"}

PRODUCT_PUSHER = ("fr.git_policy.product", "push_product_branch")
"""The one function that pushes a product branch."""


def _module(path: Path) -> str:
    parts = path.relative_to(path.parents[len(path.parts) - path.parts.index("src") - 2])
    return ".".join(parts.with_suffix("").parts)


class _Sites(ast.NodeVisitor):
    def __init__(self) -> None:
        self.stack: list[str] = []
        self.found: set[str] = set()
        self.prs: set[str] = set()  # functions calling `create_pr(` / `pr_create(`
        self.atomic_calls: list[tuple[str, ast.Call]] = []

    def _scoped(self, node: ast.AST, name: str) -> None:
        self.stack.append(name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._scoped(node, node.name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._scoped(node, node.name)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._scoped(node, node.name)

    def _here(self) -> str:
        return ".".join(self.stack) or "<module>"

    def visit_Call(self, node: ast.Call) -> None:
        name = (
            node.func.attr
            if isinstance(node.func, ast.Attribute)
            else getattr(node.func, "id", None)
        )
        runner = isinstance(name, str) and "git" in name.lower()
        if runner and any(isinstance(a, ast.Constant) and a.value == "push" for a in node.args):
            self.found.add(self._here())
        if name == "atomic_push":
            self.atomic_calls.append((self._here(), node))
        if name in PR_CALLS:
            self.prs.add(self._here())
        self.generic_visit(node)

    def visit_List(self, node: ast.List) -> None:
        words = [e.value for e in node.elts[:2] if isinstance(e, ast.Constant)]
        if words[:1] == ["push"] or words == ["git", "push"]:
            self.found.add(self._here())
        self.generic_visit(node)


class _References(_Sites):
    """Every function that references *name*: as an `ast.Name` or an `ast.Attribute` for a
    module-level function; for a method (*calls_only*), as the attribute a call names
    (`tree.push(...)`). A method's name is too common to count every attribute load
    (`settings.git.push` is no call of `Worktree.push`); a method bound without a call is
    the one reference that reading misses."""

    def __init__(self, name: str, *, calls_only: bool = False) -> None:
        super().__init__()
        self.name = name
        self.calls_only = calls_only
        self.referencing: set[str] = set()

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Attribute) and node.func.attr == self.name:
            self.referencing.add(self._here())
        super().visit_Call(node)

    def visit_Name(self, node: ast.Name) -> None:
        if node.id == self.name and not self.calls_only:
            self.referencing.add(self._here())
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if node.attr == self.name and not self.calls_only:
            self.referencing.add(self._here())
        self.generic_visit(node)


def _sources() -> list[tuple[str, ast.Module]]:
    return [
        (_module(path), ast.parse(path.read_text(), filename=str(path)))
        for path in sorted((REPO / "packages").glob("*/src/**/*.py"))
    ]


def _scan() -> tuple[set[tuple[str, str]], list[tuple[str, str, ast.Call]]]:
    """The git push sites, and every atomic_push call."""
    sites: set[tuple[str, str]] = set()
    atomic: list[tuple[str, str, ast.Call]] = []
    for module, tree in _sources():
        visitor = _Sites()
        visitor.visit(tree)
        sites |= {(module, where) for where in visitor.found}
        atomic += [(module, where, call) for where, call in visitor.atomic_calls]
    return sites, atomic


def _pr_callers() -> set[tuple[str, str]]:
    """Every function outside the forge clients that calls `create_pr(` or `pr_create(`."""
    out: set[tuple[str, str]] = set()
    for module, tree in _sources():
        if module in FORGE_CLIENT_MODULES:
            continue
        visitor = _Sites()
        visitor.visit(tree)
        out |= {(module, where) for where in visitor.prs}
    return out


def _referencing(name: str, *, calls_only: bool = False) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for module, tree in _sources():
        visitor = _References(name, calls_only=calls_only)
        visitor.visit(tree)
        out |= {(module, where) for where in visitor.referencing}
    return out


def test_every_write_site_declares_its_posture() -> None:
    """R9 (a): the registry's keys are exactly the push sites and the PR callers."""
    sites, _ = _scan()
    found = sites | _pr_callers()
    undeclared = sorted(found - WRITE_SITES.keys())
    assert not undeclared, (
        f"a remote write with no declared posture: {undeclared}. A product branch is pushed "
        "only through fr.git_policy.product.push_product_branch; route it there, or declare "
        "the site's posture (how it honours git.push / git.pr) in fr.git_policy.sites"
    )
    stale = sorted(WRITE_SITES.keys() - found)
    assert not stale, f"declared write sites that write nothing (update the registry): {stale}"


def test_every_posture_is_well_formed() -> None:
    """R9 (b): a known kind; an exempt posture says why; only a shared one lists callers,
    each with a kind of its own that is not itself shared."""
    for site, posture in WRITE_SITES.items():
        assert isinstance(posture, Posture), site
        assert posture.kind in POSTURE_KINDS, site
        if posture.kind == "exempt":
            assert posture.reason.strip(), f"{site} is exempt with no reason"
        if posture.kind == "shared":
            assert posture.callers, f"{site} is shared with no callers"
            for caller, kind in posture.callers.items():
                assert kind in POSTURE_KINDS and kind != "shared", (site, caller, kind)
        else:
            assert not posture.callers, f"{site} lists callers but is not shared"


def test_a_shared_site_lists_exactly_the_functions_that_reference_it() -> None:
    """R9 (c): a shared site's caller list is what the syntax tree says references it."""
    shared = {site: p for site, p in WRITE_SITES.items() if p.kind == "shared"}
    assert shared, "no shared site: the caller check is blind"
    for site, posture in shared.items():
        name = site[1].rsplit(".", 1)[-1]
        found = _referencing(name, calls_only="." in site[1]) - {site}
        declared = set(posture.callers)
        assert found == declared, (
            f"{site[0]}.{site[1]} is referenced by {sorted(found - declared)} with no declared "
            f"posture, and declares {sorted(declared - found)} that no longer reference it"
        )


def test_atomic_push_carries_a_product_branch_only_from_the_one_pusher() -> None:
    """`atomic_push(..., code=True)` pushes the product branch with `fr`: only the one
    pusher may ask for that. Every other caller passes the literal `code=False`."""
    _, atomic = _scan()
    assert atomic, "the scan found no atomic_push call: the tripwire is blind"
    for module, where, call in atomic:
        if (module, where) in (PRODUCT_PUSHER, ("fr.git_policy.push", "atomic_push")):
            continue
        code = next((k.value for k in call.keywords if k.arg == "code"), None)
        assert isinstance(code, ast.Constant) and code.value is False, (
            f"{module}.{where} calls atomic_push without the literal code=False: a product "
            "branch push belongs to fr.git_policy.product.push_product_branch"
        )


def test_the_scanner_sees_a_raw_push() -> None:
    visitor = _Sites()
    visitor.visit(ast.parse('def f():\n    _git(root, "push", "origin", "x")\n'))
    visitor.visit(ast.parse('def g():\n    run(["push", "-u", "origin"])\n'))
    visitor.visit(ast.parse('def h():\n    subprocess.run(["git", "push"])\n'))
    visitor.visit(ast.parse('def i():\n    stored(git_dir, "push", branch)\n'))
    assert visitor.found == {"f", "g", "h"}


def test_the_scanner_sees_a_pr_creation() -> None:
    """R9 (d): a forge client's `create_pr` / `pr_create`, as a method or a bare name."""
    visitor = _Sites()
    visitor.visit(ast.parse("def f():\n    client.create_pr(repo, head=h)\n"))
    visitor.visit(ast.parse("class C:\n    def g(self):\n        self.forge.pr_create(r)\n"))
    visitor.visit(ast.parse("def h():\n    pr_create(r)\n"))
    visitor.visit(ast.parse("def i():\n    client.create_issue(r)\n"))
    assert visitor.prs == {"f", "C.g", "h"}


def test_the_reference_scanner_sees_names_and_attributes() -> None:
    """R9 (d): a call, a bare reference (a lambda, a default) and an attribute all count,
    attributed to the innermost enclosing function; a string or a definition does not."""
    visitor = _References("publish")
    visitor.visit(ast.parse("def f():\n    steps.append(lambda: checkout.publish(b))\n"))
    visitor.visit(ast.parse("def g(p=publish):\n    pass\n"))
    visitor.visit(ast.parse("def h():\n    def inner():\n        publish()\n"))
    visitor.visit(ast.parse('def i():\n    say("publish")\n'))
    visitor.visit(ast.parse("def publish():\n    pass\n"))
    assert visitor.referencing == {"f", "g", "h.inner"}
    method = _References("push", calls_only=True)
    method.visit(ast.parse("def f():\n    tree.push(b)\n"))
    method.visit(ast.parse("def g():\n    return settings.git.push\n"))
    method.visit(ast.parse("def h():\n    push = 1\n"))
    assert method.referencing == {"f"}


LEASED_PUSH = ("fr.triage.gitseam", "Checkout.push_leased")
QUEUE_LEASED_PUSH_CALLERS = set(WRITE_SITES[LEASED_PUSH].callers)
"""The slot pushes (R4), the one atomic landing (R10) and the hold's push (R17): the queue
executor alone, derived from the registry (review p3-r4) so the two cannot drift."""
QUEUE_ATOMIC_PUSH_CALLERS = {("fr.triage.queue_exec", "land_push")}


class _LeasedCalls(_Sites):
    """Every call of a `push_leased` attribute, with its `atomic=` keyword."""

    def __init__(self) -> None:
        super().__init__()
        self.leased: list[tuple[str, ast.Call]] = []

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Attribute) and node.func.attr == "push_leased":
            self.leased.append((self._here(), node))
        super().visit_Call(node)


def _leased_calls() -> list[tuple[str, str, ast.Call]]:
    out: list[tuple[str, str, ast.Call]] = []
    for path in sorted((REPO / "packages").glob("*/src/**/*.py")):
        visitor = _LeasedCalls()
        visitor.visit(ast.parse(path.read_text(), filename=str(path)))
        out += [(_module(path), where, call) for where, call in visitor.leased]
    return out


def test_only_the_queue_executor_calls_the_leased_push() -> None:
    """p3-r6: `Checkout.push_leased` moves the default branch and PR branches by a leased
    push (R10), which no placement scan sees; its callers are the registry's (review p3-r4),
    all in the queue's executor, so any new one fails until it is declared there. Only the
    landing asks for `--atomic`; every other caller passes the literal `atomic=False`."""
    calls = _leased_calls()
    callers = {(module, where) for module, where, _ in calls}
    assert QUEUE_LEASED_PUSH_CALLERS, "the registry lists no push_leased caller: blind"
    assert all(module == "fr.triage.queue_exec" for module, _ in QUEUE_LEASED_PUSH_CALLERS), (
        "only the wave merge queue's executor pushes leased; argue a new caller in "
        "fr.git_policy.sites"
    )
    assert callers == QUEUE_LEASED_PUSH_CALLERS, (
        f"Checkout.push_leased callers changed: {sorted(callers ^ QUEUE_LEASED_PUSH_CALLERS)}. "
        "Declare each in fr.git_policy.sites, under Checkout.push_leased"
    )
    for module, where, call in calls:
        atomic = next((k.value for k in call.keywords if k.arg == "atomic"), None)
        if (module, where) in QUEUE_ATOMIC_PUSH_CALLERS:
            assert isinstance(atomic, ast.Constant) and atomic.value is True
        else:
            assert isinstance(atomic, ast.Constant) and atomic.value is False, (
                f"{module}.{where} pushes leased without the literal atomic=False"
            )


def test_the_leased_push_scanner_sees_a_call() -> None:
    visitor = _LeasedCalls()
    visitor.visit(ast.parse("def f():\n    c.push_leased([], {}, atomic=True)\n"))
    assert [where for where, _ in visitor.leased] == ["f"]
