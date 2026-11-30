<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-herdr-restart-truth

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-11-30T20:58:13+00:00 lens=tests step=plan -->
### lens-tests-1 · lens · the fixtures are hand-trimmed live captures; the negative cases (a finished panel, the shell in front after /exit) decide whether the change is safe

<!-- fr:journal kind=discovery scope=plan id=hrt-p1-no-shell-variant created=2026-11-30T21:38:41+00:00 phase=1 -->
### hrt-p1-no-shell-variant · discovery · no capture shows the manage hint without a shell segment (phase 1)

The no-shell case is derived in the test from screen-manage.json (ANSI stripped, `1 shell · ` removed, panel cut). The README says so. The board case sits in tests/unit/test_session_activity.py, where session_background is tested.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-11-30T21:38:41+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

fixtures and a README only, no code to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-30T21:38:41+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the exit-state and restart branches were written in their final shape alongside T4's tidy-up

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-30T21:38:41+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

docs only, no code to clean

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-30T21:45:59+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · _exit_state matched dialog/backgrounded text anywhere on the visible screen (shell history, conversation), letting it beat a real exit (phase 1)

restart.py _exit_state read the whole visible screen on every poll, before "gone". An old `backgrounded · <id>` in shell history reported a clean exit as moved-to-background (with the wrong attach id), and a conversation quoting the dialog got an Esc.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-30T21:45:59+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · _BACKGROUND_DIALOG matched only "Background work is running"; the design requires "Move to background" as well (phase 1)

Spec Design names both strings.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-30T21:45:59+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · an exception in the Esc/re-read of the background-dialog or backgrounded branch handed over the --resume command, against R7 (phase 1)

The outer except fell through to fail(step) with the --resume line.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-11-30T21:45:59+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · _ESC_RETURNS was matched on the raw, unstripped screen (phase 1)

A styled key name would skip R5's Esc.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-11-30T21:45:59+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · the R2 caller tests used screen-manage.json, which the old code already caught via `1 shell`/`◯` (phase 1)

test_session_activity.py and test_herdr_replacement_observer.py passed on the pre-phase code.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-11-30T21:45:59+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · docs said Esc is sent in one case only and always name claude attach (phase 1)

docs/herdr-control-sessions.md restart paragraph.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-11-30T21:45:59+00:00 phase=1 -->
### review-p1 · review · phase 1 code review: 6 findings, all in scope, all fixed (phase 1)

Dispatched reviewer (feature-dev:code-reviewer, opus) reviewed the phase diff against spec and plan: keys sent, ok paths, recovery lines, regexes against the fixtures, hold timing, tests vs old code, redaction, docs. It raised p1-r1..p1-r6. Each was verified against the code and fixed with a test red on the prior code. Below its bar, it noted: the `esc` key name is unproven live (the R4 path cannot be walked on purpose, see the Test Plan), and one fixtures-README wording.

<!-- fr:journal kind=lens scope=plan id=lens-docs-accuracy-1 created=2026-11-30T21:45:59+00:00 phase=1 lens=docs-accuracy step=review-phase -->
### lens-docs-accuracy-1 · lens · the restart paragraph must match which keys and recovery lines the code uses (review p1-r6) (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-30T21:45:59+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: _exit_state matched dialog/backgrounded text anywhere on the visible screen (shell history, conversation), letting it beat a real exit (phase 1)

Confirmed. Exit screens are now read only while claude is in front with no input box; once the shell is in front, the LAST exit report ("Resume this session with" or `backgrounded · <id>`) decides. Tests test_p1_r1_* (red on the phase code, green now).

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-30T21:45:59+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: _BACKGROUND_DIALOG matched only "Background work is running"; the design requires "Move to background" as well (phase 1)

Confirmed. Both are required. test_p1_r2_the_dialog_needs_both_of_its_lines.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-30T21:45:59+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: an exception in the Esc/re-read of the background-dialog or backgrounded branch handed over the --resume command, against R7 (phase 1)

Confirmed. The state decides its recovery before the Esc, and a failed Esc keeps it (reason gains "(esc failed: …)"). The re-read is gone because _exit_state carries the esc flag. test_p1_r3_a_failed_esc_keeps_the_states_own_recovery.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-11-30T21:45:59+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: _ESC_RETURNS was matched on the raw, unstripped screen (phase 1)

Confirmed. It is matched on the ANSI-stripped text inside _exit_state. test_p1_r4_a_styled_esc_key_name_still_offers_the_way_back.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-11-30T21:45:59+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: the R2 caller tests used screen-manage.json, which the old code already caught via `1 shell`/`◯` (phase 1)

Confirmed. The board test now uses the hint-only variant, and replacement has a new non-`◯` panel-row case with no shell. Both are red on the pre-phase restart.py.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-11-30T21:45:59+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: docs said Esc is sent in one case only and always name claude attach (phase 1)

