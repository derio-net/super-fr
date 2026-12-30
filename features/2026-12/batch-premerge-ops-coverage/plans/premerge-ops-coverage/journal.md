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
