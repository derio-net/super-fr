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

<!-- fr:journal kind=root-cause scope=debug id=root-cause-2174 created=2026-12-22T19:58:18+00:00 -->
### root-cause-2174 · root-cause · The planless proof is bound to the exact delivered head, and no command can bind it to a later one

triage/cursor.py _planless_debug needs ticket.product_head == pr.head_oid, because delivery is recorded once. Any later commit voids it, a clean merge of main included. Both ways to renew it assume something a delivered planless run does not have: run/reshape.py _transition refuses once deliver is done, and placement/quiet.py run_plan_slugs knows only plan slugs, while ops/gate.py names a planless run's workspace after its run id. The gate stage's own tests used a fake for 'fr isolation up', so the mismatch was not seen.

<!-- fr:journal kind=finding scope=debug id=fix-2174 created=2026-12-22T20:11:52+00:00 state=fixed -->
### fix-2174 · finding [fixed] · A delivered planless fix keeps or renews its proof at a moved head

A merge of the default branch that git makes alone keeps the proof (`Checkout.clean_succession`). Any other commit, a hand-resolved merge included, holds the PR, and the hold names `fr run reshape <id> --reopen-debug`. That command now also reopens a delivered run while its PR is not merged, keeping its history and no proof. `fr isolation up --acts-for` accepts a planless run's id, so the ops-pre stage can start, and stage 1 refuses a head the review did not read. The conflict brief of a debug batch says to renew the review. Pinned by tests in test_triage_planless_debug, test_solo_reshape, test_solo_debug, test_isolation_acts_for, test_ops_gate_planless and test_queue_handback, written first and failing on v11.1.0.
