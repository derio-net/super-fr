<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-compute-admission

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-31T07:17:41+00:00 input=true -->
### brief · discovery · S4-G: Host-wide compute admission for tests, builds and other resource-intensive commands (#2366)

Batch `compute-admission` of derio-net/super-fr: 1 issue, delivered as one pull request.
Batch note: one wave 40 run for #2366, native child of #1656. S4-C (#2187) is landed; extend
the existing HostCapacity service with separate weighted compute reservations and actual local
test and build integration. No dependency on S4-D, S4-E or #2352. Keep remote CI #2354 and
driver policy out of scope. Use disposable fixtures, not a live wave. Leave the PR draft; do
not approve or merge.

Issue #2366, as written:

Part of #1656 (stations and the Router). Needs S4-C #2187 (landed). Independently deliverable: do not wait for the Local Router #2188 or wave-driver integration #2189. One feature, separate from the active worker and outstanding PR limits in #2352 and the hosted CI work in #2354.

**Outcome.** Simultaneous local runs share a bounded compute budget across sessions, worktrees, drivers and repositories on the same host. An admitted session does not get to allocate the entire machine each time it runs a heavy command.

**Observed in wave 40.** On a 12-CPU host, #2351 launched eight pytest workers across 272 test targets while the #2322/#2325 batch ran four workers and #2307 ran additional verification. CPU was 97% busy, load above the admission threshold, memory 50% available. The session ledger reported zero reservations. Counting sessions alone cannot bound work started inside them.

- Extend the existing `HostCapacity` service and shared ledger, not a separate per-repository semaphore. Account for short-lived weighted compute reservations separately from long-lived agent slots. Work must be able to request compute even before Router/session reservation adoption. Define the host budget, defaults and overrides, headroom and container constraints. Preserve existing session admission, identity and recovery guarantees.
- Provide an actual command execution path and integrate it into local fr-run verification, including parallel pytest and build workloads. Negotiate worker counts against the remaining budget (including explicit counts and auto-parallelism); never multiply an allocation through nested invocations. Explain how repos opt in and what is not covered, including unmanaged commands. No requirement for GitHub Actions runners to coordinate through a developer host.
- When the budget is exhausted, queue fairly and report why. Prevent starvation or indefinite waits for oversized requests. Release compute when the workload finishes, fails or is cancelled, without ending its agent session. Recover abandoned reservations safely after crashes and restarts; a dead launcher with live workers, a reused PID or uncertain ownership must not create free capacity. Do not kill unrelated jobs.
- Show total, reserved and available compute, holders, requested and granted weights, waiters and reasons in `fr hosts capacity` and structured output. Distinguish compute pressure from a session limit, host load, driver policy or outstanding PRs.

**Acceptance.** Exercise simultaneous callers from different worktrees and repos, including the 8 + 4 + additional work example under a controlled budget. Verify the total granted never exceeds it, actual commands respect their grants, and waiting work progresses when capacity frees. Cover explicit and automatic parallelism, a non-pytest build, nested commands, races for the last unit, oversized requests, failure, cancellation, crash with surviving children and restart. Demonstrate compatibility with the deployed S4-C ledger, with and without a reserved session. Use disposable fixtures, not a production wave. No lost test coverage or weakened verification gates.

<!-- fr:journal kind=decision scope=spec id=q1-budget created=2026-12-31T07:17:41+00:00 decided_by=operator -->
### q1-budget · decision · Default CPU budget: three quarters of the host's CPUs (operator, round 1 question 1)

9 of 12 here, leaving 3 for agents, editors and the container VM. Rejected: half, as session slots; all but one.

<!-- fr:journal kind=decision scope=spec id=q2-share created=2026-12-31T07:17:41+00:00 decided_by=operator -->
### q2-share · decision · One command gets at most half the budget, rounded up (operator, round 1 question 2)

5 of 9 here, also when the host is otherwise idle. Rejected: the whole budget; the whole budget when nobody else holds or waits.

<!-- fr:journal kind=decision scope=spec id=q3-adoption created=2026-12-31T07:17:41+00:00 decided_by=operator -->
### q3-adoption · decision · The verification walk and super-fr's own parallel pytest reserve by themselves; briefs tell agents to use the command (operator, round 1 question 3)

Another repo opts in by putting the command in its own fast_tier. CI is untouched. Rejected: the walk and briefs only; the command only.

<!-- fr:journal kind=decision scope=spec id=q4-pressure created=2026-12-31T07:17:41+00:00 decided_by=operator -->
### q4-pressure · decision · Low memory holds a new command back while another managed one runs; load never does (operator, round 1 question 4)

Managed work raises the load itself. The memory floor is the session ledger's 15%. Rejected: neither; both.

<!-- fr:journal kind=decision scope=spec id=q5-ledger created=2026-12-31T07:17:41+00:00 decided_by=operator -->
### q5-ledger · decision · CPU reservations are in compute.json beside capacity.json, under the same lock and service (operator, round 1 question 5)

The session ledger's model is closed, so an older fr on the host would refuse new keys. Rejected: version 2 of capacity.json.

<!-- fr:journal kind=decision scope=spec id=q6-verification created=2026-12-31T07:17:41+00:00 decided_by=operator -->
### q6-verification · decision · Verified by the candidate walk before the merge, gate developer (operator, round 1 question 6)

Real processes, a scratch ledger and a small fixed budget. Nothing is owed after the merge. Rejected: gate tester.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-31T07:17:41+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · a wrong answer about a crashed or unreadable reservation either frees CPUs that are in use or blocks the host

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-31T07:17:41+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · the claims are about races, signals and surviving processes, where a test can pass without proving anything
