<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-omp-parent-path--batch-omp-parent-path

<!-- fr:journal kind=hypothesis scope=debug id=89c289621053 created=2026-12-17T20:05:44+00:00 -->
### 89c289621053 · hypothesis · A NUL in the parent filename escapes child validation

The header passes the nonempty string check. Path.resolve can raise ValueError, which the OSError handler does not catch. Exercise subagent_model with a valid child model and only parentSession malformed.
