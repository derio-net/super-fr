"""CI tripwire: only `fr.artifacts.paths` spells an artifact directory (spec 2026-11-04 R1).

R1: "One path resolver, keyed by kind and placement, produces every artifact path. ... A
tripwire refuses a hardcoded artifact path outside it." A literal `docs/superpowers/...`
or `docs/acceptance/...` anywhere else is a path that does not move with the placement.

Caught: a string constant that is not a docstring (f-string parts included) and holds
`docs/superpowers` or `docs/acceptance` or is the bare `"superpowers"` (so a `.name ==
"superpowers"` comparison, or a `"docs" / x` built elsewhere, cannot walk to the root by name;
only a `KIND_DIRS[...]` or `kind_dir(...)` key is exempt). A bare `"acceptance"` is NOT
flagged: it is a feature, section and CLI key in ~75 places, which would need a large
allowlist. Also caught: any
join that puts `docs` straight before `superpowers` or `acceptance` — a `/` chain (also
`root / "docs" / "superpowers/plans"`), `Path("docs") / ...`, `Path("docs", ...)`,
`.joinpath("docs", ...)`, any call's positional arguments, and a tuple or list of
segments. Docstrings and comments are prose, not paths.

`PENDING` lists the modules still allowed a literal. It is empty: plan 3's phase 2 moved
every caller onto the resolver. It may only shrink: an entry with no violation left fails,
so a future exemption is named here, with its reason, and removed with its fix.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, OLD_ARTIFACT_ROOT

pytestmark = pytest.mark.own_artifacts

REPO_ROOT = Path(__file__).resolve().parents[2]
RESOLVER = "fr/artifacts/paths.py"
ACCEPTANCE_ROOT = "docs/acceptance"
# The live root and the old one (spec 2026-12-09-quiet-cutover R48): code spells neither.
_NEEDLES = (ARTIFACT_ROOT, OLD_ARTIFACT_ROOT, ACCEPTANCE_ROOT)


def spells(text: str, needles: tuple[str, ...] = _NEEDLES) -> bool:
    """Does *text* hold one of *needles* as whole path segments? `docs/fr` is a prefix of
    other names (`docs/fr-config.md`), so a needle must end at a segment boundary."""
    return any(re.search(re.escape(n) + r"(?![\w.-])", text) for n in needles)


# Modules (relative to their package's `src/`) still allowed a literal. Empty by design.
PENDING: tuple[str, ...] = ()
FROZEN: tuple[str, ...] = ("fr/placement/old_layout.py",)
"""The reader of a tree that is already written: the names in it do not move with the live ones
(`tests/unit/test_old_layout.py` pins the file)."""


def _docstring_ids(tree: ast.AST) -> set[int]:
    """Every bare string-expression statement: module, class and function docstrings,
    and the attribute docstrings that follow an assignment."""
    return {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    }


def _is_str(node: ast.AST, value: str | None = None) -> bool:
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and (value is None or node.value == value)
    )


_PATH_CALLS = frozenset({"Path", "PurePath", "PurePosixPath", "PosixPath"})


def _call_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def _segments(node: ast.AST) -> list[str | None]:
    """The path segments *node* spells, `None` for any segment not known statically.

    A string splits on `/`; a `/`-join, a `Path(...)` and a `.joinpath(...)` concatenate
    their parts. Anything else is one unknown segment."""
    if _is_str(node):
        assert isinstance(node, ast.Constant)
        return [part for part in node.value.split("/") if part] or [None]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return _segments(node.left) + _segments(node.right)
    joined = _static_str(node)
    if joined is not None:  # `"docs" + "/" + "superpowers"`
        return _segments(ast.Constant(value=joined))
    if isinstance(node, ast.Call):
        name = _call_name(node)
        if (
            name == "join"
            and isinstance(node.func, ast.Attribute)
            and _is_str(node.func.value, "/")
            and len(node.args) == 1
            and isinstance(node.args[0], (ast.Tuple, ast.List))
        ):  # `"/".join(["docs", "superpowers"])`
            return [seg for elt in node.args[0].elts for seg in _segments(elt)]
        if name == "joinpath" and isinstance(node.func, ast.Attribute):
            return _segments(node.func.value) + _arg_segments(node)
        if name in _PATH_CALLS:
            return _arg_segments(node)
    return [None]


def _arg_segments(node: ast.Call) -> list[str | None]:
    return [seg for arg in node.args for seg in _segments(arg)]


def _static_str(node: ast.AST) -> str | None:
    """The string *node* spells when it is built only from constants joined by `+`."""
    if _is_str(node):
        assert isinstance(node, ast.Constant)
        return str(node.value)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _static_str(node.left), _static_str(node.right)
        return None if left is None or right is None else left + right
    return None


# A bare `"superpowers"` is the artifact root's own name: a kind-dir lookup key
# (`KIND_DIRS["superpowers"]`, `kind_dir("superpowers", ...)`, the layout's
# `repo_rel("superpowers")`) is the one legitimate use.
_KEY_CALLS = frozenset({"kind_dir", "shell_name", "repo_rel", "path", "rel"})  # `layout.path(kind)`


def _key_ids(tree: ast.AST) -> set[int]:
    """Ids of the string constants that are kind-table keys, not path segments."""
    out: set[int] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Name)
            and node.value.id == "KIND_DIRS"
        ):
            out.add(id(node.slice))
        elif isinstance(node, ast.Call) and _call_name(node) in _KEY_CALLS and node.args:
            out.add(id(node.args[0]))
        elif (
            isinstance(node, ast.Call)
            and _call_name(node) in ("below", "path_in", "_in")
            and len(node.args) > 1
        ):
            out.add(id(node.args[1]))  # `below(root, kind)`
    return out


def _pairs(trees: tuple[str, ...]) -> frozenset[tuple[str, str]]:
    """The `(head, tail)` first two segments of each artifact tree, for a join to match."""
    return frozenset(
        (parts[0], parts[1]) for parts in (tree.split("/") for tree in trees) if len(parts) > 1
    )


def _artifact_join(segments: list[str | None], trees: tuple[str, ...] = _NEEDLES) -> str | None:
    """`"docs" / <segment>` when *segments* hold a tree's head then its next segment."""
    pairs = _pairs(trees)
    for here, after in zip(segments, segments[1:]):
        if (here, after) in pairs:
            return f'"{here}" / {after!r}'
    return None


def violations(
    source: str, root: str | None = None, *, acceptance: bool = True
) -> list[tuple[int, str]]:
    """`(line, what)` for every artifact-path literal in *source*, one per line.

    Caught: a string constant that is not a docstring, and any join that puts `docs`
    before an artifact segment: a `/` chain, `Path(...)`, `.joinpath(...)`, any call's
    positional arguments (`os.path.join`) and a tuple or list of segments. *root* is the
    artifact root whose spelling is refused (default: `ARTIFACT_ROOT` and `OLD_ARTIFACT_ROOT`),
    beside `docs/acceptance` unless *acceptance* is false. A string that is exactly a root's
    last segment is refused too, but for the live root's `fr`, an ordinary word in fr's
    source."""
    roots = (root,) if root is not None else (ARTIFACT_ROOT, OLD_ARTIFACT_ROOT)
    needles = (*roots, ACCEPTANCE_ROOT) if acceptance else roots
    bare = {r.rsplit("/", 1)[-1] for r in roots if root is not None or r == OLD_ARTIFACT_ROOT}
    tree = ast.parse(source)
    docs = _docstring_ids(tree)
    keys = _key_ids(tree)
    found: dict[int, str] = {}
    for node in ast.walk(tree):
        what: str | None = None
        if _is_str(node) and id(node) not in docs:
            assert isinstance(node, ast.Constant)
            if spells(node.value, needles) or (node.value in bare and id(node) not in keys):
                what = repr(node.value)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.Add)):
            what = _artifact_join(_segments(node), needles)
        elif isinstance(node, ast.Call):
            what = _artifact_join(_segments(node), needles) or _artifact_join(
                _arg_segments(node), needles
            )
        elif isinstance(node, (ast.Tuple, ast.List)):
            what = _artifact_join([seg for elt in node.elts for seg in _segments(elt)], needles)
        if what is not None:
            found.setdefault(getattr(node, "lineno", 0), what)
    return sorted(found.items())


def _modules() -> dict[str, Path]:
    out: dict[str, Path] = {}
    for src in sorted(REPO_ROOT.glob("packages/*/src")):
        for path in sorted(src.rglob("*.py")):
            out[path.relative_to(src).as_posix()] = path
    return out


def _violating() -> dict[str, list[tuple[int, str]]]:
    out = {}
    for rel, path in _modules().items():
        if rel == RESOLVER:
            continue
        found = violations(path.read_text())
        if found:
            out[rel] = found
    return out


