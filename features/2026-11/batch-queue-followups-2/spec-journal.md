<!-- fr:journal-schema=5 -->
# Journal: 2026-11-30-queue-followups-2

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-11-30T22:30:59+00:00 input=true -->
### brief · discovery · Batch queue-followups-2: super-fr#1772, #1785, #1739, #1742

Batch title: Wave queue follow-ups: the clone is the default checkout, a proven merge ref is not re-tested, case-blind overlap, import takes the drive lock.
#1772 triage drive: a single-repo driver without --checkout holds every batch PR as 'approved, not delivered: no clone'. checkout_map stores None for the defaulted clone; cursor_at reads None as no clone. Also: queue-land says 'the forge did not mark #N merged' on every landing while GitHub catches up; a repo with queue: and no release: sits in 'releasing ... hold drained' and the Need appears only after release_wait_hours.
#1785 wave queue: a lone entry whose combination's tree equals its green PR merge ref is re-tested anyway (one CI cycle per landing). Proposal: trust the green merge ref when parents and tree match; guardrails: compare trees, same required checks, fall back on doubt.
#1739 wave_overlap.py:75 compares repo_name exactly, the #1695 case bug in a sibling module.
#1742 a targeted fr triage state import writes the state directory under a running driver with no drive.lock check (triage_state_cmd.py import).
Delivery: branch feat/batch-queue-followups-2, one draft PR closing all four; the wave driver owns mergeability and CI.

<!-- fr:journal kind=decision scope=spec id=q1-default-checkout created=2026-11-30T22:30:59+00:00 decided_by=operator -->
### q1-default-checkout · decision · #1772: resolve the default clone at startup

Operator chose: build_driver resolves the defaulted clone to the git toplevel once; the map never holds None; outside a clone drive refuses at startup naming --checkout.

<!-- fr:journal kind=decision scope=spec id=q2-1772-extras created=2026-11-30T22:30:59+00:00 decided_by=operator -->
### q2-1772-extras · decision · #1772 extras: fix both here

Operator chose to fix both smaller items in this batch: the landing read-back false alarm and the unstated queue.release stuck hold.

<!-- fr:journal kind=decision scope=spec id=q3-merge-ref-scope created=2026-11-30T22:30:59+00:00 decided_by=operator -->
### q3-merge-ref-scope · decision · #1785: merge-ref witness only

Operator chose proposal 1 only: trust a lone first entry whose merge ref (base, head) has the same tree and whose head's gate checks are green against that base. No merge-ref landing, no tree cache.

<!-- fr:journal kind=decision scope=spec id=q4-trust-record created=2026-11-30T22:30:59+00:00 decided_by=operator -->
### q4-trust-record · decision · #1785: record a queue_trusted event (judgements schema 16)

Operator chose a new queue event over a drive-log line only, accepting the judgements schema bump.

<!-- fr:journal kind=decision scope=spec id=q5-import-lock created=2026-11-30T22:30:59+00:00 decided_by=operator -->
### q5-import-lock · decision · #1742: shared pass lock

Operator chose a scope state-write lock held by each writing driver pass and taken by import (waiting with a timeout), so the drift remedy still works with the driver running.

<!-- fr:journal kind=decision scope=spec id=q6-verification created=2026-11-30T22:30:59+00:00 decided_by=operator -->
### q6-verification · decision · Verification: CI tests, no gate

Operator chose strategy none (CI unit/integration tests prove each fix), no Test Plan rows, no post-merge gate.

<!-- fr:journal kind=decision scope=spec id=d-release-unstated created=2026-11-30T22:30:59+00:00 decided_by=operator -->
### d-release-unstated · decision · #1772(b): unstated release gets an immediate Need and a check line

From the issue's two options (default release none, or warn when release is unstated) the spec keeps the workflow behaviour for an unstated release (super-fr and others rely on it) and makes the omission visible at once: an immediate releasing Need and a fr triage check line. Facts schema 23 carries null.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-11-30T22:41:33+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R8's base_sha guard does not witness which base the PR's CI tested (stale merge-ref proof)

