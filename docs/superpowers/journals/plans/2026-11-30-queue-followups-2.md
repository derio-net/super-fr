<!-- fr:journal-schema=5 -->
# Journal: 2026-11-30-queue-followups-2

<!-- fr:journal kind=discovery scope=plan id=p1-overlap-case-unreachable created=2026-12-01T00:00:15+00:00 phase=1 -->
### p1-overlap-case-unreachable · discovery · Batch lowercases member ids, so the overlap repo-name case was already blind (phase 1)

Batch.model_validate lowercases ids, so repo_name is lowercase for any loaded batch; the R11 test cannot be red through the model and passes before the fix. The .lower() comparison stays as a guard, and batch_repo() also compares lowercase only.

<!-- fr:journal kind=discovery scope=plan id=p1-default-admit-test-green-first created=2026-12-01T00:00:15+00:00 phase=1 -->
### p1-default-admit-test-green-first · discovery · The delivered-PR admit test was green before the change (phase 1)

The drive-cmd fake clone serves any path, so test_a_defaulted_driver_admits_a_delivered_pr passes with or without the resolved default; the build_driver and policy tests carry the red-to-green.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-01T00:00:15+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a one-line comparison and a fragment; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-01T00:00:15+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

default_clone was written beside checkout_map from the start (the command module is at its line budget); nothing left to tidy

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-01T00:03:02+00:00 phase=1 -->
### p1-review · review · Phase 1 review: no correctness bugs against R1-R3; three test/wording findings, one out of scope (phase 1)

Independent reviewer (claude-sonnet-5-5) read the phase 1 diff against R1-R3 and R11. Verified default_clone scoping, case handling, caller tolerance of the None-free map, docs and mirrors.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-01T00:03:02+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · test_wave_overlap case-blind test passed without the fix (Batch lowercases ids on load); R11 had no real regression test (phase 1)

tests/unit/test_wave_overlap.py:213

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-01T00:03:02+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · delivered-PR admit test not shown to fail without the default clone (phase 1)

tests/unit/test_triage_default_checkout.py:84

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-01T00:03:02+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · default_clone refusal read 'has origin not a forge repo, not X' and that branch was untested (phase 1)

packages/fr/src/fr/triage/checkouts.py default_clone

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-01T00:03:02+00:00 phase=1 state=open review_scope=out -->
### p1-r4 · finding [open] (reviewer: out of scope) · triage_batch_cmd resolves _default_toplevel a second time for the loop-command notice (phase 1)

triage_batch_cmd.py:2937; redundant and harmless

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-01T00:03:02+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: test_wave_overlap case-blind test passed without the fix (Batch lowercases ids on load); R11 had no real regression test (phase 1)

test_repo_names_differing_only_in_case_still_overlap builds a batch whose repo_name keeps its case (model_copy past the loader) and was confirmed red with the .lower() removed (7851be0a0).

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-01T00:03:02+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: delivered-PR admit test not shown to fail without the default clone (phase 1)

test_without_the_default_a_delivered_pr_is_not_admitted is the contrast: with no clone found the same PR is not opened, so the admit test depends on the default (7851be0a0).

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-01T00:03:02+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: default_clone refusal read 'has origin not a forge repo, not X' and that branch was untested (phase 1)

The no-origin branch now reads 'has no forge origin' and test_a_clone_with_no_forge_origin_is_named_in_the_refusal pins the exact refusal (7851be0a0).

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-01T00:03:02+00:00 phase=1 state=open resolves=p1-r4 out_of_scope=true -->
### p1-r4-resolved · finding [out-of-scope] · resolves p1-r4: triage_batch_cmd resolves _default_toplevel a second time for the loop-command notice (phase 1)

The second _default_toplevel call predates this change's purpose (the loop-command notice); it is a read-only duplicate with no behavioural effect.

<!-- fr:journal kind=discovery scope=plan id=p2-facts-bump-needs-only-constant created=2026-12-01T00:48:18+00:00 phase=2 -->
### p2-facts-bump-needs-only-constant · discovery · Facts schema 23 needed only the constant, a comment and two test pins (phase 2)

FACTS_READS derives from FACTS_SCHEMA. The pins to move were test_the_facts_schema_is_pinned_here_once (test_triage_model.py), test_the_facts_schema_is_23 (test_triage_lane_owners.py) and the refused-stamp parametrize (23 became 24). Fixtures that write schema=22 still load.

