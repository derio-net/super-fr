<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-ci-reliability--ci-reliability

<!-- fr:journal kind=discovery scope=plan id=p1-test-durations-source created=2026-12-31T08:42:16+00:00 phase=1 -->
### p1-test-durations-source · discovery · The committed .test_durations was refreshed from queue run 52889289214 (phase 1)

For the pull request body (R5): `.test_durations` was rebuilt with
`scripts/split_check.py merge` from the ten `durations-shard-*` artifacts of green queue
run 52889289214 (`fr-queue/s-f7ea4061/slot-1`, commit 622cdfeb03, attempt 1), after
`split_check.py check` passed against its `collected` artifact: 37340 tests, about
23,181 worker-seconds. The file it replaced held 31177 tests (last committed Dec 24).
The unit and scenario fixtures (`tests/fixtures/shard_timings/`) are cut from the same run.

<!-- fr:journal kind=decision scope=plan id=p1-accept-writes-in-place created=2026-12-31T08:42:16+00:00 phase=1 -->
### p1-accept-writes-in-place · decision · accept writes the stored file in place, so every cache step uses one path (phase 1)

A cache entry is found only under the paths it was saved with. `plan`, split-check and
store-timings therefore restore and save `timings/suite-timings.json`, and `accept` is
called with `-o` equal to `--stored`: on a refusal nothing is written and no key is
printed, so the save step (`if: steps.accept.outputs.key != ''`) does not run. The unit
tests use a separate `-o` to show that a refusal writes no file.
`test_the_stored_file_is_one_path_wherever_it_is_cached` pins the one path.

<!-- fr:journal kind=decision scope=plan id=p1-store-steps-time-limits created=2026-12-31T08:42:16+00:00 phase=1 -->
### p1-store-steps-time-limits · decision · store-timings' steps carry their own 3-minute limits under a 20-minute job limit (phase 1)

`continue-on-error` covers a step's failure, and a step's own `timeout-minutes` is a
failure; the job's limit would cancel the job, and a cancelled job fails ci-ok, turning a
landing red (R3). Each step has `timeout-minutes: 3`, and the job's 20 exceeds their sum.
Split-check's seal and upload are `continue-on-error` too, so a failed seal never fails a
queue run; only the shards' check fails that job (spec §A).

<!-- fr:journal kind=discovery scope=plan id=p1-light-lane-skips-store-timings created=2026-12-31T08:42:16+00:00 phase=1 -->
### p1-light-lane-skips-store-timings · discovery · ci_lane.verdict needed store-timings in LIGHT_SKIPPABLE (phase 1)

The light lane allows only the jobs in `LIGHT_SKIPPABLE` to be skipped, so a light run
would have failed ci-ok once ci-ok needed `store-timings`. `test_ci_lane.py` now builds
its needs with `store-timings` (success in the landed lane, skipped elsewhere), and
failed or cancelled still fails every lane.

<!-- fr:journal kind=discovery scope=plan id=p1-ruff-except-syntax created=2026-12-31T08:42:16+00:00 phase=1 -->
### p1-ruff-except-syntax · discovery · ruff format rewrites `except (A, B):` to Python 3.14 syntax the runner's python3 cannot parse (phase 1)

With the repo's 3.14 target, `ruff format` turns `except (TypeError, ValueError):` into
`except TypeError, ValueError:`, which no Python before 3.14 parses. `shard_timings.py`
runs on the runner's own python3, so it uses one `except` per type, as `ci_lane.py`
does; `test_the_script_parses_on_the_runners_older_python` in `test_shard_timings.py`
parses it and `split_check.py` at 3.10.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-31T08:42:16+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

seal is split_check.merge plus an envelope of six fields; the module's one refactor (a shared validator) is T2.S3's

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-31T08:42:16+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the change is declarative YAML plus one entry in ci_lane.LIGHT_SKIPPABLE; the rewritten pins share one helper (_assert_stores) for split-check's and store-timings' store steps, so nothing was left to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-31T08:42:16+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the scenario plays each action once (cache_restore/cache_save, upload/download, shard, split_check, store_timings, plan) and every case reuses them; the step reader is one helper, _ci_step.py
