<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-queue-landing--queue-landing-proof

<!-- fr:journal kind=repro scope=debug id=repro-five created=2026-12-24T20:41:58+00:00 -->
### repro-five · repro · All five members reproduce at e28aeaaeb (v11.5.0)

Throwaway pytest over the real functions, 5 passed (each asserts its defect).
- #2081: a commit with the tested combination's parents and an extra file; land_push returned landed and main moved to it.
- #1816: slot_check with ci-ok=failure beside a cancelled job of the same run: verdict failing.
- #1861: merge_ref_trust_allowed is True under push (nothing required) and under merge while the branch has no non_fast_forward rule; branch_rules is never asked.
- #1894: the R12 scanner run over fr/commands finds pr_branches (prs, batch_prs) and _known_pr (prs, batch_prs).
- #1913: queue add builds ForgeLoginAuthority with a lambda that drops its repo argument.

<!-- fr:journal kind=hypothesis scope=debug id=hyp-one-cause created=2026-12-24T20:42:10+00:00 -->
### hyp-one-cause · hypothesis · Hypothesis: one root cause behind the five members

The batch rule assumes one cause. Candidate: the queue accepts indirect evidence (parents, a conclusion, time) for the tree it lands.
