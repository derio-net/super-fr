<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-review-unrelated--review-unrelated

<!-- fr:journal kind=decision scope=plan id=unrelated-one-code-commit created=2026-12-28T19:26:47+00:00 phase=1 -->
### unrelated-one-code-commit · decision · Tasks 1 and 2 landed in one code commit (phase 1)

The list form (T1) and the word test (T2) share `block_text`, `Answer` and the reading of an `unrelated:` value, so they were built together after both RED sets were seen failing (T1 against the old parser, T2 against the old check_block, checkers and rounds). Commits: b9aaa302f0 (engine and unit tests), a0ba5b27c6 (brief, docs, scenario), and the scenario's entry in the list of scenarios with a test.

<!-- fr:journal kind=decision scope=plan id=unrelated-aside-kept created=2026-12-28T19:26:47+00:00 phase=1 -->
### unrelated-aside-kept · decision · `_aside` keeps today's reading; a possible warning is handed over beside it (phase 1)

`read_round` still finds each agent's newest answer with today's `_aside`, so "as today" in R3 is exact. Separately it hands over every answer that is not aside OR may warn (`_may_warn`: says the word with no changed paths known, names no commit but the round's). `rounds._decided` walks those newest first; a warning decides unless a valid answer came after it, else the newest answer about the round decides, as before. An agent whose newest is about another commit is still refused as today and counts only through an earlier warning.

<!-- fr:journal kind=decision scope=plan id=unrelated-warning-void created=2026-12-28T19:26:47+00:00 phase=1 -->
### unrelated-warning-void · decision · A void that stands is only one the checker said, not a forgotten file (phase 1)

A standing warning is an answer whose word test or structured `unrelated:` problem makes it unclear, or whose `unrelated:` value names a changed path (`Changed.stray`). A void from "changed paths given to no finding" is a valid answer, not a warning: it does not survive the same checker's later answer, as today.

<!-- fr:journal kind=discovery scope=plan id=unrelated-rows-left-to-driver created=2026-12-28T19:26:47+00:00 phase=1 -->
### unrelated-rows-left-to-driver · discovery · Acceptance row levels are left to the driver (phase 1)

Per the brief, this step sets no acceptance levels and does not amend review-unrelated-change-voids. Refs. review-unusual-unrelated-holds: unit tests/unit/test_review_rounds.py::test_a_warning_in_any_form_holds_the_round, ::test_a_changed_path_listed_under_unrelated_voids_the_round, ::test_a_warning_stands_until_its_checker_answers_validly, ::test_a_held_round_is_released_by_taking_the_change_back, tests/unit/test_check_block.py::test_the_lines_after_an_empty_unrelated_line_are_its_value; int tests/integration/test_scenarios.py::test_review_unusual_unrelated. review-slips-stay-curable: unit tests/unit/test_review_rounds.py::test_a_slip_that_never_warns_stays_curable_by_a_fresh_checker, ::test_a_path_with_the_word_hides_no_warning, ::test_an_unclosed_block_does_not_take_in_the_findings_after_it, ::test_the_brief_and_a_held_round_say_where_the_word_belongs, tests/unit/test_check_block.py::test_the_block_is_the_last_fence_up_to_the_next_fence_line; int tests/integration/test_scenarios.py::test_review_unusual_unrelated.

<!-- fr:journal kind=finding scope=plan id=unrelated-fragment-on-fr created=2026-12-28T19:26:47+00:00 phase=1 state=open review_scope=in -->
### unrelated-fragment-on-fr · finding [open] (reviewer: in scope) · The change fragment is not where the check looks for it (phase 1)

`scripts/check-change-fragment.py origin/main` fails: it wants this PR's fragment in the feature's root on `fr` (features/2026-12/batch-review-unrelated/change.yaml, written by `fr change add --bump patch --summary ... --branch feat/batch-review-unrelated`), and the branch carries only .changes/feat-batch-review-unrelated.yaml (4ae801a66b). The brief lets this step write only its record on `fr`, so it is left to the orchestrator.

<!-- fr:journal kind=finding scope=plan id=unrelated-fragment-on-fr-resolved created=2026-12-28T19:26:47+00:00 phase=1 state=fixed resolves=unrelated-fragment-on-fr -->
### unrelated-fragment-on-fr-resolved · finding [fixed] · resolves unrelated-fragment-on-fr: The change fragment is not where the check looks for it (phase 1)

The driver wrote change.yaml with fr change add and removed the copy in .changes (9b9b63efb4); check-change-fragment.py passes.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-28T19:26:47+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the brief and the advice share one constant (check_block.ONLY_ON_ITS_LINE) from the start; the docs and the scenario have nothing to fold

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · A path listed under `unrelated:` with a `| reason` is read as a slip, so a second checker releases the warning (phase 1)

As returned by the reviewer; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · A block line starting with inline triple backticks is taken as a fence, and the warning on it is cut off (phase 1)

As returned by the reviewer; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · A changed path with 7+ hex characters counts as another commit, so a warning with missing or misspelled commits is lost (phase 1)

As returned by the reviewer; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · In a malformed block, an `unrelated:` value of fr's own file and another path says nothing, so the warning is lost (phase 1)

As returned by the reviewer; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · An answer that voids the round by forgetting a file releases the same checker's earlier warning once a malformed answer follows (phase 1)

As returned by the reviewer; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · Widening a voided round with another finding lets a second checker release the first one's warning (phase 1)

As returned by the reviewer; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · `./src/unrelated.py`, or that path before a full stop, holds a malformed round although naming it says nothing (phase 1)

As returned by the reviewer; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · The parser and the word test read the list separately and disagree on `unrelated: None` plus a list item (phase 1)

As returned by the reviewer; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · read_round parses every answer many times (phase 1)

As returned by the reviewer; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · Tests miss the lost-warning cases the review found (phase 1)

As returned by the reviewer; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=out -->
### p1-r11 · finding [open] (reviewer: out of scope) · Near-miss fences (a space, capitals, ~~~, four backticks, quoted) are not seen as a check, so a warning in them is ignored (phase 1)

As returned by the reviewer; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · A malformed finding line or note with a bar right under a plain `unrelated: none` holds the round (phase 1)

As returned by the fix checker; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · `alone` looks for other commits only on `from:` and `to:` lines (phase 1)

As returned by the fix checker; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=out -->
### p1-r14 · finding [open] (reviewer: out of scope) · In a block that parses, `unrelated:` with fr's own file and then another path is accepted as naming nothing (phase 1)

As returned by the fix checker; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · `alone` reads any 7+ digit number or date in the block as another commit, so a warning that holds one is lost (phase 1)

As returned by the fix checker; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · A changed path in emphasis marks followed by a bar no longer holds the round (phase 1)

As returned by the fix checker; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · Another commit goes unseen in `<start>^..<other>`, `main..<other>` and `origin/<other>` (phase 1)

As returned by the fix checker; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=finding scope=plan id=p1-r18 created=2026-12-28T22:00:12+00:00 phase=1 state=open review_scope=in -->
### p1-r18 · finding [open] (reviewer: in scope) · `alone` no longer sees another commit given as `to commit: <other>`, `to <other>` or a range with backticks around each end, so a warning about that commit holds this round (phase 1)

As returned by the fix checker; the input that shows it is in its return and, for a fixed one, in tests/unit/test_review_rounds.py.

<!-- fr:journal kind=decision scope=plan id=bar-line-under-unrelated created=2026-12-28T22:00:12+00:00 phase=1 -->
### bar-line-under-unrelated · decision · A line that begins with a changed path and has a bar, right under an unrelated line that names nothing, is a warning (phase 1)

The spec lets a bar end the list, so that no finding line is swallowed. The review showed that `- src/other.py | a new flag` was then lost. It holds the round in a malformed block; a line that begins with anything else does not.

<!-- fr:journal kind=decision scope=plan id=no-wider-round-after-a-warning created=2026-12-28T22:00:12+00:00 phase=1 -->
### no-wider-round-after-a-warning · decision · fr offers a round that names more findings only when a checker forgot a file, not when it called one unrelated (phase 1)

R3 and the merged R4 of 2026-12-batch-review-convergence name the ways out of a warning, and a wider round answered by another checker is none of them.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-12-28T22:00:12+00:00 phase=1 -->
### review-p1 · review · Phase 1 review: 11 findings, and 7 more from three fix checks (phase 1)

ReviewerPhase1 read the whole phase; CheckerRound1 to CheckerRound3 checked the fixes. All findings in scope are fixed but p1-r18, which came with the last round.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: A path listed under `unrelated:` with a `| reason` is read as a slip, so a second checker releases the warning (phase 1)

Fixed; confirmed by CheckerRound1.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: A block line starting with inline triple backticks is taken as a fence, and the warning on it is cut off (phase 1)

Fixed; confirmed by CheckerRound1.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: A changed path with 7+ hex characters counts as another commit, so a warning with missing or misspelled commits is lost (phase 1)

Fixed; confirmed by CheckerRound1.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: In a malformed block, an `unrelated:` value of fr's own file and another path says nothing, so the warning is lost (phase 1)

Fixed; confirmed by CheckerRound1.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: An answer that voids the round by forgetting a file releases the same checker's earlier warning once a malformed answer follows (phase 1)

Fixed; confirmed by CheckerRound1.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: Widening a voided round with another finding lets a second checker release the first one's warning (phase 1)

Fixed; confirmed by CheckerRound1.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: `./src/unrelated.py`, or that path before a full stop, holds a malformed round although naming it says nothing (phase 1)

Fixed; confirmed by CheckerRound1.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: The parser and the word test read the list separately and disagree on `unrelated: None` plus a list item (phase 1)

Fixed; confirmed by CheckerRound1.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: read_round parses every answer many times (phase 1)

Fixed; confirmed by CheckerRound1.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: Tests miss the lost-warning cases the review found (phase 1)

Fixed; confirmed by CheckerRound1.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: A malformed finding line or note with a bar right under a plain `unrelated: none` holds the round (phase 1)

Fixed; confirmed by CheckerRound2.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: `alone` looks for other commits only on `from:` and `to:` lines (phase 1)

Fixed; confirmed by CheckerRound2.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: `alone` reads any 7+ digit number or date in the block as another commit, so a warning that holds one is lost (phase 1)

Fixed; confirmed by CheckerRound3.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: A changed path in emphasis marks followed by a bar no longer holds the round (phase 1)

Fixed; confirmed by CheckerRound3.

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=fixed resolves=p1-r17 -->
### p1-r17-resolved · finding [fixed] · resolves p1-r17: Another commit goes unseen in `<start>^..<other>`, `main..<other>` and `origin/<other>` (phase 1)

Fixed; confirmed by CheckerRound3.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=open resolves=p1-r11 out_of_scope=true -->
### p1-r11-resolved · finding [out-of-scope] · resolves p1-r11: Near-miss fences (a space, capitals, ~~~, four backticks, quoted) are not seen as a check, so a warning in them is ignored (phase 1)

The opening pattern of a fix-check fence is the same on main; this change does not touch it.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2026-12-28T22:00:12+00:00 phase=1 state=open resolves=p1-r14 out_of_scope=true -->
### p1-r14-resolved · finding [out-of-scope] · resolves p1-r14: In a block that parses, `unrelated:` with fr's own file and then another path is accepted as naming nothing (phase 1)

Changed.apart reads a value in a block that parses as on main; the spec keeps a valid block as it is.

<!-- fr:journal kind=decision scope=plan id=review-rounds-feat-batch-review-unrelated-2f7559985542 created=2026-12-28T22:00:16+00:00 phase=1 decided_by=operator -->
### review-rounds-feat-batch-review-unrelated-2f7559985542 · decision · the operator marks 1 open finding(s) as follow-ups (phase 1)

Open after 3 rounds of review, known open defects, for close-out to file where fr files issues:

- p1-r18

<!-- fr:journal kind=finding scope=plan id=p1-r18-resolved created=2026-12-28T22:00:16+00:00 phase=1 state=open resolves=p1-r18 out_of_scope=true answered_by=operator -->
### p1-r18-resolved · finding [out-of-scope] · resolves p1-r18: `alone` no longer sees another commit given as `to commit: <other>`, `to <other>` or a range with backticks around each end, so a warning about that commit holds this round (phase 1)

A known open defect: the operator's answer to review-rounds-feat-batch-review-unrelated-2f7559985542.
