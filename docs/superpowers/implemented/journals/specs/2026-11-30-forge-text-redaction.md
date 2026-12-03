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

<!-- fr:journal kind=finding scope=spec id=s-r1 created=2026-11-30T20:09:14+00:00 state=open review_scope=in -->
### s-r1 · finding [open] (reviewer: in scope) · R3's single login predicate leaves several exact-login trust checks out

triage_admit_cmd.py:126, collect.py:507 (_admitted), debt.py:91, batch.py:289 (distrust), batch_adopt.py:283, triage_queue_cmd.py:218, operator_entries.py:335 and intake.py:62's BOT_LOGINS clause compare logins exactly. Listing every one in R3 and the shape keeps the predicate single.

<!-- fr:journal kind=finding scope=spec id=s-r2 created=2026-11-30T20:09:14+00:00 state=open review_scope=in -->
### s-r2 · finding [open] (reviewer: in scope) · R10 makes another project's app a trusted batch-PR author, claim signer and preapprover, not only an admitted issue author

pr_authors feeds trusted_logins and claim_trusted (model.py:736-752), so distrust, preapproval, claim and admit markers would all trust the app. AGENTS.md says derio-fr-automation is frank's app, never used here.

<!-- fr:journal kind=finding scope=spec id=s-r3 created=2026-11-30T20:09:14+00:00 state=open review_scope=in -->
### s-r3 · finding [open] (reviewer: in scope) · Origins collect cannot get authors or associations the way §D assumes; closed issues' associations are never filled

ORIGINS_ISSUE_LIST_FIELDS (gh.py:529) has no author/authorAssociation; GraphQL gh issue list returns no association; collect's association read hardcodes state=open (collect.py:517).

<!-- fr:journal kind=finding scope=spec id=s-r4 created=2026-11-30T20:09:14+00:00 state=open review_scope=in -->
### s-r4 · finding [open] (reviewer: in scope) · Export destination is resolved without its host

_hosts.origin_slug (_hosts.py:109) drops the host; make_visibility_client is always GitHub (triage_cmd.py:391), so a non-GitHub origin is checked against an unrelated github.com repo.

<!-- fr:journal kind=finding scope=spec id=s-r5 created=2026-11-30T20:09:14+00:00 state=open review_scope=in -->
### s-r5 · finding [open] (reviewer: in scope) · R9 forbids the forge CLI for issue reads, but fr triage issue show cannot read an issue on GitLab or Gitea

view_issue_record and list_issue_comments raise UnsupportedForgeOperation on glab/tea (ghclient.py:616, 744).

<!-- fr:journal kind=finding scope=spec id=s-r6 created=2026-11-30T20:09:14+00:00 state=open review_scope=in -->
### s-r6 · finding [open] (reviewer: in scope) · "Existing admissions stay valid" is not true once R3 changes who is pinned

content_digest digests only pinned comments (admit.py:81); a GraphQL comment by a bot listed as x[bot] stops being pinned, voiding an admission whose pinned set held one.

<!-- fr:journal kind=finding scope=spec id=s-r7 created=2026-11-30T20:09:14+00:00 state=open review_scope=in -->
### s-r7 · finding [open] (reviewer: in scope) · Redaction patterns miss quoted header forms, unlisted schemes, Digest parameters and token:

JSON/dict-repr header forms, quoted values, schemes outside four, Digest params, `token:` and `*_token=` escape Design §A's patterns.

<!-- fr:journal kind=finding scope=spec id=s-r8 created=2026-11-30T20:09:14+00:00 state=open review_scope=in -->
### s-r8 · finding [open] (reviewer: in scope) · Design shape and Design §C disagree on the logins API, and §C's claim about the GitLab/Gitea adapters is wrong

Shape names parse/matches(author, listed), §C author_account/listed_account; glab/tea have no comment list (ghclient.py:616); ghclient.py protocol docstring missing from the shape.

<!-- fr:journal kind=finding scope=spec id=s-r9 created=2026-11-30T20:09:14+00:00 state=open review_scope=in -->
### s-r9 · finding [open] (reviewer: in scope) · Design shape omits files the Design needs

