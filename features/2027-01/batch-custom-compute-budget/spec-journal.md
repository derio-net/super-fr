<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-custom-compute-budget

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-01T21:55:04+00:00 input=true -->
### brief · discovery · The brief: issue derio-net/super-fr#2395 as read with fr triage issue show

S4-H: Declare parallelism for custom workloads and flag sustained CPU use above a host reservation

Part of #1656 (stations and the Router). **Requires S4-G #2366 / PR #2371 landed in the starting revision.** Independent of S4-D and S4-E. Extend the existing host compute budget, not the session count or a second scheduler.

**Why**

During wave 40, #2372 ran two custom Node/Chrome test sweeps concurrently, each using six workers on one 12-CPU host. In a sample the two browser process groups used about 613% CPU together, CPU idle was 0% host-wide and one-minute load was 89. These were active tests, not orphaned browsers. The worker switched to one sweep with at most two workers, retaining coverage. The load figures describe the whole machine, not just this job.

S4-G was not installed at the time. Its automatic pytest/verification handling would not cover these commands. Even `fr hosts run -- node sweep.cjs pages 6` alone would request one CPU while leaving the script's six-worker argument intact. A reservation is cooperative, not an OS quota.

**Outcomes**

1. **Declare custom parallel work before launch.** In agent guidance and fr-managed execution paths, require a real CPU request for custom fan-out (browser sweeps, scripts and custom build/test tools) and make the worker count follow the grant. For example `fr hosts run --cpus 1-6 -- node sweep.cjs pages '{cpus}'`. Support fixed fan-out by requesting its full cost and waiting or refusing when it cannot fit. Cover concurrently launched jobs and nested commands. Do not treat arbitrary positional integers as worker counts or make every serial script interactive. Be explicit about what fr cannot intercept.
2. **Detect sustained overuse.** Compare observed CPU time over an interval across the attributable process tree to its grant, not the number of subprocesses, host load, or one instantaneous spike. Include child browser processes; avoid double charging nested reservations and protect against PID reuse. Use bounded sampling, a documented tolerance and duration, and clear the warning on recovery. Report unknown when reliable attribution or sampling is unavailable, including across container boundaries. Do not infer use by unreserved jobs from unrelated host activity.
3. **Make the mismatch actionable.** Surface one non-spamming warning to the responsible operator/session and in `fr hosts capacity` with safe workload identity, granted versus observed CPUs, duration and a concrete remedy. No raw command/environment leaks. Do not terminate jobs, silently release reservations, bypass admission, or imply hard enforcement. Preserve S4-G accounting, recovery, fairness and CI behavior.

**Acceptance**

- Exercise two concurrent custom sweeps on a synthetic 12-CPU host: granted parallelism fits the host and per-command budgets and reaches the actual worker arguments. Cover fixed, elastic, undeclared and ordinary serial commands. Show the difference between unmanaged and managed execution.
- Detect a one-CPU job whose descendants sustain multi-CPU use, and its recovery; do not flag a brief burst, many idle helpers, unrelated load or nested work twice. Cover unavailable readings, exit and reused identities, and bound sampling overhead.
- Use deterministic fixtures and a small disposable local demonstration. Do not recreate the overload, alter a running wave or run the full suite locally. Document the cooperative boundary and recommended invocation.

<!-- fr:journal kind=decision scope=spec id=q1-helper created=2027-01-01T21:55:04+00:00 decided_by=operator -->
### q1-helper · decision · One small fr helper beside each granted command measures it (operator, round 1 question 1)

Asked first how many would run. Told: usually 1 per feature, about 2 at once on this host, 9 at most, under 1% of one CPU each, memory not measured yet. Measured afterwards: about 40 to 50 MB each. Rejected: fr as the parent of every command; measuring only on demand.

<!-- fr:journal kind=decision scope=spec id=q2-undeclared created=2027-01-01T21:55:04+00:00 decided_by=operator -->
### q2-undeclared · decision · A program fr does not know runs with 1 CPU and fr prints one line on how to declare more (operator, round 1 question 2)

