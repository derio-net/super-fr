<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-ci-month-rollover--month-rollover

<!-- fr:journal kind=repro scope=debug id=repro created=2027-01-01T09:13:04+00:00 -->
### repro · repro · Eight unit tests and the queue scenario fail from 2027-01-01 00:00 UTC

On main 32a71dcada, `pytest` over test_artifact_root_rename, test_gatebackfill_quiet_features, test_triage_baseline and test_triage_ledger_quiet: 8 failed, 96 passed. Each compares a converted id `2026-12-a` with `2027-01-a`. `test_queue_delivery_evidence`: `no run 2026-12-batch-b1` in all three worlds.
