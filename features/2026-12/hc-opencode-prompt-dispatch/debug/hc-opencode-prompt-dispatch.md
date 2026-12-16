<!-- fr:journal-schema=5 -->
# Journal: 2026-12-hc-opencode-prompt-dispatch--hc-opencode-prompt-dispatch

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-16T20:52:16+00:00 -->
### repro-1 · repro · OpenCode v2.4.4 submits --prompt at launch; dispatch waits for a prefilled box that never appears

Issue #2072: herdr-core dispatch of an OpenCode batch fails with 'did not report ready within 120s (status idle)', kills the terminal and records no dispatch, while the session had already started its run, pushed and opened a PR. Reproduced live on this host (hc 0.1.23, opencode v2.4.4) in a scratch directory, no repo: a fresh hc terminal sent `p=$(<brief) && opencode --session <id> --auto --prompt "$p"`, polled every 0.3 s: shell -> working turn 0 (records present) -> idle turn 1 with an empty input box. No read ever shows idle with the brief in the box, so hc_session.wait_ready(prefilled=True) can never pass.

<!-- fr:journal kind=hypothesis scope=debug id=h-1 created=2026-12-16T20:52:32+00:00 -->
### h-1 · hypothesis · The prefilled-box wait was never measured: the captures had no --prompt

tests/fixtures/hc/opencode-*.json have foreground argv 'opencode --session <id> --auto' (no --prompt), and FakeHc models --prompt as fill-only (ready_seen/entered). Verdict: confirmed; the 'fills the box' assumption in hc_runner.py:361, hc_restart.py:310 and hc_replacement.py:334/731 has no capture behind it.

<!-- fr:journal kind=discovery scope=debug id=d-turn-carries created=2026-12-16T21:07:51+00:00 -->
### d-turn-carries · discovery · hc's turn count carries over a relaunch in the same terminal

Measured on hc 0.1.23: a terminal at turn 1, OpenCode exited, a second OpenCode launched with --prompt in it read working at turn 1, then idle at turn 2. So 'turn > 0' is true in a reused terminal (restart, replacement) before the new harness did anything; the wait for a launch's turn must compare with the count read before the launch.

<!-- fr:journal kind=root-cause scope=debug id=rc-1 created=2026-12-16T21:08:12+00:00 -->
### rc-1 · root-cause · The hc runner waits for OpenCode's box to hold the --prompt brief, but OpenCode v2.4.4 submits --prompt at launch

hc_runner.dispatch (and hc_restart._restart, hc_replacement._take) launched OpenCode with --prompt, then hc_session.wait_ready(prefilled=True), which passes only on an idle OpenCode whose box holds text, and only then pressed enter. OpenCode v2.4.4 runs --prompt at launch (working within a second, idle a turn later, box empty), so that state never appears: the wait times out at 120 s ('did not report ready', status idle). The assumption had no capture behind it: the hc fixtures were taken without --prompt. The dispatch's failure path then killed and removed the terminal unconditionally, with no look at whether the harness had already taken the brief, so a session that had started its run, pushed and opened a PR was killed and no dispatch was recorded (#2072 half 2).

<!-- fr:journal kind=finding scope=debug id=fix-launch created=2026-12-16T21:08:36+00:00 state=fixed -->
### fix-launch · finding [fixed] · OpenCode --prompt launches wait for the turn, with enter as a fallback for a fill-only OpenCode