<!-- fr:journal kind=discovery scope=plan id=p2-settled-read-back-keeps-unread created=2026-12-01T00:48:18+00:00 phase=2 -->
### p2-settled-read-back-keeps-unread · discovery · settled_read_back keeps a PR unread on any read as unread (phase 2)

Re-reading only the unmerged PRs must not drop the unread ones of the first read, so the unread map accumulates across reads.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-01T00:48:18+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

settled_read_back is a small loop over the existing read_back_split; nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-01T00:48:18+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

Two optional fields and a one-line mapping in queue_config; nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-01T00:48:18+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

The new need and check set follow the neighbouring patterns line for line; nothing to clean.

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-12-01T00:53:42+00:00 phase=2 -->
### p2-review · review · Phase 2 review: R4-R7 correct against the spec; one Need gap, one real-sleep test, one vacuous assert (phase 2)

Independent reviewer (claude-sonnet-5-5) checked settled_read_back, the sleep port, the facts schema 23 round-trip, release_stated behaviour, the immediate Need and the check line; 218 targeted tests passed; fr docs check clean.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-01T00:53:42+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · the real driver's read-back slept 2 s per read in test_queue_drive_cmd; no way to replace the pause (phase 2)

tests/integration/test_queue_drive_cmd.py test_a_landed_pr_the_forge_still_reads_open_keeps_its_approval

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-01T00:53:42+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · the unstated-release Need pre-empted the release_wait_hours Need and never named CLEAR_COMMAND (phase 2)

packages/fr/src/fr/triage/wave_queue.py _plan_releasing

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-01T00:53:42+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · three-read test ended with vacuous asserts (phase 2)

tests/unit/test_queue_exec.py

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-01T00:53:42+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: the real driver's read-back slept 2 s per read in test_queue_drive_cmd; no way to replace the pause (phase 2)

QueuePorts.sleep defaults to the module function read_back_pause, looked up when ports are built; test_queue_drive_cmd replaces it in an autouse fixture (bf922cd14).

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-01T00:53:42+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: the unstated-release Need pre-empted the release_wait_hours Need and never named CLEAR_COMMAND (phase 2)

The unstated Need now also names the by-hand clear command; the planner test asserts CLEAR_COMMAND in it (bf922cd14).

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-01T00:53:42+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: three-read test ended with vacuous asserts (phase 2)

The field-exists and is-not-None asserts are removed (bf922cd14).

<!-- fr:journal kind=decision scope=plan id=p3-prover-in-queue-exec created=2026-12-01T01:41:02+00:00 phase=3 -->
### p3-prover-in-queue-exec · decision · The merge-ref prover's reads live in queue_exec, the judgement in queue_trust (phase 3)

