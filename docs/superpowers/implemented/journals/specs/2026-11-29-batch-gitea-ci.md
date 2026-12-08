<!-- fr:journal-schema=5 -->
# Journal: 2026-11-29-batch-gitea-ci

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-11-28T23:32:08+00:00 input=true -->
### brief · discovery · Operator brief: triage batch gitea-ci (#1690, #1590)

/fr-goal batch gitea-ci. Batch `gitea-ci` of derio-net/super-fr: 2 issues, one PR.
Batch title: Gitea CI scaffold blockers.
#1690: Gitea acceptance-report scaffold: the matrix job always fails at
upload-artifact v4 ('not supported on GHES'). The Gitea `acceptance-report` scaffold
pins `actions/upload-artifact` v4.6.2 (`packages/fr/src/fr/acceptance/scaffold.py:619`),
which refuses any non-github.com server as GHES, so the `matrix` job fails on every
Gitea run. Found in the post-merge walk of #1548 on a throwaway local Gitea 1.24.x
with act_runner v0.6.1; expected a green matrix job (v3 upload, a Gitea-capable
upload action, or continue-on-error).
#1590: In CI, a Gitea checkout with a default branch outside main/master/trunk/develop
has no default ref, so the check refuses (`acceptance/amend.py:322-336`); fix by
resolving the default branch from the forge or `.fr` settings.
Delivery: branch feat/batch-gitea-ci, draft PR once the spec is committed, closing
both issues; no member issue as a phase tracking_issue; the wave driver owns
mergeability and CI; never add approved-fr.

<!-- fr:journal kind=decision scope=spec id=q1-gitea-upload created=2026-11-28T23:32:08+00:00 decided_by=operator -->
### q1-gitea-upload · decision · #1690: drop the build and upload steps from the Gitea template

Operator chose dropping the upload over pinning upload-artifact v3.2.1 (node16, deprecated) or keeping v4 under continue-on-error. The job summary carries the report.

<!-- fr:journal kind=decision scope=spec id=q2-branch-source created=2026-11-28T23:32:08+00:00 decided_by=operator -->
### q2-branch-source · decision · #1590: learn the default branch from the CI's own metadata

Operator chose CI metadata (CI_DEFAULT_BRANCH, else repository.default_branch in $GITHUB_EVENT_PATH), in CI only, used only when the remote-tracking ref exists, over a .fr setting, a forge API call, or a scaffold-only set-head.

<!-- fr:journal kind=decision scope=spec id=q3-fix-scope created=2026-11-28T23:32:08+00:00 decided_by=operator -->
### q3-fix-scope · decision · #1590: the new source goes into the shared resolver fr.git.remote_default_ref

Operator chose the shared resolver (every caller, between <remote>/HEAD and the well-known names) over the acceptance check alone.

<!-- fr:journal kind=decision scope=spec id=q4-verification created=2026-11-28T23:32:08+00:00 decided_by=operator -->
### q4-verification · decision · Verification: strategy candidate, CI-tested rows, a post-merge Gitea walk, gate tester

Operator chose candidate plus a post-merge walk on a throwaway Gitea with a non-standard default branch, gate tester, over an ungated walk or CI tests only.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-28T23:32:08+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · R5: a malformed event file or bad name must never raise inside a resolver ~20 callers share

<!-- fr:journal kind=finding scope=spec id=s-r1 created=2026-11-28T23:37:24+00:00 state=open review_scope=in -->
### s-r1 · finding [open] (reviewer: in scope) · The CI name is applied to whatever repo is asked, not only the repo CI checked out

Each source is now bound to its checkout directory (CI_PROJECT_DIR, GITHUB_WORKSPACE): R3, R4, Design, Test Plan second-repository case.

<!-- fr:journal kind=finding scope=spec id=s-r2 created=2026-11-28T23:37:24+00:00 state=open review_scope=in -->
### s-r2 · finding [open] (reviewer: in scope) · --refresh-ci treats a no-debt Gitea scaffold as foreign

