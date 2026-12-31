<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-premerge-ops-coverage--premerge-ops-coverage

<!-- fr:journal kind=decision scope=plan id=premerge-delivered-not-asked created=2026-12-30T00:45:59+00:00 phase=1 -->
### premerge-delivered-not-asked · decision · A delivered run is not asked again because the coverage gate runs only in deliver's own resolve (phase 1)

`deliver_coverage_gate` is called in run_cmd's deliver block only, between the leftovers gates and the PR render. At that point the deliver step is already closed in the cursor, so the gate cannot tell a first delivery from a later one by state; nothing after delivery calls it, which is what keeps a delivered run (PR #2296) unasked. Phase 2's `fr ops gate` warning covers the delivered case.

<!-- fr:journal kind=decision scope=plan id=premerge-debug-rows-merge-base created=2026-12-30T00:45:59+00:00 phase=1 -->
### premerge-debug-rows-merge-base · decision · A debug run's rows are read by one fold helper, `branch_row_ids` (phase 1)

Under quiet and stealth the own feature's fragments (rows and the rows their amendments name); under repo the rows a working fragment adds since the merge base with the default ref, and the rows named by amendments appended since. No merge base raises. Strategy is the row's own `verify:` only.

<!-- fr:journal kind=decision scope=plan id=premerge-followup-pinned-at-one created=2026-12-30T00:45:59+00:00 phase=1 -->
### premerge-followup-pinned-at-one · decision · The followup pin reads the text as version 1 through `followup_digest` and `pinned_text` (phase 1)

`pinned`, `resolve_proof`, the debug record's permit, the run source's check and its trust tree all read the declaration as pinned at version 1 (`ArtifactKind.pinned_at`), so the stamp-only hop to 2 moves no delivered run's digest or trust key (test_ops_rows_digests).

<!-- fr:journal kind=finding scope=plan id=premerge-scenario-not-extended created=2026-12-30T00:45:59+00:00 phase=1 state=open review_scope=in -->
### premerge-scenario-not-extended · finding [open] (reviewer: in scope) · The scenario still holds only the T1 smoke; P1.T5.S4's extension and P1.T5.S5 are not done (phase 1)

The executor stopped at its request budget. Code for every refusal, the stub, the PR body, the text checks and the print-only warning is in, with unit tests. Not done: extending tests/scenarios/ops-premerge-coverage.sh (self-review error, deliver refusal, stub, reason, wrong ids, spec section, print-only warning, debug run with a client-live row), the S5 refactor pass, and moving the four rows to `ci`. P1.T5.S4 and P1.T5.S5 are left unticked.

<!-- fr:journal kind=decision scope=plan id=premerge-scenario-engine-tail created=2026-12-30T00:45:59+00:00 phase=1 -->
### premerge-scenario-engine-tail · decision · The scenario drives the candidate's engine for the reason and the spec section (phase 1)

Once ops.yaml changes, the deliver attempt already issued pins the old plan and `fr run resolve` refuses before any gate. So the reason (deliver passes, the PR body shows it) and the spec section refusal are checked by calling the installed candidate's `deliver_coverage_gate`, `pr_body._pre_merge_owed` and `deliver_prose_gate` on the same run. Every other check goes through the CLI. The scenario's header says so.

<!-- fr:journal kind=finding scope=plan id=premerge-scenario-not-extended-resolved created=2026-12-30T00:45:59+00:00 phase=1 state=fixed resolves=premerge-scenario-not-extended -->
### premerge-scenario-not-extended-resolved · finding [fixed] · resolves premerge-scenario-not-extended: The scenario still holds only the T1 smoke; P1.T5.S4's extension and P1.T5.S5 are not done (phase 1)

The scenario now checks the self-review error, the print-only warning, the deliver refusal before the render, the stub, wrong ids, the reason, the spec section and a debug run with a client-live row; it passes. The S5 refactor (one check of rows_without_op beside none) is in, and the four rows are ci.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-30T00:45:59+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

A new scenario and its test line: nothing earlier to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-30T00:45:59+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

One helper (`fr.ops.model.digest_fields`) already serves both digests and one (`fr.run.followup.followup_digest`) every reader of the followup pin; nothing was left to merge.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-30T00:45:59+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

New module; the readers it needed were made public once (`branch_row_ids` in the fold, `ops_left_out` beside `ops_none`).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-30T00:45:59+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

The deliver gate and the spec-review warning reuse `fr.ops.coverage`; the debug refusal is one function beside `resolve_proof`; nothing duplicated.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · Self-review and fr ops stub ignore the workflow shape's default strategy, so only deliver sees the row (phase 1)

Self-review and fr ops stub ignore the workflow shape's default strategy, so only deliver sees the row.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · With artifacts.gates off the PR body says "None." for a pre-merge row a person still owes (phase 1)

With artifacts.gates off the PR body says "None." for a pre-merge row a person still owes.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · The ops 3 to 4 stamp hop changes the quiet and stealth trust tree, so existing grants lapse (phase 1)

The ops 3 to 4 stamp hop changes the quiet and stealth trust tree, so existing grants lapse.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · A row whose strategy does not resolve is dropped silently by coverage, the debug checks and the PR body (phase 1)

A row whose strategy does not resolve is dropped silently by coverage, the debug checks and the PR body.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · A debug run under repo is refused for a missing merge base even when the repo has no acceptance rows (phase 1)

A debug run under repo is refused for a missing merge base even when the repo has no acceptance rows.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · The stub says nothing is missing when walk-<row-id> exists but does not name the row (phase 1)

The stub says nothing is missing when walk-<row-id> exists but does not name the row.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · The PR-body pre-merge scan refuses ordinary text and lets a command chained after fr ops through (phase 1)

The PR-body pre-merge scan refuses ordinary text and lets a command chained after fr ops through.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · The print-only scenario warning flags scripts that really test something (phase 1)

The print-only scenario warning flags scripts that really test something.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · A walked row that also has a reason is rendered as not walked before this merge (phase 1)

A walked row that also has a reason is rendered as not walked before this merge.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · A recorded plan missing from the checkout reads as a plan with no ops instead of a read error (phase 1)

A recorded plan missing from the checkout reads as a plan with no ops instead of a read error.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · deliver accepts a covering op that still has the stub's check TODO (phase 1)

deliver accepts a covering op that still has the stub's check TODO.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · A row id with a space gets a stub that ops.yaml then refuses to load (phase 1)

A row id with a space gets a stub that ops.yaml then refuses to load.

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · No test runs run_coverage under a real quiet or stealth layout, as P1.T3.S2 asks (phase 1)

No test runs run_coverage under a real quiet or stealth layout, as P1.T3.S2 asks.

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r14 · finding [open] (reviewer: in scope) · coverage_message has where and stub parameters that only tests use (phase 1)

coverage_message has where and stub parameters that only tests use.

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · With artifacts.gates off, deliver and the debug resolve now refuse when a coverage input cannot be read (phase 1)

With artifacts.gates off, deliver and the debug resolve now refuse when a coverage input cannot be read.

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · fr ops stub says nothing is missing for a row whose strategy does not resolve, though the refusal points there (phase 1)

fr ops stub says nothing is missing for a row whose strategy does not resolve, though the refusal points there.

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · A chain operator directly after a closing angle bracket still lets a command chained after fr ops through (phase 1)

A chain operator directly after a closing angle bracket still lets a command chained after fr ops through.

<!-- fr:journal kind=finding scope=plan id=p1-r18 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r18 · finding [open] (reviewer: in scope) · A bold pre-merge lead followed by a plain paragraph with a command is no longer refused in the PR body (phase 1)

A bold pre-merge lead followed by a plain paragraph with a command is no longer refused in the PR body.

<!-- fr:journal kind=finding scope=plan id=p1-r19 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r19 · finding [open] (reviewer: in scope) · The walk command the stub writes does not quote a row id that contains a space (phase 1)

The walk command the stub writes does not quote a row id that contains a space.

<!-- fr:journal kind=finding scope=plan id=p1-r20 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r20 · finding [open] (reviewer: in scope) · A subshell close or a two-word placeholder joined to a chain operator still lets a command chained after fr ops through (phase 1)

A subshell close or a two-word placeholder joined to a chain operator still lets a command chained after fr ops through.

<!-- fr:journal kind=finding scope=plan id=p1-r21 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r21 · finding [open] (reviewer: in scope) · A tracked fr ops call with an input file followed by a joined output redirect is now read as a chain and refused (phase 1)

A tracked fr ops call with an input file followed by a joined output redirect is now read as a chain and refused.

<!-- fr:journal kind=finding scope=plan id=p1-r22 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r22 · finding [open] (reviewer: in scope) · A bold pre-merge lead with its colon outside the bold is not read as a heading, so a command in a later paragraph passes (phase 1)

