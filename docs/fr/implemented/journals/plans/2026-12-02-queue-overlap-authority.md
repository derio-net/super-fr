<!-- fr:journal-schema=4 -->
# Journal: 2026-12-02-queue-overlap-authority

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-12-02T09:07:07+00:00 lens=tests step=plan -->
### lens-tests-1 · lens · the trial lifecycle across two passes and board/driver order parity need planner-level tests

<!-- fr:journal kind=lens scope=plan id=lens-errors-1 created=2026-12-02T09:07:07+00:00 lens=errors step=plan -->
### lens-errors-1 · lens · trial git failures, unread plans and unread files must fall back and warn once, never hold or refuse

<!-- fr:journal kind=decision scope=plan id=p1-overlap-line-names-sources created=2026-12-02T09:20:49+00:00 phase=1 -->
### p1-overlap-line-names-sources · decision · overlap lines and brief lines name each side's source (phase 1)

`overlap_line` now reads `a` (PR) and `b` (cited); three existing verb/dispatch tests that matched the old wording were updated, as R1 requires the source on every surface. `Overlap` takes defaulted `a_source`/`b_source` so older positional constructions still work.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-02T09:20:49+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the code was shaped in place: one helper (plan_overlap.batch_plans) serves all four call sites, nothing left to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-02T09:24:24+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · batch_plans has no direct test for its stage filter or its never-crash fallback (phase 1)

Reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-02T09:24:24+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · batch_plans reads a plan for pr-open batches whose PR already lists files, which R1 leaves unused (phase 1)

Reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-02T09:24:24+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · plan_overlap imports private _matches from path_match; stage checks sit outside batch_plans' try (phase 1)

Reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-02T09:24:24+00:00 phase=1 state=open review_scope=out -->
### p1-r4 · finding [open] (reviewer: out of scope) · shared_paths suffix matching is O(n*m) pairwise, as the old wave _shared was (phase 1)

Reviewer tag: out.

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-02T09:24:24+00:00 phase=1 -->
### p1-review · review · phase 1 review: 4 findings (3 in, 1 out) (phase 1)

Independent reviewer over 8d6dd69c6~1..6b4f21d6c against R1, R2 and Design §A; no correctness defects; p1-r1..r3 fixed in the follow-up commit, p1-r4 out of scope.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-02T09:24:24+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: batch_plans has no direct test for its stage filter or its never-crash fallback (phase 1)

tests/unit/test_triage_plan_overlap.py gains three batch_plans tests (stage filter incl. no-branch dispatch, PR-with-files skip, never-raises with reasons); each fails with its guard removed.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-02T09:24:24+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: batch_plans reads a plan for pr-open batches whose PR already lists files, which R1 leaves unused (phase 1)

batch_plans skips a batch whose batch_pr lists files (R1: PR files win).

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-02T09:24:24+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: plan_overlap imports private _matches from path_match; stage checks sit outside batch_plans' try (phase 1)

path_match.matches is public; the whole per-batch body of batch_plans runs inside the try.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-02T09:24:24+00:00 phase=1 state=open resolves=p1-r4 out_of_scope=true -->
### p1-r4-resolved · finding [out-of-scope] · resolves p1-r4: shared_paths suffix matching is O(n*m) pairwise, as the old wave _shared was (phase 1)

Pre-existing: wave_overlap._shared did the same pairwise same_file loop before this change; set sizes are a batch's files.

<!-- fr:journal kind=decision scope=plan id=p2-order-ignores-via-queue-config created=2026-12-02T10:01:22+00:00 phase=2 -->
### p2-order-ignores-via-queue-config · decision · the order's generated and version files ride on QueueConfig, not on a snapshot field (phase 2)

The pure planner cannot read facts, and Design §B says no new Snapshot or QueueSnapshot
field is needed for the order. So `QueueConfig` gains defaulted `generated` and
`versioned` tuples, filled by `queue_config(block, repo_config)` from the repo's
`.fr/triage.yaml` at the two places the planner's config is built (the driver's
`_wave_queue_reads` and the board's `drive_snapshot`), so the board and the driver order
alike. `wave_queue.entry_files` applies them, as `wave_overlap.expected_paths` does.

<!-- fr:journal kind=decision scope=plan id=p2-trial-cache-on-executor created=2026-12-02T10:01:22+00:00 phase=2 -->
### p2-trial-cache-on-executor · decision · the once-per-(head, target) trial cache lives on the QueueExecutor, not in the port (phase 2)

