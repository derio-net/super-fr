"""Did the test run a log records reach its end? (gh#1942)

A run that was killed, or cut off by a timeout, is no result at all, yet the command around
it can still report success (`timeout 3000 pytest > log; echo done`). So the log itself is
read for the marks of a run that did not finish.
"""

from __future__ import annotations

import re

KILLED_PREFIX = "fr-suite: killed by "
"""How the line begins that this repo's own test session prints when a signal ends it
(`tests/killed_session.py`)."""

_COLOUR = re.compile(rb"\x1b\[[0-9;]*m")
_EXIT = re.compile(rb"(?m)^exit=(-?\d+)[ \t\r]*$")
_ENDS_IN_EXIT_0 = re.compile(rb"(?m)^exit=0[ \t\r\n]*\Z")
_KILLED = re.compile(rb"(?m)^" + re.escape(KILLED_PREFIX.encode()) + rb".*$")
_LOST_WORKER = re.compile(
    rb"(?m)^(?:replacing crashed worker \w+|[.FEsxXpP]*\[gw\d+\] node down: .*)$"
)
_INTERRUPTED = re.compile(rb"(?m)^!{3,} .+ !{3,}[ \t\r]*$")
"""pytest's banner for a session it ended early: KeyboardInterrupt (a SIGINT), `Interrupted`,
`stopping after 1 failures`, an `Exit`. A normal summary follows it."""
_PYTEST = re.compile(
    rb"(?m)^(?:=+ test session starts =+|bringing up nodes\.\.\.|[.FEsxXpP]+ +\[ *\d+%\]"
    rb"|[.FEsxXpP]+[ \t\r\n]*\Z)"
)
"""pytest at work. A line of `-q` progress has no percentage until it is full, so a line of
dots alone counts only where the log stops at it."""
_PYTEST_SUMMARY = re.compile(
    rb"(?m)^(?:=+ )?(?:no tests ran|\d+ (?:passed|failed|errors?|skipped|deselected|xfailed|"
    rb"xpassed|warnings?)\b.*) in \d[\d.]*s\b"
)
_FAILURES = re.compile(rb"\b\d+ (?:failed|errors?)\b")


def ends_in_exit_0(data: bytes) -> bool:
    """Is `exit=0`, the suite's own recorded status, the log's last line?"""
    return _ENDS_IN_EXIT_0.search(data) is not None


def unfinished(data: bytes) -> str | None:
    """Why the log `data` is no finished, successful run, or `None`.

    Any runner: a recorded `exit=` other than 0. pytest only, by lines nothing else prints:
    the killed line, an xdist worker that died, the banner of an interrupted session, a last
    summary that counts failures, and progress after which neither a summary nor (`-qq`
    prints none) a closing `exit=0` comes."""
    data = _COLOUR.sub(b"", data)
    for match in _EXIT.finditer(data):
        if match[1] != b"0":
            return f"suite reported exit={match[1].decode()}"
    for mark, why in (
        (_KILLED, "the run was killed"),
        (_LOST_WORKER, "a test worker died"),
        (_INTERRUPTED, "the run was interrupted"),
    ):
        if found := mark.search(data):
            return f"{why}: `{found[0].decode(errors='replace').strip()}`"
    summary = None
    for summary in _PYTEST_SUMMARY.finditer(data):
        pass
    if summary and _FAILURES.search(summary[0]):
        return f"the suite failed: `{summary[0].decode(errors='replace').strip()}`"
    # Only the last run in the log can be cut off: one after its summary has none of its own.
    if _PYTEST.search(data, summary.end() if summary else 0) and not ends_in_exit_0(data):
        return (
            "the run was cut off: pytest's progress has no final summary after it (a finished "
            "`-qq` run prints none; run it with one `-q`, or end the log in the suite's own "
            "exit=0)"
        )
    return None
