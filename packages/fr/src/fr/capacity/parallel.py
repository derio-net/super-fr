"""What a command line asks for, and the line that fits a grant (spec
2026-12-batch-compute-admission R4). Pure: the host's CPU count comes in.

A tool is recognised only as the command word behind the prefixes (`uv run`, `python -m`,
`env`, `nice`, `fr isolation exec --`, `fr hosts run --`), never anywhere in the line, so
`grep pytest -n 4 file` is left alone. A count above the grant is lowered to it, one without a
number becomes it, and nothing else on the line changes. `{cpus}` in any argument is the grant.
A spelling fr cannot read for sure (a cluster with an option that takes a value, a count that
is no number) is left as it is. The option grammars are those of each tool's `--help`.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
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
    runs; `zero` what a count of 0 means; `bare` whether the flag alone means every CPU;
    `optional` whether its short flag takes the next word only when it is a number; `stop` a
    word after which nothing is read; `insert` whether a line without a count gets the flag
    with the grant; `flags` the short options that take no value, which may stand before the
    count's letter in one word (`-kj8`)."""

    name: str
    programs: tuple[str, ...]
    short: str
    long: str | None
    words: tuple[str, ...] = ()
    absent: Literal["one", "every"] = "one"
    zero: Literal["none", "every"] = "none"
    bare: bool = False
    optional: bool = False
    stop: str | None = None
    insert: bool = False
    flags: str = ""


TOOLS = (
    Tool(
        "pytest",
        ("pytest", "py.test"),
        "-n",
        "--numprocesses",
        words=("auto", "logical"),
        flags="xqvslh",
    ),
    Tool(
        "make",
        ("make", "gmake"),
        "-j",
        "--jobs",
        bare=True,
        optional=True,
        flags="bmBdeihknpqrRsStvwL",
    ),
    Tool("ninja", ("ninja",), "-j", None, absent="every", zero="every", insert=True, flags="vnh"),
    Tool("cargo", ("cargo",), "-j", "--jobs", absent="every", stop="--", flags="vqh"),
)
_BY_PROGRAM = {p: t for t in TOOLS for p in t.programs}

_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_PYTHON = re.compile(r"python[0-9.]*")
_ENV_VALUED = frozenset({"-u", "--unset", "-C", "--chdir", "-P"})
_NICE_VALUED = frozenset({"-n", "--adjustment"})
_UV_GLOBAL_VALUED = frozenset(
    {"--cache-dir", "--color", "--allow-insecure-host", "--directory", "--project", "--config-file"}
)
"""`uv --help`: the options before `run` that take the next word."""
_UV_VALUED = frozenset(
    {
        *_UV_GLOBAL_VALUED,
        *("--extra", "--no-extra", "--group", "--no-group", "--only-group", "--env-file"),
        *("-w", "--with", "--with-editable", "--with-requirements", "--package"),
        *("--python-platform", "--index", "--default-index", "-i", "--index-url"),
        *("--extra-index-url", "-f", "--find-links", "--index-strategy", "--keyring-provider"),
        *("-P", "--upgrade-package", "--upgrade-group", "--resolution", "--prerelease"),
        *("--fork-strategy", "--exclude-newer", "--exclude-newer-package"),
        *("--no-sources-package", "--reinstall-package", "--link-mode", "-C", "--config-setting"),
        *("--config-settings-package", "--no-build-isolation-package", "--no-build-package"),
        *("--no-binary-package", "--refresh-package", "-p", "--python", "--python-preference"),
    }
)
"""`uv run --help`: the options that take the next word."""
_PY_VALUED = frozenset({"-X", "-W", "-Q"})


@dataclass(frozen=True)
class Word:
    """The command word: its index, the name a tool is looked up by (a module for `-m`), the
    program that was run, where the command behind the first `fr hosts run` starts (0: it is
    behind none), the `NAME=value` words before it, by name, with their index, and whether
    `fr isolation exec` stands before that `fr hosts run`."""

    index: int
    name: str
    program: str
    wrapped: int = 0
    assigned: Mapping[str, int] = field(default_factory=dict)
    isolated: bool = False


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


