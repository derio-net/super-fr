<!-- fr:journal-schema=5 -->
# Journal: 2026-12-11-ops-proof-writer

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-11T11:10:44+00:00 -->
### repro-1 · repro · a check: proof op can never close

Any op with `check: proof` (e.g. rehearse-cutover in plan 2026-12-07-cutover) stays OPEN 'awaiting a recorded proof' forever. `fr ops attest rehearse-cutover --note …` refuses: 'has a check; it is verified, not attested'. `fr ops apply` on it (no apply) prints 'no apply — do it by hand' and records nothing. `fr journal add --kind op` is refused ('written only by fr ops'); step records refuse op entries (_never_an_op). So `fr ops gate` stage 4 cannot pass it.

<!-- fr:journal kind=root-cause scope=debug id=root-cause-1 created=2026-12-11T11:10:47+00:00 -->
### root-cause-1 · root-cause · spec R7 names result: proof, the reader honours it, nothing writes it

fr-ops spec R7 says a proof op reads DONE only from a recorded `result: proof` entry; engine.status (ops/engine.py:187-192) and evidence.recorded_close read it. But the fr-ops delivery (#1228) shipped no writer: the only callers of evidence.record_op are apply (done/na/open/failed) and attest (attested, refused for any op with a check, R8). `git grep` finds no `result="proof"` anywhere in packages/. The gap is a missing verb, not a wrong one.

<!-- fr:journal kind=decision scope=debug id=prove-verb created=2026-12-11T11:16:51+00:00 -->
### prove-verb · decision · a new verb `fr ops prove`, not attest widened to proof ops

R8 keeps attest for ops with no check, and status and the PR body tell attested
apart from proof. Widening attest would blur the two in the command an operator
types. `prove` shares attest's guards (ops profile, trust, terminal, one-line note
of at most 200 characters, confirmation) through one helper, refuses an op that is
not `check: proof`, and records only over an OPEN op, so a second run writes nothing.
The entry carries `attested_by: operator`, the existing body key for whose word
closed it, so the journal kind keeps its shape.

<!-- fr:journal kind=finding scope=debug id=proof-writer created=2026-12-11T11:16:51+00:00 state=open review_scope=in -->
### proof-writer · finding [open] (reviewer: in scope) · fr ops prove writes result proof; apply and the gate name it

packages/fr/src/fr/ops/attest.py gains prove_op beside attest_op (shared _clean_note);
commands/ops_cmd.py gains `prove` (both verbs through _close_by_word); evidence.record_op
treats a proof note as typed text; apply's by-hand line for a proof op and the gate's
not-closed message name `fr ops prove`. Pinned by tests/unit/test_ops_prove.py (13 tests,
red before the fix) and two gate tests in tests/unit/test_ops_gate_review.py.

<!-- fr:journal kind=finding scope=debug id=proof-writer-resolved created=2026-12-11T11:16:51+00:00 state=fixed resolves=proof-writer -->
### proof-writer-resolved · finding [fixed] · resolves proof-writer: fr ops prove writes result proof; apply and the gate name it

fr ops prove added; tests/unit/test_ops_prove.py and test_ops_gate_review.py's proof tests pass