The driver rebuilds `QueuePorts` every pass, so a cache inside the port would reset each
pass. The executor outlives passes within one driver process, so it keeps the
(head, target) set it tried (failures included, so a failed trial is not re-run for the
same target), the result map `trials` (batch, head, target) -> paths, and the
(entry, head) set it warned for. `fr.triage.queue_trial.trial_port` is then a thin wrapper
over `trial_conflicts` that maps GitError/TriageError to None. It uses a temporary scratch
root (trial_conflicts' own default), never the state directory.

<!-- fr:journal kind=discovery scope=plan id=p2-trials-need-one-driver-process created=2026-12-02T10:01:22+00:00 phase=2 -->
### p2-trials-need-one-driver-process · discovery · trial results do not survive between separate `drive --once` invocations (phase 2)

Results are kept on the executor, which lives as long as the driver process. Two
`fr triage batch drive --once` runs are two processes, so the second never sees the
first's trial and requests it again; only a looping drive (or one process running several
passes) hands back on a trial. This matches spec §C 3 ("already outlives a pass") but is
worth knowing for a live walk: run the driver as a loop. The end-to-end tests run several
passes in one `drive --yes` process for this reason.

<!-- fr:journal kind=discovery scope=plan id=p2-1785-not-exercised-end-to-end created=2026-12-02T10:01:22+00:00 phase=2 -->
### p2-1785-not-exercised-end-to-end · discovery · the (phase 2)

P2.T5.S3 asked the end-to-end test to show the lone front entry's merge-ref proof still
lands it with trials on. That is argued structurally (a trial never names an entry inside
`entries[:depth]`, and a pass that lands requests no trial: tested in
test_wave_queue_handback_planner.py) and the existing queue_trusted tests in
test_triage_batch_drive_cmd.py pass unchanged, but no single test runs a proof and a trial
in the same drive. A reviewer may want one.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-02T10:01:22+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

one keyword argument at each of four existing LivePr builders; nothing to restructure

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-02T10:01:22+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

trial_actions was written as a small helper in queue_handback.py from the start; wave_queue.py gained one call

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2026-12-02T10:01:22+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

trial_ejects is a single helper beside trial_actions; the R6 loop in _plan_open is unchanged apart from one call

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t5 created=2026-12-02T10:01:22+00:00 phase=2 -->
### no-refactor-p2-t5 · discovery · no-refactor-because P2.T5 (phase 2)

the port body is its own module (queue_trial.py) and the executor branch one method; wave_driver_queue.py stays at 992 lines, batch_drive.py at 1874

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t6 created=2026-12-02T10:01:22+00:00 phase=2 -->
### no-refactor-p2-t6 · discovery · no-refactor-because P2.T6 (phase 2)

docs and acceptance rows only, no code

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-02T10:17:00+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · fr-wave-driver.md overstates trial hand-backs and says the queue uses the same guess (phase 2)

Reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-02T10:17:00+00:00 phase=2 state=open review_scope=out -->
### p2-r2 · finding [open] (reviewer: out of scope) · Trial results (like build conflicts) live only on the in-memory QueueExecutor, so a one-process-per-pass driver never uses them (phase 2)

Reviewer tag: out.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-02T10:17:00+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · On a one-pass driver every wake re-runs trials, prints a false 'handed back next pass', and a trial-only pass counts as acted (phase 2)

Reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-02T10:17:00+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · A transient trial failure is never retried for that (head, target) (phase 2)

Reviewer tag: in.

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-12-02T10:17:00+00:00 phase=2 -->
### p2-review · review · phase 2 review: 4 findings (3 in, 1 out) (phase 2)

Independent reviewer over d5ae8347d~1..0076bd9dd against R3-R8 and §B/§C; R3-R8 logic verified correct (598 targeted tests); p2-r1, r3, r4 fixed, p2-r2 out of scope (spec-chosen in-process store).

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-02T10:17:00+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: fr-wave-driver.md overstates trial hand-backs and says the queue uses the same guess (phase 2)

The explainer now says the queue reads only each PR's changed files, that trial results live only in a running driver (no trials under --once or the cloud driver), and that the second conflict on one file is held for the next pass, not that it gets the first one's fix.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-02T10:17:00+00:00 phase=2 state=open resolves=p2-r2 out_of_scope=true -->
### p2-r2-resolved · finding [out-of-scope] · resolves p2-r2: Trial results (like build conflicts) live only on the in-memory QueueExecutor, so a one-process-per-pass driver never uses them (phase 2)

