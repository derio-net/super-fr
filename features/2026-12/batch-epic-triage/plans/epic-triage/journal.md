<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-epic-triage--epic-triage

<!-- fr:journal kind=decision scope=plan id=p1-product-checkpoint created=2026-12-20T16:20:27+00:00 phase=1 -->
### p1-product-checkpoint · decision · Exact paths for the parent-owned product checkpoint (phase 1)

Select these product-worktree paths only. The quiet step record is separate. The previously committed docs/epics.md relationship section and quiet change fragment are not part of this checkpoint.

```
.hermes/skills/fr/fr-triage/SKILL.md
.opencode/skills/fr-triage/SKILL.md
docs/explainers/fr-triage.md
docs/explainers/fr-wave-driver.md
packages/fr/src/fr/commands/triage_cmd.py
packages/fr/src/fr/epic/index.py
packages/fr/src/fr/ghclient.py
packages/fr/src/fr/issue_relations.py
packages/fr/src/fr/real_ghclient.py
packages/fr/src/fr/real_ghrestclient.py
packages/fr/src/fr/triage/check.py
packages/fr/src/fr/triage/collect.py
packages/fr/src/fr/triage/collect_epics.py
packages/fr/src/fr/triage/epics.py
packages/fr/src/fr/triage/kanban.py
packages/fr/src/fr/triage/kanban_render.py
packages/fr/src/fr/triage/model.py
packages/fr/src/fr/triage/privacy.py
packages/fr/src/fr/triage/render.py
packages/fr/src/fr/triage/stage.py
packages/fr/src/fr/triage/views.py
plugins/super-fr/skills/fr-triage/SKILL.md
tests/scenarios/epics.sh
tests/scenarios/fixtures/epics/triage.py
tests/unit/test_queue_requests.py
tests/unit/test_real_ghclient.py
tests/unit/test_real_ghrestclient.py
tests/unit/test_triage_batch_conflict.py
tests/unit/test_triage_batch_drive_cmd.py
tests/unit/test_triage_batch_list.py
tests/unit/test_triage_batch_model.py
tests/unit/test_triage_batch_verbs.py
tests/unit/test_triage_batch_waves.py
tests/unit/test_triage_eject_owed.py
tests/unit/test_triage_epics.py
tests/unit/test_triage_exports.py
tests/unit/test_triage_judgements_schema16.py
tests/unit/test_triage_model.py
tests/unit/test_triage_queue_schema17.py
tests/unit/test_triage_replacement_events.py
tests/unit/test_wave_queue_smoke.py
tests/unit/triage_fixtures.py
```

<!-- fr:journal kind=discovery scope=plan id=p1-epic-triage-evidence created=2026-12-20T16:20:27+00:00 phase=1 -->
### p1-epic-triage-evidence · discovery · Offline epic relationships and reopened-parent evidence for the acceptance rows (phase 1)

`epic-triage`: `tests/unit/test_triage_epics.py` covers schema 25 and 26, legacy and current judgements and queue history, author trust (including valid text admission without index authority), partial refresh in both directions, conflicting/unknown states and privacy. `test_ranked_groups_share_membership_and_open_batch_warnings` exercises native extras, unavailable vs known empty groups, placement and Next up, multiple open needs, closed needs, earlier waves, explicit after and cancelled batches in both board consumers. `tests/unit/test_real_ghclient.py::test_graphql_list_has_bounded_native_hints_and_preserves_issues_on_failure` and `tests/unit/test_real_ghrestclient.py::test_rest_list_projects_native_hints_without_detail_reads` exercise bulk adapter boundaries.

`triage-reopened-parent`: `tests/unit/test_triage_epics.py::test_reopened_parent_keeps_both_history_windows_and_active_pr` uses 200 and 1,000 as real limits; the parent stays unsettled with three open children in both windows, PR #1195 is retained in the larger window, and a concurrent open PR wins while a failed native read with a positive hint still prevents false settlement.

