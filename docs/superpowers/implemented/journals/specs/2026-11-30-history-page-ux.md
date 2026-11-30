<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-history-page-ux

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-11-30T09:43:42+00:00 input=true -->
### brief · discovery · Operator brief (verbatim)

Currently history.html has a lot of data but it's hard to navigate, we should improve the UX a bit. Past waves of "what's running..." in batches.html should also move to history.html I think in some form that's easier to digest (opinions?). Another thing I would like to have, is the kanban board of batches.html in history.html, with a time-axis I can drag to see the issues moving through the board and a play button to do it automatically (with configurable time step). This view of the kanban board should show each batch with wall time and the time per wave where available. Another thing, parts that are not being updated by the driver, like the "Found or made?" as well as the section "The 2026-10-02 closing order, and how it went", need to be converted to a historical archive, committed into the repo (if safe) and be removed from the history.html.

<!-- fr:journal kind=decision scope=spec id=d-replay-source created=2026-11-30T10:36:24+00:00 decided_by=operator -->
### d-replay-source · decision · Replay is rebuilt from events, with the dwell ledger's exact columns where it exists

Operator chose option A. Before the ledger's first interval the replay shows Proposed/Waiting, Running, PR open, Closing out, Done (and cancelled), marked "reconstructed"; the Needs-you lanes are not replayed there. Recording gate-label timestamps (option C) is out of scope.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-11-30T10:36:24+00:00 decided_by=operator -->
### d-verification · decision · Verification is candidate only, no tester gate

Operator chose `candidate`: the installed build renders both pages from a fixture state; unit tests cover the span rebuild; the replay's interaction gets a script-load smoke check, no browser test and no post-merge walk.

<!-- fr:journal kind=decision scope=spec id=d-layout-opinions created=2026-11-30T10:36:24+00:00 decided_by=operator -->
### d-layout-opinions · decision · Past waves move from Batches to History as one summary table; snapshots fold into the replay

Proposed to the operator (opinions 1-5) and not objected to: Batches keeps only the open wave's queue report and time; History shows one row per finished wave, expandable to its batches, queue report and time per column; the Snapshot timeline becomes ticks on the replay slider; a sticky nav; the three 2026-10-02 fragments become one frozen archive page under history/archive/, the claude.ai link dropped.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · New section name `waves` collides with MOVED's `waves: backlog`; MOVED cannot rename in-page

high. resolve_manifest checks moved before generated (fragments.py); moved_notes calls page(key) which raises for an unknown key.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · dwell.wave_time takes a Board, which the History command does not have

high. dwell.py wave_time(ledger, board, now); triage_history_cmd builds no board.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · No ## Test Plan although four rows were created and test_plan is on

high. Rows lacked Test Plan lines and a named scenario; R11 unchecked.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · R5 rebuild rules incomplete and without precedence

high. re-dispatch after cancel, abandoned/left-scope/obsolete, waiting vs meets_dependency, PR of earlier dispatches.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · Wall time and wave end only defined for merged/cancelled

medium. abandoned/obsolete/left-scope batches grow to render time and can be 'longest'; counts lack an 'other'.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · JSON escaping text reads as a no-op; DOM writes unspecified; wave typed two ways

medium. Serialiser not named; titles must be written as text.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Slider start and reconstructed shading inconsistent with R5 sources and per-batch exactness

low. Snapshots older than first event fall off; first_seen/truncated ledger spans read as exact.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · §E presents the `/` refusal as new; fragments.load already refuses it

low.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · R11 data move underspecified against export's drift rule

medium. Export never deletes repo files; the state must take the change by import --only.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · claude.ai link exists in five places; privacy check covers links only; FONTS vs self-contained

low.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · Merged rows describing removed behaviour need amendments

medium. triage-history-page, triage-history-pr-summary, batch-wave-time-summary, wave-queue-visible.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · Docs-currency understated: explainer has no History section; CLI help and generated tables change

low.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-11-30T10:45:47+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · Queue scope filter, Board.finished default, dwell note, per-repo between-waves

low.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-11-30T10:45:47+00:00 -->
### spec-review · review · independent spec review: 13 findings, all in scope, all fixed in the spec