A bold pre-merge lead with its colon outside the bold is not read as a heading, so a command in a later paragraph passes.

<!-- fr:journal kind=finding scope=plan id=p1-r23 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r23 · finding [open] (reviewer: in scope) · An input redirect written without a space is read as a placeholder up to the next output redirect, which hides a chained command or refuses a tracked call (phase 1)

An input redirect written without a space is read as a placeholder up to the next output redirect, which hides a chained command or refuses a tracked call.

<!-- fr:journal kind=finding scope=plan id=p1-r24 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r24 · finding [open] (reviewer: in scope) · A placeholder that does not start with a letter, joined to a pipe or ampersand, now hides the command chained after fr ops (phase 1)

A placeholder that does not start with a letter, joined to a pipe or ampersand, now hides the command chained after fr ops.

<!-- fr:journal kind=finding scope=plan id=p1-r25 created=2026-12-30T10:31:39+00:00 phase=1 state=open review_scope=in -->
### p1-r25 · finding [open] (reviewer: in scope) · An input redirect whose operand starts with a slash, dot, tilde or dollar sign is now read as a placeholder, which hides an argument-less command piped after fr ops or refuses a tracked call (phase 1)

An input redirect whose operand starts with a slash, dot, tilde or dollar sign is now read as a placeholder, which hides an argument-less command piped after fr ops or refuses a tracked call.

<!-- fr:journal kind=review scope=plan id=review-phase-1 created=2026-12-30T10:31:39+00:00 phase=1 -->
### review-phase-1 · review · Phase 1 review (phase 1)

Whole review by Phase1Reviewer: 14 findings in scope. Four fix checks, each by a fresh agent (Phase1Checker, 2, 3, 4), raised 11 more; the operator allowed the fourth round. p1-r1 to p1-r24 are fixed and confirmed. p1-r25 (minor) is open: fr marks it as a follow-up under the operator's answer.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: Self-review and fr ops stub ignore the workflow shape's default strategy, so only deliver sees the row (phase 1)

Fixed in 4379c34d35; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: With artifacts.gates off the PR body says "None." for a pre-merge row a person still owes (phase 1)

Fixed in 4379c34d35; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: The ops 3 to 4 stamp hop changes the quiet and stealth trust tree, so existing grants lapse (phase 1)

Fixed in ea90a8745e; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: A row whose strategy does not resolve is dropped silently by coverage, the debug checks and the PR body (phase 1)

Fixed in 4379c34d35; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: A debug run under repo is refused for a missing merge base even when the repo has no acceptance rows (phase 1)

Fixed in 4379c34d35; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: The stub says nothing is missing when walk-<row-id> exists but does not name the row (phase 1)

Fixed in 4379c34d35; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: The PR-body pre-merge scan refuses ordinary text and lets a command chained after fr ops through (phase 1)

Fixed in e0d887bc73; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: The print-only scenario warning flags scripts that really test something (phase 1)

Fixed in 8df015e1ca; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: A walked row that also has a reason is rendered as not walked before this merge (phase 1)

Fixed in 4379c34d35; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: A recorded plan missing from the checkout reads as a plan with no ops instead of a read error (phase 1)

Fixed in 4379c34d35; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: deliver accepts a covering op that still has the stub's check TODO (phase 1)

Fixed in 4379c34d35; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: A row id with a space gets a stub that ops.yaml then refuses to load (phase 1)

Fixed in 6b636c191b; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: No test runs run_coverage under a real quiet or stealth layout, as P1.T3.S2 asks (phase 1)

Fixed in a0a265fd20; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r14 -->
### p1-r14-resolved · finding [fixed] · resolves p1-r14: coverage_message has where and stub parameters that only tests use (phase 1)

Fixed in 4379c34d35; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: With artifacts.gates off, deliver and the debug resolve now refuse when a coverage input cannot be read (phase 1)

Fixed in fec6496d72; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: fr ops stub says nothing is missing for a row whose strategy does not resolve, though the refusal points there (phase 1)

Fixed in e8d74b49af; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r17 -->
### p1-r17-resolved · finding [fixed] · resolves p1-r17: A chain operator directly after a closing angle bracket still lets a command chained after fr ops through (phase 1)

Fixed in 48ab8d8ac1; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r18-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r18 -->
### p1-r18-resolved · finding [fixed] · resolves p1-r18: A bold pre-merge lead followed by a plain paragraph with a command is no longer refused in the PR body (phase 1)

Fixed in 48ab8d8ac1; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r19-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r19 -->
### p1-r19-resolved · finding [fixed] · resolves p1-r19: The walk command the stub writes does not quote a row id that contains a space (phase 1)

Fixed in e8d74b49af; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r20-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r20 -->
### p1-r20-resolved · finding [fixed] · resolves p1-r20: A subshell close or a two-word placeholder joined to a chain operator still lets a command chained after fr ops through (phase 1)

Fixed in 03fe33424a; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r21-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r21 -->
### p1-r21-resolved · finding [fixed] · resolves p1-r21: A tracked fr ops call with an input file followed by a joined output redirect is now read as a chain and refused (phase 1)

Fixed in 03fe33424a; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r22-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r22 -->
### p1-r22-resolved · finding [fixed] · resolves p1-r22: A bold pre-merge lead with its colon outside the bold is not read as a heading, so a command in a later paragraph passes (phase 1)

Fixed in fc05f14970; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r23-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r23 -->
### p1-r23-resolved · finding [fixed] · resolves p1-r23: An input redirect written without a space is read as a placeholder up to the next output redirect, which hides a chained command or refuses a tracked call (phase 1)

Fixed in 6794df08bd; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p1-r24-resolved created=2026-12-30T10:31:39+00:00 phase=1 state=fixed resolves=p1-r24 -->
### p1-r24-resolved · finding [fixed] · resolves p1-r24: A placeholder that does not start with a letter, joined to a pipe or ampersand, now hides the command chained after fr ops (phase 1)

Fixed in 6794df08bd; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=decision scope=plan id=review-rounds-feat-batch-premerge-ops-coverage-34af5aabd836 created=2026-12-30T10:31:41+00:00 phase=1 decided_by=operator -->
### review-rounds-feat-batch-premerge-ops-coverage-34af5aabd836 · decision · the operator marks 1 open finding(s) as follow-ups (phase 1)

Open after 4 rounds of review, known open defects, for close-out to file where fr files issues:

- p1-r25

<!-- fr:journal kind=finding scope=plan id=p1-r25-resolved created=2026-12-30T10:31:41+00:00 phase=1 state=open resolves=p1-r25 out_of_scope=true answered_by=operator -->
### p1-r25-resolved · finding [out-of-scope] · resolves p1-r25: An input redirect whose operand starts with a slash, dot, tilde or dollar sign is now read as a placeholder, which hides an argument-less command piped after fr ops or refuses a tracked call (phase 1)

A known open defect: the operator's answer to review-rounds-feat-batch-premerge-ops-coverage-34af5aabd836.

<!-- fr:journal kind=discovery scope=plan id=premerge-order-dependent-followup created=2026-12-30T11:28:26+00:00 phase=2 -->
### premerge-order-dependent-followup · discovery · The order-dependent debug-resolve test was a load_settings bound at the followup module's first import (phase 2)

`fr.run.followup` imported `load_settings` at module level. Phase 1 made `deliver_pr_gate` the first importer of the module in `test_pr_body_after_merge.py`, while that test patched `fr.settings.load_settings`, so the module kept the patch for the rest of the process. The followup now looks it up when `policy` runs.

<!-- fr:journal kind=decision scope=plan id=premerge-proof-head-merge-base created=2026-12-30T11:28:26+00:00 phase=2 -->
### premerge-proof-head-merge-base · decision · A proof's head is the merge base of the ops workspace's HEAD and the run's branch, its remote-tracking ref first (phase 2)

`fr.ops.binding.pr_head` reads `refs/remotes/origin/<branch>`, else `refs/heads/<branch>`, and takes the merge base with HEAD. For a plan source the run is the one run that emitted the plan (`run_of`); none or several refuse, as does a branch that is not here. Only an op that names rows is bound; any other keeps today's rule.

<!-- fr:journal kind=decision scope=plan id=premerge-walk-evidence created=2026-12-30T11:28:26+00:00 phase=2 -->
### premerge-walk-evidence · decision · An op's walk names `ops: <op> (<entry>), …`, and N/A walks no row (phase 2)

`fr.ops.row_walks` writes a passing walk once every pre-merge op naming the row is closed as DONE by a record that counts; its evidence lists each op's latest entry, so a walk already written for the same entries is not written twice. A record that closes an op as N/A walks nothing. A failing walk goes only over a passing walk whose evidence starts with `ops: `. The walker of the last closer names the walk: the harness and model a proof or attestation names, else `fr-ops-probe` and `op:<id>`.

