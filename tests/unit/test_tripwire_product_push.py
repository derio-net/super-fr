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
from collections.abc import Callable, Mapping
from functools import cache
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


@cache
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


# ---------------------------------------------------------------- a posture is TRUE (p3-r1)

Site = tuple[str, str]

PRIMITIVES: Mapping[str, frozenset[str]] = {
    "terminal-ask": frozenset({"approve", "approve_remote"}),  # RemoteWriteGate / Gate
    "run-ask": frozenset({"require_approval"}),  # fr.git_policy.ask
    "unattended-refused": frozenset({"unattended_hold", "refuse_unattended_under_ask"}),
}
"""What a body of each kind must CALL before its first write: the approval primitive, or a
helper defined in its own module whose body calls one (`_approve_push`, `_approve_sweep`,
`_approve`, `_queue_refusal`). A load is no call, and an approval made only when its gate
is not None counts only for a site in `CONDITIONAL_APPROVAL` (l-tests-r1)."""

GUARDED_BY: Mapping[Site, tuple[Site, str]] = {
    # a write whose own body cannot name the primitive: the function that reaches it (by
    # the name given) approves first, and must itself pass the body check
    ("fr.commands.debt_cmd", "_push"): (("fr.commands.debt_cmd", "archive_pr_cmd"), "_push"),
    ("fr.commands.debt_cmd", "_open_or_refresh"): (
        ("fr.commands.debt_cmd", "archive_pr_cmd"), "_open_or_refresh",
    ),
    ("fr.triage.batch_adopt", "adopt_batch._create"): (
        ("fr.triage.batch_adopt", "adopt_batch"), "_create",
    ),
    # bound at module level as the `open_pr` hook, which only `open_change` calls
    ("fr.config.change", "_forge_open_pr"): (("fr.config.change", "open_change"), "open_pr"),
    # a method: reached as `tree.push(...)`, which no name reading can pin to this class,
    # so its reachability is the registry's word; the guard's body is checked
    ("fr.commands.ops_gate_cmd", "OpsWorkspace.push"): (("fr.ops.gate", "Gate.publish"), "push"),
}  # fmt: skip

CONDITIONAL_APPROVAL: Mapping[Site, str] = {
    ("fr.triage.batch_closeout", "execute"): (
        "`gate` defaults to None for its tests; its one production caller, `fr triage batch "
        "closeout --yes` (`triage_batch_cmd`), always passes the verb's gate and has already "
        "approved both writes before it builds the worktree. The unattended driver never "
        "calls it: it starts a session that runs the verb, and holds a repo whose settings "
        "ask (`unattended_hold`) before it does. "
        "`test_a_conditional_approval_is_always_given_its_gate` checks the caller"
    ),
}
"""Sites whose approval runs only when their gate is not None, each with why that is safe.
Any other site approving only under a None check fails the posture check."""

QUEUE_WRITERS = frozenset(WRITE_SITES[("fr.triage.gitseam", "Checkout.push_leased")].callers)
"""The queue executor's writes: no body of theirs can name the driver's hold, so the hold is
asserted in their caller (`test_the_queue_executor_is_reached_only_behind_the_hold`)."""


