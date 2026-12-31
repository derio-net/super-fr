<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-compute-admission--batch-compute-admission

<!-- fr:journal kind=decision scope=plan id=p1-judge-before-deciding created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-judge-before-deciding · decision · A hold whose lock is free is judged before a claim decides, not only when the claim would wait (phase 1)

The spec's round decides first and reads the processes only "unless a hold's lock is
free too". Built that way, the scenario's 8 + 4 case granted `pytest -n 4` only 3 CPUs:
a hold of a command that had ended was still in the file, and a count fr can lower takes
what is free. Reading never frees CPUs that are in use, so the round now reads the
processes (outside the lock, twice) and frees what ended before it decides whenever any
hold's lock is free; with every lock held it still takes the ledger lock once. The cost:
while a hold keeps a free lock (workers living on, a container command whose fr was
killed) every round reads the processes.

<!-- fr:journal kind=decision scope=plan id=p1-min-max-least-kept created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-min-max-least-kept · decision · `--cpus MIN-MAX` keeps MIN: one above the most a command gets is refused, never cut (phase 1)

R5 says both numbers are cut to the share "except a count that cannot be lowered", and
that a least above what a command can ever get is refused. Cutting a MIN the caller set
would grant fewer CPUs than it declared it needs, so MAX is cut and MIN is kept: a MIN
above the share (or the outer grant, or the container runtime) is refused at once with
the limit and its key. A count fr derives (half of what was asked, rounded up) is taken
after the cut, as the spec's example (8 asks 5, least 3).

<!-- fr:journal kind=decision scope=plan id=p1-nested-not-boxed created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-nested-not-boxed · decision · Only commands on the host's budget count against the container runtime and memory (phase 1)

A nested request draws from its outer grant and is asked neither about memory (R8) nor
about the container runtime: its CPUs are already inside a grant that was counted when
it was made. Counting a nested container hold again could keep an inner command waiting
for CPUs its outer command already holds.

<!-- fr:journal kind=decision scope=plan id=p1-waiter-without-lock-leaves created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-waiter-without-lock-leaves · decision · A waiter whose lock file is missing leaves the queue, its place kept for 10 minutes (phase 1)

A waiter holds no CPUs, so dropping one never frees CPUs in use. A live waiter whose lock
file was deleted asks again in its next round and takes its remembered place back (by
the hash of its directory and command line), so it loses nothing.

<!-- fr:journal kind=decision scope=plan id=p1-fit-takes-env created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-fit-takes-env · decision · `parallel.fit(argv, env, cpus)` gives the line and the environment together (phase 1)

