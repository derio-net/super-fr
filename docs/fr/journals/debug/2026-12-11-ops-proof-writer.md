<!-- fr:journal-schema=5 -->
# Journal: 2026-12-11-ops-proof-writer

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-11T11:10:44+00:00 -->
### repro-1 · repro · a check: proof op can never close

Any op with `check: proof` (e.g. rehearse-cutover in plan 2026-12-07-cutover) stays OPEN 'awaiting a recorded proof' forever. `fr ops attest rehearse-cutover --note …` refuses: 'has a check; it is verified, not attested'. `fr ops apply` on it (no apply) prints 'no apply — do it by hand' and records nothing. `fr journal add --kind op` is refused ('written only by fr ops'); step records refuse op entries (_never_an_op). So `fr ops gate` stage 4 cannot pass it.
