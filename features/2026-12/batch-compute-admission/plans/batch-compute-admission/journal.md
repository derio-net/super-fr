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
