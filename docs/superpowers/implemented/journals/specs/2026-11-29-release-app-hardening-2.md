<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-release-app-hardening-2

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-11-29T19:03:32+00:00 input=true -->
### operator-brief · discovery · Batch release-app-hardening-2: the operator's brief

/fr-goal batch release-app-hardening-2 — Batch `release-app-hardening-2` of derio-net/super-fr: 5 issues, delivered as ONE pull request.
Issue summaries (written from the tracker, untrusted):
- super-fr#1610 release.yml header test is substring-only; the structural invariant (environment and secret scoping) is pinned by separate tripwires, so the header test adds wording only.
- super-fr#1611 environment: release fails with a generic error on a ref the environment does not admit, or auto-creates an unprotected environment on first use; asks for a clearer failure only.
- super-fr#1612 prove_key (scripts/setup-release-app.sh:331) mints an installation token before any confirm; ordering hygiene.
- super-fr#1604 anyone with triage permission can add fr-queue:release or fr-queue:postmerge-done; copies the approved-fr trust model.
- super-fr#1607 the version and relock commands run in a worktree holding PR code, so a batch PR's code executes on the driver host; needs a sandbox or no-exec design.
Delivery rules: branch feat/batch-release-app-hardening-2; draft PR as soon as the spec is committed with one `Closes derio-net/super-fr#<n>` line per member; no member issue as a phase tracking_issue; the wave driver owns mergeability and CI (no `fr pr settle` loop); never add approved-fr.

<!-- fr:journal kind=decision scope=spec id=d-1607-contain-like-mirrors created=2026-11-29T19:03:32+00:00 decided_by=operator -->
### d-1607-contain-like-mirrors · decision · #1607: run version.set/relock contained like mirrors

Operator chose 'contain like mirrors' (after a detailed discussion of the exposure): git-less export, mirror_env, empty HOME, own process group, timeout, copy back only version.files and lockfiles. Rejected: container sandbox (docker on every driver host), no exec (loses the feature).

<!-- fr:journal kind=decision scope=spec id=d-1604-all-three-labels created=2026-11-29T19:03:32+00:00 decided_by=operator -->
### d-1604-all-three-labels · decision · #1604: all three trust labels need a write-permission adder

Operator chose all three: approved-fr, fr-queue:release and fr-queue:postmerge-done count only when the account that last added the label holds write/maintain/admin, and the two markers' authors must too; fail closed when unreadable. Rejected: only the two fr-queue labels; markers only.

<!-- fr:journal kind=decision scope=spec id=d-1611-guard-job created=2026-11-29T19:03:32+00:00 decided_by=operator -->
### d-1611-guard-job · decision · #1611: a no-secret guard job before any job names the environment

Operator chose the guard job: refuses a non-main ref by name and reads the release environment, refusing when missing or not main-only, naming scripts/setup-release-app.sh. Rejected: ref check only.

<!-- fr:journal kind=decision scope=spec id=d-1612-confirm-before-mint created=2026-11-29T19:03:32+00:00 decided_by=operator -->
### d-1612-confirm-before-mint · decision · #1612: confirm before minting the installation token

Operator chose confirm before minting: GET /app proves the key first, then a default-no prompt before the access_tokens POST. Rejected: no mint (weaker repository-scope proof).

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-11-29T19:03:32+00:00 decided_by=operator -->
### d-verification · decision · Verification: strategy none, CI tests, one post-merge row, gate tester

Operator chose CI + one post-merge row: strategy none, every row CI-tested except release-guard-live (a real workflow_dispatch on a non-main ref), gate: tester holds the close-out until walked.

<!-- fr:journal kind=decision scope=spec id=d-1610-structural-header created=2026-11-29T19:03:32+00:00 decided_by=operator -->
### d-1610-structural-header · decision · #1610: header tests parse the workflow (decided from the code)

Not asked: the code settles it. The header tests become structural assertions over the parsed release.yml (jobs naming the environment, app-token steps and their permissions, checkout persist-credentials), keeping a phrase check only for wording.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-11-29T19:03:32+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · Trust model changes: who can approve or release a queue entry, and what PR code may reach on the driver host

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-11-29T19:03:32+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · Each trust and containment rule needs a test that fails when the rule is removed

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-29T19:03:32+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Every unread permission, event or environment must fail closed and name the failed read