Reviewer fr-spec-reviewer verified the cited code; every finding answered by a spec edit (see resolutions).

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: New section name `waves` collides with MOVED's `waves: backlog`; MOVED cannot rename in-page

Table keeps the name finished-waves; MOVED keeps waves: backlog; new resolve_manifest renamed= maps timeline to replay in place with its own note (§D).

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: dwell.wave_time takes a Board, which the History command does not have

wave_time refactored to take a batch id -> wave map; both pages pass one (§B, Design shape).

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: No ## Test Plan although four rows were created and test_plan is on

Added ## Test Plan: one CI line per row, an R11 own-artifacts check, and the candidate line naming tests/scenarios/history-page-ux.sh.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: R5 rebuild rules incomplete and without precedence

R5 now: latest event at or before t wins; §C has the ordered rebuild table incl. abandoned/obsolete/left-scope (approximate), re-dispatch, waiting by meets_dependency, earlier-dispatch PR caveat.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: Wall time and wave end only defined for merged/cancelled

R5a defines end for every terminal stage (approximate where undated); no-end batches never longest; R2 counts merged (incl. partial)/cancelled/other with ≈.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: JSON escaping text reads as a no-op; DOM writes unspecified; wave typed two ways

R9 and §C name the serialiser, the JSON escapes spelled out in words, textContent for values, innerHTML only for server panels; wave always the string key.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Slider start and reconstructed shading inconsistent with R5 sources and per-batch exactness

start = earliest of events, snapshots, ledger intervals (R4); per-span exact flag with ≈ on cards, first_seen/truncated stay inexact (R7, §C).

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: §E presents the `/` refusal as new; fragments.load already refuses it

§E now cites the existing refusal and adds only a pinning test.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: R11 data move underspecified against export's drift rule

§E lists the PR's file changes; Rollout gives the post-merge state import --only in the documented direction; assembly script not committed.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: claude.ai link exists in five places; privacy check covers links only; FONTS vs self-contained

R11 removes the link from every docs/triage copy and uses the third-party-privacy check; archive loads FONTS only, stated.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: Merged rows describing removed behaviour need amendments

§F names the four rows and their rewordings, amended in this feature.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: Docs-currency understated: explainer has no History section; CLI help and generated tables change

§F and the Design shape add the explainer's History section, the Time per wave paragraph, the help text and sync-readme regeneration.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-11-30T10:45:47+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: Queue scope filter, Board.finished default, dwell note, per-repo between-waves

§A/§B: scope_queues shared filter, Board.finished defaulted, dwell.load note shown, newest between-waves report per repo (R1, R3).

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-30T10:45:49+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  batches-unfinished-only: developer
  history-archive-section: developer
  history-board-replay: developer
  history-waves-table: developer
row_kinds:
  batches-unfinished-only: candidate
  history-archive-section: candidate
  history-board-replay: candidate
  history-waves-table: candidate
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-history-page-ux-p2 created=2026-11-30T10:58:52+00:00 -->
### phase-split-2026-11-30-history-page-ux-p2 · decision · ask: the board replay (R4-R10) is its own reviewable ask

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-history-page-ux-p3 created=2026-11-30T10:58:54+00:00 -->
### phase-split-2026-11-30-history-page-ux-p3 · decision · ask: the archive data move (R11) is its own reviewable ask, separate from code

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-history-page-ux-p3-1 created=2026-11-30T10:59:30+00:00 -->
### phase-split-2026-11-30-history-page-ux-p3-1 · decision · tier: the archive move is mechanical data work under docs/triage, dispatched at a cheaper tier than phase 2's code

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-11-30T23:27:13+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: ran

Step: pre-merge — CI: `Board.finished`, the queue and time-per-wave filters, newest between-waves report per repo (R1) (row `batches-unfinished-only`).

Evidence: CI run 46424144926 on PR #1831's merged head baa8bea02 green (lint, typecheck, test shards 1-7, split-check, coverage, validate-artifacts, ci-ok); merged to main as 61734f5d1, verified by fr isolation verify-merge; the R1 tests are in that suite

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-2 created=2026-11-30T23:27:27+00:00 -->
### test-plan-step-2 · discovery · Test Plan step 2: ran

