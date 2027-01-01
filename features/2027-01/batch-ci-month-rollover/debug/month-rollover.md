<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-ci-month-rollover--month-rollover

<!-- fr:journal kind=repro scope=debug id=repro created=2027-01-01T09:13:04+00:00 -->
### repro · repro · Eight unit tests and the queue scenario fail from 2027-01-01 00:00 UTC

On main 32a71dcada, `pytest` over test_artifact_root_rename, test_gatebackfill_quiet_features, test_triage_baseline and test_triage_ledger_quiet: 8 failed, 96 passed. Each compares a converted id `2026-12-a` with `2027-01-a`. `test_queue_delivery_evidence`: `no run 2026-12-batch-b1` in all three worlds.

<!-- fr:journal kind=ruled-out scope=debug id=commit-month-only created=2027-01-01T09:13:13+00:00 -->
### commit-month-only · ruled-out · Ruled out: renaming the expected ids to the commits' month is enough

Under a pinned January to February calendar the four gatebackfill tests still failed: the converter takes a dated spec name first (`2026-12-01-widget`), then a journal's date, then the first commit (`join.py` `_month`). A sweep of every module using the fixture also showed 16 tests green today that would go red as the fixture's clock moved: 11 in test_converted_references (its merge is fixed at 2026-12-24) from about 3 January, and 5 with a literal `2026-12` in test_unconverted_read, test_ledger_gate_claims and test_straggler from 11 January.

<!-- fr:journal kind=root-cause scope=debug id=one-clock created=2027-01-01T09:13:31+00:00 -->
### one-clock · root-cause · A fixture's identity came from one clock and its expectations from another

`placement_product.EPOCH` was ten days before the wall clock, so a converted feature took a month that moves, while the tests compared it with today's month (`feature_id_of`) or with literal dates. `_queue_evidence.sh` is the same mismatch the other way round: fr names the run by today's month and the script wrote `2026-12`. Fixed: EPOCH is a fixed day, a converted feature's expected id comes from the fixture's own date, a feature fr starts keeps today's month, and the script reads the run id and the cursor's path from fr.

<!-- fr:journal kind=finding scope=debug id=calendar-drift created=2027-01-01T09:13:40+00:00 state=fixed -->
### calendar-drift · finding [fixed] · Fixture and scenario identity followed the calendar

The eight tests run under three pinned calendars (same month, January to February, December to January) and the queue world under 2026-12, 2027-01 and 2027-02. Red first in 17fd12330c, green in 3d2b2bec23. Every module using the fixture: 2298 passed on the real clock; with today moved to 2027-06, 3 failures in test_change_cmd come from the sweep itself: that test commits by the real clock, which the sweep did not move.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2027-01-01T09:17:46+00:00 state=open review_scope=out -->
### d-r1 · finding [open] (reviewer: out of scope) · Month constants computed at import fail when a pytest session spans a UTC month end

`tests/unit/test_placement_merged_archive.py` (`OWN_PLAN`, `A_ROOT`) and about a dozen modules this fix does not touch (among them test_artifact_view.py, test_closeout_quiet.py, test_placement_merged.py, test_view_bad_file_readers.py) call `feature_id_of` or `feature_path` at import, while the product names its feature when the test runs. A session collected before 00:00 UTC on the 1st and run after it compares two months. It is older than this fix and touches only a session that spans that minute; the next run is green.

<!-- fr:journal kind=review scope=debug id=review-1 created=2027-01-01T09:17:46+00:00 -->
### review-1 · review · Independent review of 32a71dcada..3d2b2bec23 - no defect in the fix, one finding out of scope

Read-only review by MonthRolloverReview: the fixed EPOCH against every age limit and fixed date, the calendar fixture's order, reach and undo, converted_id_of against the converter's `_month`, the scenario's run id and cursor path, and the follow-up declaration. Raised d-r1 (out of scope).

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2027-01-01T09:17:46+00:00 state=open resolves=d-r1 out_of_scope=true -->
### d-r1-resolved · finding [out-of-scope] · resolves d-r1: Month constants computed at import fail when a pytest session spans a UTC month end

Older than this fix, and only a session that spans a UTC month end meets it. It needs its own change over about a dozen modules.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved-2 created=2027-01-01T09:19:27+00:00 state=open resolves=d-r1 tracked_by=https://github.com/derio-net/super-fr/issues/2404 -->
### d-r1-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2404] · resolves d-r1: Month constants computed at import fail when a pytest session spans a UTC month end

Filed at deliver as https://github.com/derio-net/super-fr/issues/2404.
