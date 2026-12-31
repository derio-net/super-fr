"""What a command line asks for, and the line that fits a grant (spec
2026-12-batch-compute-admission R4). Pure: the host's CPU count comes in.

A tool is recognised only as the command word behind the prefixes (`uv run`, `python -m`,
`env`, `nice`, `fr isolation exec --`, `fr hosts run --`), never anywhere in the line, so
`grep pytest -n 4 file` is left alone. A count above the grant is lowered to it, one without a
number becomes it, and nothing else on the line changes. `{cpus}` in any argument is the grant.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

CPUS_WORD = "{cpus}"
TOOL_VARIABLES = (
    "FR_COMPUTE_CPUS",
    "PYTEST_XDIST_AUTO_NUM_WORKERS",
    "CARGO_BUILD_JOBS",
    "UV_CONCURRENT_BUILDS",
    "GOMAXPROCS",
)
"""What a granted command gets the grant in: fr's own, then those that stop pytest-xdist,
cargo, uv and Go from taking every CPU."""
_JOBSERVER = ("--jobserver-auth", "--jobserver-fds")


@dataclass(frozen=True)
class Tool:
    """A tool whose worker count fr reads and lowers. `absent` is what a line without a count
    runs; `bare` whether the flag alone means every CPU; `optional` whether its short flag
    takes its value only when the next word is a number; `stop` a word after which nothing is
    read; `insert` whether a line without a count gets the flag with the grant."""

    name: str
    programs: tuple[str, ...]
    short: str
    long: str | None
    words: tuple[str, ...] = ()
    absent: Literal["one", "every"] = "one"
    bare: bool = False
    optional: bool = False
    stop: str | None = None
    insert: bool = False


TOOLS = (
    Tool("pytest", ("pytest", "py.test"), "-n", "--numprocesses", words=("auto", "logical")),
    Tool("make", ("make", "gmake"), "-j", "--jobs", bare=True, optional=True),
    Tool("ninja", ("ninja",), "-j", None, absent="every", insert=True),
    Tool("cargo", ("cargo",), "-j", "--jobs", absent="every", stop="--"),
)
_BY_PROGRAM = {p: t for t in TOOLS for p in t.programs}

_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_PYTHON = re.compile(r"python[0-9.]*")
_ENV_VALUED = frozenset({"-u", "--unset", "-C", "--chdir", "-P"})
_NICE_VALUED = frozenset({"-n", "--adjustment"})
_UV_VALUED = frozenset(
    {
        "--with",
        "--with-editable",
        "--with-requirements",
        "--python",
        "-p",
        "--directory",
        "--project",
        "--package",
        "--extra",
        "--group",
        "--no-group",
        "--only-group",
        "--env-file",
        "--index",
        "--default-index",
        "--index-url",
        "--extra-index-url",
        "--find-links",
        "-f",
        "--config-file",
        "--cache-dir",
        "--color",
        "--index-strategy",
        "--keyring-provider",
        "--resolution",
        "--prerelease",
        "--exclude-newer",
        "--link-mode",
        "--refresh-package",
        "--reinstall-package",
        "--upgrade-package",
        "-P",
        "--no-binary-package",
        "--no-build-package",
        "--python-platform",
        "--allow-insecure-host",
    }
)
_PY_VALUED = frozenset({"-X", "-W", "-Q"})


@dataclass(frozen=True)
class Word:
    """The command word: its index, the name a tool is looked up by (a module for `-m`), and
    the program that was run."""

    index: int
    name: str
    program: str


@dataclass(frozen=True)
class Asked:
    """What a line asks for. `count` is 1 when it says nothing; `lowerable` whether fr can fit
    the line to a smaller grant; `workers` how many workers it runs, None when as many as it is
    granted; `command` its program and recognised tool, never its arguments."""

    count: int
    lowerable: bool
    workers: int | None
    tool: str | None
    command: str


@dataclass(frozen=True)
class Fitted:
    """The line and environment that fit a grant, and what was lowered, one phrase each."""

    argv: list[str]
    env: dict[str, str]
    lowered: tuple[str, ...] = field(default=())


def _skip_options(argv: Sequence[str], i: int, valued: frozenset[str]) -> int:
    """The index of the first word after the options at *i*, `--` consumed."""
    while i < len(argv) and argv[i].startswith("-") and argv[i] != "-":
        word = argv[i]
        if word == "--":
            return i + 1
        i += 2 if word in valued else 1
    return i


def _after_dashdash(argv: Sequence[str], i: int) -> int | None:
    try:
        return argv.index("--", i) + 1
    except ValueError:
        return None


def command_word(argv: Sequence[str]) -> Word | None:
    """The command word behind the prefixes, or None when there is none fr can name."""
    i = 0
    while i < len(argv):
        word, base = argv[i], os.path.basename(argv[i])
        rest = argv[i + 1 : i + 3]
        if _ASSIGNMENT.match(word):
            i += 1
        elif base == "env":
            i += 1
            while i < len(argv) and (argv[i].startswith("-") or _ASSIGNMENT.match(argv[i])):
                if argv[i] in ("-S", "--split-string") or argv[i].startswith("-S"):
                    return None
                if argv[i] == "--":
                    i += 1
                    break
                i += 2 if argv[i] in _ENV_VALUED else 1
        elif base == "nice":
            i = _skip_options(argv, i + 1, _NICE_VALUED)
        elif base == "uv" and rest[:1] == ["run"]:
            i = _skip_uv(argv, i + 2)
            if i < len(argv) and argv[i - 1] in ("-m", "--module"):
                return Word(i, argv[i], "uv")
        elif base == "fr" and rest in (["isolation", "exec"], ["hosts", "run"]):
            after = _after_dashdash(argv, i + 3)
            if after is None:
                return None
            i = after
        elif _PYTHON.fullmatch(base):
            j = i + 1
            while j < len(argv) and argv[j].startswith("-") and argv[j] != "-":
                if argv[j] == "-m":
                    return Word(j + 1, argv[j + 1], base) if j + 1 < len(argv) else None
                if argv[j] in ("-c", "--"):
                    break
                j += 2 if argv[j] in _PY_VALUED else 1
            return Word(i, base, base)
        else:
            return Word(i, base, base)
    return None


def _skip_uv(argv: Sequence[str], i: int) -> int:
    """The index after `uv run`'s options; a `-m` stays the word before the module."""
    while i < len(argv) and argv[i].startswith("-") and argv[i] != "-":
        word = argv[i]
        if word == "--":
            return i + 1
        if word in ("-m", "--module"):
            return i + 1
        i += 2 if word in _UV_VALUED else 1
    return i