Confirmed. The page now names both Esc cases, the wait-and-rerun after "esc returns to it", and the `claude agents` fallback. The spec R3/R7 text was aligned (after R5's Esc the session is back in the pane, so the line names no command).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-30T21:51:48+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · shape file said the runner appends "; recover with: <cmd or hint>" and omitted the README and stamp-only page edits

docs-accuracy lens: shape file said the runner appends "; recover with: <cmd or hint>" and omitted the README and stamp-only page edits

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-11-30T21:51:48+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · restart.py module docstring and the fixtures README still said `← N agent` is never background-work evidence

docs-accuracy lens: restart.py module docstring and the fixtures README still said `← N agent` is never background-work evidence

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-11-30T21:51:48+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · a failed Esc left the pane mid-dialog or in the background list, yet the recovery said wait and rerun or handed over claude attach

errors lens: a failed Esc left the pane mid-dialog or in the background list, yet the recovery said wait and rerun or handed over claude attach

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-11-30T21:51:48+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · exit-timeout covered claude-still-in-front, an unrecognised screen and shell-not-in-front with one reason and handed over --resume even when claude owned the pane

errors lens: exit-timeout covered claude-still-in-front, an unrecognised screen and shell-not-in-front with one reason and handed over --resume even when claude owned the pane

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-11-30T21:51:48+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · shape said runner adds "recover with: <cmd or hint>"; the no-id moved-to-background prose sat in the command field

errors lens: shape said runner adds "recover with: <cmd or hint>"; the no-id moved-to-background prose sat in the command field

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-11-30T21:51:48+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · the old-report-in-history test served the stale screen while claude was in front, so the last-report rule was never exercised

tests lens: the old-report-in-history test served the stale screen while claude was in front, so the last-report rule was never exercised

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-11-30T21:51:48+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · the any-glyph panel test used screen-background.json, whose `2 shells` made it pass on the old rule

tests lens: the any-glyph panel test used screen-background.json, whose `2 shells` made it pass on the old rule

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-11-30T21:51:48+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · no test that a non-match between matches restarts the hold

tests lens: no test that a non-match between matches restarts the hold

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-11-30T21:51:48+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · the hint fold into PaneLine.detail was untested; the runner test stubbed the very string

tests lens: the hint fold into PaneLine.detail was untested; the runner test stubbed the very string

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-11-30T21:51:48+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · the no-id moved-to-background recovery was never asserted exactly, and the moved screen without "esc returns to it" had no test

tests lens: the no-id moved-to-background recovery was never asserted exactly, and the moved screen without "esc returns to it" had no test

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-11-30T21:51:48+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · shape said the runner's "recover with" carries "<cmd or hint>"

tests lens: shape said the runner's "recover with" carries "<cmd or hint>"

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-11-30T21:51:48+00:00 -->
### lens-review · review · lens review: docs-accuracy, errors, tests; 11 findings, all in scope, all fixed

One dispatched reviewer per lens over merge-base..HEAD and the shape file. docs-accuracy found no false claim on a published page (2 findings: the shape file, two stale docstring/README passages). errors found 3 (recovery after a failed Esc, an exit-timeout that does not say whose pane it is, the shape). tests found 6 (four tests that passed on wrong behaviour, a missing hold-restart test, the shape). Each was fixed; the new tests were mutation-checked where they guard a rule.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-30T21:51:48+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: shape file said the runner appends "; recover with: <cmd or hint>" and omitted the README and stamp-only page edits

Fixed: the shape now says restart_idle folds a hint into the line detail and the runner appends "recover with:" only for a command, and it lists the other changed docs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-11-30T21:51:48+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: restart.py module docstring and the fixtures README still said `← N agent` is never background-work evidence

Fixed: both now say `← 1 agent` alone, and name a count above one as evidence.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-11-30T21:51:48+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: a failed Esc left the pane mid-dialog or in the background list, yet the recovery said wait and rerun or handed over claude attach

Fixed: _esc_failed hands over no command, only "press Esc in pane <p> (never Enter), then wait and rerun". test_p1_r3_a_failed_esc_hands_over_no_command_only_the_esc.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-11-30T21:51:48+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: exit-timeout covered claude-still-in-front, an unrecognised screen and shell-not-in-front with one reason and handed over --resume even when claude owned the pane

Fixed: _exit_state records what it last saw; "exit-timeout (claude still in front)" hands over no command and says to look at the pane, while "exit-timeout (shell not in front)" keeps the --resume line. Tests updated.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-11-30T21:51:48+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: shape said runner adds "recover with: <cmd or hint>"; the no-id moved-to-background prose sat in the command field

Fixed: shape corrected, and the no-id recovery is now a hint (`open the session from claude agents`), not a command. test_l_tests_r5_a_moved_screen_without_the_way_back_sends_no_esc.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-11-30T21:51:48+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: the old-report-in-history test served the stale screen while claude was in front, so the last-report rule was never exercised

Fixed: the stale screen is served on the shell-in-front poll, and the reverse case was added. Both fail when reports[-1] becomes reports[0] (mutation-checked).

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-11-30T21:51:48+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: the any-glyph panel test used screen-background.json, whose `2 shells` made it pass on the old rule

Fixed: it uses screen-subagent.json and first asserts there are no shells below the prompt.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-11-30T21:51:48+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: no test that a non-match between matches restarts the hold

Fixed: test_l_tests_r3_a_non_match_between_matches_restarts_the_hold, which fails when held.clear() is removed (mutation-checked).

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-11-30T21:51:48+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: the hint fold into PaneLine.detail was untested; the runner test stubbed the very string

Fixed: test_l_tests_r4 drives the real restart_idle and HerdrRunner.restart_idle with a hint-only outcome and asserts the line detail and the summary reason.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-11-30T21:51:48+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: the no-id moved-to-background recovery was never asserted exactly, and the moved screen without "esc returns to it" had no test

Fixed: test_l_tests_r5 asserts zero Escs, resume None and the exact hint.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-11-30T21:51:48+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: shape said the runner's "recover with" carries "<cmd or hint>"

Fixed with l-docs-accuracy-r1 (the same shape line).
