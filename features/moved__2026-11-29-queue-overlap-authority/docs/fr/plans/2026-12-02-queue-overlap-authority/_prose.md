# Queue overlap and one queue authority — implementation plan

Spec: `docs/superpowers/specs/2026-11-29-queue-overlap-authority-design.md` (R1–R12), re-checked
against `main` at `6c5817d44` after `arch-triage-ports` and `queue-followups-2` landed. Issue
#1677 (residual). Branch `feat/batch-queue-overlap-authority`.

## Phases

1. **Plan files in the expected set (R1, R2).** `fr.triage.path_match` takes the glob rule out of
   `plan_overlap`, adds `Expected` and one `shared_paths`. `wave_overlap` reads a batch's plan
   when it has no PR, and every overlap surface names each side's source. Skeleton phase.
2. **Overlap-aware order and trials (R3–R8).** Queue entries carry their PR's files. The planner
   orders overlapping entries behind the others, requests trial merges for overlapping entries
   outside the build window, and turns a trial conflict into an ordinary conflict hand-back, one
   per path per pass. The driver runs trials through a new `QueuePorts.trial`. Docs for the wave
   driver explainer.
3. **One QueueAuthority (R9–R12).** A port and its shipped implementation decide the request
   identity and whether an adder is the operator, unchanged in behaviour; a tripwire keeps the
   decisions in it; help and the fr-triage skill say requests are not yet operator-only (#1798).

## Constraints

- Held modules (`triage_batch_cmd.py`, `batch_drive.py`) keep their budgets; the `fr/triage`
  driver modules stay under 1000 lines (`test_triage_driver_layering.py`). New logic goes into new
  modules.
- Repo declares `tests: ci`: each phase runs the fast tier last (`uv run pytest --fr-scope -n 2 -q
  --no-cov`) and returns `tests_log: none`.
- No version edits; one change fragment (phase 1).