Asked first what a command is and how --cpus is used in practice. Told: everything after `--` with all it starts; `--cpus 1-6` with `{cpus}` where the script takes its count, or `--cpus N`. Rejected: refusing it until --cpus is given; printing nothing.

<!-- fr:journal kind=decision scope=spec id=q3-threshold created=2027-01-01T21:55:04+00:00 decided_by=operator -->
### q3-threshold · decision · Over means a 60 s average above the grant plus 25%, and at least half a CPU above it; clear after 60 s back under (operator, round 1 question 3)

The spec adds that three quarters of the 60 s must be above the limit too, as the issue asks that a brief burst is not flagged: 10 s at 12 CPUs alone would lift the average of a 1-CPU job over it. Rejected: 30 s; 5 minutes.

<!-- fr:journal kind=decision scope=spec id=q4-reach created=2027-01-01T21:55:04+00:00 decided_by=operator -->
### q4-reach · decision · The warning goes to the command's own error output and to fr hosts capacity (operator, round 1 question 4)

Rejected: a message to the wave orchestrator too; fr hosts capacity only.

<!-- fr:journal kind=decision scope=spec id=q5-verification created=2027-01-01T21:55:04+00:00 decided_by=operator -->
### q5-verification · decision · Verified by the candidate walk before the merge, gate developer (operator, round 1 question 5)

Small real processes, a few CPU seconds, a scratch ledger. Nothing is owed after the merge. Rejected: gate tester; CI only.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2027-01-01T21:55:04+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · a failed or partial measure must read as unknown, never as no overuse, and must never touch the command

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2027-01-01T21:55:04+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · the claims are about real process trees, pipes and timing, where a test can pass without proving anything

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2027-01-01T21:55:04+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · a helper reads the environments of processes and prints into logs: no argument, directory or variable may leak

<!-- fr:journal kind=decision scope=spec id=gate-question-rounds-brainstorm created=2027-01-01T21:56:03+00:00 -->
### gate-question-rounds-brainstorm · decision · Operator gate `brainstorm` took two question rounds

Trigger: operator-request. The operator answered questions 1 and 2 of the round with questions of his own (how many helpers run, what a command is and how --cpus is used). The same two questions were put again with the answers.

<!-- fr:journal kind=finding scope=spec id=s1 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The spec says the helper's stderr write can neither block nor fail the command, but gives no way to do it, and the obvious way breaks the command

check: consistency
target: spec
evidence: spec R11, "### The helper"; hosts_run_cmd.py:184-194 (exec keeps fd 2, so the command and the helper share one open file description)
scope: in scope, because R11's promise is new in this change and the spec gives no way to keep it.
The usual non-blocking trick, fcntl O_NONBLOCK on fd 2, changes the open file description the helper shares with the command, so the command's own stderr writes start failing with EAGAIN (Node throws, Python raises BlockingIOError). A write thread that blocks is no better: it keeps a reference to the pipe after "lets go" (dup2 over fd 2), so a caller reading to EOF still hangs. On macOS, /dev/fd/2 duplicates the same description, so reopening does not help there.
Fix: name the mechanism and forbid changing the shared flags. For a regular file, write through fd 2 as it is (it never blocks and keeps the shared offset). For a pipe or tty on Linux, reopen /proc/self/fd/2 with O_NONBLOCK and drop the line on EAGAIN. On macOS, poll(POLLOUT, 0), then make one write of at most PIPE_BUF (512 bytes), under a timer that interrupts it. Each line should be at most 512 bytes, and no write may be in flight when stderr is released.

<!-- fr:journal kind=finding scope=spec id=s2 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The exit watch can attach to a reused pid, fr's wait for the helper has no limit, and a missing watch leaves the caller's pipe held