The design names `fitted(argv, cpus)` and `tool_env(env, cpus)`. `MAKEFLAGS=-j8` is a
count fr must lower and it lives in the environment, so `fitted` takes the environment
too and `fit` returns the line, the environment (R4's variables included) and the phrases
of what was lowered, which `fr hosts run` prints on stderr.

<!-- fr:journal kind=decision scope=plan id=p1-suite-xdg-config created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-suite-xdg-config · decision · The suite's autouse sandbox also removes XDG_CONFIG_HOME and every FR_COMPUTE_* and tool variable (phase 1)

`HOME` was already sandboxed, but an operator's `XDG_CONFIG_HOME` would point a test at
the real `compute.yaml`. The fixture that sets `FR_HOST_CACHE_DIR` now also removes
`XDG_CONFIG_HOME`, `FR_COMPUTE_HOLD`, `FR_COMPUTE_WAIT` and `parallel.TOOL_VARIABLES`; a
test that needs one sets it itself.

<!-- fr:journal kind=discovery scope=plan id=p1-bundles-rebuilt created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-bundles-rebuilt · discovery · The OpenCode plugin's committed dist embeds approval.ts too, so both bundles were rebuilt (phase 1)

`scripts/build-ts.sh omp` and `scripts/build-ts.sh opencode` (bun 1.3.11, the pinned
one); `bun test` green in fr-harness-core (596), fr-omp-extension (377) and
fr-opencode-plugin (293), and the bundle tripwires green. The merged-PR push guards match
`git push` anywhere in the line and the Hermes approval guard sources the shared matcher,
so neither has a prefix rule of its own to extend.

<!-- fr:journal kind=discovery scope=plan id=p1-subshell-pid created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-subshell-pid · discovery · `( cd d && exec cmd ) &` gives a pid that is not the command's, so a signal sent to it misses (phase 1)

bash forks once more for the subshell; `kill $!` killed the fork and left the command
running, which outlived the scenario. The scenario starts every background command as
a simple command from its directory (`start`), and its helper never makes the scratch
directory again once the scenario removed it.

<!-- fr:journal kind=discovery scope=plan id=p1-acceptance-refused created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-acceptance-refused · discovery · `fr acceptance set-status` refused the rows: the forge cannot be read from this session (phase 1)

`uv run fr acceptance set-status --id host-compute-one-budget --status ci ...` exited with
"cannot tell whether feat/batch-compute-admission has merged ... the forge was unreadable
(gh: set the GH_TOKEN environment variable); nothing was written". As the brief says,
the six rows (host-compute-one-budget, -fits-command, -queue, -ends-with-its-processes,
-shown, -guards) are left for a session that can read the forge, with these levels:
unit test_compute_rule/host/config/parallel/alive, test_hosts_run_cmd,
test_hosts_capacity_cmd, test_hooks_approval_guard, test_run_telemetry_visual and
packages/fr-harness-core/test/approval.test.ts; int
tests/integration/test_scenarios.py#test_host_compute.

<!-- fr:journal kind=finding scope=plan id=p1-scenario-keeper-died created=2026-12-31T09:21:50+00:00 phase=1 state=open review_scope=in -->
### p1-scenario-keeper-died · finding [open] (reviewer: in scope) · Twice in 17 macOS runs of host-compute.sh the worker that kept the lock was gone after its launcher's SIGKILL (phase 1)

In two early runs the `STUB_SPLIT` worker started with `close_fds=False` (which held the
lock, shown by lsof in other runs) was no longer alive right after `kill -KILL` of the
stand-in pytest, so the hold read "carries its id" instead of "holds its lock". Fifteen
later runs, seven of them with handlers logging SIGHUP, SIGPIPE and SIGALRM (four also
SIGTERM) in that worker, never showed it; no signal was logged. The scenario now asserts both workers live
on (`helper wait-live split 2`) before it judges the hold, so a recurrence fails with that
name instead of a wrong reading. Three runs in a row then passed in 45-49 s, and the
registered test passed against the installed candidate in 56 s, install included.

<!-- fr:journal kind=discovery scope=plan id=p1-macos-openat-race created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-macos-openat-race · discovery · macOS answers a concurrent openat(O_CREAT) of one name with ENOENT, which failed the session ledger's own race test (phase 1)

The smoke `tests/unit/test_capacity_ledger.py` failed 4 runs in 5 here
(`test_four_processes_race_for_one_slot_and_one_wins`): a process got
`FileNotFoundError: 'capacity.lock'` from `open_lock_file`. A throwaway
reproduction outside the repo showed it is the kernel (macOS 27.2): four spawned
processes opening the same new name with `os.open(name, O_RDWR|O_CREAT, dir_fd=…)`
fail with ENOENT in 12-18 of 20 rounds, with every flag combination; the same open by
path fails 0 of 20. The directory is held open, so the name the other process made is
there on the next try. `fr.file_lock.open_lock_file` now tries the create up to 5
times; a directory that is really gone still fails every try. Committed apart
(`fix(capacity): retry a lock file another process creates at the same moment`).

<!-- fr:journal kind=discovery scope=plan id=p1-flock-survives-exec created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-flock-survives-exec · discovery · An inherited flock survives execvpe and is dropped only with its last holder, also after SIGKILL of the first (phase 1)

Throwaway check on this macOS host: a child took `flock(LOCK_EX)` on a CLOEXEC
descriptor, made it inheritable and `execvpe`d `/bin/sh -c "sleep 3 & exec sleep 60"`.
The lock read held after the exec; still held after the launcher was SIGKILLed while
the backgrounded `sleep 3` lived; free once that last holder ended.

<!-- fr:journal kind=discovery scope=plan id=p1-ps-env-reader created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-ps-env-reader · discovery · `ps -Eww -axo pid=,command=` shows the environment of a Python child that closed its files and called setsid, never that of /bin/sleep (phase 1)

A venv Python child that ran `os.closerange(3, 1024); os.setsid()` shows
`FR_COMPUTE_HOLD=…` in `ps -E`; `/bin/sleep` started with the same environment shows
none (macOS hides the environment of its own programs). The `ps` started without the
FR_COMPUTE_* variables does not find itself. The lines of four such processes, started
with a minimal environment, are captured once as `tests/fixtures/compute/ps-darwin.txt`
(the venv path replaced by `/opt/fr/venv/bin/python`): a chain of two ids, an id one
digit longer, a `/bin/sleep` and a Python without an id.

<!-- fr:journal kind=discovery scope=plan id=p1-uv-run-passes-fd created=2026-12-31T09:21:50+00:00 phase=1 -->
### p1-uv-run-passes-fd · discovery · `uv run <program>` passes an inheritable descriptor on (uv 0.10.11) (phase 1)

A flocked descriptor made inheritable and passed to `uv run --no-project python -c …`
and `uv run --no-project /bin/sh -c …` is open, the same inode, in the program uv runs.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-31T09:21:50+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

The move itself was the refactor: `store.py` holds the lock, strict read and atomic write once, and `ledger.py` lost its copies in the same commit; nothing was left to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-31T09:21:50+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

`compute.py` was written over one walk from the start (decide and the shown queue share `_walk`), and `compute_config.py` reuses `fr.yamlio`'s strict loader; no duplication was left.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-31T09:21:50+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

`parallel.py` is one table of tools and one prefix walk (`command_word`) that `asked` and `fitted` share; nothing to merge.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-31T09:21:50+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

The shared judging of a lock file went into `fr.file_lock` (`_open_in`, `_judged`) in the green step, so `alive.py` copies none of it.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t7 created=2026-12-31T09:21:50+00:00 phase=1 -->
### no-refactor-p1-t7 · discovery · no-refactor-because P1.T7 (phase 1)

The CPU part of capacity and release went into `hosts_compute_cmd.py` from the start, beside the session part it extends; `fr hosts run` reuses `parallel.fit` and the port's builder, so nothing was written twice.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t8 created=2026-12-31T09:21:50+00:00 phase=1 -->
### no-refactor-p1-t8 · discovery · no-refactor-because P1.T8 (phase 1)

Each matcher gained one alternative on the line that already steps over `fr isolation exec` and two value-taking options; the telemetry reader one helper for the options. No structure to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t9 created=2026-12-31T09:21:50+00:00 phase=1 -->
### no-refactor-p1-t9 · discovery · no-refactor-because P1.T9 (phase 1)

The scenario's helper verbs are each one bounded wait or one reading; its only rework (background commands started as simple commands, never subshells, so a pid is the command's own) was made while it went green.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · A returning --container parent drops its hold while nested holds live, so their CPUs are counted free (phase 1)

host_compute.returned() removed the hold though nested ones remained; reproduced with 14 CPUs held on a budget of 9.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · An ended outer hold stays counted for one more pass when its nested hold ended too (phase 1)

