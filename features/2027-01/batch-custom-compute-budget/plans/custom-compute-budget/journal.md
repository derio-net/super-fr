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
