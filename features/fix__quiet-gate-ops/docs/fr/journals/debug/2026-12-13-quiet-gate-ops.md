<!-- fr:journal-schema=5 -->
# Journal: 2026-12-13-quiet-gate-ops

<!-- fr:journal kind=repro scope=debug id=repro created=2026-12-12T23:47:53+00:00 -->
### repro · repro · Four DevOps gate bugs, all still present on main at 7c39161df

1983: apply_ops steps a checkless op with no apply as 'manual', so fr ops apply exits 1 and apply_phase stops with 'exited 1' before it reaches its attest hint. 1987: attest_op refuses every state but UNVERIFIABLE, while status folds an attestation from the PR head, the artifact pin or before a refresh as DONE (attested), which the gate does not count. 2002: 'seq 1 200000 | grep -q 5' and '| head -1' under bash -euo pipefail failed 20 of 20 times, 'grep -c' 0 of 20. 2003: the cut-over's ops branch holds two hand-made commits that drop the product's copies of .fr/ and the plan.
