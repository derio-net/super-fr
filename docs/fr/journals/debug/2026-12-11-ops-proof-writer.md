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

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-11T11:25:12+00:00 -->
### review-1 · review · independent review of fr ops prove raised d-r1 to d-r5

One dispatched reviewer read the diff against spec 2026-10-22-fr-ops R1, R6-R8 and the
gate. It confirmed the writer, the guards and that the gate counts the entry, and raised
four in-scope findings (d-r1, d-r2, d-r4, d-r5) and one out of scope (d-r3). Each in-scope
one was verified against the code and fixed with a test in 53ed4271c.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-11T11:25:12+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · the gate's prove hint was unreachable for a no-apply proof op (apply exits 1 on manual)

ApplyResult.ok excludes `manual`, so apply_phase stopped on exit 1 before _unclosed; the gate test stubbed apply to exit 0.

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-11T11:25:12+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · prove refused a DONE (proof) that the gate does not count, so the op could never close

The gate excludes a proof at the PR head or from before a refresh (gate._closed), while engine.status still folds it as DONE (proof).

<!-- fr:journal kind=finding scope=debug id=d-r3 created=2026-12-11T11:25:12+00:00 state=open review_scope=out -->
### d-r3 · finding [open] (reviewer: out of scope) · attest has the same deadlock for an attestation the gate ignores

attest_op needs UNVERIFIABLE, but a pre-committed attestation, or one from before a refresh, still reads DONE (attested) while the gate does not count it.

<!-- fr:journal kind=finding scope=debug id=d-r4 created=2026-12-11T11:25:12+00:00 state=open review_scope=in -->
### d-r4 · finding [open] (reviewer: in scope) · a proof op with an apply got no prove hint, failed with exit 1, and was re-applied each gate pass

apply's post-apply else branch recorded open and printed "check still reads OPEN … undo"; nothing stopped a second apply.

<!-- fr:journal kind=finding scope=debug id=d-r5 created=2026-12-11T11:25:12+00:00 state=open review_scope=in -->
### d-r5 · finding [open] (reviewer: in scope) · the gate test for a proof on the ops branch stubbed the live row and asserted only failed != 1

The acceptance row fr-ops-proof-writer cites it as evidence that the gate counts the entry.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-11T11:25:12+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: the gate's prove hint was unreachable for a no-apply proof op (apply exits 1 on manual)

A proof op is `needs-proof` in apply (counted ok, exit 0), so the gate reaches its message naming the ops-workspace `fr ops prove`; test_apply_on_a_proof_op_names_prove asserts exit 0, test_an_unclosed_proof_op_names_fr_ops_prove models that apply.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-11T11:25:12+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: prove refused a DONE (proof) that the gate does not count, so the op could never close

prove records over a DONE (proof) after its own confirmation naming it; test_a_proved_op_can_be_proved_again_after_a_confirmation, test_a_declined_re_prove_writes_nothing.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved created=2026-12-11T11:25:12+00:00 state=open resolves=d-r3 out_of_scope=true -->
### d-r3-resolved · finding [out-of-scope] · resolves d-r3: attest has the same deadlock for an attestation the gate ignores

True, but attest's refusal of a DONE (attested) op predates this change (fr-ops #1228); this fix adds the proof verb and does not touch attest's state rule. Filed for its own change.

<!-- fr:journal kind=finding scope=debug id=d-r4-resolved created=2026-12-11T11:25:12+00:00 state=fixed resolves=d-r4 -->
### d-r4-resolved · finding [fixed] · resolves d-r4: a proof op with an apply got no prove hint, failed with exit 1, and was re-applied each gate pass

After its apply a proof op records `applied; awaiting a recorded proof` and is needs-proof; a second run does not apply it again (test_a_proof_op_with_an_apply_is_applied_once_then_awaits_its_proof).

<!-- fr:journal kind=finding scope=debug id=d-r5-resolved created=2026-12-11T11:25:12+00:00 state=fixed resolves=d-r5 -->
### d-r5-resolved · finding [fixed] · resolves d-r5: the gate test for a proof on the ops branch stubbed the live row and asserted only failed != 1

The gate tests are a pair that differ only in when the proof was recorded (on the ops branch closes it and applies nothing; carried at the PR head closes nothing), so the outcome comes from the journal.

<!-- fr:journal kind=finding scope=debug id=d-r3-resolved-2 created=2026-12-11T11:25:33+00:00 state=open resolves=d-r3 tracked_by=https://github.com/derio-net/super-fr/issues/1987 -->
### d-r3-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1987] · resolves d-r3: attest has the same deadlock for an attestation the gate ignores

Filed at deliver as https://github.com/derio-net/super-fr/issues/1987.
