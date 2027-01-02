"""What a command line asks for, and the line that fits a grant (spec
2026-12-batch-compute-admission R4). Pure: the host's CPU count comes in.

A tool is recognised only as the command word behind the prefixes (`uv run`, `python -m`,
`env`, `nice`, `fr isolation exec --`, `fr hosts run --`), never anywhere in the line, so
`grep pytest -n 4 file` is left alone. A count above the grant is lowered to it, one without a
number becomes it, and nothing else on the line changes. `{cpus}` in any argument is the grant.
A spelling fr cannot read for sure (a cluster with an option that takes a value, a count that
is no number) is left as it is. The option grammars are those of each tool's `--help`.

Any other program runs on what it asked, and `undeclared` gives the line that tells how to
declare its workers (spec 2027-01-batch-custom-compute-budget R1, R2).
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from fr.command_prefix import (
    ENV_VALUED,
    HOSTS_RUN_VALUED,
    NICE_VALUED,
    UV_GLOBAL_VALUED,
    UV_RUN_VALUED,
    skip_options,
)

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
    runs; `zero` what a count of 0 means; `optional` whether the flag alone means every CPU,
    so that it takes the next word only when that is a number; `stop` a word after which
    nothing is read; `insert` whether a line without a count gets the flag with the grant;
    `flags` the short options that take no value, which may stand before the count's letter in
    one word (`-kj8`)."""

    name: str
    programs: tuple[str, ...]
    short: str
    long: str | None
    words: tuple[str, ...] = ()
    absent: Literal["one", "every"] = "one"
    zero: Literal["none", "every"] = "none"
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
        optional=True,
        flags="bmBdeihknpqrRsStvwL",
    ),
    Tool("ninja", ("ninja",), "-j", None, absent="every", zero="every", insert=True, flags="vnh"),
    Tool("cargo", ("cargo",), "-j", "--jobs", absent="every", stop="--", flags="vqh"),
)
_BY_PROGRAM = {p: t for t in TOOLS for p in t.programs}

_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_ENV_UNREAD = re.compile(r"-[i0v]*S|--split-string|-[i0v]+[uCP]\Z")
"""An option of `env` after which fr does not look for the command: one that holds it in its
value, or a cluster whose last option takes the next word, as `-iu NAME`."""
_PYTHON = re.compile(r"python[0-9.]*")
_PY_VALUED = frozenset({"-X", "-W", "-Q"})


@dataclass(frozen=True)
class Word:
    """The command word: its index, the name a tool is looked up by (a module for `-m`), the
    program that was run, where the command behind the first `fr hosts run` starts (0: it is
    behind none), the `NAME=value` words before it, by name, with their index, and whether
    `fr isolation exec` stands before that `fr hosts run` (behind none: before the word)."""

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


def _after_dashdash(argv: Sequence[str], i: int) -> int | None:
    try:
        return argv.index("--", i) + 1
    except ValueError:
        return None


def command_word(argv: Sequence[str]) -> Word | None:
    """The command word behind the prefixes, or None when there is none fr can name."""
    i, wrapped, isolated = 0, 0, False
    assigned: dict[str, int] = {}

    def found(index: int, program: str) -> Word:
        name = os.path.basename(argv[index]) if index == i else argv[index]
        return Word(index, name, program, wrapped, assigned, isolated)

    while i < len(argv):
        word, base = argv[i], os.path.basename(argv[i])
        if _ASSIGNMENT.match(word):
            assigned[word.partition("=")[0]] = i
            i += 1
        elif base == "env":
            after = skip_options(argv, i + 1, ENV_VALUED)
            after += argv[after : after + 1] == ["-"]  # `env -` is `env -i`
            if any(_ENV_UNREAD.match(a) for a in argv[i + 1 : after]):
                return found(i, base)
            while after < len(argv) and "=" in argv[after]:  # env sets every such word
                assigned[argv[after].partition("=")[0]] = after
                after += 1
            i = after
        elif base == "nice":
            i = skip_options(argv, i + 1, NICE_VALUED)
        elif base == "uv":
            run = skip_options(argv, i + 1, UV_GLOBAL_VALUED)
            if argv[run : run + 1] != ["run"]:
                return found(i, base)
            after = _skip_uv(argv, run + 1)
            if after < len(argv) and argv[after - 1] in ("-m", "--module"):
                return found(after, base)
            i = after
        elif base == "fr" and argv[i + 1 : i + 3] == ["isolation", "exec"]:
            command = _after_dashdash(argv, i + 3)
            if command is None:
                return None
            i, isolated = command, isolated or not wrapped
        elif base == "fr" and argv[i + 1 : i + 3] == ["hosts", "run"]:
            i = skip_options(argv, i + 3, HOSTS_RUN_VALUED)
            wrapped = wrapped or i
        elif _PYTHON.fullmatch(base):
            module = _python_module(argv, i + 1)
            return None if module == len(argv) else found(module or i, base)
        else:
            return found(i, base)
    return None


