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

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · The R1/R2 line can print a secret: an env assignment with a non-identifier name, or a uv run script URL with a token, is taken for the program (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · cpus_filled refuses a valid fast_tier with $(...) before {cpus} and accepts unfilled {cpus} after a mid-word # or a joined operator such as ); (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · An escaped {{cpus}} in fast_tier that was accepted and worked before, as in fr hosts run -- pytest -n '{{cpus}}', is now refused (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · AGENTS.md:985 still says {base} is the only placeholder of fast_tier (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · docs/host-capacity.md says the nested sweep gets 4, but the outer --cpus 4 is lowerable there and may be granted 2 or 3 (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · The fast_tier refusal tests assert fix text that is in the common prefix of every refusal, so a missing fix cannot fail them (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · The side-by-side unit test reads the host's real memory and can block in an unbounded readline for up to 30 minutes (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=out -->
### p1-r8 · finding [open] (reviewer: out of scope) · tests_brief collapses whitespace, so a fast_tier with backslash-newline continuations reaches the brief as a broken command (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · cpus_filled misjudges rarer shell shapes: it accepts an unfilled {cpus} after a quoted or $( ) fr hosts run, and refuses a valid line with a nested $( ) that holds an operator (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · cpus_filled ignores an operator before the first ` -- `, so fast_tier `fr hosts run --cpus 2 ./build.sh && npm run sweep -- --workers={cpus}` is now accepted though nothing fills in {cpus}; the code before the fix refused it (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · cpus_filled reads a parenthesis inside quotes as a shell group and refuses valid lines such as fr hosts run --cpus 2 -- sh -c '(cd web && ./sweep.sh {cpus})', which the code before the fix accepted (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · cpus_filled reads a backslash in single quotes as an escape, so fr hosts run --cpus 2 -- tr '\' / && ./sweep.sh {cpus} is accepted though nothing fills in {cpus}; the code before the fix refused it (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2027-01-01T23:38:58+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · cpus_filled turns a backslash-newline continuation into a word, so a multi-line fast_tier with a continuation between fr hosts run and --cpus is refused; the code before the fix accepted it (phase 1)

See the review of phase 1 (ReviewPhase1).

<!-- fr:journal kind=decision scope=plan id=p1-c2 created=2027-01-01T23:38:58+00:00 phase=1 -->
### p1-c2 · decision · {cpus} in fast_tier is judged by one small scan of the line (replaces that part of p1-c1) (phase 1)

The nearest `fr hosts run` in the same simple command must have `--cpus`. Quoted text is one argument or a command of its own. Compared with bash on 5348 random lines: no line was accepted that nothing fills in. Limit: a `$( )` in double quotes counts as part of the argument. An escaped `{{cpus}}` is not judged.

<!-- fr:journal kind=review scope=plan id=p1-review created=2027-01-01T23:38:58+00:00 phase=1 -->
### p1-review · review · independent review of phase 1: 13 findings, 12 in scope and fixed, 1 out of scope (phase 1)

Reviewer ReviewPhase1; fix checks by CheckPhase1, CheckPhase1Round2 and CheckPhase1Round3, the last one clean. Findings: p1-r1, p1-r2, p1-r3, p1-r4, p1-r5, p1-r6, p1-r7, p1-r8, p1-r9, p1-r10, p1-r11, p1-r12, p1-r13.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: The R1/R2 line can print a secret: an env assignment with a non-identifier name, or a uv run script URL with a token, is taken for the program (phase 1)

command_word skips every word with = after env, and a URL is named by the first word of the line.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: cpus_filled refuses a valid fast_tier with $(...) before {cpus} and accepts unfilled {cpus} after a mid-word # or a joined operator such as ); (phase 1)

A small text rule: behind the nearest fr hosts run with --cpus and no operator that starts another command.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: An escaped {{cpus}} in fast_tier that was accepted and worked before, as in fr hosts run -- pytest -n '{{cpus}}', is now refused (phase 1)

Only real placeholders are judged.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: AGENTS.md:985 still says {base} is the only placeholder of fast_tier (phase 1)

Corrected.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: docs/host-capacity.md says the nested sweep gets 4, but the outer --cpus 4 is lowerable there and may be granted 2 or 3 (phase 1)

The page says at most 4.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: The fast_tier refusal tests assert fix text that is in the common prefix of every refusal, so a missing fix cannot fail them (phase 1)

They assert the text of their own branch.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: The side-by-side unit test reads the host's real memory and can block in an unbounded readline for up to 30 minutes (phase 1)

Memory is stubbed, --wait is 20 s and every read is bounded.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=open resolves=p1-r8 out_of_scope=true -->
### p1-r8-resolved · finding [out-of-scope] · resolves p1-r8: tests_brief collapses whitespace, so a fast_tier with backslash-newline continuations reaches the brief as a broken command (phase 1)

tests_brief joined whitespace like this before this change.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: cpus_filled misjudges rarer shell shapes: it accepts an unfilled {cpus} after a quoted or $( ) fr hosts run, and refuses a valid line with a nested $( ) that holds an operator (phase 1)

The check was rewritten as one scan that reads quoted text as one argument.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: cpus_filled ignores an operator before the first ` -- `, so fast_tier `fr hosts run --cpus 2 ./build.sh && npm run sweep -- --workers={cpus}` is now accepted though nothing fills in {cpus}; the code before the fix refused it (phase 1)

Every operator outside quotes starts a new command.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: cpus_filled reads a parenthesis inside quotes as a shell group and refuses valid lines such as fr hosts run --cpus 2 -- sh -c '(cd web && ./sweep.sh {cpus})', which the code before the fix accepted (phase 1)

Quoted text is one argument or a command of its own.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: cpus_filled reads a backslash in single quotes as an escape, so fr hosts run --cpus 2 -- tr '\' / && ./sweep.sh {cpus} is accepted though nothing fills in {cpus}; the code before the fix refused it (phase 1)

A single quote ends at the next one.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2027-01-01T23:38:58+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: cpus_filled turns a backslash-newline continuation into a word, so a multi-line fast_tier with a continuation between fr hosts run and --cpus is refused; the code before the fix accepted it (phase 1)

Both characters are skipped.

<!-- fr:journal kind=decision scope=plan id=p2-c1 created=2027-01-02T01:03:09+00:00 phase=2 -->
### p2-c1 · decision · When the command's pid ends the helper reads at once, and while its tree looks empty the next reading comes at twenty times the cost of the last (phase 2)

R5 says every 10 seconds or less often. Taken literally, a helper lives up to 20 s after
its command (two empty readings 10 s apart), and every test that runs `fr hosts run` would
wait that long for it. So the end of the pid triggers one reading at once, and while a
reading finds nothing of the tree the next one comes at 20 times the cost of the last one
(about 4 s on macOS with 1000 processes, well under 1 s on Linux). The one-twentieth rule
holds for these readings too. While any process of the tree lives, readings stay 10 s apart.

<!-- fr:journal kind=decision scope=plan id=p2-c2 created=2027-01-02T01:03:09+00:00 phase=2 -->
### p2-c2 · decision · A holder measured in an outer one is `unknown` with `measured_in`, not a fifth state (phase 2)

The spec names four states. A nested holder has no measure of its own, so its state is
`unknown`, its reason "it is measured in <outer>", and `measured_in` names the outer hold in
`--json`; the text line is "use: measured in <outer>, the reservation around it". A holder
whose outer reservation is a program that reserved for itself gets its own helper.

<!-- fr:journal kind=decision scope=plan id=p2-c3 created=2027-01-02T01:03:09+00:00 phase=2 -->
### p2-c3 · decision · The warning names the program as phase 1 settled, now `fr.capacity.parallel.program` (phase 2)

The name `undeclared` used (the command word's name, the first word for a URL) is now the
function `program`, which both `undeclared` and the helper use, with the recognised tool
when that is another name (`gmake (make)`). `Hold.command` is never printed by the helper.
`fr hosts run` passes the name made safe (no control character, cut at 64, no `=`), so the
helper's arguments hold no `FR_COMPUTE_HOLD=`. On macOS the name of each process in a
reading is the base name of its first word: it is used only to find a container client.

<!-- fr:journal kind=decision scope=plan id=p2-c4 created=2027-01-02T01:03:09+00:00 phase=2 -->
### p2-c4 · decision · tests/conftest.py fails every test that leaves a helper behind (phase 2)

The autouse fixture that sandboxes the ledger now waits, after the test, until no
`*.use.lock` of that ledger is held (at most 30 s), and fails when one is. A test that ran
`fr hosts run` pays about 4-5 s of teardown on macOS for this.

<!-- fr:journal kind=discovery scope=plan id=p2-d1 created=2027-01-02T01:03:09+00:00 phase=2 -->
### p2-d1 · discovery · A helper starts in about 0.2 s and holds about 25 MB; the spec says 0.3 s and 40-50 MB (phase 2)

Measured on macOS 27.2 (arm64), this machine: `watch.start` took 0.18-0.26 s over 5 runs;
a helper's RSS was 25 MB (`ps -o rss`), and importing `fr.capacity.watch` alone peaks at
44 MB maximum RSS. One reading of 1061 processes took 0.29 s, 0.17 s of it `ps` (800 KB of
output). About 40 ms of the start is `fr.artifacts` (through `write_text_atomic` and
`Store`), kept: avoiding it means a second atomic writer and a second ledger reader. The
page says 0.2 s and 25 MB. The spec's Design figures were not changed, as this run's
orchestrator asked that the spec stay as it is.

<!-- fr:journal kind=discovery scope=plan id=p2-d2 created=2027-01-02T01:03:09+00:00 phase=2 -->
### p2-d2 · discovery · The Linux fixture is a capture from an Ubuntu 24.04 container, where root cannot read another user's environ (phase 2)

tests/fixtures/compute/proc-linux/ holds the stat and environ files captured in
ubuntu:24.04 (kernel 6.8, 100 ticks): a `sleep` copy named `a b) (c`, a shell that
collected a busy child (cutime 49), and a `sleep` run as nobody whose environ root could not
read (EACCES without CAP_SYS_PTRACE), so that file is absent from the capture.

<!-- fr:journal kind=finding scope=plan id=p2-f1 created=2027-01-02T01:03:09+00:00 phase=2 state=open review_scope=in -->
### p2-f1 · finding [open] (reviewer: in scope) · The acceptance rows could not be set from this session (phase 2)

`fr acceptance set-status` refused: it cannot tell whether the branch merged, as gh needs
GH_TOKEN here. Nothing was written. The four commands are in the phase result.

<!-- fr:journal kind=finding scope=plan id=p2-f2 created=2027-01-02T01:03:09+00:00 phase=2 state=open review_scope=out -->
### p2-f2 · finding [open] (reviewer: out of scope) · A helper killed in the middle of a write leaves its temporary file in compute/ (phase 2)

`write_text_atomic` writes `.<id>.use.json.<random>.fr-tmp` and renames it. A helper killed
between the two leaves that file, and the sweep does not remove it, as its name starts with
a dot. It is small and private; removing such files belongs to the sweep of the lock
directory as a whole.

<!-- fr:journal kind=discovery scope=plan id=p2-d3 created=2027-01-02T01:03:09+00:00 phase=2 -->
### p2-d3 · discovery · uv's own Python has no os.pidfd_open, and a reading in the one thread held a piped caller; a second thread now lets go of stderr (phase 2)

uv's standalone CPython 3.14.6 on Linux is built without `os.pidfd_open`, so no helper
started there. The helper now calls the system call itself through ctypes (434 on every
architecture), close-on-exec, and any failure to register is an OSError, which means no
helper. The helper's own stderr is /dev/null and the command's stderr reaches it as a
second descriptor that nothing it starts inherits, so no traceback can reach the command.
A reading takes 0.2-0.3 s on macOS and up to its 10 s timeout on a loaded host, and the one
thread did not see the end of the pid during it, so `fr hosts run -- true 2>&1 | cat`
waited for the base-line reading. A daemon thread now only waits for the end, points that
descriptor at /dev/null and sets an event; it blocks SIGALRM, so the write's timer
interrupts the main thread. The module docstring says so; the spec's "one thread" is
corrected by the orchestrator. Measured on macOS 27.2: `fr hosts run -- true 2>&1 | cat`
takes 1.06-1.12 s, against 0.88-0.94 s at a803ca15d1 (5 runs each, warm).

<!-- fr:journal kind=finding scope=plan id=p2-f1-resolved created=2027-01-02T01:03:09+00:00 phase=2 state=fixed resolves=p2-f1 -->
### p2-f1-resolved · finding [fixed] · resolves p2-f1: The acceptance rows could not be set from this session (phase 2)

The orchestrator session could read the forge and set the four rows to ci with the named tests.

<!-- fr:journal kind=finding scope=plan id=p2-f2-resolved created=2027-01-02T01:03:09+00:00 phase=2 state=open resolves=p2-f2 out_of_scope=true -->
### p2-f2-resolved · finding [out-of-scope] · resolves p2-f2: A helper killed in the middle of a write leaves its temporary file in compute/ (phase 2)

True of every atomic write of fr, also before this change.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2027-01-02T01:03:09+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

use.py was written pure and small; its one clean-up, the walk that decides who belongs, was done before its commit, and nothing of it was said twice

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2027-01-02T01:03:09+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the two things said twice there (the id parsing that alive.py has too, and the name of the lock directory) were removed in the P2.T3.S4 refactor commit; nothing else was left to clean

<!-- fr:journal kind=finding scope=plan id=p2-f2-reopen-1 created=2027-01-02T02:04:21+00:00 phase=2 state=open resolves=p2-f2 -->
### p2-f2-reopen-1 · finding [open] · reopen p2-f2: this change's to fix (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · On Linux the CPU time of a collected grandchild is counted twice when it and its parent end between two readings, so make -j4 within its grant is warned (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · "Started since the last reading" compares start times rounded down with a later wall clock, so new workers' CPU time is lost and a Linux clock step breaks the tree; absence from the last reading needs no clock (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · fr says within, and writes "back within its grant", about a window in which a container client ran, because only the last reading's blind reason counts (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · On Linux an uncollected zombie counts as a member, so the helper does not end when nothing of the command is left (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · A later overuse that begins within 10 minutes of the last warning is never told, even when it lasts for hours after that (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · A warning that was dropped counts as told, so "back within its grant" can appear without any warning before it (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · A nested holder is shown as measured in an outer one whose helper is dead, although nothing measures it (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · Three tests can fail on a slow or unlucky host: the pre-fork helper's environ, the fixed 30 s wait for helpers to end, and the 5 s limit of the slow-reading test (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · No test reaches the write timer, and the "one when back" loop test never lets use come back, so neither can fail for the reason it names (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r10 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r10 · finding [open] (reviewer: in scope) · A container client that ends between two readings leaves the time after its last sighting unmarked, so fr can still say within about a window in which it ran (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r11 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r11 · finding [open] (reviewer: in scope) · A delayed or repeated warning is written without checking the current window, so it can say "over its grant" with a use below the grant (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r12 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r12 · finding [open] (reviewer: in scope) · On Linux the tests' ps obeys COLUMNS=200 and cuts the helper's arguments, so _helpers finds none and end_helpers can silently kill nothing (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r13 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r13 · finding [open] (reviewer: in scope) · The new real-tree test needs three Python starts within a fixed 0.8 s, so it can fail on a loaded runner (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r14 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r14 · finding [open] (reviewer: in scope) · The real-tree test reads at the grandchild's first CPU tick and allows 3 ticks, so the double count of p2-r1 can pass it; wait for about 0.5 s of CPU time (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=finding scope=plan id=p2-r15 created=2027-01-02T02:04:21+00:00 phase=2 state=open review_scope=in -->
### p2-r15 · finding [open] (reviewer: in scope) · On Linux a process whose main thread exited while other threads run also shows state Z, so the helper can end while the command still runs; check the thread count too (phase 2)

See the review of phase 2 and its checks (ReviewPhase2, CheckPhase2).

<!-- fr:journal kind=review scope=plan id=p2-review created=2027-01-02T02:04:21+00:00 phase=2 -->
### p2-review · review · independent review of phase 2: 15 findings, all in scope and fixed (phase 2)

Reviewer ReviewPhase2; fixes checked by ReviewPhase2 and by CheckPhase2, the last round clean. Findings: p2-r1, p2-r2, p2-r3, p2-r4, p2-r5, p2-r6, p2-r7, p2-r8, p2-r9, p2-r10, p2-r11, p2-r12, p2-r13, p2-r14, p2-r15.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: On Linux the CPU time of a collected grandchild is counted twice when it and its parent end between two readings, so make -j4 within its grant is warned (phase 2)

The walk goes down through every gone process; make -j4 on 4 CPUs counts exactly 40 CPU seconds in 10 s.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: "Started since the last reading" compares start times rounded down with a later wall clock, so new workers' CPU time is lost and a Linux clock step breaks the tree; absence from the last reading needs no clock (phase 2)

Absence from the last reading decides; no clock is left.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: fr says within, and writes "back within its grant", about a window in which a container client ran, because only the last reading's blind reason counts (phase 2)

Each sample keeps its own reason.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: On Linux an uncollected zombie counts as a member, so the helper does not end when nothing of the command is left (phase 2)

A zombie keeps its CPU time and is no process left.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: A later overuse that begins within 10 minutes of the last warning is never told, even when it lasts for hours after that (phase 2)

Checked at every reading.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: A warning that was dropped counts as told, so "back within its grant" can appear without any warning before it (phase 2)

A warning counts as told only when written.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: A nested holder is shown as measured in an outer one whose helper is dead, although nothing measures it (phase 2)

Named only while the outer helper holds its lock.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: Three tests can fail on a slow or unlucky host: the pre-fork helper's environ, the fixed 30 s wait for helpers to end, and the 5 s limit of the slow-reading test (phase 2)

Waits follow the recorded intervals; teardown ends what a test left.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: No test reaches the write timer, and the "one when back" loop test never lets use come back, so neither can fail for the reason it names (phase 2)

Both are tested for the reason they name.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r10 -->
### p2-r10-resolved · finding [fixed] · resolves p2-r10: A container client that ends between two readings leaves the time after its last sighting unmarked, so fr can still say within about a window in which it ran (phase 2)

A sample takes the reason of either end.

<!-- fr:journal kind=finding scope=plan id=p2-r11-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r11 -->
### p2-r11-resolved · finding [fixed] · resolves p2-r11: A delayed or repeated warning is written without checking the current window, so it can say "over its grant" with a use below the grant (phase 2)

Written only while the window still shows it; use that is ending has its own text.

<!-- fr:journal kind=finding scope=plan id=p2-r12-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r12 -->
### p2-r12-resolved · finding [fixed] · resolves p2-r12: On Linux the tests' ps obeys COLUMNS=200 and cuts the helper's arguments, so _helpers finds none and end_helpers can silently kill nothing (phase 2)

ps -axww, and a helper that stays fails the teardown.

<!-- fr:journal kind=finding scope=plan id=p2-r13-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r13 -->
### p2-r13-resolved · finding [fixed] · resolves p2-r13: The new real-tree test needs three Python starts within a fixed 0.8 s, so it can fail on a loaded runner (phase 2)

Reads until the grandchild works, with a bound.

<!-- fr:journal kind=finding scope=plan id=p2-r14-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r14 -->
### p2-r14-resolved · finding [fixed] · resolves p2-r14: The real-tree test reads at the grandchild's first CPU tick and allows 3 ticks, so the double count of p2-r1 can pass it; wait for about 0.5 s of CPU time (phase 2)

Waits for half a second of CPU time.

<!-- fr:journal kind=finding scope=plan id=p2-r15-resolved created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-r15 -->
### p2-r15-resolved · finding [fixed] · resolves p2-r15: On Linux a process whose main thread exited while other threads run also shows state Z, so the helper can end while the command still runs; check the thread count too (phase 2)

The thread count is checked too.

<!-- fr:journal kind=finding scope=plan id=p2-f2-resolved-2 created=2027-01-02T02:04:21+00:00 phase=2 state=fixed resolves=p2-f2 -->
### p2-f2-resolved-2 · finding [fixed] · resolves p2-f2: A helper killed in the middle of a write leaves its temporary file in compute/ (phase 2)

Caused by this change after all: the sweep removes the temporary file of a hold that is gone (host_compute._sweep, pinned by tests/unit/test_use_file.py).
