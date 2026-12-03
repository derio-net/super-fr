<!-- fr:journal-schema=4 -->
# Journal: 2026-11-29-batch-ci-evidence-truth

<!-- fr:journal kind=discovery scope=plan id=p1-held-counts-origin-refs created=2026-11-29T19:48:15+00:00 phase=1 -->
### p1-held-counts-origin-refs · discovery · Row.refs() includes origin refs, so a skipped row counts its origin ref too (phase 1)

The behind-branch warning counts every ref of a row only the default ref holds (origin plus level refs), so a one-level row reads as 2 refs of 1 row.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-11-29T19:48:15+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

one record key added beside base_sha; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-29T19:56:58+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · acceptance-matrix.md:145 behind-branch paragraph is a lazy continuation of the local debt bullet (phase 1)

acceptance-matrix.md:145 behind-branch paragraph is a lazy continuation of the local debt bullet

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-29T19:56:58+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · a ci-ok failure whose Actions run has not concluded yet is still refused as failed in the #1752 window (phase 1)

a ci-ok failure whose Actions run has not concluded yet is still refused as failed in the #1752 window

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-29T19:56:58+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · R1's pending stop fires on any unfinished check incl. a forever-pending commit status (phase 1)

R1's pending stop fires on any unfinished check incl. a forever-pending commit status

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-11-29T19:56:58+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · the not-ci_sha branch's unfinished check over walked is now dead code (phase 1)

the not-ci_sha branch's unfinished check over walked is now dead code

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-11-29T19:56:58+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · the commit_checks record-shape docstrings omit run_conclusion (phase 1)

the commit_checks record-shape docstrings omit run_conclusion

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-11-29T19:56:58+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · held_refs' None paths (quiet/stealth, no default ref, git error) have no test (phase 1)

held_refs' None paths (quiet/stealth, no default ref, git error) have no test

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-11-29T19:56:58+00:00 phase=1 state=open review_scope=out -->
### p1-r7 · finding [open] (reviewer: out of scope) · triage/queue_exec.py:886's own _superseded still reads a ci-ok failure in a cancelled run as failed (phase 1)

triage/queue_exec.py:886's own _superseded still reads a ci-ok failure in a cancelled run as failed

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-11-29T19:56:58+00:00 phase=1 -->
### review-p1 · review · phase 1 code review: 7 findings (p1-r1..r6 in scope, p1-r7 out) (phase 1)

Independent reviewer over 1ade3bf62..6c1a4bd96 against R1-R7 and Designs A/B: requirements met; six in-scope findings (five fixed, p1-r4 refuted after p1-r3's fix made the branch live), one out of scope (the wave queue's own _superseded).

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-29T19:56:58+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: acceptance-matrix.md:145 behind-branch paragraph is a lazy continuation of the local debt bullet (phase 1)

0d5747a4e: moved to its own short-sentence paragraph beside the fold/merged-feature text.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-29T19:56:58+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: a ci-ok failure whose Actions run has not concluded yet is still refused as failed in the #1752 window (phase 1)

0d5747a4e: records carry run_status; a non-success gate whose run is not completed is rerunning (pending); test_a_failed_gate_whose_run_is_still_going_is_pending.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-29T19:56:58+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: R1's pending stop fires on any unfinished check incl. a forever-pending commit status (phase 1)

0d5747a4e: only an unfinished check run (workflow non-empty) stops the walk; test_a_status_left_pending_on_head_does_not_hold_the_walk.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-11-29T19:56:58+00:00 phase=1 state=refuted resolves=p1-r4 -->
### p1-r4-resolved · finding [refuted] · resolves p1-r4: the not-ci_sha branch's unfinished check over walked is now dead code (phase 1)

After the p1-r3 fix the branch is live again: an unfinished commit status no longer stops the walk, so with no gate anywhere it reaches that branch; 0d5747a4e adds a comment saying so.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-11-29T19:56:58+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: the commit_checks record-shape docstrings omit run_conclusion (phase 1)

0d5747a4e: ghclient protocol and _commit_check_records docstrings list run_status and run_conclusion.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-11-29T19:56:58+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: held_refs' None paths (quiet/stealth, no default ref, git error) have no test (phase 1)