base_sha is the PR's base as it is NOW (real_ghrestclient._pr_base_sha). After main moves and GitHub recomputes the merge ref, every guard holds for an untested tree; push/pull_request_target runs also carry a base_sha. Needs run_event pull_request plus a witness that main read the parent when the run was created, else fall back.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-11-30T22:41:33+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R12's lock around run_pass misses the pass's other state writes, and import writes before it takes the lock

take_lease (fetch_now) and save_pass (mark_pass, push_now) write state outside run_pass; import_command's resolve_state_dir(sync) fetches before and pushes after any lock. Lock the whole one_pass; import resolves unsynced, then lock, sync, import, push.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-11-30T22:41:33+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · A pass that finds the lock held is undefined; FileLockError conflates contention with unenforced locks; key on resolved path

run_pass has no skip path; --once, drive pass and batch merge exit codes unspecified. exclusive_file_lock raises FileLockError for 'locked' and for an unenforced lock (refuse at once). Key sha256(target.resolve()). post_merge can exhaust a 10-minute wait.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-11-30T22:41:33+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · R10 and §D disagree on when 16 is stamped, and neither matches the writer

batch._rewrite stamps JUDGEMENTS_SCHEMA on every write; earlier bumps followed that. Pick one rule and list the model changes (JUDGEMENTS_SCHEMA Literal, Judgements.schema_ Literal, stamp comment).

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-11-30T22:41:33+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R1 silently changes more readers than listed, including the forge-policy source

policy() moves from remote_policy to local_policy(path); close_gate_trackers gains a root; _scope_clone, _reader, triage_drive_loose also read path_of. List them, state the new behaviour, test the policy source.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-11-30T22:41:33+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · R2's startup refusal contradicts plan-mode leniency and is unscoped

As written it refuses batch drive/merge without --yes and a scope with no batches outside a clone, all of which work today. Scope it (--yes and a batch of the repo driven) or state the reversal, and test it.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-11-30T22:41:33+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The queue_trusted write happens inside the snapshot read, which also runs in plan mode

read_slots runs during the snapshot build with or without --yes; say the write is --yes only and after the read. read_slots lives in queue_exec.py; wave_driver_queue.py supplies the callback (fix the Design shape).

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-11-30T22:41:33+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · Early landing makes main's push miss the landed CI lane