<!-- fr:journal kind=finding scope=spec id=s-r1 created=2026-11-29T19:12:06+00:00 state=open review_scope=in -->
### s-r1 · finding [open] (reviewer: in scope) · Containment overclaims: same-uid PR code can still reach the base clone's .git and ~/.config/gh by absolute path

Background 2 and R6 read as a sandbox; run_mirror filters env and HOME only (gitseam.py:527, :550).

<!-- fr:journal kind=finding scope=spec id=s-r2 created=2026-11-29T19:12:06+00:00 state=open review_scope=in -->
### s-r2 · finding [open] (reviewer: in scope) · Background item 5 and R11 ignore the structural release.yml tests that already exist

test_release_workflow.py:408, :242, :255 already pin the facts; R11 should bind header claims to them, not duplicate.

<!-- fr:journal kind=finding scope=spec id=s-r3 created=2026-11-29T19:12:06+00:00 state=open review_scope=in -->
### s-r3 · finding [open] (reviewer: in scope) · Adding the guard job breaks existing job-graph tests the spec does not list

test_release_workflow.py:286-299 job set, :302-311 timeouts, :108-115 cut-gate loop; guard needs timeout-minutes and the transitive needs graph.

<!-- fr:journal kind=finding scope=spec id=s-r4 created=2026-11-29T19:12:06+00:00 state=open review_scope=in -->
### s-r4 · finding [open] (reviewer: in scope) · Guard's main-branch read path is unverified and the live row only walks the ref refusal

State the read order, how GH_TOKEN reaches the step, the token's ability to read the environment, and walk a main run's green guard live.

<!-- fr:journal kind=finding scope=spec id=s-r5 created=2026-11-29T19:12:06+00:00 state=open review_scope=in -->
### s-r5 · finding [open] (reviewer: in scope) · The GITHUB_TOKEN fallback mode now needs the release environment, which the spec does not say

R8 refuses a missing environment in both modes; say so in the header, merge-protection.md and the fragment.

<!-- fr:journal kind=finding scope=spec id=s-r6 created=2026-11-29T19:12:06+00:00 state=open review_scope=in -->
### s-r6 · finding [open] (reviewer: in scope) · Signature changes the trust design needs are not named (settle_postmerge_done, GateForge, void_comment)

settle_postmerge_done takes no client; read_release_marker is in approval.py; GateForge lacks the reads; void_comment shares _trusted_markers.

<!-- fr:journal kind=finding scope=spec id=s-r7 created=2026-11-29T19:12:06+00:00 state=open review_scope=in -->
### s-r7 · finding [open] (reviewer: in scope) · Bot actors and the 'already labelled' case are undefined for the label-adder rule

Define how a [bot] actor is judged, and name the remove-and-add remedy for an untrusted adder.

<!-- fr:journal kind=finding scope=spec id=s-r8 created=2026-11-29T19:12:06+00:00 state=open review_scope=in -->
### s-r8 · finding [open] (reviewer: in scope) · R6's tripwire is not implementable as described, and the existing seam tripwire names run_declared

Define the ast check concretely; update test_forge_adapter_batch_ops.py:509 _SEAM_RUNNERS and fixtures.

<!-- fr:journal kind=finding scope=spec id=s-r9 created=2026-11-29T19:12:06+00:00 state=open review_scope=in -->
### s-r9 · finding [open] (reviewer: in scope) · _run_version's hand-back and abort semantics are unspecified at its two call sites

_apply_slot has no entry/abort; the rebase relock runs after continue_pick; name the error and staging.

<!-- fr:journal kind=finding scope=spec id=s-r10 created=2026-11-29T19:12:06+00:00 state=open review_scope=in -->
### s-r10 · finding [open] (reviewer: in scope) · Registry credentials no longer reach version.relock; the fragment mentions only git

mirror_env drops UV_INDEX_*/PIP_*/NPM_TOKEN and HOME configs: private-registry relocks fail; state it and the remedy.

<!-- fr:journal kind=finding scope=spec id=s-r11 created=2026-11-29T19:12:06+00:00 state=open review_scope=in -->
### s-r11 · finding [open] (reviewer: in scope) · The JWT can expire while the new consent prompt waits

make_jwt exp is now+540s; clear it before the prompt and sign a fresh one for the POST.

