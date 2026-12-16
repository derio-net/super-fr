# herdr-core (hc) as a batch session runner — plan

Three agentic phases, each one independently reviewable ask of the spec:

1. **Skeleton: dispatch and read (R1-R6, R12).** Measures hc on this host first (spec Design D)
   and captures fixtures, then adds the hc seam (`_hc.py`), the host rule (`host.py`), the
   host-aware descriptor key, and `HerdrCoreRunner` with dispatch and every read protocol. Its
   first task is the smoke: the entry point loads and its test runs in CI.
2. **Restart behind the draft acknowledgement (R7, R8, R13).** The driver never restarts an hc
   session and says why (`RestartSummary.drafts_unknown`); an acknowledged restart keeps the
   terminal and its session; `fr-herdr restart-idle` picks its host.
3. **Replacement, recovery, cross-host recovery and the docs (R9-R11, R14).** The protocol's
   `discard_draft` field, in-place replacement, hc recovery for all three harnesses, recovery
   of a stranded classic herdr batch onto herdr-core (appending a dispatch event as adoption
   does), and the operator pages.

Classic herdr stays as it is: its tests change only where a text R2/R13 changes or the
protocol field is renamed. The live walk (`herdr-core-live`, client-live) is the operator's,
before merge.
