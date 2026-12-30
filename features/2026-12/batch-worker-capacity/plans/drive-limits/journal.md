<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-worker-capacity--drive-limits

<!-- fr:journal kind=decision scope=plan id=wc-limits-module created=2026-12-30T14:28:36+00:00 phase=1 -->
### wc-limits-module · decision · drive_limits imports activity.Seen only under TYPE_CHECKING (phase 1)

activity -> dwell -> kanban -> drive_limits is a cycle at import; the rules duck-type a `Seen` (status, reason, background) and treat a str as why a read failed.

<!-- fr:journal kind=decision scope=plan id=wc-cap-refused created=2026-12-30T14:28:36+00:00 phase=1 -->
### wc-cap-refused · decision · `_cap_refused` now names the kind a refused start reads as (warn or held) (phase 1)

A worker limit filled within the pass reports `held` with the plan's words; an outstanding count that disagrees with the plan stays the old `planned, but the executor counts ...` warning, now naming `--max-inflight`.

<!-- fr:journal kind=discovery scope=plan id=wc-idle-probe-double-read created=2026-12-30T14:28:36+00:00 phase=1 -->
### wc-idle-probe-double-read · discovery · a pass now reads each runner twice: the worker limit's read and the idle probe (phase 1)

tests/unit/test_triage_batch_drive_idle.py isolates the worker read (`triage_batch_cmd.observe` patched) to keep testing the idle probe alone; a runner that cannot be loaded is warned once with the worker read's consequence, which comes first. Folding the idle probe onto the same read is left as it is.

<!-- fr:journal kind=discovery scope=plan id=wc-generic-held-phrase created=2026-12-30T14:28:36+00:00 phase=1 -->
### wc-generic-held-phrase · discovery · a card held by anything but a limit now reads `held`, not `held by the in-flight cap` (phase 1)

The old phrase named the cap for every `held` action (a claim, a quota hold, a runner refusal); a limit's hold now names its limit (`held_phrase`).

<!-- fr:journal kind=lens scope=plan id=lens-tests-1 created=2026-12-30T14:28:36+00:00 phase=1 lens=tests step=implement-phase -->
### lens-tests-1 · lens · the executor's substitution and slot count are new seams; check the scenario and unit cases cover each (phase 1)
