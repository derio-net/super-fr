<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-model-family-warning--batch-model-family-warning

<!-- fr:journal kind=hypothesis scope=debug id=prefix created=2026-12-18T19:01:32+00:00 -->
### prefix · hypothesis · The comparison key retains the provider

The re-claim warning, observed executor warning and cost mismatch compare model_family keys. Context and date removal alone leave anthropic/claude-x distinct from claude-x. A qualified first claim and bare re-claim should reproduce the warning without changing the saved identity.

<!-- fr:journal kind=repro scope=debug id=reclaim created=2026-12-18T19:02:51+00:00 -->
### reclaim · repro · Re-claiming the same model warned in both directions

uv run pytest -q --no-cov --fr-ended tests/unit/test_run_claim_first_wins.py -k "same_model_family or different_model_namespace" failed both qualified/bare examples on the warning assertion before the fix. The date-only match and different nested names passed.