DriverPorts has no visibility client (wave_driver_ports.py:434); the guard must precede add_worktree (wave_driver_export.py:247); triage_cmd registration; gh.py fields; README/cli.md regeneration; docs; the change fragment; stop-vs-retry for a driver refusal.

<!-- fr:journal kind=finding scope=spec id=s-r10 created=2026-11-30T20:09:14+00:00 state=open review_scope=out -->
### s-r10 · finding [open] (reviewer: out of scope) · Other exact-login trust checks outside triage (debt issue, gate backfill)

debt_cmd.py:250-272 and gatebackfill/apply.py:168 trust fixed accounts exactly; they predate this change and do not read pr_authors.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-11-30T20:09:14+00:00 -->
### spec-review-1 · review · independent spec review: 10 findings (9 in scope, 1 out of scope)

Dispatched fr-spec-reviewer (read-only, separate context) over the spec, the spec journal and the repo settings. s-r1, s-r3..s-r9 fixed in the spec; s-r2 fixed by the operator's corrected answer (q-own-app-admit-only): R10 removed, no standing trust for the app; s-r10 out of scope. The reviewer found the other operator decisions honoured.

<!-- fr:journal kind=decision scope=spec id=q-own-app-admit-only created=2026-11-30T20:09:14+00:00 -->
### q-own-app-admit-only · decision · Supersedes q-own-app-pr-authors: no standing trust for derio-fr-automation; the operator admits #410/#411 with fr triage admit

Asked again after spec-review s-r2, because the round-1 option wrongly said the app already earns trust as super-fr's own automation (AGENTS.md: it is frank's app, never used here) and understated what pr_authors grants. Operator chose "Admit #410/#411 only". R10 is removed; §G records the operator step.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-30T20:09:14+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · the export guard and the driver's export add refusal paths (unreadable visibility, non-GitHub origin, no origin) whose stop/retry handling must hold

<!-- fr:journal kind=finding scope=spec id=s-r1-resolved created=2026-11-30T20:09:14+00:00 state=fixed resolves=s-r1 -->
### s-r1-resolved · finding [fixed] · resolves s-r1: R3's single login predicate leaves several exact-login trust checks out

R3 and the Design shape now list every site, including the BOT_LOGINS clause; §C says BOT_LOGINS goes through matches.

<!-- fr:journal kind=finding scope=spec id=s-r2-resolved created=2026-11-30T20:09:14+00:00 state=fixed resolves=s-r2 -->
### s-r2-resolved · finding [fixed] · resolves s-r2: R10 makes another project's app a trusted batch-PR author, claim signer and preapprover, not only an admitted issue author

Operator re-answered (q-own-app-admit-only): R10 removed, no pr_authors entry; §G states the operator admits #410/#411.

<!-- fr:journal kind=finding scope=spec id=s-r3-resolved created=2026-11-30T20:09:14+00:00 state=fixed resolves=s-r3 -->
### s-r3-resolved · finding [fixed] · resolves s-r3: Origins collect cannot get authors or associations the way §D assumes; closed issues' associations are never filled

§D: ORIGINS_ISSUE_LIST_FIELDS gains author,authorAssociation; the association read takes state and limit; origins passes all and issue_limit; a closed MEMBER issue under GraphQL is tested.

<!-- fr:journal kind=finding scope=spec id=s-r4-resolved created=2026-11-30T20:09:14+00:00 state=fixed resolves=s-r4 -->
### s-r4-resolved · finding [fixed] · resolves s-r4: Export destination is resolved without its host

R6 and §E resolve the origin host too; a host the visibility client does not serve is refused as unreadable.

<!-- fr:journal kind=finding scope=spec id=s-r5-resolved created=2026-11-30T20:09:14+00:00 state=fixed resolves=s-r5 -->
### s-r5-resolved · finding [fixed] · resolves s-r5: R9 forbids the forge CLI for issue reads, but fr triage issue show cannot read an issue on GitLab or Gitea

R8 exits 2 naming an unsupported forge; R9 scopes the rule to GitHub and says what to do elsewhere.