Step: pre-merge — CI: `batch_end` for every terminal stage, `batch_wall`, `wave_rows` counts and `≈`, the refactored `wave_time` unchanged on the Batches page, the ledger-unreadable note (R2, R3, R5a) (row `history-waves-table`).

Evidence: CI run 46424144926 on PR #1831's merged head baa8bea02 green (lint, typecheck, test shards 1-7, split-check, coverage, validate-artifacts, ci-ok); merged to main as 61734f5d1, verified by fr isolation verify-merge; the R2, R3, R5a tests are in that suite

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-3 created=2026-11-30T23:27:30+00:00 -->
### test-plan-step-3 · discovery · Test Plan step 3: ran

Step: pre-merge — CI: every row of the rebuild table, re-dispatch after cancel, waiting on a merged and on an obsolete dependency, ledger overlay with `first_seen` and `truncated`, start spanning snapshots and ledger, snapshot ticks and panels, JSON escaping and byte-identical renders, the script parsed by `node --check` when node is present (R4–R9) (row `history-board-replay`).

Evidence: CI run 46424144926 on PR #1831's merged head baa8bea02 green (lint, typecheck, test shards 1-7, split-check, coverage, validate-artifacts, ci-ok); merged to main as 61734f5d1, verified by fr isolation verify-merge; the R4-R9 tests are in that suite

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-4 created=2026-11-30T23:27:33+00:00 -->
### test-plan-step-4 · discovery · Test Plan step 4: ran

Step: pre-merge — CI: the archive listing and its empty line, a manifest entry naming `archive/…` refused, `renamed` resolving `timeline` to `replay` in place with its note (R10) (row `history-archive-section`).

Evidence: CI run 46424144926 on PR #1831's merged head baa8bea02 green (lint, typecheck, test shards 1-7, split-check, coverage, validate-artifacts, ci-ok); merged to main as 61734f5d1, verified by fr isolation verify-merge; the R10 tests are in that suite

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-5 created=2026-11-30T23:27:37+00:00 -->
### test-plan-step-5 · discovery · Test Plan step 5: ran

Step: pre-merge — CI: this repo's archive page has its frozen-record heading, names no host outside `derio-net` and holds no `claude.ai` link, and no file under `docs/triage/` holds that link (R11) (row `history-archive-section`).

Evidence: CI run 46424144926 on PR #1831's merged head baa8bea02 green (lint, typecheck, test shards 1-7, split-check, coverage, validate-artifacts, ci-ok); merged to main as 61734f5d1, verified by fr isolation verify-merge; the R11 own-artifact checks are in that suite (artifact checks and docs-check green)

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-6 created=2026-11-30T23:27:40+00:00 -->
### test-plan-step-6 · discovery · Test Plan step 6: ran

Step: pre-merge — candidate: `tests/scenarios/history-page-ux.sh`, run by `tests/integration/test_scenarios.py` (rows `batches-unfinished-only`, `history-waves-table`, `history-board-replay`, `history-archive-section`).

Evidence: CI run 46424144926 on PR #1831's merged head baa8bea02 green (lint, typecheck, test shards 1-7, split-check, coverage, validate-artifacts, ci-ok); merged to main as 61734f5d1, verified by fr isolation verify-merge; that run is the full lane, which runs the scenario tier, so tests/scenarios/history-page-ux.sh ran through tests/integration/test_scenarios.py

<!-- fr:journal kind=decision scope=spec id=rollout-state-import created=2026-11-30T23:28:05+00:00 -->
### rollout-state-import · decision · Rollout done: the after-merge triage state import ran

The spec's § Rollout step (a developer step, no gate), `fr triage state import --from docs/triage --repo derio-net/super-fr --only history --only architecture --only authored-src`, was run on 2026-11-30 by the operator's session on the host that runs the derio-net/super-fr driver, after PR #1831 merged as 61734f5d1. Recorded at close-out from the operator's close-out instruction; this session did not re-run it.