check: consistency
target: spec
evidence: spec "### The helper" ("Its first act is a fork whose parent ends, and fr waits for that parent"; pidfd_open / kqueue); R7; R11; hosts_run_cmd.py:225-228
scope: in scope, because the start handshake and the exit watch are new in this change.
kqueue descriptors are not inherited across fork, so on macOS the grandchild registers the watch only after fr may already have exec'd. If the command ends fast and its pid is reused first, the helper watches a stranger and holds the caller's stderr until that stranger ends. fr also waits without limit for an intermediate that first has to start Python and import fr (slow on a loaded host), and a failed watch (kernel older than 5.3, seccomp, gVisor) leaves the helper holding stderr for as long as the reservation lives.
Fix: fr reads its own (pid, start time) and passes both to the helper. The watch is registered (or, on Linux, a pidfd opened in fr and inherited) and the start time checked again before the helper reports ready on a pipe. fr waits for that ready signal with a limit (say 2 s) and otherwise execs anyway. A helper without a confirmed watch points stderr at /dev/null before it reports ready. Also state the execve-failure path: the grant is freed (hosts_run_cmd.py:230-234), so the helper ends without a word.

<!-- fr:journal kind=finding scope=spec id=s3 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · The helper's end rule leaks helpers when a lock file is missing, and its lock probe briefly holds S4-G's lock

check: codebase
target: spec
evidence: spec "It ends when its reservation is no longer in compute.json, or when the lock is free and no process of the reservation is left"; R5 "holds neither the lock"; alive.py:48-66 (the only lock test is a flock probe); host_compute.py:348-366 (_unlink_free), 418-429 (_sweep), 551-564 (_round maybe_ended); store.py:109-114 (an absent compute.json reads as empty)
scope: in scope, because the helper's lifetime is new here and the spec claims S4-G's freeing is untouched.
Whether the lock is free can only be learned with a LOCK_EX|LOCK_NB probe. While the helper holds that probe, a concurrent S4-G round sees the lock "held": a waiter waits another round and _sweep cannot unlink the file. A hold whose lock file is missing (S4-G keeps it `unknown`, a case host-compute.sh creates on purpose) never reads as "lock free", so its helper (40-50 MB) lives until someone releases the hold by hand. An unreadable compute.json (a newer fr) has no rule at all.
Fix: the helper never touches the lock. It ends when the hold is gone from compute.json, or when the command's pid has ended and two readings in a row show nothing of its tree or id, whatever the lock says. An unreadable compute.json makes the state `unknown` and ends the helper once its tree is gone. Also state that the helper's argv never contains `FR_COMPUTE_HOLD=`: alive.py:28 parses it out of ps's command column, which would keep the reservation alive for ever.

<!-- fr:journal kind=finding scope=spec id=s4 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Two rules of R6 conflict across exec and count an independent inner reservation twice

check: consistency
target: spec
evidence: spec R6 ("A process once seen to belong stays so when its parent ends" vs "One that carries only other reservations, and everything below it, does not belong"); R7 identity is (pid, start) and survives exec; host_compute.py:590-600 (the id is set only at exec)
scope: in scope, because the membership rules are new here.
Say command A runs `env -u FR_COMPUTE_HOLD fr hosts run -- x`. That fr process waits in the queue as a process of A's tree with no id, so it is seen to belong. It then execs with B's id (a top-level hold with its own helper). By "once seen, stays so" it and all below it stay in A, so B's work is measured twice. That is the "nested twice" case the brief rules out.
Fix: judge the ids a process carries on every reading, and let them win over "once seen". A process that now carries only other reservations leaves the tree with everything below it. "Stays so" covers only the loss of a parent.

<!-- fr:journal kind=finding scope=spec id=s5 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · A process first seen late counts with all its past CPU time, and the first interval is not defined, which breaks "never too high"

check: consistency
target: spec
evidence: spec "### What is read, and who belongs" ("A process that is new in the tree counts with all its CPU time, since it started after the last reading"; "The first reading of the command's own process is the base line"); R14 ("too low, never too high")
scope: in scope, because the arithmetic is new here.
"New in the tree" does not mean "started after the last reading". Examples: a process whose environ could not be read at one reading and could at the next, a process that joined late, or anything below the command at the first reading. Each adds CPU time used before the interval, so the measure can be too high, against R14. The first interval has no start: either children's first 10 s are lost or they are divided by an undefined time.
Fix: take reading 0 when the helper starts (the pid is still fr) as the base line. A new process counts its whole CPU time only when its start time is after the previous reading; otherwise that reading is its base line. Prove this with made-up readings.

