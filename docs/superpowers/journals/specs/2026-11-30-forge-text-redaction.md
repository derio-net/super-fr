<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-forge-text-redaction

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-11-30T19:56:32+00:00 input=true -->
### operator-brief · discovery · Operator brief: /fr-goal batch forge-text-redaction (6 issues, one PR)

/fr-goal batch forge-text-redaction

Batch `forge-text-redaction` of derio-net/super-fr: 6 issues, delivered as ONE pull request.

Batch title: Forge text stays private: Gitea tokens and auth headers redacted, hidden characters stripped, origins and export respect visibility

- super-fr#1766: redact covers only GitHub/GitLab token shapes and URL credentials; Gitea tokens and Authorization header values pass through (`debt/render.py` `redact`).
- super-fr#1765: CONTROL misses U+061C, zero-width U+200B-200D/U+2060/U+FEFF and U+2028/2029 (`forge_body.py` `CONTROL`).
- super-fr#1786: Origins collect stores outside authors' PR titles too, and they ride the state ref.
- super-fr#1787: state export checks the state repo's visibility, not the visibility of the repo it exports into.
- super-fr#1788: Comment adapters do not report whether an author is a bot, so a pr_author listed as x[bot] is pinned under GraphQL but not under REST; fix carries user.type/__typename through both adapters.
- super-fr#1758: Intake brief: reword the untrusted rule, and gate the issue reads fr does not see (reword UNTRUSTED_RULE; decide verb vs documenting the risk; decide how to admit the org's own automation app, author of #410/#411).

Why together: Tier 2 privacy follow-ups of triage-privacy and silent-failures; they touch triage collect/export.

Delivery rules: branch feat/batch-forge-text-redaction; draft PR once the spec is committed with one `Closes derio-net/super-fr#<n>` line per member; no member issue as a phase tracking_issue; the wave driver owns mergeability and CI (no `fr pr settle` loop); never add `approved-fr`. All six issues were filed by the repo owner.

<!-- fr:journal kind=decision scope=spec id=q-gitea-token-context created=2026-11-30T19:56:32+00:00 decided_by=operator -->
### q-gitea-token-context · decision · Gitea tokens are redacted by context (Authorization values, token params, `token <hex>`), never as bare 40-hex

Operator chose "By context" over also redacting bare 40-hex strings, which would erase commit SHAs. Spec R1.

<!-- fr:journal kind=decision scope=spec id=q-hidden-by-category created=2026-11-30T19:56:32+00:00 decided_by=operator -->
### q-hidden-by-category · decision · Hidden characters are decided by Unicode category, one predicate shared with batch_dispatch

Not asked; the code settles it. batch_dispatch.py's comment (p1-sec-admit-escapes) already rules that hidden characters are decided by category, never by a code-point list. CONTROL is replaced by that predicate. Spec R2.

<!-- fr:journal kind=decision scope=spec id=q-origins-withhold-both created=2026-11-30T19:56:32+00:00 decided_by=operator -->
### q-origins-withhold-both · decision · Origins withholds outside authors' PR titles and issue titles

Operator chose "PR and issue titles" over PR titles only. A ready-fr admission is not considered (fail closed). Spec R5.

<!-- fr:journal kind=decision scope=spec id=q-export-no-origin-local created=2026-11-30T19:56:32+00:00 decided_by=operator -->
### q-export-no-origin-local · decision · An export into a directory with no origin remote proceeds with a not-checked line; unreadable visibility refuses

Operator chose "Allow as local". Spec R6.

<!-- fr:journal kind=decision scope=spec id=q-rule-scoping-both created=2026-11-30T19:56:32+00:00 decided_by=operator -->
### q-rule-scoping-both · decision · UNTRUSTED_RULE and THREAD_RULE both get the scope-limiting wording

Operator chose "Scope-limiting, both". Spec R7.

<!-- fr:journal kind=decision scope=spec id=q-issue-show-verb created=2026-11-30T19:56:32+00:00 decided_by=operator -->
### q-issue-show-verb · decision · Add `fr triage issue show`, and the skills read issues through it

Operator chose "fr verb + skills" over documenting the residual risk. Spec R8, R9.

<!-- fr:journal kind=decision scope=spec id=q-own-app-pr-authors created=2026-11-30T19:56:32+00:00 decided_by=operator -->
### q-own-app-pr-authors · decision · List derio-fr-automation[bot] in super-fr's pr_authors, beside the operator's login

Operator chose "List it in pr_authors". Checked against the code after the round - model.trusted_logins (model.py:737) uses pr_authors INSTEAD of the viewer for batch-PR trust, so listing the app alone would distrust the operator's own batch PRs. The operator's login is listed too, which keeps that behaviour unchanged. Spec R10.

<!-- fr:journal kind=decision scope=spec id=q-verification-ci created=2026-11-30T19:56:32+00:00 decided_by=operator -->
### q-verification-ci · decision · No verification strategy: every row is ci (unit tests), gate developer

Operator chose "CI tests, gate developer". Spec Verification.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-11-30T19:56:32+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · privacy boundaries: redaction patterns, the login predicate's one-directional bot rule, export destination, issue show's withholding

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-11-30T19:56:32+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · fail-closed paths (unknown bot type, schema-1 origins load, unreadable destination) are easy to test only on the happy path
