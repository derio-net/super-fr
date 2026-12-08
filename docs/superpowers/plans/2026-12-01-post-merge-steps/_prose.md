# Post-merge steps are ops or done by the driver, never prose

Two asks, two phases.

**Phase 1 (super-fr#1848)** makes a post-merge operator step legal only in `ops.yaml`: a new
reader, `fr.ops.prose`, finds commands in a spec section whose heading names a post-merge step
(using the `fr.ops.gap` command heuristic), and the steps that accept the spec (`brainstorm`,
spec-review) and `deliver` refuse it. `deliver` also refuses a hand-written after-merge heading or
bold lead-in in the live PR body; fr's `## Manual operations` stays the one after-merge section.
The spec reviewer, three skills and `docs/ops.md` say where the step goes. It is the skeleton:
its first task is the smoke.

**Phase 2 (super-fr#1849)** adds `LandedImportMixin` to the wave driver: after a queue landing,
the paths each non-export entry changed under `<export path>/<scope>/` are imported into the state
with `--only` semantics, unless another scope owns the root. `QueueMixin` inherits the mixin so
`WaveDriver`'s seven pinned bases stay as they are.