The outer one was judged before the ended nested ones were removed; the next command waited or got less.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · settle frees a hold on process readings taken while its lock was still held (phase 1)

settle passed every hold as asked about, not only those whose lock was free before the reading.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · An interrupt right after the grant is written deletes the lock file and leaves an unknown hold (phase 1)

_abandon removed the waiter, not the hold, and then the lock file.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · A younger container command passes an older one that the container runtime holds back (phase 1)

No blocker was kept for later container waiters, against R6.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · Inner commands of one make -jN run one at a time: the per-command cap is applied to all together (phase 1)

R8 sets the grant less J plus 1 for one inner command, not for all of them; make -j4 with four recipes took 25 s.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · fr hosts run wrapped twice counts the inner workers as the outer's and runs one worker (phase 1)

The outer command's recognised tool was the inner command's.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · Rewriting make --jobs N, -j {cpus} and MAKEFLAGS "-j N" leaves a stray number that make reads as a target (phase 1)

The rewriter did not follow make's own grammar for a separate number.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · A --container command that cannot start gives a traceback and leaves its CPUs held as unknown (phase 1)

Popen's error was not handled as the exec's is.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · Counts are missed in clustered flags, ninja -j0, env MAKEFLAGS=, uv global options and some uv run options (phase 1)

make -kj8, pytest -xn8, ninja -j0, env MAKEFLAGS=-j8 make, uv -q run and others reserved 1 CPU and ran all workers.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · pytest --pdb -n auto is rewritten to a number and fails (phase 1)

xdist refuses --pdb with a worker count.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · A waiter keeps the budget it started with, so a lowered budget can be exceeded and a raised one is ignored (phase 1)

The limits were read once per claim.

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · A --container command nested in a plain one ignores the container runtime's CPUs (phase 1)

Decision p1-nested-not-boxed holds only when the outer command is a container command itself.

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r14 · finding [open] (reviewer: in scope) · A ledger error when a --container command returns loses the command's exit status (phase 1)

A damaged or busy ledger turned a success into a traceback and exit 1.

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · Ctrl-C reaches a --container command twice (phase 1)

Once from the terminal and once from fr.

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · Signal handlers of the --container parent are installed only after the child started (phase 1)

A signal in between ended fr and left the command running.

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · A wait longer than about 7.5 hours crashes with OverflowError (phase 1)

1.3 ** rounds.

<!-- fr:journal kind=finding scope=plan id=p1-r18 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r18 · finding [open] (reviewer: in scope) · A damaged compute file makes fr hosts capacity hide the session slots (phase 1)

The command printed only the compute error.

<!-- fr:journal kind=finding scope=plan id=p1-r19 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r19 · finding [open] (reviewer: in scope) · The host-compute scenario fails on a macOS host with under 15% memory available (phase 1)

It read the host's real memory.

<!-- fr:journal kind=finding scope=plan id=p1-r20 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r20 · finding [open] (reviewer: in scope) · --cpus MIN-MAX keeps MIN and refuses, while R5 says both numbers are cut: amend the spec (phase 1)

Cutting a least number the caller set would run a command on fewer CPUs than it says it needs.

<!-- fr:journal kind=finding scope=plan id=p1-r21 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=out -->
### p1-r21 · finding [open] (reviewer: out of scope) · The approval matcher already missed gh pr merge behind nice, uv run --with x fr and python -m fr (phase 1)

The first passes with no fr prefix at all, the others also with fr isolation exec.

<!-- fr:journal kind=finding scope=plan id=p1-r22 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r22 · finding [open] (reviewer: in scope) · A --container command started with SIGHUP or SIGINT ignored (nohup, a background job) no longer ignores it and is ended (phase 1)

Caused by the fix of p1-r16.

<!-- fr:journal kind=finding scope=plan id=p1-r23 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r23 · finding [open] (reviewer: in scope) · make --jobs {cpus} is rewritten to --jobs=N N, and make reads the second number as a target (phase 1)

p1-r8 in another spelling.

<!-- fr:journal kind=finding scope=plan id=p1-r24 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r24 · finding [open] (reviewer: in scope) · cargo -j default and negative cargo counts now reserve 1 CPU while cargo runs on nearly every CPU (phase 1)

Caused by the fix of p1-r10.

<!-- fr:journal kind=finding scope=plan id=p1-r25 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r25 · finding [open] (reviewer: in scope) · A {cpus} command of a tool fr does not know is refused when fr hosts run wraps it twice (phase 1)

What was left of p1-r7.

<!-- fr:journal kind=finding scope=plan id=p1-r26 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r26 · finding [open] (reviewer: in scope) · Ctrl-C still reaches a --container command twice when its job was started in the background and brought forward (phase 1)

What was left of p1-r15.

<!-- fr:journal kind=finding scope=plan id=p1-r27 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r27 · finding [open] (reviewer: in scope) · Closing the terminal leaves a --container hold unknown: the lock probe cannot start on the closed standard input (phase 1)

The probe inherited fr's standard input.

<!-- fr:journal kind=finding scope=plan id=p1-r28 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r28 · finding [open] (reviewer: in scope) · Ctrl-C reaches a --container command twice when fr is in the foreground with all three standard streams redirected (phase 1)

The foreground was read from the standard streams, not from the controlling terminal.

<!-- fr:journal kind=finding scope=plan id=p1-r29 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r29 · finding [open] (reviewer: in scope) · A {cpus} command wrapped twice is refused when the outer grant is below the inner --cpus, because the outer fr replaces the inner {cpus} (phase 1)

The inner run then saw a count it could not lower.

<!-- fr:journal kind=finding scope=plan id=p1-r30 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r30 · finding [open] (reviewer: in scope) · A worker count behind `fr isolation exec -- fr hosts run --` is no longer lowered to the outer grant, and the inner fr in a devcontainer cannot see that grant, so the command runs more workers than were reserved (phase 1)

