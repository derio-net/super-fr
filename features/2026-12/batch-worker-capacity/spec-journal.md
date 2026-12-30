<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-worker-capacity

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-30T12:33:59+00:00 input=true -->
### brief · discovery · Batch worker-capacity: super-fr#2352, separate active worker capacity from the outstanding PR budget

Batch title: Separate active worker capacity from the outstanding PR budget.
super-fr#2352 "Wave driver: separate active worker capacity from the limit on outstanding batches and PRs".
Wave 40 blocked #2351 at five unmerged batches with one worker working. cap_occupants counts by stage
across the scope, not worker activity, including deferred #2289 outside the selection.
Note: Separate active worker and outstanding work limits, explain both on the board, preserve host
admission and prerequisite holds, and test resumed work and restart. Coordinate the shared dispatch
boundary with #2351.
Rationale: Reproduce the five-batch wave 40 hold in a disposable fixture. Distinguish active sessions,
outstanding batches and host limits, including renewed work, uncertain activity and restarts. Explain each
admission decision in the driver and board. Keep prerequisite proof independent and preserve gates. Never
change live waves to test this. Leave the PR draft; do not approve or merge.
Issue acceptance: with active capacity and outstanding budget available, the sixth independent batch starts
exactly once. Exercise each limit independently, host refusal, unknown activity, a deferred batch,
reactivation/rework and driver restart. Show a dependent batch still waits for its prerequisites. No live
wave mutations in tests. Do not treat unreadable evidence as spare capacity. Keep genuine active work
counted even outside a selection. #2351 and #2189 are related but distinct.

<!-- fr:journal kind=decision scope=spec id=q1-options created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q1-options · decision · --max-inflight keeps its meaning (outstanding, default 4); new --max-workers defaults to it

Question 1. Offered against raising the defaults to 8 and 4, and against giving --max-inflight the worker meaning. Nothing loosens on upgrade. Spec R1.

<!-- fr:journal kind=decision scope=spec id=q2-blocked-holds created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q2-blocked-holds · decision · A worker blocked on the operator's answer holds its worker slot

Question 2. It resumes when answered, with no driver in between. Spec R3.

<!-- fr:journal kind=decision scope=spec id=q3-idle-free created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q3-idle-free · decision · An idle worker frees its slot, delivered or not; unknown or unread keeps it

Question 3. If it resumes it counts again from the next read. Spec R4.

<!-- fr:journal kind=decision scope=spec id=q4-rework-first created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q4-rework-first · decision · A hand-back is sent at once and takes a slot before any new batch

Question 4. The count can pass the limit by the rework; new starts wait. Spec R6.

<!-- fr:journal kind=decision scope=spec id=q5-selection created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q5-selection · decision · The outstanding limit counts only the batches this drive selected

Question 5. The operator chose this over counting the whole scope. A batch outside the selection counts only while its worker is active, against the worker limit. Spec R2, R3.

<!-- fr:journal kind=decision scope=spec id=q6-host-separate created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q6-host-separate · decision · Reserving in the host's capacity ledger stays with super-fr#2189

Question 6. A runner that refuses or fails to start is its own cause, uses no slot and is tried again. Spec R10.

<!-- fr:journal kind=decision scope=spec id=q7-candidate created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### q7-candidate · decision · Verified by a candidate scenario on a disposable scope; no post-merge gate

Question 7. Spec Verification.

<!-- fr:journal kind=decision scope=spec id=light-path created=2026-12-30T12:33:59+00:00 decided_by=operator -->
### light-path · decision · One agentic phase, so the run uses fr-goal-light

The two counts, their evidence, their words and the pages are one rule in one module: no part can be reviewed or shipped alone.