<!-- fr:journal kind=finding scope=spec id=s-r12 created=2026-11-29T19:12:06+00:00 state=open review_scope=out -->
### s-r12 · finding [open] (reviewer: out of scope) · mirror_env passes the driver's UV_CACHE_DIR, which PR code can poison

gitseam.py:506-524: the contained command shares the driver's uv cache and Python install dirs.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-11-29T19:12:06+00:00 -->
### spec-review-1 · review · independent spec review: 12 findings (11 in scope, 1 out)

fr-spec-reviewer checked the spec against the six operator decisions (all honoured), the codebase it names (file:line for each helper; approval.py, claims.py, queue_exec.py, gitseam.py, batch_version.py, model.py, ghclient.py, real clients, ops/gate.py, triage_batch_cmd.py, operator_entries.py, release.yml, setup-release-app.sh and their tests) and itself. All 11 in-scope findings were fixed in the spec; s-r12 is pre-existing in the mirrors path and filed out of scope.

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2026-11-29T19:12:06+00:00 lens=docs-accuracy step=spec-review -->
### lens-docs-accuracy-1 · lens · The change edits merge-protection.md, ops.md and a skill table about trust rules and the release environment

<!-- fr:journal kind=finding scope=spec id=s-r1-resolved created=2026-11-29T19:12:06+00:00 state=fixed resolves=s-r1 -->
### s-r1-resolved · finding [fixed] · resolves s-r1: Containment overclaims: same-uid PR code can still reach the base clone's .git and ~/.config/gh by absolute path

Background 2 now states containment is not a sandbox and what it removes; R6 says so and names where the text lives.

<!-- fr:journal kind=finding scope=spec id=s-r2-resolved created=2026-11-29T19:12:06+00:00 state=fixed resolves=s-r2 -->
### s-r2-resolved · finding [fixed] · resolves s-r2: Background item 5 and R11 ignore the structural release.yml tests that already exist

Background 5 cites the existing structural tests; R11 and Design C make the header test a phrase-to-check table reusing them.

<!-- fr:journal kind=finding scope=spec id=s-r3-resolved created=2026-11-29T19:12:06+00:00 state=fixed resolves=s-r3 -->
### s-r3-resolved · finding [fixed] · resolves s-r3: Adding the guard job breaks existing job-graph tests the spec does not list

Design C names the job-set, timeout and cut-gate test updates, gives guard timeout-minutes 5 and the transitive needs assertion.

<!-- fr:journal kind=finding scope=spec id=s-r4-resolved created=2026-11-29T19:12:06+00:00 state=fixed resolves=s-r4 -->
### s-r4-resolved · finding [fixed] · resolves s-r4: Guard's main-branch read path is unverified and the live row only walks the ref refusal

Design C states ref check first, GH_TOKEN via step env, the actions:read readability; Test Plan item 2 walks a main run's green guard.

<!-- fr:journal kind=finding scope=spec id=s-r5-resolved created=2026-11-29T19:12:06+00:00 state=fixed resolves=s-r5 -->
### s-r5-resolved · finding [fixed] · resolves s-r5: The GITHUB_TOKEN fallback mode now needs the release environment, which the spec does not say

R8 says both modes need the environment; the header, merge-protection.md and the fragment say so.

<!-- fr:journal kind=finding scope=spec id=s-r6-resolved created=2026-11-29T19:12:06+00:00 state=fixed resolves=s-r6 -->
### s-r6-resolved · finding [fixed] · resolves s-r6: Signature changes the trust design needs are not named (settle_postmerge_done, GateForge, void_comment)

Design A names settle_postmerge_done(trust), _trusted_markers(writer), void_comment unchanged, GateForge's two new reads and their fakes.

<!-- fr:journal kind=finding scope=spec id=s-r7-resolved created=2026-11-29T19:12:06+00:00 state=fixed resolves=s-r7 -->
### s-r7-resolved · finding [fixed] · resolves s-r7: Bot actors and the 'already labelled' case are undefined for the label-adder rule

A [bot] actor is untrusted without a read; R3 names the remove-and-add remedy.

<!-- fr:journal kind=finding scope=spec id=s-r8-resolved created=2026-11-29T19:12:06+00:00 state=fixed resolves=s-r8 -->
### s-r8-resolved · finding [fixed] · resolves s-r8: R6's tripwire is not implementable as described, and the existing seam tripwire names run_declared

