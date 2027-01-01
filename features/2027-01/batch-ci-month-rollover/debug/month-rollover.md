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