0d5747a4e: four direct held_refs tests (up to date, no default ref, git exit 128, quiet placement).

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-11-29T19:56:58+00:00 phase=1 state=open resolves=p1-r7 out_of_scope=true -->
### p1-r7-resolved · finding [out-of-scope] · resolves p1-r7: triage/queue_exec.py:886's own _superseded still reads a ci-ok failure in a cancelled run as failed (phase 1)

Not caused by this change: fr.triage.queue_exec keeps its own _superseded over commit_checks; the spec scopes R2 to fr.run.ci_evidence. The new run_conclusion/run_status fields make the same fix there a small follow-up.

<!-- fr:journal kind=discovery scope=plan id=p2-spec-review-tests-owe-a-return created=2026-11-29T20:21:22+00:00 phase=2 -->
### p2-spec-review-tests-owe-a-return · discovery · an existing spec-review happy-path test now owes the reviewer's returned block (phase 2)

test_run_evidence_separate_context.py's spec-review happy path dispatched a reviewer with no
readable return, which R9 now notes as unobserved=reviewer-return; the test now appends the
reviewer's `none` block so its exact evidence pin still holds. Other spec-review and
fr-debugging shape tests run with no readable transcript and pass with the unobserved warning.

<!-- fr:journal kind=discovery scope=plan id=p2-historical-flat-review-moot created=2026-11-29T20:21:22+00:00 phase=2 -->
### p2-historical-flat-review-moot · discovery · a historical flat review is refused before the returned-block check (phase 2)

reviewer=historical is refused on any flat unit (refuse_unboundable_historical), so the
"historical review is not checked" case is only reachable on a phase target; findings_witness
still skips the check whenever the reviewer is historical.

<!-- fr:journal kind=discovery scope=plan id=p2-acceptance-row-not-moved created=2026-11-29T20:21:22+00:00 phase=2 -->
### p2-acceptance-row-not-moved · discovery · review-block-every-reviewer is still not-implemented in the feature fragment (phase 2)

Phase 2 adds the CI tests for R8-R10 (tests/unit/test_run_review_return_resolve.py,
test_run_review_return.py, test_run_cli.py, test_spec_reviewer_agent.py), but the row's status
and levels were not moved here (phase 1 left its rows as well); the orchestrator should set it
to ci with those level refs before deliver.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-29T20:21:22+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

two regexes and a pure rule function added beside the phase rule; the phase text is reused unchanged, nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-11-29T20:21:22+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the journaled-set filter moved into its own helper (_journaled_findings) during green; nothing further to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-11-29T20:21:22+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

one conditional brief key spread from an existing helper; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-29T20:35:51+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · a re-run or second reviewer of spec-review/debug review cannot pass: the rule numbers s<k>/d-r<k> from 1 and record apply refuses the repeated id (phase 2)

review_return.py review_findings_rule_for, fr-spec-reviewer.md, evidence/review.py duplicate hint.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-11-29T20:35:51+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · acceptance row review-block-every-reviewer is still not-implemented with no levels though phase 2 added its CI tests (phase 2)

docs/acceptance/features/2026-11-29-batch-ci-evidence-truth.yaml

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-11-29T20:35:51+00:00 phase=2 -->
### review-p2 · review · phase 2 code review: 2 findings, both in scope (phase 2)

Independent reviewer over 3865e113e..6e1e5cb7a against R8-R10 and Design C: R8 coverage, R9 filter, R10 briefs, fr-goal-light's spec-plan-review fit and the agents recipe verified; 292 targeted tests run. p2-r1 fixed, p2-r2 refuted (rows move at deliver).

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-29T20:35:51+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: a re-run or second reviewer of spec-review/debug review cannot pass: the rule numbers s<k>/d-r<k> from 1 and record apply refuses the repeated id (phase 2)

d67c7abe5: the flat rule, the agent file and the duplicate-id hint say k continues after the highest id already in the journal (a second reviewer after the first's); agents kind 8 unreleased, so its sha pin moved in place and .claude/agents re-rendered; tests test_a_spec_review_rerun_numbering_on_from_the_journal_resolves and test_the_flat_rule_tells_the_reviewer_to_number_on_from_the_journal.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-11-29T20:35:51+00:00 phase=2 state=refuted resolves=p2-r2 -->
### p2-r2-resolved · finding [refuted] · resolves p2-r2: acceptance row review-block-every-reviewer is still not-implemented with no levels though phase 2 added its CI tests (phase 2)

Not a defect of phase 2: every row of this feature moves to ci with its test refs in one set-status pass at deliver, once all three phases' tests exist (phase 1's rows are in the same state by design); deliver's leftovers gate refuses while any stays owed.