<!-- fr:journal kind=discovery scope=plan id=premerge-debug-merged-row created=2026-12-30T11:28:26+00:00 phase=2 -->
### premerge-debug-merged-row · discovery · A debug run under repo amends a merged row only into a fragment it can name (phase 2)

The walk of a debug run's row goes in place when the row is pending on the branch. A row merged on the default ref needs an amendment feature, which a debug run under `repo` does not name (no spec), so the walk refuses before the op runs with the record engine's NO_FEATURE message. Under quiet and stealth the branch's own feature takes it.

<!-- fr:journal kind=decision scope=plan id=premerge-ops-pre-binding-open-pr created=2026-12-30T11:28:26+00:00 phase=2 -->
### premerge-ops-pre-binding-open-pr · decision · Inside the stage, a proof is held to the build only while the PR is open (phase 2)

`fr.ops.gate._excluded` is the one place that decides which records count: the PR head's and the pin's entries, those from before a refresh, and (R15) the latest proof or attestation whose `head` neither has the pinned head's code tree nor is followed by it in a clean succession. That last part applies only while the forge reads the PR open, so the post-merge unit's gate pass, cut from the default branch, never re-judges a pre-merge proof. Stage 2 adds the row walks (`row_holds`, never the status) and names `_closes`'s full command for each op still open, saying whether the build or the op moved.

<!-- fr:journal kind=decision scope=plan id=premerge-ops-pre-refresh created=2026-12-30T11:28:26+00:00 phase=2 -->
### premerge-ops-pre-refresh · decision · The ops-pre refresh runs at the start of stage 2 and compares only pre-merge ops, under quiet and stealth (phase 2)

`fr.ops.refresh.refresh_pre` shares `_update_artifact` with the post-merge refresh; a confirmed drift of pre-merge ops forgets stage 1 and raises `Restart`, which `run_pre_unit` and the whole run take back to stage 1. Under `repo` the ops are a file of the PR: nothing is compared, and stage 2 keeps asking for the workspace to be cut from the moved head; a proof from before stays counted when the code tree is the same (R15).

<!-- fr:journal kind=discovery scope=plan id=premerge-rows-left-for-phase-3 created=2026-12-30T11:28:26+00:00 phase=2 -->
### premerge-rows-left-for-phase-3 · discovery · The two acceptance rows wait for phase 3's scenario (phase 2)

op-closes-with-its-row and op-proof-bound-to-build are carried by unit tests here (test_ops_row_walks.py, test_ops_gate_rows.py, test_ops_prove.py), and their end-to-end proof is phase 3's ops-premerge-publish.sh, so their status was left for phase 3 to set, as P2.T3.S4 asks.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-30T11:28:26+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

New keys, one predicate (`fr.ops.evidence.unbound`) and one digest (`fr.ops.trust.op_text`, which the fingerprint now calls): nothing was left duplicated.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-30T11:28:26+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

closeout's walk builder moved to `fr.ops.row_walks.walk_item`, which `_row_walks` and the ops commands share; the in-memory fragment writes are `fr.record.apply.acceptance_writes` over the existing `_acceptance_writes`.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-30T11:28:26+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

Refactored in P2.T3.S4: `_excluded` is the one decision of which records count inside the stage, and the two refreshes share `_update_artifact`; holds' op loader is `_run_ops`, which the op items and the row items share.

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · Under quiet and stealth the ops-pre refresh reads the plan of a planless debug run and stops stage 2 whenever the artifact branch moved (phase 2)

Under quiet and stealth the ops-pre refresh reads the plan of a planless debug run and stops stage 2 whenever the artifact branch moved.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · The real host judges succession as for a merged PR, so a clean merge of the default branch into an open PR invalidates its proofs (phase 2)

The real host judges succession as for a merged PR, so a clean merge of the default branch into an open PR invalidates its proofs.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · Stage 2 passes a row that names several harnesses on a walk whose proof was made on another build (phase 2)

Stage 2 passes a row that names several harnesses on a walk whose proof was made on another build.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · Recording.walks commits a journal that already had uncommitted changes when it writes an owed walk (phase 2)

Recording.walks commits a journal that already had uncommitted changes when it writes an owed walk.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · After the workspace is cut again as instructed the old ops branch is reused, so a new proof binds to the old head and never counts (phase 2)

After the workspace is cut again as instructed the old ops branch is reused, so a new proof binds to the old head and never counts.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · A second ops-pre refresh excludes the valid new proof of an op that an earlier refresh reopened (phase 2)

A second ops-pre refresh excludes the valid new proof of an op that an earlier refresh reopened.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · A check op whose walk the pin or PR head already carries never gets a new walk, so the gate cannot pass (phase 2)

A check op whose walk the pin or PR head already carries never gets a new walk, so the gate cannot pass.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · A row named by an op closed as N/A and another closed as DONE is never walked and blocks the gate (phase 2)

A row named by an op closed as N/A and another closed as DONE is never walked and blocks the gate.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · A debug run under repo refuses to walk a merged row that its own branch amends, though the spec requires an op for it (phase 2)

A debug run under repo refuses to walk a merged row that its own branch amends, though the spec requires an op for it.

<!-- fr:journal kind=finding scope=plan id=p2-r10 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r10 · finding [open] (reviewer: in scope) · Two runs on one plan stop prove and the gate with no remedy named, and an unreadable run or a shallow clone is not explained (phase 2)

Two runs on one plan stop prove and the gate with no remedy named, and an unreadable run or a shallow clone is not explained.

<!-- fr:journal kind=finding scope=plan id=p2-r11 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r11 · finding [open] (reviewer: in scope) · For a row that names harnesses the printed command lacks the harness, the refusal names a command that does nothing, and the last closer alone picks the walker (phase 2)

For a row that names harnesses the printed command lacks the harness, the refusal names a command that does nothing, and the last closer alone picks the walker.

<!-- fr:journal kind=finding scope=plan id=p2-r12 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r12 · finding [open] (reviewer: in scope) · A record with no head or text is reported as the op having moved (phase 2)

A record with no head or text is reported as the op having moved.

<!-- fr:journal kind=finding scope=plan id=p2-r13 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r13 · finding [open] (reviewer: in scope) · The row check of the ops-pre gate is written twice, in gate.py and holds.py, with a redundant import (phase 2)

The row check of the ops-pre gate is written twice, in gate.py and holds.py, with a redundant import.

<!-- fr:journal kind=finding scope=plan id=p2-r14 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r14 · finding [open] (reviewer: in scope) · No test drives the ops-pre refresh and restart through the unit runner (phase 2)

No test drives the ops-pre refresh and restart through the unit runner.

<!-- fr:journal kind=finding scope=plan id=p2-r15 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r15 · finding [open] (reviewer: in scope) · After a conflicting merge of the new PR head, the printed hand merge and re-run is refused again because the cut was never recorded (phase 2)

After a conflicting merge of the new PR head, the printed hand merge and re-run is refused again because the cut was never recorded.

<!-- fr:journal kind=finding scope=plan id=p2-r16 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r16 · finding [open] (reviewer: in scope) · After a force-pushed PR head the merged ops workspace keeps dropped product code while its proofs bind to the new head (phase 2)

After a force-pushed PR head the merged ops workspace keeps dropped product code while its proofs bind to the new head.

<!-- fr:journal kind=finding scope=plan id=p2-r17 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r17 · finding [open] (reviewer: in scope) · The amending fragment is judged against the default branch's tip, so a fragment that only main changed counts as the branch's own and refuses the walk (phase 2)

The amending fragment is judged against the default branch's tip, so a fragment that only main changed counts as the branch's own and refuses the walk.

<!-- fr:journal kind=finding scope=plan id=p2-r18 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r18 · finding [open] (reviewer: in scope) · A PR head merged by hand but not yet recorded as the cut is taken for evidence when the PR is then rewritten, so its dropped code stays while proofs bind to the new head (phase 2)

A PR head merged by hand but not yet recorded as the cut is taken for evidence when the PR is then rewritten, so its dropped code stays while proofs bind to the new head.

<!-- fr:journal kind=finding scope=plan id=p2-r19 created=2026-12-30T14:38:46+00:00 phase=2 state=open review_scope=in -->
### p2-r19 · finding [open] (reviewer: in scope) · When the PR is put back to the cut and merges before the gate runs again, stage 3 ignores the asked heads and its printed commands commit a hand-merged dropped head's code as evidence, which is pushed on the ops branch (phase 2)

When the PR is put back to the cut and merges before the gate runs again, stage 3 ignores the asked heads and its printed commands commit a hand-merged dropped head's code as evidence, which is pushed on the ops branch.