scaffold.py:928 _FR_STEP needs `fr acceptance digest` or `fr debt issue`; a no-debt Gitea matrix job has neither. Fixed by R10.

<!-- fr:journal kind=finding scope=spec id=s-r3 created=2026-11-28T23:37:24+00:00 state=open review_scope=in -->
### s-r3 · finding [open] (reviewer: in scope) · Docs pages covering the changed code are not in the Design; docs-currency.md's account of the base becomes wrong

Design and Design shape now name docs/docs-currency.md:109-111 and the two acceptance pages.

<!-- fr:journal kind=finding scope=spec id=s-r4 created=2026-11-28T23:37:24+00:00 state=open review_scope=in -->
### s-r4 · finding [open] (reviewer: in scope) · Importing fr.artifacts.trigger from fr.git pulls typer and the migration registry into a leaf module

R9 moves CI_ENV_VARS and in_ci to the leaf fr/ci_env.py; trigger re-exports.

<!-- fr:journal kind=finding scope=spec id=s-r5 created=2026-11-28T23:37:24+00:00 state=open review_scope=in -->
### s-r5 · finding [open] (reviewer: in scope) · The Test Plan does not test R8's message or R5's empty and non-string cases

Test Plan bullet 2 now names both.

<!-- fr:journal kind=finding scope=spec id=s-r6 created=2026-11-28T23:37:24+00:00 state=open review_scope=in -->
### s-r6 · finding [open] (reviewer: in scope) · git check-ref-format --branch expands @{-N}; output must equal input

R5 and Design: refuse a leading '-', accept only exit 0 with output equal to the input; @{-1} in the test.

<!-- fr:journal kind=finding scope=spec id=s-r7 created=2026-11-28T23:37:24+00:00 state=open review_scope=in -->
### s-r7 · finding [open] (reviewer: in scope) · The module comment above the Gitea template still says the report is built and uploaded

Design rewrites scaffold.py:190-195.

<!-- fr:journal kind=finding scope=spec id=s-r8 created=2026-11-28T23:37:24+00:00 state=open review_scope=in -->
### s-r8 · finding [open] (reviewer: in scope) · The test conftest does not scrub GITHUB_EVENT_PATH or CI_DEFAULT_BRANCH

Design: the autouse scrub removes the four new variables.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-11-28T23:37:24+00:00 -->
### spec-review-1 · review · independent spec review: 8 findings, all in scope, all fixed

fr-spec-reviewer (separate context) verified q1-q4 are honoured and checked every cited file:line and the 19 remote_default_ref call sites. s-r1..s-r8 fixed in the spec (R4 binding, R9 leaf module, R10 refresh recognition, test isolation, docs, message and validation detail).

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-11-28T23:37:24+00:00 lens=simplicity step=spec-review -->
### lens-simplicity-1 · lens · the CI source's binding to its own checkout and the moved CI-detection module should stay minimal

<!-- fr:journal kind=finding scope=spec id=s-r1-resolved created=2026-11-28T23:37:24+00:00 state=fixed resolves=s-r1 -->
### s-r1-resolved · finding [fixed] · resolves s-r1: The CI name is applied to whatever repo is asked, not only the repo CI checked out

R3/R4 bind each pair to CI_PROJECT_DIR / GITHUB_WORKSPACE.

<!-- fr:journal kind=finding scope=spec id=s-r2-resolved created=2026-11-28T23:37:24+00:00 state=fixed resolves=s-r2 -->
### s-r2-resolved · finding [fixed] · resolves s-r2: --refresh-ci treats a no-debt Gitea scaffold as foreign

R10 widens _FR_STEP to fr acceptance check.

<!-- fr:journal kind=finding scope=spec id=s-r3-resolved created=2026-11-28T23:37:24+00:00 state=fixed resolves=s-r3 -->
### s-r3-resolved · finding [fixed] · resolves s-r3: Docs pages covering the changed code are not in the Design; docs-currency.md's account of the base becomes wrong

