<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-planless-proof-renewal--planless-proof-renewal

<!-- fr:journal kind=repro scope=debug id=repro-2174 created=2026-12-22T19:57:36+00:00 -->
### repro-2174 · repro · A merge after deliver holds a planless fix, and neither remedy runs (v11.1.0)

Reproduced on v11.1.0 (d0dcff48f) with synthetic fixtures. A delivered fr-debugging@2 run whose followup declares none is admitted at its delivered head. After a merge of main, clean or with a hand-resolved conflict, the entry is gate-held with 'a run emitted no plan'. 'fr isolation up --acts-for' refuses the stage 1 workspace chore/ops-<run id>: 'its runs' plan slugs: none'. 'fr run reshape --reopen-debug' refuses: 'only an undelivered three-step debug fix can be reopened'. Nine tests fail for these reasons; the other 83 in the same files pass.
