# Run-state pushes without a CI run each

Spec: `2026-11-29-run-state-ci-cost-design.md` (derio-net/super-fr#1748).

Three agentic phases, one per independently reviewable ask:

1. **Skeleton — the trigger tripwire and the deferred lane** (R1-R5, R16, R17). The smoke is
   the PR's current CI, green, before `ci.yml` changes. After this phase lands on the branch,
   this draft's own CI defers until `ci:run` is on PR #1807. That is the feature working, and
   the phases prove themselves with the fast tier (`tests: ci`), so nothing waits on it.
2. **The bookkeeping lane** (R11-R15). Tier `hard`: it changes what the merge gate `ci-ok`
   trusts, and `ci_lane.py`'s code-tree mirror must agree with `fr.run.code_tree` byte for
   byte, or a run would trust a tree that is not the one tested.
3. **fr requests CI** (R6-R10) and the skills, docs and fragment say so (R18). `deliver`'s
   own `fr push`, run from this worktree, is the first real use: it adds `ci:run` and the
   push's run is a full one.

The post-merge rows (`ci-deferred-drafts`, `ci-bookkeeping-lane`) are walked by the tester
gate on the next batch draft PR; no `[manual]` phase is owed.
