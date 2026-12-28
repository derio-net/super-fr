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