<!-- fr:journal kind=discovery scope=plan id=p3-round-repr-captures created=2026-11-29T21:03:26+00:00 phase=3 -->
### p3-round-repr-captures · discovery · two run_verdict provenance captures hold a Round repr/JSON, so the new option_labels field moved them (phase 3)

tests/fixtures/run_verdict/provenance/observed_gate_rounds-read.json and derive_gate_answer-observed.json print a Round; each gained `option_labels=None` / `"option_labels": null`, and question_rounds_refusal-undeclared-two.json gained the third trigger in the count-mismatch fix text (Design E). No other output moved.

<!-- fr:journal kind=discovery scope=plan id=p3-migrate-found-no-live-record created=2026-11-29T21:03:26+00:00 phase=3 -->
### p3-migrate-found-no-live-record · discovery · fr migrate artifacts --yes found nothing to restamp after the record kind moved to 13 (phase 3)

The run had no live step record on disk when the kind moved (phase 2's records were applied and deleted), so the migration reported every artifact current and made no commit; this record is written at 13 directly. The 12 -> 13 hop is covered by tests/unit/test_record_reopened.py instead.

<!-- fr:journal kind=discovery scope=plan id=p3-claimed-covers-unobserved-gate created=2026-11-29T21:03:26+00:00 phase=3 -->
### p3-claimed-covers-unobserved-gate · discovery · answer-reopened-scope is marked claimed on both unreadable paths (phase 3)

record_round_two takes `claimed`, true when round 1 has no answer pairs or no offered labels (an observed transcript fr cannot pair) and when the gate is unobserved at all; the spec-journal decision body then reads `Trigger: answer-reopened-scope — claimed (fr cannot read the offered options).` (R16).

<!-- fr:journal kind=finding scope=plan id=p3-opencode-spec-review-test-owes-a-return created=2026-11-29T21:03:26+00:00 phase=3 state=open review_scope=in -->
### p3-opencode-spec-review-test-owes-a-return · finding [open] (reviewer: in scope) · test_the_tiered_opencode_spec_reviewer_is_the_named_reviewer fails since phase 2's returned-block check (phase 3)

tests/unit/test_run_observed_resolve_opencode.py::test_the_tiered_opencode_spec_reviewer_is_the_named_reviewer exits 2: "reviewer ses_rev returned no review-findings block" and "ses_gen1: review-findings block id 'p2a-r1' is not the brief's s<k>". Phase 3 touches no review code or this test (last changed in #1519); it is the OpenCode twin of phase 2's discovery p2-spec-review-tests-owe-a-return: its fixture reviewer return needs a `review-findings` block with s<k> ids.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-11-29T21:03:26+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

one new module of three small functions written to the spec's shape; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-11-29T21:03:26+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

one helper beside settle_cmd and one call after the verdict; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-11-29T21:03:26+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

one optional Round field and one reader beside _question_texts, threaded through the shared round rule; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t4 created=2026-11-29T21:03:26+00:00 phase=3 -->
### no-refactor-p3-t4 · discovery · no-refactor-because P3.T4 (phase 3)

one verdict row with two small helpers, a stamp-only hop mirroring record_lens; nothing to clean

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-11-29T21:36:11+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · guard_v12_record chains guard_v11_record's lens refusal, so a valid v12 record carrying a lens journal item is refused and stranded at 12 (phase 3)

guard_v12_record chains guard_v11_record's lens refusal, so a valid v12 record carrying a lens journal item is refused and stranded at 12

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-11-29T21:36:11+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · _foreign_block silently skips an unnamed real reviewer whose block uses another review's grammar; no warning and the wiring is untested (phase 3)

_foreign_block silently skips an unnamed real reviewer whose block uses another review's grammar; no warning and the wiring is untested

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-11-29T21:36:11+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · _offered treats a multi-select of labels containing ', ' and an empty answer as free text, wrongly accepting answer-reopened-scope (phase 3)

_offered treats a multi-select of labels containing ', ' and an empty answer as free text, wrongly accepting answer-reopened-scope

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-11-29T21:36:11+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · no test that question <i> positions run across several question calls of one round (phase 3)

no test that question <i> positions run across several question calls of one round

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-11-29T21:36:11+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · an OSError writing the settle pending cache propagates and crashes fr pr settle, even on an exit-0 verdict (phase 3)

an OSError writing the settle pending cache propagates and crashes fr pr settle, even on an exit-0 verdict

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-11-29T21:36:11+00:00 phase=3 -->
### review-p3 · review · phase 3 code review: 5 findings, all in scope, all fixed (phase 3)

Independent reviewer over d5d4b1f30..HEAD (phase 3 plus f069ed057) against R11-R17 and Designs D/E; R11-R13, R14-R17 and the record 12->13 versioning verified, 579 targeted tests run. Fixes 7d2bd0d15, a776c8276, 1d07bf6f5, b04ae9d2d, dbdf03b92 (334 targeted tests green).

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-11-29T21:36:11+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: guard_v12_record chains guard_v11_record's lens refusal, so a valid v12 record carrying a lens journal item is refused and stranded at 12 (phase 3)

7d2bd0d15: guard_v12_record calls guard_v10_record then only the new-trigger refusal; test_record_reopened.py::test_a_v12_record_carrying_a_lens_item_is_stamped.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-11-29T21:36:11+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: _foreign_block silently skips an unnamed real reviewer whose block uses another review's grammar; no warning and the wiring is untested (phase 3)

a776c8276: the skip warns naming the child; test_an_unnamed_child_in_another_reviews_grammar_is_skipped_and_warned and test_without_the_skip_the_foreign_child_would_refuse.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-11-29T21:36:11+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: _offered treats a multi-select of labels containing ', ' and an empty answer as free text, wrongly accepting answer-reopened-scope (phase 3)

1d07bf6f5: label-by-label cover (_covered); blank answers not free text; test_a_multi_select_of_labels_holding_commas_reads_as_offered, test_an_empty_answer_is_not_free_text.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-11-29T21:36:11+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: no test that question <i> positions run across several question calls of one round (phase 3)

b04ae9d2d: positions were right; test_the_second_calls_questions_number_on_from_the_first_call through answered_rounds_in.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-11-29T21:36:11+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: an OSError writing the settle pending cache propagates and crashes fr pr settle, even on an exit-0 verdict (phase 3)

dbdf03b92: _write catches OSError, warns once, applies no cap; test_note_with_an_uncreatable_cache_warns_and_applies_no_cap, test_clear_with_a_failing_write_warns_and_is_a_no_op.

<!-- fr:journal kind=finding scope=plan id=p3-opencode-spec-review-test-owes-a-return-resolved created=2026-11-29T21:36:11+00:00 phase=3 state=fixed resolves=p3-opencode-spec-review-test-owes-a-return -->
### p3-opencode-spec-review-test-owes-a-return-resolved · finding [fixed] · resolves p3-opencode-spec-review-test-owes-a-return: test_the_tiered_opencode_spec_reviewer_is_the_named_reviewer fails since phase 2's returned-block check (phase 3)

f069ed057: the OpenCode fixture's named spec reviewer is given the `none` block R8 now owes (via _set_return), and an unnamed child whose block is in another review's grammar (the fixture's phase reviewer) is skipped rather than refused (warned since a776c8276).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-29T21:58:27+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · 01-fr-goal.md:1199 and fr-debugging.md:171 say the 45-minute settle cap is for CI pending, but it caps any pending concern, counted from settle's first pending result on that head

01-fr-goal.md:1199 and fr-debugging.md:171 say the 45-minute settle cap is for CI pending, but it caps any pending concern, counted from settle's first pending result on that head

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-11-29T21:58:27+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · a gate that finished red while its Actions run is still going is reported 'no check reported yet'

a gate that finished red while its Actions run is still going is reported 'no check reported yet'

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-11-29T21:58:27+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · settle pending cache: one bad entry or a corrupt file empties the whole cache silently

settle pending cache: one bad entry or a corrupt file empties the whole cache silently

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-11-29T21:58:27+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · settle pending cache: a failed clear warns 'no pending cap applies' but leaves the old record

settle pending cache: a failed clear warns 'no pending cap applies' but leaves the old record

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-11-29T21:58:27+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · _question_options turns missing/non-list options into 'offered nothing', so answer-reopened-scope passes as verified instead of claimed

_question_options turns missing/non-list options into 'offered nothing', so answer-reopened-scope passes as verified instead of claimed

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-11-29T21:58:27+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · answer-reopened-scope has no end-to-end resolve test: the flag form and gate_provenance's claimed= wiring are untested

answer-reopened-scope has no end-to-end resolve test: the flag form and gate_provenance's claimed= wiring are untested

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-11-29T21:58:27+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · run_status mapping for a queued or in-progress Actions run is not pinned

run_status mapping for a queued or in-progress Actions run is not pinned

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-11-29T21:58:27+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · settle cap: the 45-minute boundary, refusals keeping the record and a conflict concern in the message are untested

settle cap: the 45-minute boundary, refusals keeping the record and a conflict concern in the message are untested

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-11-29T21:58:27+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · one malformed branch entry in the settle cache drops every branch's record, and no test pins whether that is intended

one malformed branch entry in the settle cache drops every branch's record, and no test pins whether that is intended

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-11-29T21:58:27+00:00 -->
### lens-review · review · Lens review (docs-accuracy, errors, tests) of the whole feature: 9 in-scope findings, all fixed

Three reviewers, one per lens, over git diff 26cb07f63..HEAD with the shape file (no contradiction found). docs-accuracy: the settle cap wording. errors: a red gate shown as unreported, the settle cache's silent resets and stale record, unreadable options failing open. tests: no end-to-end trigger resolve, run_status unpinned, cap boundary/refusal/conflict cases, the cache's partial-corruption behaviour. Fixes 0327fd16b, 4945b3a9d, 83899142c, 36f763925, 1d0147244, 37612d407, 722eef3de, 6a66466bc, 3dddaad9c.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-29T21:58:27+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: 01-fr-goal.md:1199 and fr-debugging.md:171 say the 45-minute settle cap is for CI pending, but it caps any pending concern, counted from settle's first pending result on that head

0327fd16b: both pages say the PR stays pending (CI or mergeability) on one commit, 45 minutes counted from the first pending report.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-11-29T21:58:27+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: a gate that finished red while its Actions run is still going is reported 'no check reported yet'

4945b3a9d: the waiting message names the red gate and its url, waiting for its run to conclude; test_a_failed_gate_whose_run_is_still_going_is_pending asserts the text.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-11-29T21:58:27+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: settle pending cache: one bad entry or a corrupt file empties the whole cache silently

83899142c: only malformed entries drop, one stderr warning names the file, docstring states the unlocked update race; three tests in test_settle_pending.py.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-11-29T21:58:27+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: settle pending cache: a failed clear warns 'no pending cap applies' but leaves the old record

36f763925: the clear-path warning names the file and says a stale record may remain there to delete; test_clear_with_a_failing_write_warns_and_is_a_no_op.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-11-29T21:58:27+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: _question_options turns missing/non-list options into 'offered nothing', so answer-reopened-scope passes as verified instead of claimed

1d0147244: missing or non-list options give None (claimed) on both readers; three tests in test_answer_pairs.py.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-11-29T21:58:27+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: answer-reopened-scope has no end-to-end resolve test: the flag form and gate_provenance's claimed= wiring are untested

37612d407: two brainstorm-resolve tests, by flags with a free-text answer and by record with unreadable options (claimed).

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-11-29T21:58:27+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: run_status mapping for a queued or in-progress Actions run is not pinned

722eef3de: test_check_record_carries_a_live_workflow_runs_status for in_progress and queued.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-11-29T21:58:27+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: settle cap: the 45-minute boundary, refusals keeping the record and a conflict concern in the message are untested

6a66466bc: test_exactly_45_minutes_pending_still_exits_75, test_a_refused_settle_leaves_the_cache_bytes_unchanged, test_a_cap_on_pending_conflicts_names_them.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-11-29T21:58:27+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: one malformed branch entry in the settle cache drops every branch's record, and no test pins whether that is intended

83899142c: decided keep good entries; test_a_malformed_entry_drops_alone_and_warns_naming_the_file pins it.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved-2 created=2026-11-29T22:01:34+00:00 phase=1 state=open resolves=p1-r7 tracked_by=https://github.com/derio-net/super-fr/issues/1816 -->
### p1-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1816] · resolves p1-r7: triage/queue_exec.py:886's own _superseded still reads a ci-ok failure in a cancelled run as failed (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1816.
