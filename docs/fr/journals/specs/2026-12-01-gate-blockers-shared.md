<!-- fr:journal-schema=5 -->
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

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R1 misses scoped instances and never says what a missing key means

Exit.gates holds instance strings (verification/exit.py:94,162-168); gate_actions walks label instances (pr_gates.py:38,47). Compute over the exit's instances and treat a missing entry as unknown.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R1's unknown-reason exception list does not match what gate_blockers raises or swallows

holds.py:69-79 swallows JournalParseError; gate_items can raise AcceptanceError, SectionError, SettingsError (gate_cmd.py:149-156 maps them).

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · R3's board Needs-you listing is undeliverable: the board never sees a ledger read

views.py:525-551 builds Needs from facts; the board's ledger rows are None (batch_drive_types.py:155-158).

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · R7/R8 under stealth: the ops workspace is not stealth

ops/gate.py:1012-1013 brings it up without --stealth; artifacts/paths.py:536-564.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R7 under quiet: exclusions must read every feature root, paths relative to the git toplevel

placement/quiet.py:1030-1049; acceptance fold reads every features/* root.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · R7/R8: the pin is recorded after stage 1 reads exclusions; four head_entry_ids callers left out

ops/gate.py:1019-1020, 809-815, 1462, 1700, 1777; GateState protocol lacks the accessor.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · R8's named remedy (redo stage 1) cannot run once the PR merged

_cut treats stage 1 done once merged (ops/gate.py:2048-2056).

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · R7: pinning the local quiet worktree HEAD can miss evidence pushed from another host

Fetch and fast-forward before recording the pin; refuse when that fails.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · R9: a crash between stage 3's push and its mark leaves the run refused forever

finish publishes then marks (ops/gate.py:714-725).

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · R6: _existing_pass messages say 'predates the refresh', false for a hand label

ops/gate.py:1806-1820; exit code unstated.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · R4 misdescribes how the batch route reports a failed read and omits two callers

wave_driver_snapshot.py:401-416; closeout_read; release_cmd.py:90-97.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · Design shape names the wrong copy site and marks triage_drive_loose unchanged

wave_driver_snapshot._ledgers and triage_drive_loose.loose_ledgers do the copy.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · Explainer pages that describe the rows-only pass are not updated

fr-exit-gates.md:100-101, index.md:133, fr-wave-driver.md:456-457, fr-triage.md, fr-devops-gate.md.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-11-30T23:32:03+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · R1 copies every journal and re-folds the exit per instance on every ledger read

Snapshot only the run's journal candidates, fold once, compute only for the driver's reads.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-11-30T23:32:03+00:00 state=open review_scope=out -->
### s15 · finding [open] (reviewer: out of scope) · run() can still traceback after _say_done, in held_after_last_devops

ops/gate.py:2302-2308.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-11-30T23:32:03+00:00 state=open review_scope=out -->
### s16 · finding [open] (reviewer: out of scope) · Under quiet the ops workspace's artifact root is the ops branch's feature, not the run's

placement/quiet.py:1036-1049.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-11-30T23:32:03+00:00 -->
### spec-review · review · independent spec review: 16 findings (14 in scope, 2 out)

fr-spec-reviewer checked the spec against the eight decisions, the codebase and itself; gaps in R1 instance coverage, R3's board claim, R7/R8 under quiet/stealth, R9's crash window, the shape and docs coverage.

<!-- fr:journal kind=decision scope=spec id=d-1778-build-support created=2026-11-30T23:32:03+00:00 -->
### d-1778-build-support · decision · #1778 revisited: build quiet/stealth support for fr ops gate and fr tester gate in this batch

After s4/s16 the operator was told (corrected) that both stages refuse under quiet/stealth today; offered refuse-pin + follow-up, pin-only, or build support. Operator chose: build support here, with the artifact-commit pin (R7, R8, R11-R17). Supersedes the scope of d-1778-artifact-tip, whose pin is kept.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R1 misses scoped instances and never says what a missing key means

R1 now computes over every tester/devops instance of Exit.gates (scoped included); R2 reads a missing entry as unknown.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R1's unknown-reason exception list does not match what gate_blockers raises or swallows

R1 names _refuse_on_blockers' set plus TestPlanInstanceError; an unparseable journal reads as no outcome (holds the gate), unchanged in holds.py.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: R3's board Needs-you listing is undeliverable: the board never sees a ledger read

R3 drops the Needs-you claim: gate-held is a once-only driver report with a kanban phrase; the board lanes the PR by label as today.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: R7/R8 under stealth: the ops workspace is not stealth

R12/R13: --stealth on both commands and stage 1 passes --stealth and --acts-for to isolation up.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R7 under quiet: exclusions must read every feature root, paths relative to the git toplevel

R7 and the Design read every features/*/FRAGMENTS_DIR and the run's journal candidates at the pin, paths relative to the artifact checkout's toplevel.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: R7/R8: the pin is recorded after stage 1 reads exclusions; four head_entry_ids callers left out

R7: the pin is recorded first in stage 1; one exclusions() helper serves head_walks, head_entry_ids, head_manual_ticks and _excluded and raises every R8 refusal; GateState gains the accessors.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: R8's named remedy (redo stage 1) cannot run once the PR merged

R8: --artifact-pin <sha> records a pin after merge, host state only, with ancestry and no-later-stage-entry checks.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: R7: pinning the local quiet worktree HEAD can miss evidence pushed from another host

