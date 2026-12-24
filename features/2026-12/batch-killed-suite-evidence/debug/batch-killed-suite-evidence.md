<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-killed-suite-evidence--batch-killed-suite-evidence

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-22T22:30:08+00:00 -->
### repro-1 · repro · A killed suite reads as exit 0 on v11.1.0

Synthetic pytest project (40 half-second tests), agent text identical to v11.1.0. (A) `timeout 4 pytest -n 2 > L 2>&1; echo exit=$? >> L`: status 0. (B) the documented `(cmd; echo exit=$?) > log 2>&1 &` with a killed cmd: status 0. (C) the documented `kill $(cat log.pid)`: the wrapper dies, no exit= line is ever written, and pytest keeps running and writing. In all three pytest prints nothing about being killed. Not reproduced: the loss of the exit= line by xdist workers overwriting it, which the issue marks as inferred.

<!-- fr:journal kind=root-cause scope=debug id=cause-1 created=2026-12-22T22:30:21+00:00 -->
### cause-1 · root-cause · Nothing that outlives the suite records how it ended

The documented long-command form ends in echo, so the wrapper's own status is echo's, and its only record is a line in the log the suite's processes share. log.pid names the wrapper, not the suite, so the documented kill removes the one process that would record the end and leaves the suite running. The pytest session has no SIGTERM handler, so it is silent as well.

<!-- fr:journal kind=discovery scope=debug id=gate-1 created=2026-12-22T22:45:52+00:00 -->
### gate-1 · discovery · The evidence gate read the log of a cut-off run

read_suite_log refused exit=N only for schema 2 runs and never noticed a run that was killed, cut off or had lost a worker, so a log whose command ended 0 passed. t150 confirmed this belongs to the fix and that agents version 13 is free.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-1 created=2026-12-22T22:45:52+00:00 -->
### ruled-1 · ruled-out · Stopping the suite with pkill -P on the wrapper's pid

Works in bash, zsh and sh, but in omp's own shell a backgrounded subshell is no real process (its pid was 1073742012): pkill found nothing, and kill on it reported success while the suite ran on. The detached form now writes the suite's own pid. Checked with real pytest under uv in omp's shell, and with a plain command in bash, zsh and sh.

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-22T22:45:52+00:00 state=fixed review_scope=in -->
### fix-1 · finding [fixed] (reviewer: in scope) · A killed suite keeps its status, records its end and is refused as evidence

long_commands.py and fr-phase-executor.md (agents 12 -> 13, all mirrors) document a form that ends with the suite's status and records it in log.exit; tests/killed_session.py prints a last line when a signal ends the session; fr/run/evidence/suite_end.py refuses a log with a non-zero exit, a killed line, a dead xdist worker, or pytest progress without a summary. Pinned by tests/unit/test_killed_suite.py, written first and red.

<!-- fr:journal kind=discovery scope=debug id=review-1 created=2026-12-22T22:55:41+00:00 -->
### review-1 · discovery · First independent review of the #1942 fix: seven findings, kept as rev1-1 to rev1-7

The command forms, the killed line and the mirrors held up under bash, zsh, sh, dash and omp's shell. The evidence gate did not yet: rev1-1 to rev1-6 in scope, rev1-7 older than this change (the reviewer agent KilledSuiteReview returned them as d-r1 to d-r7; its dispatch was closed because the fixes changed the reviewed code).

<!-- fr:journal kind=finding scope=debug id=rev1-1 created=2026-12-22T22:55:41+00:00 state=open review_scope=in -->
### rev1-1 · finding [open] (reviewer: in scope) · A killed pytest -q log holding only dots is accepted

suite_end.py recognised quiet progress only by its percentage, which is printed when a line is full.

<!-- fr:journal kind=finding scope=debug id=rev1-2 created=2026-12-22T22:55:41+00:00 state=open review_scope=in -->
### rev1-2 · finding [open] (reviewer: in scope) · A run ended by SIGINT is accepted