def _hosts_run(argv: Sequence[str], i: int) -> int:
    """The index of the command after `fr hosts run`'s options at *i*."""
    return _skip_options(argv, i, frozenset({"--cpus", "--wait"}))


def command_word(argv: Sequence[str]) -> Word | None:
    """The command word behind the prefixes, or None when there is none fr can name."""
    word = _command_word(argv)
    if word is None or not word.wrapped:
        return word
    before = list(argv[: word.wrapped])
    isolated = any(before[i : i + 2] == ["isolation", "exec"] for i in range(len(before)))
    return replace(word, isolated=isolated)


def _command_word(argv: Sequence[str]) -> Word | None:
    i, wrapped, assigned = 0, 0, {}
    while i < len(argv):
        word, base = argv[i], os.path.basename(argv[i])
        if _ASSIGNMENT.match(word):
            assigned[word.partition("=")[0]] = i
            i += 1
        elif base == "env":
            i += 1
            while i < len(argv) and (argv[i].startswith("-") or _ASSIGNMENT.match(argv[i])):
                if argv[i] in ("-S", "--split-string") or argv[i].startswith("-S"):
                    return None
                if argv[i] == "--":
                    i += 1
                    break
                if _ASSIGNMENT.match(argv[i]):
                    assigned[argv[i].partition("=")[0]] = i
                    i += 1
                else:
                    i += 2 if argv[i] in _ENV_VALUED else 1
        elif base == "nice":
            i = _skip_options(argv, i + 1, _NICE_VALUED)
        elif base == "uv":
            j = i + 1
            while j < len(argv) and argv[j].startswith("-") and argv[j] != "--":
                j += 2 if argv[j] in _UV_GLOBAL_VALUED else 1
            if argv[j : j + 1] != ["run"]:
                return Word(i, base, base, wrapped, assigned)
            i = _skip_uv(argv, j + 1)
            if i < len(argv) and argv[i - 1] in ("-m", "--module"):
                return Word(i, argv[i], "uv", wrapped, assigned)
        elif base == "fr" and argv[i + 1 : i + 3] == ["isolation", "exec"]:
            after = _after_dashdash(argv, i + 3)
            if after is None:
                return None
            i = after
        elif base == "fr" and argv[i + 1 : i + 3] == ["hosts", "run"]:
            i = _hosts_run(argv, i + 3)
            wrapped = wrapped or i
        elif _PYTHON.fullmatch(base):
            j = i + 1
            while j < len(argv) and argv[j].startswith("-") and argv[j] != "-":
                if argv[j] == "-m":
                    if j + 1 >= len(argv):
                        return None
                    return Word(j + 1, argv[j + 1], base, wrapped, assigned)
                if argv[j] in ("-c", "--"):
                    break
                j += 2 if argv[j] in _PY_VALUED else 1
            return Word(i, base, base, wrapped, assigned)
        else:
            return Word(i, base, base, wrapped, assigned)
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


Form = Literal["split", "joined", "bare", "long-split", "long-equals", "long-bare"]


@dataclass(frozen=True)
class _Count:
    """One count in the line: where, in which form, what stands before its value in the word
    (`-j`, `-kj`, `--jobs=`), and what it says (None: every CPU)."""

    index: int
    form: Form
    head: str
    value: int | None


def _number(text: str) -> bool:
    """Whether *text* is a count in a word of its own after an option whose value is
    optional: a number, or `{cpus}`, which becomes one."""
    return text.isdigit() or text == CPUS_WORD


def _value(tool: Tool, text: str) -> tuple[bool, int | None]:
    """Whether *text* is a count fr reads, and its value (None: every CPU)."""
    if text == CPUS_WORD or text in tool.words:
        return True, None
    if text.isdigit():
        value = int(text)
        return True, None if value == 0 and tool.zero == "every" else value
    return False, None


