<!-- fr:journal-schema=5 -->
# Journal: 2026-11-29-release-app-hardening-2

<!-- fr:journal kind=discovery scope=plan id=p1-public-repo-permission-read created=2026-11-29T20:15:16+00:00 phase=1 -->
### p1-public-repo-permission-read · discovery · On a public repo, collaborators/<login>/permission answers read for any non-collaborator (phase 1)

Captured 2026-11-29 (tests/fixtures/github_rest/repo_collaborators_octocat_permission.json):
GitHub returns `{"permission": "read"}` for an account that is no collaborator of a public
repo, and a 404 "is not a user" only for a login that does not exist (read as `none`).
The trust rule treats both as less than write, so the difference changes no verdict.

<!-- fr:journal kind=decision scope=plan id=p1-preapprove-checks-own-login created=2026-11-29T20:15:16+00:00 phase=1 -->
### p1-preapprove-checks-own-login · decision · --preapproved checks fr's own login (viewer_login) before adding approved-fr (phase 1)

The preapproval path records its approval before it adds the label, so the settle that
follows finds a live approval and never reads the adder. To keep R1 true for a label fr
adds itself (spec §A: it "passes the same check"), `_preapprove` judges the login fr acts
as with `label_trust.self_trusted` before it comments, records or labels; an untrusted or
unread login reports once and leaves the PR unapproved.

<!-- fr:journal kind=decision scope=plan id=p1-module-budget-8340 created=2026-11-29T20:15:16+00:00 phase=1 -->
### p1-module-budget-8340 · decision · triage_batch_cmd.py budget 8320 -> 8340 for the per-pass TrustReader wiring (phase 1)

The driver holds one TrustReader per repo per pass (`_Driver.trust`, reset in run_pass)
and passes it into the four settle calls and the release-marker read; the rule itself is
fr/triage/label_trust.py. The module went 8318 -> 8330 lines, so the budget moved with a
comment in tests/unit/test_tripwire_module_budget.py.

<!-- fr:journal kind=discovery scope=plan id=p1-fast-tier-not-completed created=2026-11-29T20:15:16+00:00 phase=1 -->
### p1-fast-tier-not-completed · discovery · The fast tier selects 13,280 tests here and could not finish on the loaded host (phase 1)

`pytest --fr-scope origin/main -n 2` selects 13,280 of 21,443 tests for this phase
(`tests/unit/fakes.py`, `fr/ghclient.py` and `fr/triage/approval.py` are imported by most of
the suite). On a host at load 12-14 of 12 CPUs it ran about 30 tests a minute, so it was
stopped at 552 tests; its two failures (tests/integration/test_queue_gate_labels_cmd.py,
marker comments with no author) were fixed. In its place: every touched and neighbouring
unit file (1,226 + 670 passed), the queue integration files (76 passed) and the four
scenarios that drive the fake `gh` (merge-train-label-gate, -red-recovery, -queue,
batch-merge-skip-held: 4 passed). CI is this repo's suite evidence (`tests: ci`).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-29T20:15:16+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

label_adder is one loop with one comparison; nothing to extract or rename

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-29T20:15:16+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

both clients share the record projection and the permission read through ghclient.label_event_records/permission_of from the start, so no duplication was left

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-11-29T20:15:16+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the trust check is one helper (approval._untrusted_label) shared by the three settle paths and the marker writer by marker_writer; the call sites only pass the pass's reader

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-29T20:15:16+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

docs and the record only; no code to clean

<!-- fr:journal kind=review scope=plan id=p1-review-1 created=2026-11-29T20:31:49+00:00 phase=1 -->
### p1-review-1 · review · Phase 1 code review (queue trust labels), diff e407a102c..6c24c9716 (phase 1)

Independent reviewer, read-only, hard tier. Two in-scope findings above its threshold
(p1-r1, p1-r2) and one below it that the orchestrator raised as p1-r3. Checked with no
finding: a reader at every settle call site, fail-closed reads, pagination to the newest
event, the per-pass cache, live approvals kept unread, the --preapproved own-login check,
captured fixtures, and the docs claims. The fixes are f1ce13d41, b607281ce and 02e513fdd.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-29T20:31:49+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · An untrusted approved-fr on a batch PR was still admitted: snapshot() re-judged First (phase 1)