pytest prints a KeyboardInterrupt banner and then a normal summary.

<!-- fr:journal kind=finding scope=debug id=rev1-3 created=2026-12-22T22:55:41+00:00 state=open review_scope=in -->
### rev1-3 · finding [open] (reviewer: in scope) · An earlier summary hides a later run that was cut off

The summary was accepted anywhere in the log.

<!-- fr:journal kind=finding scope=debug id=rev1-4 created=2026-12-22T22:55:41+00:00 state=open review_scope=in -->
### rev1-4 · finding [open] (reviewer: in scope) · Colour codes break the log marks in both directions

A finished coloured xdist log was refused and a killed coloured one accepted.

<!-- fr:journal kind=finding scope=debug id=rev1-5 created=2026-12-22T22:55:41+00:00 state=open review_scope=in -->
### rev1-5 · finding [open] (reviewer: in scope) · A failed return cannot name the log of a failed suite

The new form ends with the suite's status, and the writer check counts only commands that exited 0.

<!-- fr:journal kind=finding scope=debug id=rev1-6 created=2026-12-22T22:55:41+00:00 state=open review_scope=in -->
### rev1-6 · finding [open] (reviewer: in scope) · A finished -qq log is refused with advice that cannot work

Running the suite again gives the same log.

<!-- fr:journal kind=finding scope=debug id=rev1-7 created=2026-12-22T22:55:41+00:00 state=open review_scope=out -->
### rev1-7 · finding [open] (reviewer: out of scope) · A final summary that reports failures is accepted

Older than this change; same function.

<!-- fr:journal kind=finding scope=debug id=exec-leak created=2026-12-22T22:55:41+00:00 state=open review_scope=out -->
### exec-leak · finding [open] (reviewer: out of scope) · Ending `fr isolation exec` leaves its command running in the container

In devcontainer mode, a SIGTERM to `fr isolation exec -- sleep 25` ended the host side with 143, and `pgrep` inside the container still showed the sleep. So stopping a suite started through the exec bridge records the right status but leaves the suite running and using the container's memory. Seen on v11.1.1 source while checking super-fr#1942; not caused by that fix.

<!-- fr:journal kind=finding scope=debug id=rev1-1-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-1 -->
### rev1-1-resolved · finding [fixed] · resolves rev1-1: A killed pytest -q log holding only dots is accepted

A log that stops at a line of dots counts as progress. Pinned by the dots-only case of tests/unit/test_killed_suite.py.

<!-- fr:journal kind=finding scope=debug id=rev1-2-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-2 -->
### rev1-2-resolved · finding [fixed] · resolves rev1-2: A run ended by SIGINT is accepted

pytest's interruption banner is refused. Pinned by the interrupted case.

<!-- fr:journal kind=finding scope=debug id=rev1-3-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-3 -->
### rev1-3-resolved · finding [fixed] · resolves rev1-3: An earlier summary hides a later run that was cut off

Progress after the last summary needs a summary of its own. Pinned by cut-off-after-a-finished-run and, for two finished runs, two-runs.

<!-- fr:journal kind=finding scope=debug id=rev1-4-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-4 -->
### rev1-4-resolved · finding [fixed] · resolves rev1-4: Colour codes break the log marks in both directions

Colour codes are stripped before the log is read. Pinned by the coloured case in both tests.

<!-- fr:journal kind=finding scope=debug id=rev1-5-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-5 -->
### rev1-5-resolved · finding [fixed] · resolves rev1-5: A failed return cannot name the log of a failed suite

For a return that is not done a missing writer is a warning, since such a return vouches for no code; the session readers stay strict and an unknown holder is still refused. Pinned by test_a_failed_return_may_name_the_log_of_a_failed_suite.

<!-- fr:journal kind=finding scope=debug id=rev1-6-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-6 -->
### rev1-6-resolved · finding [fixed] · resolves rev1-6: A finished -qq log is refused with advice that cannot work