def test_no_artifact_path_literal_outside_the_resolver() -> None:
    offenders = {rel: v for rel, v in _violating().items() if rel not in (*PENDING, *FROZEN)}
    assert not offenders, (
        "artifact paths spelled outside fr.artifacts.paths (use kind_dir / KIND_DIRS):\n"
        + "\n".join(f"  {rel}:{line} {what}" for rel, v in offenders.items() for line, what in v)
    )


def test_pending_only_shrinks() -> None:
    violating = _violating()
    stale = [rel for rel in PENDING if rel not in violating]
    assert not stale, f"no literal left in these PENDING modules; remove them: {stale}"
    modules = _modules()
    assert all(rel in modules for rel in PENDING)
    assert list(PENDING) == sorted(set(PENDING)), "keep PENDING sorted and unique"


def test_the_resolver_itself_holds_the_literals() -> None:
    assert violations(_modules()[RESOLVER].read_text())


_PLANTED = '''
"""Module docstring naming docs/superpowers/plans is prose."""
from pathlib import Path

# a comment naming docs/acceptance/features is prose too
X = "docs/superpowers/runs"
Y = Path("/r") / "docs" / "acceptance" / "features"


def f(root):
    """docs/superpowers/specs in a docstring is fine."""
    return root / "docs" / "superpowers"


Z = f"{1}docs/acceptance/{2}"
'''


def test_the_detector_finds_both_forms_and_skips_prose() -> None:
    lines = [line for line, _ in violations(_PLANTED)]
    assert lines == [6, 7, 12, 15]


_PLANTED_OTHER_FORMS = """
from pathlib import Path
import os

A = Path("docs") / "superpowers"
B = Path("docs", "superpowers")
C = root.joinpath("docs", "superpowers")
D = ("docs", "superpowers", "plans")
E = ["docs", "acceptance"]
F = root / "docs" / "superpowers/plans"
G = os.path.join(root, "docs", "acceptance")
H = Path(root, "docs") / "acceptance" / "features"
"""


def test_the_detector_finds_every_other_join_form() -> None:
    lines = [line for line, _ in violations(_PLANTED_OTHER_FORMS)]
    assert lines == [5, 6, 7, 8, 9, 10, 11, 12]


def test_the_scanner_takes_the_root_as_a_parameter() -> None:
    planted = 'A = "docs/x/plans"\nB = root / "docs" / "x"\nC = "docs/superpowers"\n'
    assert [line for line, _ in violations(planted, "docs/x")] == [1, 2]
    assert [line for line, _ in violations(planted)] == [3]


def test_the_detector_flags_the_new_root_and_the_old_one() -> None:
    planted = (
        'A = "docs/fr/plans"\n'
        'B = root / "docs" / "fr"\n'
        'C = "docs/superpowers/runs"\n'
        'D = root / "docs" / "superpowers"\n'
        'E = "docs/fr-config.md"\n'
        'F = "fr"\n'
    )
    assert [line for line, _ in violations(planted)] == [1, 2, 3, 4]


def test_a_docs_join_not_followed_by_an_artifact_segment_is_fine() -> None:
    assert violations('P = root / "docs" / "explainers"\nQ = "docs/reference/cli.md"\n') == []
    assert violations('T = ("docs", "explainers")\nU = Path("docs", "reference")\n') == []


_PLANTED_NEW_FORMS = """
from fr.artifacts.paths import KIND_DIRS, kind_dir

OK1 = KIND_DIRS["superpowers"]
OK2 = kind_dir("superpowers", space)
A = "docs" + "/superpowers"
B = "docs/" + "super" + "powers"
C = "/".join(["docs", "superpowers"])
D = "/".join(("docs", "acceptance"))
E = p.name == "superpowers"
F = os.path.join(root, "docs", "superpowers")
G = parts[i] == "superpowers"
"""


def test_the_detector_finds_concatenation_joins_and_a_bare_superpowers() -> None:
    lines = [line for line, _ in violations(_PLANTED_NEW_FORMS)]
    # B spells no whole `docs/superpowers` constant: only its joined static string does.
    assert lines == [6, 7, 8, 9, 10, 11, 12]


# --- a placement-bound directory joined to a raw root (review p3-r1) ---------------------
#
# R1: "every caller asks the resolver for the ROOT as well as the layout". Phase 2 left
# `repo_root / RUNS_REL`-style joins, which under quiet write into the product checkout.
# Caught: a `/` whose right side is `KIND_DIRS[<kind>]` (or `Path(...)` of it, or a module
# constant built from one, in any module) for a placement-bound kind, and whose left side
# is not the resolver's answer: a call to one of `_ROOT_CALLS`, or a name bound from one
# (assigned, or iterated over) in the same module. Repo configuration kinds
# (`fr.artifacts.paths.CONFIG_KINDS`) are read from the configuration space everywhere.
# A root that is ALREADY an artifact root by construction (an exported tree, the root an
# artifact's own path names) says so with `paths.below(root, kind)`.

_ROOT_CALLS = frozenset(
    {"artifact_root", "feature_root", "feature_roots", "search_roots", "feature_roots_of"}
)
"""The resolver's root answers; `feature_roots_of` (fr.acceptance.logical) is
`paths.feature_roots(paths.space_for(root))` as a tuple."""


def _named_kind(node: ast.AST) -> ast.expr | None:
    """The kind a `repo_rel(<kind>, ...)` call asks `fr.artifacts.layout` to name: the same
    relative path `KIND_DIRS[<kind>]` starts."""
    asks = isinstance(node, ast.Call) and _call_name(node) == "repo_rel"
    return node.args[0] if asks and node.args else None  # type: ignore[attr-defined]


def _kind_keys(node: ast.AST) -> set[str]:
    named = {
        kind.value
        for n in ast.walk(node)
        if isinstance(kind := _named_kind(n), ast.Constant) and isinstance(kind.value, str)
    }
    return named | {
        n.slice.value
        for n in ast.walk(node)
        if isinstance(n, ast.Subscript)
        and (
            (isinstance(n.value, ast.Name) and n.value.id == "KIND_DIRS")
            or (isinstance(n.value, ast.Attribute) and n.value.attr == "KIND_DIRS")
        )
        and isinstance(n.slice, ast.Constant)
        and isinstance(n.slice.value, str)
    }


def _bound_kinds(keys: set[str]) -> bool:
    from fr.artifacts.paths import CONFIG_KINDS

    return any(k not in CONFIG_KINDS for k in keys)


def _bound_constants(trees: dict[str, ast.Module]) -> set[str]:
    """Module-level names, in any module, assigned a placement-bound `KIND_DIRS` path, or
    a path derived from such a name (`.as_posix()`, a `/` or `+`, an f-string, a tuple or
    list holding one), to a fixed point: `FRAGMENTS_REL = FRAGMENTS_DIR.as_posix()`."""
    assigns: list[tuple[ast.expr, list[str]]] = []
    for tree in trees.values():
        for node in tree.body:
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets = [node.target]
            else:
                continue
            assigns.append((node.value, [t.id for t in targets if isinstance(t, ast.Name)]))
    names: set[str] = set()
    while True:
        more = set(names)
        for value, targets in assigns:
            over = value.elts if isinstance(value, (ast.Tuple, ast.List)) else [value]
            if _bound_kinds(_kind_keys(value)) or any(_builds_bound_path(v, names) for v in over):
                more |= set(targets)
        if more == names:
            return names
        names = more


def _resolved_names(tree: ast.AST) -> set[str]:
    """Names bound from a resolver call in *tree*: `x = artifact_root(...)`, `for x in
    feature_roots(...)`, a comprehension over one."""

    def from_resolver(value: ast.AST | None) -> bool:
        return isinstance(value, ast.Call) and _call_name(value) in _ROOT_CALLS

    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and from_resolver(node.value):
            out |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        elif isinstance(node, (ast.For, ast.comprehension)) and from_resolver(node.iter):
            if isinstance(node.target, ast.Name):
                out.add(node.target.id)
    return out


def _right_is_bound(node: ast.AST, constants: set[str]) -> bool:
    if isinstance(node, ast.Name):
        return node.id in constants
    if isinstance(node, ast.Attribute):
        return node.attr in constants
    if isinstance(node, ast.Call) and _call_name(node) in _PATH_CALLS and len(node.args) == 1:
        return _right_is_bound(node.args[0], constants)
    if (kind := _named_kind(node)) is not None:
        return not isinstance(kind, ast.Constant) or _bound_kinds({str(kind.value)})
    if isinstance(node, ast.Subscript) and _is_kind_table(node.value):
        # `KIND_DIRS[kind]`: a variable key may name any kind, placement-bound included.
        if not (isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str)):
            return True
    return _bound_kinds(_kind_keys(node)) and isinstance(node, ast.Subscript)


def _is_kind_table(node: ast.AST) -> bool:
    return (isinstance(node, ast.Name) and node.id == "KIND_DIRS") or (
        isinstance(node, ast.Attribute) and node.attr == "KIND_DIRS"
    )