Docs paragraph and Design shape entries added.

<!-- fr:journal kind=finding scope=spec id=s-r4-resolved created=2026-11-28T23:37:24+00:00 state=fixed resolves=s-r4 -->
### s-r4-resolved · finding [fixed] · resolves s-r4: Importing fr.artifacts.trigger from fr.git pulls typer and the migration registry into a leaf module

R9: fr/ci_env.py leaf, trigger re-exports.

<!-- fr:journal kind=finding scope=spec id=s-r5-resolved created=2026-11-28T23:37:24+00:00 state=fixed resolves=s-r5 -->
### s-r5-resolved · finding [fixed] · resolves s-r5: The Test Plan does not test R8's message or R5's empty and non-string cases

Test Plan names R8's line, empty CI_DEFAULT_BRANCH and a non-string value.

<!-- fr:journal kind=finding scope=spec id=s-r6-resolved created=2026-11-28T23:37:24+00:00 state=fixed resolves=s-r6 -->
### s-r6-resolved · finding [fixed] · resolves s-r6: git check-ref-format --branch expands @{-N}; output must equal input

R5 states exit 0 plus output equal to input and no leading '-'.

<!-- fr:journal kind=finding scope=spec id=s-r7-resolved created=2026-11-28T23:37:24+00:00 state=fixed resolves=s-r7 -->
### s-r7-resolved · finding [fixed] · resolves s-r7: The module comment above the Gitea template still says the report is built and uploaded

Design rewrites the module comment.

<!-- fr:journal kind=finding scope=spec id=s-r8-resolved created=2026-11-28T23:37:24+00:00 state=fixed resolves=s-r8 -->
### s-r8-resolved · finding [fixed] · resolves s-r8: The test conftest does not scrub GITHUB_EVENT_PATH or CI_DEFAULT_BRANCH

Design adds the four variables to the conftest scrub.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-28T23:37:26+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  ci-default-branch-source: none
  gitea-ci-walk: tester
  gitea-scaffold-no-upload: none
row_kinds:
  ci-default-branch-source: none
  gitea-ci-walk: live
  gitea-scaffold-no-upload: none
run_gate: tester
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-01T08:09:23+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: ran

Step: pre-merge — CI: the Gitea golden files carry no build or upload step, and the pin table has no Gitea upload-artifact entry; `--refresh-ci` rewrites a no-debt Gitea file that carries the old upload step, and still leaves a foreign file alone (row `gitea-scaffold-no-upload`).

Evidence: https://github.com/derio-net/super-fr/pull/1797#issuecomment-7304782097

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-2 created=2026-12-01T08:09:23+00:00 -->
### test-plan-step-2 · discovery · Test Plan step 2: ran

Step: pre-merge — CI: in a fake CI environment, `remote_default_ref` resolves `CI_DEFAULT_BRANCH`, then the event file's `repository.default_branch`; an empty `CI_DEFAULT_BRANCH` falls through to the event file; it ignores a name with no remote-tracking ref, a second repository whose toplevel is not the pair's directory, a malformed file, a non-string value, and the invalid names `@{-1}`, `-x` and `a..b`; `<remote>/HEAD` still wins; outside CI nothing changes; a moved ref invalidates the cache; the acceptance check's refusal line names the CI source; `fr.git` does not import `fr.artifacts` (row `ci-default-branch-source`).

Evidence: https://github.com/derio-net/super-fr/pull/1797#issuecomment-7304782097

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-3 created=2026-12-01T08:09:23+00:00 -->
### test-plan-step-3 · discovery · Test Plan step 3: ran

Step: post-merge — operator-driven: on a throwaway Gitea with act_runner, create a repo whose default branch is `dev`, run `fr acceptance init --with-ci` with the released fr, push, and see the `matrix` job go green on push and on a pull request into `dev`. Record the walk on `gitea-ci-walk` (rows: gitea-ci-walk).

Evidence: https://github.com/derio-net/super-fr/pull/1797#issuecomment-7304782097
