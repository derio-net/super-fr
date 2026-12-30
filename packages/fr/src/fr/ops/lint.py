"""What a static read of an op's shell strings finds: an `apply` that cannot act (gh#1614,
below), and a pipe whose reader stops early (`early_reader`, gh#2002).

An `apply` that only prints (`echo "docker buildx build --push …"`) exits 0 and
changes nothing, so `fr ops apply` would count the op applied while the real action
never happened. `print_only` is the one predicate `fr plan self-review` (an error) and
`apply_ops` (a manual step, never "applied") both read.

It is a conservative static read of the shell string, never a sandbox, and it errs
toward "acts": a false "acts" leaves the old gap open for one op, a false "only prints"
refuses a real apply. So:

- A quote-aware scan first removes comments, heredoc bodies and every substitution
  (`$(…)`, backticks, `<(…)`, `>(…)`). Anything it cannot balance (an open quote, an
  unclosed heredoc or substitution) is not judged, so it is NOT print-only.
- What is left is print-only when every simple command's first word is a printing
  builtin (`PRINT_ONLY`), after any assignments and shell keywords, and no output
  goes to a file.
- A substitution's body runs, so it is judged too, and more narrowly: every command in
  it must compute a value (`VALUE_ONLY`, `git` only with a read subcommand). An unquoted
  heredoc body expands its substitutions, so they are judged the same way.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Callable

PRINT_ONLY = frozenset({"echo", "printf", "cat", ":", "true", "false", "printenv", "exit", "set"})
"""First words that write only to stdout/stderr (or nothing) and change no state."""

VALUE_ONLY = PRINT_ONLY | frozenset(
    {"date", "basename", "dirname", "head", "tail", "cut", "tr", "wc", "sort", "uniq",
     "grep", "pwd", "uname", "hostname", "id", "jq", "yq"}
)  # fmt: skip
"""First words a substitution body may use: commands that only compute a value."""

GIT_READ = frozenset({"rev-parse", "describe", "log", "show", "rev-list", "ls-files", "status"})
"""`git` subcommands that only read, allowed inside a substitution."""

_PREFIX = frozenset(
    {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "command", "builtin", "time"}
)
_ALONE = frozenset({"fi", "done", "}"})
_LOOP_HEAD = frozenset({"for", "select"})  # `for x in a b` names words, runs nothing
_PUNCT = frozenset("();<>|&")
_SAFE_FILES = frozenset({"/dev/stdout", "/dev/stderr", "/dev/null"})
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_DELIM = re.compile(r"-?[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([A-Za-z_][A-Za-z0-9_]*))")
_SUB = "_"
"""What a removed substitution leaves in the outer text: one inert word."""


class _UnbalancedError(ValueError):
    """The scan could not balance a quote, a substitution or a heredoc."""


def _close_paren(text: str, i: int) -> int:
    """Index just past the `)` matching the `(` before `i`, skipping quoted text."""
    depth = 1
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "'":
            j = text.find("'", i + 1)
            if j < 0:
                raise _UnbalancedError
            i = j + 1
            continue
        if c == '"':
            i = _close_quote(text, i + 1)
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise _UnbalancedError


def _close_quote(text: str, i: int) -> int:
    """Index just past the `"` closing a double-quoted string that starts at `i`."""
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
        elif c == '"':
            return i + 1
        elif text.startswith("$(", i):
            i = _close_paren(text, i + 2)
        elif c == "`":
            j = text.find("`", i + 1)
            if j < 0:
                raise _UnbalancedError
            i = j + 1
        else:
            i += 1
    raise _UnbalancedError


def _substitution(text: str, i: int, bodies: list[str]) -> int | None:
    """At `i`, a `$((…))` (skipped), `$(…)` or backtick substitution: collect its body
    and return the index after it; `None` when none starts here."""
    if text.startswith("$((", i):
        end = _close_paren(text, i + 3)  # past the inner `)`; the outer one must follow
        if end >= len(text) or text[end] != ")":
            raise _UnbalancedError
        _bodies_of(text[i + 3 : end - 1], bodies)  # `$(( $(cmd) ))` still runs cmd
        return end + 1
    if text.startswith("$(", i):
        end = _close_paren(text, i + 2)
        bodies.append(text[i + 2 : end - 1])
        return end
    if text[i] == "`":
        j = text.find("`", i + 1)
        if j < 0:
            raise _UnbalancedError
        bodies.append(text[i + 1 : j])
        return j + 1
    return None


def _bodies_of(text: str, bodies: list[str]) -> None:
    """Collect the substitutions in `text` read as one double-quoted string (a heredoc
    body, an arithmetic expression)."""
    i = 0
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        nxt = _substitution(text, i, bodies)
        i = nxt if nxt is not None else i + 1


def _scan(text: str) -> tuple[str, list[str]]:
    """`(outer, bodies)`: `text` with comments, heredoc bodies and substitutions removed
    (each substitution leaves one inert word), and the removed substitution bodies."""
    out: list[str] = []
    bodies: list[str] = []
    heredocs: list[tuple[str, bool, bool]] = []  # (delimiter, quoted, strip tabs)
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "\\":
            out.append(text[i : i + 2])
            i += 2
        elif c == "'":
            j = text.find("'", i + 1)
            if j < 0:
                raise _UnbalancedError
            out.append(text[i : j + 1])
            i = j + 1
        elif c == '"':
            j = _close_quote(text, i + 1)
            _bodies_of(text[i + 1 : j - 1], bodies)
            out.append(text[i:j])
            i = j
        elif c == "#" and (i == 0 or text[i - 1] in " \t\n;&|()"):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif c in "<>" and text.startswith("(", i + 1):
            end = _close_paren(text, i + 2)
            bodies.append(text[i + 2 : end - 1])
            out.append(_SUB)
            i = end
        elif text.startswith("<<<", i):
            out.append(" <<< ")
            i += 3
        elif text.startswith("<<", i):
            m = _DELIM.match(text, i + 2)
            if m is None:
                raise _UnbalancedError
            delim = m.group(1) or m.group(2) or m.group(3)
            quoted = m.group(3) is None or text[m.start(3) - 1] == "\\"
            heredocs.append((delim, quoted, text[i + 2] == "-"))
            out.append(" ")
            i = m.end()
        elif c == "\n" and heredocs:
            out.append("\n")
            i += 1
            for delim, quoted, dash in heredocs:
                start = i
                while True:
                    if i >= n:
                        raise _UnbalancedError  # a heredoc that never closes
                    j = text.find("\n", i)
                    line = text[i : n if j < 0 else j]
                    i = n if j < 0 else j + 1
                    if (line.lstrip("\t") if dash else line) == delim:
                        break
                if not quoted:
                    _bodies_of(text[start:i], bodies)
            heredocs = []
        else:
            nxt = _substitution(text, i, bodies)
            if nxt is not None:
                out.append(_SUB)
                i = nxt
            else:
                out.append(c)
                i += 1
    if heredocs:
        raise _UnbalancedError
    return "".join(out), bodies


def _word(token: str) -> str:
    """A command word, with a `/bin/` or `/usr/bin/` path dropped."""
    for prefix in ("/usr/bin/", "/bin/"):
        if token.startswith(prefix):
            return token[len(prefix) :]
    return token


def _tokens(text: str) -> tuple[list[str], list[str]]:
    """`(tokens, bodies)`: the shell words and operators of `text`, a newline read as `;`,
    and its substitution bodies. `ValueError` when it cannot be balanced."""
    outer, bodies = _scan(text)
    lexer = shlex.shlex(outer.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""  # `_scan` already removed the comments
    return list(lexer), bodies


def _acts(text: str, allowed: Callable[[str, str | None], bool]) -> bool:
    """Whether `text` may change state: a command `allowed` refuses, an output redirect
    to a file, or a substitution whose own body may. Unparseable text acts."""
    try:
        tokens, bodies = _tokens(text)
    except ValueError:  # `_UnbalancedError`, or shlex's "No closing quotation"
        return True
    if any(_acts(body, _value_only) for body in bodies):
        return True
    expect_word, in_loop_head, i = True, False, 0
    while i < len(tokens):
        tok = tokens[i]
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if set(tok) <= _PUNCT:
            if ">" in tok:
                target_ok = nxt.isdigit() or nxt == "-" if tok.endswith("&") else nxt in _SAFE_FILES
                if not target_ok:
                    return True  # writes (or opens for writing) a file
                i += 1
            elif "<" in tok:
                i += 1  # the operand: a file read, or a here-string
            else:
                expect_word, in_loop_head = True, False
        elif in_loop_head or not expect_word:
            pass
        elif tok in _LOOP_HEAD:
            in_loop_head = True
        elif tok in _PREFIX or _ASSIGNMENT.match(tok):
            pass
        elif tok in _ALONE:
            expect_word = False
        elif allowed(_word(tok), nxt):
            expect_word = False
        else:
            return True
        i += 1
    return False


def _value_only(word: str, nxt: str | None) -> bool:
    return word in VALUE_ONLY or (word == "git" and nxt in GIT_READ)


def _printing(word: str, nxt: str | None) -> bool:
    return word in PRINT_ONLY


def print_only(command: str) -> bool:
    """Whether `command` (an op's `apply`) only prints, so running it changes nothing."""
    if not command.strip() or _acts(command, _printing):
        return False
    try:
        outer, _ = _scan(command)
    except ValueError:
        return False
    # Something must be there: a printing command, or at least an assignment.
    words = outer.replace(";", " ").split()
    return any(w in PRINT_ONLY or _ASSIGNMENT.match(w) for w in map(_word, words))


_CHAIN = frozenset({"&&", "||", ";", "|", "|&", "&", ";;", "(", ")"})
_REDIRECT = re.compile(r"^(?:&>>?|[<>]&|>>|>\||<<<?|<>|[<>])")
"""The redirect operator a joined punctuation token starts with (`2>&1`, `&>`, `>|`, ...)."""


def _split_joined(tok: str) -> list[str]:
    """A punctuation token the lexer joined from a redirect and a chain operator (`>;`, `>&&`,
    as `<id>;` spells it) as its two parts (p1-r17); any other token as it is."""
    if not (set(tok) <= _PUNCT) or not ("<" in tok or ">" in tok):
        return [tok]
    m = _REDIRECT.match(tok)
    rest = tok[m.end() :] if m else ""
    return [tok[: m.end()], rest] if m and rest and rest in _CHAIN else [tok]


def simple_commands(command: str) -> list[list[str]] | None:
    """Every simple command of *command* as its words: the parts of its chain (`&&`, `||`, `;`,
    `|`, a newline) and of every substitution's body. None when the scan cannot balance it."""
    try:
        tokens, bodies = _tokens(command)
    except ValueError:
        return None
    out: list[list[str]] = []
    argv: list[str] = []
    for tok in [part for t in [*tokens, ";"] for part in _split_joined(t)]:
        if tok.startswith(">") and len(argv) >= 2 and argv[-2] == "<" and tok[1:] in _CHAIN:
            # `<id>|`: the `>` closes a placeholder (`<id>`), the rest is the chain (p1-r17)
            argv[-2:] = [f"<{argv[-1]}>"]
            tok = tok[1:]
        if tok in _CHAIN or (set(tok) <= _PUNCT and not ("<" in tok or ">" in tok)):
            if argv:
                out.append(argv)
            argv = []
        else:
            argv.append(tok)
    for body in bodies:
        inner = simple_commands(body)
        if inner is None:
            return None
        out += inner
    return out


SCRIPT_QUIET = PRINT_ONLY | frozenset({"read", "local", "return", "shift"})
"""First words a whole script may use and still only print (spec
2026-12-batch-premerge-ops-coverage R25): the printing builtins, and the terminal questions
around them (`read -r -p …`), which change no state outside the script."""
_TESTS = frozenset({"test", "[", "[["})
"""A test checks something, unless it only asks whether a terminal is there (`[ -t 0 ]`)."""


def script_print_only(text: str) -> bool:
    """Whether a whole script (a scenario) only prints: shell options, `exit`, the terminal
    questions around them and functions that only print do not count as acting; running `fr`,
    `git`, any other program, a sourced file (`.`, `source`) or a function that acts does.
    Anything the scan cannot balance counts as acting, so the warning errs toward silence."""
    if not text.strip():
        return False
    try:
        tokens, _ = _tokens(text)
    except ValueError:
        return False
    functions = {
        name
        for i, name in enumerate(tokens[:-1])
        if tokens[i + 1] == "()" or (i > 0 and tokens[i - 1] == "function")
    }

    def quiet(word: str, nxt: str | None) -> bool:
        if word in _TESTS:
            return nxt == "-t"  # p1-r8: any other test checks something
        return word in SCRIPT_QUIET or word in functions or word == "function"

    if _acts(text, quiet):
        return False
    return any(_word(t) in PRINT_ONLY - {"exit", "set", ":", "true", "false"} for t in tokens)


_GREP_STOPS = frozenset("qml")  # `-q`, `-m N` and `-l` stop at a match
_GREP_TAKES = frozenset("efABCDd")  # the rest of the cluster is this option's value
_WRAPPER = frozenset({"env", "nice", "nohup", "stdbuf", "sudo", "timeout"})
_WRAPPER_ARG = re.compile(r"^(-.*|[0-9.]+[smhd]?)$")
_SED_QUITS = re.compile(r"(?:^|[0-9$/;{\s])q\s*(?:[;}0-9]|$)")


def _command(argv: list[str]) -> tuple[str, list[str]]:
    """The command's own name and arguments: redirects, assignments, shell keywords and
    wrappers (`env`, `timeout 5`) dropped, and any path."""
    words: list[str] = []
    skip = False
    for tok in argv:
        if set(tok) <= _PUNCT:  # a redirect: its operand follows, its descriptor came before
            if words and words[-1].isdigit():
                words.pop()
            skip = True
        elif skip:
            skip = False
        else:
            words.append(tok)
    wrapped = False
    while words:
        name = words[0].rsplit("/", 1)[-1]
        if name in _WRAPPER:
            wrapped = True
        elif not (
            name in _PREFIX
            or _ASSIGNMENT.match(words[0])
            or (wrapped and _WRAPPER_ARG.match(words[0]))
        ):
            return name, words[1:]
        words.pop(0)
    return "", []


def _grep_stops(args: list[str]) -> bool:
    for arg in args:
        if arg == "--":
            return False
        if arg.startswith("--"):
            if arg.split("=")[0] in ("--quiet", "--silent", "--max-count", "--files-with-matches"):
                return True
        elif arg.startswith("-"):
            for c in arg[1:]:
                if c in _GREP_STOPS:
                    return True
                if c in _GREP_TAKES:
                    break
    return False


def _stops_early(argv: list[str]) -> bool:
    """Whether the command may exit before it read all of its input."""
    name, args = _command(argv)
    if name in ("grep", "egrep", "fgrep", "rg"):
        return _grep_stops(args)
    if name == "head":  # `-n -1`, all but the last line, reads to the end
        return not re.search(r"(^|\s)(-[nc]\s?|--(lines|bytes)=)-[0-9]", " ".join(args))
    if name == "sed":
        return any(_SED_QUITS.search(a) for a in args)
    if name == "awk":  # an `exit` in END comes after the whole input
        return any("exit" in a and "END" not in a for a in args)
    return False


def early_reader(command: str) -> str | None:
    """The first command of `command` that reads a pipe and may stop before its end
    (`… | grep -q x`, `… | head -1`), or None. Every op string runs under `pipefail`
    (`fr.ops.probe`), so the writer it cuts off fails the whole pipe with SIGPIPE, whatever
    the reader found (gh#2002). A warning's heuristic, not a parser: text the scan cannot
    balance is not judged, nor is text that turns `pipefail` off."""
    if "set +o pipefail" in command:
        return None
    try:
        tokens, bodies = _tokens(command.replace("\\\n", " "))
    except ValueError:
        return None
    argv: list[str] = []
    piped, depth = False, 0
    for tok in [*tokens, ";"]:
        in_test = "[[" in argv and "]]" not in argv  # `|` there is a pattern's
        if not set(tok) <= _PUNCT or "<" in tok or ">" in tok or in_test:
            argv.append(tok)
            continue
        depth += tok.count("(") - tok.count(")")
        if depth < 0:  # it closes nothing: the end of a `case` pattern (`a|head)`)
            argv, piped, depth = [], False, 0
            continue
        if piped and _stops_early(argv):
            return " ".join(argv)
        if argv or tok not in (";", "("):  # `|` then a newline or `(`: the pipe goes on
            piped = tok.strip("()") in ("|", "|&")
        argv = []
    return next((found for body in bodies if (found := early_reader(body))), None)
