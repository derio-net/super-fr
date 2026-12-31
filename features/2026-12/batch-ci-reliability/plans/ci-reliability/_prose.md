# CI reliability

Three asks of issue #2354, one phase each, in one pull request.

1. **Timings.** A green queue run seals its measurements; the landing on `main` stores them where
   every later plan can read them. The walking skeleton: small, and it starts from real files.
2. **Slow scenarios.** Measure, remove repeated work in the scripts and in fr, and prove that the
   scripts check what they checked before. The CI medians are read once the pull request is open.
3. **Timeouts.** The queue recognises a confirmed job timeout, retries it twice on the same commit,
   then sets the pull request aside for the operator.

Phases 2 and 3 do not depend on each other. Both follow phase 1, which carries the smoke.

Out of scope: #2337, #2351, #2352, the number of shards, every time limit, and the rule for a batch
pull request's own cancelled CI.