New hc_session.wait_prompt_taken: the launch is the submission; it returns once hc reports the turn started (working, or a turn above the count read before the launch, turn_count/turn_started(after=)). An OpenCode that only fills its box gets enter once two reads in a row show it idle with the brief in the box. Used by dispatch, restart (checkpoints: launch-started, submission-started, uptake-confirmed), replacement and recovery (_take(in_line, after)). wait_ready loses its prefilled mode. Failing tests first: test_hc_runner::test_an_opencode_that_submits_its_prompt_at_launch_is_dispatched_with_no_key (failed with the issue's 'did not report ready within 120s (status idle)'), test_hc_restart::test_an_opencode_that_submits_its_prompt_at_launch_restarts_with_no_enter, test_hc_replacement::test_claude_is_replaced_by_an_opencode_that_submits_its_prompt_at_launch and ::test_opencode_is_recovered_when_its_prompt_is_submitted_at_launch; guards test_a_fill_only_opencode_gets_enter_only_after_two_reads_of_the_filled_box and test_a_reused_terminals_turn_count_is_no_sign_the_new_opencode_started; scenario herdr-core-dispatch gains opencode_submits_dispatch. New live captures tests/fixtures/hc/opencode-prompt-{working,done}.json.

<!-- fr:journal kind=finding scope=debug id=fix-orphan created=2026-12-16T21:08:57+00:00 state=fixed -->
### fix-orphan · finding [fixed] · A dispatch that fails after the session took the brief keeps the session and records the dispatch

hc_runner.dispatch: once the launch line was sent, any failure reads the terminal again; when the harness fr launched is in front on its session and has taken the brief (hc_session.took_brief: working, a turn counted, or a working session record, which covers OpenCode blocked on a question mid-turn), the terminal is kept: an Exception records the dispatch (descriptor active, address returned, a stderr warning naming the error); an interrupt keeps the descriptor at submission-started and notes 'fr-herdr repair <address> --yes'. A harness that took nothing (Claude's trust dialog, a stall) is removed as before. Failing tests first: test_a_session_that_took_the_brief_is_dispatched_though_the_wait_failed[claude,opencode], test_an_opencode_blocked_inside_its_first_turn_is_kept_as_dispatched, test_an_interrupted_dispatch_keeps_a_session_that_took_the_brief.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-16T21:13:27+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · hc_runner._keep_taken: the unguarded managed.save of the active descriptor can raise and replace the original error, leaving a kept terminal at submission-started with no repair note

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-16T21:13:42+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · test_a_fill_only_opencode_gets_enter_only_after_two_reads_of_the_filled_box asserts only >=2 reads before the keys call, not exactly one enter or no enter after a single filled read

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-16T21:14:34+00:00 -->
### review-1 · review · One independent reviewer (feature-dev:code-reviewer) over 4dcb2deef3..HEAD: checkpoint semantics, the return in dispatch's except, `after`, took_brief false positives, the enter race and the docs all checked; two in-scope findings, d-r1 and d-r2, both fixed

Raised d-r1 (unguarded save in _keep_taken) and d-r2 (the fill-only test did not pin one enter or no enter after a single full read). Also suggested a docstring note that _took_brief assumes a fresh terminal (applied). No out-of-scope findings.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-16T21:14:34+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: hc_runner._keep_taken: the unguarded managed.save of the active descriptor can raise and replace the original error, leaving a kept terminal at submission-started with no repair note

_keep_taken saves under try: a failed save re-raises the dispatch's own error with a note naming the kept terminal and `fr-herdr repair <address> --yes`. Test first: test_a_failed_save_of_a_kept_session_keeps_the_original_error_and_names_the_repair (failed with OSError replacing the HcError).

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-16T21:14:34+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: test_a_fill_only_opencode_gets_enter_only_after_two_reads_of_the_filled_box asserts only >=2 reads before the keys call, not exactly one enter or no enter after a single filled read

The fill-only test now unpacks exactly one keys call; new test_one_read_of_a_full_box_presses_no_enter_when_opencode_then_starts_on_its_own (a FakeHc OpenCode that starts on its own after one full-box read) pins that one read is no enter; the old prefilled wait pressed enter after one read, so it fails there.

<!-- fr:journal kind=finding scope=debug id=t8-r1 created=2026-12-16T21:37:47+00:00 state=open -->
### t8-r1 · finding [open] · wait_prompt_taken's fill-only enter can double-submit an OpenCode that shows its --prompt idle for over a second while loading, then runs it itself

t8's review of #2075 (should-fix). Decision (t8): press enter only once the box is full AND hc's status_ms has not moved for at least 5 s, never on read count alone; say in the code that the fill-only branch is unmeasured.

<!-- fr:journal kind=finding scope=debug id=t8-r2 created=2026-12-16T21:38:09+00:00 state=open -->
### t8-r2 · finding [open] · The Ctrl-C keep note names only fr-herdr repair, not the batch dispatch --repair that records the dispatch event

t8's review (should-fix): also name fr triage batch dispatch <id> --repair --yes --handle <addr>, plus --reserved-version when the repo reserves versions.

<!-- fr:journal kind=finding scope=debug id=t8-r3 created=2026-12-16T21:38:29+00:00 state=open -->
### t8-r3 · finding [open] · A Claude blocked on a permission prompt inside its first turn reads like the trust dialog and is killed

t8's review (nit, fix): tell them apart by has_session_file: an existing transcript means it took the brief.

<!-- fr:journal kind=finding scope=debug id=t8-r5 created=2026-12-16T21:38:47+00:00 state=open -->
### t8-r5 · finding [open] · The post-failure re-read judges 'took nothing' on a single hc get error

t8's review (nit, fix): retry the re-read once on an hc get error before judging.

<!-- fr:journal kind=decision scope=debug id=t8-r4 created=2026-12-16T21:39:07+00:00 -->
### t8-r4 · decision · A restarted OpenCode that asks early is reported failed: left as is

t8's review R4: leave it, it is safe (the restart fails with a pending checkpoint; nothing is killed).

<!-- fr:journal kind=finding scope=debug id=t8-r1-resolved created=2026-12-16T21:43:45+00:00 state=fixed resolves=t8-r1 -->
### t8-r1-resolved · finding [fixed] · resolves t8-r1: wait_prompt_taken's fill-only enter can double-submit an OpenCode that shows its --prompt idle for over a second while loading, then runs it itself

0dfbc73d50: enter only once the box is full, OpenCode idle and status_ms unmoved for SETTLED_SECONDS=5 of fr's reads; a missing status_ms never settles; branch marked UNMEASURED. Tests first: test_an_opencode_that_shows_its_prompt_for_three_seconds_then_runs_it_gets_no_enter (t8's probe through the runner), test_a_fill_only_enter_waits_for_five_settled_seconds_of_a_full_box, test_a_full_box_whose_status_keeps_moving_gets_no_enter.

<!-- fr:journal kind=finding scope=debug id=t8-r2-resolved created=2026-12-16T21:44:01+00:00 state=fixed resolves=t8-r2 -->
### t8-r2-resolved · finding [fixed] · resolves t8-r2: The Ctrl-C keep note names only fr-herdr repair, not the batch dispatch --repair that records the dispatch event

0dfbc73d50: the interrupt note names fr-herdr repair <addr> --yes, then fr triage batch dispatch <id> --repair --yes --handle <addr> [--reserved-version <v> from the item's payload]. Tests first: test_an_interrupted_dispatch_keeps_a_session_that_took_the_brief (extended), test_the_interrupt_note_names_the_reserved_version_when_the_repo_reserves_one.

<!-- fr:journal kind=finding scope=debug id=t8-r3-resolved created=2026-12-16T21:44:23+00:00 state=fixed resolves=t8-r3 -->
### t8-r3-resolved · finding [fixed] · resolves t8-r3: A Claude blocked on a permission prompt inside its first turn reads like the trust dialog and is killed

0dfbc73d50: _took_brief keeps a Claude in front on fr's session whose transcript (hc_restart.has_session_file) exists; without one (the trust dialog) it is removed as before. Test first: test_a_claude_blocked_in_its_first_turn_with_a_transcript_is_kept.

<!-- fr:journal kind=finding scope=debug id=t8-r5-resolved created=2026-12-16T21:44:46+00:00 state=fixed resolves=t8-r5 -->
### t8-r5-resolved · finding [fixed] · resolves t8-r5: The post-failure re-read judges 'took nothing' on a single hc get error

0dfbc73d50: _took_brief retries one failed hc get before judging. Test first: test_one_failed_re_read_is_tried_again_before_the_session_is_judged.