The refusal says that a finished -qq run prints no summary and names both remedies.

<!-- fr:journal kind=finding scope=debug id=rev1-7-resolved created=2026-12-22T22:55:41+00:00 state=fixed resolves=rev1-7 -->
### rev1-7-resolved · finding [fixed] · resolves rev1-7: A final summary that reports failures is accepted

Fixed here, being the same function: a last summary that counts failed or error is refused. Pinned by failed-summary; xfailed still passes (two-runs).

<!-- fr:journal kind=discovery scope=debug id=review-2 created=2026-12-22T23:27:05+00:00 -->
### review-2 · discovery · Second independent review: five findings, kept as rev2-1 to rev2-5

The reviewer agent KilledSuiteReviewTwo returned them as d-r8 to d-r12; its dispatch was closed because the fixes changed the reviewed code. rev2-2 to rev2-5 had one cause: the gate matched single patterns, so it is now a walk over the runs that a log shows. After the fixes, main was merged in.

<!-- fr:journal kind=finding scope=debug id=rev2-1 created=2026-12-22T23:27:05+00:00 state=open review_scope=in -->
### rev2-1 · finding [open] (reviewer: in scope) · The new detached form broke a test file at collection

test_run_tests_log_opencode.py reads the form out of the OpenCode rule with a pattern of the old one.

<!-- fr:journal kind=finding scope=debug id=rev2-2 created=2026-12-22T23:27:05+00:00 state=open review_scope=in -->
### rev2-2 · finding [open] (reviewer: in scope) · The exit status is missed when a run dies in the middle of a line

A killed pytest leaves its dots without a newline, so exit=137 stood on the dots' line.

<!-- fr:journal kind=finding scope=debug id=rev2-3 created=2026-12-22T23:27:05+00:00 state=open review_scope=in -->
### rev2-3 · finding [open] (reviewer: in scope) · A closing exit=0 excuses progress that stopped early

A suite piped through tail or tee ends with the pipe's status.

<!-- fr:journal kind=finding scope=debug id=rev2-4 created=2026-12-22T23:27:05+00:00 state=open review_scope=in -->
### rev2-4 · finding [open] (reviewer: in scope) · A killed run before a finished one in the same log is accepted

Only the text after the last summary was checked.

<!-- fr:journal kind=finding scope=debug id=rev2-5 created=2026-12-22T23:27:05+00:00 state=open review_scope=in -->
### rev2-5 · finding [open] (reviewer: in scope) · pytest's interruption banner is missed when its message is long

The padding shrinks to one exclamation mark.

<!-- fr:journal kind=finding scope=debug id=rev2-1-resolved created=2026-12-22T23:27:05+00:00 state=fixed resolves=rev2-1 -->
### rev2-1-resolved · finding [fixed] · resolves rev2-1: The new detached form broke a test file at collection

The test reads the new form; its 37 tests pass, so the session reader sees the new form's window.

<!-- fr:journal kind=finding scope=debug id=rev2-2-resolved created=2026-12-22T23:27:05+00:00 state=fixed resolves=rev2-2 -->
### rev2-2-resolved · finding [fixed] · resolves rev2-2: The exit status is missed when a run dies in the middle of a line

The form writes an empty line first, and the gate reads exit=N behind dots too. Pinned by the three dots-line cases; seen with a SIGKILLed pytest in omp's shell.

<!-- fr:journal kind=finding scope=debug id=rev2-3-resolved created=2026-12-22T23:27:05+00:00 state=fixed resolves=rev2-3 -->
### rev2-3-resolved · finding [fixed] · resolves rev2-3: A closing exit=0 excuses progress that stopped early

exit=0 replaces a missing summary only after 100 %, and the rule says never to pipe the suite. Pinned by piped-and-cut-off.