@dataclass(frozen=True)
class _Count:
    """One count flag in the line: where, in which form, and what it says (None: every CPU,
    a number otherwise; `bad` when it is no number fr reads)."""

    index: int
    form: Literal["split", "joined", "equals", "long-split", "long-equals", "bare", "long-bare"]
    value: int | None
    bad: bool = False


def _value(tool: Tool, text: str) -> tuple[int | None, bool]:
    if text.isdigit():
        return int(text), False
    if text in tool.words:
        return None, False
    return None, True


def _counts(argv: Sequence[str], word: Word, tool: Tool) -> list[_Count]:
    found: list[_Count] = []
    i = word.index + 1
    while i < len(argv):
        arg = argv[i]
        if tool.stop is not None and arg == tool.stop:
            break
        nxt = argv[i + 1] if i + 1 < len(argv) else None
        if arg == tool.short:
            if tool.optional and (nxt is None or not nxt.isdigit()):
                found.append(_Count(i, "bare", None))
            elif nxt is not None:
                found.append(_Count(i, "split", *_value(tool, nxt)))
                i += 1
        elif arg.startswith(tool.short + "=") and not tool.optional:
            found.append(_Count(i, "equals", *_value(tool, arg[len(tool.short) + 1 :])))
        elif arg.startswith(tool.short) and len(arg) > len(tool.short) and not arg.startswith("--"):
            found.append(_Count(i, "joined", *_value(tool, arg[len(tool.short) :])))
        elif tool.long is not None and arg == tool.long:
            if tool.bare:
                found.append(_Count(i, "long-bare", None))
            elif nxt is not None:
                found.append(_Count(i, "long-split", *_value(tool, nxt)))
                i += 1
        elif tool.long is not None and arg.startswith(tool.long + "="):
            found.append(_Count(i, "long-equals", *_value(tool, arg[len(tool.long) + 1 :])))
        i += 1
    return found


def _makeflags(env: Mapping[str, str]) -> tuple[int, int | None] | None:
    """The `-j` of `MAKEFLAGS`: its word's index and value (None: every CPU), or None when it
    has none or carries a make jobserver."""
    flags = env.get("MAKEFLAGS", "")
    if any(j in flags for j in _JOBSERVER):
        return None
    words = flags.split()
    for n in range(len(words) - 1, -1, -1):
        w = words[n]
        if w == "-j":
            return n, None
        if w.startswith("-j") and w[2:].isdigit():
            return n, int(w[2:])
        if w.startswith("--jobs=") and w[7:].isdigit():
            return n, int(w[7:])
    return None


