<!-- fr:journal-schema=5 -->
# Journal: 2026-12-herdr-core-runner

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-17T04:14:01+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: ran

Step: Unit: `HerdrCoreRunner` passes `check_run_unit_contract`, `check_close_contract` and `check_adopt_contract` over a faked `_run_hc`; `from_env` builds it; preflight refuses without `hc` or `HC_TERMINAL_ID`; `host_from_env()` answers herdr, hc and none in each environment, with both set answering herdr; the `herdr` runner's refusal names `herdr-core` when the host is hc.

Evidence: CI green on PR #2059 (steps 1-10, unit) and the candidate walk at deliver (step 11, scenarios)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-2 created=2026-12-17T04:14:01+00:00 -->
### test-plan-step-2 · discovery · Test Plan step 2: ran

Step: Unit: dispatch argv: the `hc run` flags and labels; the where label from a group and from the caller's space; the launch command per harness, shell-quoted, with fr's session id (a model string holding spaces or quotes stays one argument); the brief sent only after a ready status; the handle returned only on `started: true`; and the terminal killed and removed on each failure.

Evidence: CI green on PR #2059 (steps 1-10, unit) and the candidate walk at deliver (step 11, scenarios)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-3 created=2026-12-17T04:14:01+00:00 -->
### test-plan-step-3 · discovery · Test Plan step 3: ran

Step: Unit: status mapping for every hc state and status, including `error`, `finished`, `not_found`, a live terminal with no status and an unknown status value; notes from `kind`/`msg`; background work from `records`; lookup by name and label, never a terminal labelled for another item.

Evidence: CI green on PR #2059 (steps 1-10, unit) and the candidate walk at deliver (step 11, scenarios)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-4 created=2026-12-17T04:14:01+00:00 -->
### test-plan-step-4 · discovery · Test Plan step 4: ran

Step: Unit: `restart_idle` under hc restarts nothing and counts every eligible session in `drafts_unknown`; the driver prints its line once. With the acknowledgement, restart handles each harness, keeps the address, checkpoints each step, and refuses on a foreground mismatch, a missing session id, a fresh process or a working record. OpenCode gets a second `ctrl+c` only while still the foreground; the relaunch is typed with `hc keys` in the typable form (an OpenCode `ses_…` id and a model with `"` round-trip), never `hc send`; a shell other than bash or zsh leaves a repair checkpoint.

Evidence: CI green on PR #2059 (steps 1-10, unit) and the candidate walk at deliver (step 11, scenarios)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-5 created=2026-12-17T04:14:01+00:00 -->
### test-plan-step-5 · discovery · Test Plan step 5: ran

Step: Unit: replacement under hc, with its pending and `--repair` paths; omp only to omp; an hc replacement without `--discard-drafts` refused for each harness; `--discard-omp-draft` accepted as the alias; an in-place change of runner refused.

Evidence: CI green on PR #2059 (steps 1-10, unit) and the candidate walk at deliver (step 11, scenarios)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-6 created=2026-12-17T04:14:01+00:00 -->
### test-plan-step-6 · discovery · Test Plan step 6: ran

Step: Unit: hc recovery for each harness. R10's absence predicate is refused by a live terminal holding the item's name or label. A `finished` source is removed. omp without a session id is refused. Classic `--recover --harness claude` is still refused.

Evidence: CI green on PR #2059 (steps 1-10, unit) and the candidate walk at deliver (step 11, scenarios)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-7 created=2026-12-17T04:14:01+00:00 -->
### test-plan-step-7 · discovery · Test Plan step 7: ran

Step: Unit: cross-host recovery from herdr finds the classic descriptor, proves absence by its socket and by `server_not_running`, and refuses with no descriptor unless `--source-gone` is given. After success, the batch's `last_dispatch` names `herdr-core` and the new address, so the board, status, close and idle reads ask herdr-core; a later in-place replace uses herdr-core.

Evidence: CI green on PR #2059 (steps 1-10, unit) and the candidate walk at deliver (step 11, scenarios)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-8 created=2026-12-17T04:14:01+00:00 -->
### test-plan-step-8 · discovery · Test Plan step 8: ran

Step: Unit: descriptor keys: a classic key is unchanged; an hc key never equals a classic one; a descriptor written before `host` existed reads as `herdr`; an hc process with `HC_TERMINAL_ID` set still keys classic descriptors as herdr when its runner says herdr.

Evidence: CI green on PR #2059 (steps 1-10, unit) and the candidate walk at deliver (step 11, scenarios)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-9 created=2026-12-17T04:14:01+00:00 -->
### test-plan-step-9 · discovery · Test Plan step 9: ran

Step: Unit: `adopt --list` defaults to herdr-core on an hc host and herdr otherwise, and a driver's `adopt_runner` wins; `fr-herdr restart-idle` picks its host from the environment or `--host`, refuses with neither, and accepts `--omp-discard-drafts` as the alias.

Evidence: CI green on PR #2059 (steps 1-10, unit) and the candidate walk at deliver (step 11, scenarios)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-10 created=2026-12-17T04:14:01+00:00 -->
### test-plan-step-10 · discovery · Test Plan step 10: ran

Step: Unit: every existing `fr_herdr` test passes unchanged in what it asserts, except the assertions on the texts R2 and R13 change, which are updated to the new texts.

Evidence: CI green on PR #2059 (steps 1-10, unit) and the candidate walk at deliver (step 11, scenarios)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-11 created=2026-12-17T04:14:01+00:00 -->
### test-plan-step-11 · discovery · Test Plan step 11: ran

Step: Scenario (candidate): `tests/scenarios/herdr-core-*.sh` through the installed candidate.

Evidence: CI green on PR #2059 (steps 1-10, unit) and the candidate walk at deliver (step 11, scenarios)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-12 created=2026-12-17T04:14:40+00:00 -->
### test-plan-step-12 · discovery · Test Plan step 12: ran

Step: client-live: `herdr-core-live`, the operator's walk on a real hc before merge.

Evidence: herdr-core-live client-live walk on real hc 2026-12-16/17: claude, opencode and omp each passed dispatch, status, restart, replace and recover (fr 9.5.0rc2-rc5; fixes #2072-#2074, #2077); row walked
