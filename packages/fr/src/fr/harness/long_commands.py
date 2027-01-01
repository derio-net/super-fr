"""How to run a command that may outlast a harness's tool-call limit — gh#582.

The phase executor's agent file already says this (`**Harness — long
commands:**`, #564). On the #564 OpenCode smoke that was not enough: the
orchestrator's task prompt named the exact suite command, the executor ran it
with no `timeout`, and OpenCode killed it at 120 s — twice — before the kill
message itself taught it. The orchestrator, which reads the brief, got it
right. So `fr run advance` now puts the rule in every phase-member brief, for
the harness it detects, and fr-goal §5 relays it into the task prompt.

One line per harness, kept in step with the agent clause by
`tests/unit/test_long_command_rule.py` (each harness's load-bearing token must
appear in both). An unrecognised harness gets the neutral rule, never nothing:
not knowing the harness is when a reader most needs the warning.
"""

from __future__ import annotations

_RECORD = 'rc=$?; echo "exit=$rc" > log.exit; echo; echo "exit=$rc"; exit "$rc") > log 2>&1'

SUITE_FORM = f"rm -f log.exit; (cmd; {_RECORD}"
"""How to run a suite so that its end is known (gh#1942). `cmd` is the suite, `log` its log.
The call's status is the suite's own, and `log.exit` records it outside the log, which the
suite's leftover processes can still write to. The last run's record goes first, so no
`log.exit` once the run is gone means that it was killed. The empty `echo` ends the line of
dots a killed pytest leaves, so that `exit=` stands on a line of its own."""

DETACHED_FORM = f"rm -f log.exit; (cmd & echo $! > log.pid; wait $!; {_RECORD} &"
"""`SUITE_FORM` where the harness has no background argument. `log.pid` names the suite, not
the shell around it: killing that shell left the suite running with nobody to record its
end, and in omp's own shell it is no real process at all."""

STOP = 'kill "$(cat log.pid)"'
"""Ends a suite run in `DETACHED_FORM`; the shell around it then records the exit."""

_NO_RESULT = (
    "Never wrap it in `timeout`: bound your wait, not the run. Never pipe it: the status is "
    "then the last program's. An exit other than 0, a run "
    "that is gone without a log.exit, or a log with no final summary is a run that failed "
    "or was killed, never a pass."
)

RESERVE = (
    "Start a parallel suite or a build with `fr hosts run -- <command>`: it waits for free "
    "CPUs of this host, lowers the command's worker count to what it was granted, and then "
    "becomes the command. Add `--container` before the `--` when the command works in a "
    "container. Start a browser sweep, a script with its own worker pool or a custom build or "
    "test tool as `fr hosts run --cpus MIN-MAX -- <command with '{cpus}'>`: fr grants a number "
    "in that range and puts it where `{cpus}` stands. Start one with a fixed count as "
    "`--cpus N`, which waits for N CPUs or is refused when N is more than one command may get. "
    "A serial script needs neither. "
    "The wait counts toward the limit of the call, so use the background or "
    "detached form when your harness has such a limit. Exit 75 means that the wait ran out "
    "and nothing ran. Leave `fr verification walk` bare: it reserves its own CPUs. It waits "
    "too, and that counts toward the limit of its call, so give the call the longest limit "
    "your harness allows. When the call is cut off while the walk waits, run the same command "
    "again within 10 minutes: it keeps its place."
)
"""How a heavy command takes its share of the host's CPUs (spec
2026-12-batch-compute-admission R15), the same on every harness."""

_DETACHED = (
    f"detach it yourself: {DETACHED_FORM} (cmd is the suite, one plain command: `cd` before "
    "the form, not in it). Poll with a bounded loop "
    "until log.exit exists, then print the end of the log with its exit=N line (fr's deliver "
    f"tests= gate reads it as the suite's end). To stop it early, {STOP}, and leave nothing "
    f"running when you hand back. {_NO_RESULT}"
)

_HARNESS_RULES: dict[str, str] = {
    "claude-code": (
        "A command that may run past ~2 minutes (the full test suite, a build): "
        "a foreground Bash call over ~120 s is moved to the background anyway, so "
        "start it with run_in_background deliberately and wait on it with a "
        f"bounded loop. Run a suite as {SUITE_FORM} (cmd is the suite), so the call ends "
        f"with the suite's own status. {_NO_RESULT}"
    ),
    "opencode": (
        "A command that may run past ~2 minutes (the full test suite, a build): "
        "the bash tool KILLS a call at its timeout (default 2 minutes), so pass "
        "an explicit timeout of up to 600000 (10 minutes) on that call. For "
        f"anything longer, {_DETACHED}"
    ),
    "omp": (
        "A command that may run past ~2 minutes (the full test suite, a build): "
        "omp's bash tool takes a timeout in seconds (default 300) and kills the "
        "command when it expires, so pass an explicit timeout covering the run. "
        f"For anything longer, {_DETACHED}"
    ),
    "hermes": (
        "A command that may run past ~2 minutes (the full test suite, a build): "
        "start it with terminal(command, background=true, "
        'notify_on_complete=true), wait with process(action="wait"), and '
        'process(action="kill") anything of yours still running before you '
        f"hand back. Run a suite as {SUITE_FORM} (cmd is the suite), so the process ends "
        f"with the suite's own status. {_NO_RESULT}"
    ),
}

LONG_COMMAND_RULES = {name: f"{rule} {RESERVE}" for name, rule in _HARNESS_RULES.items()}

NEUTRAL_LONG_COMMAND_RULE = (
    "A command that may run past ~2 minutes (the full test suite, a build): "
    "find out how your harness bounds a single tool call, then either raise "
    "that bound explicitly on the call or run the command in the background "
    "and wait on it with a bounded loop. Never let a tool timeout kill a "
    "suite, and stop anything of yours still running before you hand back. "
    f"Run a suite as {SUITE_FORM} (cmd is the suite), so the call ends with the "
    f"suite's own status. {_NO_RESULT} {RESERVE}"
)


def long_command_rule(harness: str | None) -> str:
    """The rule for `harness` (as `fr.harness.detect.detect_harness` names
    it), or the neutral rule when the harness is unknown or has none."""
    if harness is None:
        return NEUTRAL_LONG_COMMAND_RULE
    return LONG_COMMAND_RULES.get(harness, NEUTRAL_LONG_COMMAND_RULE)