<!-- fr:journal kind=finding scope=spec id=s6 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · CPU time of processes that end between two readings is lost, so short-lived build and test workers read as near zero

check: codebase
target: spec
evidence: spec cpu_time.py (Linux /proc/<pid>/stat; macOS `ps ... time=`); R14 accepts the loss; brief Outcome 1 names "custom build/test tools" and "child browser processes"
scope: in scope, because the chosen measure is worse than it needs to be for the workloads the brief names. Unsure whether the operator accepts the loss; tagged in.
A build that runs compilers for 1-5 s each, or a test runner that starts a browser per file, finishes most processes inside one 10-s interval, so a `-j16` build under a 1-CPU grant may never be flagged. Both platforms keep this time: Linux /proc/<pid>/stat fields 16-17 (cutime, cstime) hold the CPU of children their parent reaped, and macOS `ps -S` adds exited children to their parent.
Fix: count each belonging process's own time plus its reaped children's time. From a parent's growth in children's time, subtract the CPU last seen of children that have gone, so nothing counts twice. R14's limit then narrows to orphans that init reaps.

<!-- fr:journal kind=finding scope=spec id=s7 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · On Linux, sandboxed browser processes can have /proc entries owned by root, and S4-G's uid filter would silently drop them

check: codebase
target: spec
evidence: spec R6 ("browser processes included"); alive.py:104 (`os.stat(proc / name).st_uid != uid` skips); proc(5): a non-dumpable process's /proc/<pid> files are owned by root
scope: in scope, because R6 promises browser processes and the reader is new. Unsure whether every Chromium build sets its renderers non-dumpable; tagged in.
Sandboxed Chromium renderers can be non-dumpable. Their stat stays readable but their directory is owned by root, so a reader copied from read_linux drops every renderer without a word and the measure reads low. Belonging by parent needs every process's stat in any case.
Fix: read /proc/<pid>/stat for all processes, and decide the user by the Uid line of /proc/<pid>/status or by tree membership, never by the directory's owner. Processes whose environ cannot be read belong by their parent. Add a made-up /proc tree test with a root-owned child.

<!-- fr:journal kind=finding scope=spec id=s8 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · Container work that was not declared with --container reads as `within`, not `unknown`

check: consistency
target: spec
evidence: spec R9 ("never 'no overuse'" ... "the command works in a container or started one that reserved with --container"); hosts_run_cmd.py:93-107 (container only from the flag); parallel.py:135-176 (`Word.isolated`, from `fr isolation exec`); brief Outcome 2 "Report unknown ... including across container boundaries"
scope: in scope, because the brief's unknown-across-containers outcome is this change's to meet.
`fr hosts run -- fr isolation exec -- pytest -n 8` in devcontainer mode, or any command that runs docker/podman/nerdctl without `--container`, does its work in the container. The helper sees only the client process on the host and reports `within`, which is the "no overuse" R9 forbids.
Fix: report `unknown` ("works in a container") when `command_word(...).isolated` is set and the isolation target is a devcontainer, and when a known container client (docker, podman, nerdctl, finch, lima/colima shells) is in the tree. Add the case to overuse-unknown.

