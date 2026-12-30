<!-- fr:journal-schema=7 -->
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
