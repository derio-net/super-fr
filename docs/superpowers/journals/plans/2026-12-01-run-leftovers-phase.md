<!-- fr:journal-schema=4 -->
# Journal: 2026-12-01-run-leftovers-phase

<!-- fr:journal kind=decision scope=plan id=leftover-fix-reopens-first created=2026-12-01T22:39:30+00:00 phase=1 -->
### leftover-fix-reopens-first · decision · A leftover's "fix it" way out reopens it first, so the fix needs no operator (phase 1)

`unauthorized_fixes` (unchanged) refuses a `fixed` record straight out of an effective
out-of-scope without `answered_by=operator`. So the "fix it" line that R3/R4/R5 print is
`fr journal add --kind finding --resolves <id> --state open ...` (a reopen; `--phase N` or
`--global` in a plan journal), fix it, then `fr journal resolve --state fixed`, which needs
no operator. Verified through the CLI (reopen, fix, `fr journal check` exits 0). The other
way out is an out-of-scope record carrying `--answered-by operator` (R2).

<!-- fr:journal kind=decision scope=plan id=reverse-check-window created=2026-12-01T22:39:30+00:00 phase=1 -->
### reverse-check-window · decision · R1a's reverse check: own-phase ids only, refuted ones exempt, skipped over a malformed or unreadable return (phase 1)

