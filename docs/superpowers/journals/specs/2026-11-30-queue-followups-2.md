<!-- fr:journal-schema=4 -->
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