<!-- fr:journal kind=review scope=plan id=review-phase-2 created=2026-12-30T14:38:46+00:00 phase=2 -->
### review-phase-2 · review · Phase 2 review (phase 2)

Whole review by Phase2Reviewer: 14 findings in scope. Four fix checks, each by a fresh agent (Phase2Checker, 2, 3, 4), raised five more; the operator allowed the fourth round. p2-r1 to p2-r18 are fixed and confirmed. p2-r19 is open: fr marks it as a follow-up under the operator's answer.

<!-- fr:journal kind=decision scope=plan id=premerge-walk-evidence-2 created=2026-12-30T14:38:46+00:00 phase=2 -->
### premerge-walk-evidence-2 · decision · A row is walked once every op naming it is closed and at least one is DONE (phase 2)

Corrects premerge-walk-evidence after the phase 2 review. When every op naming the row is closed as N/A, the gate refuses and names `rows_without_op:`. The walker is the closer of a harness the row still owes, else the last closer. An op-written walk counts only while every op entry it cites counts.

<!-- fr:journal kind=decision scope=plan id=premerge-debug-merged-row-2 created=2026-12-30T14:38:46+00:00 phase=2 -->
### premerge-debug-merged-row-2 · decision · A debug run under repo amends a merged row in the one fragment of its branch that amends it (phase 2)

Corrects premerge-debug-merged-row. Amendments are judged from the merge base. Several fragments refuse. None refuses with an `fr acceptance amend` command to run as printed, for a fragment named after the run. An unreadable default ref refuses and names the fetch.

<!-- fr:journal kind=decision scope=plan id=premerge-ops-workspace-holds created=2026-12-30T14:38:46+00:00 phase=2 -->
### premerge-ops-workspace-holds · decision · The ops workspace is the PR head plus the ops branch's own commits, nothing else (phase 2)

Adds to premerge-ops-pre-binding-open-pr. Succession on an open PR is judged against the default ref. Stage 1 records every PR head it asks for until a cut is recorded; the commits of a dropped head are replayed away or refused. A check whose record the head or the pin carries is applied again with `fr ops apply --again`. The refresh pushes the stage's own unpushed records before it takes the moved ops.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: Under quiet and stealth the ops-pre refresh reads the plan of a planless debug run and stops stage 2 whenever the artifact branch moved (phase 2)

Fixed in 4d7f578fd3; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: The real host judges succession as for a merged PR, so a clean merge of the default branch into an open PR invalidates its proofs (phase 2)

Fixed in 4d7f578fd3; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: Stage 2 passes a row that names several harnesses on a walk whose proof was made on another build (phase 2)

Fixed in 6d9c9b8d43 and 4d7f578fd3; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: Recording.walks commits a journal that already had uncommitted changes when it writes an owed walk (phase 2)

Fixed in 6d9c9b8d43; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: After the workspace is cut again as instructed the old ops branch is reused, so a new proof binds to the old head and never counts (phase 2)

Fixed in 4d7f578fd3; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: A second ops-pre refresh excludes the valid new proof of an op that an earlier refresh reopened (phase 2)

Fixed in 4d7f578fd3; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: A check op whose walk the pin or PR head already carries never gets a new walk, so the gate cannot pass (phase 2)

Fixed in 4d7f578fd3; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: A row named by an op closed as N/A and another closed as DONE is never walked and blocks the gate (phase 2)

Fixed in 6d9c9b8d43 and 69ce2cee79; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: A debug run under repo refuses to walk a merged row that its own branch amends, though the spec requires an op for it (phase 2)

Fixed in 6d9c9b8d43, 69ce2cee79 and 9731c22c0d; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r10 -->
### p2-r10-resolved · finding [fixed] · resolves p2-r10: Two runs on one plan stop prove and the gate with no remedy named, and an unreadable run or a shallow clone is not explained (phase 2)

Fixed in 6d9c9b8d43, 4d7f578fd3 and 69ce2cee79; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r11-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r11 -->
### p2-r11-resolved · finding [fixed] · resolves p2-r11: For a row that names harnesses the printed command lacks the harness, the refusal names a command that does nothing, and the last closer alone picks the walker (phase 2)

Fixed in 4d7f578fd3; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r12-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r12 -->
### p2-r12-resolved · finding [fixed] · resolves p2-r12: A record with no head or text is reported as the op having moved (phase 2)

Fixed in 4d7f578fd3; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r13-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r13 -->
### p2-r13-resolved · finding [fixed] · resolves p2-r13: The row check of the ops-pre gate is written twice, in gate.py and holds.py, with a redundant import (phase 2)

Fixed in 4d7f578fd3; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r14-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r14 -->
### p2-r14-resolved · finding [fixed] · resolves p2-r14: No test drives the ops-pre refresh and restart through the unit runner (phase 2)

Fixed in 4d7f578fd3, 69ce2cee79 and e3c861643d; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r15-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r15 -->
### p2-r15-resolved · finding [fixed] · resolves p2-r15: After a conflicting merge of the new PR head, the printed hand merge and re-run is refused again because the cut was never recorded (phase 2)

Fixed in e954983335; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r16-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r16 -->
### p2-r16-resolved · finding [fixed] · resolves p2-r16: After a force-pushed PR head the merged ops workspace keeps dropped product code while its proofs bind to the new head (phase 2)

Fixed in e954983335; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r17-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r17 -->
### p2-r17-resolved · finding [fixed] · resolves p2-r17: The amending fragment is judged against the default branch's tip, so a fragment that only main changed counts as the branch's own and refuses the walk (phase 2)

Fixed in af7a312885; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p2-r18-resolved created=2026-12-30T14:38:46+00:00 phase=2 state=fixed resolves=p2-r18 -->
### p2-r18-resolved · finding [fixed] · resolves p2-r18: A PR head merged by hand but not yet recorded as the cut is taken for evidence when the PR is then rewritten, so its dropped code stays while proofs bind to the new head (phase 2)

Fixed in 8062c30d69 and 72ca9ee77a; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=decision scope=plan id=review-rounds-feat-batch-premerge-ops-coverage-efdcc012b838 created=2026-12-30T14:38:48+00:00 phase=2 decided_by=operator -->
### review-rounds-feat-batch-premerge-ops-coverage-efdcc012b838 · decision · the operator marks 1 open finding(s) as follow-ups (phase 2)

Open after 4 rounds of review, known open defects, for close-out to file where fr files issues:

- p2-r19

<!-- fr:journal kind=finding scope=plan id=p2-r19-resolved created=2026-12-30T14:38:48+00:00 phase=2 state=open resolves=p2-r19 out_of_scope=true answered_by=operator -->
### p2-r19-resolved · finding [out-of-scope] · resolves p2-r19: When the PR is put back to the cut and merges before the gate runs again, stage 3 ignores the asked heads and its printed commands commit a hand-merged dropped head's code as evidence, which is pushed on the ops branch (phase 2)

A known open defect: the operator's answer to review-rounds-feat-batch-premerge-ops-coverage-efdcc012b838.

<!-- fr:journal kind=decision scope=plan id=premerge-publish-hold-first created=2026-12-30T16:19:43+00:00 phase=3 -->
### premerge-publish-hold-first · decision · fr ops publish puts the hold on and takes the stale pass off before it calls sync_exit_labels (phase 3)

The design said the withdrawal comes after the sync. A hold beside a pass reads as passed, so a sync that added the hold and then failed before the pass came off would leave the PR open. Publish adds `gate:ops-pre` (when the run owes it), then removes the pass, then calls `sync_exit_labels(..., keep_passed=True)`, which never adds a hold back beside a pass that still stands. Every R18 check runs before the first write.

<!-- fr:journal kind=decision scope=plan id=premerge-publish-pushed-carriers created=2026-12-30T16:19:43+00:00 phase=3 -->
### premerge-publish-pushed-carriers · decision · Only the ops carriers must be committed and pushed: ops.yaml and the phase files, or the debug declaration (phase 3)

Checking the whole plan directory refused a publish while the DevOps stage's own unpushed journal records sat there. `fr.ops.publish.unpublished` compares only the files the ops are read from with `origin/<branch>` after a fetch, and names `fr push` for a feature branch or `git -C <checkout> push origin <branch>` for the artifact branch.

<!-- fr:journal kind=decision scope=plan id=premerge-binding-fix created=2026-12-30T16:19:43+00:00 phase=3 -->
### premerge-binding-fix · decision · run_binding's refusal names the review route for a debug run, the re-cut when the ops workspace lacks the PR head, else fr ops publish (phase 3)

`fr.ops.gate._binding_fix` asks `tree.is_ancestor(<live PR head>)`; when that read fails it names both fixes rather than guess.