Installed candidate entrypoint for both rows: `tests/scenarios/epics.sh` now calls `tests/scenarios/fixtures/epics/triage.py` under the candidate interpreter. The scenario invokes the CLI's collect, text and JSON check, backlog and Batches commands against an offline forge. It asserts the two actual PR windows and the same parent stage, the native extra, unavailable and empty groups, and warnings before and after explicit coverage. The fixture itself passed using the workspace interpreter; the installed candidate run, acceptance amendments and browser inspection are parent-owned and are not claimed here.

<!-- fr:journal kind=discovery scope=plan id=p1-offline-epic-board created=2026-12-20T16:20:27+00:00 phase=1 -->
### p1-offline-epic-board · discovery · Host-visible HTML for the parent to inspect (phase 1)

Open the following host paths from the successful offline fixture run. In Issues, expand Ranked features to see Payment children with `payments#1193`, Unavailable group with `epic not collected`, and Known empty group with `0 open`. On Batches, expand the Dependent card to see the uncovered open prerequisite; its counterpart under `covered/batches.html` no longer warns. The larger history window still shows the reopened parent in backlog.

- `/Users/idermitzakis/.cache/fr/worktrees/super-fr/feat__batch-epic-triage/.venv-container/epic-triage-preview.SttMAi/render/1000/issues.html`
- `/Users/idermitzakis/.cache/fr/worktrees/super-fr/feat__batch-epic-triage/.venv-container/epic-triage-preview.SttMAi/render/1000/backlog.html`
- `/Users/idermitzakis/.cache/fr/worktrees/super-fr/feat__batch-epic-triage/.venv-container/epic-triage-preview.SttMAi/render/1000/batches.html`
- `/Users/idermitzakis/.cache/fr/worktrees/super-fr/feat__batch-epic-triage/.venv-container/epic-triage-preview.SttMAi/render/covered/batches.html`

Reproduce from the workspace with `uv run fr isolation exec --branch feat/batch-epic-triage -- sh -c 'preview=$(mktemp -d .venv-container/epic-triage-preview.XXXXXX) && uv run python tests/scenarios/fixtures/epics/triage.py "$preview/render"'`. The fixture blocks Git transports and uses a separate directory and host identity.

<!-- fr:journal kind=discovery scope=plan id=p1-advisory-test-logs created=2026-12-20T16:20:27+00:00 phase=1 -->
### p1-advisory-test-logs · discovery · Focused developer checks only; CI remains suite evidence (phase 1)

The focused set passed: 994 tests, including the schema, forge, privacy, rendering and skill-mirror regressions. The final REST/native edge-case rerun passed: 150 tests. Both ran inside `uv run fr isolation exec --branch feat/batch-epic-triage --`.

Host-visible logs in `/Users/idermitzakis/.cache/fr/worktrees/super-fr/feat__batch-epic-triage/.venv-container/epic-triage-preview.SttMAi/`: `phase-1-focused.log`, `phase-1-rest-final.log` and `phase-1-fast-final.log`. The final `uv run pytest --fr-scope origin/main --fr-scope-budget 120 --fr-scope-deadline 240 --fr-ended -n 2 -q --no-cov` run exited 0: 883 passed, 21 skipped at the advisory deadline. This is not `evidence.tests`; CI remains suite evidence.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-20T16:20:27+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

Preserved the existing engine writer and removed stale version pins from its callers; the historical queue hop remains bounded to stamps below 17.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-20T16:20:27+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

Kept adapter hints separate from the exhaustive native port and put both refresh directions through one qualified reconciliation pass.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-20T16:20:27+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

Applied the exception to derived issue stage only; retained the actual PR records and the existing diagnostic command's exit behavior.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-20T16:20:27+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

Shared native membership and batch-order advice across checks and board consumers, without changing scheduling or readiness.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-20T16:20:27+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

