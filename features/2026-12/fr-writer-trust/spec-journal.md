<!-- fr:journal-schema=5 -->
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

<!-- fr:journal plan/2026-12-07-cutover/p5-sec-7 -->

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
