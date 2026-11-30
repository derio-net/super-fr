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