<!-- fr:journal kind=finding scope=debug id=rev2-4-resolved created=2026-12-22T23:27:05+00:00 state=fixed resolves=rev2-4 -->
### rev2-4-resolved · finding [fixed] · resolves rev2-4: A killed run before a finished one in the same log is accepted

A new session header before the last run's summary is refused. Two -q runs show no header; the docstring says so. Pinned by cut-off-before-a-finished-run and quoted-sessions.

<!-- fr:journal kind=finding scope=debug id=rev2-5-resolved created=2026-12-22T23:27:05+00:00 state=fixed resolves=rev2-5 -->
### rev2-5-resolved · finding [fixed] · resolves rev2-5: pytest's interruption banner is missed when its message is long

pytest's own names after one exclamation mark count as the banner. Pinned by long-banner.

<!-- fr:journal kind=discovery scope=debug id=review-3 created=2026-12-24T10:13:36+00:00 -->
### review-3 · discovery · Third independent review: four findings, kept as rev3-1 to rev3-4

The reviewer agent KilledSuiteReviewThree returned them as d-r13 to d-r16; its dispatch was closed because the fixes changed the reviewed code. All four are in the log gate, for logs that record no exit status. Afterwards main was merged in (v11.2.0, no file changed on both sides).

<!-- fr:journal kind=decision scope=debug id=gate-heuristics created=2026-12-24T10:13:36+00:00 -->
### gate-heuristics · decision · Keep reading pytest's output, and propose a required exit=0 separately

The dots-line shape had slipped past three versions of the gate, so the operator was asked before a fourth. Answer: fix the four now, and file an issue for the stricter rule in a later release.

<!-- fr:journal kind=finding scope=debug id=rev3-1 created=2026-12-24T10:13:36+00:00 state=open review_scope=in -->
### rev3-1 · finding [open] (reviewer: in scope) · A session that died of an INTERNALERROR prints a green summary and is accepted

pytest exits 3 and summarises the tests that ran before.

<!-- fr:journal kind=finding scope=debug id=rev3-2 created=2026-12-24T10:13:36+00:00 state=open review_scope=in -->
### rev3-2 · finding [open] (reviewer: in scope) · A short -q run ended by a crash, pytest-timeout or a timeout wrapper's traceback is accepted

Text of several words after the dots did not count as progress.

<!-- fr:journal kind=finding scope=debug id=rev3-3 created=2026-12-24T10:13:36+00:00 state=open review_scope=in -->
### rev3-3 · finding [open] (reviewer: in scope) · The gate's patterns are quadratic on long lines

A line of dots, a long token with many .py names, and (found while fixing) a long run of spaces.

<!-- fr:journal kind=finding scope=debug id=rev3-4 created=2026-12-24T10:13:36+00:00 state=open review_scope=in -->
### rev3-4 · finding [open] (reviewer: in scope) · A finished --collect-only before a green run is refused as cut off

Its summary was not known as one.

<!-- fr:journal kind=finding scope=debug id=require-exit created=2026-12-24T10:13:36+00:00 state=open review_scope=out -->
### require-exit · finding [open] (reviewer: out of scope) · fr should require a local suite log to end in the suite's own exit=0

A tests log that records no exit status is judged from pytest's output, and three reviews of super-fr#1942 each found output shapes of a killed run that the gate did not know. A runner other than pytest is not judged at all without an exit= line. Proposal: for a done return, refuse a local suite log that does not end in exit=0 and name the documented command form (fr.harness.long_commands). This changes the contract for every repo that names a plain 'pytest > log', so it needs its own release note and probably a warning first.

<!-- fr:journal kind=finding scope=debug id=rev3-1-resolved created=2026-12-24T10:13:36+00:00 state=fixed resolves=rev3-1 -->
### rev3-1-resolved · finding [fixed] · resolves rev3-1: A session that died of an INTERNALERROR prints a green summary and is accepted

