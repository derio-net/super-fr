<!-- fr:journal-schema=4 -->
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