_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def _own_nodes(scope: ast.AST) -> list[ast.AST]:
    """The nodes of *scope*, not descending into a nested function or lambda."""
    out: list[ast.AST] = []
    todo = list(ast.iter_child_nodes(scope))
    while todo:
        node = todo.pop()
        out.append(node)
        if not isinstance(node, _SCOPES):
            todo.extend(ast.iter_child_nodes(node))
    return out


def _scopes(tree: ast.AST, constants: set[str]) -> list[tuple[list[ast.AST], set[str]]]:
    """`(nodes, constants)` per scope: the module, then each function and lambda, whose
    parameters shadow a constant of the same name. A local name is judged in its own
    scope only, so a parameter `path` is not the `path` another function built."""
    out = [(_own_nodes(tree), set(constants))]
    for scope in ast.walk(tree):
        if isinstance(scope, _SCOPES):
            a = scope.args
            params = {x.arg for x in [*a.posonlyargs, *a.args, *a.kwonlyargs]}
            params |= {x.arg for x in (a.vararg, a.kwarg) if x is not None}
            out.append((_own_nodes(scope), constants - params))
    return out


def _looped_names(nodes: list[ast.AST], constants: set[str]) -> set[str]:
    """Names a `for` or a comprehension binds while iterating a placement-bound constant,
    or a literal tuple or list holding one: `for rel in (SPECS_REL, ARCHIVED_REL)`."""
    out: set[str] = set()
    for node in nodes:
        if not isinstance(node, (ast.For, ast.comprehension)):
            continue
        it = node.iter
        over = it.elts if isinstance(it, (ast.Tuple, ast.List)) else [it]
        if isinstance(node.target, ast.Name) and any(_right_is_bound(e, constants) for e in over):
            out.add(node.target.id)
    return out


def raw_root_joins(source: str, constants: set[str]) -> list[tuple[int, str]]:
    tree = ast.parse(source)
    resolved = _resolved_names(tree)
    found = []
    for nodes, scoped in _scopes(tree, constants):
        bound = scoped | _looped_names(nodes, scoped)
        for node in nodes:
            if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)):
                continue
            if not _right_is_bound(node.right, bound):
                continue
            left = node.left
            if isinstance(left, ast.Call) and _call_name(left) in _ROOT_CALLS:
                continue
            if isinstance(left, ast.Name) and left.id in resolved:
                continue
            found.append((node.lineno, f"{ast.unparse(left)} / {ast.unparse(node.right)}"))
    return sorted(set(found))


_GIT_READERS = frozenset(
    {"show", "list_dir", "snapshot_paths", "exists_at", "first_add", "_last_commit",
     "read_file_at_ref"}
)  # fmt: skip
"""Calls that read a path at a git ref (or the forge's copy of one): an artifact path
built by hand and handed to one does not move with the placement (R2)."""


def _is_git_call(node: ast.Call) -> bool:
    name = _call_name(node) or ""
    return (
        name in _GIT_READERS
        or name in ("git", "_git")
        or name.startswith(("git_", "_git_"))
        or name.endswith("_git")
    )


def _builds_bound_path(node: ast.AST, constants: set[str]) -> bool:
    """An artifact path spelled from a placement-bound name: the name itself (a constant,
    or a local bound from one), `str(...)`/`Path(...)` or `.as_posix()` of one, a `/` or
    `+` chain holding one, or an f-string interpolating one."""
    if _right_is_bound(node, constants):
        return True
    if isinstance(node, ast.JoinedStr):
        return any(
            isinstance(part, ast.FormattedValue) and _builds_bound_path(part.value, constants)
            for part in node.values
        )
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Div)):
        return any(_builds_bound_path(side, constants) for side in (node.left, node.right))
    if isinstance(node, ast.Call):
        name = _call_name(node)
        if name in ("str", "as_posix", *_PATH_CALLS):
            inner = node.func.value if name == "as_posix" else (node.args or [None])[0]
            return inner is not None and _builds_bound_path(inner, constants)  # type: ignore[attr-defined]
    return False


def _path_names(nodes: list[ast.AST], constants: set[str]) -> set[str]:
    """*constants*, the names a loop binds over them, and every local of the scope
    assigned a path built from one (to a fixed point): `path = f"{RUNS_DIR}/{name}"`."""
    names = constants | _looped_names(nodes, constants)
    while True:
        more = set(names)
        for node in nodes:
            if isinstance(node, ast.Assign) and _builds_bound_path(node.value, names):
                more |= {t.id for t in node.targets if isinstance(t, ast.Name)}
            elif isinstance(node, (ast.For, ast.comprehension)) and _right_is_bound(
                node.iter, names
            ):
                if isinstance(node.target, ast.Name):
                    more.add(node.target.id)
        if more == names:
            return names
        names = more


_GIT_SUBCOMMANDS = frozenset(
    {"ls-tree", "show", "cat-file", "log", "rev-parse", "rev-list", "diff", "ls-files",
     "archive", "blame", "grep", "merge-base", "add", "rm", "mv", "checkout", "status",
     "commit", "restore"}
)  # fmt: skip
"""A literal argv starting with one of these is a git argv even without `"git"` first:
`run(["ls-tree", sha, "--", path])` through a git runner (acceptance/fold.py)."""


def _is_git_argv(node: ast.List | ast.Tuple) -> bool:
    first = node.elts[0] if node.elts else None
    return first is not None and (
        _is_str(first, "git")
        or (isinstance(first, ast.Constant) and first.value in _GIT_SUBCOMMANDS)
    )


def _flat(nodes: list[ast.expr]) -> list[ast.expr]:
    """*nodes* with one level of tuple, list or starred literal opened."""
    out: list[ast.expr] = []
    for node in nodes:
        inner = node.value if isinstance(node, ast.Starred) else node
        out.extend(inner.elts if isinstance(inner, (ast.Tuple, ast.List)) else [inner])
    return out


def git_path_uses(source: str, constants: set[str]) -> list[tuple[int, str]]:
    """`(line, what)` for every artifact path built from a placement-bound constant (an
    f-string or a `+`) and passed to a git read (`_GIT_READERS`, a `git*` call) or placed
    in a `["git", ...]` argv."""
    tree = ast.parse(source)
    found: set[tuple[int, str]] = set()
    for nodes, scoped in _scopes(tree, constants):
        names = _path_names(nodes, scoped)

        def check(candidates: list[ast.expr], names: set[str] = names) -> None:
            for node in _flat(candidates):
                if _builds_bound_path(node, names):
                    found.add((node.lineno, ast.unparse(node)))

        for node in nodes:
            if isinstance(node, ast.Call) and _is_git_call(node):
                check([*node.args, *(kw.value for kw in node.keywords)])
            elif isinstance(node, (ast.List, ast.Tuple)) and _is_git_argv(node):
                check(list(node.elts))
    return sorted(found)


def reader_offences(rel: str, source: str, constants: set[str]) -> list[tuple[int, str]]:
    """Both R2 forms in module *rel* (relative to its package's `src/`); none inside
    `fr/artifacts/`, which is where an artifact path is legitimately built."""
    if rel.startswith("fr/artifacts/"):
        return []
    return sorted(set(raw_root_joins(source, constants)) | set(git_path_uses(source, constants)))


# Modules (relative to their package's `src/`) that still build an artifact path by hand
# (R2), as the scanner gave them when plan 2026-12-07-readers-and-closeout phase 1 added
# it. A phase that converts one removes it; an entry that is clean fails, so the list
# only shrinks.
PENDING_READERS: tuple[str, ...] = (
    # No phase of plan readers-and-closeout converts archive.py, acceptance_cmd.py,
    # push_cmd.py, isolation/local.py or isolation/preserve.py: the plan journal's owed
    # entry `pending-readers-unplanned` names them; acceptance/fold.py (its own tip's
    # fragment listing, found by review p1-r3) is named by `pending-readers-unplanned-fold`.
    "fr/acceptance/fold.py",  # ls-tree/cat-file of FRAGMENTS_REL at a tip: owed, not planned
    "fr/archive.py",  # the plan archive reads PLANS_REL at a ref
    "fr/commands/acceptance_cmd.py",  # the retired matrix, read at a ref
    "fr/isolation/local.py",  # held module (1734 of 1735 lines): owed, not planned
    "fr/isolation/preserve.py",  # a run cursor at the default ref: owed, not planned
)


def _raw_root_offenders() -> dict[str, list[tuple[int, str]]]:
    trees = {rel: ast.parse(path.read_text()) for rel, path in _modules().items()}
    constants = _bound_constants(trees)
    out = {}
    for rel, path in _modules().items():
        if rel == RESOLVER:
            continue
        found = reader_offences(rel, path.read_text(), constants)
        if found:
            out[rel] = found
    return out


