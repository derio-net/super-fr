# Run and acceptance evidence read the right commit — plan

Three agentic phases, one per independently reviewable group of the spec's requirements
(`2026-11-29-batch-ci-evidence-truth-design.md`):

1. **Evidence reads the right commit (R1-R7, #1752, #1773)** — the skeleton. Its first task is
   the smoke (change fragment, CLI smoke tests). Then `run_conclusion` on check records, the
   superseded run read in `fr.run.ci_evidence`, and `held_refs` for `fr acceptance check` on a
   behind branch.
2. **Every dispatched reviewer's block is checked (R8-R10, #1692)** — `check_returned_findings`
   takes the target, briefs for flat review steps carry the rule, `fr-spec-reviewer` returns the
   block (an `agents` kind move). `hard`: it changes the review evidence gate every resolve relies on.
3. **Settle cap and the reopened-scope trigger (R11-R17, #1637, #1599)** — `fr.settle.pending`,
   `settle_cmd`'s cap, offered labels in `Round`, the new trigger and the `record` kind 12 -> 13.
   `hard`: a migration of a kind every run writes.

Phases 2 and 3 depend on phase 1 only as the skeleton; they touch disjoint code except
`artifacts/registry.py` (different kinds) and `commands/run_cmd.py` (different functions).
No manual phase: verification is CI tests only (spec `## Verification`, strategy none).