Caused by the fix of p1-r29.

<!-- fr:journal kind=finding scope=plan id=p1-r31 created=2026-12-31T11:01:54+00:00 phase=1 state=open review_scope=in -->
### p1-r31 · finding [open] (reviewer: in scope) · On a host worktree, `{cpus}` behind `fr isolation exec -- fr hosts run --cpus N --` is filled in by the outer run again, so an inner --cpus above the outer grant with a tool fr does not know is refused (phase 1)

It refuses with exit 2 and grants nothing too much. A fix that covers both isolation modes passes FR_COMPUTE_HOLD and FR_COMPUTE_CPUS into the container (isolation/local.py).

<!-- fr:journal kind=decision scope=plan id=p1-round-answer-delegated created=2026-12-31T11:01:54+00:00 phase=1 -->
### p1-round-answer-delegated · decision · The answer to the review-limit question came from the wave 40 orchestrator, by the operator's delegation, not from the operator in person (phase 1)

Request review-rounds-feat-batch-compute-admission-46edd8b41204, answered One more round. The orchestrator (agent 9165) said it submitted the form. The operator had written in its session (01a284a2-1579-7650-952d-a69d7cd8c7b6, message 1609): if session reviewers ask for a 3rd review, you decide based on the context and answer them so they can continue. fr's own record of the answer cannot tell the two apart.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-31T11:01:54+00:00 phase=1 -->
### review-p1 · review · Independent review of phase 1: 21 findings, 10 more from four checks of the fixes (phase 1)