settle_approvals turned it into Unlabelled, but _settle_approvals dropped the verdicts and
snapshot() (triage_batch_cmd.py) called judge_approval again on the live view, where
is_approved(First) admitted the PR and every later green head.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-29T20:31:49+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · ops gate stages 2 and 4 kept a queue label someone else added, stalling the release or lift (phase 1)

gate.py stage 2 returned "already released" and stage 4 skipped the add when the label
was already on the PR, whoever added it; the driver then refused it on every pass.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-29T20:31:49+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · label_adder ignored unlabeled events, trusting an older adder when the events disagree (phase 1)

When the newest event for the label is `unlabeled` while the view shows it on, the events
read disagrees with the PR; the check now reads Unread instead of trusting the older adder.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-11-29T20:31:49+00:00 phase=1 state=open review_scope=out -->
### p1-r4 · finding [open] (reviewer: out of scope) · The facts-only board (lanes.py, views.fact_approvals) shows an unrecorded First as approved (phase 1)

Both read no forge by design, so they cannot run the trust check. They admit and merge
nothing; the driver's readiness shows "none" for such a PR. The behaviour predates this
change (a First was always shown approved before it was recorded).

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-29T20:31:49+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: An untrusted approved-fr on a batch PR was still admitted: snapshot() re-judged First (phase 1)

f1ce13d41: snapshot() runs untrusted_label over the pass's cached reader and reads Unlabelled; driver test test_a_read_permission_approval_label_admits_nothing_and_shows_no_approval

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-29T20:31:49+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: ops gate stages 2 and 4 kept a queue label someone else added, stalling the release or lift (phase 1)

b607281ce: queue_label_untrusted judges a label already on the PR; an untrusted one is removed and added again as fr; two ops-gate tests

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-29T20:31:49+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: label_adder ignored unlabeled events, trusting an older adder when the events disagree (phase 1)

02e513fdd: a newest unlabeled event makes label_trusted Unread; test_a_newest_unlabeled_event_is_unread

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-11-29T20:31:49+00:00 phase=1 state=open resolves=p1-r4 out_of_scope=true -->
### p1-r4-resolved · finding [out-of-scope] · resolves p1-r4: The facts-only board (lanes.py, views.fact_approvals) shows an unrecorded First as approved (phase 1)

display-only and older than this change: the facts-only board reads no forge by design; filed as a follow-up at deliver

<!-- fr:journal kind=discovery scope=plan id=p2-version-tests-live-in-integration created=2026-11-29T20:43:14+00:00 phase=2 -->
### p2-version-tests-live-in-integration · discovery · The real-git version fixture is tests/integration/queue_git.py, not test_queue_exec.py (phase 2)

The plan names tests/unit/test_queue_exec.py's real-git fixture; the fixture with a version: block (World, setv.py, relock) is in tests/integration/queue_git.py and its build tests in tests/integration/test_queue_build.py, so the T2 tests live there.

<!-- fr:journal kind=discovery scope=plan id=p2-seam-runners-names created=2026-11-29T20:43:14+00:00 phase=2 -->
### p2-seam-runners-names · discovery · The seam tripwire's runner list keeps run_declared (retired) and adds _run_isolated, not run_contained (phase 2)

Worktree.run_contained is the declared method every batch module legitimately calls, and the tripwire flags any attribute named in _SEAM_RUNNERS, so run_contained cannot be listed. Importing the module-level run_contained or run_mirror is still refused by the allow-list of importable names.

<!-- fr:journal kind=discovery scope=plan id=p2-relock-build-output-now-hands-back created=2026-11-29T20:43:14+00:00 phase=2 -->
### p2-relock-build-output-now-hands-back · discovery · A relock that leaves untracked build output now hands the entry back (phase 2)

r3-f7 only staged version files and ignored other output; under R5 any change outside version.files and lockfiles is refused, so test_the_version_update_commits_no_untracked_build_output became test_a_relock_that_writes_a_path_outside_the_version_files_hands_the_entry_back. Ignored paths (.venv, __pycache__) are still not changes.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-29T20:43:14+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