<!-- fr:journal kind=finding scope=plan id=premerge-stage1-stale-after-recut created=2026-12-30T16:19:43+00:00 phase=3 state=open review_scope=in -->
### premerge-stage1-stale-after-recut · finding [open] (reviewer: in scope) · After a re-cut whose stage 1 stops for a proof, the next run skips stage 1 and refuses for the old verified head (phase 3)

Seen in tests/scenarios/ops-premerge-publish.sh. The PR head moves, the operator runs the printed `fr isolation down`, and the gate cuts the workspace from the new head; stage 1 stops and asks for a new proof. Once it is proved, the next `fr ops gate --gate ops-pre` treats stage 1 as done (its record from the old head still stands and the workspace is up, `fr.ops.gate._cut`), and stage 2 refuses: "head moved from <old> (verified in stage 1)". A second re-cut, as printed, clears it; the scenario follows that. A likely fix: `_cut` treats stage 1 as not done while `state.cut()` differs from the head stage 1 recorded.

<!-- fr:journal kind=finding scope=plan id=premerge-scenario-repo-part-missing created=2026-12-30T16:19:43+00:00 phase=3 state=open review_scope=in -->
### premerge-scenario-repo-part-missing · finding [open] (reviewer: in scope) · The publish scenario has no repo part yet (phase 3)

P3.T2.S1 asks for one part under `repo`: an op changed by a commit on the PR, the workspace cut again, the earlier proof still valid. Only the quiet part is written and passes. The repo routes are covered by unit tests (test_ops_publish.py runs fr ops publish under repo; test_ops_moved_head.py the re-cut and the kept proof), not by the scenario.

<!-- fr:journal kind=decision scope=plan id=premerge-proof-succession-after-fr-commit created=2026-12-30T16:19:43+00:00 phase=3 -->
### premerge-proof-succession-after-fr-commit · decision · A proof's succession may start at any later PR commit whose code tree is still the proof's (phase 3)

The scenario's repo part found that an op corrected by a commit on the PR, then a clean merge of the default branch, lost the proof: the trees differ (main's file) and the clean succession refused the fr-only commit, though R15 keeps the proof for each alone. `fr.ops.gate.build_moved` now also tries a clean succession from each first-parent commit after the proof whose code tree equals the proof's.

<!-- fr:journal kind=discovery scope=plan id=premerge-publish-planned-gate-test-slow created=2026-12-30T16:19:43+00:00 phase=3 -->
### premerge-publish-planned-gate-test-slow · discovery · The quiet planned publish-and-pass test is in the scenario tier (phase 3)

tests/unit/test_ops_publish_quiet.py's planned test runs the unit's stages twice (some 50 s on a loaded host), so it is marked `scenario` beside the slow ops-pre drift test; AGENTS.md lists it.

<!-- fr:journal kind=finding scope=plan id=premerge-stage1-stale-after-recut-resolved created=2026-12-30T16:19:43+00:00 phase=3 state=fixed resolves=premerge-stage1-stale-after-recut -->
### premerge-stage1-stale-after-recut-resolved · finding [fixed] · resolves premerge-stage1-stale-after-recut: After a re-cut whose stage 1 stops for a proof, the next run skips stage 1 and refuses for the old verified head (phase 3)

`fr.ops.gate._cut` counts stage 1 done only while the head it recorded is the workspace's cut, beside phase 2's empty `asked` rule. A re-cut whose stage 1 stopped for a proof is taken up on that cut by the next run, and stage 2 judges the head stage 1 finished on. Red then green through run(gate, "ops-pre") under repo (test_ops_moved_head.py) and quiet (test_ops_publish_quiet.py); the scenario's second re-cut is gone.

<!-- fr:journal kind=finding scope=plan id=premerge-scenario-repo-part-missing-resolved created=2026-12-30T16:19:43+00:00 phase=3 state=fixed resolves=premerge-scenario-repo-part-missing -->
### premerge-scenario-repo-part-missing-resolved · finding [fixed] · resolves premerge-scenario-repo-part-missing: The publish scenario has no repo part yet (phase 3)

ops-premerge-publish.sh part two, under repo: an op added on the PR (pass withdrawn by fr ops publish, one re-cut, the proof still counts), a clean merge of the default branch (still counts), a code change (asked for again, one re-cut). Both parts pass locally.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-30T16:19:43+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

fr ops publish reuses sync_exit_labels (one new keep_passed flag), pr_target (renamed from _target) and the self-review op checks; nothing was left duplicated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-12-30T16:19:43+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

text only: the pages and five skills gained paragraphs, and two wrapped lines per skill were joined to stay under the 120-line cap

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · A failure between adding the hold and removing the stale pass leaves the PR reading as passed, though code, docs and AGENTS.md say it stays held (phase 3)

Returned by Phase3Reviewer to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r10 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r10 · finding [open] (reviewer: in scope) · docs/ops.md still says fr ops stub stamps schema_version 2 and describes only post-merge steps (phase 3)

Returned by Phase3Reviewer to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r11 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r11 · finding [open] (reviewer: in scope) · Acceptance row late-ops-published cites the scenario in its notes but has no int reference in its levels (phase 3)

Returned by Phase3Reviewer to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r12 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r12 · finding [open] (reviewer: in scope) · docs/ops.md does not say that each op of a longer walk must name the row, so earlier proofs are not bound to the build (phase 3)

Returned by Phase3Reviewer to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r13 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r13 · finding [open] (reviewer: in scope) · The fr-goal skill still says the PR body lists pre-merge rows with their exact walk command and a Ready-checklist line to tick, which R23 removed (phase 3)

Returned by Phase3Checker to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · Under repo, fr ops publish reads no ops-branch evidence, so it withdraws a valid pass when nothing changed (phase 3)

Returned by Phase3Reviewer to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · build_moved loses a proof when an fr-only commit follows a clean merge of the default branch, against R15 and docs/ops.md (phase 3)

Returned by Phase3Reviewer to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · build_moved now keeps a proof across a merge that dropped the default branch's code, once a clean merge follows it (phase 3)

Returned by Phase3Reviewer to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · For a schema-1 run, changing a closed op that names no row leaves gate:ops-pre-passed on and publish says nothing changed (phase 3)

Returned by Phase3Reviewer to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · Under repo, fr ops publish checks the current branch instead of the PR's, so it can publish a digest of ops the PR does not hold, or advise pushing the ops branch (phase 3)

Returned by Phase3Reviewer to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r7 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r7 · finding [open] (reviewer: in scope) · docs/explainers/01-fr-goal.md is stamped as still true but describes the pre-merge checkbox and command that R23 removed (phase 3)

Returned by Phase3Reviewer to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r8 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r8 · finding [open] (reviewer: in scope) · A checkout behind origin is told its ops are not pushed and to push, instead of to pull (phase 3)

Returned by Phase3Reviewer to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r9 created=2026-12-30T18:07:31+00:00 phase=3 state=open review_scope=in -->
### p3-r9 · finding [open] (reviewer: in scope) · fr ops publish says nothing was written but rewrites the repo's label definitions on each run, and the test fakes hide it (phase 3)

Returned by Phase3Reviewer to a review that was abandoned (ticket 84be86a32285); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p3-r14 created=2026-12-30T22:05:02+00:00 phase=3 state=open review_scope=in -->
### p3-r14 · finding [open] (reviewer: in scope) · fr ops publish judges proofs against the head the ops workspace was cut from, so after a code commit on the PR it says nothing changed and keeps gate:ops-pre-passed, against R15 and R19 (phase 3)

fr ops publish judges proofs against the head the ops workspace was cut from, so after a code commit on the PR it says nothing changed and keeps gate:ops-pre-passed, against R15 and R19.

<!-- fr:journal kind=finding scope=plan id=p3-r15 created=2026-12-30T22:05:02+00:00 phase=3 state=open review_scope=in -->
### p3-r15 · finding [open] (reviewer: in scope) · Under quiet on a machine without the gate's host record, the commands fr ops publish prints fail or make a valid proof stop counting, and the next publish withdraws a valid pass with nothing changed; the docs name the limit only for repo (phase 3)

Under quiet on a machine without the gate's host record, the commands fr ops publish prints fail or make a valid proof stop counting, and the next publish withdraws a valid pass with nothing changed; the docs name the limit only for repo.

<!-- fr:journal kind=finding scope=plan id=p3-r16 created=2026-12-30T22:05:02+00:00 phase=3 state=open review_scope=in -->
### p3-r16 · finding [open] (reviewer: in scope) · fr ops publish on a machine whose own finished record is older than the pass on the PR judges its old proofs on the live head and removes a valid pass that another machine gave later, with nothing changed; it never compares the pass marker's head with this machine's recorded head (phase 3)