Reused the installed epics scenario, the existing mirror generators and the repo's advisory tier; no separate harness or verification protocol was needed.

<!-- fr:journal kind=discovery scope=plan id=first-phase-receipt created=2026-12-20T16:43:16+00:00 phase=1 -->
### first-phase-receipt · discovery · EpicPhaseReview returned five findings without a fenced block (phase 1)

The native review at 4a0309d5517ca5513e7851b5931e90718c471916 returned plain lines. Preserve each original identifier and scope below, without claiming a parsed block. The independent re-review has its own receipt.

<!-- fr:journal kind=finding scope=plan id=first-view-trust created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### first-view-trust · finding [open] (reviewer: in scope) · EpicPhaseReview p1-r1 — judged closed parents lose trusted indexes (phase 1)

The open association window can exclude individually viewed parents, suppressing warnings.

<!-- fr:journal kind=finding scope=plan id=first-unread-child created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### first-unread-child · finding [open] (reviewer: in scope) · EpicPhaseReview p1-r2 — individual child failure can prove closure (phase 1)

Successful repository refresh does not imply a successful judged issue read.

<!-- fr:journal kind=finding scope=plan id=first-link-conflict created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### first-link-conflict · finding [open] (reviewer: in scope) · EpicPhaseReview p1-r3 — contradictory fresh backlinks discard open children (phase 1)

A new contradiction differs from evidence displacing a stale edge.

<!-- fr:journal kind=finding scope=plan id=first-actionable created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### first-actionable · finding [open] (reviewer: in scope) · EpicPhaseReview p1-r4 — Next up misses a reopened carried child (phase 1)

The native count and eligibility used different issue states.

<!-- fr:journal kind=finding scope=plan id=first-zero created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### first-zero · finding [open] (reviewer: in scope) · EpicPhaseReview p1-r5 — legacy zero judgement aborts collection (phase 1)

Recording a failed read as a native identity must not change the existing unreachable classification.

<!-- fr:journal kind=finding scope=plan id=board-legacy-keys created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### board-legacy-keys · finding [open] (reviewer: in scope) · Independent board review — manual keys alias or abort order advice (phase 1)

Legacy #0 and #011 must not cover an indexed #11 or prevent rendering. Reject noncanonical epic keys.

<!-- fr:journal kind=finding scope=plan id=board-unknown created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### board-unknown · finding [open] (reviewer: in scope) · Independent board review — unknown child state looks closed (phase 1)

A complete list with an unknown child looked like a list of closed children.

<!-- fr:journal kind=finding scope=plan id=invalid-index created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### invalid-index · finding [open] (reviewer: in scope) · Independent transport and board reviews — collected indexes must remain readable (phase 1)

A hidden slug in stored data or a 4400-digit issue reference could escape the validation consumers rely on.

<!-- fr:journal kind=finding scope=plan id=bounded-hints created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### bounded-hints · finding [open] (reviewer: in scope) · Independent transport review — sparse and past-limit records lose hints (phase 1)

A null count dropped unrelated GraphQL nodes. Judged issues after the issue limit lacked hints even when open.

<!-- fr:journal kind=finding scope=plan id=current-state created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### current-state · finding [open] (reviewer: in scope) · Independent transport and partial reviews — contradictory parent and child observations (phase 1)

Absent state was read as closed. A detail read, another fresh owner or a nested parent could supply contradictory state. Duplicate children were order-sensitive.

<!-- fr:journal kind=finding scope=plan id=active-history created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### active-history · finding [open] (reviewer: in scope) · Independent partial review — later reactivation loses an active cross-repo PR (phase 1)

The separately collected open link was discarded while a historical merge was still current.

<!-- fr:journal kind=finding scope=plan id=p1b-r1 created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### p1b-r1 · finding [open] (reviewer: in scope) · Reopening via ancestor updates the relationship but not the carried Issue (phase 1)

EpicCorrectedReview: A carried closed parent stays settled despite open children.

