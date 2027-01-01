# Custom parallel work and sustained CPU overuse (S4-H)

Two phases, one for each thing the issue asks for.

1. **Declare.** `fr hosts run` tells a program it does not know how to declare its workers, the
   briefs tell agents to do it, and a repo's fast tests can use `{cpus}`. It also lays the scenario
   that the second phase extends.
2. **Measure and tell.** The pure measure first (who belongs, how much, when it is over), then the
   readers, the file and the helper process, then what is shown. The helper is the risky part:
   it shares the command's stderr, outlives nothing it should not, and must never touch S4-G's lock.

Constraints for both: no second scheduler, no limit in the kernel, no process ended by fr, and no
change to `compute.json`. Small real processes only: no overload, nothing that touches a running
wave or the operator's own ledger (`FR_HOST_CACHE_DIR` is always a scratch directory). The full
suite runs in CI; locally run the tests named in each step and the repo's fast tier.