fr ops publish on a machine whose own finished record is older than the pass on the PR judges its old proofs on the live head and removes a valid pass that another machine gave later, with nothing changed; it never compares the pass marker's head with this machine's recorded head.

<!-- fr:journal kind=finding scope=plan id=p3-r17 created=2026-12-30T22:05:02+00:00 phase=3 state=open review_scope=in -->
### p3-r17 · finding [open] (reviewer: in scope) · under quiet, fr ops publish on a machine whose ops-pre unit was sent back to stage 1 by changed ops and stopped there still counts its kept head as a finished record, so with its fr worktree behind it removes a valid pass another machine gave at the same head for the same digest; _ops_moved_here must also require stage 1 in gate.state.stages() (phase 3)

under quiet, fr ops publish on a machine whose ops-pre unit was sent back to stage 1 by changed ops and stopped there still counts its kept head as a finished record, so with its fr worktree behind it removes a valid pass another machine gave at the same head for the same digest; _ops_moved_here must also require stage 1 in gate.state.stages().

<!-- fr:journal kind=finding scope=plan id=p3-r18 created=2026-12-30T22:05:02+00:00 phase=3 state=open review_scope=in -->
### p3-r18 · finding [open] (reviewer: in scope) · fr ops publish crashes with an uncaught AssertionError (exit 1, no reason or remedy) on the machine that passed ops-pre under repo placement once the open PR's branch was moved to quiet by fr placement migrate-branch: its record is finished but has no artifact pin, and _ops_moved_here now asserts one where a366fc83d9 refused with StageFailed; put that refusal back in place of the assert (phase 3)

fr ops publish crashes with an uncaught AssertionError (exit 1, no reason or remedy) on the machine that passed ops-pre under repo placement once the open PR's branch was moved to quiet by fr placement migrate-branch: its record is finished but has no artifact pin, and _ops_moved_here now asserts one where a366fc83d9 refused with StageFailed; put that refusal back in place of the assert.

<!-- fr:journal kind=review scope=plan id=review-phase-3 created=2026-12-30T22:05:02+00:00 phase=3 -->
### review-phase-3 · review · Phase 3 review (phase 3)

Whole review by Phase3Reviewer raised 12 findings; its fix check called four files unrelated, so the review was issued again. Whole review by Phase3Reviewer2 confirmed p3-r1 to p3-r13 as fixed and raised two. Fix checks by fresh agents (Phase3Checker2 and later) raised the rest.

<!-- fr:journal kind=lens scope=plan id=lens-docs-accuracy-1 created=2026-12-30T22:05:02+00:00 phase=3 lens=docs-accuracy step=review-phase -->
### lens-docs-accuracy-1 · lens · The pages make exact claims about write order and proof validity, and two of them were false in the phase 3 review (phase 3)

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: A failure between adding the hold and removing the stale pass leaves the PR reading as passed, though code, docs and AGENTS.md say it stays held (phase 3)

Fixed in ff2b714e67; Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: Under repo, fr ops publish reads no ops-branch evidence, so it withdraws a valid pass when nothing changed (phase 3)

Fixed in ff2b714e67; Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: build_moved loses a proof when an fr-only commit follows a clean merge of the default branch, against R15 and docs/ops.md (phase 3)

Fixed in ce5d814b78; Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: build_moved now keeps a proof across a merge that dropped the default branch's code, once a clean merge follows it (phase 3)

Fixed in ce5d814b78; Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: For a schema-1 run, changing a closed op that names no row leaves gate:ops-pre-passed on and publish says nothing changed (phase 3)

Fixed in ff2b714e67; Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: Under repo, fr ops publish checks the current branch instead of the PR's, so it can publish a digest of ops the PR does not hold, or advise pushing the ops branch (phase 3)

Fixed in ff2b714e67; Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r7 -->
### p3-r7-resolved · finding [fixed] · resolves p3-r7: docs/explainers/01-fr-goal.md is stamped as still true but describes the pre-merge checkbox and command that R23 removed (phase 3)

Fixed in e75e2960c5; Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r8-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r8 -->
### p3-r8-resolved · finding [fixed] · resolves p3-r8: A checkout behind origin is told its ops are not pushed and to push, instead of to pull (phase 3)

Fixed in ff2b714e67; Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r9-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r9 -->
### p3-r9-resolved · finding [fixed] · resolves p3-r9: fr ops publish says nothing was written but rewrites the repo's label definitions on each run, and the test fakes hide it (phase 3)

Fixed in 39919dc138; Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r10-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r10 -->
### p3-r10-resolved · finding [fixed] · resolves p3-r10: docs/ops.md still says fr ops stub stamps schema_version 2 and describes only post-merge steps (phase 3)

Fixed in e75e2960c5; Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r11-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r11 -->
### p3-r11-resolved · finding [fixed] · resolves p3-r11: Acceptance row late-ops-published cites the scenario in its notes but has no int reference in its levels (phase 3)

Fixed in 1240070b15 (fr branch); Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r12-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r12 -->
### p3-r12-resolved · finding [fixed] · resolves p3-r12: docs/ops.md does not say that each op of a longer walk must name the row, so earlier proofs are not bound to the build (phase 3)

Fixed in e75e2960c5; Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r13-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r13 -->
### p3-r13-resolved · finding [fixed] · resolves p3-r13: The fr-goal skill still says the PR body lists pre-merge rows with their exact walk command and a Ready-checklist line to tick, which R23 removed (phase 3)

Fixed in 2bba6f813c; Phase3Reviewer2 confirmed it.

<!-- fr:journal kind=finding scope=plan id=p3-r14-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r14 -->
### p3-r14-resolved · finding [fixed] · resolves p3-r14: fr ops publish judges proofs against the head the ops workspace was cut from, so after a code commit on the PR it says nothing changed and keeps gate:ops-pre-passed, against R15 and R19 (phase 3)

Fixed in 9ee828d5f7; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p3-r15-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r15 -->
### p3-r15-resolved · finding [fixed] · resolves p3-r15: Under quiet on a machine without the gate's host record, the commands fr ops publish prints fail or make a valid proof stop counting, and the next publish withdraws a valid pass with nothing changed; the docs name the limit only for repo (phase 3)

Fixed in 9ee828d5f7; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p3-r16-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r16 -->
### p3-r16-resolved · finding [fixed] · resolves p3-r16: fr ops publish on a machine whose own finished record is older than the pass on the PR judges its old proofs on the live head and removes a valid pass that another machine gave later, with nothing changed; it never compares the pass marker's head with this machine's recorded head (phase 3)

Fixed in a366fc83d9; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=finding scope=plan id=p3-r17-resolved created=2026-12-30T22:05:02+00:00 phase=3 state=fixed resolves=p3-r17 -->
### p3-r17-resolved · finding [fixed] · resolves p3-r17: under quiet, fr ops publish on a machine whose ops-pre unit was sent back to stage 1 by changed ops and stopped there still counts its kept head as a finished record, so with its fr worktree behind it removes a valid pass another machine gave at the same head for the same digest; _ops_moved_here must also require stage 1 in gate.state.stages() (phase 3)

Fixed in 362322d0cb; a fresh reviewer confirmed it in a fix check.

<!-- fr:journal kind=decision scope=plan id=review-rounds-feat-batch-premerge-ops-coverage-2d24b2f933b5 created=2026-12-30T22:05:06+00:00 phase=3 decided_by=operator -->
### review-rounds-feat-batch-premerge-ops-coverage-2d24b2f933b5 · decision · the operator marks 1 open finding(s) as follow-ups (phase 3)

Open after 4 rounds of review, known open defects, for close-out to file where fr files issues:

- p3-r18

<!-- fr:journal kind=finding scope=plan id=p3-r18-resolved created=2026-12-30T22:05:06+00:00 phase=3 state=open resolves=p3-r18 out_of_scope=true answered_by=operator -->
### p3-r18-resolved · finding [out-of-scope] · resolves p3-r18: fr ops publish crashes with an uncaught AssertionError (exit 1, no reason or remedy) on the machine that passed ops-pre under repo placement once the open PR's branch was moved to quiet by fr placement migrate-branch: its record is finished but has no artifact pin, and _ops_moved_here now asserts one where a366fc83d9 refused with StageFailed; put that refusal back in place of the assert (phase 3)

A known open defect: the operator's answer to review-rounds-feat-batch-premerge-ops-coverage-2d24b2f933b5.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-devops-gate page and skill say the next ops-pre run trusts and runs a published op, which is false under repo (workspace must be cut again) and stealth (publish refuses)

fr-devops-gate page and skill say the next ops-pre run trusts and runs a published op, which is false under repo (workspace must be cut again) and stealth (publish refuses).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · ops.md, fr-devops-gate page and skill call the stage-3 rebase the one rewrite of the ops branch, but stage 1 now replays or merges it when the PR head moved

