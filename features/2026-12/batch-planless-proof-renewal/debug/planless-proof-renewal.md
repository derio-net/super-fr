<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-planless-proof-renewal--planless-proof-renewal

<!-- fr:journal kind=repro scope=debug id=repro-2174 created=2026-12-22T19:57:36+00:00 -->
### repro-2174 · repro · A merge after deliver holds a planless fix, and neither remedy runs (v11.1.0)

Reproduced on v11.1.0 (d0dcff48f) with synthetic fixtures. A delivered fr-debugging@2 run whose followup declares none is admitted at its delivered head. After a merge of main, clean or with a hand-resolved conflict, the entry is gate-held with 'a run emitted no plan'. 'fr isolation up --acts-for' refuses the stage 1 workspace chore/ops-<run id>: 'its runs' plan slugs: none'. 'fr run reshape --reopen-debug' refuses: 'only an undelivered three-step debug fix can be reopened'. Nine tests fail for these reasons; the other 83 in the same files pass.

<!-- fr:journal kind=hypothesis scope=debug id=hyp-one-cause created=2026-12-22T19:57:49+00:00 -->
### hyp-one-cause · hypothesis · One cause: delivery proof is pinned to one head and nothing can renew it

The hold itself is right for a hand-resolved merge: no review covers the resolution. What is wrong is that the proof has no way forward. Tested by the nine failing tests.

<!-- fr:journal kind=ruled-out scope=debug id=ruled-out-reapproval created=2026-12-22T19:58:04+00:00 -->
### ruled-out-reapproval · ruled-out · Ruled out: letting approved-fr at the new head stand in for the proof

The approval says the operator wants the merge. It does not say an independent review read the resolution, so using it would accept an unreviewed change as proven.
