#!/usr/bin/env python3
"""Codemod (spec 2026-12-09-quiet-cutover R47, phase 1): spell the artifact root through
`fr.artifacts.paths.ARTIFACT_ROOT`, never as the literal.

Python files only (shell, TypeScript and static fixtures have their own rules, applied by
hand and described in the plan). The rules, in the order they act on one file:

1. A docstring (a bare string statement) is prose: untouched.
2. A plain string whose whole value is the root becomes the bare name `ARTIFACT_ROOT`.
3. A plain string that holds the root elsewhere becomes an f-string: each occurrence becomes
   `{ARTIFACT_ROOT}` and every other brace is doubled, so a later `.format(...)` still
   reads the original fields. A bytes string, or a string with `\\N{...}`, is reported and
   left alone.
4. An f-string keeps its shape: each occurrence in its literal text becomes
   `{ARTIFACT_ROOT}`. An occurrence inside a replacement field (a nested string) is reported.
5. A join that spells the root as two segments becomes the name: `x / "docs" / "superpowers"`
   (the chain's two constants), `Path("docs") / "superpowers"` (becomes `Path(ARTIFACT_ROOT)`)
   and `f("docs", "superpowers")` (any call's two adjacent arguments). A tuple or list of
   segments, and a `+` join, are reported: their readers index them.
6. A file that now names `ARTIFACT_ROOT` without defining it imports it, after the last
   import of its leading block (ruff's isort then orders it).

Shell scenario scripts (`*.sh`, applied to tests/scenarios only) follow rule 7: `docs/superpowers`
becomes `${ART}`, the variable `tests/scenarios/_common.sh` sets from `fr settings paths`.
Inside single quotes the quote is closed around it (`'..'"${ART}"'..'`); a quoted heredoc that
holds the root becomes an unquoted one with its `\\`, `$` and backtick escaped, so its text
is unchanged.

Usage: codemod-artifact-root.py [--check] PATH...   (a directory is searched for `*.py`)
"""

from __future__ import annotations

import ast
import io
import re
import sys
import tokenize
from pathlib import Path

ROOT = "docs/superpowers"
NAME = "ARTIFACT_ROOT"
IMPORT = f"from fr.artifacts.paths import {NAME}\n"
SKIP = {"node_modules", ".venv", "__pycache__", ".git"}
# Files whose subject is the root's spelling: the tripwire plants it, the constant's test pins it,
# the cursor test reads sha-pinned captures.
KEEP = {
    "test_tripwire_artifact_paths.py",
    "test_tripwire_artifact_root.py",
    "test_artifact_root_constant.py",
    "test_run_cursor_fixtures.py",
    "artifacts/paths.py",
}


def _offsets(source: str) -> list[int]:
    out, pos = [0], 0
    for line in source.splitlines(keepends=True):
        pos += len(line)
        out.append(pos)
    return out


def _docstring_spans(tree: ast.AST) -> list[tuple[int, int]]:
    return [
        (n.lineno, n.end_lineno or n.lineno)
        for n in ast.walk(tree)
        if isinstance(n, ast.Expr)
        and isinstance(n.value, ast.Constant)
        and isinstance(n.value.value, str)
    ]


def _plain(text: str, report: list[str], where: str) -> str | None:
    """The replacement for one plain STRING token, or None to leave it."""
    i = 0
    while text[i] not in "'\"":
        i += 1
    prefix, rest = text[:i], text[i:]
    quote = rest[:3] if rest[:3] in ('"""', "'''") else rest[0]
    body = rest[len(quote) : -len(quote)]
    if "b" in prefix.lower():
        report.append(f"{where}: bytes string holds the root")
        return None
    if "\\N{" in body and "r" not in prefix.lower():
        report.append(f"{where}: \\N{{}} escape beside the root")
        return None
    if body == ROOT:
        return NAME
    parts = body.split(ROOT)
    pieces = [p.replace("{", "{{").replace("}", "}}") for p in parts]
    return f"{prefix}f{quote}" + f"{{{NAME}}}".join(pieces) + quote