def test_pending_readers_only_shrink() -> None:
    """R2: an entry the scanner no longer flags must go, so the list only shrinks."""
    flagged = _raw_root_offenders()
    stale = [rel for rel in PENDING_READERS if rel not in flagged]
    assert not stale, f"these PENDING_READERS build no artifact path by hand now; remove: {stale}"
    assert all(rel in _modules() for rel in PENDING_READERS)
    assert list(PENDING_READERS) == sorted(set(PENDING_READERS)), "keep it sorted and unique"


def test_no_placement_bound_directory_is_joined_to_a_raw_root() -> None:
    offenders = {rel: v for rel, v in _raw_root_offenders().items() if rel not in PENDING_READERS}
    assert not offenders, (
        "a placement-bound artifact directory joined to a raw root, or an artifact path "
        "handed to git (ask the resolver: artifact_root(root) / X, feature_roots(...), "
        "paths.below(root, kind) for a root that already is one, or fr.artifacts.view for "
        "a read at a ref):\n"
        + "\n".join(f"  {rel}:{line} {what}" for rel, v in offenders.items() for line, what in v)
    )


_PLANTED_JOINS = """
from pathlib import Path
from fr.artifacts.paths import KIND_DIRS, artifact_root, feature_roots

RUNS_REL = Path(KIND_DIRS["run"])
WORKFLOWS_REL = Path(KIND_DIRS["workflow"])


def f(repo_root):
    a = repo_root / RUNS_REL
    b = artifact_root(repo_root) / RUNS_REL
    base = artifact_root(repo_root)
    c = base / RUNS_REL
    d = repo_root / WORKFLOWS_REL
    e = repo_root / KIND_DIRS["plan"]
    for froot in feature_roots(space):
        g = froot / KIND_DIRS["plan"]
    h = Path(repo_root) / Path(KIND_DIRS["spec"])
"""


def test_the_join_detector_reads_a_name_the_layout_gives() -> None:
    """`repo_rel("run")` is `KIND_DIRS["run"]` by another name."""
    planted = (
        "RUNS = Path(repo_rel('run'))\n"
        "FLOWS = Path(repo_rel('workflow'))\n"
        "a = repo_root / RUNS\n"
        "b = repo_root / repo_rel('plan', slug)\n"
        "c = repo_root / FLOWS\n"
        "d = git(root, 'show', f'{ref}:{RUNS}')\n"
    )
    constants = _bound_constants({"m": ast.parse(planted)})
    assert constants == {"RUNS", "a", "b"}
    assert [line for line, _ in reader_offences("fr/m.py", planted, {"RUNS"})] == [3, 4, 6]


def test_the_join_detector_finds_raw_roots_and_spares_the_resolver() -> None:
    constants = _bound_constants({"m": ast.parse(_PLANTED_JOINS)})
    assert constants == {"RUNS_REL"}
    lines = [line for line, _ in raw_root_joins(_PLANTED_JOINS, constants)]
    assert lines == [10, 15, 18]


# --- the shell hooks and the OpenCode plugin (plan 3 phase 6, R1 shell side) -------------
#
# The hooks and the TypeScript plugin cannot import `fr.artifacts.paths`: they ask
# `fr settings paths --shell|--json`. A literal `docs/superpowers` or `docs/acceptance`
# there is a path that does not move with the placement, so it is allowed only on the
# documented `fr`-absent fallback line, which says so: `# fr-paths-fallback` (shell) or
# `// fr-paths-fallback` (TypeScript), on the line itself or the one above it. Comments
# are prose, not paths. The marker is not self-asserting (review p6-r6): each exempt line
# is PINNED below, by file and exact text, so a new marked line fails until it is argued
# for in a diff to this map.

_FALLBACK_MARK = "fr-paths-fallback"
FALLBACK_LINES: dict[str, list[str]] = {
    "plugins/super-fr/hooks/fr-acceptance-nag.sh": [
        'acceptance_dir="$repo_root/docs/acceptance" # fr-paths-fallback',
    ],
    "plugins/super-fr/hooks/lib/fr-isolation-decision.sh": [
        '[ -d "$1/docs/fr/plans" ] && return 0  # fr-paths-fallback',
        '[ -d "$1/docs/fr/implemented/plans" ] && return 0  # fr-paths-fallback',
        '[ -d "$1/docs/fr/archived-plans" ] && return 0  # fr-paths-fallback',
        '[ -d "$1/docs/superpowers/plans" ] && return 0  # fr-paths-fallback',
        '[ -d "$1/docs/superpowers/implemented/plans" ] && return 0  # fr-paths-fallback',
        '[ -d "$1/docs/superpowers/archived-plans" ] && return 0  # fr-paths-fallback',
    ],
    "packages/fr-harness-core/src/marker.ts": [
        "if (isDir(`${toplevel}/docs/fr/plans`)) return true; // fr-paths-fallback",
        "if (isDir(`${toplevel}/docs/fr/implemented/plans`)) return true; // fr-paths-fallback",  # noqa: E501
        "if (isDir(`${toplevel}/docs/fr/archived-plans`)) return true; // fr-paths-fallback",  # noqa: E501
        "if (isDir(`${toplevel}/docs/superpowers/plans`)) return true; // fr-paths-fallback",
        "if (isDir(`${toplevel}/docs/superpowers/implemented/plans`)) return true; // fr-paths-fallback",  # noqa: E501
        "if (isDir(`${toplevel}/docs/superpowers/archived-plans`)) return true; // fr-paths-fallback",  # noqa: E501
    ],
    "packages/fr-harness-core/src/nag.ts": [
        'return join(root, "docs", "acceptance"); // fr-paths-fallback',
    ],
}
"""Every line the fallback marker may exempt, stripped of indentation."""
_SEGMENT_JOIN = re.compile(r"""["']docs["']\s*,\s*["'](?:fr|superpowers|acceptance)["']""")


def _shell_code(source: str) -> list[tuple[int, str]]:
    """`(line, text)` of each shell line with whole-line comments dropped."""
    return [
        (i, line)
        for i, line in enumerate(source.splitlines(), 1)
        if not line.lstrip().startswith("#")
    ]


def _ts_code(source: str) -> list[tuple[int, str]]:
    """`(line, text)` with `//` line comments and `/* */` blocks (JSDoc too) dropped, by
    a string-aware scan (review p6-r6): a `//` or `/*` inside a '…', "…" or `…` literal
    (a URL) is code, not a comment. Every line is kept, blanked where it was comment, so
    numbering holds."""
    lines: list[str] = []
    cur: list[str] = []
    state: str | None = None  # None, a quote character, or "block"
    i, n = 0, len(source)
    while i < n:
        c = source[i]
        if c == "\n":
            lines.append("".join(cur))
            cur = []
            if state in ("'", '"'):
                state = None  # an unterminated plain string ends with its line
            i += 1
            continue
        if state == "block":
            if source.startswith("*/", i):
                state = None
                i += 2
            else:
                i += 1
            continue
        if state is not None:
            cur.append(c)
            if c == "\\" and i + 1 < n and source[i + 1] != "\n":
                cur.append(source[i + 1])
                i += 2
                continue
            if c == state:
                state = None
            i += 1
            continue
        if source.startswith("//", i):
            j = source.find("\n", i)
            i = n if j == -1 else j
            continue
        if source.startswith("/*", i):
            state = "block"
            i += 2
            continue
        if c in "'\"`":
            state = c
        cur.append(c)
        i += 1
    lines.append("".join(cur))
    return list(enumerate(lines, 1))


def _fallback_violations(
    source: str, lines: list[tuple[int, str]], allowed: list[str]
) -> list[int]:
    """Lines spelling an artifact path that are not a PINNED fallback line (*allowed*,
    stripped texts) carrying the marker on the line or alone on the comment line above."""
    raw = source.splitlines()
    pinned = set(allowed)
    found = []
    for number, text in lines:
        if not (spells(text) or _SEGMENT_JOIN.search(text)):
            continue
        here = raw[number - 1] if number <= len(raw) else ""
        above = raw[number - 2] if number >= 2 else ""
        # the marker on the line itself, or alone on a comment line just above it
        above_alone = above.lstrip().startswith(("#", "//")) and _FALLBACK_MARK in above
        if (_FALLBACK_MARK in here or above_alone) and here.strip() in pinned:
            continue
        found.append(number)
    return found


def shell_violations(source: str, allowed: list[str]) -> list[int]:
    return _fallback_violations(source, _shell_code(source), allowed)


def ts_violations(source: str, allowed: list[str]) -> list[int]:
    return _fallback_violations(source, _ts_code(source), allowed)


def _hook_scripts() -> list[Path]:
    return sorted((REPO_ROOT / "plugins" / "super-fr" / "hooks").rglob("*.sh"))