def _short(tool: Tool, arg: str, nxt: str | None, i: int) -> tuple[_Count | None, int]:
    """The count in a short-option word (`-j8`, `-kj`, `-xn 8`), and how many words it took."""
    letter = tool.short[1]
    k = 1
    while k < len(arg) and arg[k] in tool.flags:
        k += 1
    if k == len(arg) or arg[k] != letter:
        return None, 1
    head, rest = arg[: k + 1], arg[k + 1 :]
    if rest.startswith("=") and k == 1 and not tool.optional:  # `-n=8`, as argparse reads it
        head, rest = head + "=", rest[1:]
    if rest:
        ok, value = _value(tool, rest)
        return (_Count(i, "joined", head, value) if ok else None), 1
    if nxt is not None:
        ok, value = _value(tool, nxt)
        if ok and (not tool.optional or _number(nxt)):
            return _Count(i, "split", head, value), 2
    if tool.optional:
        return _Count(i, "bare", head, None), 1
    return None, 1


def _counts(argv: Sequence[str], word: Word, tool: Tool) -> list[_Count] | None:
    """Every count on the line, or None when one cannot be read for sure."""
    found: list[_Count] = []
    i = word.index + 1
    while i < len(argv):
        arg = argv[i]
        if tool.stop is not None and arg == tool.stop:
            break
        nxt = argv[i + 1] if i + 1 < len(argv) else None
        taken = 1
        if tool.long is not None and (arg == tool.long or arg.startswith(tool.long + "=")):
            if "=" in arg:
                ok, value = _value(tool, arg.partition("=")[2])
                if not ok:
                    return None
                found.append(_Count(i, "long-equals", tool.long + "=", value))
            elif nxt is not None and _value(tool, nxt)[0] and (not tool.bare or _number(nxt)):
                found.append(_Count(i, "long-split", tool.long, _value(tool, nxt)[1]))
                taken = 2
            elif tool.bare:
                found.append(_Count(i, "long-bare", tool.long, None))
            else:
                return None
        elif arg.startswith("-") and not arg.startswith("--") and len(arg) > 1:
            count, taken = _short(tool, arg, nxt, i)
            if count is not None:
                found.append(count)
            elif tool.short[1] in arg[1:] and all(
                c in tool.flags for c in arg[1 : arg.index(tool.short[1], 1)]
            ):
                return None  # its letter is there, but what follows is no count
        i += taken
    return found


def _makeflags(flags: str) -> tuple[int, int, int | None] | None:
    """The `-j` of a `MAKEFLAGS` value: the index of its word, how many words it is, and its
    value (None: every CPU); None when it has none, or carries a make jobserver."""
    if any(j in flags for j in _JOBSERVER):
        return None
    words = flags.split()
    for n in range(len(words) - 1, -1, -1):
        w = words[n]
        if w == "-j":
            nxt = words[n + 1] if n + 1 < len(words) else ""
            if nxt == CPUS_WORD:
                return n, 2, None
            return (n, 2, int(nxt)) if nxt.isdigit() else (n, 1, None)
        if w.startswith("-j") and w[2:].isdigit():
            return n, 1, int(w[2:])
        if w.startswith("--jobs=") and w[7:].isdigit():
            return n, 1, int(w[7:])
    return None


def _command(argv: Sequence[str], tool: Tool | None) -> str:
    program = os.path.basename(argv[0]) if argv else ""
    if tool is None or program == tool.name or program in tool.programs:
        return program
    return f"{program} ({tool.name})"


def _pdb(argv: Sequence[str], word: Word, tool: Tool) -> bool:
    """pytest under `--pdb`, which refuses workers: `-n auto` gives none there."""
    return tool.name == "pytest" and "--pdb" in argv[word.index + 1 :]


def _line_flags(argv: Sequence[str], word: Word, env: Mapping[str, str]) -> str:
    """The `MAKEFLAGS` the command sees: one set on the line, else the environment's."""
    at = word.assigned.get("MAKEFLAGS")
    return argv[at].partition("=")[2] if at is not None else env.get("MAKEFLAGS", "")