def _command(argv: Sequence[str], tool: Tool | None) -> str:
    program = os.path.basename(argv[0]) if argv else ""
    if tool is None or program == tool.name or program in tool.programs:
        return program
    return f"{program} ({tool.name})"


def asked(argv: Sequence[str], env: Mapping[str, str], cpus: int | None) -> Asked:
    """What *argv* asks for, with *env* its environment and *cpus* the host's (every CPU)."""
    every = cpus or 1
    word = command_word(argv)
    tool = _BY_PROGRAM.get(word.name) if word is not None else None
    placeholder = any(CPUS_WORD in a for a in argv)
    if tool is None or word is None:
        return Asked(
            count=1,
            lowerable=placeholder,
            workers=None if placeholder else 1,
            tool=None,
            command=_command(argv, None),
        )
    counts = [c for c in _counts(argv, word, tool) if not c.bad]
    command = _command(argv, tool)
    if counts:
        value = counts[-1].value
    elif tool.name == "make" and (flags := _makeflags(env)) is not None:
        value = flags[1]
    elif tool.absent == "every":
        value = None
    else:
        return Asked(1, True, None if placeholder else 1, tool.name, command)
    if value == 0:  # pytest -n 0: no workers at all
        return Asked(1, True, 1, tool.name, command)
    if value is None:
        return Asked(every, True, None, tool.name, command)
    return Asked(value, True, value, tool.name, command)


def _set(count: _Count, argv: list[str], tool: Tool, cpus: int) -> str:
    """Write *cpus* into *argv* at *count*; the phrase of what changed."""
    i = count.index
    before = argv[i] if count.form not in ("split", "long-split") else f"{argv[i]} {argv[i + 1]}"
    if count.form in ("split", "long-split"):
        argv[i + 1] = str(cpus)
    elif count.form == "joined":
        argv[i] = f"{tool.short}{cpus}"
    elif count.form == "equals":
        argv[i] = f"{tool.short}={cpus}"
    elif count.form == "bare":
        argv[i] = f"{tool.short}{cpus}"
    else:  # long-equals, long-bare
        argv[i] = f"{tool.long}={cpus}"
    after = argv[i] if count.form not in ("split", "long-split") else f"{argv[i]} {argv[i + 1]}"
    return f"{before} -> {after}"


def fitted(
    argv: Sequence[str], env: Mapping[str, str], cpus: int
) -> tuple[list[str], dict[str, str], list[str]]:
    """*argv* and its `MAKEFLAGS` with every count above *cpus* lowered to it, and the phrases."""
    line, out, lowered = list(argv), dict(env), []
    if any(CPUS_WORD in a for a in line):
        line = [a.replace(CPUS_WORD, str(cpus)) for a in line]
        lowered.append(f"{CPUS_WORD} -> {cpus}")
    word = command_word(argv)
    tool = _BY_PROGRAM.get(word.name) if word is not None else None
    if tool is None or word is None:
        return line, out, lowered
    counts = [c for c in _counts(argv, word, tool) if not c.bad]
    for count in counts:
        if count.value is None or count.value > cpus:
            lowered.append(_set(count, line, tool, cpus))
    if counts:
        return line, out, lowered
    if tool.name == "make" and (flags := _makeflags(env)) is not None:
        n, value = flags
        if value is None or value > cpus:
            words = env["MAKEFLAGS"].split(" ")
            # the n-th non-empty word, kept in its place among the spaces
            seen = -1
            for k, w in enumerate(words):
                if w:
                    seen += 1
                    if seen == n:
                        words[k] = f"--jobs={cpus}" if w.startswith("--jobs") else f"-j{cpus}"
                        lowered.append(f"MAKEFLAGS {w} -> {words[k]}")
                        break
            out["MAKEFLAGS"] = " ".join(words)
    elif tool.insert:
        line.insert(word.index + 1, f"{tool.short}{cpus}")
        lowered.append(f"{tool.name} gets {tool.short}{cpus}")
    return line, out, lowered


def tool_env(env: Mapping[str, str], cpus: int) -> dict[str, str]:
    """*env* with `TOOL_VARIABLES` set to *cpus*, a lower whole number of the caller kept."""
    out = dict(env)
    out["FR_COMPUTE_CPUS"] = str(cpus)
    for name in TOOL_VARIABLES[1:]:
        had = env.get(name, "")
        out[name] = had if had.isdigit() and 1 <= int(had) <= cpus else str(cpus)
    return out


def fit(argv: Sequence[str], env: Mapping[str, str], cpus: int) -> Fitted:
    """The line and environment a command granted *cpus* runs with."""
    line, out, lowered = fitted(argv, env, cpus)
    return Fitted(argv=line, env=tool_env(out, cpus), lowered=tuple(lowered))
