<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-model-family-warning--batch-model-family-warning

<!-- fr:journal kind=hypothesis scope=debug id=prefix created=2026-12-18T19:01:32+00:00 -->
### prefix · hypothesis · The comparison key retains the provider

The re-claim warning, observed executor warning and cost mismatch compare model_family keys. Context and date removal alone leave anthropic/claude-x distinct from claude-x. A qualified first claim and bare re-claim should reproduce the warning without changing the saved identity.

<!-- fr:journal kind=repro scope=debug id=reclaim created=2026-12-18T19:02:51+00:00 -->
### reclaim · repro · Re-claiming the same model warned in both directions

uv run pytest -q --no-cov --fr-ended tests/unit/test_run_claim_first_wins.py -k "same_model_family or different_model_namespace" failed both qualified/bare examples on the warning assertion before the fix. The date-only match and different nested names passed.

<!-- fr:journal kind=root-cause scope=debug id=comparison created=2026-12-18T19:03:03+00:00 -->
### comparison · root-cause · model_family kept the provider in its comparison key

The first slash separates the provider from the model name. The shared comparison removed context and snapshot suffixes but not that first component, so equivalent IDs compared unequal in claim, resolve and cost. Later slash-separated components belong to the model.

<!-- fr:journal kind=finding scope=debug id=provider-key created=2026-12-18T19:05:36+00:00 state=fixed -->
### provider-key · finding [fixed] · Ignore only the provider in model family comparisons

model_family removes the first provider segment after context normalization, then strips the snapshot date. Claim, resolve and cost keep full recorded IDs. The test-first re-claim cases cover both directions and require different nested model names to warn.

<!-- fr:journal kind=review scope=debug id=family-review created=2026-12-18T19:09:20+00:00 -->
### family-review · review · Independent review found no issues

FamilyCheck returned no findings on the comparison change and re-claim regressions. The first review also found no issues but lacked the required fenced return, so the review was re-dispatched.