# Every TypeScript package fr ships (spec 2026-12-15-omp-harness §B): the OpenCode plugin,
# the harness-neutral core both adapters import, and the omp extension. A missing package
# contributes nothing; the OpenCode plugin and the core always exist.
TS_SOURCE_DIRS = ("fr-opencode-plugin", "fr-harness-core", "fr-omp-extension")


def _plugin_sources() -> list[Path]:
    return sorted(
        path
        for package in TS_SOURCE_DIRS
        for path in (REPO_ROOT / "packages" / package / "src").rglob("*.ts")
    )


def test_no_hook_spells_an_artifact_path_outside_the_fallback() -> None:
    offenders = {
        rel: shell_violations(path.read_text(), FALLBACK_LINES.get(rel, []))
        for path in _hook_scripts()
        for rel in [path.relative_to(REPO_ROOT).as_posix()]
    }
    offenders = {rel: lines for rel, lines in offenders.items() if lines}
    assert not offenders, (
        "artifact paths spelled in a hook (ask `fr settings paths --shell`; the fr-absent "
        f"fallback line carries `# {_FALLBACK_MARK}`): {offenders}"
    )


def test_no_plugin_source_spells_an_artifact_path_outside_the_fallback() -> None:
    offenders = {
        rel: ts_violations(path.read_text(), FALLBACK_LINES.get(rel, []))
        for path in _plugin_sources()
        for rel in [path.relative_to(REPO_ROOT).as_posix()]
    }
    offenders = {rel: lines for rel, lines in offenders.items() if lines}
    assert not offenders, (
        "artifact paths spelled in the OpenCode plugin (ask `fr settings paths --json`; the "
        f"fr-absent fallback line carries `// {_FALLBACK_MARK}`): {offenders}"
    )


def test_every_pinned_fallback_line_exists_exactly_once() -> None:
    """The pin is not stale: each exempt line is still in its file, once, marked."""
    for rel, texts in FALLBACK_LINES.items():
        lines = [line.strip() for line in (REPO_ROOT / rel).read_text().splitlines()]
        for text in texts:
            assert _FALLBACK_MARK in text, (rel, text)
            assert lines.count(text) == 1, f"{rel}: pinned fallback line not found once: {text}"


_PLANTED_SHELL = """\
# a comment naming docs/superpowers/plans is prose
[ -d "$1/docs/superpowers/plans" ] && return 0  # fr-paths-fallback
x="$root/docs/acceptance/features"
# fr-paths-fallback
y="$root/docs/acceptance"
z="$root/docs/superpowers"
"""


_PLANTED_SHELL_PINNED = [
    '[ -d "$1/docs/superpowers/plans" ] && return 0  # fr-paths-fallback',
    'y="$root/docs/acceptance"',
]


def test_the_shell_detector_allows_only_marked_lines() -> None:
    assert shell_violations(_PLANTED_SHELL, _PLANTED_SHELL_PINNED) == [3, 6]


def test_a_marked_line_that_is_not_pinned_is_a_violation() -> None:
    """Review p6-r6: the marker alone exempts nothing."""
    assert shell_violations(_PLANTED_SHELL, []) == [2, 3, 5, 6]


_PLANTED_TS = """\
// a comment naming docs/superpowers/plans is prose
/** and so is a docblock naming docs/acceptance */
const a = join(root, "docs", "acceptance"); // fr-paths-fallback
const b = `${root}/docs/superpowers/plans`;
const c = join(
  root, "docs", "superpowers", "plans");
// fr-paths-fallback
const d = "docs/acceptance";
"""


_PLANTED_TS_PINNED = [
    'const a = join(root, "docs", "acceptance"); // fr-paths-fallback',
    'const d = "docs/acceptance";',
]


def test_the_ts_detector_allows_only_marked_lines() -> None:
    assert ts_violations(_PLANTED_TS, _PLANTED_TS_PINNED) == [4, 6]
    assert ts_violations(_PLANTED_TS, []) == [3, 4, 6, 8]


_PLANTED_TS_STRINGS = """\
const u = "https://example.com/x"; const p = `${root}/docs/acceptance`;
const v = 'a // b'; const q = join(root, "docs", "superpowers");
const w = "/* not a comment */ docs/acceptance";
/* a block naming docs/acceptance
   over two lines */ const r = 1;
"""


def test_the_ts_scan_keeps_comment_markers_inside_strings() -> None:
    """Review p6-r6: a `//` or `/*` inside a string literal does not start a comment."""
    assert ts_violations(_PLANTED_TS_STRINGS, []) == [1, 2, 3]


# --- a join through a loop, and an artifact path handed to git (spec 2026-12-03 R2) -----
#
# R2: "No module outside `fr.artifacts` joins an artifact directory to a root that the
# resolver did not give it, or passes an artifact path to git." Two forms escaped the
# join detector above: a loop over path constants (`for rel in (SPECS_REL, ...): root /
# rel`, gatebackfill/candidates.py `find_spec`, debt/engine.py `read_journals`), and a
# path string built from a constant for a git read (`f"{RUNS_REL}/{name}"` handed to
# `show`, or placed in a `git` argv). Both are flagged outside `fr/artifacts/`;
# `PENDING_READERS` lists the modules that still do either, and may only shrink.

_PLANTED_LOOP_JOINS = """
from pathlib import Path
from fr.artifacts.paths import KIND_DIRS, artifact_root

SPECS_REL = Path(KIND_DIRS["spec"])
IMPLEMENTED_SPECS_REL = Path(KIND_DIRS["spec-archived"])


def find_spec(root):
    for rel in (SPECS_REL, IMPLEMENTED_SPECS_REL):
        d = root / rel
    good = artifact_root(root)
    for rel in [SPECS_REL, IMPLEMENTED_SPECS_REL]:
        e = good / rel
    names = [root / base for base in (SPECS_REL,)]
    for word in ("a", "b"):
        f = root / word
"""


def test_a_join_through_a_loop_over_path_constants_is_flagged() -> None:
    constants = _bound_constants({"m": ast.parse(_PLANTED_LOOP_JOINS)})
    lines = [line for line, _ in raw_root_joins(_PLANTED_LOOP_JOINS, constants)]
    assert lines == [11, 15]


_PLANTED_GIT_PATHS = """
from fr.artifacts.paths import KIND_DIRS

RUNS_REL = KIND_DIRS["run"]
PLANS_REL = KIND_DIRS["plan"]
CONFIG = KIND_DIRS["models"]


def reads(checkout, ref, name):
    a = checkout.show(ref, f"{RUNS_REL}/{name}")
    b = checkout.list_dir(ref, PLANS_REL + "/" + name)
    c = git(["git", "show", f"{ref}:{RUNS_REL}/{name}"], cwd)
    d = subprocess.run(["git", "ls-tree", ref, "--", PLANS_REL + "/x"])
    e = checkout.snapshot_paths(ref, (f"{RUNS_REL}/{name}",), dest)
    f = first_add(repo, f"{PLANS_REL}/{name}")
    g = client.read_file_at_ref(repo=r, path=f"{RUNS_REL}/{name}", ref=ref)
    h = checkout.show(ref, f"{CONFIG}/{name}")
    i = log.info(f"{RUNS_REL}/{name}")
    j = ["echo", f"{RUNS_REL}/{name}"]
"""


def test_an_artifact_path_built_for_a_git_read_is_flagged() -> None:
    constants = _bound_constants({"m": ast.parse(_PLANTED_GIT_PATHS)})
    lines = [line for line, _ in git_path_uses(_PLANTED_GIT_PATHS, constants)]
    assert lines == [10, 11, 12, 13, 14, 15, 16]


def test_the_same_code_inside_fr_artifacts_is_not_flagged() -> None:
    sources = {"m": ast.parse(_PLANTED_GIT_PATHS), "n": ast.parse(_PLANTED_LOOP_JOINS)}
    constants = _bound_constants(sources)
    for planted in (_PLANTED_GIT_PATHS, _PLANTED_LOOP_JOINS):
        assert reader_offences("fr/artifacts/view.py", planted, constants) == []
        assert reader_offences("fr/triage/ledger.py", planted, constants) != []


# --- review p1-r3: forms the first scanner missed ---------------------------------------

_PLANTED_DERIVED = """
from pathlib import Path
from fr.artifacts.paths import KIND_DIRS

FRAGMENTS_DIR = Path(KIND_DIRS["acceptance-fragment"])
FRAGMENTS_REL = FRAGMENTS_DIR.as_posix()
RUNS_SUB = f"{FRAGMENTS_REL}/sub"
BOTH = (FRAGMENTS_DIR, Path("x"))
NOT_A_PATH = len("x")
"""


def test_a_constant_derived_from_a_bound_one_is_bound_too() -> None:
    constants = _bound_constants({"m": ast.parse(_PLANTED_DERIVED)})
    assert constants == {"FRAGMENTS_DIR", "FRAGMENTS_REL", "RUNS_SUB", "BOTH"}