class _Functions(ast.NodeVisitor):
    def __init__(self, module: str, out: dict[Site, ast.AST]) -> None:
        self.module, self.out, self.stack = module, out, list[str]()

    def _scoped(self, node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self.stack.append(node.name)
        if not isinstance(node, ast.ClassDef):
            self.out[(self.module, ".".join(self.stack))] = node
        self.generic_visit(node)
        self.stack.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._scoped(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._scoped(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._scoped(node)


def _functions(sources: list[tuple[str, ast.Module]]) -> dict[Site, ast.AST]:
    out: dict[Site, ast.AST] = {}
    for module, tree in sources:
        _Functions(module, out).visit(tree)
    return out


def _own_nodes(node: ast.AST) -> list[ast.AST]:
    """*node*'s subtree without the bodies of the functions nested in it."""
    out: list[ast.AST] = []
    todo = list(ast.iter_child_nodes(node))
    while todo:
        sub = todo.pop()
        out.append(sub)
        if not isinstance(sub, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            todo += ast.iter_child_nodes(sub)
    return out


_NAMES: dict[ast.AST, frozenset[str]] = {}  # keyed by the node itself: it stays alive


def _names(node: ast.AST) -> frozenset[str]:
    """Every name a body loads, nested functions included: bare names and attribute names
    (`gate.approve`)."""
    if node not in _NAMES:
        _NAMES[node] = frozenset(
            sub.id if isinstance(sub, ast.Name) else sub.attr
            for sub in ast.walk(node)
            if isinstance(sub, ast.Name | ast.Attribute)
        )
    return _NAMES[node]


def _call_name(node: ast.Call) -> str | None:
    func = node.func
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)


def _body_nodes(node: ast.AST, *, lambdas: bool) -> list[tuple[ast.AST, tuple[ast.AST, ...]]]:
    """*node*'s subtree, each with its ancestors (outermost first), without the bodies of
    the functions nested in it; a lambda's body only when *lambdas*."""
    out: list[tuple[ast.AST, tuple[ast.AST, ...]]] = []
    todo: list[tuple[ast.AST, tuple[ast.AST, ...]]] = [
        (child, ()) for child in ast.iter_child_nodes(node)
    ]
    while todo:
        sub, above = todo.pop()
        out.append((sub, above))
        if isinstance(sub, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        if isinstance(sub, ast.Lambda) and not lambdas:
            continue
        todo += [(child, (*above, sub)) for child in ast.iter_child_nodes(sub)]
    return out


def _where(node: ast.AST) -> tuple[int, int]:
    return (getattr(node, "lineno", 0), getattr(node, "col_offset", 0))


def _keyed_on_none(call: ast.Call, above: tuple[ast.AST, ...]) -> bool:
    """*call* runs only when the object it approves through is not None: inside an `if`'s
    (or a conditional expression's) branches whose test checks that object against None or
    for truth, or a later operand of `and` / `or` after such a check. The object is the
    call's receiver (`g.approve(...)`) or a bare name it is passed (`_approve(g, ...)`)."""
    keyed = [call.func.value] if isinstance(call.func, ast.Attribute) else []
    keyed += [a for a in call.args if isinstance(a, ast.Name | ast.Attribute)]
    dumps = {ast.dump(k) for k in keyed}
    if not dumps:
        return False

    def checks(test: ast.AST) -> bool:
        if ast.dump(test) in dumps:
            return True
        if isinstance(test, ast.UnaryOp | ast.BoolOp):
            parts = [test.operand] if isinstance(test, ast.UnaryOp) else test.values
            return any(checks(part) for part in parts)
        if isinstance(test, ast.Compare):
            sides = [test.left, *test.comparators]
            none = any(isinstance(x, ast.Constant) and x.value is None for x in sides)
            return none and any(ast.dump(x) in dumps for x in sides)
        return False

    path = (*above, call)
    for parent, child in zip(path, path[1:], strict=False):
        if isinstance(parent, ast.If | ast.IfExp) and child is not parent.test:
            if checks(parent.test):
                return True
        if isinstance(parent, ast.BoolOp) and child in parent.values:
            if any(checks(v) for v in parent.values[: parent.values.index(child)]):
                return True
    return False


def _is_write(node: ast.AST) -> bool:
    """A git push, a push argv or a forge PR creation (what `_Sites` finds)."""
    if isinstance(node, ast.List):
        words = [e.value for e in node.elts[:2] if isinstance(e, ast.Constant)]
        return words[:1] == ["push"] or words == ["git", "push"]
    if not isinstance(node, ast.Call):
        return False
    name = _call_name(node)
    if name in PR_CALLS:
        return True
    runner = isinstance(name, str) and "git" in name.lower()
    return runner and any(isinstance(a, ast.Constant) and a.value == "push" for a in node.args)


def _references(name: str) -> Callable[[ast.AST], bool]:
    """A write reached as *name*: a call of it, or a bare name or attribute load of it."""

    def match(node: ast.AST) -> bool:
        if isinstance(node, ast.Name):
            return node.id == name
        return isinstance(node, ast.Attribute) and node.attr == name

    return match


def _helpers(funcs: Mapping[Site, ast.AST], module: str, base: frozenset[str]) -> set[str]:
    """Functions of *module* whose own body CALLS one of *base* (a load is not a call)."""
    return {
        where.rsplit(".", 1)[-1]
        for (mod, where), fn in funcs.items()
        if mod == module
        and any(
            isinstance(sub, ast.Call) and _call_name(sub) in base
            for sub, _ in _body_nodes(fn, lambdas=False)
        )
    }


def _true_in_body(
    funcs: Mapping[Site, ast.AST],
    site: Site,
    kind: str,
    is_write: Callable[[ast.AST], bool] = _is_write,
    *,
    conditional_ok: bool = False,
) -> bool:
    """*site*'s body CALLS *kind*'s primitive, or a helper of its own module whose body
    calls one, before its first write (*is_write*); never only when the gate it approves
    through is not None, unless *conditional_ok* (`CONDITIONAL_APPROVAL`)."""
    node = funcs.get(site)
    if node is None:
        return False
    base = PRIMITIVES[kind]
    asking = base | (_helpers(funcs, site[0], base) - {site[1].rsplit(".", 1)[-1]})
    writes = [_where(sub) for sub, _ in _body_nodes(node, lambdas=True) if is_write(sub)]
    first = min(writes, default=None)
    for sub, above in _body_nodes(node, lambdas=False):
        if not (isinstance(sub, ast.Call) and _call_name(sub) in asking):
            continue
        if _keyed_on_none(sub, above) and not conditional_ok:
            continue
        if first is None or _where(sub) < first:
            return True
    return False


def _posture_violations(
    funcs: Mapping[Site, ast.AST],
    registry: Mapping[Site, Posture],
    guarded_by: Mapping[Site, tuple[Site, str]],
    asserted_in_caller: frozenset[Site] = frozenset(),
    conditional: frozenset[Site] = frozenset(),
) -> list[str]:
    """Every declared run-ask, terminal-ask or unattended-refused site or caller whose body
    does not honour its kind (see `PRIMITIVES`, `GUARDED_BY`, `CONDITIONAL_APPROVAL`)."""
    out: list[str] = []

    def check(site: Site, kind: str, shared: Site | None = None) -> None:
        if kind not in PRIMITIVES or site in asserted_in_caller:
            return
        ok = site in conditional
        if shared is not None:
            name = shared[1].rsplit(".", 1)[-1]
            if _true_in_body(funcs, site, kind, _references(name), conditional_ok=ok):
                return
            if _true_in_body(funcs, shared, kind, conditional_ok=shared in conditional):
                return  # the gate sits inside the shared primitive itself
        elif _true_in_body(funcs, site, kind, conditional_ok=ok):
            return
        if site in guarded_by:
            guard, via = guarded_by[site]
            if via in _names(funcs.get(guard, ast.Module(body=[], type_ignores=[]))) and (
                _true_in_body(
                    funcs, guard, kind, _references(via), conditional_ok=guard in conditional
                )  # fmt: skip
            ):
                return
            out.append(f"{site} ({kind}): its guard {guard} does not reach it as `{via}` "
                       f"behind a call of {sorted(PRIMITIVES[kind])} first")  # fmt: skip
            return
        out.append(f"{site} is declared {kind} but calls none of {sorted(PRIMITIVES[kind])} "
                   "(nor a helper of its module that calls one) before its first write, "
                   "other than only when its gate is not None")  # fmt: skip

    for site, posture in registry.items():
        check(site, posture.kind)
        for caller, kind in posture.callers.items():
            check(caller, kind, shared=site)
    return out


def _shared_kind_mismatches(registry: Mapping[Site, Posture]) -> list[str]:
    """A shared site's caller declared one kind there and another as a site of its own."""
    return [
        f"{caller} is {kind} as a caller of {site} but {registry[caller].kind} as a site"
        for site, posture in registry.items()
        for caller, kind in posture.callers.items()
        if caller in registry and registry[caller].kind != kind
    ]


def test_every_asking_posture_is_true_in_its_body() -> None:
    """p3-r1 (a): a `terminal-ask` body approves on the terminal, a `run-ask` one asks
    through the run's journal, an `unattended-refused` one reads the driver's hold; or the
    one function that reaches it does (`GUARDED_BY`), or, for a shared site's caller, the
    shared site itself does."""
    funcs = _functions(_sources())
    violations = _posture_violations(
        funcs, WRITE_SITES, GUARDED_BY, QUEUE_WRITERS, frozenset(CONDITIONAL_APPROVAL)
    )
    assert not violations, "a declared posture its code does not honour:\n" + "\n".join(violations)
    for site, (guard, via) in GUARDED_BY.items():
        if "." in site[1]:
            continue  # a method: see GUARDED_BY's comment
        reached = {
            where for module, where in _referencing(via) if module == site[0] and where != site[1]
        }
        assert reached <= {guard[1], "<module>"}, (
            f"{site} is reached as `{via}` from {sorted(reached - {guard[1]})} too, not only "
            f"behind its guard {guard}"
        )


def test_a_conditional_approval_is_always_given_its_gate() -> None:
    """`CONDITIONAL_APPROVAL`'s word, checked: every call of an allowlisted function from
    another module (through a `from <package> import <module> [as alias]`) passes a `gate=`
    that is not the literal None, and nothing imports the function by name."""
    assert CONDITIONAL_APPROVAL, "the allowlist is empty: drop this check with it"
    for (module, func), reason in CONDITIONAL_APPROVAL.items():
        assert reason.strip(), (module, func)
        package, _, leaf = module.rpartition(".")
        calls: list[tuple[str, ast.Call]] = []
        for where, tree in _sources():
            aliases = {
                alias.asname or alias.name
                for node in ast.walk(tree)
                if isinstance(node, ast.ImportFrom) and node.module == package
                for alias in node.names
                if alias.name == leaf
            }
            named = any(
                isinstance(node, ast.ImportFrom) and node.module == module
                and any(a.name == func for a in node.names)
                for node in ast.walk(tree)
            )  # fmt: skip
            assert not named, f"{where} imports {module}.{func} by name: check its gate"
            calls += [
                (where, node) for node in ast.walk(tree)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == func and isinstance(node.func.value, ast.Name)
                and node.func.value.id in aliases
            ]  # fmt: skip
        assert calls, f"nothing calls {module}.{func}: the check is blind"
        for where, call in calls:
            gate = next((k.value for k in call.keywords if k.arg == "gate"), None)
            assert gate is not None and not (
                isinstance(gate, ast.Constant) and gate.value is None
            ), f"{where} calls {module}.{func} without its gate"


def test_a_shared_callers_kind_matches_its_own_entry() -> None:
    """p3-r1 (b): a caller declared as a site of its own has the same kind in both places."""
    assert not _shared_kind_mismatches(WRITE_SITES)


def test_the_queue_executor_is_reached_only_behind_the_hold() -> None:
    """p3-r1: the queue's writes (`QUEUE_WRITERS`) live in `fr.triage.queue_exec`, reached
    only through a `QueueExecutor`, which only `QueueMixin._queue_executor` builds; every
    function asking for one first asks `_queue_refusal` (directly, or through `_queue_gate`,
    whose plan holds a repo before the executor runs), and `_queue_refusal` names the
    driver's hold. Asserted here, in their caller, because no body of theirs can name it."""
    funcs = _functions(_sources())
    queue = "fr.triage.queue_exec"
    imports = {
        alias.name for _, tree in _sources() for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == queue for alias in node.names
    }  # fmt: skip
    for module, where in QUEUE_WRITERS:
        assert module == queue, (module, where)
        if "." in where:
            assert where.startswith("QueueExecutor."), where
            continue
        users = {w for m, w in _referencing(where) if m == queue} - {where}
        assert users and all(w.startswith("QueueExecutor.") for w in users), (
            f"{queue}.{where} is reached outside the QueueExecutor: {sorted(users)}"
        )
        assert where not in imports, f"{queue}.{where} is imported elsewhere"
    built = {
        site for site, node in funcs.items()
        if any(isinstance(c, ast.Call) and getattr(c.func, "id", None) == "QueueExecutor"
               for c in _own_nodes(node))
    }  # fmt: skip
    mixin = ("fr.triage.wave_driver_queue", "QueueMixin._queue_executor")
    assert built == {mixin}, f"QueueExecutor is built outside {mixin}: {sorted(built)}"
    askers = {
        site for site in _referencing("_queue_executor")
        if site != mixin and not site[1].startswith("DriverState")  # the protocol's stub
    }  # fmt: skip
    assert askers, "nothing asks for the queue executor: the check is blind"
    for site in sorted(askers):
        assert _names(funcs[site]) & {"_queue_refusal", "_queue_gate"}, (
            f"{site} asks for the queue executor without `_queue_refusal` or `_queue_gate`"
        )
    refusal = ("fr.triage.wave_driver_queue", "QueueMixin._queue_refusal")
    gate = ("fr.triage.wave_driver_queue", "QueueMixin._queue_gate")
    assert "unattended_hold" in _names(funcs[refusal])
    assert "_queue_refusal" in _names(funcs[gate])


# ---------------------------------------------------------------- the checks see a lie


def _synthetic(src: str) -> dict[Site, ast.AST]:
    return _functions([("m", ast.parse(src))])


@pytest.mark.parametrize("kind", ["terminal-ask", "run-ask", "unattended-refused"])
def test_the_posture_check_fails_a_body_that_does_not_ask(kind: str) -> None:
    funcs = _synthetic("def f():\n    _git(root, 'push', 'origin', b)\n")
    found = _posture_violations(funcs, {("m", "f"): Posture(kind)}, {})
    assert found and kind in found[0]


@pytest.mark.parametrize(
    ("kind", "call"),
    [
        ("terminal-ask", "gate.approve([w])"),
        ("run-ask", "ask.require_approval(r)"),
        ("unattended-refused", "self.unattended_hold(repo)"),
    ],
)
def test_the_posture_check_passes_a_body_that_asks(kind: str, call: str) -> None:
    funcs = _synthetic(f"def f():\n    {call}\n    _git(root, 'push')\n")
    assert _posture_violations(funcs, {("m", "f"): Posture(kind)}, {}) == []


def test_the_posture_check_reads_a_helper_of_the_same_module() -> None:
    funcs = _synthetic(
        "def _ok(g):\n    g.approve([])\ndef f(g):\n    _ok(g)\n    _git(root, 'push')\n"
    )
    assert _posture_violations(funcs, {("m", "f"): Posture("terminal-ask")}, {}) == []


def test_the_posture_check_fails_a_write_before_the_approval() -> None:
    """l-tests-r1: the approval must come before the first write."""
    funcs = _synthetic("def f(g):\n    _git(root, 'push')\n    g.approve([])\n")
    assert _posture_violations(funcs, {("m", "f"): Posture("terminal-ask")}, {})


@pytest.mark.parametrize(
    "body",
    [
        "    if g is not None:\n        g.approve([])\n",
        "    if g:\n        g.approve([])\n",
        "    g is not None and g.approve([])\n",
        "    if g is not None:\n        _ok(g)\n",
    ],
)
def test_the_posture_check_fails_an_approval_only_when_the_gate_is_set(body: str) -> None:
    """l-tests-r1: approving only under a None check passes only an allowlisted site."""
    src = f"def _ok(g):\n    g.approve([])\ndef f(g):\n{body}    _git(root, 'push')\n"
    funcs = _synthetic(src)
    registry = {("m", "f"): Posture("terminal-ask")}
    assert _posture_violations(funcs, registry, {})
    assert _posture_violations(funcs, registry, {}, conditional=frozenset({("m", "f")})) == []


def test_the_posture_check_passes_an_approval_keyed_on_something_else() -> None:
    """`if settings.git.push == "ask": require_approval(...)` is how `fr push` asks."""
    funcs = _synthetic(
        "def f(s):\n    if s.push == 'ask':\n        require_approval(r)\n    _git(root, 'push')\n"
    )
    assert _posture_violations(funcs, {("m", "f"): Posture("run-ask")}, {}) == []


def test_the_posture_check_fails_an_attribute_that_is_never_called() -> None:
    """l-tests-r1: reading `g.approve` is not approving."""
    funcs = _synthetic("def f(g):\n    hook = g.approve\n    _git(root, 'push')\n")
    assert _posture_violations(funcs, {("m", "f"): Posture("terminal-ask")}, {})


def test_the_posture_check_fails_a_helper_that_is_loaded_but_not_called() -> None:
    """l-tests-r1: a same-module helper counts only when the body calls it, and only when
    the helper itself calls the primitive (not when it merely names it)."""
    loaded = _synthetic(
        "def _ok(g):\n    g.approve([])\ndef f(g):\n    x = _ok\n    _git(root, 'push')\n"
    )
    assert _posture_violations(loaded, {("m", "f"): Posture("terminal-ask")}, {})
    naming = _synthetic(
        "def _ok(g):\n    return g.approve\ndef f(g):\n    _ok(g)\n    _git(root, 'push')\n"
    )
    assert _posture_violations(naming, {("m", "f"): Posture("terminal-ask")}, {})


def test_the_posture_check_fails_a_shared_caller_that_writes_before_it_asks() -> None:
    registry = {("m", "p"): Posture("shared", "x", {("m", "c"): "terminal-ask"})}
    late = _synthetic("def p():\n    _git(root, 'push')\ndef c(g):\n    p()\n    g.approve([])\n")
    assert _posture_violations(late, registry, {})
    early = _synthetic("def p():\n    _git(root, 'push')\ndef c(g):\n    g.approve([])\n    p()\n")
    assert _posture_violations(early, registry, {}) == []


def test_the_posture_check_fails_a_shared_caller_that_does_not_ask() -> None:
    funcs = _synthetic("def p():\n    _git(root, 'push')\ndef c():\n    p()\n")
    registry = {("m", "p"): Posture("shared", "x", {("m", "c"): "terminal-ask"})}
    assert _posture_violations(funcs, registry, {})
    asking = _synthetic(
        "def p(g):\n    g.approve_remote(w)\n    _git(root, 'push')\ndef c(g):\n    p(g)\n"
    )
    assert _posture_violations(asking, registry, {}) == []  # the gate sits in the primitive


def test_the_posture_check_fails_a_guard_that_does_not_reach_or_ask() -> None:
    registry = {("m", "w"): Posture("run-ask")}
    guard = {("m", "w"): (("m", "g"), "w")}
    silent = _synthetic("def w():\n    pr_create(r)\ndef g():\n    w()\n")
    assert _posture_violations(silent, registry, guard)  # reaches it, never asks
    elsewhere = _synthetic("def w():\n    pr_create(r)\ndef g():\n    ask.require_approval(r)\n")
    assert _posture_violations(elsewhere, registry, guard)  # asks, never reaches it
    good = _synthetic(
        "def w():\n    pr_create(r)\ndef g():\n    ask.require_approval(r)\n    w()\n"
    )
    assert _posture_violations(good, registry, guard) == []


def test_the_kind_check_fails_a_caller_declared_two_ways() -> None:
    registry = {
        ("m", "p"): Posture("shared", "x", {("m", "c"): "terminal-ask"}),
        ("m", "c"): Posture("unattended-refused"),
    }
    assert _shared_kind_mismatches(registry)
    registry[("m", "c")] = Posture("terminal-ask")
    assert _shared_kind_mismatches(registry) == []
