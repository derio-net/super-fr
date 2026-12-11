<!-- fr:journal-schema=5 -->
# Journal: 2026-12-11-ops-proof-writer

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-11T11:10:44+00:00 -->
### repro-1 · repro · a check: proof op can never close

Any op with `check: proof` (e.g. rehearse-cutover in plan 2026-12-07-cutover) stays OPEN 'awaiting a recorded proof' forever. `fr ops attest rehearse-cutover --note …` refuses: 'has a check; it is verified, not attested'. `fr ops apply` on it (no apply) prints 'no apply — do it by hand' and records nothing. `fr journal add --kind op` is refused ('written only by fr ops'); step records refuse op entries (_never_an_op). So `fr ops gate` stage 4 cannot pass it.

<!-- fr:journal kind=root-cause scope=debug id=root-cause-1 created=2026-12-11T11:10:47+00:00 -->
### root-cause-1 · root-cause · spec R7 names result: proof, the reader honours it, nothing writes it

fr-ops spec R7 says a proof op reads DONE only from a recorded `result: proof` entry; engine.status (ops/engine.py:187-192) and evidence.recorded_close read it. But the fr-ops delivery (#1228) shipped no writer: the only callers of evidence.record_op are apply (done/na/open/failed) and attest (attested, refused for any op with a check, R8). `git grep` finds no `result="proof"` anywhere in packages/. The gap is a missing verb, not a wrong one.