def asked(argv: Sequence[str], env: Mapping[str, str], cpus: int | None) -> Asked:
    """What *argv* asks for, with *env* its environment and *cpus* the host's (every CPU)."""
    every = cpus or 1
    word = command_word(argv)
    tool = _BY_PROGRAM.get(word.name) if word is not None else None
    placeholder = any(CPUS_WORD in a for a in argv)
    # behind `fr hosts run`, the workers are the inner command's own: it reserves for them
    wrapped = word is not None and word.wrapped > 0
    own = 1 if wrapped or not placeholder else None
    if tool is None or word is None:
        return Asked(1, placeholder, own, None, _command(argv, None))
    command = _command(argv, tool)
    counts = _counts(argv, word, tool)
    if counts is None:  # unread: a tool that takes every CPU by itself still does
        if tool.absent == "every":
            return Asked(every, True, 1 if wrapped else None, tool.name, command)
        return Asked(1, True, 1, tool.name, command)
    if counts:
        value = counts[-1].value
    elif tool.name == "make" and (flags := _makeflags(_line_flags(argv, word, env))) is not None:
        value = flags[2]
    elif tool.absent == "every":
        value = None
    else:
        return Asked(1, True, own, tool.name, command)
    if value == 0 or (value is None and _pdb(argv, word, tool)):
        return Asked(1, True, 1, tool.name, command)
    count = every if value is None else value
    workers = 1 if wrapped else (None if value is None else value)
    return Asked(count, True, workers, tool.name, command)


def _set(count: _Count, line: list[str], cpus: int) -> str:
    """Write *cpus* into *line* at *count*; the phrase of what changed."""
    i = count.index
    split = count.form in ("split", "long-split")
    before = f"{line[i]} {line[i + 1]}" if split else line[i]
    if split:
        line[i + 1] = str(cpus)
    elif count.form == "long-bare":
        line[i] = f"{count.head}={cpus}"
    else:
        line[i] = f"{count.head}{cpus}"
    after = f"{line[i]} {line[i + 1]}" if split else line[i]
    return f"{before} -> {after}"


def _fit_flags(flags: str, cpus: int) -> str | None:
    """*flags* with its `-j` lowered to *cpus*, or None when it needs no change."""
    found = _makeflags(flags)
    if found is None:
        return None
    n, width, value = found
    if value is not None and value <= cpus:
        return None
    words = flags.split()
    words[n : n + width] = [f"--jobs={cpus}" if words[n].startswith("--jobs") else f"-j{cpus}"]
    return " ".join(words)


def fitted(
    argv: Sequence[str], env: Mapping[str, str], cpus: int
) -> tuple[list[str], dict[str, str], list[str]]:
    """*argv* and its `MAKEFLAGS` with every count above *cpus* lowered to it, and the phrases."""
    line, out = list(argv), dict(env)
    lowered: list[str] = []
    word = command_word(argv)
    if word is not None and word.wrapped and not word.isolated:
        # an inner `fr hosts run` fits its own command; one in a container cannot see this grant
        own = [a.replace(CPUS_WORD, str(cpus)) for a in line[: word.wrapped]]
        if own != line[: word.wrapped]:
            lowered.append(f"{CPUS_WORD} -> {cpus}")
        return own + line[word.wrapped :], out, lowered
    tool = _BY_PROGRAM.get(word.name) if word is not None else None
    counts = _counts(argv, word, tool) if tool is not None and word is not None else None
    for count in counts or ():
        if count.value is None and _pdb(argv, word, tool):  # type: ignore[arg-type]
            continue
        if count.value is None or count.value > cpus:
            lowered.append(_set(count, line, cpus))
    if any(CPUS_WORD in a for a in line):
        line = [a.replace(CPUS_WORD, str(cpus)) for a in line]
        lowered.append(f"{CPUS_WORD} -> {cpus}")
    if tool is None or word is None or counts is None or counts:
        return line, out, lowered
    if tool.name == "make":
        at = word.assigned.get("MAKEFLAGS")
        flags = _line_flags(argv, word, env)
        new = _fit_flags(flags, cpus)
        if new is not None:
            if at is not None:
                line[at] = f"MAKEFLAGS={new}"
            else:
                out["MAKEFLAGS"] = new
            lowered.append(f"MAKEFLAGS {flags.strip()} -> {new}")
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
