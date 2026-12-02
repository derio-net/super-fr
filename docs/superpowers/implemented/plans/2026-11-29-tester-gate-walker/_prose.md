# Plan: fr tester gate walker and environment-scoped gates

Spec: `docs/superpowers/specs/2026-11-29-tester-gate-walker-design.md` (issue derio-net/super-fr#1310).

Five agentic phases, one per independently reviewable ask, in dependency order:

1. **Gate instances and the artifact versions** (skeleton). The grammar every later phase
   reads: `GateInstance` and the one instance order in `fr.gates`, the `environments:`
   line and instance `gate:` lines in the Verification section, `[gate@env]` Test Plan
   tags, the `(probe: …)` pointer, `env:` on ops with per-environment promotion, labels
   per instance, and the three artifact kinds (spec 3, ops 3, probes born at 1).
2. **The gate ledger reads instances.** Every reader of `held_gates`, `passed_gates`,
   `pre_merge_held`, `gate_label` and a row's gate name, plus the one pass path
   (`fr.verification.labels.pass_gate`) carrying the order check that both `fr gate pass`
   and the wave driver take.
3. **The DevOps stage per instance.** Stages 4-6 per devops instance, the hand-off result,
   the queue marker once, stage 7 per tester instance, and the one evidence branch with its
   shared lease, archived by the walker that passes the last held instance.
4. **`fr tester gate`.** The walker without probes: state, preview, refusals, the evidence
   workspace, head-free resume, the answer grammar shared with the DevOps stage, rows,
   pass, publish, the command and the close-out brief.
5. **Probes, trust, the scenario and the guide.** `probes.yaml` execution (run, since
   window, snapshot/compare), the probe trust grant on `fr.ops.trust`'s fingerprint under
   its own root, the candidate scenario that walks two environments through both walkers,
   the rows moved to their evidence, and `docs/tester-gate.md`.

Each phase is TDD-shaped (RED, GREEN, then a refactor or quality-gate step) and ends with
the repo's fast tier from `.fr/ci.yaml` (this repo declares `tests: ci`).

The post-merge Test Plan step (an operator walks a real run with the released command) is
the run's `gate: tester`, not a phase.