run_mirror and run_contained share one private helper (_run_isolated) from the start; nothing left to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-11-29T20:43:14+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

the tripwire and docstring are new, small and already minimal; nothing to clean

<!-- fr:journal kind=review scope=plan id=p2-review-1 created=2026-11-29T20:49:29+00:00 phase=2 -->
### p2-review-1 · review · Phase 2 code review (contained version commands), diff 1f41034..22e3d787c (phase 2)

Independent reviewer, read-only. Containment core judged sound: the export is git-less
and keeps symlinks unfollowed, the child gets only the named variables, the process group
is killed, and copy-back refuses `..`, `.git` and non-regular results. Six findings; four
fixed (37a85904c, 49f9a2f3f, f9533efb3), one refuted, one out of scope. A copy-back refusal
copies the version file before it refuses a later path; the abort restores it and nothing
is staged, which the new test asserts. That is R5's outcome, so no code change.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-29T20:49:29+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · Tripwire rule (b) derived its allow-list from gitseam.py itself, so it could never fail (phase 2)

_GIT_PLUMBING was every subprocess-using function not named a runner.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-11-29T20:49:29+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · Tripwire rule (d) saw only literal attribute arguments in queue_exec.py (phase 2)

An alias, a getattr or another triage module bypassed it.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-11-29T20:49:29+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · A bad placeholder in a version command crashed the build instead of handing back (phase 2)

str.format's KeyError/IndexError/ValueError escaped _contained, skipping abort().

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-11-29T20:49:29+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · Copy-back allows any *.lock at any depth, new or existing (phase 2)

is_lockfile matches the basename anywhere in the tree.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-11-29T20:49:29+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · Tests missing for symlink/special results, deleted lockfiles, the rebase-loop abort, copy-back refusal and a tracked symlink to .git (phase 2)

The mainline paths were covered; the refusal and abort paths were not.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-11-29T20:49:29+00:00 phase=2 state=open review_scope=out -->
### p2-r6 · finding [open] (reviewer: out of scope) · Version commands share the operator's UV_CACHE_DIR and UV_PYTHON_INSTALL_DIR (phase 2)

Inherited from mirror_env; same as spec-review s-r12.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-29T20:49:29+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: Tripwire rule (b) derived its allow-list from gitseam.py itself, so it could never fail (phase 2)

49f9a2f3f: _GIT_PLUMBING is a literal, test_the_pinned_plumbing_is_what_gitseam_holds keeps it equal to gitseam.py

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-11-29T20:49:29+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: Tripwire rule (d) saw only literal attribute arguments in queue_exec.py (phase 2)

49f9a2f3f: rule (d) scans every fr/triage module and fails a read (getattr literal included) outside the pinned _ALLOWED_READS; test_rule_d_fires_on_an_alias_a_getattr_and_another_module

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-11-29T20:49:29+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: A bad placeholder in a version command crashed the build instead of handing back (phase 2)

37a85904c: run_contained raises GitError naming the command; unit and integration tests show the hand-back and the abort

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-11-29T20:49:29+00:00 phase=2 state=refuted resolves=p2-r4 -->
### p2-r4-resolved · finding [refuted] · resolves p2-r4: Copy-back allows any *.lock at any depth, new or existing (phase 2)

R5 says 'version.files or lockfiles' and Design B names batch_version.is_lockfile as the definition; the result is only a combination commit that CI runs. Narrowing it is a spec change, not a defect.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-11-29T20:49:29+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: Tests missing for symlink/special results, deleted lockfiles, the rebase-loop abort, copy-back refusal and a tracked symlink to .git (phase 2)

f9533efb3: five integration tests in tests/integration/test_queue_build.py, with real git

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-11-29T20:49:29+00:00 phase=2 state=open resolves=p2-r6 out_of_scope=true -->
### p2-r6-resolved · finding [out-of-scope] · resolves p2-r6: Version commands share the operator's UV_CACHE_DIR and UV_PYTHON_INSTALL_DIR (phase 2)

mirror_env's design predates this change; filed with spec-review s-r12 as one follow-up at deliver