pytest's INTERNALERROR line is refused. Pinned by the internal-error case.

<!-- fr:journal kind=finding scope=debug id=rev3-2-resolved created=2026-12-24T10:13:36+00:00 state=fixed resolves=rev3-2 -->
### rev3-2-resolved · finding [fixed] · resolves rev3-2: A short -q run ended by a crash, pytest-timeout or a timeout wrapper's traceback is accepted

Crash, timeout and traceback text counts as progress on the dots line. Pinned by segfault-on-the-dots-line, abort-before-any-test, pytest-timeout and timeout-wrapper-traceback; unittest's own summary is known, pinned by unittest-with-a-traceback.

<!-- fr:journal kind=finding scope=debug id=rev3-3-resolved created=2026-12-24T10:13:36+00:00 state=fixed resolves=rev3-3 -->
### rev3-3-resolved · finding [fixed] · resolves rev3-3: The gate's patterns are quadratic on long lines

The patterns are linear: 20 MB of dots takes 2.1 s, 20 MB of .py names 0.6 s, 2 MB of spaces 0.06 s. Pinned by one-long-line.

<!-- fr:journal kind=finding scope=debug id=rev3-4-resolved created=2026-12-24T10:13:36+00:00 state=fixed resolves=rev3-4 -->
### rev3-4-resolved · finding [fixed] · resolves rev3-4: A finished --collect-only before a green run is refused as cut off

A collection's summary ends its run. Pinned by collected-first.

<!-- fr:journal kind=finding scope=debug id=exec-leak-resolved created=2026-12-24T10:13:36+00:00 state=open resolves=exec-leak out_of_scope=true -->
### exec-leak-resolved · finding [out-of-scope] · resolves exec-leak: Ending `fr isolation exec` leaves its command running in the container

The exec bridge behaved so before this change and no fr surface touched here causes it.

<!-- fr:journal kind=finding scope=debug id=require-exit-resolved created=2026-12-24T10:13:36+00:00 state=open resolves=require-exit out_of_scope=true -->
### require-exit-resolved · finding [out-of-scope] · resolves require-exit: fr should require a local suite log to end in the suite's own exit=0

A contract change for consumer repos; the operator chose a separate issue.

<!-- fr:journal kind=discovery scope=debug id=review-4 created=2026-12-24T10:30:31+00:00 -->
### review-4 · discovery · Fourth independent review: one finding, kept as rev4-1

The reviewer agent KilledSuiteReviewFour returned it as d-r17; its dispatch was closed because the operator then asked for exec-leak to be fixed in this change.

<!-- fr:journal kind=discovery scope=debug id=exec-leak-cause created=2026-12-24T10:30:31+00:00 -->
### exec-leak-cause · discovery · Why ending fr isolation exec left its command running

docker exec starts the command under the docker daemon, so no signal to the host side reaches it. In the container it has parent 0 and leads its own process group. Root there may not read the environment of another user's process, so a signal has to be sent as the command's own user.

<!-- fr:journal kind=finding scope=debug id=rev4-1 created=2026-12-24T10:30:31+00:00 state=open review_scope=in -->
### rev4-1 · finding [open] (reviewer: in scope) · pytest 9's subtest character is unknown to the gate

uuu.exit=137 was accepted, and a finished green -qq run with subtests was refused.

<!-- fr:journal kind=finding scope=debug id=exec-leak-here created=2026-12-24T10:30:31+00:00 state=open review_scope=in -->
### exec-leak-here · finding [open] (reviewer: in scope) · The operator wants exec-leak fixed in this change

Asked whether to file it separately, the operator answered: fix it in this PR.

<!-- fr:journal kind=finding scope=debug id=rev4-1-resolved created=2026-12-24T10:30:31+00:00 state=fixed resolves=rev4-1 -->
### rev4-1-resolved · finding [fixed] · resolves rev4-1: pytest 9's subtest character is unknown to the gate

