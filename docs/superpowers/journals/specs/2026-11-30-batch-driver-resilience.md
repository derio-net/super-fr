<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-batch-driver-resilience

<!-- fr:journal kind=discovery scope=spec id=brief-batch-driver-resilience created=2026-11-30T20:09:28+00:00 input=true -->
### brief-batch-driver-resilience · discovery · Operator brief: batch driver-resilience (super-fr#1835, super-fr#1837)

Batch `driver-resilience` of derio-net/super-fr, 2 issues, one PR, branch
`feat/batch-driver-resilience`. Batch title: Driver restarts on new code and re-runs
cancelled CI.

super-fr#1835 — triage: the host driver keeps stale code after post_merge installs main,
and loops on a newer judgements schema. `post_merge: install.sh --version main` moves the
installed code without moving the version, so the host driver keeps its start-up code
(`drift.plan_self_update` covers only the cloud driver on a release). A newer
`JUDGEMENTS_SCHEMA` on main (15, #1825) then fails every pass with `unsupported schema`,
and the lease cannot be released. Expected: after a post_merge that changed the installed
code (compare the installed package's tree or `fr --identity` before and after) the
driver re-executes itself; or a pass that reads a newer state schema exits with a distinct
code instead of retrying every interval. Releasing the lease should not depend on parsing
the judgements.

super-fr#1837 — triage: re-run a ci-ok that failed only on cancelled jobs once before
handing red CI back. `ci-ok` concludes failure when a needed job was cancelled (timeout,
lost runner); the driver reads that head as red and hands it back. Re-run the run's failed
jobs once per head first (`gh run rerun --failed` on the run that produced the head's
ci-ok, not a new push); only a second failure on the same head is red and handed back; a
real `failure` conclusion is handed back as today.

Delivery rules: draft PR once the spec is committed, with `Closes derio-net/super-fr#1835`
and `Closes derio-net/super-fr#1837`; no member issue as a phase tracking_issue; the wave
driver owns mergeability and CI (no `fr pr settle` loop); never add `approved-fr`.

<!-- fr:journal kind=decision scope=spec id=q1-code-change-detection created=2026-11-30T20:09:28+00:00 decided_by=operator -->
### q1-code-change-detection · decision · Restart trigger: content fingerprint of the installed fr package

Operator chose: hash the installed fr package's files (path + bytes) at driver start and after each post_merge; restart when the version, the package directory or the hash differs (spec R1-R3).

<!-- fr:journal kind=decision scope=spec id=q2-newer-state-schema created=2026-11-30T20:09:28+00:00 decided_by=operator -->
### q2-newer-state-schema · decision · Newer state schema: restart on new code, else stop as a refusal

Operator chose: a distinct NewerStateSchema error; restart when the installed code differs from the running code, else stop the loop as a refusal (exit 2) naming the upgrade (spec R4-R6).

<!-- fr:journal kind=decision scope=spec id=q3-lease-release created=2026-11-30T20:09:28+00:00 decided_by=operator -->
### q3-lease-release · decision · Lease release pushes only the lease removal

Operator chose: release pushes the last-pushed state tree minus lease.yaml as the same compare-and-swap; it carries no new bytes, so no privacy scan and no judgements parse; unpushed local state stays local (spec R7, R8).

<!-- fr:journal kind=decision scope=spec id=q4-rerun-scope created=2026-11-30T20:09:28+00:00 decided_by=operator -->
### q4-rerun-scope · decision · CI re-run scope: batch PRs and collected close-out PRs

Operator chose: every PR head the driver hands back red (batch PRs and collected close-out PRs); queue combination builds keep today's eject (spec R11, R14).

<!-- fr:journal kind=decision scope=spec id=q5-once-per-head created=2026-11-30T20:09:28+00:00 decided_by=operator -->
### q5-once-per-head · decision · Once per head: the forge's run_attempt

Operator chose: re-run only a run at attempt 1; the re-run makes it attempt 2, so the forge records it. No judgements event, no schema bump (spec R12).

<!-- fr:journal kind=decision scope=spec id=q6-verification created=2026-11-30T20:09:28+00:00 decided_by=operator -->
### q6-verification · decision · Verification: CI tests, no gate

Operator chose: every row proven by CI unit/integration tests; no Test Plan row, no tester gate (`strategy: none`, `gate: developer`).

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-11-30T20:09:28+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The lease release pushes to a possibly public state repo without the privacy scan, by construction; the re-run is a new forge write

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-30T20:09:28+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Driver failure classification, restart and fallback paths change: every failure must end in a restart, a refusal or a said hand-back, never a silent loop