wave_driver_queue.py was at 977 of its 1,000-line budget, so the I/O side of the
witness (`merge_ref_prover`: pr_view head, fetch of refs/pull/<n>/merge, parents,
trees, commit_checks on the head; any GitError, TriageError or forge error is "no
proof"), `trust_events` and `trust_line` are in queue_exec.py; queue_trust.py stays
pure (merge_ref_proof, trust_since). queue_exec imports queue_trust lazily (queue_trust
reads slot_check from queue_exec). The driver adds 12 lines (989).

<!-- fr:journal kind=decision scope=plan id=p3-merge-ref-proof-signature created=2026-12-01T01:41:02+00:00 phase=3 -->
### p3-merge-ref-proof-signature · decision · merge_ref_proof takes the PR number and the combination's tree explicitly (phase 3)

Spec §D's signature names neither; the combination's tree is read by the caller
(`tree`) and the PR number binds each gate run to this PR (p3-sec1). A queue's T is
the latest queue_land onto the parent, else the latest queue_open of a record whose
base is the parent.

<!-- fr:journal kind=discovery scope=plan id=p3-no-merge-sha-on-actions-runs created=2026-12-01T01:41:02+00:00 phase=3 -->
### p3-no-merge-sha-on-actions-runs · discovery · An Actions run exposes neither the merge commit it checked out nor the base it merged with (phase 3)

The captured workflow-run payloads (tests/fixtures/github_rest/commit_checks/*/actions-runs.json)
carry `head_sha` (the PR head) and `pull_requests[].base.sha` (the PR's base NOW, as
real_ghrestclient._pr_base_sha already notes), never the refs/pull/<n>/merge sha the
run checked out. So the witness binds a gate run to the merge by the PR number alone
(`run_prs` must be exactly [n]) plus created_at >= T, main == parent now, the merge
ref's parents (parent, head) and its tree, never by a sha.

<!-- fr:journal kind=finding scope=plan id=p3-sec1 created=2026-12-01T01:41:02+00:00 phase=3 state=fixed review_scope=in -->
### p3-sec1 · finding [fixed] (reviewer: in scope) · The witness accepted a green pull_request run on the same head sha from another PR (phase 3)

Gate checks are read by the entry head sha, so a run for a different PR on the same
tip (opened against another base, or a fork PR) could witness the slot. Fixed:
commit_checks records `run_prs` (the PR numbers the Actions run's pull_requests lists);
merge_ref_proof requires each gate check's run_prs == [this PR]. A missing or empty
field, another PR, two PRs, and a newer non-matching run after T (commit_checks keeps
the latest per (workflow, name), so it is the one read) all leave the slot unproven.

<!-- fr:journal kind=finding scope=plan id=p3-policy-tests-red-on-branch created=2026-12-01T01:41:02+00:00 phase=3 state=open review_scope=in -->
### p3-policy-tests-red-on-branch · finding [open] (reviewer: in scope) · Five forge-policy driver tests fail on this branch before phase 3 and pass on origin/main (phase 3)

test_wave_queue_operator_view.py::test_forge_comments_off_posts_no_queue_comment,
test_triage_exit_gates_drive.py::{test_p3_r5_labels_off_on_the_repo_writes_neither_the_awaiting_label_nor_the_gate,
test_p3_r5_comments_off_passes_the_gate_with_no_comment_and_closes_no_tracker,
test_p3_r2_an_unreadable_policy_refuses_the_drivers_writes} and
test_triage_collected_closeout_drive.py::test_p3_r2_labels_off_leaves_a_landed_collected_prs_closes_labelled
fail with the packages at a7f6158a1 (phase 2 done, before any phase 3 change) and
pass with origin/main's packages: the driver no longer honours the repo's forge
policy (labels/comments off, an unreadable policy) in these tests. Likely phase 1's
R1 change of where the policy is read (the resolved clone). Not investigated further
in phase 3.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-01T01:41:02+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

Two record keys added beside run_attempt in the one record builder and one docstring each; nothing duplicated to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-12-01T01:41:02+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

queue_trust.py is one pure module of small guards over slot_check and parse_aware; no I/O and no duplication to factor out.

<!-- fr:journal kind=review scope=plan id=p3-review created=2026-12-01T02:00:53+00:00 phase=3 -->
### p3-review · review · Phase 3 review: the witness is sound on T, run collapse, fail-closed reads and the event; one async merge-ref gap and four smaller findings (phase 3)

Independent adversarial reviewer (claude-opus-5-5) over a7f6158a1..HEAD including the phase-1 test fix bcb6ac29b; 171 targeted tests passed. Fixes applied by a fix agent (claude-opus-5-5) in 531b1a6ba..e90a42414, then 1379 touching tests passed, ruff, mypy and fr docs check clean.

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-01T02:00:53+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · a pull_request run created after T but before GitHub recomputed refs/pull/n/merge may have tested the stale merge (phase 3)

queue_trust.py _ran_on_the_parent

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-01T02:00:53+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · run_prs == [n] binds the run to the PR number, not its base: a retargeted PR's earlier run was accepted (phase 3)

queue_trust.py:80

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-01T02:00:53+00:00 phase=3 state=open review_scope=out -->
### p3-r3 · finding [open] (reviewer: out of scope) · the witness assumes main only moves forward; a default branch that allows force-push can rewind main to the parent (phase 3)

A spec-level assumption shared by the queue's leases; fr.config.protection can read the no-force-push rule.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-01T02:00:53+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · negative witness tests changed several conditions at once; no tests for empty tree/source or the prover's pr_of-None/head-mismatch branches (phase 3)

tests/unit/test_queue_trust.py

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-12-01T02:00:53+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · read_slots raised never-reported Needs for a slot green by proof or queue_trusted (phase 3)

queue_exec.py read_slots

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-12-01T02:00:53+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · wave_driver_queue.py at 989/1000 lines (phase 3)

trust recording moved to queue_exec

<!-- fr:journal kind=finding scope=plan id=p3-r7 created=2026-12-01T02:00:53+00:00 phase=3 state=open review_scope=out -->
### p3-r7 · finding [open] (reviewer: out of scope) · the batch claim reads its forge policy through the forge while the driver reads the clone's (R1) (phase 3)

claim_writes.quiet_block reads remote policy; with an explicit --checkout the two readers already disagreed before this change. Raised by the p3 fix agent while reworking the unreadable-policy test.

<!-- fr:journal kind=finding scope=plan id=p3-policy-tests-red-on-branch-resolved created=2026-12-01T02:00:53+00:00 phase=3 state=fixed resolves=p3-policy-tests-red-on-branch -->
### p3-policy-tests-red-on-branch-resolved · finding [fixed] · resolves p3-policy-tests-red-on-branch: Five forge-policy driver tests fail on this branch before phase 3 and pass on origin/main (phase 3)

bcb6ac29b: the five tests set the policy on the forge fake; the defaulted clone (R1) now reads it from the clone, so the fake clone's read is routed to the forge fake (the clone's default ref holds what the forge's does). The reviewer found it hides no driver regression; e90a42414 makes the unreadable case fail in the clone read itself.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-01T02:00:53+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: a pull_request run created after T but before GitHub recomputed refs/pull/n/merge may have tested the stale merge (phase 3)

531b1a6ba: every gate run must be created at or after max(T, the merge-ref commit's committer date), read through gitseam.Checkout.committed_at and parse_aware; unreadable or naive is unproven. Spec R8d and Design D, and the wave-driver explainer, state the bound.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-01T02:00:53+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: run_prs == [n] binds the run to the PR number, not its base: a retargeted PR's earlier run was accepted (phase 3)

531b1a6ba: retargeting recomputes the merge ref, so the committer-date bound rejects the earlier run; a retarget test pins it.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-01T02:00:53+00:00 phase=3 state=open resolves=p3-r3 out_of_scope=true -->
### p3-r3-resolved · finding [out-of-scope] · resolves p3-r3: the witness assumes main only moves forward; a default branch that allows force-push can rewind main to the parent (phase 3)

Not caused by this change: every queue lease already assumes a forward-only default branch. To be filed as a follow-up at deliver.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-01T02:00:53+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: negative witness tests changed several conditions at once; no tests for empty tree/source or the prover's pr_of-None/head-mismatch branches (phase 3)

ca4fbfb96 and 531b1a6ba: each negative test satisfies every other condition; each guard was deleted in turn and its test went red; empty tree/source and the prover's pr_of-None and head-mismatch branches are tested.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-12-01T02:00:53+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: read_slots raised never-reported Needs for a slot green by proof or queue_trusted (phase 3)

45de08976: a slot green through a queue_trusted event or a proof raises no late-check Need; an untrusted late slot still does.

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-12-01T02:00:53+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: wave_driver_queue.py at 989/1000 lines (phase 3)

7c7e882d6: read_proven_slots and record_trusted in queue_exec; wave_driver_queue.py is 983 lines.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved created=2026-12-01T02:00:53+00:00 phase=3 state=open resolves=p3-r7 out_of_scope=true -->
### p3-r7-resolved · finding [out-of-scope] · resolves p3-r7: the batch claim reads its forge policy through the forge while the driver reads the clone's (R1) (phase 3)

Pre-existing with an explicit --checkout; R1 only widened when a clone exists. To be filed as a follow-up at deliver.

<!-- fr:journal kind=decision scope=plan id=p4-lock-seam created=2026-12-01T02:10:07+00:00 phase=4 -->
### p4-lock-seam · decision · The state-write lock takes one test seam, operation_lock._clock/_sleep, and pass_state_lock takes the lock when called (phase 4)

`state_write_lock` and the pass wrapper read `operation_lock._clock`/`_sleep` (time.monotonic/time.sleep)
at call time unless given a clock, so the CLI and pass tests advance a fake clock and never wait.
`pass_state_lock(target, yes, say)` takes the lock when it is called (not on `__enter__`) so only the take
is mapped to `TransientPassFailure("state-lock")`/`DriverRefusal("state-lock")`; an error raised by the pass
body is never read as a lock failure. The holder note is `<key>.state.holder` beside `<key>.state.lock`
(JSON pid/what/since), written after the take and removed before the release. "locked" is told apart from
an unenforced lock by `fr.file_lock`'s message, `str(exc) == "locked"`.

<!-- fr:journal kind=decision scope=plan id=p4-cloud-pass-lock created=2026-12-01T02:10:07+00:00 phase=4 -->
### p4-cloud-pass-lock · decision · The cloud drive pass takes the state-write lock itself, around its lease, self-update and one_pass (phase 4)

`fr triage drive pass` takes the lease before its self-update and then calls `one_pass(lease_taken=True)`,
so a lock inside `one_pass` alone would leave its lease fetch outside (R12 names the lease). The cloud pass
now holds `pass_state_lock` together with `drive.lock` (lock order: drive.lock first, §F) across take_lease,
the self-update check and one_pass; `one_pass` skips the lock when `lease_taken`. A re-exec runs after the
block, so it never holds the lock.

<!-- fr:journal kind=discovery scope=plan id=p4-lease-only-renewals-unlocked created=2026-12-01T02:10:07+00:00 phase=4 -->
### p4-lease-only-renewals-unlocked · discovery · The cloud wake's lease-only renewals (a wake within half an interval, a rate-limited wait) write the state outside the lock (phase 4)

`triage_drive_cmd.drive_pass_command` renews the lease and pushes the state with `acquire(..., push=push_now)`
on two paths that never reach the pass: the rate-limit wait and a wake within half an interval of the last
pass. R12 names the pass (lease, run_pass, save), so they were left as they were; a targeted import racing
one of them can still meet a state-ref conflict on push (which refuses with the fetch-and-retry line), not a
silent overwrite.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t1 created=2026-12-01T02:10:07+00:00 phase=4 -->
### no-refactor-p4-t1 · discovery · no-refactor-because P4.T1 (phase 4)

replacement_scope_lock and the new lock now share _lock_root/_key in operation_lock.py; nothing else to clean in a new module

<!-- fr:journal kind=review scope=plan id=p4-review created=2026-12-01T02:46:13+00:00 phase=4 -->
### p4-review · review · Phase 4 review: lock order, import's nothing-changed timeout and plan mode sound; seven gaps in coverage and failure handling (phase 4)

Independent adversarial reviewer (claude-opus-5-5) over 75187ad35..HEAD; 141 targeted tests passed. Fixes by a fix agent (claude-opus-5-5) in 8976ab9d7..9cf12ef64 with each test red first, then 5146 of 5151 touching tests passed; the 5 failures predated the fixes (phase 2's facts schema 23 left the committed scenario fixtures at 22, and one loose-PR policy test missed phase 1's clone policy read), fixed by the orchestrator in 826fb985f.

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-12-01T02:46:13+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · batch merge --yes ran its passes without the state lock R12 names (phase 4)

triage_batch_cmd.py batch merge

<!-- fr:journal kind=finding scope=plan id=p4-r2 created=2026-12-01T02:46:13+00:00 phase=4 state=open review_scope=in -->
### p4-r2 · finding [open] (reviewer: in scope) · lease renewals (host and cloud), release, drive record and the start/end ref sync still wrote state unlocked; the explainer's never-at-the-same-time claim was false (phase 4)

triage_drive_loop.py, triage_drive_cmd.py, docs/explainers/fr-triage.md

<!-- fr:journal kind=finding scope=plan id=p4-r3 created=2026-12-01T02:46:13+00:00 phase=4 state=open review_scope=in -->
### p4-r3 · finding [open] (reviewer: in scope) · the cloud pass's lock was untested, and nothing pinned that the non-re-entrant lock is never taken twice (phase 4)

triage_drive_cmd.py

<!-- fr:journal kind=finding scope=plan id=p4-r4 created=2026-12-01T02:46:13+00:00 phase=4 state=open review_scope=in -->
### p4-r4 · finding [open] (reviewer: in scope) · locked vs unenforced told apart by the exception message (phase 4)

operation_lock.py _take

<!-- fr:journal kind=finding scope=plan id=p4-r5 created=2026-12-01T02:46:13+00:00 phase=4 state=open review_scope=in -->
### p4-r5 · finding [open] (reviewer: in scope) · the file_lock probe's TimeoutExpired/OSError escaped unclassified (phase 4)

file_lock.py probe

<!-- fr:journal kind=finding scope=plan id=p4-r6 created=2026-12-01T02:46:13+00:00 phase=4 state=open review_scope=in -->
### p4-r6 · finding [open] (reviewer: in scope) · a failed holder-note write leaked the lock; the note was not atomic and could name a dead holder (phase 4)

operation_lock.py

<!-- fr:journal kind=finding scope=plan id=p4-r7 created=2026-12-01T02:46:13+00:00 phase=4 state=open review_scope=in -->
### p4-r7 · finding [open] (reviewer: in scope) · the lock key was not case-folded, so case-differing --dir paths took two locks on macOS (phase 4)

operation_lock.py _key

<!-- fr:journal kind=decision scope=plan id=p4-lease-only-renewals-superseded created=2026-12-01T02:46:13+00:00 phase=4 -->
### p4-lease-only-renewals-superseded · decision · Supersedes discovery p4-lease-only-renewals-unlocked: every driver write of the state branch under --yes now holds the state-write lock (phase 4)

Fixed in review (p4-r2): the cloud wake's lease-only renewals, the host loop's renewal while waiting, the lease release, drive record, a stopped driver's board and a driver command's start fetch and end push under --yes all hold the state-write lock. Driver takes are re-entrant within one thread, so none nests. driver.yaml and the failure ledger stay unlocked: they are not state-branch files and import never touches them. Other triage commands' start/end ref sync and a plan-mode drive stay unlocked; their pushes are compare-and-swap. Spec R12/R13/§F and the fr-triage explainer state this.

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-12-01T02:46:13+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: batch merge --yes ran its passes without the state lock R12 names (phase 4)

7db5ad522, 1a303f86e: batch merge runs each pass through one_pass; under --yes every pass and its start fetch/end push hold the lock; a held or unenforced lock exits 2 with the reason.

<!-- fr:journal kind=finding scope=plan id=p4-r2-resolved created=2026-12-01T02:46:13+00:00 phase=4 state=fixed resolves=p4-r2 -->
### p4-r2-resolved · finding [fixed] · resolves p4-r2: lease renewals (host and cloud), release, drive record and the start/end ref sync still wrote state unlocked; the explainer's never-at-the-same-time claim was false (phase 4)

87006daed, 1a303f86e, 9cf12ef64: driver_state_lock with a per-thread held mark; take_lease, save_pass, release_lease, the cloud renewals and restore fetch, drive record, the stopped board and the command's ref sync under --yes are locked. The spec and explainer list every writer and what stays unlocked.

<!-- fr:journal kind=finding scope=plan id=p4-r3-resolved created=2026-12-01T02:46:13+00:00 phase=4 state=fixed resolves=p4-r3 -->
### p4-r3-resolved · finding [fixed] · resolves p4-r3: the cloud pass's lock was untested, and nothing pinned that the non-re-entrant lock is never taken twice (phase 4)

1a303f86e: tests/unit/test_triage_state_lock_writers.py; reverting the cloud pass's lock fails it, and a fixture fails any nested take.

<!-- fr:journal kind=finding scope=plan id=p4-r4-resolved created=2026-12-01T02:46:13+00:00 phase=4 state=fixed resolves=p4-r4 -->
### p4-r4-resolved · finding [fixed] · resolves p4-r4: locked vs unenforced told apart by the exception message (phase 4)

8976ab9d7, 87006daed: FileLockHeld(FileLockError), caught by type in operation_lock and state_home.

<!-- fr:journal kind=finding scope=plan id=p4-r5-resolved created=2026-12-01T02:46:13+00:00 phase=4 state=fixed resolves=p4-r5 -->
### p4-r5-resolved · finding [fixed] · resolves p4-r5: the file_lock probe's TimeoutExpired/OSError escaped unclassified (phase 4)

8976ab9d7, 87006daed, d8ef01f50: FileLockUnconfirmed becomes StateLockUnconfirmed: a transient state-lock failure for a pass, exit 2 for an import.

<!-- fr:journal kind=finding scope=plan id=p4-r6-resolved created=2026-12-01T02:46:13+00:00 phase=4 state=fixed resolves=p4-r6 -->
### p4-r6-resolved · finding [fixed] · resolves p4-r6: a failed holder-note write leaked the lock; the note was not atomic and could name a dead holder (phase 4)

87006daed: the stack closes if the note write fails; the note is written atomically; a note whose pid is not alive names no holder.

<!-- fr:journal kind=finding scope=plan id=p4-r7-resolved created=2026-12-01T02:46:13+00:00 phase=4 state=fixed resolves=p4-r7 -->
### p4-r7-resolved · finding [fixed] · resolves p4-r7: the lock key was not case-folded, so case-differing --dir paths took two locks on macOS (phase 4)

87006daed, f76576337: the key is the directory's st_dev:st_ino, the resolved path for a directory that does not exist yet; symlink, case-differing and missing-dir tests.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-01T04:01:00+00:00 -->
### lens-review-1 · review · Lens review over the whole diff: security, errors, tests, docs-accuracy

One independent reviewer per lens, each given only its lens brief and return rule, the diff from merge base 5035286e7 and the run's shape file. Security and errors on claude-opus-5-5, tests and docs-accuracy on claude-sonnet-5-5. In-scope findings fixed by the orchestrator (3031ec3a5) and a fix agent on claude-opus-5-5 (d2a337906..cf8c494c0), each with a test; 6050 touching tests passed. origin/main was then merged (4269b9f33, 22399a935): ruff, mypy, fr docs check, fr validate artifacts (305 valid) and the sync checks clean.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-triage SKILL.md stated only the T bound for the witness's runs, not the merge-ref commit date

plugins/super-fr/skills/fr-triage/SKILL.md:98

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · clone_policy_from_forge masks local_policy; no driver test read policy from a real git clone

tests/unit/test_triage_batch_drive_cmd.py

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · settled_read_back's unread path and the could-not-read land line had no test

queue_exec.py read_back_split / settled_read_back

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · merge-ref proof driver tests stubbed the git seam; no real merge commit ran through the prover

tests/unit/test_triage_batch_drive_cmd.py _provable_b1

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · run_prs binds to GitHub's head-matched pull_requests list, not the triggering PR: another (closed) PR on the same head could prove a tree never tested

queue_trust.py, real_ghrestclient.py _pr_numbers

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · a stored queue_trusted event made a slot green by sha alone; the state branch is unprotected and state import writes it

queue_exec.py read_slots

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-security-r3 · finding [open] (reviewer: in scope) · the witness was on for every queue repo and assumed the gate tested the merge commit

wave_driver_queue.py

<!-- fr:journal kind=finding scope=plan id=l-security-r4 created=2026-12-01T04:01:00+00:00 state=open review_scope=out -->
### l-security-r4 · finding [open] (reviewer: out of scope) · a shared FR_TRIAGE_LOCK_DIR allows symlink planting, lock denial of service and forged holder text (default umask, no owner check, open follows symlinks)

file_lock.py exclusive_file_lock; predates this change (replacement_scope_lock)

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · a lock probe that crashed or was killed was reported as an unenforced filesystem, a driver refusal

file_lock.py probe exit handling

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · OSError from the lock root or the holder-note write escaped unclassified: traceback and exit 1

file_lock.py, operation_lock.py

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · the land line promised a re-read that never ran after a wave's last landing, hiding the forge-side remedy

queue_exec.py land line and gate

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · merge_ref_prover turned every read failure into a silent None

queue_exec.py merge_ref_prover

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · the default-clone refusal said 'in no git clone' for any git refusal

triage_batch_cmd._default_toplevel, checkouts.default_clone

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-01T04:01:00+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · a state-lock failure on the end-of-command push did not say the work was done and how to send the state

commands/triage_cmd.py

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-triage SKILL.md stated only the T bound for the witness's runs, not the merge-ref commit date

3031ec3a5: the skill names both bounds; mirrors regenerated.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: clone_policy_from_forge masks local_policy; no driver test read policy from a real git clone

b8dda8f43: a driver test with a real clone of a bare origin whose main turns comments off while the forge fake has them on; local_policy is not faked.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: settled_read_back's unread path and the could-not-read land line had no test

740036463: unreadable on the first read and open-then-unreadable, plus the could-not-read land line.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: merge-ref proof driver tests stubbed the git seam; no real merge commit ran through the prover

ac3800556: a real origin and clone with a real merge-ref commit through merge_ref_prover with the real Checkout; swapped parents, another tree and a missing merge ref are refused.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: run_prs binds to GitHub's head-matched pull_requests list, not the triggering PR: another (closed) PR on the same head could prove a tree never tested

d2a337906, af8e8be3b: #n must be the only PR of the repository, open or closed, on its head branch (unreadable or capped list is unproven), and the run's pull_requests entry must name the default branch as base. Spec R8d.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: a stored queue_trusted event made a slot green by sha alone; the state branch is unprotected and state import writes it

af8e8be3b: the slot is proven again every pass; the event is an audit record written once. Spec R9, R10.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-security-r3 -->
### l-security-r3-resolved · finding [fixed] · resolves l-security-r3: the witness was on for every queue repo and assumed the gate tested the merge commit

af8e8be3b: queue.trust_merge_ref opt-in, default false; this repo turns it on in .fr/triage.yaml because ci.yml checks out the default ref (the merge commit) on pull_request. Spec R8e.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved created=2026-12-01T04:01:00+00:00 state=open resolves=l-security-r4 out_of_scope=true -->
### l-security-r4-resolved · finding [out-of-scope] · resolves l-security-r4: a shared FR_TRIAGE_LOCK_DIR allows symlink planting, lock denial of service and forged holder text (default umask, no owner check, open follows symlinks)

The lock root and the open path predate this change (replacement_scope_lock); the new holder note is written with mkstemp and replace. Low risk under the default ~/.cache/fr/triage-locks. Filed as a follow-up at deliver.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: a lock probe that crashed or was killed was reported as an unenforced filesystem, a driver refusal

d54fdb3c0: exit 0 is unenforced, any other but 3 is FileLockUnconfirmed with the probe's stderr.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: OSError from the lock root or the holder-note write escaped unclassified: traceback and exit 1

8dbe27a2d: an unopenable lock root is StateLockUnenforced naming the path and FR_TRIAGE_LOCK_DIR; an unwritable note releases the lock and is StateLockUnconfirmed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: the land line promised a re-read that never ran after a wave's last landing, hiding the forge-side remedy

96b8bc8cd: the last landing is read back every pass until merged; with nothing to land an unmerged PR is a Need naming the forge-side remedy. Spec R4.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: merge_ref_prover turned every read failure into a silent None

af8e8be3b: a failed read is said once per repo and cause through the driver's report-once.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: the default-clone refusal said 'in no git clone' for any git refusal

85460e09b, 664913911: gitseam.NotAClone; other git refusals keep git's reason in the refusal. Spec R2.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-01T04:01:00+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: a state-lock failure on the end-of-command push did not say the work was done and how to send the state

266385cd8: the message says the command's work is done, the state stays local, and fr triage state push sends it.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved-2 created=2026-12-01T04:04:09+00:00 phase=3 state=open resolves=p3-r3 tracked_by=https://github.com/derio-net/super-fr/issues/1861 -->
### p3-r3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1861] · resolves p3-r3: the witness assumes main only moves forward; a default branch that allows force-push can rewind main to the parent (phase 3)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1861.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved-2 created=2026-12-01T04:04:16+00:00 phase=3 state=open resolves=p3-r7 tracked_by=https://github.com/derio-net/super-fr/issues/1862 -->
### p3-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1862] · resolves p3-r7: the batch claim reads its forge policy through the forge while the driver reads the clone's (R1) (phase 3)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1862.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved-2 created=2026-12-01T04:04:23+00:00 state=open resolves=l-security-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1863 -->
### l-security-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1863] · resolves l-security-r4: a shared FR_TRIAGE_LOCK_DIR allows symlink planting, lock denial of service and forged holder text (default umask, no owner check, open follows symlinks)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1863.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved-2 created=2026-12-01T04:16:28+00:00 phase=1 state=open resolves=p1-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1864 -->
### p1-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1864] · resolves p1-r4: triage_batch_cmd resolves _default_toplevel a second time for the loop-command notice (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1864.