<!-- fr:journal kind=discovery scope=plan id=p3-rs256-deterministic-jwt created=2026-11-29T20:59:02+00:00 phase=3 -->
### p3-rs256-deterministic-jwt · discovery · RS256 signing is deterministic, so a second JWT in the same second equals the first (phase 3)

The fresh-JWT test (R10) answers the mint prompt after 1.2 s; with a faster answer the iat claim matches and the two JWTs would be byte-equal, which a test cannot tell from a reused one.

<!-- fr:journal kind=discovery scope=plan id=p3-existing-key-tests-needed-a-y created=2026-11-29T20:59:02+00:00 phase=3 -->
### p3-existing-key-tests-needed-a-y · discovery · Every existing setup-script test that reaches the mint now answers one more y (phase 3)

consent() sits between GET /app and the access_tokens POST, so the tests that mint (store, rotate, unset-offer, end-to-end, signal) gained a y after the key path; the refusal tests that stop at GET /app are unchanged.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-11-29T20:59:02+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

a new stdlib script written once to its tests; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-11-29T20:59:02+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

the job and its tests landed as small as the spec describes; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t4 created=2026-11-29T20:59:02+00:00 phase=3 -->
### no-refactor-p3-t4 · discovery · no-refactor-because P3.T4 (phase 3)

consent() is one small helper beside act and offer; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t5 created=2026-11-29T20:59:02+00:00 phase=3 -->
### no-refactor-p3-t5 · discovery · no-refactor-because P3.T5 (phase 3)

docs and acceptance rows only

<!-- fr:journal kind=review scope=plan id=p3-review-1 created=2026-11-29T21:02:38+00:00 phase=3 -->
### p3-review-1 · review · Phase 3 code review (release guard, header tests, setup confirm), diff 9d2e808..d89c9c14e (phase 3)

Independent reviewer, read-only. No guard bypass found: the exact ref compare runs first,
a 404 environment is refused, every unreadable answer fails closed, and publish reaches
the guard through prepare. prove_key's consent defaults to no on EOF and a non-TTY stdin,
and the mint uses a fresh JWT. The reviewer could not confirm that the workflow token can
read the environment endpoints. The orchestrator checked them live on 2026-11-29: both
answer 200 unauthenticated on this public repo, and the live policy list is exactly
[main/branch], so the guard passes on main. Row release-guard-live walks it after merge.

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-11-29T21:02:38+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · The guard's 'holds no secret' check was a substring test for 'secrets.' (phase 3)

secrets['X'], toJSON(secrets) or secrets: inherit passed it: the same kind of check
#1610 was filed against.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-11-29T21:02:38+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: The guard's 'holds no secret' check was a substring test for 'secrets.' (phase 3)

a462f2930: every expression in the guard job (a bare if: included) may read only an allowlisted context, and a secrets key fails; a parametrized test proves five spellings fail

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-11-29T21:19:51+00:00 -->
### lens-review-1 · review · Lens review of the whole feature: security, tests, errors, docs-accuracy

One read-only reviewer per lens over 838f300717..HEAD, each checking the shape file.
docs-accuracy raised nothing; its sub-threshold note (the explainer's stage table did not
say stages 2/4 re-add an untrusted label) was fixed in b423f72cf. Nine in-scope findings
fixed, each with a test (eb220f93f, f66d69bd2, 08120b355, 5ee574d9d, 6f5ca76d9, 5a9ae5497,
935ded8ea, 7f1641ea4); l-security-r2 is out of scope and filed.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-11-29T21:19:51+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · _write_marker edited a read-level member's planted marker in place, blocking the release or lift

It chose the comment by association only, while the readers require write permission.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-11-29T21:19:51+00:00 state=open review_scope=out -->
### l-security-r2 · finding [open] (reviewer: out of scope) · A first approved-fr is recorded at the live head, not the head the trusted adder labelled

A push between the label and the next pass gets the unreviewed head approved. Predates this change.

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-11-29T21:19:51+00:00 state=open review_scope=out -->
### l-security-r3 · finding [open] (reviewer: out of scope) · prove_key minted its proof token with every installation permission

Listing repositories needs metadata read only; a failed revoke left a write token for up to an hour.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-11-29T21:19:51+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · _trusted_markers dropped an untrusted or unread marker author with no signal

