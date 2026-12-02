# Driver resilience — implementation plan

Spec: `docs/superpowers/specs/2026-11-30-batch-driver-resilience-design.md`. Batch
`driver-resilience` (super-fr#1835, super-fr#1837), one PR.

Three agentic phases, one per independently reviewable ask:

1. **Restart on new code, stop or restart on newer state (R1–R6).** The skeleton: a pure
   `fr.triage.code_identity`, the process read in `fr.binary_identity`, a `RestartCause` on
   the driver, `NewerStateSchema` found through the collect's wraps, and the loop's restart
   or refusal.
2. **Release the lease without reading the state (R7–R9).** A lease-only commit onto the last
   base, compare-and-swap once, never recreated; the stop warns when the remote lease was left
   or local state was not pushed.
3. **Re-run cancelled-only CI once (R10–R16).** `rerun_failed_jobs`, a pure `rerun_verdict`,
   the plan's `ci-rerun` and wait, the read with its per-attempt memo, the executor, and the
   wave-driver explainer.

Phases 2 and 3 depend only on phase 1 (they share the driver ports it extends). Module budgets:
`triage_batch_cmd.py` gets only port lines, `wave_driver_execute.py` one dispatch line;
implementations live in `binary_identity.py`, `triage_cmd.py`, `code_identity.py`,
`state_ref.py`/`gitseam.py` and `ci_rerun.py`.
