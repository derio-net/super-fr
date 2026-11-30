<!-- fr:journal-schema=4 -->
# Journal: 2026-12-01-gate-blockers-shared

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-11-30T23:16:14+00:00 input=true -->
### brief · discovery · Batch gate-blockers-shared dispatch brief (7 issues, one PR)

Batch `gate-blockers-shared` of derio-net/super-fr: 7 issues, delivered as ONE pull request.
Batch title: One gate-blocker check: the driver's auto-pass, a hand-added devops label and quiet/stealth walks all go through gate_blockers.
- #1794 triage: driver auto-passes a tester gate whose Test Plan steps have no recorded outcome (fr gate pass refuses it). The two routes must share gate_blockers.
- #1779 _passed (gate.py) treats a bare gate:devops-passed label as stage 6 done without any blocker check, so a hand-added label skips the head-free check.
- #1778 under quiet/stealth head_walks skips every fragment as journal exclusions already do: the PR-controlled boundary holds only under repo placement.
- #1777 _say_done catches only DodError and StageFailed; an unexpected exception after every stage ran crashes the report.
- #1780 docs say 'merge, never rebase' the pushed ops branch while stage 3 still rebases it with a lease: the docs or stage 3 is wrong.
- #1774 lanes.py hint says 'walk its gated rows' for a gated PR with no run cursor, where walking cannot pass it.
- #1775 read_cursors drops malformed run cursors silently, and the tester auto-pass's two-run check relies on it.
Delivery: branch feat/batch-gate-blockers-shared; one draft PR closing all seven; no member issue as a phase tracking_issue; the wave driver owns mergeability and CI; never add approved-fr.

<!-- fr:journal kind=decision scope=spec id=d-1778-artifact-tip created=2026-11-30T23:16:14+00:00 decided_by=operator -->
### d-1778-artifact-tip · decision · #1778: pin the artifact checkout's commit at stage 1 and exclude what it carries

Operator chose: under quiet/stealth stage 1 records the artifact checkout's HEAD beside the PR head; walks and journal entries it carries are excluded inside the stage; unrecorded or unreadable is exit 2 (R7, R8).

<!-- fr:journal kind=decision scope=spec id=d-1775-fail-closed created=2026-11-30T23:16:14+00:00 decided_by=operator -->
### d-1775-fail-closed · decision · #1775: a malformed run cursor fails every ledger read at that ref

Operator chose fail closed per ref: read_cursors raises TriageError naming the file; nothing labelled or passed from that ref (R4).

<!-- fr:journal kind=decision scope=spec id=d-1774-wording created=2026-11-30T23:16:14+00:00 decided_by=operator -->
### d-1774-wording · decision · #1774: truthful hint wording, no facts-level run signal

Operator chose one hint correct for every PR: record its Test Plan steps and rows (fr tester gate --run <run> when fr delivered it) or fr gate pass; no facts schema change (R5).

<!-- fr:journal kind=decision scope=spec id=d-1780-guard created=2026-11-30T23:16:14+00:00 decided_by=operator -->
### d-1780-guard · decision · #1780: stage 3 refuses once a push is recorded; docs state the timing

Operator chose guard + docs (R9).

<!-- fr:journal kind=decision scope=spec id=d-1779-recheck created=2026-11-30T23:16:14+00:00 decided_by=operator -->
### d-1779-recheck · decision · #1779: the pass label alone never marks stage 6 done

Operator chose always re-check: stage 6 runs and re-checks head-free via _existing_pass (R6).

<!-- fr:journal kind=decision scope=spec id=d-1777-catch-all created=2026-11-30T23:16:14+00:00 decided_by=operator -->
### d-1777-catch-all · decision · #1777: any exception reading the DoD is exit 2, never a traceback

Operator chose catch any error (R10).

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-11-30T23:16:14+00:00 decided_by=operator -->
### d-verification · decision · Verification: candidate, no post-merge gate

Operator chose strategy candidate; rows proven by CI unit tests (verify none); no tester/devops gate; no Test Plan rows.

<!-- fr:journal kind=decision scope=spec id=d-1794-gate-held created=2026-11-30T23:16:14+00:00 decided_by=operator -->
### d-1794-gate-held · decision · #1794: a refused auto-pass is a gate-held report under Needs you

From the issue's Expected (not asked): when rows are walked but blockers are open or unknown, the driver plans a non-writing gate-held action listing them and the walker command (R3).

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-11-30T23:16:14+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · R7/R8 move the PR-controlled evidence boundary; R2 changes who may pass a gate

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-30T23:16:14+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · R1/R4/R8/R10 turn unreadable inputs into refusals; each must fail closed, never empty
