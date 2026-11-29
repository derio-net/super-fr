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