def _python_module(argv: Sequence[str], i: int) -> int | None:
    """The index of the module python's options at *i* name with `-m`, None without one."""
    while i < len(argv) and argv[i].startswith("-") and argv[i] not in ("-", "-c", "--"):
        if argv[i] == "-m":
            return i + 1
        i += 2 if argv[i] in _PY_VALUED else 1
    return None


def _skip_uv(argv: Sequence[str], i: int) -> int:
    """The index after `uv run`'s options; a `-m` stays the word before the module."""
    while i < len(argv) and argv[i].startswith("-") and argv[i] != "-":
        word = argv[i]
        if word == "--":
            return i + 1
        if word in ("-m", "--module"):
            return i + 1
        i += 2 if word in UV_RUN_VALUED else 1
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
            elif nxt is not None and _value(tool, nxt)[0] and (not tool.optional or _number(nxt)):
                found.append(_Count(i, "long-split", tool.long, _value(tool, nxt)[1]))
                taken = 2
            elif tool.optional:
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


def program(argv: Sequence[str], said: Asked) -> str:
    """The program *argv* runs, as a line may name it: the command word's name, never an
    argument or a directory; for a program that is a URL, which can carry a token, the first
    word of the line. With the tool fr recognised in it, when that is another name."""
    word = command_word(argv)
    if word is not None and "://" not in argv[word.index]:
        name = word.name
    else:
        name = os.path.basename(argv[0]) if argv else ""
    return name if said.tool in (None, name) else f"{name} ({said.tool})"


def undeclared(
    argv: Sequence[str], said: Asked, cpus: tuple[int, int | None] | None, granted: int
) -> str | None:
    """The line for a program whose workers fr does not read, or None. *said* is what *argv*
    asks for, *cpus* the most and the least of `--cpus` (the least None for `--cpus N`, all
    None without the option), *granted* what it got. Without `--cpus` it tells how to declare
    parallel work; with a range granted in part and no `{cpus}` on the line, that nothing on
    the line follows the grant. A known tool, a fixed count, a whole grant and a command behind
    another `fr hosts run`, which speaks for its own, get none. The line names the program as
    `program` does."""
    word = command_word(argv)
    if said.tool is not None or (word is not None and word.wrapped):
        return None
    name = program(argv, said)
    if cpus is None:  # such a program asks for 1, and is granted it
        return (
            f"1 CPU is reserved for {name}. If it works in parallel, stop it and declare that: "
            f"`fr hosts run --cpus MIN-MAX -- …`, with `{CPUS_WORD}` where it takes its worker "
            "count"
        )
    most, least = cpus
    if least is None or granted >= most or any(CPUS_WORD in a for a in argv):
        return None
    return (
        f"{name} was granted {granted} of the {most} CPUs asked, and nothing on its command "
        "line follows the grant: it must take its worker count from FR_COMPUTE_CPUS, or from "
        f"`{CPUS_WORD}` in an argument"
    )