ops.md, fr-devops-gate page and skill call the stage-3 rebase the one rewrite of the ops branch, but stage 1 now replays or merges it when the PR head moved.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · The stage 2 tables in ops.md, the fr-devops-gate page and the skill omit the condition that every row the ops name has a walk that counts

The stage 2 tables in ops.md, the fr-devops-gate page and the skill omit the condition that every row the ops name has a walk that counts.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · The fr-debugging skill gives only schema_version 1 for the followup and then tells the agent to write rows or rows_without_op, which that version refuses

The fr-debugging skill gives only schema_version 1 for the followup and then tells the agent to write rows or rows_without_op, which that version refuses.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · fr-exit-gates says fr removes a passed label only just before passing that gate again, but fr ops publish withdraws gate:ops-pre-passed and passes nothing

fr-exit-gates says fr removes a passed label only just before passing that gate again, but fr ops publish withdraws gate:ops-pre-passed and passes nothing.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · fr-acceptance is stamped still true but tells the reader to prove a pre-merge owed row with set-status --walk, while the gate now needs its op closed

fr-acceptance is stamped still true but tells the reader to prove a pre-merge owed row with set-status --walk, while the gate now needs its op closed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r7 · finding [open] (reviewer: in scope) · The refresh sections say only stages 4 to 7 compare ops with the artifact branch, and the loop says only under quiet, but the ops-pre unit does it too under quiet and stealth

The refresh sections say only stages 4 to 7 compare ops with the artifact branch, and the loop says only under quiet, but the ops-pre unit does it too under quiet and stealth.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r8 · finding [open] (reviewer: in scope) · The evidence section of ops.md lists the op entry lines without head, text, harness and model

The evidence section of ops.md lists the op entry lines without head, text, harness and model.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r9 · finding [open] (reviewer: in scope) · ops.md and fr-debugging offer rows_without_op for a debug run without saying it is refused with no ops or tester steps beside it, where none is the way

ops.md and fr-debugging offer rows_without_op for a debug run without saying it is refused with no ops or tester steps beside it, where none is the way.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r10 · finding [open] (reviewer: in scope) · The new refusal of a person's pre-merge commands under spec and PR-body headings is described on no page; ops.md covers only the post-merge one

The new refusal of a person's pre-merge commands under spec and PR-body headings is described on no page; ops.md covers only the post-merge one.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r11 · finding [open] (reviewer: in scope) · ops.md says fr ops stub stops and writes nothing on a declared id, but an existing walk-<row-id> is skipped and the rest is written

ops.md says fr ops stub stops and writes nothing on a declared id, but an existing walk-<row-id> is skipped and the rest is written.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r12 · finding [open] (reviewer: in scope) · The acceptance reference says every gate needs status walked and that closing an op walks each row, contradicting its own ops-pre text and the several-ops rule

The acceptance reference says every gate needs status walked and that closing an op walks each row, contradicting its own ops-pre text and the several-ops rule.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-docs-accuracy-r13 · finding [open] (reviewer: in scope) · workflow-shapes lists the deliver row check before the leftovers and unaccounted items, but the code runs it after them

workflow-shapes lists the deliver row check before the leftovers and unaccounted items, but the code runs it after them.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r14 created=2026-12-31T01:13:13+00:00 state=open review_scope=out -->
### l-docs-accuracy-r14 · finding [open] (reviewer: out of scope) · The opening of verification-strategies says walk runs the pre-merge strategies and deliver waits for the walk, which holds only for agent-driven ones

The opening of verification-strategies says walk runs the pre-merge strategies and deliver waits for the walk, which holds only for agent-driven ones.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · fr ops publish ends in an uncaught forge error, with no reason and no "nothing written", when the PR read inside recorded_open fails

fr ops publish ends in an uncaught forge error, with no reason and no "nothing written", when the PR read inside recorded_open fails.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · A row walk that cannot be written (OSError in after, any error in settle) ends fr ops prove or apply in a traceback and leaves the op's entry uncommitted and unsaid

A row walk that cannot be written (OSError in after, any error in settle) ends fr ops prove or apply in a traceback and leaves the op's entry uncommitted and unsaid.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · build_moved drops the reason git could not judge the proof, and the stage tells the operator the product code changed and to prove again

build_moved drops the reason git could not judge the proof, and the stage tells the operator the product code changed and to prove again.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · _amending_fragment discards the GitRefusal of an ambiguous remote and prints origin commands that cannot clear it, and reads a failed git remote as no remote

_amending_fragment discards the GitRefusal of an ambiguous remote and prints origin commands that cannot clear it, and reads a failed git remote as no remote.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · The ops-pre unit passes a delivered run with no warning for a pre-merge row whose strategy does not resolve, because _warn_uncovered reads only missing rows

The ops-pre unit passes a delivered run with no warning for a pre-merge row whose strategy does not resolve, because _warn_uncovered reads only missing rows.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · A proof or walk forged in an earlier PR head counts as the operator's once the PR removes it, because only the current head's records are excluded while the ops branch is carried across heads; stage 1 passed and walked the row with no proof made

A proof or walk forged in an earlier PR head counts as the operator's once the PR removes it, because only the current head's records are excluded while the ops branch is carried across heads; stage 1 passed and walked the row with no proof made.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · fr ops trust and the prove/attest prompts never show the rows an op walks, so an operator can sign off an acceptance row without seeing it

fr ops trust and the prove/attest prompts never show the rows an op walks, so an operator can sign off an acceptance row without seeing it.

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-security-r3 · finding [open] (reviewer: in scope) · The head of a PR-carried op entry reaches git rev-list unvalidated, so a value such as --output=<path> creates or truncates a file outside the checkout

The head of a PR-carried op entry reaches git rev-list unvalidated, so a value such as --output=<path> creates or truncates a file outside the checkout.

<!-- fr:journal kind=finding scope=plan id=l-security-r4 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-security-r4 · finding [open] (reviewer: in scope) · Row ids with terminal control codes are printed raw by the ops-pre gate's new warning and by fr ops publish, so a PR can rewrite what the operator reads before confirming the pass

Row ids with terminal control codes are printed raw by the ops-pre gate's new warning and by fr ops publish, so a PR can rewrite what the operator reads before confirming the pass.

<!-- fr:journal kind=finding scope=plan id=l-security-r5 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-security-r5 · finding [open] (reviewer: in scope) · fr ops stub writes the branch and scenario unquoted into the shell commands of walk ops, so a crafted value adds a command that the operator is told to run

fr ops stub writes the branch and scenario unquoted into the shell commands of walk ops, so a crafted value adds a command that the operator is told to run.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test drives deliver's refusal of a person's pre-merge commands in the live PR body (R24); switching the branch off passes the related tests

No test drives deliver's refusal of a person's pre-merge commands in the live PR body (R24); switching the branch off passes the related tests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · No test checks that resolving spec review prints the pre-merge rows warning (R4); deleting the call in run_cmd passes the related tests

No test checks that resolving spec review prints the pre-merge rows warning (R4); deleting the call in run_cmd passes the related tests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · No test renders a debug run's PR body with its pre-merge rows (R23); dropping them from _obligation_sections passes the related tests

No test renders a debug run's PR body with its pre-merge rows (R23); dropping them from _obligation_sections passes the related tests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · No test has fr ops publish withdraw a pass for a row that is open while its op is closed (R19); removing the row half of recorded_open passes the related tests

No test has fr ops publish withdraw a pass for a row that is open while its op is closed (R19); removing the row half of recorded_open passes the related tests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · The whole-file none: that leaves every row out (R5) is tested only as a plain argument; unbinding it from ops.yaml and from the debug followup passes the related tests

The whole-file none: that leaves every row out (R5) is tested only as a plain argument; unbinding it from ops.yaml and from the debug followup passes the related tests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · The recovery commands the ops-pre unit prints for an attested op and for a checked op (--again) are untested (R16); replacing both with wrong text passes the related tests

The recovery commands the ops-pre unit prints for an attested op and for a checked op (--again) are untested (R16); replacing both with wrong text passes the related tests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · artifacts.acceptance: off is untested once an op names rows (R8); breaking the guards in holds.py and row_walks.py passes the related tests

artifacts.acceptance: off is untested once an op names rows (R8); breaking the guards in holds.py and row_walks.py passes the related tests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-tests-r8 · finding [open] (reviewer: in scope) · Six failure paths have no test: an unwritable walk after a recorded op, an unresolved strategy at prove, forge.comments off at publish, mismatched --run and --plan, a blank --harness or --model, and unreadable coverage in the gate's warning

