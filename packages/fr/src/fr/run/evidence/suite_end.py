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

_EXIT = re.compile(rb"(?m)^exit=(-?\d+)[ \t\r]*$")
_ENDS_IN_EXIT_0 = re.compile(rb"(?m)^exit=0[ \t\r\n]*\Z")
_KILLED = re.compile(rb"(?m)^" + re.escape(KILLED_PREFIX.encode()) + rb".*$")
_LOST_WORKER = re.compile(
    rb"(?m)^(?:replacing crashed worker \w+|[.FEsxXpP]*\[gw\d+\] node down: .*)$"
)
_PYTEST = re.compile(
    rb"(?m)^(?:=+ test session starts =+|bringing up nodes\.\.\.|[.FEsxXpP]+ +\[ *\d+%\])"
)
_PYTEST_SUMMARY = re.compile(
    rb"(?m)^(?:=+ )?(?:no tests ran|\d+ (?:passed|failed|errors?|skipped|deselected|xfailed|"
    rb"xpassed|warnings?)\b.*) in \d[\d.]*s\b"
)


def ends_in_exit_0(data: bytes) -> bool:
    """Is `exit=0`, the suite's own recorded status, the log's last line?"""
    return _ENDS_IN_EXIT_0.search(data) is not None


def unfinished(data: bytes) -> str | None:
    """Why the log `data` is no finished, successful run, or `None`.

    Any runner: a recorded `exit=` other than 0. pytest only, by lines nothing else prints:
    the killed line, an xdist worker that died, and progress with neither a final summary
    nor (`-qq` prints none) a closing `exit=0`."""
    for match in _EXIT.finditer(data):
        if match[1] != b"0":
            return f"suite reported exit={match[1].decode()}"
    for mark, why in ((_KILLED, "the run was killed"), (_LOST_WORKER, "a test worker died")):
        if found := mark.search(data):
            return f"{why}: `{found[0].decode(errors='replace').strip()}`"
    if _PYTEST.search(data) and not _PYTEST_SUMMARY.search(data) and not ends_in_exit_0(data):
        return "the run was cut off: it has pytest's progress but no final summary"
    return None