def cpus_filled(command: str, mark: str) -> bool:
    """Whether a `fr hosts run` with `--cpus` fills in every *mark* (where `{cpus}` stands) of
    the shell line *command* (spec 2027-01-batch-custom-compute-budget R4): the nearest one
    before it in its own simple command. A quoted text is one argument of the command around it,
    or a command itself (`sh -c '…'`). A `$( )` and a text in backquotes are commands of their
    own, except in double quotes, where they are read as part of the argument. `${ }` and
    comments are read as plain text. `fr.ops.lint.simple_commands` does not fit: it reads a
    quoted operator that stands alone, as in `find … -exec … ';'`, as a real one, which ends
    the command."""
    said, i = "", 0  # the simple command so far, with "x" for what was quoted or substituted
    while i < len(command):
        char, pair = command[i], command[i : i + 2]
        if command.startswith(mark, i):
            if not _fills(said):
                return False
            said, i = said + "x", i + len(mark)
        elif char == "\\":
            said, i = said + ("" if pair == "\\\n" else "x"), i + 2
        elif char in "'\"":
            end = _end(command, i + 1, char)
            inner = command[i + 1 : end]
            if mark in inner and not (_fills(said) or cpus_filled(inner, mark)):
                return False
            said, i = said + "x", end + 1
        elif char in "(`" or pair in ("$(", "<(", ">("):
            start = i + (1 if char in "(`" else 2)
            end = _end(command, start, "`" if char == "`" else ")")
            if not cpus_filled(command[start:end], mark):
                return False
            said, i = "" if char == "(" else said + "x", end + 1
        elif char in ";|\n" or (char == "&" and pair != "&>" and said[-1:] not in ("<", ">")):
            said, i = "", i + 1
        else:
            said, i = said + char, i + 1
    return True


def _end(text: str, i: int, closer: str) -> int:
    """The index of the *closer* (a quote, a backquote or `)`) of what was opened just before
    *i*, the end of *text* without one."""
    while i < len(text) and text[i] != closer:
        if closer == "'":
            i += 1
        elif text[i] == "\\":
            i += 2
        elif text.startswith("$(", i):
            i = _end(text, i + 2, ")") + 1
        elif closer == ")" and text[i] in "'\"(":
            i = _end(text, i + 1, ")" if text[i] == "(" else text[i]) + 1
        else:
            i += 1
    return min(i, len(text))


def _fills(said: str) -> bool:
    """Whether the last `fr hosts run` of the simple command *said* has `--cpus` and ends its
    options before the next word."""
    words = f"{said}x".split()  # the word that holds the mark comes last
    runs = [
        n
        for n in range(len(words) - 2)
        if os.path.basename(words[n]) == "fr" and words[n + 1 : n + 3] == ["hosts", "run"]
    ]
    if not runs:
        return False
    end = skip_options(words, runs[-1] + 3, HOSTS_RUN_VALUED)
    options = words[runs[-1] + 3 : end]
    return end < len(words) and any(w == "--cpus" or w.startswith("--cpus=") for w in options)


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


def tool_env(env: Mapping[str, str], cpus: int) -> dict[str, str]:
    """*env* with `TOOL_VARIABLES` set to *cpus*, a lower whole number of the caller kept."""
    out = dict(env)
    out["FR_COMPUTE_CPUS"] = str(cpus)
    for name in TOOL_VARIABLES[1:]:
        had = env.get(name, "")
        out[name] = had if had.isdigit() and 1 <= int(had) <= cpus else str(cpus)
    return out


def fit(argv: Sequence[str], env: Mapping[str, str], cpus: int) -> Fitted:
    """The line and environment a command granted *cpus* runs with: every count above it, on
    the line or in `MAKEFLAGS`, lowered to it, and the variables set."""
    line, out = list(argv), tool_env(env, cpus)
    lowered: list[str] = []
    word = command_word(argv)
    if word is not None and word.wrapped and not word.isolated:
        # an inner `fr hosts run` fits its own command; one in a container cannot see this grant
        own = [a.replace(CPUS_WORD, str(cpus)) for a in line[: word.wrapped]]
        if own != line[: word.wrapped]:
            lowered.append(f"{CPUS_WORD} -> {cpus}")
        return Fitted(own + line[word.wrapped :], out, tuple(lowered))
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
        return Fitted(line, out, tuple(lowered))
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
    return Fitted(line, out, tuple(lowered))