A phase review owns `p<N>(<letter>)?-r<k>` for ITS phase N (a finding filed against a later
phase keeps its reviewer's phase in its id). The window is the step's `since` (created at
or after it, to the second) — the rule the spec/debug forward check already used, now one
helper `created_since`. A minted id already resolved `refuted` no longer refuses (the
journal is append-only, so that is the cure the refusal names). When a block is malformed
the forward refusal already fires and the reverse direction waits for the re-dispatch; when
a return is unreadable it is noted `unobserved=reviewer-return`.

<!-- fr:journal kind=discovery scope=plan id=leftover-fixture-renames created=2026-12-01T22:39:30+00:00 phase=1 -->
### leftover-fixture-renames · discovery · Existing fixtures that filed a run-authored id out of scope now model a reviewer's `out` finding (phase 1)

`tests/unit/test_deliver_leftovers.py` and `tests/unit/test_journal_file.py` used `f1`
(run-authored, untagged) as a truly out-of-scope finding; under R1 that is a leftover, so
they now use the spec reviewer's `s1` tagged `out`. `test_journal_cmd.py`'s
`test_require_reviews_passes_with_only_out_of_scope_findings` likewise journals `p1-r1`
tagged `out`, and `tests/integration/test_exit_gates_deliver.py`'s `p1-f2` is now
`p1-r2` (the fast tier's first pass caught it). No `review-findings` fixture needed renaming: the verdict capture for
`check_returned_findings-problems` holds malformed returns, over which the reverse check
waits.

<!-- fr:journal kind=discovery scope=plan id=docs-stale-until-phase-3 created=2026-12-01T22:39:30+00:00 phase=1 -->
### docs-stale-until-phase-3 · discovery · fr docs check reports fr-debugging.md, reference/cli.md and reference/workflow-shapes.md stale (phase 1)

This phase touched code those pages cover (journal model/file/leftovers, journal_cmd,
run_cmd, deliver, the review-return checks). Phase 3's prose task (R15) owns the page
edits; `deliver` refuses until then.

<!-- fr:journal kind=discovery scope=plan id=plan-spec-journal-slug-public created=2026-12-01T22:39:30+00:00 phase=1 -->
### plan-spec-journal-slug-public · discovery · fr.plan_review.journal._spec_journal_slug renamed plan_spec_journal_slug (phase 1)

journal-check reads the journal of the spec a plan's `_meta.yaml` names through it; it was
already imported across modules (`plan_review/sizing.py`), so it is public now.

<!-- fr:journal kind=discovery scope=plan id=fast-tier-workers created=2026-12-01T22:39:30+00:00 phase=1 -->
### fast-tier-workers · discovery · The fast tier selects ~12.4k tests here (journal.model is imported almost everywhere); run with -n 6 (phase 1)

`--fr-scope origin/main` selected 12,443 tests because this phase changes
`fr.journal.model`. At `-n 2` on this loaded host (load ~15 on 12 cores) it paced at ~3 h,
so it ran with the same selection at `-n 6`: 12325 passed, 118 skipped in 35 min, after
the last code commit.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-01T22:39:30+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the reverse check reuses the one dispatch walk and one message builder (review_return.unreturned_problem) from both callers; the only cleanup, passing the lens grammar's match instead of a lambda, landed in its own commit

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-01T22:39:30+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

the filing refusal and the archive body read leftover_ids through the formatter (fr.journal.leftovers) and the one _ends_in filter; nothing duplicated to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-01T23:55:20+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · R1a's phase reverse check owned only the reviewed phase's ids (phase 1)

Raised by the independent phase-1 reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-01T23:55:20+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · R1a judged only ids journaled inside a review window (phase 1)

Raised by the independent phase-1 reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-01T23:55:20+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · legacy s-r<k> spec-reviewer ids counted as run-authored (phase 1)

Raised by the independent phase-1 reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-01T23:55:20+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · printed reopen line reused a derived id (phase 1)

Raised by the independent phase-1 reviewer; verified against the code by the orchestrator.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-01T23:55:20+00:00 phase=1 -->
### review-p1 · review · phase 1 review: 4 findings, all in scope, all fixed (phase 1)

Dispatched reviewer read journal/model.py, journal/leftovers.py, journal/file.py, run/review_return.py, run/evidence/review.py and lenses.py, run/deliver.py, record/pr_body.py, archive_followups.py, journal_cmd.py, run_cmd.py and the tests. Confirmed R1-R5, layering and the fixture renames; judged the executor reopen-first decision sound. Raised p1-r1..p1-r4, all fixed with tests (86331a99f, e1682a4b7, c6cc2682e, 9c80a506b); fast tier 12420 passed.

<!-- fr:journal kind=decision scope=plan id=reverse-check-window-2 created=2026-12-01T23:55:20+00:00 phase=1 -->
### reverse-check-window-2 · decision · Supersedes reverse-check-window: a phase review owns every phase id (p1-r1); the later-phase filing case still holds because the id is in the reviewer block (phase 1)

Review p1-r1 showed own-phase narrowing left a minting route.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-01T23:55:20+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: R1a's phase reverse check owned only the reviewed phase's ids (phase 1)

Fixed in 86331a99f: _owns removed, a phase review owns the whole FINDING_ID_RE; pinned by TestReverseReviewerReturn::test_a_phase_review_owns_every_phases_ids_not_only_its_own (later-phase filing still pinned by test_a_reviewer_files_a_later_phases_finding_under_its_own_phase).

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-01T23:55:20+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: R1a judged only ids journaled inside a review window (phase 1)

Fixed in e1682a4b7: the record engine (_check_reviewer_ids) and fr journal add refuse a reviewer-grammar finding id unless the writing step is the review that owns that grammar (review_target, owned_id_grammars; no step ids hard-coded); pinned by tests/unit/test_record_reviewer_ids.py and test_record_verbs.py::test_journal_add_with_no_run_journals_a_reviewer_grammar_id.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-01T23:55:20+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: legacy s-r<k> spec-reviewer ids counted as run-authored (phase 1)

Fixed in e1682a4b7: frozen LEGACY_SPEC_FINDING_ID_RE, owned by the spec target at reverse check and write time, read through reviewer_id_grammars(); pinned by test_the_spec_reviewers_legacy_spelling_tagged_out_is_not_a_leftover and the s-r1-13 write-time cases. Blast radius measured: 0 leftovers in all 16 live plan and 22 live spec journals.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-01T23:55:20+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: printed reopen line reused a derived id (phase 1)

Fixed in c6cc2682e: --id <fid>-reopen-<n>; pinned by TestJournalCheckLeftovers::test_the_printed_reopen_and_fix_lines_work_twice through the real CLI.
