<!-- fr:journal-schema=5 -->
# Journal: 2026-12-01-restart-fresh-sessions

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-01T18:33:36+00:00 input=true -->
### operator-brief · discovery · Batch restart-fresh-sessions brief (super-fr#1843, #1857)

/fr-goal batch restart-fresh-sessions — derio-net/super-fr, 2 issues, ONE pull request.
Batch title: Driver: restart spares fresh sessions; operator entries that close an issue are admitted.
super-fr#1843 — triage: the post-merge restart restarts sessions the same pass just started, losing their
names and duplicating a close-out. wave_driver_execute.py runs restart_idle() with no exclude after starting
close-outs and dispatches in the same pass; a just-started session reads idle, is restarted nameless, the
driver loses it and starts a second close-out (#1839/#1841). Expected: exclude every item the pass started
plus sessions younger than a grace; a restarted session keeps its name or the restart reports the name it
could not restore; before a second close-out, adopt an open PR on the earlier close-out's branch.
super-fr#1857 — triage: an operator queue entry for a PR that closes an issue is never admitted.
operator_entries.py looks the entry up only in top-level facts.prs; a PR that closes an issue is filed under
facts.issues[].prs, so it is refused as never read and holds the wave drain (#1846, #1859). Expected: one
accessor every reader uses, a test pinning such an entry. Also: collect's "prs ... limit 200" warning is
about all-state history, not open PRs.
Delivery: branch feat/batch-restart-fresh-sessions; draft PR with "Closes derio-net/super-fr#1843" and
"Closes derio-net/super-fr#1857"; no member issue as a phase tracking_issue; no fr pr settle loop (the wave
driver owns mergeability and CI); never add approved-fr.

<!-- fr:journal kind=decision scope=spec id=q1-fresh-guard created=2026-12-01T18:33:36+00:00 decided_by=operator -->
### q1-fresh-guard · decision · Fresh guard: driver state + engine process age

Operator chose: the driver passes exclude = handles of every session its state records as started within the grace (dispatch, closeout, collected marker, fresh conflict, replacement), AND the herdr engine skips claude processes younger than the grace. Spec R1, R3.

<!-- fr:journal kind=decision scope=spec id=q2-grace created=2026-12-01T18:33:36+00:00 decided_by=operator -->
### q2-grace · decision · Grace is 10 minutes

Operator chose 10 minutes, one shared constant. Spec R2.

<!-- fr:journal kind=decision scope=spec id=q3-duplicate-closeout created=2026-12-01T18:33:36+00:00 decided_by=operator -->
### q3-duplicate-closeout · decision · Adopt an abandoned close-out's open PR, flag a late one

Operator chose: before starting a new close-out, reopen a closed PR-less marker whose branch has an open PR; a PR appearing later on such a branch while another close-out covers the batches is a Need. Spec R7-R9.

<!-- fr:journal kind=decision scope=spec id=q4-tripwire created=2026-12-01T18:33:36+00:00 decided_by=operator -->
### q4-tripwire · decision · Tripwire keeps PR lookups on the Facts accessor

Operator chose a tripwire over raw facts.prs reads in fr/triage with a reasoned allowlist. Spec R12.

<!-- fr:journal kind=decision scope=spec id=q5-pr-warning created=2026-12-01T18:33:36+00:00 decided_by=operator -->
### q5-pr-warning · decision · Reword the PR-history truncation warning

Operator chose to keep the warning and name the all-state history list; no facts shape change. Spec R13.

<!-- fr:journal kind=decision scope=spec id=q6-verification created=2026-12-01T18:33:36+00:00 decided_by=operator -->
### q6-verification · decision · Verification: CI unit tests, no gate

Operator chose strategy none, every row proven by CI unit tests, no Test Plan row and no post-merge gate.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-01T18:33:36+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · restart and adoption paths must fail closed and report, never restart or start twice silently

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-01T18:42:08+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · FRESH_SESSION_GRACE in fr_dispatch.protocols cannot be imported by fr.triage

fr imports no fr_dispatch outside three find_spec-guarded command modules (tests/unit/test_import_direction.py:39,60) and the driver modules may not at all (tests/unit/test_triage_driver_layering.py:22). Put the constant in a non-triage fr module fr_herdr already can import.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-01T18:42:08+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R1's every-session-this-pass guarantee fails when the pass outlasts the grace

Events are stamped before launch; post_merge + queue + dispatches can exceed 10 minutes. Use cutoff = min(now - grace, pass_start).

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-01T18:42:08+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · A recovery replacement's new session is target_pane, not pane

model.py ReplacementEvent target_pane is the fresh pane of a --recover replacement; exclude target_pane when set.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-01T18:42:08+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Wrong names and Design shape omissions

_post_merge not _run_post_merge; Snapshot is batch_drive.py's; CLI is restart-idle; actions run in _act; missing ActionKind, Need labels in views/kanban, _LIVE_READ_ACTIONS, docs/herdr-control-sessions.md; no override for the fresh skip.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-01T18:42:08+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R11/R12 reader inventory incomplete

batch.py:318, components.py:765/781, origins.py:777, probe.py:74, render.py:1470, check.py:372/565, wave_driver_reads.py:398 unclassified.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-01T18:42:08+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · R10 accessor misses judged/gated PRs, state-agnostic unstated; tripwire misses issue-only lookups

Include judged_prs and gated_prs or say why; state the precedence and that callers filter state; widen the AST rule to issues iteration.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-01T18:42:08+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Code added to modules at their line caps with no overflow home

wave_driver_queue 984/1000, wave_driver_execute 955/1000, batch_drive 1863/1900.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-01T18:42:08+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · Adopted marker stays closeout-unrecorded with nobody told; revived PR unnoticed when no start is planned

Name the verb in the action line; adopt without waiting for a planned start.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-01T18:42:08+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · A systematic age-unreadable skip silently disables restarts

Carry and print an age-unreadable count.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-12-01T18:42:08+00:00 -->
### spec-review-1 · review · independent spec review: 9 findings

fr-spec-reviewer checked q1-q6 and the operator brief against R1-R13, every named file/function against the code, requirements vs design, import direction, layering caps, module budgets, and persisted shapes (none change: Facts gains methods, Snapshot is in-memory, a reopened marker uses the existing closed field, RestartSummary gets defaulted fields). Findings raised: s1-s9, all in scope; all fixed in the spec.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-01T18:42:08+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · restart exclusion depends on pass timing and herdr/ps fakes; tests must cover long passes and recovery replacements

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-01T18:42:08+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: FRESH_SESSION_GRACE in fr_dispatch.protocols cannot be imported by fr.triage

R2/Design A: FRESH_SESSION_GRACE lives in new fr/session_age.py (non-triage); fr_herdr reads it as it already imports fr.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-01T18:42:08+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R1's every-session-this-pass guarantee fails when the pass outlasts the grace

R1/Design A: cutoff = min(pass_started, now - grace); the driver records pass_started.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-01T18:42:08+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: A recovery replacement's new session is target_pane, not pane

R1: a replacement event's target_pane when set, else pane.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-01T18:42:08+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Wrong names and Design shape omissions

Names corrected; Design D names ActionKind, _LIVE_READ_ACTIONS, views/kanban labels, _act; Design G and the shape add docs/herdr-control-sessions.md; R3 adds restart-idle --grace (0 turns the check off).

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-01T18:42:08+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R11/R12 reader inventory incomplete

Design E lists every reader as switched or allowlisted with reason.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-01T18:42:08+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: R10 accessor misses judged/gated PRs, state-agnostic unstated; tripwire misses issue-only lookups

R10 includes judged_prs and gated_prs, states order, first copy wins, every state (callers filter); R12 also forbids .prs on a name bound by iterating facts.issues.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-01T18:42:08+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Code added to modules at their line caps with no overflow home

New leaf modules fresh_sessions.py and closeout_revive.py take the logic; batch_drive and wave_driver_execute gain a call and a few lines.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-01T18:42:08+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: Adopted marker stays closeout-unrecorded with nobody told; revived PR unnoticed when no start is planned

R8 adopts any revived marker with no conflicting open/merged marker, independent of a planned start, suppresses the repo's start that pass, and names fr triage batch closeout --branch <b> --yes.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-01T18:42:08+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: A systematic age-unreadable skip silently disables restarts

R4/R5: RestartSummary.age_unreadable, said once per process by the driver.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-01T18:42:11+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  closeout-adopts-late-pr: none
  herdr-restart-skips-young-process: none
  operator-entry-closing-issue-admitted: none
  pr-history-warning-wording: none
  restart-reports-lost-name: none
  restart-spares-fresh-sessions: none
row_kinds:
  closeout-adopts-late-pr: none
  herdr-restart-skips-young-process: none
  operator-entry-closing-issue-admitted: none
  pr-history-warning-wording: none
  restart-reports-lost-name: none
  restart-spares-fresh-sessions: none
run_gate: none
run_kind: none
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-01-restart-fresh-sessions-p2 created=2026-12-01T18:44:42+00:00 -->
### phase-split-2026-12-01-restart-fresh-sessions-p2 · decision · ask: #1857 (collected-PR accessor, operator entries that close an issue, PR-history warning) is its own issue, independently reviewable from #1843
