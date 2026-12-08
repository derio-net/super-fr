# Close-out across a release, from the base clone, and for a debug run

Spec: `2026-11-29-closeout-across-release-design.md` (batch `closeout-across-release`,
issues #1711, #1761, #1753).

Two agentic phases, one per independently reviewable ask:

1. **The merge-aware fork (R1–R3, #1711).** One function in `fr/isolation/landing.py`
   decides where a landed branch's own changes start. It is the gate every close-out reads
   (verify-merge, isolation down, gc, archive), so it is tier `hard`. Real-git fixtures
   carry the proof: the #1711 topology, a merged side topic and an earlier landing that
   were later reverted (both must still read missing), and the plain fast-forward of #757.
2. **The close-out flow (R4–R10, #1761, #1753).** `fr archive --branch` archives a
   planless, delivered run. The brief brings up the housekeeping workspace before the Test
   Plan. `fr closeout outcome` refuses on the default branch, discharges the owed entry it
   supersedes, and prints walk lines for rows a step does not name. The migration carry
   line stops promising what read-only commands don't do.

Phase 2 depends on phase 1 only for ordering: they touch different modules.