_PLANTED_SUBCOMMAND_ARGV = """
from fr.artifacts.paths import KIND_DIRS

FRAGMENTS_REL = KIND_DIRS["acceptance-fragment"]


def tip(run, sha, kind, root):
    a = run(["ls-tree", "-z", sha, "--", f"{FRAGMENTS_REL}/"], None)
    b = run(("cat-file", "-e", f"{sha}:{FRAGMENTS_REL}/x.yaml"))
    c = ["echo", "ls-tree", f"{FRAGMENTS_REL}/"]
    d = root / KIND_DIRS[kind]
    e = checkout.show(sha, f"{KIND_DIRS[kind]}/x")
"""


def test_a_git_argv_by_subcommand_and_a_variable_kind_key_are_flagged() -> None:
    constants = _bound_constants({"m": ast.parse(_PLANTED_SUBCOMMAND_ARGV)})
    joins = [line for line, _ in raw_root_joins(_PLANTED_SUBCOMMAND_ARGV, constants)]
    uses = [line for line, _ in git_path_uses(_PLANTED_SUBCOMMAND_ARGV, constants)]
    assert joins == [11]
    assert uses == [8, 9, 12]


def test_a_root_from_feature_roots_of_is_the_resolvers_answer() -> None:
    planted = (
        "from fr.artifacts import paths\n"
        "def f(root, kind):\n"
        "    for froot in feature_roots_of(root):\n"
        "        d = froot / paths.KIND_DIRS[kind]\n"
        "    e = root / paths.KIND_DIRS[kind]\n"
    )
    assert [line for line, _ in raw_root_joins(planted, set())] == [5]


# --- R13: only `fr.artifacts.layout` decides where an artifact is ------------------------
# (spec 2026-12-12-fr-branch-layout). Every reader and writer asks a `Layout`; no other module
# of fr builds an artifact path or takes one apart. `layout_offences` is the scanner.

_LAYOUT_HOMES = (
    "fr/artifacts/layout.py",
    "fr/artifacts/bookkeeping.py",
    "fr/artifacts/clean_layout.py",
    "fr/artifacts/clean_index.py",
    "fr/placement/join.py",
    "fr/placement/convert.py",
    "fr/placement/convert_check.py",
    "fr/placement/move_tree.py",
    "fr/placement/move_branch.py",
    "fr/placement/move_back.py",
    "fr/placement/move_check.py",
    "fr/placement/straggler.py",
    "fr/placement/forms.py",
    "fr/placement/unconverted.py",
    "fr/placement/old_layout.py",
    "fr/placement/release_reader.py",
    "fr/placement/view.py",
    RESOLVER,
)
"""The modules that decide where an artifact is: the layout, the files fr keeps about a
feature, the clean layout of the placement branch (a second implementation of the layout, its
directories and the index of them; spec 2026-12-12-fr-branch-layout, phase 3), the join, which takes
the old quiet layout apart to say where its files go, the conversion, which reads that layout's tree
for it and writes the clean one's (phase 4), the move, which hands that join the product's files as
such a tree (`move_tree`, `move_branch`), takes a feature's names back to the product's
(`move_back`) and reads both sides by a way of its own to check them
(`move_check`), what tells a branch in the old layout from one in the clean one by the names in its
tree (`forms.forms_of`), the reader of the old layout (`old_layout`, frozen), the copy of
the release script's own reader (`release_reader`), which must take the files that script takes
and no layout's, the view, which asks the history of a ref for both layouts' names, and the
placement's spaces."""
_PATH_BUILDERS = frozenset(
    {"feature_root", "ledger_root", "below", "kind_dir", "records_dir", "feature_id",
     "checked_feature_id", "feature_roots"}
)  # fmt: skip
"""Resolver calls that give a directory of a layout, or take a branch's id for one."""
_LAYOUT_DIRS = frozenset(
    {"FEATURES_DIR", "LEDGER_DIR", "EPIC_ROOT_DIR", "FEATURE_OWNER", "FEATURE_BASE",
     "FEATURE_HEADS", "MERGE_RECORDS", "MERGED_FILE"}
)  # fmt: skip
"""The names of the layout's directories and of the files fr keeps about a feature."""
_BOOKKEEPING_FILES = frozenset({"OWNER", "BASE", "HEADS", "merged.yaml"})
_TOPS = frozenset({"features", "ledger", "epics"})
_A_FEATURES_DIRECTORY = frozenset({"froot", "feature_root", "feature_dir", "fdir"})
"""What this code base calls a variable that holds a feature's directory."""
_LAYOUT_NAMES = frozenset({"layout_at", "TodayTree"})
"""Names `fr.artifacts.layout` gives for today's paths: held the same way. `feature_at` and
`fragment_after_merge` are not here: they answer from a path alone, for a validator that
holds no layout, and they are the layout's own functions."""
_SPELLING = re.compile(r"(?:^|(?<!devcontainers)/)(?:features|ledger)/|moved__")


def _name_of(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _is_table(node: ast.AST) -> bool:
    return isinstance(node, ast.Subscript) and _is_kind_table(node.value)


def _any_kind_constants(trees: dict[str, ast.Module]) -> set[str]:
    """Module-level names assigned a `KIND_DIRS[...]` or `repo_rel(...)` path, or a path
    derived from one, in any module (`_bound_constants` for every kind, not the bound ones)."""
    names: set[str] = set()
    assigns: list[tuple[ast.expr, list[str]]] = []
    for tree in trees.values():
        for node in tree.body:
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets = [node.target]
            else:
                continue
            assigns.append((node.value, [t.id for t in targets if isinstance(t, ast.Name)]))

    def holds(value: ast.AST) -> bool:
        return any(
            _is_table(n)
            or (isinstance(n, ast.Call) and _call_name(n) in ("repo_rel", "repo_rels"))
            or (isinstance(n, ast.Name) and n.id in names)
            for n in ast.walk(value)
        )

    while True:
        more = set(names)
        for value, targets in assigns:
            if holds(value):
                more |= set(targets)
        if more == names:
            return names
        names = more


def _kind_path(node: ast.AST, constants: set[str]) -> bool:
    """A path of a kind: `KIND_DIRS[k]`, `repo_rel(...)`, `repo_rels(...)`, a name bound to
    one, or `Path(...)`/`.as_posix()`/`str(...)` of one."""
    if _is_table(node):
        return True
    if isinstance(node, ast.Name):
        return node.id in constants
    if isinstance(node, ast.Attribute):
        return node.attr in constants or _kind_path(node.value, constants)
    if isinstance(node, ast.Call):
        name = _call_name(node)
        if name in ("repo_rel", "repo_rels"):
            return True
        if name == "as_posix" and isinstance(node.func, ast.Attribute):
            return _kind_path(node.func.value, constants)
        if name in (*_PATH_CALLS, "str", "joinpath"):
            return any(_kind_path(a, constants) for a in node.args)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Div)):
        return _kind_path(node.left, constants) or _kind_path(node.right, constants)
    return False


def _joins_in_a_string(node: ast.JoinedStr, constants: set[str]) -> bool:
    """An f-string that joins a kind's path to a directory (`f"{root}/{kind path}"`) or to a
    name (`f"{kind path}/{name}.yaml"`): a path built. A kind's path followed by prose is a
    message."""
    parts = node.values

    def text(i: int) -> str | None:
        part = parts[i] if 0 <= i < len(parts) else None
        if isinstance(part, ast.Constant) and isinstance(part.value, str):
            return part.value
        return None

    for i, part in enumerate(parts):
        if not (isinstance(part, ast.FormattedValue) and _kind_path(part.value, constants)):
            continue
        before, after = text(i - 1), text(i + 1)
        if before is not None and before.endswith("/") and i > 1:
            return True
        tail = parts[i + 2] if i + 2 < len(parts) else None
        if (
            after is not None
            and re.fullmatch(r"/[\w.-]*", after)
            and isinstance(tail, ast.FormattedValue)
        ):
            return True
    return False


_LAYOUT_HELPERS = {"fr.record.model": {"records_dir"}}
"""Helpers outside the layout that are themselves a layout question (`fr.record.model.
records_dir` is `layout_for(root).path("records", run)`): a module that imports one calls
it, and a module that defines one is where it asks."""


def _asks_the_layout(tree: ast.AST) -> set[str]:
    """Names of `_PATH_BUILDERS` the module defines or imports from a `_LAYOUT_HELPERS`
    module: a call to one is no resolver call."""
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
            node.name in names for names in _LAYOUT_HELPERS.values()
        ):
            out.add(node.name)
        elif isinstance(node, ast.ImportFrom) and node.module in _LAYOUT_HELPERS:
            out |= {a.name for a in node.names if a.name in _LAYOUT_HELPERS[node.module]}
    return out & _PATH_BUILDERS


