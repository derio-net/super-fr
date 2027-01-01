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