<!-- fr:journal kind=finding scope=plan id=p1b-r2 created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### p1b-r2 · finding [open] (reviewer: in scope) · Ranked parent views lose count and parent hints (phase 1)

EpicCorrectedReview: A conflicting one-child list can falsely count as complete.

<!-- fr:journal kind=finding scope=plan id=p1b-r3 created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### p1b-r3 · finding [open] (reviewer: in scope) · Closed individual GitHub views lose reparenting evidence (phase 1)

EpicCorrectedReview: A closed child can change parents in the same refresh.

<!-- fr:journal kind=finding scope=plan id=p1b-r4 created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### p1b-r4 · finding [open] (reviewer: in scope) · Freshly viewed parent can retain a stale trusted index (phase 1)

EpicCorrectedReview: New judgements can revive outdated order warnings from a carried repository.

<!-- fr:journal kind=finding scope=plan id=p1b-r5 created=2026-12-20T16:43:16+00:00 phase=1 state=open review_scope=in -->
### p1b-r5 · finding [open] (reviewer: in scope) · Independently observed open prerequisites omitted from warnings (phase 1)

EpicCorrectedReview: Parent records outside the issue list have states even if the native child list of the index owner is unreadable.

<!-- fr:journal kind=review scope=plan id=epic-phase-review created=2026-12-20T16:43:16+00:00 phase=1 -->
### epic-phase-review · review · Native phase review and independent partial-refresh replays (phase 1)

EpicPhaseReview raised p1-r1 through p1-r5 at 4a0309d5 (original plain return preserved separately). External board and transport probes also raised the cases above. EpicCorrectedReview independently reviewed 37cbc156, returning p1b-r1 through p1b-r5. All five have focused regressions. None of the warnings changes scheduling.

<!-- fr:journal kind=finding scope=plan id=first-view-trust-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=first-view-trust -->
### first-view-trust-resolved · finding [fixed] · resolves first-view-trust: EpicPhaseReview p1-r1 — judged closed parents lose trusted indexes (phase 1)

Individually viewed index candidates use the bounded author association read if the login and bulk answer do not establish trust. Covered both open and closed windows.

<!-- fr:journal kind=finding scope=plan id=first-unread-child-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=first-unread-child -->
### first-unread-child-resolved · finding [fixed] · resolves first-unread-child: EpicPhaseReview p1-r2 — individual child failure can prove closure (phase 1)

Pass failed qualified reads into reconciliation. Tests assert neither an all-closed diagnosis nor a settled stage.

<!-- fr:journal kind=finding scope=plan id=first-link-conflict-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=first-link-conflict -->
### first-link-conflict-resolved · finding [fixed] · resolves first-link-conflict: EpicPhaseReview p1-r3 — contradictory fresh backlinks discard open children (phase 1)

Keep disputed fresh positives incomplete and drop displaced carried edges. Covered null backlinks, competing owners and reparenting.

<!-- fr:journal kind=finding scope=plan id=first-actionable-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=first-actionable -->
### first-actionable-resolved · finding [fixed] · resolves first-actionable: EpicPhaseReview p1-r4 — Next up misses a reopened carried child (phase 1)

Use fresh membership state for Next up, applying all set-apart filters to reopened issues. The owed-child control stays out.

<!-- fr:journal kind=finding scope=plan id=first-zero-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=first-zero -->
### first-zero-resolved · finding [fixed] · resolves first-zero: EpicPhaseReview p1-r5 — legacy zero judgement aborts collection (phase 1)

Keep unreachable history without constructing a zero native identity. Schema 17 collection control exercises this alongside an unread real child.

<!-- fr:journal kind=finding scope=plan id=board-legacy-keys-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=board-legacy-keys -->
### board-legacy-keys-resolved · finding [fixed] · resolves board-legacy-keys: Independent board review — manual keys alias or abort order advice (phase 1)