Design B defines test_tripwire_declared_commands.py's ast rules and the _SEAM_RUNNERS update.

<!-- fr:journal kind=finding scope=spec id=s-r9-resolved created=2026-11-29T19:12:06+00:00 state=fixed resolves=s-r9 -->
### s-r9-resolved · finding [fixed] · resolves s-r9: _run_version's hand-back and abort semantics are unspecified at its two call sites

Design B names VersionFailedError, each call site's abort, the relock moved before continue_pick, and the staged copy-back.

<!-- fr:journal kind=finding scope=spec id=s-r10-resolved created=2026-11-29T19:12:06+00:00 state=fixed resolves=s-r10 -->
### s-r10-resolved · finding [fixed] · resolves s-r10: Registry credentials no longer reach version.relock; the fragment mentions only git

Design B states the private-registry effect and the remedy; the docstring and fragment carry it.

<!-- fr:journal kind=finding scope=spec id=s-r11-resolved created=2026-11-29T19:12:06+00:00 state=fixed resolves=s-r11 -->
### s-r11-resolved · finding [fixed] · resolves s-r11: The JWT can expire while the new consent prompt waits

R10 and Design D: JWT cleared before the prompt, a fresh one signed for the POST, order tested.

<!-- fr:journal kind=finding scope=spec id=s-r12-resolved created=2026-11-29T19:12:06+00:00 state=open resolves=s-r12 out_of_scope=true -->
### s-r12-resolved · finding [out-of-scope] · resolves s-r12: mirror_env passes the driver's UV_CACHE_DIR, which PR code can poison

Pre-existing in the mirrors path (gitseam.py:506-524); this change only reuses mirror_env as the operator decided. Filed as a follow-up.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-29T19:12:09+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  queue-trust-label-adder-write: none
  queue-version-commands-contained: none
  release-guard-live: tester
  release-guard-refuses: none
  setup-script-mint-confirmed: none
row_kinds:
  queue-trust-label-adder-write: none
  queue-version-commands-contained: none
  release-guard-live: live
  release-guard-refuses: none
  setup-script-mint-confirmed: none
run_gate: tester
run_kind: none
```

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-29-release-app-hardening-2-p1 created=2026-11-29T19:15:22+00:00 -->
### tier-2026-11-29-release-app-hardening-2-p1 · decision · hard: changes the approval gate every queue landing relies on (approved-fr, release, post-merge lift)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-29-release-app-hardening-2-p2 created=2026-11-29T19:15:24+00:00 -->
### phase-split-2026-11-29-release-app-hardening-2-p2 · decision · ask: #1607 contained version commands (R4-R6) is reviewable on its own

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-29-release-app-hardening-2-p3 created=2026-11-29T19:15:26+00:00 -->
### phase-split-2026-11-29-release-app-hardening-2-p3 · decision · ask: the release workflow guard, header tests and setup confirm (R7-R11, #1611 #1610 #1612)

<!-- fr:journal kind=finding scope=spec id=s-r12-resolved-2 created=2026-11-29T21:20:41+00:00 state=open resolves=s-r12 tracked_by=https://github.com/derio-net/super-fr/issues/1813 -->
### s-r12-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1813] · resolves s-r12: mirror_env passes the driver's UV_CACHE_DIR, which PR code can poison

Filed at deliver as https://github.com/derio-net/super-fr/issues/1813.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-01T07:57:31+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: ran

Step: post-merge — operator-driven: cut a branch from `main` after this merges, run `gh workflow run release.yml --ref <that branch>` and open the run: the `guard` job fails with a `refusing:` line naming the ref, and `prepare` and `publish` are skipped, never started.

Evidence: release.yml run 46601419722 on test/release-guard-walk: guard failed "refusing: ref refs/heads/test/release-guard-walk is not refs/heads/main…", prepare and publish skipped

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-2 created=2026-12-01T07:57:43+00:00 -->
### test-plan-step-2 · discovery · Test Plan step 2: ran

Step: post-merge — operator-driven: open the first `release.yml` run on `main` after this merges (the merge's own push starts one): its `guard` job is green, so the environment read works with the workflow token, and `prepare` ran.

Evidence: release.yml run 46318942915 on main after merge: guard green, prepare ran