def _fstring(text: str, report: list[str], where: str) -> str | None:
    """Replace the root in the literal text of one f-string (outside its fields)."""
    out, depth, i, changed = [], 0, 0, False
    while i < len(text):
        if depth == 0 and text.startswith(ROOT, i):
            out.append(f"{{{NAME}}}")
            i += len(ROOT)
            changed = True
            continue
        ch = text[i]
        if depth == 0 and text.startswith(("{{", "}}"), i):
            out.append(text[i : i + 2])
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif depth > 0 and text.startswith(ROOT, i):
            report.append(f"{where}: root inside a replacement field")
        out.append(ch)
        i += 1
    return "".join(out) if changed else None


def _import_at(tree: ast.Module) -> int:
    """The 1-based line after which the import goes (0: at the top)."""
    last = 0
    for node in tree.body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            last = last or node.end_lineno or 0
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            last = node.end_lineno or last
            continue
        break
    return last


def _defines(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(a.name == NAME for a in node.names):
            return True
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == NAME for t in node.targets
        ):
            return True
    return False


def _is(node: ast.AST, value: str) -> bool:
    return isinstance(node, ast.Constant) and node.value == value


def _join_edits(source: str, label: str, report: list[str]) -> str:
    """Rule 5, on the syntax tree. Column offsets are UTF-8 bytes, so edit the bytes."""
    tree = ast.parse(source)
    lines = source.encode().splitlines(keepends=True)
    starts, pos = [0], 0
    for line in lines:
        pos += len(line)
        starts.append(pos)

    def at(row: int, col: int) -> int:
        return starts[row - 1] + col

    edits: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.BinOp)
            and isinstance(node.op, ast.Div)
            and _is(node.right, "superpowers")
        ):
            left = node.left
            if (
                isinstance(left, ast.BinOp)
                and isinstance(left.op, ast.Div)
                and _is(left.right, "docs")
            ):
                a = at(left.right.lineno, left.right.col_offset)
                b = at(node.right.end_lineno or 0, node.right.end_col_offset or 0)
                edits.append((a, b, NAME))
            elif (
                isinstance(left, ast.Call)
                and isinstance(left.func, ast.Name)
                and left.func.id in {"Path", "PurePath", "PurePosixPath"}
                and len(left.args) == 1
                and _is(left.args[0], "docs")
            ):
                a = at(node.lineno, node.col_offset)
                b = at(node.end_lineno or 0, node.end_col_offset or 0)
                edits.append((a, b, f"{left.func.id}({NAME})"))
            elif _is(left, "docs"):
                report.append(f"{label}:{node.lineno}: a bare string division")
        elif isinstance(node, ast.Call):
            for first, second in zip(node.args, node.args[1:]):
                if _is(first, "docs") and _is(second, "superpowers"):
                    a = at(first.lineno, first.col_offset)
                    b = at(second.end_lineno or 0, second.end_col_offset or 0)
                    edits.append((a, b, NAME))
        elif isinstance(node, (ast.Tuple, ast.List)):
            for first, second in zip(node.elts, node.elts[1:]):
                if _is(first, "docs") and _is(second, "superpowers"):
                    report.append(f"{label}:{first.lineno}: root as two segments in a sequence")
    if not edits:
        return source
    data = source.encode()
    for a, b, new in sorted(edits, reverse=True):
        data = data[:a] + new.encode() + data[b:]
    out = data.decode()
    ast.parse(out)
    return out


def _with_import(source: str) -> str:
    tree = ast.parse(source)
    if NAME not in source or _defines(tree):
        return source
    lines = source.splitlines(keepends=True)
    lines.insert(_import_at(tree), IMPORT)
    return "".join(lines)