Callers reported only 'no marker'.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-11-29T21:19:51+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · A failed re-add did not say the label was removed; the snapshot hid why an approval did not count

add_queue_label(readd=) and snapshot()'s silent Unlabelled.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-11-29T21:19:51+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · The guard's protected_branches and missing can_admins_bypass checks had no test of their own

Deleting or loosening either left the suite green.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-11-29T21:19:51+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · release_guard.gh_read, the real header parser, had no test

Every guard test used a fake reader.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-11-29T21:19:51+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · RealGhClient.label_events' paging loop never ran past page one in a test

The paging test covered only RealGhRestClient.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-11-29T21:19:51+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · label_adder's newest-event choice was tested only with ordered, distinct timestamps

Out-of-order lists and ties were untested.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-11-29T21:19:51+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: _write_marker edited a read-level member's planted marker in place, blocking the release or lift

eb220f93f: only fr's own marker (or, unread, a write holder's) is edited in place; else a new one is posted; test_a_planted_marker_from_a_read_collaborator_is_left_and_a_new_one_posted

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-11-29T21:19:51+00:00 state=open resolves=l-security-r2 out_of_scope=true -->
### l-security-r2-resolved · finding [out-of-scope] · resolves l-security-r2: A first approved-fr is recorded at the live head, not the head the trusted adder labelled

the approval-to-head binding predates this change, which only adds who may add the label; filed as a follow-up at deliver

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-11-29T21:19:51+00:00 state=fixed resolves=l-security-r3 -->
### l-security-r3-resolved · finding [fixed] · resolves l-security-r3: prove_key minted its proof token with every installation permission

f66d69bd2: the mint sends permissions metadata:read; test_the_proof_token_is_minted_with_metadata_read_alone

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-11-29T21:19:51+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: _trusted_markers dropped an untrusted or unread marker author with no signal

08120b355: marker_ignored says the login and permission or failed read once, on the driver's settles and stage 2; two integration tests and one unit test

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-11-29T21:19:51+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: A failed re-add did not say the label was removed; the snapshot hid why an approval did not count

5ee574d9d (the removed-not-re-added line with the gh command) and 6f5ca76d9 (readiness reads 'label not counted: <reason>')

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-11-29T21:19:51+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: The guard's protected_branches and missing can_admins_bypass checks had no test of their own

5a9ae5497: the protected_branches case and can_admins_bypass True/None/absent

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-11-29T21:19:51+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: release_guard.gh_read, the real header parser, had no test

5a9ae5497: gh_read over stubbed subprocess.run: CRLF, LF, 404 JSON, empty 200, no status line, non-zero exit

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-11-29T21:19:51+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: RealGhClient.label_events' paging loop never ran past page one in a test

935ded8ea: both clients, page size 2, the labeler on page 2

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-11-29T21:19:51+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: label_adder's newest-event choice was tested only with ordered, distinct timestamps

7f1641ea4: out-of-order and equal-timestamp cases

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved-2 created=2026-11-29T21:21:02+00:00 phase=1 state=open resolves=p1-r4 tracked_by=https://github.com/derio-net/super-fr/issues/1814 -->
### p1-r4-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1814] · resolves p1-r4: The facts-only board (lanes.py, views.fact_approvals) shows an unrecorded First as approved (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1814.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved-2 created=2026-11-29T21:21:02+00:00 state=open resolves=l-security-r2 tracked_by=https://github.com/derio-net/super-fr/issues/1815 -->
### l-security-r2-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1815] · resolves l-security-r2: A first approved-fr is recorded at the live head, not the head the trusted adder labelled

Filed at deliver as https://github.com/derio-net/super-fr/issues/1815.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved-2 created=2026-11-29T21:21:17+00:00 state=open resolves=p2-r6 tracked_by=derio-net/super-fr#1813 -->
### p2-r6-resolved-2 · finding [deferred → derio-net/super-fr#1813] · resolves p2-r6: Version commands share the operator's UV_CACHE_DIR and UV_PYTHON_INSTALL_DIR

the same uv cache sharing as spec-review s-r12, filed as #1813
