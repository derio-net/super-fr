<!-- fr:journal-schema=5 -->
# Journal: 2026-12-herdr-core-restart-paths--herdr-core-restart-paths

<!-- fr:journal kind=repro scope=debug id=repro-2073 created=2026-12-16T21:11:56+00:00 -->
### repro-2073 · repro · #2073: omp batch under a dotted checkout is skipped no-session-file

Walk 2026-12-16 (hc 0.1.23, omp 19.7.0): `fr-herdr restart-idle --host hc --discard-drafts` printed `skip no-session-file` for an omp batch whose checkout is `~/.cache/fr/walk/<fixture>`. omp filed its session at `~/.omp/agent/sessions/-.cache-fr-walk-<fixture>/<time>_<id>.jsonl`; `hc_session.omp_session_dir` looks in `--cache-fr-walk-<fixture>`. Same refusal in batch replace (hc_replacement inspect) and --recover (`_adopt_session`).

<!-- fr:journal kind=repro scope=debug id=repro-2074 created=2026-12-16T21:12:12+00:00 -->
### repro-2074 · repro · #2074: restart-idle skips an hc-recovered terminal: HERDR_SOCKET_PATH is missing

Walk 2026-12-16: after `hc kill <src>` and `fr triage batch replace <id> --recover --harness claude`, the new terminal is skipped by `fr-herdr restart-idle --host hc` with `HERDR_SOCKET_PATH is missing; server identity is unknown`. The same batch restarted fine before the recovery.

<!-- fr:journal kind=ruled-out scope=debug id=h-2074-intent-fields created=2026-12-16T21:12:38+00:00 -->
### h-2074-intent-fields · ruled-out · #2074: the intent file's empty harness/host is not the cause

recovery.Intent has no host field: an intent's host is its KEY (sha256 of the hc core id, item, source handle), and `Recovery.prepare`/`activate` save it under host hc. The file the walk found is the right file; the empty fields are ReplacementRequest values, unused by the lookup.

<!-- fr:journal kind=root-cause scope=debug id=rc-2074 created=2026-12-16T21:12:53+00:00 -->
### rc-2074 · root-cause · #2074: restart_admission reads a recovered descriptor's intent as classic herdr

`hc_restart.judge` calls `managed.restart_admission(d)`, which for `d.recovery_hold` (exactly what an hc recovery leaves on its target) calls `recovery.load_intent(d.item, d.source_pane)` with no host: the default `"herdr"` keys the path by `server_identity("herdr")`, which raises `HERDR_SOCKET_PATH is missing` in an hc terminal. Before the recovery the descriptor had no recovery_hold, so admission returned early: why t3r restarted and t3t does not.

<!-- fr:journal kind=ruled-out scope=debug id=h-2073-regex created=2026-12-16T21:13:08+00:00 -->
### h-2073-regex · ruled-out · #2073: keeping '.' in the regex is not enough

The session headers under ~/.omp/agent/sessions pair each folder with its start cwd: `~/.cache/fr/walk/x` -> `-.cache-fr-walk-x` (dot kept); `/tmp/<...>/m` -> `--private-tmp-<...>-m--` (symlinks resolved first); `$TMPDIR/omp-walks/fixture` -> `-tmp-omp-walks-fixture` (a third, temp-dir form). Nothing on this host shows how omp names `_` or a space, and fr worktrees hold `__` (`fix__<slug>`). hc-d8 measured only `-Docs-projects-super-fr`; the test rows `a_b.c/d e`, `/tmp/x` and `/opt/my_repo` were never measured, and two contradict the data.

<!-- fr:journal kind=root-cause scope=debug id=rc-2073 created=2026-12-16T21:13:24+00:00 -->
### rc-2073 · root-cause · #2073: fr re-implements omp's private folder naming, and got it wrong

`hc_session.omp_session_dir` maps every non-alphanumeric to `-`, so `.` (and the symlink and temp-dir forms) miss; `omp_session_file` finds nothing and restart/replace/recover refuse no-session-file. omp records what fr needs in the file: line 2 is `{"type":"session","id":<uuid>,"cwd":<start cwd>}`. Fix: find `*_<id>.jsonl` in any session folder and accept the one whose header names the id and whose cwd resolves to the checkout, so no naming rule is copied.

<!-- fr:journal kind=finding scope=debug id=fix-2073 created=2026-12-16T21:16:08+00:00 state=fixed -->
### fix-2073 · finding [fixed] · #2073 fixed: omp_session_file reads omp's session header instead of computing its folder

f226dc6c32. Failing first: test_omp_session_file_is_found_in_the_measured_folders (the dotted row), test_omp_session_file_takes_a_header_cwd_through_a_symlink, test_omp_session_file_is_none_for_a_file_that_names_another_session_or_directory, and test_an_omp_batch_below_a_dotted_directory_is_restarted (restart-idle skipped it no-session-file). The unmeasured rows of the old folder test are gone; the helper writes the measured 19.7.0 file shape (title line, then session header).

<!-- fr:journal kind=finding scope=debug id=fix-2074 created=2026-12-16T21:16:22+00:00 state=fixed -->
### fix-2074 · finding [fixed] · #2074 fixed: restart_admission reads the intent under the descriptor's host

f226dc6c32. Failing first: test_a_terminal_hc_recovered_is_then_restarted_in_place[claude|omp] recovers a gone terminal through HerdrCoreRunner.replacement_session, then restart_idle(discard_drafts) skipped the new one with the walk's exact HERDR_SOCKET_PATH line; now it is restarted in place, active, still recovery_hold.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-16T21:20:03+00:00 -->
### review-1 · review · One reviewer over f226dc6c32: no findings

An independent reviewer (read-only) read the diff and fr_herdr's hc and classic modules. It confirmed both root causes and both fixes. Every other hc-path intent and descriptor call already passes "hc"; the default-host load_intent calls left are classic recovery.Operation's, which hc does not use; classic behaviour is unchanged. No other code assumes omp's folder naming; every caller goes through hc_restart.has_session_file. The tests drive a real recovery and then restart_idle, and each fails without its fix. Returned `none`.
Below its threshold it noted that a header cwd with a NUL byte made Path.resolve raise outside the read's guard. Closed anyway in 059d1bc9ce (no match instead of an error, with a test).

<!-- fr:journal kind=finding scope=debug id=t8-r1 created=2026-12-16T22:18:43+00:00 state=fixed -->
### t8-r1 · finding [fixed] · t8-r1: omp_session_file scanned every session folder for every omp terminal on every restart-idle pass

a91eeb95bb: judge asks session_file (a callable) only after the cheap checks; omp_folders' derived folders are read first, the scan only on a miss; the header decides either way. Failing first: test_omp_session_file_is_looked_for_only_once_the_cheap_checks_pass, test_omp_session_file_reads_the_derived_folder_before_any_other. The replace/recover callers take the fast path too.

<!-- fr:journal kind=finding scope=debug id=t8-r2 created=2026-12-16T22:19:09+00:00 state=fixed -->
### t8-r2 · finding [fixed] · t8-r2: a relative header cwd resolved against fr's own working directory

a91eeb95bb: _omp_match requires an absolute cwd. Failing first: test_a_relative_header_cwd_is_no_match.

<!-- fr:journal kind=finding scope=debug id=t8-r3 created=2026-12-16T22:19:33+00:00 state=fixed -->
### t8-r3 · finding [fixed] · t8-r3: a torn title line hid the session header

a91eeb95bb: _omp_header skips a line that does not parse, within its 4-line bound. Failing first: test_a_torn_title_line_does_not_hide_the_header.