The combination is still pushed to fr-queue/**; landing before that run passes means main's push runs the full lane here. Wall clock falls, CI minutes do not; state the trade-off.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-11-30T22:41:33+00:00 -->
### spec-review · review · independent spec review: 8 findings, all in scope, all fixed in the spec

Reviewer verified every named file/helper (file:line list in its return); decisions q1-q6 and d-release-unstated match the spec. Findings s1-s8 fixed in the spec revision.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-11-30T22:41:33+00:00 lens=security step=spec-review -->
### lens-security-1 · lens · R8/R9 trust CI evidence from another commit to land code on main

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-30T22:41:33+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · New fallbacks (merge-ref read, held or unenforced lock, read-back retries) each need a defined outcome and exit code

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-11-30T22:41:33+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · The lock, the proof's guards and the schema stamp need negative and race tests

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-11-30T22:41:33+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R8's base_sha guard does not witness which base the PR's CI tested (stale merge-ref proof)

R8 split into R8a-R8d: main == parent now; T from the queue's own queue_land/queue_open events; merge ref parents and tree; every gate check a pull_request Actions run created at or after T (re-runs keep created_at). commit_checks gains run_created_at. §D explains why base_sha is not used.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-11-30T22:41:33+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R12's lock around run_pass misses the pass's other state writes, and import writes before it takes the lock

R12/§F: one_pass holds the lock across lease, run_pass and save_pass (host loop, drive pass, batch merge); import resolves with sync=False, then takes the lock and syncs, imports and pushes inside it.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-11-30T22:41:33+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: A pass that finds the lock held is undefined; FileLockError conflates contention with unenforced locks; key on resolved path

R13/§F: a pass waits up to 600 s, then TransientPassFailure('state-lock'); unenforced lock -> refusal at once (DriverRefusal / exit 2); import --wait (default 600); keyed on sha256(target.resolve()); lock order stated; post_merge hold noted.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-11-30T22:41:33+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: R10 and §D disagree on when 16 is stamped, and neither matches the writer

R10/§D: every engine write stamps 16 as for earlier bumps; JUDGEMENTS_SCHEMA Literal[16], READS and Judgements.schema_ gain 16, stamp comment updated.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-11-30T22:41:33+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R1 silently changes more readers than listed, including the forge-policy source

R1 lists every reader; §A says each acts as for an explicit --checkout, policy moves to local_policy, with a test pinning it.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-11-30T22:41:33+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: R2's startup refusal contradicts plan-mode leniency and is unscoped

R2 refuses only under --yes when a batch of the repo is driven; otherwise the repo has no entry and plan mode stays lenient; tests for both.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-11-30T22:41:33+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The queue_trusted write happens inside the snapshot read, which also runs in plan mode

R10/§D: written only under --yes after the snapshot read; plan mode says the proof and writes nothing; Design shape corrected (read_slots in queue_exec.py, callback in wave_driver_queue.py).

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-11-30T22:41:33+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: Early landing makes main's push miss the landed CI lane

§D 'Cost, stated': the wait is saved, not CI minutes; the landed-lane effect is named.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-30T22:41:35+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  drive-default-checkout: none
  queue-land-readback: none
  queue-merge-ref-trust: none
  queue-release-stated: none
  state-import-pass-lock: none
  wave-overlap-case-blind: none
row_kinds:
  drive-default-checkout: none
  queue-land-readback: none
  queue-merge-ref-trust: none
  queue-release-stated: none
  state-import-pass-lock: none
  wave-overlap-case-blind: none
run_gate: none
run_kind: none
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-queue-followups-2-p2 created=2026-11-30T22:44:46+00:00 -->
### phase-split-2026-11-30-queue-followups-2-p2 · decision · ask: #1772's landing read-back and unstated-release items (R4-R7)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-queue-followups-2-p3 created=2026-11-30T22:44:48+00:00 -->
### phase-split-2026-11-30-queue-followups-2-p3 · decision · ask: #1785 merge-ref witness (R8-R10)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-queue-followups-2-p4 created=2026-11-30T22:44:50+00:00 -->
### phase-split-2026-11-30-queue-followups-2-p4 · decision · ask: #1742 state-write lock (R12-R13)

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-30-queue-followups-2-p3 created=2026-11-30T22:44:53+00:00 -->
### tier-2026-11-30-queue-followups-2-p3 · decision · hard: decides when CI evidence from another commit lands code on main, plus a judgements schema bump

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-30-queue-followups-2-p4 created=2026-11-30T22:44:55+00:00 -->
### tier-2026-11-30-queue-followups-2-p4 · decision · hard: a concurrency lock every writing driver pass and state import take

<!-- fr:journal kind=decision scope=spec id=d-witness-opt-in created=2026-12-01T04:04:33+00:00 -->
### d-witness-opt-in · decision · The merge-ref witness is opt-in per repo (queue.trust_merge_ref, default false), narrowing round-1 Q3's on-for-every-repo answer

The security lens (l-security-r3) showed the witness assumes every gate run tested the merge commit; a repo whose CI checks out the PR head would land combinations proven only by head tests, and the API cannot show which commit a run checked out. The orchestrator made it opt-in (spec R8e) as the fail-closed default and turned it on for super-fr, whose ci.yml checks out the default ref (the merge commit) on pull_request. Raised to the operator in the session and in the PR body; the operator may ask to make it on by default.