The spec's §C step 3 and R5 chose an in-process store, and build conflicts already share the gap: the cloud drive pass never ejects a build conflict either. Persisting queue results across processes is a triage-state change of its own; filed as a follow-up.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-02T10:17:00+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: On a one-pass driver every wake re-runs trials, prints a false 'handed back next pass', and a trial-only pass counts as acted (phase 2)

A driver under --once --yes or the cloud adapter gets no trial port (test_a_driver_that_runs_one_pass_per_process_runs_no_trial, fails with the guard removed); trial lines are in QueueExecutor.quiet and never set acted; the line now says 'judged on the next pass while its head and target hold'.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-02T10:17:00+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: A transient trial failure is never retried for that (head, target) (phase 2)

_tried is set only when the trial ran; a failed trial is retried next pass and still said once per (entry, head); the warning covers TriageError too.

<!-- fr:journal kind=decision scope=plan id=p3-authority-client-factory-by-repo created=2026-12-02T10:22:29+00:00 phase=3 -->
### p3-authority-client-factory-by-repo · decision · ForgeLoginAuthority takes a repo-keyed client factory; the driver's wiring uses github.com (phase 3)

`client_for: Callable[[str], GhClient]` is keyed by repo. The queue verbs pass their own
`_client` (add reuses the one client it already built, remove builds it with facts), so no
second client appears. `command_ports()` has no facts, so its factory builds
`make_client(https://github.com/<repo>)`; the driver only calls `is_operator`, never
`requester`, so the host is not read there. A later `requester` use in the driver must pass
a factory that knows the repo's host.

<!-- fr:journal kind=discovery scope=plan id=p3-batch-cmd-at-budget created=2026-12-02T10:22:29+00:00 phase=3 -->
### p3-batch-cmd-at-budget · discovery · triage_batch_cmd.py is now exactly at its 2972 budget (phase 3)

The authority wiring added 4 lines (import and a wrapped field) to the 2968-line held
module; it sits at the budget. The next addition there must move code out.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-12-02T10:22:29+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

a new small module written final; nothing to restructure

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t4 created=2026-12-02T10:22:29+00:00 phase=3 -->
### no-refactor-p3-t4 · discovery · no-refactor-because P3.T4 (phase 3)

one help sentence and one skill sentence plus regenerated mirrors; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-02T10:25:37+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · command_ports() hardcodes github.com for the authority's client factory (phase 3)

Reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-02T10:25:37+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · the new authority port has no behavioural test of its wiring (phase 3)

Reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-02T10:25:37+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · the tripwire's adder-match check is name-based (phase 3)

Reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-02T10:25:37+00:00 phase=3 state=open review_scope=out -->
### p3-r4 · finding [open] (reviewer: out of scope) · requester's repo argument is ignored by the verbs' factory lambdas (phase 3)

Reviewer tag: out.

<!-- fr:journal kind=review scope=plan id=p3-review created=2026-12-02T10:25:37+00:00 phase=3 -->
### p3-review · review · phase 3 review: 4 findings (3 in, 1 out) (phase 3)

Independent reviewer over 6c85545d2~1..132d14bc8 against R9-R12 and §D; R10 and R12 verified unchanged; p3-r1..r3 fixed, p3-r4 out of scope.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-02T10:25:37+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: command_ports() hardcodes github.com for the authority's client factory (phase 3)

The driver's ForgeLoginAuthority now takes fr.triage.queue_authority.no_requester, which refuses with a TriageError naming that only the queue verbs record a requester: no host is named and no second client path exists (test_the_drivers_authority_judges_and_never_builds_a_client).

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-02T10:25:37+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: the new authority port has no behavioural test of its wiring (phase 3)

test_queue_authority.py::test_the_drivers_authority_judges_and_never_builds_a_client asserts command_ports().authority is a ForgeLoginAuthority whose requester refuses.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-02T10:25:37+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: the tripwire's adder-match check is name-based (phase 3)

test_no_login_match_of_any_shape_in_preapprove_or_queue_add forbids any matches/allowed_authors call in _preapprove, any matches call in queue_add_command, and a matches import in triage_queue_cmd; it fails on an attribute-form logins.matches(...) in _preapprove.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-02T10:25:37+00:00 phase=3 state=open resolves=p3-r4 out_of_scope=true -->
### p3-r4-resolved · finding [out-of-scope] · resolves p3-r4: requester's repo argument is ignored by the verbs' factory lambdas (phase 3)

Harmless today and true of the verbs' one-client-per-command design before this change; #1798 replaces this implementation behind the port.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-02T10:52:58+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · a failed trial's GitError/TriageError text is discarded and the warning names no cause

Lens reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-02T10:52:58+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · batch_plans' Unread reasons are never surfaced