Reviewer PhaseOneReview; checkers FixCheckOne to FixCheckFour. p1-r1 to p1-r30 except p1-r21 are confirmed fixed, p1-r21 is out of scope, p1-r31 stays a known defect under the answer at the limit.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: A returning --container parent drops its hold while nested holds live, so their CPUs are counted free (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: An ended outer hold stays counted for one more pass when its nested hold ended too (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: settle frees a hold on process readings taken while its lock was still held (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: An interrupt right after the grant is written deletes the lock file and leaves an unknown hold (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: A younger container command passes an older one that the container runtime holds back (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: Inner commands of one make -jN run one at a time: the per-command cap is applied to all together (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: fr hosts run wrapped twice counts the inner workers as the outer's and runs one worker (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: Rewriting make --jobs N, -j {cpus} and MAKEFLAGS "-j N" leaves a stray number that make reads as a target (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: A --container command that cannot start gives a traceback and leaves its CPUs held as unknown (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: Counts are missed in clustered flags, ninja -j0, env MAKEFLAGS=, uv global options and some uv run options (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: pytest --pdb -n auto is rewritten to a number and fails (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: A waiter keeps the budget it started with, so a lowered budget can be exceeded and a raised one is ignored (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: A --container command nested in a plain one ignores the container runtime's CPUs (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r14 -->
### p1-r14-resolved · finding [fixed] · resolves p1-r14: A ledger error when a --container command returns loses the command's exit status (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: Ctrl-C reaches a --container command twice (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: Signal handlers of the --container parent are installed only after the child started (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r17 -->
### p1-r17-resolved · finding [fixed] · resolves p1-r17: A wait longer than about 7.5 hours crashes with OverflowError (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r18-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r18 -->
### p1-r18-resolved · finding [fixed] · resolves p1-r18: A damaged compute file makes fr hosts capacity hide the session slots (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r19-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r19 -->
### p1-r19-resolved · finding [fixed] · resolves p1-r19: The host-compute scenario fails on a macOS host with under 15% memory available (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r22-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r22 -->
### p1-r22-resolved · finding [fixed] · resolves p1-r22: A --container command started with SIGHUP or SIGINT ignored (nohup, a background job) no longer ignores it and is ended (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r23-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r23 -->
### p1-r23-resolved · finding [fixed] · resolves p1-r23: make --jobs {cpus} is rewritten to --jobs=N N, and make reads the second number as a target (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r24-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r24 -->
### p1-r24-resolved · finding [fixed] · resolves p1-r24: cargo -j default and negative cargo counts now reserve 1 CPU while cargo runs on nearly every CPU (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r25-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r25 -->
### p1-r25-resolved · finding [fixed] · resolves p1-r25: A {cpus} command of a tool fr does not know is refused when fr hosts run wraps it twice (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r26-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r26 -->
### p1-r26-resolved · finding [fixed] · resolves p1-r26: Ctrl-C still reaches a --container command twice when its job was started in the background and brought forward (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r27-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r27 -->
### p1-r27-resolved · finding [fixed] · resolves p1-r27: Closing the terminal leaves a --container hold unknown: the lock probe cannot start on the closed standard input (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r28-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r28 -->
### p1-r28-resolved · finding [fixed] · resolves p1-r28: Ctrl-C reaches a --container command twice when fr is in the foreground with all three standard streams redirected (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r29-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r29 -->
### p1-r29-resolved · finding [fixed] · resolves p1-r29: A {cpus} command wrapped twice is refused when the outer grant is below the inner --cpus, because the outer fr replaces the inner {cpus} (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r30-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r30 -->
### p1-r30-resolved · finding [fixed] · resolves p1-r30: A worker count behind `fr isolation exec -- fr hosts run --` is no longer lowered to the outer grant, and the inner fr in a devcontainer cannot see that grant, so the command runs more workers than were reserved (phase 1)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r20-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-r20 -->
### p1-r20-resolved · finding [fixed] · resolves p1-r20: --cpus MIN-MAX keeps MIN and refuses, while R5 says both numbers are cut: amend the spec (phase 1)

test_min_max_cuts_max_to_the_share_and_keeps_min pins it; R5 is amended right after this review closes: MAX is cut, a MIN the caller set is kept

<!-- fr:journal kind=finding scope=plan id=p1-r21-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=open resolves=p1-r21 out_of_scope=true -->
### p1-r21-resolved · finding [out-of-scope] · resolves p1-r21: The approval matcher already missed gh pr merge behind nice, uv run --with x fr and python -m fr (phase 1)

the matcher passes nice gh pr merge with no fr prefix at all, and the other two forms with fr isolation exec: older than this change

<!-- fr:journal kind=finding scope=plan id=p1-scenario-keeper-died-resolved created=2026-12-31T11:01:54+00:00 phase=1 state=fixed resolves=p1-scenario-keeper-died -->
### p1-scenario-keeper-died-resolved · finding [fixed] · resolves p1-scenario-keeper-died: Twice in 17 macOS runs of host-compute.sh the worker that kept the lock was gone after its launcher's SIGKILL (phase 1)

968e671f17 starts the worker in a session of its own; FixCheckFour showed that a kill of the launcher's group ends the old fixture's worker and not the new one's

<!-- fr:journal kind=decision scope=plan id=review-rounds-feat-batch-compute-admission-46edd8b41204 created=2026-12-31T11:01:59+00:00 phase=1 decided_by=operator -->
### review-rounds-feat-batch-compute-admission-46edd8b41204 · decision · the operator marks 1 open finding(s) as follow-ups (phase 1)

Open after 4 rounds of review, known open defects, for close-out to file where fr files issues:

- p1-r31

<!-- fr:journal kind=finding scope=plan id=p1-r31-resolved created=2026-12-31T11:01:59+00:00 phase=1 state=open resolves=p1-r31 out_of_scope=true answered_by=operator -->
### p1-r31-resolved · finding [out-of-scope] · resolves p1-r31: On a host worktree, `{cpus}` behind `fr isolation exec -- fr hosts run --cpus N --` is filled in by the outer run again, so an inner --cpus above the outer grant with a tool fr does not know is refused (phase 1)

A known open defect: the operator's answer to review-rounds-feat-batch-compute-admission-46edd8b41204.

<!-- fr:journal kind=discovery scope=plan id=p2-omp-ci-flag created=2026-12-31T12:08:00+00:00 phase=2 -->
### p2-omp-ci-flag · discovery · omp sets CI=true in every agent shell, so there CI alone does not count as CI (R14) (phase 2)

The spec's design says the conftest hook claims when "`CI` is not true", and the phase
brief says "never when CI is true". omp sets `CI=true` for every bash call of an agent
on the operator's own host (docs/omp.md, #2121). Read to the letter, no pytest that an
omp agent starts would reserve, and `-n auto` would ask for every CPU: the first runs
of this phase showed exactly that, with an empty ledger. R14 says "outside CI" and
"however it was started", so the hook now follows the rule that the migration gate
already had: in an omp shell only a provider's marker (GITHUB_ACTIONS and the others)
means CI. The rule moved to `fr.ci_env.on_ci_runner`; `fr.artifacts.trigger` calls it
and behaves as before. `auto_workers` uses it too. CI=true outside omp still reserves
nothing. This departs from the letter of the spec and the brief; to go back, test
`CI` alone in `tests/conftest.py`.

<!-- fr:journal kind=discovery scope=plan id=p2-own-claim-of-a-test created=2026-12-31T12:08:00+00:00 phase=2 -->
### p2-own-claim-of-a-test · discovery · A pytest started by a test took the whole grant of a suite that had claimed for itself; fixed in compute.py (phase 2)

Phase 1's rule let any `own` pytest claim inside a pytest hold take that hold's
workers, also when that hold was itself a claim from a conftest. Every pytest of this
repo claims with `own`, so one that a test starts would have been granted all CPUs
again instead of 1. `Hold.own` now says that the program asked for itself, also on the
host's budget, and such a hold lends its workers to nobody.

<!-- fr:journal kind=decision scope=plan id=p2-in-process-end created=2026-12-31T12:08:00+00:00 phase=2 -->
### p2-in-process-end · decision · A program that claimed in process ends its hold by dropping the lock and judging it at once (phase 2)

`HostCompute.end` closes the descriptor and runs `settle`. It does not delete the hold:
a process that a scenario left behind keeps the CPUs, as R9 says. When the ledger
cannot be used at that moment, the next caller frees it.

<!-- fr:journal kind=discovery scope=plan id=p2-walk-exit created=2026-12-31T12:08:00+00:00 phase=2 -->
### p2-walk-exit · discovery · A walk whose wait runs out exits 2, not 75 (phase 2)

The spec makes it a `WalkError`, which `fr verification walk` reports as a refusal with
exit 2. `docs/host-capacity.md` gives 75 only for `fr hosts run` and this repo's pytest.

<!-- fr:journal kind=discovery scope=plan id=p2-real-runs created=2026-12-31T12:08:00+00:00 phase=2 -->
### p2-real-runs · discovery · Checked by hand with the real ledger and inside a real hold (phase 2)

`fr hosts run -- uv run pytest ... -n 4` in this repo: the outer hold and the own hold
had 4 CPUs each, one inside the other, and nothing was held afterwards.
`host-compute.sh` and `host-capacity.sh` both passed under `fr hosts run --cpus 2`.
A full `fr verification walk` of this repo was not run.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-31T12:08:00+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

The green step itself moved the building of a claim, its messages and its environment out of hosts_run_cmd.py into host_compute.py (ask_for, take, granted_env), so the three callers share one way; nothing was left to clean.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-31T12:58:08+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · The walk checks and records the code tree before it waits for CPUs, so a log can certify HEAD while other code was installed and run (phase 2)

Reproduced: a scenario edited during the wait passed under the clean HEAD's code tree.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-31T12:58:08+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · Two new tests assert the CPU reason but use the real memory reading, so they fail on a host with under 15% memory available (phase 2)

Reproduced with a stub sysctl.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-31T12:58:08+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · The suite hook misses workers started with --tx, and reserves (and may wait) for --help, --markers and --fixtures (phase 2)

The chosen answer: -n is what reserves, as the pages and R14 say; options that only print start no worker and reserve nothing.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-31T12:58:08+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · FR_PYTEST_WORKERS has no effect behind fr hosts run, while AGENTS.md and the header line say it sets what -n auto asks for (phase 2)

The wrapper has put a number on the line by then.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-31T12:58:08+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · The long-command text does not say that the bare walk's wait counts toward the call limit, though the walk cannot be detached (phase 2)

Its witness refuses every other form.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-31T12:58:08+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · The macOS ps and grep command for a stuck reservation always lists the grep process itself (phase 2)

In 3 of 3 runs with an id that does not exist.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-31T12:58:08+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · Ctrl-C while this repo's pytest waits for CPUs ends in a Python traceback instead of a clean interrupted exit (phase 2)

The wait runs before pytest's own interrupt handling.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-31T12:58:08+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · The captured brief fixture build_member_brief-grouped.json lacks the fr hosts run text that every long-command rule now ends with, so test_run_verdict_brief.py fails (phase 2)

Written in by hand, as the module's own rule asks.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-12-31T12:58:08+00:00 phase=2 -->
### review-p2 · review · Independent review of phase 2: 7 findings, 1 more from the check of the fixes (phase 2)

Reviewer PhaseTwoReview; checkers FixCheckFive and FixCheckSix. All 8 are confirmed fixed.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-31T12:58:08+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: The walk checks and records the code tree before it waits for CPUs, so a log can certify HEAD while other code was installed and run (phase 2)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-31T12:58:08+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: Two new tests assert the CPU reason but use the real memory reading, so they fail on a host with under 15% memory available (phase 2)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-31T12:58:08+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: The suite hook misses workers started with --tx, and reserves (and may wait) for --help, --markers and --fixtures (phase 2)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-31T12:58:08+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: FR_PYTEST_WORKERS has no effect behind fr hosts run, while AGENTS.md and the header line say it sets what -n auto asks for (phase 2)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-31T12:58:08+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: The long-command text does not say that the bare walk's wait counts toward the call limit, though the walk cannot be detached (phase 2)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-31T12:58:08+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: The macOS ps and grep command for a stuck reservation always lists the grep process itself (phase 2)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-31T12:58:08+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: Ctrl-C while this repo's pytest waits for CPUs ends in a Python traceback instead of a clean interrupted exit (phase 2)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-31T12:58:08+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: The captured brief fixture build_member_brief-grouped.json lacks the fr hosts run text that every long-command rule now ends with, so test_run_verdict_brief.py fails (phase 2)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r10 · finding [open] (reviewer: in scope) · host-capacity.md:284-288: under stealth the file is <target-dir>/.fr/ci.yaml in the tracking repo, not .fr/ci.yaml, and the protection fr requires is more than "enforces pull requests"

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · host-capacity.md:251-257: the fast_tier example has no effect without tests: ci and gate_checks, names no placement for .fr/ci.yaml, and does not say {cpus} is refused there

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · host-capacity.md:252-257: in devcontainer mode fast_tier runs inside the container, so its fr hosts run reserves in a private count, against line 238

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · host-capacity.md:282-283: an ssh left behind does not keep the CPUs on macOS; fr frees them while it runs, as lines 314-316 imply

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · host-capacity.md:284-291 and the release refusal text: the ps search cannot find a macOS system program that holds the lock; lsof on the lock file does

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · host-capacity.md:192-198: --cpus N or a MIN above the per-command limit is refused, not waited for; {cpus} makes N lowerable; "half" is taken after the cut

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · verification-strategies.md:221: the walk does not take its CPUs first; its checks and the configuration branch fetch come before, as line 210 says

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r7 · finding [open] (reviewer: in scope) · AGENTS.md:1063-1064: "-n auto starts never fewer than 2" workers is false now, a grant can be 1

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r8 · finding [open] (reviewer: in scope) · host-capacity.md:147: "You never have to give them back" contradicts the release needed after the fr of a --container command was killed

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-docs-accuracy-r9 · finding [open] (reviewer: in scope) · host-capacity.md:220-225: Ctrl-C during the wait exits 130 with nothing run and no line from fr, but the table calls every other code the command's own

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-errors-r10 · finding [open] (reviewer: in scope) · A second signal while a claim is given up stops the cleanup: it leaves the waiter, and in a short window a --container hold that stays unknown; no test sends two signals

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · A waiter blocked by a reservation fr cannot judge is told only that no CPUs are free, never which hold, why, or the release command

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · A --container run that fails between its grant and the child's start (closed stderr, a signal) leaves its CPUs held as unknown though nothing ran

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · One lock probe that times out ends a long wait with exit 2 and loses its place, though the error says to try again

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · A waiter that cannot get the ledger lock says nothing and at the end reports an old CPU reason instead of the busy lock

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · A broken hosts.yaml or capacity.json hides the CPU budget, holders and release commands in fr hosts capacity

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · A failed exec with a ledger error gives a traceback and exit 1 instead of the cause and 126 or 127

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · --wait nan waits for ever and --wait inf is accepted, while FR_COMPUTE_WAIT refuses both

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · An argument that is not UTF-8 or a deleted working directory gives a traceback instead of a one-line refusal

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-errors-r9 · finding [open] (reviewer: in scope) · After the walk's wait any exception, a failed forge read or a bug in fr included, is reported as "the code or what to walk changed"

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r10 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-simplicity-r10 · finding [open] (reviewer: in scope) · The shared option helper stops at a lone `-`, so `fr hosts run -- env - ... pytest -n 8` reserves 1 CPU and runs 8 workers; before the fix it was read and lowered

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-simplicity-r1 · finding [open] (reviewer: in scope) · fr hosts release cpu-… judges a hold in two copies, and the dry run's refusal lacks how to find the other processes (R12)

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-simplicity-r2 · finding [open] (reviewer: in scope) · _exec and _contained each handle a failed start; _exec skips _free, so a ledger error gives a traceback and exit 1 instead of 126 or 127

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-simplicity-r3 · finding [open] (reviewer: in scope) · FileHostCompute has two identical branches in _settle, a second sweep, a hand copy of _limits in claim and cases in _waited_out that cannot occur

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-simplicity-r4 · finding [open] (reviewer: in scope) · compute.py's _allowance is _room with nothing running: R8's arithmetic is written twice

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-simplicity-r5 · finding [open] (reviewer: in scope) · parallel.py repeats telemetry.py's uv, env, nice and fr hosts run option tables, and the uv tables already differ

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-simplicity-r6 · finding [open] (reviewer: in scope) · parallel.py has two flags that are always equal, fit/fitted/Fitted for one step, a wrapper that searches the prefix again and one very long prefix loop

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-simplicity-r7 · finding [open] (reviewer: in scope) · the walk checks what changed during its wait in three separate steps with three wordings; one prepare() called twice would do

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-simplicity-r8 · finding [open] (reviewer: in scope) · compute_config._load rewrites the hosts.yaml reader with worse messages (a key that is not text is misreported), and _age is copied line for line

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-simplicity-r9 · finding [open] (reviewer: in scope) · unused parts: Hold.key is stored in the closed ledger and never read, Claimed.cause, the compute alias in hosts_run_cmd, and Store's lock and write parameters that only tests need

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test proves that SIGINT or SIGHUP is passed on to a --container command; mutants that forward neither survive the unit tests and the scenario

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · No test sees --container reach the ledger through fr hosts run; dropping the flag survives the unit tests and the scenario

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · No nested case has an outer command whose count was lowered; uncapped jobs would refuse every inner command and all tests stay green

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · The decision that a waiter with a missing lock file leaves the queue has no test; breaking it would block the host's queue unnoticed

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · No unit test proves that the sweep keeps a live lock file of a claimer not yet in the ledger, or that a carrier with a missing lock file is running

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · Counting a nested container command once against the runtime is not tested; counting it twice survives the unit tests and the scenario

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · Six failure paths have no test: abandon that cannot write, abandon's suppressed error, release's second check, end with an unusable ledger, a changed manifest identity, the lock file create retry

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-tests-r8 · finding [open] (reviewer: in scope) · Two tests do not prove their names: one checks that the lock file exists, not that it is held; the other never changes the hold

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9 created=2026-12-31T16:13:47+00:00 state=open review_scope=in -->
### l-tests-r9 · finding [open] (reviewer: in scope) · auto_workers in an omp shell with CI=true has no test; going back to plain CI detection stays green

Raised under the lens named in its id; the full text is the reviewer's return.

<!-- fr:journal kind=review scope=plan id=review-lenses created=2026-12-31T16:13:47+00:00 -->
### review-lenses · review · Lens review: 35 findings under errors, simplicity, docs-accuracy and tests, 4 more from the check of their fixes

Reviewers LensErrors, LensSimplicity, LensDocs, LensTests; checkers LensCheckOne and LensCheckTwo. All 39 are confirmed fixed. One part of l-simplicity-r9 stays by decision: Store keeps its lock and write parameters, which the session ledger's unedited tests patch.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: host-capacity.md:251-257: the fast_tier example has no effect without tests: ci and gate_checks, names no placement for .fr/ci.yaml, and does not say {cpus} is refused there

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-docs-accuracy-r10 -->
### l-docs-accuracy-r10-resolved · finding [fixed] · resolves l-docs-accuracy-r10: host-capacity.md:284-288: under stealth the file is <target-dir>/.fr/ci.yaml in the tracking repo, not .fr/ci.yaml, and the protection fr requires is more than "enforces pull requests"

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: host-capacity.md:252-257: in devcontainer mode fast_tier runs inside the container, so its fr hosts run reserves in a private count, against line 238

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: host-capacity.md:282-283: an ssh left behind does not keep the CPUs on macOS; fr frees them while it runs, as lines 314-316 imply

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: host-capacity.md:284-291 and the release refusal text: the ps search cannot find a macOS system program that holds the lock; lsof on the lock file does

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: host-capacity.md:192-198: --cpus N or a MIN above the per-command limit is refused, not waited for; {cpus} makes N lowerable; "half" is taken after the cut

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: verification-strategies.md:221: the walk does not take its CPUs first; its checks and the configuration branch fetch come before, as line 210 says

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-docs-accuracy-r7 -->
### l-docs-accuracy-r7-resolved · finding [fixed] · resolves l-docs-accuracy-r7: AGENTS.md:1063-1064: "-n auto starts never fewer than 2" workers is false now, a grant can be 1

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-docs-accuracy-r8 -->
### l-docs-accuracy-r8-resolved · finding [fixed] · resolves l-docs-accuracy-r8: host-capacity.md:147: "You never have to give them back" contradicts the release needed after the fr of a --container command was killed

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-docs-accuracy-r9 -->
### l-docs-accuracy-r9-resolved · finding [fixed] · resolves l-docs-accuracy-r9: host-capacity.md:220-225: Ctrl-C during the wait exits 130 with nothing run and no line from fr, but the table calls every other code the command's own

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: A waiter blocked by a reservation fr cannot judge is told only that no CPUs are free, never which hold, why, or the release command

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-errors-r10 -->
### l-errors-r10-resolved · finding [fixed] · resolves l-errors-r10: A second signal while a claim is given up stops the cleanup: it leaves the waiter, and in a short window a --container hold that stays unknown; no test sends two signals

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: A --container run that fails between its grant and the child's start (closed stderr, a signal) leaves its CPUs held as unknown though nothing ran

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: One lock probe that times out ends a long wait with exit 2 and loses its place, though the error says to try again

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: A waiter that cannot get the ledger lock says nothing and at the end reports an old CPU reason instead of the busy lock

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: A broken hosts.yaml or capacity.json hides the CPU budget, holders and release commands in fr hosts capacity

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: A failed exec with a ledger error gives a traceback and exit 1 instead of the cause and 126 or 127

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: --wait nan waits for ever and --wait inf is accepted, while FR_COMPUTE_WAIT refuses both

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: An argument that is not UTF-8 or a deleted working directory gives a traceback instead of a one-line refusal

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-errors-r9 -->
### l-errors-r9-resolved · finding [fixed] · resolves l-errors-r9: After the walk's wait any exception, a failed forge read or a bug in fr included, is reported as "the code or what to walk changed"

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-simplicity-r1 -->
### l-simplicity-r1-resolved · finding [fixed] · resolves l-simplicity-r1: fr hosts release cpu-… judges a hold in two copies, and the dry run's refusal lacks how to find the other processes (R12)

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r10-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-simplicity-r10 -->
### l-simplicity-r10-resolved · finding [fixed] · resolves l-simplicity-r10: The shared option helper stops at a lone `-`, so `fr hosts run -- env - ... pytest -n 8` reserves 1 CPU and runs 8 workers; before the fix it was read and lowered

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-simplicity-r2 -->
### l-simplicity-r2-resolved · finding [fixed] · resolves l-simplicity-r2: _exec and _contained each handle a failed start; _exec skips _free, so a ledger error gives a traceback and exit 1 instead of 126 or 127

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r3-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-simplicity-r3 -->
### l-simplicity-r3-resolved · finding [fixed] · resolves l-simplicity-r3: FileHostCompute has two identical branches in _settle, a second sweep, a hand copy of _limits in claim and cases in _waited_out that cannot occur

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r4-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-simplicity-r4 -->
### l-simplicity-r4-resolved · finding [fixed] · resolves l-simplicity-r4: compute.py's _allowance is _room with nothing running: R8's arithmetic is written twice

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r5-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-simplicity-r5 -->
### l-simplicity-r5-resolved · finding [fixed] · resolves l-simplicity-r5: parallel.py repeats telemetry.py's uv, env, nice and fr hosts run option tables, and the uv tables already differ

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r6-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-simplicity-r6 -->
### l-simplicity-r6-resolved · finding [fixed] · resolves l-simplicity-r6: parallel.py has two flags that are always equal, fit/fitted/Fitted for one step, a wrapper that searches the prefix again and one very long prefix loop

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r7-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-simplicity-r7 -->
### l-simplicity-r7-resolved · finding [fixed] · resolves l-simplicity-r7: the walk checks what changed during its wait in three separate steps with three wordings; one prepare() called twice would do

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r8-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-simplicity-r8 -->
### l-simplicity-r8-resolved · finding [fixed] · resolves l-simplicity-r8: compute_config._load rewrites the hosts.yaml reader with worse messages (a key that is not text is misreported), and _age is copied line for line

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r9-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-simplicity-r9 -->
### l-simplicity-r9-resolved · finding [fixed] · resolves l-simplicity-r9: unused parts: Hold.key is stored in the closed ledger and never read, Claimed.cause, the compute alias in hosts_run_cmd, and Store's lock and write parameters that only tests need

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test proves that SIGINT or SIGHUP is passed on to a --container command; mutants that forward neither survive the unit tests and the scenario

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: No test sees --container reach the ledger through fr hosts run; dropping the flag survives the unit tests and the scenario

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: No nested case has an outer command whose count was lowered; uncapped jobs would refuse every inner command and all tests stay green

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: The decision that a waiter with a missing lock file leaves the queue has no test; breaking it would block the host's queue unnoticed

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: No unit test proves that the sweep keeps a live lock file of a claimer not yet in the ledger, or that a carrier with a missing lock file is running

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: Counting a nested container command once against the runtime is not tested; counting it twice survives the unit tests and the scenario

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: Six failure paths have no test: abandon that cannot write, abandon's suppressed error, release's second check, end with an unusable ledger, a changed manifest identity, the lock file create retry

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-tests-r8-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-tests-r8 -->
### l-tests-r8-resolved · finding [fixed] · resolves l-tests-r8: Two tests do not prove their names: one checks that the lock file exists, not that it is held; the other never changes the hold

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=l-tests-r9-resolved created=2026-12-31T16:13:47+00:00 state=fixed resolves=l-tests-r9 -->
### l-tests-r9-resolved · finding [fixed] · resolves l-tests-r9: auto_workers in an omp shell with CI=true has no test; going back to plain CI detection stays green

confirmed fixed by a check of this review

<!-- fr:journal kind=finding scope=plan id=p1-r21-resolved-2 created=2026-12-31T16:55:30+00:00 phase=1 state=open resolves=p1-r21 tracked_by=https://github.com/derio-net/super-fr/issues/2393 -->
### p1-r21-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2393] · resolves p1-r21: The approval matcher already missed gh pr merge behind nice, uv run --with x fr and python -m fr (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2393.