<!-- fr:journal kind=finding scope=spec id=s-r6-resolved created=2026-11-30T20:09:14+00:00 state=fixed resolves=s-r6 -->
### s-r6-resolved · finding [fixed] · resolves s-r6: "Existing admissions stay valid" is not true once R3 changes who is pinned

R4 narrowed to the comment record's fields and states the voided-admission case; the verification row tests it.

<!-- fr:journal kind=finding scope=spec id=s-r7-resolved created=2026-11-30T20:09:14+00:00 state=fixed resolves=s-r7 -->
### s-r7-resolved · finding [fixed] · resolves s-r7: Redaction patterns miss quoted header forms, unlisted schemes, Digest parameters and token:

R1 and §A cover quoted and JSON forms, any one-word scheme, Digest, `:` and any *_token parameter; the row lists each form.

<!-- fr:journal kind=finding scope=spec id=s-r8-resolved created=2026-11-30T20:09:14+00:00 state=fixed resolves=s-r8 -->
### s-r8-resolved · finding [fixed] · resolves s-r8: Design shape and Design §C disagree on the logins API, and §C's claim about the GitLab/Gitea adapters is wrong

One API (Account, account, listed, matches) in both places; the GitLab/Gitea sentence corrected; ghclient.py in the shape.

<!-- fr:journal kind=finding scope=spec id=s-r9-resolved created=2026-11-30T20:09:14+00:00 state=fixed resolves=s-r9 -->
### s-r9-resolved · finding [fixed] · resolves s-r9: Design shape omits files the Design needs

Shape adds DriverPorts, command_ports, triage_cmd registration, gh.py, mirrors, README/cli.md, docs and the fragment; §E guards before add_worktree and records a refusal as an export stop.

<!-- fr:journal kind=finding scope=spec id=s-r10-resolved created=2026-11-30T20:09:14+00:00 state=open resolves=s-r10 out_of_scope=true -->
### s-r10-resolved · finding [out-of-scope] · resolves s-r10: Other exact-login trust checks outside triage (debt issue, gate backfill)

Not caused by this change: those checks trust fixed accounts, not pr_authors, and predate it; listed under Out of scope.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-30T20:09:17+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  forge-text-hides-format-characters: none
  forge-text-redacts-credentials: none
  intake-brief-rule-scoped: none
  origins-withholds-outsider-titles: none
  skills-read-issues-through-fr: none
  state-export-guards-destination: none
  triage-bot-logins-by-account-type: none
  triage-issue-show-fences-outsiders: none
row_kinds:
  forge-text-hides-format-characters: none
  forge-text-redacts-credentials: none
  intake-brief-rule-scoped: none
  origins-withholds-outsider-titles: none
  skills-read-issues-through-fr: none
  state-export-guards-destination: none
  triage-bot-logins-by-account-type: none
  triage-issue-show-fences-outsiders: none
run_gate: developer
run_kind: none
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-forge-text-redaction-p2 created=2026-11-30T20:12:40+00:00 -->
### phase-split-2026-11-30-forge-text-redaction-p2 · decision · ask: #1788 — one login predicate and the comment adapters' account type is its own ask

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-forge-text-redaction-p3 created=2026-11-30T20:12:44+00:00 -->
### phase-split-2026-11-30-forge-text-redaction-p3 · decision · ask: #1786 and #1787 — origins withholding and the export destination guard (visibility)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-forge-text-redaction-p4 created=2026-11-30T20:12:46+00:00 -->
### phase-split-2026-11-30-forge-text-redaction-p4 · decision · ask: #1758 — the intake rules, fr triage issue show and the skills

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-30-forge-text-redaction-p2 created=2026-11-30T20:12:49+00:00 -->
### tier-2026-11-30-forge-text-redaction-p2 · decision · hard: phase 2 rewrites the login trust check every triage gate relies on (intake, claims, admission pinning, batch-PR authorship, preapproval)

<!-- fr:journal kind=finding scope=spec id=s-r10-resolved-2 created=2026-11-30T23:01:29+00:00 state=open resolves=s-r10 tracked_by=https://github.com/derio-net/super-fr/issues/1851 -->
### s-r10-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1851] · resolves s-r10: Other exact-login trust checks outside triage (debt issue, gate backfill)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1851.
