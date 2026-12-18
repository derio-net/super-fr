<!-- fr:journal-schema=6 -->
# Journal: 2026-12-fr-writer-trust

<!-- fr:journal kind=discovery scope=spec id=input-2006 created=2026-12-17T09:01:01+00:00 input=true -->
### input-2006 · discovery · Restrict who can push to the fr branch

Part of #1934.

Under quiet, the `fr` branch holds acceptance walks, gate passes and run records, and has no review and no ruleset. The gate rule (#1996) catches mistakes, not deliberate edits: anyone with push access to the repo can rewrite the branch, or add a `gate:…-passed` label by hand.

Wanted: decide whether a ruleset should at least forbid force-push and deletion on `fr`, and whether to limit who can push to it. fr itself pushes there from every workspace, so a pull-request rule would not work.

<!-- fr:journal kind=discovery scope=spec id=input-1971 created=2026-12-17T09:01:01+00:00 input=true -->
### input-1971 · discovery · fr is unprotected: a person with write access can change another PR's fragment on fr after review, or forge a commit dated before the merge; closing it fully needs fr protected or a signed record (a spec-level decision). Mitigations in place: the fork check, R54 shows bump and summary in the PR body, and the release reads the fragment as of the PR's merge time

fr is unprotected: a person with write access can change another PR's fragment on fr after review, or forge a commit dated before the merge; closing it fully needs fr protected or a signed record (a spec-level decision). Mitigations in place: the fork check, R54 shows bump and summary in the PR body, and the release reads the fragment as of the PR's merge time

Journal: `docs/fr/journals/plans/2026-12-07-cutover.md`
Context: `docs/fr/plans/2026-12-07-cutover`

`<!-- fr:journal plan/2026-12-07-cutover/p5-sec-7 -->`

<!-- fr:journal kind=decision scope=spec id=history-floor created=2026-12-17T09:01:01+00:00 decided_by=operator -->
### history-floor · decision · Audit the history floor without restricting ordinary writers

Question 1: audit-floor. Read-only checker and exact proposal with no bypass, blocking branch deletion and non-fast-forwards. No live changes.

<!-- fr:journal kind=decision scope=spec id=review-pin created=2026-12-17T09:01:01+00:00 decided_by=operator -->
### review-pin · decision · Require independent review evidence in the future release contract

Question 2: protected-pin. Specify the protected PR, source, reviewed head and digest or absence record. Keep #1971 open for enforcement after S4; no S4 edits.

<!-- fr:journal kind=decision scope=spec id=offline-security created=2026-12-17T09:01:01+00:00 decided_by=operator -->
### offline-security · decision · Verify offline with security review

Question 3: offline-security. Focused API fixture and Git tests, per-row none with reasons, security gate. No install or live operation.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-17T09:01:01+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The audit must not confer trust on incomplete rules or on writer-controlled review evidence

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-17T09:09:56+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The label threat is missing

target: spec. #2006 also names hand-added gate passes.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-17T09:09:56+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · Name branch deletion in placement recovery

target: spec. placement/move_write.py:171 recommends deletion for a disused branch.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-17T09:09:56+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Qualify R51 and R53a

target: spec. The references belong to the S4 spec.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-17T09:09:56+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Specify exit codes for usage, 404 and extra rules

target: spec. R2 and R3 leave the combined verdict unclear.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-17T09:09:56+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · Retain the adoption tracker

target: spec. The audit ships before the policy is adopted.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-17T09:09:56+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · Exercise the real quiet push against the restricted remote

target: plan. Existing test_push_quiet.py uses a remote with no floor.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-17T09:09:56+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Do not use the advisory run as a phase witness

target: plan. This repo declares tests: ci.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-17T09:09:56+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · Cover the push and fragment code behind the page

target: plan. Track the existing code the page describes too.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-17T09:09:56+00:00 -->
### spec-review · review · Independent spec and plan review: eight in-scope findings

TrustSpecReview checked the three decisions, direct push and replay (push.py:415,447), client vetting, fork and date checks (changes.py:392,442), S4 R51 and R53a, gate vocabulary, acceptance links, phase tasks, coverage and docs configuration.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-17T09:09:56+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The label threat is missing

R4 and Design call out forge labels as distinct from the branch and approval identity.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-17T09:09:56+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: Name branch deletion in placement recovery

Design requires completing disused-branch recovery before adoption, not a bypass for normal work.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-17T09:09:56+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Qualify R51 and R53a

Cited the S4 spec and both requirement IDs explicitly.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-17T09:09:56+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Specify exit codes for usage, 404 and extra rules

2 on usage or 404; 1 for extra rules with the floor reported separately.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-17T09:09:56+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: Retain the adoption tracker

R4 leaves #2006 open for operator adoption and audit.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-17T09:09:56+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: Exercise the real quiet push against the restricted remote

P1.T2.S1 requires two clones calling atomic_push under both receive restrictions.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-17T09:09:56+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Do not use the advisory run as a phase witness

P1.T2.S3 uses the CI transition flag, records row notes and refs, not a local tests witness. The declared fast tier is advisory.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-17T09:09:56+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: Cover the push and fragment code behind the page

P1.T2.S2 enumerates all five covered source paths.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-17T09:10:07+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  fr-fragment-review-contract: none
  fr-history-audit: none
  fr-history-concurrency: none
row_kinds:
  fr-fragment-review-contract: none
  fr-history-audit: none
  fr-history-concurrency: none
run_gate: security
run_kind: candidate
```
