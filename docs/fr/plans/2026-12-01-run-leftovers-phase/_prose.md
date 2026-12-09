# Run leftovers phase — implementation plan

Spec: `docs/superpowers/specs/2026-12-01-run-leftovers-phase-design.md` (issue derio-net/super-fr#1893).

Three phases, one per ask of the spec:

1. **The gate** (R1–R5). One definition of a leftover (`leftover_ids`), the reverse reviewer-return check
   that keeps self-minted reviewer ids out (R1a), and the refusals at `journal-check`, `deliver`,
   `fr journal file`, plus the marked archive filing. R2 is existing behaviour, pinned by tests.
   This phase is the walking skeleton: its first task is the smoke and the change fragment.
2. **The generated phase** (R6–R9, R11–R13). `fr/run/leftovers.py` owns collect / decide / generate /
   reopen / hand-off; `run_cmd.py` calls it at every group-completion path. The budget reuses
   proportionality's size figures; the ask reuses git-policy's request mechanics with a two-answer
   `chose`.
3. **The lens return** (R10, R10a), the candidate scenario, the rows, and the prose (R15).

No artifact kind changes shape (the spec reviewer verified the claim), so no migration is owed.