R7: fetch and fast-forward the artifact branch before recording; refuse on unpushed local commits or a failed fast-forward.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: R9: a crash between stage 3's push and its mark leaves the run refused forever

R9: when the recorded push is HEAD and HEAD contains origin/<default>, stage 3 completes without a rebase.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: R6: _existing_pass messages say 'predates the refresh', false for a hand label

R6 rewords the lines (label on the PR, stage 6 not recorded here) and states exit 1.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: R4 misdescribes how the batch route reports a failed read and omits two callers

R4 lists each caller's effect: once per batch, once per repo, the close-out read, release status's owed rows; the Verification row covers the close-out read.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: Design shape names the wrong copy site and marks triage_drive_loose unchanged

Design and shape name wave_driver_snapshot._ledgers and triage_drive_loose.loose_ledgers, the GateState change and holds.py's exit_ parameter.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: Explainer pages that describe the rows-only pass are not updated

Docs section names every covering page.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: R1 copies every journal and re-folds the exit per instance on every ledger read

gated_rows_at(blockers=True) only from the driver's two reads; journal candidates only; one exit fold passed to gate_blockers.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: run() can still traceback after _say_done, in held_after_last_devops

Same class as #1777 and cheap: R10 now also covers held_after_last_devops.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-11-30T23:32:03+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: Under quiet the ops workspace's artifact root is the ops branch's feature, not the run's

Brought into scope by the operator's decision d-1778-build-support: R13 makes the ops workspace act for the feature.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-30T23:32:06+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  board-tester-hint-truthful: none
  devops-dod-unreadable-exits-2: none
  devops-label-rechecked: none
  devops-quiet-head-free: none
  devops-stage3-no-rewrite: none
  driver-gate-pass-shares-blockers: none
  driver-malformed-cursor-refuses: none
  gate-stages-quiet-stealth: none
row_kinds:
  board-tester-hint-truthful: none
  devops-dod-unreadable-exits-2: none
  devops-label-rechecked: none
  devops-quiet-head-free: none
  devops-stage3-no-rewrite: none
  driver-gate-pass-shares-blockers: none
  driver-malformed-cursor-refuses: none
  gate-stages-quiet-stealth: none
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-01-gate-blockers-shared-p2 created=2026-11-30T23:35:48+00:00 -->
### phase-split-2026-12-01-gate-blockers-shared-p2 · decision · ask: DevOps stage fixes at repo placement (R6, R9, R10)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-01-gate-blockers-shared-p3 created=2026-11-30T23:35:52+00:00 -->
### phase-split-2026-12-01-gate-blockers-shared-p3 · decision · ask: quiet/stealth run lookup and acting for the feature (R11-R13, R17)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-01-gate-blockers-shared-p4 created=2026-11-30T23:35:56+00:00 -->
### phase-split-2026-12-01-gate-blockers-shared-p4 · decision · risk-first: the evidence boundary (R7, R8) lands before any publish path runs under quiet/stealth

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-01-gate-blockers-shared-p5 created=2026-11-30T23:36:02+00:00 -->
### phase-split-2026-12-01-gate-blockers-shared-p5 · decision · ask: publishing, stage 3/8, refresh and trust under quiet/stealth (R14-R16)

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-01-gate-blockers-shared-p3 created=2026-11-30T23:36:07+00:00 -->
### tier-2026-12-01-gate-blockers-shared-p3 · decision · hard: changes who may write into a feature's artifact space and what evidence counts inside a gate stage (security boundary every stage caller relies on)

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-01-gate-blockers-shared-p4 created=2026-11-30T23:36:11+00:00 -->
### tier-2026-12-01-gate-blockers-shared-p4 · decision · hard: changes who may write into a feature's artifact space and what evidence counts inside a gate stage (security boundary every stage caller relies on)

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-01-gate-blockers-shared-p5 created=2026-11-30T23:36:16+00:00 -->
### tier-2026-12-01-gate-blockers-shared-p5 · decision · hard: changes who may write into a feature's artifact space and what evidence counts inside a gate stage (security boundary every stage caller relies on)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-01-gate-blockers-shared-p3-1 created=2026-11-30T23:36:46+00:00 -->
### phase-split-2026-12-01-gate-blockers-shared-p3-1 · decision · review-size: quiet/stealth support of the gate stages (R11-R17) is ~1450 lines; lookup and acting-for (p3) and publishing/refresh/trust (p5) are reviewed apart, with the evidence boundary (p4) between them

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-01-gate-blockers-shared-p5-1 created=2026-11-30T23:36:50+00:00 -->
### phase-split-2026-12-01-gate-blockers-shared-p5-1 · decision · review-size: quiet/stealth support of the gate stages (R11-R17) is ~1450 lines; lookup and acting-for (p3) and publishing/refresh/trust (p5) are reviewed apart, with the evidence boundary (p4) between them

<!-- fr:journal kind=decision scope=spec id=d-devcontainer-build created=2026-12-01T10:53:13+00:00 decided_by=operator -->
### d-devcontainer-build · decision · Quiet/stealth gate stages also run in devcontainer mode, built in this batch (R13a)

<!-- fr:journal kind=decision scope=spec id=d-stealth-devcontainer-refuse created=2026-12-01T11:34:58+00:00 decided_by=operator -->
### d-stealth-devcontainer-refuse · decision · Stealth gate workspaces are never devcontainers in this batch; a follow-up covers stealth in a devcontainer