def _is_builder_call(node: ast.Call, own: set[str]) -> bool:
    """A call to a `_PATH_BUILDERS` name that is the resolver's: a bare name, or an attribute
    of the `paths` module. A method of another object (`entry.below(...)` of the moved-kinds
    table) is its own."""
    name = _call_name(node)
    if name not in _PATH_BUILDERS - own:
        return False
    if isinstance(node.func, ast.Attribute):
        return isinstance(node.func.value, ast.Name) and node.func.value.id in ("paths", "_paths")
    return True


def _is_feature_directory(node: ast.AST) -> bool:
    """`froot`, `x.feature_root`, or `feature.root` of a layout's feature."""
    if isinstance(node, ast.Attribute) and node.attr == "root":
        return _name_of(node.value) in ("feature", "feat")
    return _name_of(node) in _A_FEATURES_DIRECTORY


def _hidden_offence(node: ast.AST) -> bool:
    """The forms that say where an artifact is without a name the other rules know (review
    p2-r1, p2-r3, p2-r4): a feature's directory taken apart (`froot.name`, `froot.parent`,
    `froot.parts[0]`), a layout's top directory or a bookkeeping file by its bare name in a
    join or a comparison with a path's part, and a layout constant under another name."""
    watched = _LAYOUT_DIRS | _PATH_BUILDERS | _LAYOUT_NAMES

    def names(value: ast.AST, words: frozenset[str]) -> bool:
        return isinstance(value, ast.Constant) and value.value in words

    if isinstance(node, ast.Attribute) and node.attr in ("name", "parent", "parents", "parts"):
        # a layout's `Feature` has an id and a root: one with a parent is a path
        apart = node.attr != "name" and _name_of(node.value) == "feature"
        return apart or _is_feature_directory(node.value)
    if names(node, frozenset({"merged.yaml"})):
        return True
    if isinstance(node, ast.ImportFrom):
        return any(a.asname not in (None, a.name) and a.name in watched for a in node.names)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return names(node.right, _TOPS | _BOOKKEEPING_FILES)
    if isinstance(node, ast.Compare):
        sides = [node.left, *node.comparators]
        apart = any(
            isinstance(s, ast.Subscript)
            and (_name_of(s.value) == "parts" or _name_of(getattr(s.value, "func", s)) == "split")
            for s in sides
        )
        return apart and any(names(s, _TOPS) for s in sides)
    if isinstance(node, ast.Call):
        called = _call_name(node)
        if called == "getattr":
            return any(names(a, watched) for a in node.args[1:2])
        if called in (*_PATH_CALLS, "joinpath"):
            parts = node.args if called == "joinpath" else node.args[1:]
            return any(names(a, _TOPS | _BOOKKEEPING_FILES) for a in parts)
        if called == "join" and node.args and isinstance(node.args[0], (ast.List, ast.Tuple)):
            return any(names(a, _TOPS) for a in node.args[0].elts)
    return False


def layout_offences(rel: str, source: str, constants: set[str]) -> list[tuple[int, str]]:
    """`(line, what)` for each place module *rel* builds an artifact path or takes one
    apart, which only `fr.artifacts.layout` may do: a call that gives a feature's or a
    ledger's directory (`_PATH_BUILDERS`), a use of `FEATURES_DIR`, `LEDGER_DIR` or
    `EPIC_ROOT_DIR`, a string that spells `features/`, `ledger/` or `moved__`, a kind's path
    (`KIND_DIRS[...]`, `repo_rel(...)`, a name bound to one) joined with `/`, `+` or in
    `Path(...)`, an f-string joining one to a directory, and a name `fr.artifacts.layout`
    gives for today's paths (`_LAYOUT_NAMES`), and the forms of `_hidden_offence`. A name in
    a message or a cursor is fine. Not seen: a path split by hand, or a directory listed,
    in a variable no rule knows (`rel.partition("/")`, `d.name for d in top.iterdir()`),
    which is too common to flag; a review looks for it."""
    if rel in _LAYOUT_HOMES:
        return []
    tree = ast.parse(source)
    docs = _docstring_ids(tree)
    found: dict[int, str] = {}
    own = _asks_the_layout(tree)

    def add(node: ast.AST, what: str) -> None:
        found.setdefault(getattr(node, "lineno", 0), what)

    for node in ast.walk(tree):
        if _hidden_offence(node):
            add(node, ast.unparse(node))
        if isinstance(node, ast.Call) and _is_builder_call(node, own):
            add(node, f"{_call_name(node)}(...)")
        elif isinstance(node, (ast.Name, ast.Attribute)) and _name_of(node) in _LAYOUT_DIRS:
            add(node, str(_name_of(node)))
        elif isinstance(node, (ast.Name, ast.Attribute)) and _name_of(node) in _LAYOUT_NAMES:
            add(node, str(_name_of(node)))
        elif _is_str(node) and id(node) not in docs:
            assert isinstance(node, ast.Constant)
            if _SPELLING.search(node.value):
                add(node, repr(node.value))
        elif isinstance(node, ast.JoinedStr):
            if _joins_in_a_string(node, constants):
                add(node, ast.unparse(node))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.Add)):
            if _kind_path(node.left, constants) or _kind_path(node.right, constants):
                add(node, ast.unparse(node))
            elif isinstance(node.op, ast.Div) and (
                _is_str(node.right, "features") or _is_str(node.right, "ledger")
            ):
                add(node, ast.unparse(node))
        elif isinstance(node, ast.Call) and _call_name(node) in (*_PATH_CALLS, "joinpath"):
            args = [*node.args, *([node.func.value] if _call_name(node) == "joinpath" else [])]
            if len(args) > 1 and any(_kind_path(a, constants) for a in args):  # type: ignore[attr-defined]
                add(node, ast.unparse(node))
    return sorted(found.items())


# Frozen readers and the code that moves an old tree stay exempt for good, each with the
# reason that holds when an id is two directories deep and `TodayLayout` serves `repo` only
# (phase 4 of plan 2026-12-12-fr-branch-layout).
PERMANENT_LAYOUT: dict[str, str] = {}
PERMANENT_LAYOUT_NAMED = ("legacy",)
"""A module with this in its name is a frozen reader of a shape that no longer exists."""

# Sites that stay for good, one per (module, enclosing function), each with the reason that
# still holds once `TodayLayout` serves `repo` only: the tree is `repo` by construction (the
# product checkout, its git history, a tree exported from it), so `layout_at` is the layout.
# Another function of the same module that offends fails, and an entry that offends no more
# fails.
PERMANENT_SITES: dict[tuple[str, str], str] = {
    ("fr/acceptance/fold.py", "fold"): "folds the product's merged history and its own working "
    "fragments: the tree is the product checkout, `repo` by construction",
    ("fr/acceptance/fold.py", "held_refs"): "returns before this when the placement is not `repo` "
    "(`_quiet_root`): the product checkout's own working fragments",
    ("fr/acceptance/fold.py", "effective"): "the branch after the placement-outside return: the "
    "product checkout's own working fragments, `repo` by construction",
    ("fr/archive.py", "_plans_on_ref"): "plans of a tree `git archive` exported from a ref of the "
    "product: `repo` by construction",
    ("fr/closeout.py", "_owed_debug_journals"): "sweeps the product checkout's files against the "
    "default ref's listing (`ref_files`): the product tree, `repo` by construction",
    ("fr/closeout.py", "_owed_specs"): "sweeps the product checkout's specs against the default "
    "ref's listing: the product tree, `repo` by construction",
    ("fr/closeout.py", "_owed_orphan_journals"): "sweeps the product checkout's journals against "
    "the default ref's listing: the product tree, `repo` by construction",
    ("fr/closeout.py", "_owed_orphan_runs"): "sweeps the product checkout's run cursors against "
    "the default ref's listing: the product tree, `repo` by construction",
    ("fr/ops/placement_writes.py", "repo_records"): "returns first when the placement is not "
    "`repo`: the product checkout's own fragments",
    ("fr/ops/placement.py", "placement_root"): "the root above a feature's directory, two "
    "levels up in the old layout (a gate of a branch nobody converted)",
    ("fr/ops/placement.py", "pin_walks"): "the directory of the run's feature as the branch has "
    "it, in either layout, for a checkout held at a pin",
    ("fr/artifacts/registry.py", "<module>"): "the locators of the two kinds that only the "
    "placement branch has: the same globs as their `clean` ones, shown and never globbed",
    ("fr/placement/quiet.py", "check_branch"): "refuses a branch whose name gives no safe path "
    "segment; it builds no path",
    ("fr/placement/quiet.py", "fr_branch_problem"): "the tops of a branch nobody converted yet "
    "are fr's own as well",
    ("fr/placement/stealth.py", "tracking_slug"): "names a directory of the worktree cache after "
    "a branch, as no feature's",
    ("fr/triage/wave_driver_archive.py", "_slug"): "a branch as one segment of an item's id: "
    "no path",
}

