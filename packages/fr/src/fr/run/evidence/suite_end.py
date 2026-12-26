"""Did the test run a log records reach its end, and pass? (gh#1942, super-fr#1574)

A run that was killed, or cut off by a timeout, is no result at all, yet the command around
it can still report success (`timeout 3000 pytest > log; echo done`). So the log itself is
read for the marks of a run that did not finish. A run that finished counts only when it
shows a pass: a pytest or unittest summary with at least one passing test, or, for a log
with no such summary, the suite's own `exit=0` as its last line.
"""

from __future__ import annotations

import re

from fr.harness.long_commands import SUITE_FORM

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
    rb"|(?P<captured>(?>_+) .* _+[ \t\r]*$|-+ Captured .* -+[ \t\r]*$)"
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
_FAILURES = re.compile(rb"\b[1-9]\d* (?:failed|errors?)\b")
_PASSED = re.compile(rb"\b[1-9]\d* passed\b")
_RAN = re.compile(rb"(?:=+ )?Ran (\d+) tests?")
_VERDICT = re.compile(rb"[ \t\r\n]*([^\r\n]*)")
"""unittest's verdict: the first non-blank line after `Ran N tests in …` (Django prints more
after it)."""
_OK = re.compile(rb"OK(?: \((.*)\))?[ \t]*\Z")
_SKIPPED = re.compile(rb"\bskipped=(\d+)")
_UNITTEST_FAILED = re.compile(rb"FAILED(?: \(.*\))?[ \t]*\Z")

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
    session and a run with no summary of its own. pytest and unittest: a summary that counts a
    failure, or a `FAILURES` or `ERRORS` heading, anywhere before a `PASSES` heading (after
    one, a captured test may quote whole logs, so a failure counts again only from the next run's
    header, or in the last summary); and a last summary that shows no passing test (a collection,
    `no tests ran`, only skipped, deselected or xfailed tests, `Ran 0 tests`, or `OK` with every
    test skipped). A log with no such summary counts only when it ends in the
    suite's own `exit=0`, which is all fr can judge for another runner.

    Not seen, because the log does not show it: a `-q` run killed before another `-q` run in
    the same log, and a few dots followed by other text than the marks above, or by an
    `exit=0` that is not the suite's own (a pipeline's). Nor an empty run of another runner
    that ends in `exit=0` (`go test` with no test files, `jest --passWithNoTests`), or
    `pytest --co -qq`, which prints no summary. Nor, after a run with a `PASSES` section, a
    failed `-q` run (it prints no header that sets it apart from quoted text) when a passing run
    follows it. The documented command forms record the suite's own status for that reason.
    Refused though it passed, since the log cannot tell it from two runs: a unittest run that
    prints the output of a failing one it drives (run it with `--buffer`), and one captured test
    that prints a `-q` run and then a failing one with a header (run without `-rA`)."""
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
    """Walk the runs a pytest or unittest log shows: each needs its summary before the next
    one starts, none may fail, and the last must show a pass."""
    running = reporting = quoting = False
    """`reporting`: inside a report section, up to the next summary. `quoting`: a `PASSES`
    section has opened and its run may still be printing what its tests captured."""
    quoted = 0
    closed = False
    """While `quoting`: the quoted runs whose header was seen and whose summary was not, and
    whether a summary outside them came with no more of the section after it. The next header
    then starts a run of its own."""
    percent = b""
    last: tuple[bytes, int, bool] | None = None
    """The last summary, where it ends, and whether it shows a pass."""
    for mark in _MARK.finditer(data):
        if quoting and mark["start"]:
            if closed:
                quoting = reporting = closed = False
            else:
                quoted += 1
        elif quoting and mark["summary"]:
            closed = closed or not quoted
            quoted = max(0, quoted - 1)
        if mark["captured"]:
            closed = False  # the section goes on, so a summary before this line was quoted
        elif mark["summary"]:
            summary, end = mark["summary"], mark.end()
            if not quoting and _failed(summary, data, end):
                return f"the suite failed: `{_shown(summary, data, end)}`"
            running, reporting, percent = False, False, b""
            if (passed := _passes(summary, data, end)) is not None:
                last = (summary, end, passed)
        elif mark["report"]:
            if not quoting and mark["report"].strip(b"= ") != b"PASSES":
                return f"the suite failed: `{_counted(data, mark)}`"
            if not quoting:
                quoted, closed = 0, False
            reporting = quoting = True  # captured output follows
        elif not reporting:
            if mark["start"] and running:
                return _CUT_OFF
            running, percent = True, mark["percent"] or b""
    if running and not (percent == b"100" and ends_in_exit_0(data)):
        return _CUT_OFF
    if last is not None:
        summary, end, passed = last
        if _failed(summary, data, end):
            return f"the suite failed: `{_shown(summary, data, end)}`"
        return None if passed else f"no test passed: `{_shown(summary, data, end)}`"
    if ends_in_exit_0(data):
        return None
    return (
        "the log shows no pytest or unittest summary and does not end in the suite's own "
        f"exit=0; run the suite so that the log records its status: `{SUITE_FORM}`"
    )


def _passes(summary: bytes, data: bytes, end: int) -> bool | None:
    """Does a summary show at least one passing test? `None` where it is no summary after all:
    a `Ran N tests` line whose verdict is neither `OK` nor `FAILED` (Twisted's `PASSED`)."""
    ran = _RAN.match(summary)
    if ran is None:
        return _PASSED.search(summary) is not None
    if ran[1] == b"0":
        return False
    verdict = _verdict(data, end)
    if (ok := _OK.match(verdict)) is not None:
        skipped = _SKIPPED.search(ok[1] or b"")
        return int(ran[1]) > (int(skipped[1]) if skipped else 0)
    return False if _UNITTEST_FAILED.match(verdict) else None


def _failed(summary: bytes, data: bytes, end: int) -> bool:
    if _RAN.match(summary):
        return _UNITTEST_FAILED.match(_verdict(data, end)) is not None
    return _FAILURES.search(summary) is not None


def _counted(data: bytes, heading: re.Match[bytes]) -> str:
    """The last summary after a failed run's `heading` that counts a failure, else the
    heading: a summary says how many failed, and one quoted in the report comes before it."""
    shown = heading["report"].decode(errors="replace").strip()
    for mark in _MARK.finditer(data, heading.end()):
        if mark["summary"] and _failed(mark["summary"], data, mark.end()):
            shown = _shown(mark["summary"], data, mark.end())
    return shown


def _verdict(data: bytes, end: int) -> bytes:
    found = _VERDICT.match(data, end)
    return found[1].strip() if found else b""


def _shown(summary: bytes, data: bytes, end: int) -> str:
    text = summary.decode(errors="replace").strip()
    if _RAN.match(summary):
        text += f" … {_verdict(data, end).decode(errors='replace')}"
    return text