The result characters now include u, the comma and R. Pinned by the two subtests cases.

<!-- fr:journal kind=finding scope=debug id=exec-leak-here-resolved created=2026-12-24T10:30:31+00:00 state=fixed resolves=exec-leak-here -->
### exec-leak-here-resolved · finding [fixed] · resolves exec-leak-here: The operator wants exec-leak fixed in this change

fr.isolation.exec_signals marks each exec's command and passes SIGHUP, SIGINT and SIGTERM on to its process group. Seen live: each signal, a signal 0.6 to 1.8 s after the start, a kill of the whole host group, and a two-worker pytest stopped through log.pid: status 128+N, last output kept, nothing left in the container. A SIGKILL cannot be passed on, which the docs say.

<!-- fr:journal kind=finding scope=debug id=exec-leak-resolved-2 created=2026-12-24T10:30:31+00:00 state=fixed resolves=exec-leak -->
### exec-leak-resolved-2 · finding [fixed] · resolves exec-leak: Ending `fr isolation exec` leaves its command running in the container

Fixed here as exec-leak-here, by the operator's answer.

<!-- fr:journal kind=discovery scope=debug id=review-5 created=2026-12-24T10:40:42+00:00 -->
### review-5 · discovery · Fifth independent review: three findings, kept as rev5-1 to rev5-3

The reviewer agent KilledSuiteReviewFive returned them as d-r18 to d-r20; its dispatch was closed because the fixes changed the reviewed code. Afterwards main was merged in (v11.2.1).

<!-- fr:journal kind=finding scope=debug id=rev5-1 created=2026-12-24T10:40:42+00:00 state=open review_scope=in -->
### rev5-1 · finding [open] (reviewer: in scope) · The exec signal never reaches the command on a BusyBox image

BusyBox grep has no -z, and its kill reports -- as an error.

<!-- fr:journal kind=finding scope=debug id=rev5-2 created=2026-12-24T10:40:42+00:00 state=open review_scope=in -->
### rev5-2 · finding [open] (reviewer: in scope) · Two of pytest 9's subtest characters are unknown to the gate

- for a skipped and y for an xfailed subtest.

<!-- fr:journal kind=finding scope=debug id=rev5-3 created=2026-12-24T10:40:42+00:00 state=open review_scope=in -->
### rev5-3 · finding [open] (reviewer: in scope) · fr says nothing when it could not end the command in the container

Seen with a sudo command, which the exec user may not signal.

<!-- fr:journal kind=finding scope=debug id=rev5-1-resolved created=2026-12-24T10:40:42+00:00 state=fixed resolves=rev5-1 -->
### rev5-1-resolved · finding [fixed] · resolves rev5-1: The exec signal never reaches the command on a BusyBox image

The script uses only what BusyBox and dash share. Seen live on alpine and on the workspace's Ubuntu image with TERM, HUP and INT; a second exec with another id lived on.

<!-- fr:journal kind=finding scope=debug id=rev5-2-resolved created=2026-12-24T10:40:42+00:00 state=fixed resolves=rev5-2 -->
### rev5-2-resolved · finding [fixed] · resolves rev5-2: Two of pytest 9's subtest characters are unknown to the gate

Both characters are known, and a closing line of dashes is still no progress. Pinned by the subtests, subtests-cut-off and closing-rule cases.

<!-- fr:journal kind=finding scope=debug id=rev5-3-resolved created=2026-12-24T10:40:42+00:00 state=fixed resolves=rev5-3 -->
### rev5-3-resolved · finding [fixed] · resolves rev5-3: fr says nothing when it could not end the command in the container

One stderr line says that the command may still be running, and the docs name the two cases. Pinned by test_a_signal_is_passed_to_the_marked_command; seen live with sudo.

<!-- fr:journal kind=review scope=debug id=final-review created=2026-12-24T10:46:13+00:00 -->
### final-review · review · Sixth independent review of the whole change: no findings