<!-- fr:journal kind=finding scope=spec id=s9 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · A command nested in an in-process claim (the walk or the repo's pytest) is never measured, though R12 says it is measured in the outer one

check: consistency
target: spec
evidence: spec R5 (a helper only for holds on the host's own budget), R6 ("measured in the outer one"), R12 ("names the outer one it is measured in"), R14; walk.py:454, 612 (the walk's grant variables go into every step); tests/conftest.py:1110-1122
scope: in scope, because which holds get a helper is decided by this change.
The walk and this repo's pytest claim in-process and have no helper. Every `fr hosts run` inside a walk scenario is nested in the walk's hold, so it gets no helper either. A consumer's browser sweep run as a walk scenario (the case that started this issue) is measured by nobody, and R12 would point at an outer hold that measures nothing.
Fix: give a nested hold its own helper when no hold above it has one, which counts nothing twice. Otherwise R12 says "not measured: <outer> is not measured" and R14 names the case.

<!-- fr:journal kind=finding scope=spec id=s10 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · R8's clearing rule differs from decision q3-threshold ("clear after 60 s back under")

check: decisions
target: spec
evidence: journal q3-threshold ("clear after 60 s back under"); spec R8 ("no longer over when the average of the last 60 seconds is back at or under the limit")
scope: in scope, because the spec departs from a recorded operator decision.
A rolling average falls under the limit well before use has been under it for 60 s. For a 1-CPU grant (limit 1.5) at 4 CPUs that drops to 0, the average clears after 37.5 s. Near the limit it can flip back and forth, because "over" needs 75% of the time above the limit while clearing needs only the average.
Fix: clear only when use has been at or under the limit for the last 60 s, as decided (every reading in the window at or under it, or at least the same 75% share). Otherwise record the operator's approval of the average as a decision.

<!-- fr:journal kind=finding scope=spec id=s11 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · When the "use ended" line is written, and what happens to a state that is over, are not defined for repeat overuse and for unknown

check: consistency
target: spec
evidence: spec R9 ("After a failed reading or a long gap the 60 seconds start again"), R10 (one warning, one "ended" line, 10-minute repeat)
scope: in scope, because the rules for these lines are new here.
Two cases are open. If a second overuse within 10 minutes gets no warning, the spec does not say whether its ending gets a line. If a state that is over turns `unknown` after a failed reading or a long gap, the spec does not say whether that writes the "ended" line, whether the 60 s restart shows `unknown` or `measuring`, or whether returning to over counts as a new warning. The brief asks for a warning that does not spam, so each line must be defined.
Fix: write "ended" only for a warning that was written. `unknown` writes nothing and keeps the episode open. After a restart the state is `unknown` with its reason until 60 s of readings exist. The 10-minute timer runs from the last warning written. Prove all of it with made-up readings.

<!-- fr:journal kind=finding scope=spec id=s12 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · FR_COMPUTE_OVERUSE_SECONDS is a variable the helper's environment does not have, `fr hosts capacity` cannot know the shortened times, and the 1/20 rule conflicts with "a sixth apart"

check: consistency
target: spec
evidence: spec "its environment has no FR_COMPUTE_*", "FR_COMPUTE_OVERUSE_SECONDS ... Readings are then a sixth of it apart ... The times of R9 shrink with it"; R5 (at most one twentieth of its time on readings); alive.py:87-89 (FR_COMPUTE_* stripped)
scope: in scope, because the variable and its effects are new here.
The helper cannot read the variable from its own environment, so fr must pass it. `fr hosts capacity` is another process and applies R9's 45 s and 60 s unless the use file says otherwise. At 6 s, readings 1 s apart break R5's 1/20 rule whenever a macOS `ps -E` takes more than 50 ms, and the gaps then cross the shortened 6 s limit.
Fix: fr passes the window to the helper as an argument. The use file records its window, interval and limits, and capacity judges staleness from those. State that the 1/20 rule wins, and that the R9 times scale with the interval actually used.

<!-- fr:journal kind=finding scope=spec id=s13 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · R1 says an undeclared program "still runs at once on 1 CPU", but it waits when no CPU is free

check: codebase
target: spec
evidence: spec R1; design shape ("granted 1 when one is free"); parallel.py:338 (an unknown program without {cpus} is not lowerable); hosts_run_cmd.py:93-107; S4-G R5 ("gets exactly N or waits")
scope: in scope, because R1 is new text and contradicts both the design shape and S4-G.
An unknown program asks 1 CPU that fr cannot lower, so under a full budget it waits like any other request. R1's "at once" promises something S4-G does not give, and a test written from it would be wrong.
Fix: "still runs on 1 CPU, waiting for one as before, with no question and no refusal".

<!-- fr:journal kind=finding scope=spec id=s14 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · The verification depends on real CPU availability, skips the overhead bound and helper cleanup, and two checks cannot prove what they claim as written

check: consistency
target: spec
evidence: spec Verification overuse-measured, overuse-unknown, overuse-warned; brief Acceptance ("bound sampling overhead", "Use deterministic fixtures"); R5, R11; .github/workflows/ci.yml (ubuntu-latest runners)
scope: in scope, because these rows are this change's proof.
Load: the flagged job's grandchildren must sustain more than 1.5 CPUs while, beside them, a job with a short peak and an unreserved busy process also run. On a 3-4 vCPU runner or a loaded operator host they get less, and the row fails or passes by chance.
Missing checks: no row proves R5's overhead bound or that a helper ends once its hold ends (a leaked helper is the likeliest bug).
Pipe check: "reads a piped command to its end while a process it left behind still runs" proves nothing unless the left-behind process has closed or redirected its own stdio, since otherwise it holds the pipe itself.
Dead helper: "ends a helper and reads the state again" shows `unknown` only after 45 s of staleness.
Fix: run the overuse job alone and size it from os.cpu_count(). Assert the reported use against the workers' own CPU time, with the thresholds proven on made-up readings. Add a made-up-clock test of the 1/20 rule and a scenario check that no helper process is left. Make the left-behind process drop stdio. Let the helper hold a flock on its use file so a dead helper reads `unknown` at once.

<!-- fr:journal kind=finding scope=spec id=s15 created=2027-01-01T22:10:14+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · The design shape leaves out the scenario registry and the test-isolation fixture the change must touch

check: consistency
target: spec
evidence: spec "## Design shape"; tests/integration/test_scenarios.py:418-586 (test_every_scenario_script_has_a_test_here requires every tests/scenarios/*.sh to be registered), :1351 (test_host_compute); tests/conftest.py:854-870 (_host_capacity_off_the_operators_machine deletes FR_COMPUTE_HOLD, FR_COMPUTE_WAIT and TOOL_VARIABLES)
scope: in scope, because adding host-overuse.sh fails CI until it is registered.
A new scenario needs its set entry and test function in test_scenarios.py. The autouse fixture should also delete FR_COMPUTE_OVERUSE_SECONDS, so an operator's shell cannot change test results.
Fix: add `~ tests/integration/test_scenarios.py` and `~ tests/conftest.py` to the shape, and say both in the Design.

<!-- fr:journal kind=finding scope=spec id=s16 created=2027-01-01T22:10:14+00:00 state=open review_scope=out -->
### s16 · finding [open] (reviewer: out of scope) · S4-G's macOS reader finds FR_COMPUTE_HOLD= in command arguments too, and the new reader would copy that

check: codebase
target: spec
evidence: alive.py:28 (`(?:^|\s)FR_COMPUTE_HOLD=(\S*)` over ps's command column, which is argv plus environment)
scope: out of scope, because this existed before the change; S4-G's parser has it today.
A process whose arguments contain `FR_COMPUTE_HOLD=cpu-…` (for example `sh -c 'FR_COMPUTE_HOLD=… cmd'`) reads as a carrier of that id. S4-G then keeps the reservation alive, and the new reader would count it in the tree. Fix it in S4-G's parser: read only the environment part that `-E` appends, for example by checking the argument count with `ps -o args=`.

<!-- fr:journal kind=review scope=spec id=spec-review created=2027-01-01T22:10:14+00:00 -->
### spec-review · review · independent spec review: 16 findings

verified:
- packages/fr/src/fr/capacity/parallel.py:328 — asked(argv, env, cpus); :338 an unknown program asks 1, lowerable only with {cpus}
- packages/fr/src/fr/capacity/parallel.py:135,172 — command_word and Word.wrapped (the command behind another fr hosts run), which undeclared() can use
- packages/fr/src/fr/capacity/parallel.py:398 — fit() fills {cpus} and hands the inner command behind fr hosts run its own line
- packages/fr/src/fr/commands/hosts_run_cmd.py:225-228 — the grant line, then become()/execve; the place to start the helper
- packages/fr/src/fr/commands/hosts_run_cmd.py:184-199 — become() resets signals and execs; an exec failure goes to _cannot_start
- packages/fr/src/fr/commands/hosts_run_cmd.py:93-107 — _ask: container only from --container
- packages/fr/src/fr/capacity/alive.py:25,28,48,92,119,131 — HOLD_VARIABLE, _CARRIED, lock_state (flock probe), read_linux (st_uid filter at :104), read_processes, judge
- packages/fr/src/fr/capacity/host_compute.py:418-429 — _sweep removes only *.lock, so an older fr ignores <id>.use.json (R13 holds)
- packages/fr/src/fr/capacity/host_compute.py:590-600 — FR_COMPUTE_HOLD chain and FR_COMPUTE_CPUS set at grant
- packages/fr/src/fr/capacity/store.py:109-114,139-142 — compute.json is replaced atomically with mode 0600; an absent file reads as empty
- packages/fr/src/fr/capacity/host.py:51 — run_bounded, the bounded runner in the C locale
- packages/fr/src/fr/capacity/model.py:118,135,150 — Hold, granted_at, ComputeLedger version 1 (unchanged)
- packages/fr/src/fr/commands/hosts_compute_cmd.py:61,103,146 — text()/_hold()/data(); "inside <parent>" already printed; --json holds gain `use`
- packages/fr/src/fr/harness/long_commands.py:44,96 — RESERVE is shared by every harness's rule
- packages/fr/src/fr/run/ci_evidence.py:457,461-493 — FAST_TIER_PLACEHOLDER "base"; every other placeholder is refused today
- packages/fr/src/fr/run/brief.py:801,844 — tests_brief; template.format(base=base) would raise on {cpus}, so the spec is right that brief.py must change
- packages/fr/src/fr/run/brief.py:69 — cli steps substitute only {{ … }}, so {cpus} reaches fr hosts run as claimed
- packages/fr/src/fr/verification/walk.py:454,612 — the walk claims in-process and passes its grant to its steps
- tests/conftest.py:854-870,1110-1122 — the isolation fixture and the repo's in-process pytest claim
- tests/scenarios/host-compute.sh, tests/scenarios/fixtures/host-compute.py — the S4-G pattern the new scenario follows
- packages/fr/src/fr/run/evidence/suite_end.py:40-58 — helper lines match no mark, so the deliver tests= gate is unaffected
- docs/host-capacity.md:277 — currently says {cpus} cannot stand in fast_tier; R14 must update it
- journal decisions q1-helper, q2-undeclared, q4-reach, q5-verification — honoured (strategy candidate, gate developer)

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2027-01-01T22:10:14+00:00 lens=simplicity step=spec-review -->
### lens-simplicity-1 · lens · a second process per command with its own start, file and end: each rule has to earn its place

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2027-01-01T22:10:14+00:00 lens=docs-accuracy step=spec-review -->
### lens-docs-accuracy-1 · lens · the operator page carries R14, which has no acceptance row

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The spec says the helper's stderr write can neither block nor fail the command, but gives no way to do it, and the obvious way breaks the command

R11 and "The helper": the flags of the shared stderr are never changed; one write of at most 512 bytes after poll, under a timer, in one thread; a line that cannot be written is dropped.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The exit watch can attach to a reused pid, fr's wait for the helper has no limit, and a missing watch leaves the caller's pipe held

A handshake: the helper registers for the end of the pid while fr still is that pid, then writes one byte; fr waits at most 5 s; a helper that cannot register ends. The exec failure path is stated.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: The helper's end rule leaks helpers when a lock file is missing, and its lock probe briefly holds S4-G's lock

R5, R11: the helper never opens the reservation's lock; it ends when the hold is gone or two readings show nothing of it. A missing lock file and an unreadable compute.json are covered, and its arguments carry no id variable.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Two rules of R6 conflict across exec and count an independent inner reservation twice

R6: the ids a process carries are read each time and win over "belonged before".

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: A process first seen late counts with all its past CPU time, and the first interval is not defined, which breaks "never too high"

R7: the first reading is the base line; a new process counts whole only when it started after the last reading.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: CPU time of processes that end between two readings is lost, so short-lived build and test workers read as near zero

R7: on Linux collected children count, less what was last seen of those gone. ps -S on macOS 27 did not include them (1.6 s used, 0.03 s shown), so R14 names that limit.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: On Linux, sandboxed browser processes can have /proc entries owned by root, and S4-G's uid filter would silently drop them

R6 and the reader: processes of every user are read, and one with an unreadable environment belongs by its parent.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: Container work that was not declared with --container reads as `within`, not `unknown`

R9: a client of a container runtime in the tree makes the use unknown, which also covers fr isolation exec in a devcontainer.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: A command nested in an in-process claim (the walk or the repo's pytest) is never measured, though R12 says it is measured in the outer one

R5: a hold gets a helper unless a reservation around it is measured already, so one inside the walk or this repo's pytest is measured.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: R8's clearing rule differs from decision q3-threshold ("clear after 60 s back under")

R8: over ends after 60 seconds without a break at or under the limit, as the operator decided.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: When the "use ended" line is written, and what happens to a state that is over, are not defined for repeat overuse and for unknown

R9 and R10 define the end line, a suppressed repeat and unknown in between.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: FR_COMPUTE_OVERUSE_SECONDS is a variable the helper's environment does not have, `fr hosts capacity` cannot know the shortened times, and the 1/20 rule conflicts with "a sixth apart"

fr hosts run reads the variable and gives it to the helper; the use file records window and interval; the rule of one twentieth wins.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: R1 says an undeclared program "still runs at once on 1 CPU", but it waits when no CPU is free

R1: waits for its CPU like any other.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: The verification depends on real CPU availability, skips the overhead bound and helper cleanup, and two checks cannot prove what they claim as written

The rows were rewritten: one job at a time, the use compared with the workers' own CPU time, no helper left, a killed helper read at once by its own lock, the left process closes its input and output, and the overhead rule proven with a made-up clock.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2027-01-01T22:10:14+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: The design shape leaves out the scenario registry and the test-isolation fixture the change must touch

Both files are in the design shape.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2027-01-01T22:10:14+00:00 state=open resolves=s16 out_of_scope=true -->
### s16-resolved · finding [out-of-scope] · resolves s16: S4-G's macOS reader finds FR_COMPUTE_HOLD= in command arguments too, and the new reader would copy that

True and older than this change: S4-G reads the variable in arguments as well. The helper itself never has it in its arguments. To be filed as an issue of its own.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2027-01-01T22:10:53+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  custom-work-briefed: none
  custom-work-declared: developer
  overuse-measured: developer
  overuse-shown: developer
  overuse-unknown: developer
  overuse-warned: developer
row_kinds:
  custom-work-briefed: none
  custom-work-declared: candidate
  overuse-measured: candidate
  overuse-shown: candidate
  overuse-unknown: candidate
  overuse-warned: candidate
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2027-01-batch-custom-compute-budget--custom-compute-budget-p2 created=2027-01-01T22:13:40+00:00 -->
### phase-split-2027-01-batch-custom-compute-budget--custom-compute-budget-p2 · decision · ask: measuring a running command and warning about it is an ask of its own (R5-R14), apart from declaring workers before the start

The issue names them as separate outcomes, and the helper process needs a review of its own.

<!-- fr:journal kind=finding scope=spec id=s16-resolved-2 created=2027-01-02T07:56:52+00:00 state=open resolves=s16 tracked_by=https://github.com/derio-net/super-fr/issues/2415 -->
### s16-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2415] · resolves s16: S4-G's macOS reader finds FR_COMPUTE_HOLD= in command arguments too, and the new reader would copy that

Filed at deliver as https://github.com/derio-net/super-fr/issues/2415.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2027-01-02T08:43:35+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: every requirement is proven by CI and the candidate walk before the merge; none needs a released build.

Reason: the step declares nothing to walk (recorded at deliver, R10)