# Modules (relative to their package's `src/`) that still build or take apart an artifact
# path outside `fr.artifacts.layout`, each with its reason. A phase that converts one removes
# it; an entry with no offence left fails, so the list only shrinks.
PENDING_LAYOUT: dict[str, str] = {}


def enclosing_functions(source: str) -> dict[int, str]:
    """Line -> the function a line is in: `name`, or `Class.name` for a method, the outermost
    one (a nested function belongs to the one that holds it); `<module>` outside any."""
    tree = ast.parse(source)
    out: dict[int, str] = {}

    def visit(node: ast.AST, prefix: str, inside: str | None) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                visit(child, f"{prefix}{child.name}.", inside)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = inside or f"{prefix}{child.name}"
                for line in range(child.lineno, (child.end_lineno or child.lineno) + 1):
                    out[line] = name
                visit(child, prefix, name)
            else:
                visit(child, prefix, inside)

    visit(tree, "", None)
    return out


def _layout_offenders() -> dict[str, list[tuple[int, str]]]:
    trees = {rel: ast.parse(path.read_text()) for rel, path in _modules().items()}
    constants = _any_kind_constants(trees)
    out = {}
    for rel, path in _modules().items():
        found = layout_offences(rel, path.read_text(), constants)
        if found:
            out[rel] = found
    return out


def _sites() -> dict[tuple[str, str], list[int]]:
    """(module, function) -> the lines that offend there."""
    out: dict[tuple[str, str], list[int]] = {}
    for rel, found in _layout_offenders().items():
        where = enclosing_functions(_modules()[rel].read_text())
        for line, _ in found:
            out.setdefault((rel, where.get(line, "<module>")), []).append(line)
    return out


def _exempt_for_good(rel: str) -> bool:
    return rel in PERMANENT_LAYOUT or any(n in Path(rel).stem for n in PERMANENT_LAYOUT_NAMED)


def test_only_the_layout_builds_an_artifact_path() -> None:
    offenders: dict[str, list[tuple[int, str]]] = {}
    for rel, found in _layout_offenders().items():
        if rel in PENDING_LAYOUT or _exempt_for_good(rel):
            continue
        where = enclosing_functions(_modules()[rel].read_text())
        left = [(n, w) for n, w in found if (rel, where.get(n, "<module>")) not in PERMANENT_SITES]
        if left:
            offenders[rel] = left
    assert not offenders, (
        "an artifact path built or taken apart outside fr.artifacts.layout (ask a Layout: "
        "`layout_for(root)`, then path/rel/id_of/home_of/features/held):\n"
        + "\n".join(f"  {rel}:{line} {what}" for rel, v in offenders.items() for line, what in v)
    )


def test_every_per_site_exemption_is_used_and_has_a_reason() -> None:
    sites = _sites()
    for (rel, fn), reason in PERMANENT_SITES.items():
        assert reason.strip()
        assert (rel, fn) in sites, f"{rel}:{fn} offends no more: drop its exemption"


def test_the_enclosing_function_of_a_line() -> None:
    source = (
        "x = 1\n\nclass A:\n    def m(self):\n        def inner():\n            return 2\n"
        "        return inner\n\ndef f():\n    return 3\n"
    )
    where = enclosing_functions(source)
    assert (where.get(1), where.get(4), where.get(6), where.get(10)) == (None, "A.m", "A.m", "f")


def test_pending_layout_only_shrinks() -> None:
    flagged = _layout_offenders()
    sites = _sites()
    stale = [
        rel
        for rel in PENDING_LAYOUT
        if rel not in flagged or all(r != rel or (r, fn) in PERMANENT_SITES for r, fn in sites)
    ]
    assert not stale, f"these PENDING_LAYOUT modules offend no more; remove them: {stale}"
    assert all(rel in _modules() for rel in PENDING_LAYOUT)
    assert list(PENDING_LAYOUT) == sorted(PENDING_LAYOUT), "keep it sorted"
    assert not [rel for rel in PENDING_LAYOUT if _exempt_for_good(rel)]


def test_every_permanent_exemption_is_used_and_has_a_reason() -> None:
    flagged = _layout_offenders()
    for rel, reason in PERMANENT_LAYOUT.items():
        assert rel in _modules() and reason.strip()
        assert rel in flagged, f"{rel} offends no more: drop its exemption"


_PLANTED_LAYOUT = """
from fr.artifacts.paths import KIND_DIRS, feature_root, FEATURES_DIR
from fr.artifacts.layout import layout_at, repo_rel

RUNS = KIND_DIRS["run"]

def a(space, root, fid, branch):
    x = feature_root(space)
    y = root / FEATURES_DIR
    z = "ledger/x"
    w = root / "features" / fid
    v = feature_id(branch)
    u = root / KIND_DIRS["plan"]
    t = root / RUNS
    s = Path(root, repo_rel("spec"))
    r = layout_at(root)
    q = f"{root}/{repo_rel('run')}"
    p = "moved__a"
    o = checked_feature_id(branch)
    n = below(root, "plan")
    m = kind_dir("run", space)
    l = ledger_root(space, fid)
    k = records_dir("r", space)
    j = TodayTree("quiet")
    f = EPIC_ROOT_DIR
    e = LEDGER_DIR
"""

_PLANTED_METHOD = """
def a(entry, path, product):
    return entry.below(path, product)
"""

_PLANTED_LAYOUT_FINE = '''
from fr.artifacts.layout import layout_for, repo_rel

def a(root, kind):
    """Docstrings may say features/ and ledger/ and moved__."""
    lay = layout_for(root)
    msg = f"see {repo_rel('run')} for the cursor"
    return lay.path(kind), lay.rel(kind), msg, repo_rel("run")
'''


def test_the_layout_scanner_finds_every_form_and_spares_a_layout_user() -> None:
    constants = _any_kind_constants({"x": ast.parse(_PLANTED_LAYOUT)})
    assert constants == {"RUNS"}
    lines = [line for line, _ in layout_offences("fr/x.py", _PLANTED_LAYOUT, constants)]
    assert lines == [*range(8, 27)]  # every form; the clean one below is spared
    assert not layout_offences("fr/x.py", _PLANTED_LAYOUT_FINE, set())
    # a method named like a resolver call is the table's own (`Moved.below`), not the resolver's
    assert not layout_offences("fr/x.py", _PLANTED_METHOD, set())
    assert layout_offences("fr/x.py", _PLANTED_METHOD.replace("entry.", "paths."), set())
    helper = (
        "from fr.record.model import records_dir\n\ndef f(r):\n    return records_dir(r, 'x')\n"
    )
    assert not layout_offences("fr/x.py", helper, set())
    other = (
        "from fr.artifacts.paths import records_dir\n\ndef g(s):\n    return records_dir('x', s)\n"
    )
    assert layout_offences("fr/x.py", other, set())
    assert not layout_offences("fr/artifacts/layout.py", _PLANTED_LAYOUT, constants)


@pytest.mark.parametrize(
    "code",
    [
        "x = Path(root, 'features', fid)",
        "x = root.joinpath('ledger', fid)",
        "x = root / 'epics'",
        "x = '/'.join(['features', fid])",
        "x = p.parts[1] == 'features'",
        "x = rel.split('/')[0] == 'ledger'",
        "from fr.artifacts.paths import FEATURES_DIR as F",
        "from fr.artifacts.paths import feature_root as f",
        "x = getattr(paths, 'FEATURES_DIR')",
        "x = froot.name",
        "x = owner_of(froot.parent.parent, fid)",
        "x = located.feature_root.parts[-1]",
        "x = [f.root.name for feature in fs for _ in feature.root.parents]",
        "x = owner_of(feature.parent.parent, fid)",
        "x = froot / 'OWNER'",
        "x = froot / FEATURE_HEADS",
        "x = view.file('merged.yaml')",
        "x = list(feature_roots(space))",
    ],
)
def test_the_layout_scanner_sees_the_hidden_forms(code: str) -> None:
    """Forms that held real sites, or could (review p2-r1, p2-r3, p2-r4)."""
    assert layout_offences("fr/x.py", code, set())


@pytest.mark.parametrize(
    "code",
    [
        "x = feature.id, feature.root, feature.name",
        "x = layout.bookkeeping(fid).claim(branch, base)",
        "x = facts['features']",
        "x = kind == 'features'",
        "x = checkout.root.name",
        "x = 'fix the merged.yaml on the placement branch'",
    ],
)
def test_the_hidden_forms_spare_code_that_takes_no_path_apart(code: str) -> None:
    assert not layout_offences("fr/x.py", code, set())


def test_no_module_is_left_pending() -> None:
    """Phase 2 of plan 2026-12-12-fr-branch-layout converted every module: a new offence is
    fixed, or exempt per site with a reason that holds once `repo` is all a layout serves."""
    assert not PENDING_LAYOUT
