<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-custom-compute-budget--custom-compute-budget

<!-- fr:journal kind=discovery scope=plan id=p1-d1 created=2027-01-01T23:06:01+00:00 phase=1 -->
### p1-d1 · discovery · The grant line says "asked 1, least 1", not the spec example's "asked 1" (phase 1)

S4-G prints `asked 1, least 1: granted 1 of 9 CPUs` for a command that asks 1. The spec's
example of R1 leaves out `least 1`. The tests and docs/host-capacity.md use the real line.

<!-- fr:journal kind=discovery scope=plan id=p1-d2 created=2027-01-01T23:06:01+00:00 phase=1 -->
### p1-d2 · discovery · The new line says "count", which ended two pty tests too early (phase 1)

test_ctrl_c_reaches_a_container_command_once and its `fg` twin read the terminal until
`count`, the command's last line. The R1 line ends in "worker count", so they stopped before
the Ctrl-C and then waited forever in `waitpid` (macOS keeps the session leader until its
terminal's output is read). They now wait for `count N`.

<!-- fr:journal kind=decision scope=plan id=p1-c1 created=2027-01-01T23:06:01+00:00 phase=1 -->
### p1-c1 · decision · `undeclared` takes --cpus as (most, least), and `cpus_filled` judges fast_tier by shell words (phase 1)

`undeclared(argv, said, cpus, granted)` takes the parsed `--cpus` as `(most, least)`, least
None for `--cpus N`, so hosts_run_cmd parses the option once for the ask and the line. The
program is the command word's name, so the line never holds an argument or a directory.
`cpus_filled` (fr.capacity.parallel) splits a fast_tier with shlex and its shell operators,
and accepts `{cpus}` only behind the nearest `fr hosts run` of its simple command, after
its options, when that one has `--cpus`. It runs on the value with `{base}` filled in and
`{cpus}` kept, so an escaped `{{cpus}}`, which reaches the brief as `{cpus}`, is judged too.

<!-- fr:journal kind=discovery scope=plan id=p1-d3 created=2027-01-01T23:06:01+00:00 phase=1 -->
### p1-d3 · discovery · The captured member brief carries the new sentences of RESERVE (phase 1)

tests/fixtures/run_verdict/brief/build_member_brief-grouped.json holds the long-command
rule verbatim, so the R3 sentences were written into it by hand, as earlier contracts were
(test_run_verdict_brief.py's docstring names them).

<!-- fr:journal kind=finding scope=plan id=p1-f1 created=2027-01-01T23:06:01+00:00 phase=1 state=open review_scope=in -->
### p1-f1 · finding [open] (reviewer: in scope) · The acceptance rows could not be set from this session (phase 1)

`fr acceptance set-status` for custom-work-declared and custom-work-briefed refused: it
cannot tell whether the branch merged, as the forge is unreadable without GH_TOKEN here.
The rows should be `ci` with unit test_compute_parallel.py and test_hosts_run_cmd.py and
int test_scenarios.py#test_host_overuse (declared), and unit test_long_command_rule.py and
test_tests_mode.py (briefed).

<!-- fr:journal kind=finding scope=plan id=p1-f1-resolved created=2027-01-01T23:06:01+00:00 phase=1 state=fixed resolves=p1-f1 -->
### p1-f1-resolved · finding [fixed] · resolves p1-f1: The acceptance rows could not be set from this session (phase 1)

The forge was readable from the orchestrator session, which set both rows to ci with the named tests.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2027-01-01T23:06:01+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

undeclared is one small pure function beside asked, and hosts_run_cmd only moved the parse of --cpus up so both the ask and the line use it; nothing was left to clean
