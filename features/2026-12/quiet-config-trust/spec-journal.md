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