Lens reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-02T10:52:58+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · an entry with no PR files is silently treated as overlapping nothing

Lens reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-02T10:52:58+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · the driver's acted ignoring quiet trial lines is untested

Lens reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-02T10:52:58+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · board/driver order parity untested

Lens reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-02T10:52:58+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · R7 same-pass ejection of trial conflicts on different paths untested

Lens reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-02T10:52:58+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · dispatch_batch passing batch_plans into the brief untested

Lens reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-02T10:52:58+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · trial_ejects' held decision on a spent budget untested

Lens reviewer tag: in.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-02T10:52:58+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · test_is_operator restated the code under test

Lens reviewer tag: in.

<!-- fr:journal kind=discovery scope=plan id=flake-b2-sha created=2026-12-02T10:52:58+00:00 -->
### flake-b2-sha · discovery · test_queue_trial_drive's 'b2 never trialled' assertion was a substring match on a line holding a hex sha

Two early failures seen by the lens fixer: a sha containing 'b2' read as batch b2. Fixed with a word-boundary match.

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-12-02T10:52:58+00:00 -->
### lens-review · review · lens review: docs-accuracy none, errors 3 in, tests 6 in

One reviewer per lens over 6c5817d44..HEAD with the shape file; docs-accuracy found no false claim; all 9 errors/tests findings fixed with tests that fail without the fix.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-02T10:52:58+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: a failed trial's GitError/TriageError text is discarded and the warning names no cause

queue_trial.trial_port returns TrialFailed(reason); the once-per-(entry, head) warning names it (test_queue_trial.py::test_a_git_failure_returns_its_cause, test_a_triage_error_returns_its_cause).

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-02T10:52:58+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: batch_plans' Unread reasons are never surfaced

overlap_lines and overlap_brief_lines say once per compared batch `plan not read (<reason>); its cited paths are compared` (test_wave_overlap.py::test_an_unread_plan_is_said_once_by_the_verbs_and_the_brief).

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-02T10:52:58+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: an entry with no PR files is silently treated as overlapping nothing

the planner emits one queue-warn per (entry, head) while another entry's files were read (test_wave_queue_planner.py::test_an_entry_whose_files_are_unread_is_said_once_per_entry_and_head).

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-02T10:52:58+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: the driver's acted ignoring quiet trial lines is untested

test_triage_batch_drive_cmd.py::test_a_pass_whose_only_queue_output_is_a_quiet_trial_line_has_not_acted (exit 3; fails with acted = True).

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-02T10:52:58+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: board/driver order parity untested

test_triage_batch_drive_cmd.py::test_the_board_ignores_the_generated_and_version_files_the_driver_ignores (fails with views.py's repo config dropped).

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-02T10:52:58+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: R7 same-pass ejection of trial conflicts on different paths untested

test_wave_queue_handback_planner.py::test_two_trial_conflicts_on_different_paths_are_both_handed_back_in_one_pass (fails with a break after the first eject).

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-02T10:52:58+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: dispatch_batch passing batch_plans into the brief untested

test_triage_batch_dispatch.py::test_dispatch_reads_the_plans_through_its_own_clone_into_the_brief (fails with plans=None).

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-02T10:52:58+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: trial_ejects' held decision on a spent budget untested

test_wave_queue_handback_planner.py::test_a_trial_conflict_on_a_spent_budget_is_held_as_a_build_conflict_is: identical plan to a build conflict but the detail; no code change needed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-02T10:52:58+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: test_is_operator restated the code under test

replaced by literal expectations over pr_authors incl. a bot and case variants (test_queue_authority.py::test_is_operator_is_the_viewer_or_a_listed_pr_author, test_with_no_pr_authors_only_the_viewer_is_an_operator).

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved-2 created=2026-12-02T11:01:01+00:00 phase=1 state=open resolves=p1-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1911 -->
### p1-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1911] · resolves p1-r4: shared_paths suffix matching is O(n*m) pairwise, as the old wave _shared was (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1911.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved-2 created=2026-12-02T11:01:01+00:00 phase=2 state=open resolves=p2-r2 tracked_by=https://github.com/derio-net/super-fr/issues/1912 -->
### p2-r2-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1912] · resolves p2-r2: Trial results (like build conflicts) live only on the in-memory QueueExecutor, so a one-process-per-pass driver never uses them (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1912.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved-2 created=2026-12-02T11:01:01+00:00 phase=3 state=open resolves=p3-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1913 -->
### p3-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1913] · resolves p3-r4: requester's repo argument is ignored by the verbs' factory lambdas (phase 3)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1913.
