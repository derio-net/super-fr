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
_DOTS = rb"[.,FEsxXpPuyR-]"
"""A result character of pytest's quiet progress; `u`, `y`, `-` and `,` are subtests, `R` a rerun. A
killed run leaves its last line of them without a newline, so whatever is written next stands
on that same line."""
_EXIT = re.compile(rb"(?m)^" + _DOTS + rb"*exit=(-?\d+)[ \t\r]*$")
_ENDS_IN_EXIT_0 = re.compile(rb"(?m)^exit=0[ \t\r\n]*\Z")
_KILLED = re.compile(rb"(?m)^" + re.escape(KILLED_PREFIX.encode()) + rb".*$")
_LOST_WORKER = re.compile(
    rb"(?m)^(?:replacing crashed worker \w+|" + _DOTS + rb"*\[gw\d+\] node down: .*)$"
)
_INTERNAL_ERROR = re.compile(rb"(?m)^" + _DOTS + rb"*INTERNALERROR> .*$")
"""pytest itself broke. It still prints a summary, green for the tests that ran before."""
_INTERRUPTED = re.compile(
    rb"(?m)^(?:!{3,} .+ !{3,}[ \t\r]*$"
    rb"|!+ (?:KeyboardInterrupt\b|(?:[\w.]+\.)?(?:Interrupted|Exit):).*)"
)
"""pytest's banner for a session it ended early, before a normal summary: KeyboardInterrupt (a
SIGINT), `Interrupted`, `stopping after 1 failures`, an `Exit`. A long message leaves one `!`."""
_MARK = re.compile(
    rb"(?m)^(?:"
    rb"(?P<start>=+ test session starts =+)"
    rb"|(?P<report>=+ (?:PASSES|FAILURES|ERRORS) =+)"
    rb"|(?P<summary>(?:=+ )?(?:no tests ran|\d+ (?:passed|failed|errors?|skipped|deselected|"
    rb"xfailed|xpassed|warnings?)\b.*"
    rb"|(?:no tests|\d+(?:/\d+)? tests?) collected\b.*|Ran \d+ tests?) in \d[\d.]*s\b)"
    rb"|(?:" + _DOTS + rb"+ *|(?>\S+\.py)\S* .*?|\[gw\d+\] *)\[ *(?P<percent>\d+)%\]"
    rb"|(?P<progress>bringing up nodes\.\.\.|(?!-+\s*\Z)"
    + _DOTS
    + rb"+[ \t\r\n]*\Z|\.{5}\S+[ \t\r\n]*\Z"
    rb"|" + _DOTS + rb"*(?:Fatal Python error: |\++ Timeout \++)"
    rb"|" + _DOTS + rb"+Traceback \(most recent call last\):)"
    rb")"
)
"""What a pytest log shows of its runs, in order. A quiet line has no percentage until it is
full, so a line of dots alone counts only where the log stops at it, or where a crash or a
timeout writes on it. A summary may be a collection's, or unittest's."""
_FAILURES = re.compile(rb"\b\d+ (?:failed|errors?)\b")

_CUT_OFF = (
    "the run was cut off: pytest's progress has no final summary after it (a finished `-qq` "
    "run prints none; run it with one `-q`, or end the log in the suite's own exit=0)"
)


def ends_in_exit_0(data: bytes) -> bool:
    """Is `exit=0`, the suite's own recorded status, the log's last line?"""
    return _ENDS_IN_EXIT_0.search(data) is not None


def unfinished(data: bytes) -> str | None:
    """Why the log `data` is no finished, successful run, or `None`.

    Any runner: a recorded `exit=` other than 0. pytest only, by its own lines:
    the killed line, an xdist worker that died, an internal error, the banner of an interrupted
    session, a last summary that counts failures, and a run with no summary of its own.

    Not seen, because the log does not show it: a `-q` run killed before another `-q` run in
    the same log, and a few dots followed by other text than the marks above, or by an
    `exit=0` that is not the suite's own (a pipeline's). The documented command forms record
    the suite's own status for that reason."""
    data = _COLOUR.sub(b"", data)
    for match in _EXIT.finditer(data):
        if match[1] != b"0":
            return f"suite reported exit={match[1].decode()}"
    for mark, why in (
        (_KILLED, "the run was killed"),
        (_LOST_WORKER, "a test worker died"),
        (_INTERNAL_ERROR, "pytest itself failed"),
        (_INTERRUPTED, "the run was interrupted"),
    ):
        if found := mark.search(data):
            return f"{why}: `{found[0].decode(errors='replace').strip()}`"
    return _run_without_an_end(data)


def _run_without_an_end(data: bytes) -> str | None:
    """Walk the runs a pytest log shows: each needs its summary before the next one starts."""
    running = reporting = False
    percent = summary = b""
    for mark in _MARK.finditer(data):
        if mark["summary"]:
            running, reporting, percent, summary = False, False, b"", mark["summary"]
        elif mark["report"]:
            reporting = True  # captured output follows, which may quote a whole pytest log
        elif not reporting:
            if mark["start"] and running:
                return _CUT_OFF
            running, percent = True, mark["percent"] or b""
    if _FAILURES.search(summary):
        return f"the suite failed: `{summary.decode(errors='replace').strip()}`"
    if running and not (percent == b"100" and ends_in_exit_0(data)):
        return _CUT_OFF
    return None
