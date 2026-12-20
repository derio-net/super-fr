<!-- fr:journal-schema=6 -->
# Journal: 2026-12-quiet-config-trust

<!-- fr:journal kind=discovery scope=spec id=owner-brief created=2026-12-20T17:03:34+00:00 input=true -->
### owner-brief · discovery · Upstream 2142 operator brief

Target fr-config (executable settings and profiles), not fr (artifact storage). Please confirm the distinction in the issue, including what guarantees apply to fr itself. For private repos where the default branch allows direct pushes, support explicit owner opt-in outside fr-config to equivalent trust. Preserve strict defaults; no silent downgrade for protected or unknown policies. Include tests and user-facing guidance. This is upstream work only; no consumer changes or rollout authorized.

<!-- fr:journal kind=decision scope=spec id=owner-identity created=2026-12-20T17:03:34+00:00 decided_by=operator -->
### owner-identity · decision · Personal owner or active organization owner

Question 1: personal-or-active-org-owner. Recheck GitHub.com authenticated ownership, canonical host/repo, numeric repository, owner and user IDs, and actual default branch on use. Store the private grant under ~/.config/fr outside checkouts. Require current private active status and affirmative unprotected default and fr-config branches, covering classic protection and rulesets.

<!-- fr:journal kind=decision scope=spec id=exact-tip created=2026-12-20T17:03:34+00:00 decided_by=operator -->
### exact-tip · decision · Authorize one exact full commit only

Question 2: exact-tip. A different fr-config tip requires a new grant. No reliance on local copies, cached or --no-fetch evidence. Policy bootstrap must be independent of profiles.

<!-- fr:journal kind=decision scope=spec id=independent-checks created=2026-12-20T17:03:34+00:00 decided_by=operator -->
### independent-checks · decision · Keep state routing, label writes and dispatch pins protected-only

Question 3: protected-only. Apply the exception to profiles, workflows, strategies, guarded CI, ops and triage execution settings, not routing private triage state or writing the CI request label. Preserve independent protection and privacy checks. No wave-driver changes.

<!-- fr:journal kind=decision scope=spec id=verification-choice created=2026-12-20T17:03:34+00:00 decided_by=operator -->
### verification-choice · decision · Disposable candidate scenario and CI

Question 4: candidate-ci. Devcontainer disposable fixtures, tests: ci, security/errors/tests reviews and no post-merge action. No consumer probes, rollout or live policy/grant changes.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-20T17:03:34+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · Check authority isolation and immutable content across consumers

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-20T17:03:34+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Check fail-closed eligibility and actionable degradation

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-20T17:03:34+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · Check negative cases and installed consumer behavior

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-20T17:09:23+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The verification contract omits the operator's devcontainer requirement

check: decisions
evidence: decision verification-choice; spec R8 and Verification
scope: The operator selected the environment and evidence mode for this change.
State the devcontainer requirement and tests: ci explicitly, retaining candidate and no post-merge action.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-20T17:09:23+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The checkout guard cannot establish which collected triage commands it authorizes

check: codebase
evidence: decisions exact-tip and independent-checks; packages/fr/src/fr/config/protection.py:572; packages/fr/src/fr/triage/wave_driver_recovery.py:509-518; packages/fr/src/fr/triage/wave_driver_queue.py:335-340; packages/fr/src/fr/triage/wave_driver_reach.py:100-130
scope: Owner authority must cover the actual guarded values without changing the wave driver.
refusal_at does not receive collected values. Comparing facts to a mutable ref is insufficient. Bind values at a provenance or content comparison boundary and test old facts against a newly granted different tip in the same process.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-20T17:09:23+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Immutable override selection must cover file discovery as well as file bytes

check: codebase
evidence: packages/fr/src/fr/workflow/resolve.py:134-149; packages/fr/src/fr/verification/resolve.py:82-91,106-113; packages/fr/src/fr/config/degraded.py:65-85
scope: Guarded-byte lookup alone cannot deliver exact-tip workflow and strategy behavior.
Both resolvers first require a local file, and the strategy resolver reads twice and asserts success. Discover and consume one authorized result.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-20T17:09:23+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Settings sync is not unconditionally enforcement-only

