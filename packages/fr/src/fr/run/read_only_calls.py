"""Whether a tool call of a subagent can have written a file (spec
2026-12-batch-review-convergence R12): what decides if an earlier reviewer or checker may be
resumed to check a fix. An allowlist: a tool or a shell command fr does not know to be
read-only counts as one that writes (an interpreter, a test run and a build among them).

The shell reading allows only plain commands joined by `;`, `&&`, `||`, `|` or a newline.
Everything a shell could use to run or write something else is refused as text: a variable,
a substitution, a redirect to a file, a here-doc, a brace, a background `&`. Since every
earlier command of the agent passed the same reading, no alias, function or `PATH` it set can
give an allowed name another meaning.

Pure text, no I/O. Engine code: no `typer`, no `rich`, no `fr.commands`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Any, Final

READ_ONLY_TOOLS: Final = frozenset(
    {
        *("read", "grep", "glob", "find", "web_search", "wait", "todo"),  # omp
        *("Read", "Grep", "Glob", "LS", "ToolSearch", "TodoWrite", "WebFetch", "WebSearch"),
        "SubagentHandback",
    }
)
"""The tools of omp and Claude Code that only read, or only talk to the harness."""

SHELL_TOOLS: Final = frozenset({"bash", "Bash"})
_SHELL_INPUT: Final = frozenset(
    {
        *("command", "i", "description", "timeout", "cwd", "pty", "async", "notify", "ready"),
        *("name", "run_in_background"),
    }
)
"""The inputs of a shell call that change nothing about what its command does (`env` would)."""

_PLAIN: Final = frozenset(
    "cat head tail wc nl cut tr ls pwd cd stat basename dirname realpath readlink echo "
    "true false test [ cmp comm diff grep egrep fgrep jq sleep which".split()
)
"""Programs with no option that writes a file or runs a program."""

_GIT_READS: Final = frozenset(
    "diff show log status rev-parse rev-list ls-files ls-tree cat-file merge-base blame grep "
    "describe name-rev shortlog for-each-ref show-ref diff-tree diff-index".split()
)
_FIND_TESTS: Final = frozenset(
    "-name -iname -path -ipath -type -maxdepth -mindepth -not -o -a -and -or -print -print0 "
    "-size -mtime -newer -empty -prune -L -H -P".split()
)


def _git(args: list[str]) -> bool:
    while args and args[0] in ("--no-pager", "-P", "-C"):
        args = args[2:] if args[0] == "-C" else args[1:]
    if not args or args[0] not in _GIT_READS:
        return False
    # `--output` writes, `-O`/`--open-files-in-pager` and `--ext-diff` run a program, and git
    # takes any unambiguous abbreviation of a long option.
    return not any(
        a.startswith(("-O", "--ext")) or (a.startswith("--o") and a != "--oneline")
        for a in args[1:]
    )


def _sed(args: list[str]) -> bool:
    line = r"(?:\d+|\$)(?:,(?:\d+|\$))?p"
    return (
        len(args) >= 2
        and args[0] == "-n"
        and re.fullmatch(rf"{line}(?:;\s*{line})*;?", args[1]) is not None
        and not any(a.startswith("-") for a in args[2:])
    )


_CHECKED: Final[Mapping[str, Callable[[list[str]], bool]]] = {
    "git": _git,
    "sed": _sed,
    "rg": lambda args: not any(a.startswith(("--pre", "--hostname-bin")) for a in args),
    "find": lambda args: all(a in _FIND_TESTS for a in args if a.startswith("-")),
    "sort": lambda args: all(
        re.fullmatch(r"-[kbdfghinruV][0-9.,bdfghinruV]*", a) for a in args if a[:1] == "-"
    ),
    "uniq": lambda args: all(re.fullmatch(r"-[cdiu]+", a) for a in args),
}

_NOWHERE: Final = re.compile(r"(?:(?:[12]|&)?>{1,2}[ \t]*/dev/null(?![^\s;&|])|[12]>&[12](?!\d))")
"""A redirect that writes no file."""


def _commands(command: str) -> list[list[str]] | None:
    """The words of each plain command of `command`, or None for anything else a shell reads."""
    found: list[list[str]] = [[]]
    word: str | None = None
    at = 0

    def close() -> None:
        nonlocal word
        if word is not None:
            found[-1].append(word)
        word = None

    while at < len(command):
        char = command[at]
        if char == "'":
            end = command.find("'", at + 1)
            if end < 0:
                return None
            word = (word or "") + command[at + 1 : end]
            at = end + 1
            continue
        if char == '"':
            word = word or ""
            at += 1
            while at < len(command) and command[at] != '"':
                if command[at] in "$`":
                    return None
                if command[at] == "\\":
                    at += 1
                    if at >= len(command):
                        return None
                    if command[at] not in '$`"\\\n':
                        word += "\\"
                    if command[at] == "\n":
                        at += 1
                        continue
                word += command[at]
                at += 1
            if at >= len(command):
                return None
            at += 1
            continue
        if char == "\\":
            if at + 1 >= len(command):
                return None
            if command[at + 1] != "\n":
                word = (word or "") + command[at + 1]
            at += 2
            continue
        if char in "&12>" and (word is None or char in "&>"):
            nowhere = _NOWHERE.match(command, at)
            if nowhere is not None:
                close()
                at = nowhere.end()
                continue
        if char in " \t":
            close()
        elif char in ";\n|" or command.startswith("&&", at):
            close()
            found.append([])
            if command[at : at + 2] in ("&&", "||"):
                at += 1
        elif char == "#" and word is None:
            newline = command.find("\n", at)
            at = len(command) if newline < 0 else newline
            continue
        elif char in "$`<>&(){}" or (char in "*?[" and (not word or word.startswith("-"))):
            # A glob that begins a word, or an option, may expand to an option.
            if char != "[" or word is not None or command[at + 1 : at + 2] not in (" ", "\t"):
                return None
            word = char
        else:
            word = (word or "") + char
        at += 1
    close()
    return [words for words in found if words]


def shell_only_reads(command: str) -> bool:
    commands = _commands(command)
    if commands is None:
        return False
    return all(
        words[0] in _PLAIN or (words[0] in _CHECKED and _CHECKED[words[0]](words[1:]))
        for words in commands
    )


def may_write(tool: str, given: Mapping[str, Any]) -> str | None:
    """Why the call of `tool` with the input `given` may have written a file, or None when it
    only read."""
    if tool in READ_ONLY_TOOLS:
        return None
    if tool not in SHELL_TOOLS:
        return f"a call of its `{tool}` tool"
    command = given.get("command")
    if isinstance(command, str) and given.keys() <= _SHELL_INPUT and shell_only_reads(command):
        return None
    shown = " ".join(command.split())[:60] if isinstance(command, str) else ""
    return f"the shell command `{shown}`, which fr does not know to be read-only"