Resolve only canonical qualified identities. Both backlog and batch views warn on the uncovered real prerequisite with old zero or padded manual keys.

<!-- fr:journal kind=finding scope=plan id=board-unknown-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=board-unknown -->
### board-unknown-resolved · finding [fixed] · resolves board-unknown: Independent board review — unknown child state looks closed (phase 1)

Count unknown separately while retaining known membership. Inspected Chrome rendering of the offline Issues table with all four group states.

<!-- fr:journal kind=finding scope=plan id=invalid-index-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=invalid-index -->
### invalid-index-resolved · finding [fixed] · resolves invalid-index: Independent transport and board reviews — collected indexes must remain readable (phase 1)

Decoded indexes validate slugs and integer conversion before storage or reuse. A malformed index does not discard native evidence.

<!-- fr:journal kind=finding scope=plan id=bounded-hints-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=bounded-hints -->
### bounded-hints-resolved · finding [fixed] · resolves bounded-hints: Independent transport review — sparse and past-limit records lose hints (phase 1)

Read independent hints per node, retaining counts and backlinks separately; viewed open issues request count hints, not unbounded child lists. Both adapters passed the 203-issue, 101-child control in six requests each.

<!-- fr:journal kind=finding scope=plan id=current-state-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=current-state -->
### current-state-resolved · finding [fixed] · resolves current-state: Independent transport and partial reviews — contradictory parent and child observations (phase 1)

Compare parent state on the same detailed read, fold fresh observations by identity with positive open evidence taking precedence, and mark conflicts and duplicates incomplete. Both adapters and 33 partial-refresh controls passed.

<!-- fr:journal kind=finding scope=plan id=active-history-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=active-history -->
### active-history-resolved · finding [fixed] · resolves active-history: Independent partial review — later reactivation loses an active cross-repo PR (phase 1)

Retain active links for completed parents too. Tested reopening with the active PR repository carried and with ordinary merged precedence unchanged.

<!-- fr:journal kind=finding scope=plan id=p1b-r1-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=p1b-r1 -->
### p1b-r1-resolved · finding [fixed] · resolves p1b-r1: Reopening via ancestor updates the relationship but not the carried Issue (phase 1)

Synchronize definitive parent state when attaching native data; clear stale closed_at. A carried closed parent with an old merge reopens into rendered backlog and leaves settled when only the ancestor is refreshed.

<!-- fr:journal kind=finding scope=plan id=p1b-r2-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=p1b-r2 -->
### p1b-r2-resolved · finding [fixed] · resolves p1b-r2: Ranked parent views lose count and parent hints (phase 1)

Ingest all bounded views before details, following only in-scope native ancestors once each. The two-versus-one control stays incomplete and the closed grandparent is reported.

<!-- fr:journal kind=finding scope=plan id=p1b-r3-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=p1b-r3 -->
### p1b-r3-resolved · finding [fixed] · resolves p1b-r3: Closed individual GitHub views lose reparenting evidence (phase 1)

GraphQL hints cover closed issues too. A changed parent in a closed view invalidates and removes the old edge; no completion claim in either group.

<!-- fr:journal kind=finding scope=plan id=p1b-r4-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=p1b-r4 -->
### p1b-r4-resolved · finding [fixed] · resolves p1b-r4: Freshly viewed parent can retain a stale trusted index (phase 1)

Fresh views replace carried indexes even when missing or unreadable. Use the carried configuration during intake; removed, malformed and untrusted controls all lose previous warnings.

<!-- fr:journal kind=finding scope=plan id=p1b-r5-resolved created=2026-12-20T16:43:16+00:00 phase=1 state=fixed resolves=p1b-r5 -->
### p1b-r5-resolved · finding [fixed] · resolves p1b-r5: Independently observed open prerequisites omitted from warnings (phase 1)

Include separately observed visible parents in the qualified state fold for warnings. An open unbatched prerequisite known only that way still warns.