def transform(source: str, label: str = "<src>") -> tuple[str, list[str]]:
    """The rewritten *source* and the places the rules left alone."""
    report: list[str] = []
    if "superpowers" not in source:
        return source, report
    before = source
    source = _join_edits(source, label, report)
    if ROOT not in source:
        return (_with_import(source) if source != before else source), report
    tree = ast.parse(source)
    docs = _docstring_spans(tree)
    offs = _offsets(source)

    def pos(row: int, col: int) -> int:
        return offs[row - 1] + col

    edits: list[tuple[int, int, str]] = []
    stack: list[tokenize.TokenInfo] = []
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        row = tok.start[0]
        where = f"{label}:{row}"
        if any(a <= row <= b for a, b in docs):
            continue
        if tok.type == tokenize.FSTRING_START:
            stack.append(tok)
        elif tok.type == tokenize.FSTRING_END:
            start = stack.pop()
            if stack:
                continue
            a, b = pos(*start.start), pos(*tok.end)
            new = _fstring(source[a:b], report, where)
            if new is not None:
                edits.append((a, b, new))
        elif tok.type == tokenize.STRING and not stack and ROOT in tok.string:
            a, b = pos(*tok.start), pos(*tok.end)
            new = _plain(tok.string, report, where)
            if new is not None:
                edits.append((a, b, new))
    for a, b, new in sorted(edits, reverse=True):
        source = source[:a] + new + source[b:]
    if source != before:
        source = _with_import(source)
    return source, report


def _kept(path: Path) -> bool:
    return any(path.as_posix().endswith(k) for k in KEEP)


_HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
ART = "${ART}"


def _shell_line(line: str, in_single: bool) -> tuple[str, bool]:
    """One shell line with the root replaced, and whether a single quote stays open."""
    out: list[str] = []
    i, dq = 0, False
    while i < len(line):
        ch = line[i]
        if line.startswith(ROOT, i):
            out.append(f"'\"{ART}\"'" if in_single else ART)
            i += len(ROOT)
            continue
        if in_single:
            in_single = ch != "'"
        elif ch == "\\" and i + 1 < len(line):
            out.append(ch + line[i + 1])
            i += 2
            continue
        elif ch == "'" and not dq:
            in_single = True
        elif ch == '"':
            dq = not dq
        elif ch == "#" and not dq and (i == 0 or line[i - 1] in " \t;"):
            out.append(line[i:])
            break
        out.append(ch)
        i += 1
    return "".join(out), in_single


def transform_shell(source: str) -> str:
    """Rule 7."""
    if ROOT not in source:
        return source
    lines = source.splitlines(keepends=True)
    out: list[str] = []
    in_single = False
    n = 0
    while n < len(lines):
        line = lines[n]
        n += 1
        new, in_single = _shell_line(line, in_single)
        m = None if in_single else _HEREDOC.search(line.split("#", 1)[0])
        if m is None:
            out.append(new)
            continue
        delim, quoted = m.group(2), bool(m.group(1))
        body: list[str] = []
        while n < len(lines) and lines[n].strip() != delim:
            body.append(lines[n])
            n += 1
        holds = any(ROOT in b for b in body)
        if quoted and holds:
            new = new.replace(f"{m.group(1)}{delim}{m.group(1)}", delim, 1)
            body = [
                b.replace("\\", "\\\\").replace("$", "\\$").replace("`", "\\`").replace(ROOT, ART)
                for b in body
            ]
        elif holds:
            body = [b.replace(ROOT, ART) for b in body]
        out.append(new)
        out.extend(body)
    return "".join(out)


def _files(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            out.extend(
                f
                for f in sorted(p.rglob("*"))
                if f.suffix in (".py", ".sh")
                and f.is_file()
                and not SKIP.intersection(f.parts)
                and not _kept(f)
            )
        elif _kept(p):
            continue
        else:
            out.append(p)
    return out


def main(argv: list[str]) -> int:
    check = "--check" in argv
    changed = 0
    for path in _files([a for a in argv if a != "--check"]):
        old = path.read_text()
        if path.suffix == ".sh":
            new, report = transform_shell(old), []
        else:
            new, report = transform(old, str(path))
        for line in report:
            print(f"manual: {line}")
        if new != old:
            changed += 1
            if not check:
                path.write_text(new)
    print(f"{'would change' if check else 'changed'} {changed} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