check: codebase
evidence: packages/fr/src/fr/commands/settings_cmd.py:622-641,677-696
scope: The spec contradicts its instruction to preserve existing behavior.
Only pre-transition sync without --expect requires enforcement. Preserve explicit confirmation and retirement.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-20T17:09:23+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · Define how no-fetch reaches guarded reads that precede placement fetching

check: consistency
evidence: packages/fr/src/fr/commands/run_cmd.py:1315-1320,1358-1373; packages/fr/src/fr/placement/quiet.py:1422-1457; packages/fr/src/fr/config/protection.py:443-459
scope: Stale evidence is explicitly forbidden.
Workflow resolution precedes placement no-fetch. Specify and test the behavior of an independent fresh read and a populated cache.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-20T17:09:23+00:00 -->
### spec-review · review · independent spec review: 5 findings

verified:
- spec-journal.md:7-22 and acceptance.yaml:10-37 — operator choices, rows and scenario.
- packages/fr/src/fr/cli.py:185 and artifacts/trigger.py:114 — settings group and exemption.
- packages/fr/src/fr/config/space.py:51,267,461,519 and config/protection.py:60-75,111,187-210,278-313,372-392,418-428,548-579 — placement, factual rules and guards.
- packages/fr/src/fr/config/degraded.py:46,65,136-204 and hostclient.py:330-374 — profile bootstrap.
- packages/fr/src/fr/real_ghrestclient.py:508-517,1104-1109,1400-1402 and real_ghclient.py:782-786 — Free notice, rules and contents.
- scripts/check-fr-history.py:180-191 — classic and effective rule distinction.
- packages/fr/src/fr/config/tip.py:24-63, workflow/resolve.py:124-149, verification/resolve.py:55-69,106-126 and verification/walk.py:413-441 — exports and selection.
- packages/fr/src/fr/run/ci_evidence.py:101-155,355-369 and ci_request.py:343-385,393-398 — label and guarded CI.
- packages/fr/src/fr/ops/load.py:108-112, ops/trust.py:249-291,360-382, verification/rows.py:114-125, epic/guards.py:62-78, commands/ops_gate_cmd.py:373-379 — guarded configuration and independent ops trust.
- packages/fr/src/fr/triage/collect.py:1290-1316,1335-1371,1380-1401, triage/model.py:1005-1007, triage/batch_dispatch.py:412-449 and triage/queue_exec.py:1375-1402 — routing, freshness and queue CI.
- packages/fr/src/fr/placement/dispatch_pin.py:347-367 and config/change.py:426 — enforcement and PRs.
- packages/fr/src/fr/git_policy/push.py:628,730, git_policy/vouch.py:114 and docs/fr-writer-trust.md:17-23,60-68 — history limits.
- plugins/super-fr/defaults/verifications/candidate.yaml:5-12, tests/integration/test_scenarios.py:27-30,60-72,244, packages/fr/src/fr/verification/spec_section.py:227-283 and spec.py:675-683 — candidate contract, scenario and no post-merge steps.
- spec.md:41-51 — authority split in Design shape.

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-quiet-config-trust--trust-p1 created=2026-12-20T17:09:23+00:00 -->
### tier-2026-12-quiet-config-trust--trust-p1 · decision · Hard tier for a shared configuration authorization boundary

A trust decision shared by executable consumers and protected-only guards must bind independently moving Git and forge state without widening authorization.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-20T17:09:23+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The verification contract omits the operator's devcontainer requirement

Verification explicitly requires devcontainer development checks and installed scenario, tests: ci and no post-merge action.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-20T17:09:23+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The checkout guard cannot establish which collected triage commands it authorizes

Consumers requires binding actual collected values at the triage freshness boundary to the same authority at execution, including a same-process regrant test.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-20T17:09:23+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Immutable override selection must cover file discovery as well as file bytes

Consumers now requires snapshot discovery even if absent locally and single-read strategy selection and consumption.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-20T17:09:23+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Settings sync is not unconditionally enforcement-only

Consumers distinguishes the conditional legacy sync protection check, explicit confirmation and retirement.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-20T17:09:23+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: Define how no-fetch reaches guarded reads that precede placement fetching

Consumers separates placement no-fetch from genuinely fresh config reads; guarded no-fetch denies owner authority even after a cached fetch.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-20T17:09:39+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  quiet-owner-authority: none
  quiet-owner-consumers: none
row_kinds:
  quiet-owner-authority: candidate
  quiet-owner-consumers: candidate
run_gate: none
run_kind: candidate
```