Six failure paths have no test: an unwritable walk after a recorded op, an unresolved strategy at prove, forge.comments off at publish, mismatched --run and --plan, a blank --harness or --model, and unreadable coverage in the gate's warning.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-31T01:13:13+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · An acceptance fragment that does not parse at any earlier PR head the gate saw makes stage 2 refuse for good under repo, even after the PR repairs it and the workspace is cut again, because Exclusions.walks now reads every head kept in the host state; the message blames the current head and no command clears it

An acceptance fragment that does not parse at any earlier PR head the gate saw makes stage 2 refuse for good under repo, even after the PR repairs it and the workspace is cut again, because Exclusions.walks now reads every head kept in the host state; the message blames the current head and no command clears it.

<!-- fr:journal kind=decision scope=plan id=premerge-own-records-only created=2026-12-31T01:13:13+00:00 -->
### premerge-own-records-only · decision · Under repo a record or a pre-merge walk counts only when fr ops made it in this clone

From l-security-r1. fr notes a digest of each op record and row walk it writes on the ops branch in the clone's git directory (`fr.ops.own_records`). A record without a note never closes an op, whichever PR head carried it and however it reached the workspace. So a proof made on another machine, or by an older fr, is asked for again. The other sets leave out what any PR head the gate knew could have carried (`fr.ops.earlier_heads`).

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-31T01:13:13+00:00 -->
### lens-review-1 · review · Lens review: docs accuracy, errors, security, tests

One fresh reviewer per lens over the whole diff: 32 findings. Two fix checks by fresh agents (LensChecker, LensChecker2) confirmed them all and raised one more, l-errors-r6, which is fixed too. Nothing is open.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-devops-gate page and skill say the next ops-pre run trusts and runs a published op, which is false under repo (workspace must be cut again) and stealth (publish refuses)

Fixed in f98cfb845e and e7bcba2a9c; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: ops.md, fr-devops-gate page and skill call the stage-3 rebase the one rewrite of the ops branch, but stage 1 now replays or merges it when the PR head moved

Fixed in f98cfb845e; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: The stage 2 tables in ops.md, the fr-devops-gate page and the skill omit the condition that every row the ops name has a walk that counts

Fixed in f98cfb845e; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: The fr-debugging skill gives only schema_version 1 for the followup and then tells the agent to write rows or rows_without_op, which that version refuses

Fixed in 8dbbd22993; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: fr-exit-gates says fr removes a passed label only just before passing that gate again, but fr ops publish withdraws gate:ops-pre-passed and passes nothing

Fixed in c0c195a739; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: fr-acceptance is stamped still true but tells the reader to prove a pre-merge owed row with set-status --walk, while the gate now needs its op closed

Fixed in 260c262db8; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r7 -->
### l-docs-accuracy-r7-resolved · finding [fixed] · resolves l-docs-accuracy-r7: The refresh sections say only stages 4 to 7 compare ops with the artifact branch, and the loop says only under quiet, but the ops-pre unit does it too under quiet and stealth

Fixed in f98cfb845e; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r8 -->
### l-docs-accuracy-r8-resolved · finding [fixed] · resolves l-docs-accuracy-r8: The evidence section of ops.md lists the op entry lines without head, text, harness and model

Fixed in f98cfb845e; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r9 -->
### l-docs-accuracy-r9-resolved · finding [fixed] · resolves l-docs-accuracy-r9: ops.md and fr-debugging offer rows_without_op for a debug run without saying it is refused with no ops or tester steps beside it, where none is the way

Fixed in f98cfb845e, 8dbbd22993 and e7bcba2a9c; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r10 -->
### l-docs-accuracy-r10-resolved · finding [fixed] · resolves l-docs-accuracy-r10: The new refusal of a person's pre-merge commands under spec and PR-body headings is described on no page; ops.md covers only the post-merge one

Fixed in f98cfb845e; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r11 -->
### l-docs-accuracy-r11-resolved · finding [fixed] · resolves l-docs-accuracy-r11: ops.md says fr ops stub stops and writes nothing on a declared id, but an existing walk-<row-id> is skipped and the rest is written

Fixed in f98cfb845e; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r12 -->
### l-docs-accuracy-r12-resolved · finding [fixed] · resolves l-docs-accuracy-r12: The acceptance reference says every gate needs status walked and that closing an op walks each row, contradicting its own ops-pre text and the several-ops rule

Fixed in 260c262db8; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r13 -->
### l-docs-accuracy-r13-resolved · finding [fixed] · resolves l-docs-accuracy-r13: workflow-shapes lists the deliver row check before the leftovers and unaccounted items, but the code runs it after them

Fixed in 6f253bc1d6; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r14-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-docs-accuracy-r14 -->
### l-docs-accuracy-r14-resolved · finding [fixed] · resolves l-docs-accuracy-r14: The opening of verification-strategies says walk runs the pre-merge strategies and deliver waits for the walk, which holds only for agent-driven ones

Fixed in 260c262db8; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: fr ops publish ends in an uncaught forge error, with no reason and no "nothing written", when the PR read inside recorded_open fails

Fixed in d1052efc1c; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: A row walk that cannot be written (OSError in after, any error in settle) ends fr ops prove or apply in a traceback and leaves the op's entry uncommitted and unsaid

Fixed in 40f33203df; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: build_moved drops the reason git could not judge the proof, and the stage tells the operator the product code changed and to prove again

Fixed in 75a71b712f; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: _amending_fragment discards the GitRefusal of an ambiguous remote and prints origin commands that cannot clear it, and reads a failed git remote as no remote

Fixed in 40f33203df; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: The ops-pre unit passes a delivered run with no warning for a pre-merge row whose strategy does not resolve, because _warn_uncovered reads only missing rows

Fixed in 75a71b712f; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: A proof or walk forged in an earlier PR head counts as the operator's once the PR removes it, because only the current head's records are excluded while the ops branch is carried across heads; stage 1 passed and walked the row with no proof made

Fixed in 75a71b712f and 40f33203df; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: fr ops trust and the prove/attest prompts never show the rows an op walks, so an operator can sign off an acceptance row without seeing it

Fixed in 7040c80662; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-security-r3 -->
### l-security-r3-resolved · finding [fixed] · resolves l-security-r3: The head of a PR-carried op entry reaches git rev-list unvalidated, so a value such as --output=<path> creates or truncates a file outside the checkout

Fixed in 75a71b712f; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-security-r4-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-security-r4 -->
### l-security-r4-resolved · finding [fixed] · resolves l-security-r4: Row ids with terminal control codes are printed raw by the ops-pre gate's new warning and by fr ops publish, so a PR can rewrite what the operator reads before confirming the pass

Fixed in da110ebe6d; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-security-r5-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-security-r5 -->
### l-security-r5-resolved · finding [fixed] · resolves l-security-r5: fr ops stub writes the branch and scenario unquoted into the shell commands of walk ops, so a crafted value adds a command that the operator is told to run

Fixed in eca47f0b3c; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test drives deliver's refusal of a person's pre-merge commands in the live PR body (R24); switching the branch off passes the related tests

Fixed in 41384fe795; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: No test checks that resolving spec review prints the pre-merge rows warning (R4); deleting the call in run_cmd passes the related tests

Fixed in da8b1bb876; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: No test renders a debug run's PR body with its pre-merge rows (R23); dropping them from _obligation_sections passes the related tests

Fixed in da8b1bb876; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: No test has fr ops publish withdraw a pass for a row that is open while its op is closed (R19); removing the row half of recorded_open passes the related tests

Fixed in 4b132d90ef; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: The whole-file none: that leaves every row out (R5) is tested only as a plain argument; unbinding it from ops.yaml and from the debug followup passes the related tests

Fixed in da8b1bb876; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: The recovery commands the ops-pre unit prints for an attested op and for a checked op (--again) are untested (R16); replacing both with wrong text passes the related tests

Fixed in 4b132d90ef; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: artifacts.acceptance: off is untested once an op names rows (R8); breaking the guards in holds.py and row_walks.py passes the related tests

Fixed in 4b132d90ef; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-tests-r8 -->
### l-tests-r8-resolved · finding [fixed] · resolves l-tests-r8: Six failure paths have no test: an unwritable walk after a recorded op, an unresolved strategy at prove, forge.comments off at publish, mismatched --run and --plan, a blank --harness or --model, and unreadable coverage in the gate's warning

Fixed in 4b132d90ef and 88c82cd5a6; a fresh checker confirmed it.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-31T01:13:13+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: An acceptance fragment that does not parse at any earlier PR head the gate saw makes stage 2 refuse for good under repo, even after the PR repairs it and the workspace is cut again, because Exclusions.walks now reads every head kept in the host state; the message blames the current head and no command clears it

Fixed in 50b3a2376f; a fresh checker confirmed it.