The reviewer agent KilledSuiteReviewSix read the final code, re-ran the signal script on Alpine and on the workspace image, timed the log patterns and ran seven test files. rev5-1 to rev5-3 are fixed; verdict correct.

<!-- fr:journal kind=finding scope=debug id=exec-leak-resolved-3 created=2026-12-24T10:46:13+00:00 state=fixed resolves=exec-leak answered_by=operator -->
### exec-leak-resolved-3 · finding [fixed] · resolves exec-leak: Ending `fr isolation exec` leaves its command running in the container

Asked whether to file it as its own issue or fix it here, the operator chose: Fix it in this PR. Done as exec-leak-here.

<!-- fr:journal kind=finding scope=debug id=require-exit-resolved-2 created=2026-12-24T10:46:13+00:00 state=open resolves=require-exit out_of_scope=true answered_by=operator -->
### require-exit-resolved-2 · finding [out-of-scope] · resolves require-exit: fr should require a local suite log to end in the suite's own exit=0

Fix these four now, and file an issue proposing the stricter rule for a later release

<!-- fr:journal kind=finding scope=debug id=require-exit-resolved-3 created=2026-12-24T10:46:54+00:00 state=open resolves=require-exit tracked_by=https://github.com/derio-net/super-fr/issues/2218 -->
### require-exit-resolved-3 · finding [deferred → https://github.com/derio-net/super-fr/issues/2218] · resolves require-exit: fr should require a local suite log to end in the suite's own exit=0

Filed at deliver as https://github.com/derio-net/super-fr/issues/2218.

<!-- fr:journal kind=discovery scope=debug id=ci-round-1 created=2026-12-24T11:28:11+00:00 -->
### ci-round-1 · discovery · First CI run: three checks failed, none in the fix's code

A scenario pinned the agents version 12, a docs sentence was too long for the writing standard, and the change fragment lay in .changes instead of on the fr branch. All three are corrected, and main was merged in twice (only the reviewed: stamps of two docs pages conflicted; both notes are kept). CI run 51572521832 is green on 0e9d774d3a.

<!-- fr:journal kind=discovery scope=debug id=review-7-8 created=2026-12-24T11:37:50+00:00 -->
### review-7-8 · discovery · Two more independent reviews: one finding, kept as rev8-1

KilledSuiteReviewSeven found nothing, but it was dispatched just before its step opened, so it does not count as the review of record. KilledSuiteReviewEight returned d-r21. It also corrects exec-leak-here-resolved: after a kill of the whole host group the status is 128+N and nothing is left running, but the command's last output is NOT kept. After KilledSuiteReviewSeven the driver ended the merged exec live with TERM, INT and HUP.

<!-- fr:journal kind=finding scope=debug id=rev8-1 created=2026-12-24T11:37:50+00:00 state=open review_scope=in -->
### rev8-1 · finding [open] (reviewer: in scope) · The docs promise the last output also when the whole host process group is signalled

The devcontainer client runs in fr's process group, so such a signal ends it at once: the output has nowhere to go, and fr can return before the command ends.

<!-- fr:journal kind=finding scope=debug id=rev8-1-resolved created=2026-12-24T11:37:50+00:00 state=fixed resolves=rev8-1 -->
### rev8-1-resolved · finding [fixed] · resolves rev8-1: The docs promise the last output also when the whole host process group is signalled

The docs page and the docstring say it now. The client is not moved to a group of its own, because that could break interactive use; the recorded status is right either way, so the evidence gate still refuses the run.

<!-- fr:journal kind=review scope=debug id=final-review-3 created=2026-12-24T11:40:44+00:00 -->
### final-review-3 · review · Ninth independent review, on the final head: no findings

The reviewer agent KilledSuiteReviewNine checked every changed claim against the code and ended the merged fr isolation exec live, signalling fr alone and the whole group. rev8-1 is fixed.
