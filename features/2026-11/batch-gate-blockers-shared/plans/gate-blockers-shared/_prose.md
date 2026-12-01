# One gate-blocker check, and the post-merge gate stages under quiet and stealth

Spec: `docs/superpowers/specs/2026-12-01-gate-blockers-shared-design.md` (batch `gate-blockers-shared`, #1794 #1779 #1778 #1777 #1780 #1774 #1775).

Five phases, each one ask of the spec:

1. **Driver** (R1–R5): the wave driver's rows-walked auto-pass reads the same `gate_blockers` as `fr gate pass --run`; a refused pass is a `gate-held` report; a malformed cursor fails the ledger read; the board's Tester hint stops promising that row walks alone pass. Skeleton phase: its first task is the smoke.
2. **DevOps stage at repo placement** (R6, R9, R10): a hand-added pass label is re-checked; stage 3 never rewrites a pushed ops branch (with the push-window recovery); the final reads exit 2 instead of a traceback.
3. **Quiet and stealth, part 1** (R11–R13, R17): the two stage commands find the run across quiet features or in a stealth tracking repo, stop refusing, and bring the ops workspace up acting for the feature.
4. **Quiet and stealth, part 2** (R7, R8): the evidence boundary — the artifact pin recorded first in stage 1, one exclusions read for every head reader, fail-closed refusals, and `--artifact-pin` after merge.
5. **Quiet and stealth, part 3** (R14–R16): evidence published through the placement, stage 3 and 8 without a product push or housekeeping PR, refresh against the artifact branch, trust covering the feature's ops; a scenario and the docs.

Phases 3–5 are `hard`: they change who may write into a feature's artifact space and what evidence counts inside a gate stage. Phase 4 lands before phase 5 so no published path runs without the boundary.

`ops/gate.py` is near the module line budget: new placement code goes into `fr/ops/placement.py`.
