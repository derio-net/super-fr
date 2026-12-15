<!-- fr:journal-schema=5 -->
# Journal: 2026-10-02-wave-driver

<!-- fr:journal kind=discovery scope=spec id=wave-driver-brief created=2026-10-02T17:48:22+00:00 -->
### wave-driver-brief · discovery · Operator brief: make the wave-driving and report-page work fr verbs and skills

Operator, verbatim (2026-10-02): "so, remind me, are these 3 artifacts already created via a super-fr skill or are they adhoc? Also, what about the dispatching? What about the monitoring and merging when PRs are mergeable (green CI and not draft)?" — answered: the triage board is fr triage render output patched by hand; the architecture and defect-origins pages are hand-built HTML; the scheduling (4 in flight, dependencies, wave order, merge when ready and green, close-out launch) is an ad-hoc script. Operator: "good, yes, let's make everything skills and/or fr verbs." Answers to the scoping questions: scope = all three parts (driver, board section, skills for the architecture and defect-origins pages); verb = fr triage batch drive with a loop and --once; close-out started through the runner; waves and dependencies as fields on each batch.

<!-- fr:journal kind=decision scope=spec id=scope-all-three created=2026-10-02T18:54:04+00:00 -->
### scope-all-three · decision · One spec for the driver, the board views and the page skills

Operator: the three parts fit together, so one spec.

<!-- fr:journal kind=decision scope=spec id=verb-drive-loop-once created=2026-10-02T18:54:04+00:00 -->
### verb-drive-loop-once · decision · fr triage batch drive, a loop with --once

Operator chose the foreground loop plus a single-pass --once over a single-pass-only verb or a daemon.

<!-- fr:journal kind=decision scope=spec id=closeout-through-runner created=2026-10-02T18:54:04+00:00 -->
### closeout-through-runner · decision · Close-out starts through the runner

Operator chose a runner work item (unit run, payload kind closeout) over printing the command or running the steps in-process.

<!-- fr:journal kind=decision scope=spec id=waves-as-batch-fields created=2026-10-02T18:54:04+00:00 -->
### waves-as-batch-fields · decision · wave and after are fields on each batch

Operator chose fields on Batch (judgements schema 3) over a separate plan file; the in-flight cap is a drive flag.

<!-- fr:journal kind=decision scope=spec id=post-merge-config created=2026-10-02T18:54:04+00:00 -->
### post-merge-config · decision · The host install is a per-repo post_merge command

Raised by the operator: without install.sh the harnesses on the host run a stale fr. The driver runs a post_merge command from .fr/triage.yaml once per merge, before the close-out.

<!-- fr:journal kind=decision scope=spec id=scope-groups-and-views created=2026-10-02T18:54:04+00:00 -->
### scope-groups-and-views · decision · Comma-separated repo groups; three new board views; nothing removed

Operator asked for a comma-separated repo list as one group, wave tabs with the latest preselected, and a reorganisation around what changed and what to do next. Operator: the same three artifacts, nothing removed, just reordered, plus three new views (Since last report, Needs you now, Next up).

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-10-02T18:58:38+00:00 -->
### spec-review-1 · review · independent spec review: 14 findings (12 in scope, 2 out of scope)

All 7 recorded decisions are honoured. The review checked the spec against the codebase (merge_one, batch dispatch, herdr runner, facts and judgements schemas, closeout.py), against itself, and the acceptance rows. Findings sr-1 to sr-14; every in-scope one is fixed in the spec.

<!-- fr:journal kind=finding scope=spec id=sr-1 created=2026-10-02T18:58:38+00:00 state=open review_scope=in -->
### sr-1 · finding [open] (reviewer: in scope) · The pass reads stale facts; nothing in the design re-collects each pass

derive_batch_stage reads facts.json, written only by collect; the spec never says a pass re-collects (batch.py:163-179, model.py:276-298).

<!-- fr:journal kind=finding scope=spec id=sr-2 created=2026-10-02T18:58:38+00:00 state=open review_scope=in -->
### sr-2 · finding [open] (reviewer: in scope) · merge_one is not blocking-free, and it can push to the PR branch

merge_one blocks in wait_required_checks and pushes an update when behind its base or off its version slot (batch_merge.py:185-236); R4's 'never waits' cannot be met by it. Check vocabulary also differs from facts.

<!-- fr:journal kind=finding scope=spec id=sr-3 created=2026-10-02T18:58:38+00:00 state=open review_scope=in -->
### sr-3 · finding [open] (reviewer: in scope) · 'Existing dispatch/merge path' is inline in Typer commands; per-repo checkouts unspecified

batch dispatch and merge bodies are inline (triage_batch_cmd.py:764-1016); --checkout is one path; R15 groups repos.

<!-- fr:journal kind=finding scope=spec id=sr-4 created=2026-10-02T18:58:38+00:00 state=open review_scope=in -->
### sr-4 · finding [open] (reviewer: in scope) · Where a goal batch's run id for fr pickup comes from is unspecified

Neither Batch nor DispatchEvent stores the run id (model.py:350-358); pickup --run needs it (pickup_cmd.py:59-92).

<!-- fr:journal kind=finding scope=spec id=sr-5 created=2026-10-02T18:58:38+00:00 state=open review_scope=in -->
### sr-5 · finding [open] (reviewer: in scope) · The herdr agent_name and can_dispatch changes are unnecessary

agent_name's removeprefix is a no-op for closeout-<id> and the hash already makes it unique; can_dispatch ignores payload.kind (runner.py:82-88,131); payload.model and checkout still need a source.

<!-- fr:journal kind=finding scope=spec id=sr-6 created=2026-10-02T18:58:38+00:00 state=open review_scope=in -->
### sr-6 · finding [open] (reviewer: in scope) · closed-out contradicts 'stage derivation unchanged'; partial is an unhandled dependency state

Design says derivation is unchanged yet derives closed-out; a merged PR with open members derives partial, which is neither satisfiable nor unsatisfiable (batch.py:43-57,163-179).

<!-- fr:journal kind=finding scope=spec id=sr-7 created=2026-10-02T18:58:38+00:00 state=open review_scope=in -->
### sr-7 · finding [open] (reviewer: in scope) · Definition of 'unplaced' differs between R9/R18 and Design D

R9 flags every open unplaced issue; Design D only those with a kind.

<!-- fr:journal kind=finding scope=spec id=sr-8 created=2026-10-02T18:58:38+00:00 state=open review_scope=in -->
### sr-8 · finding [open] (reviewer: in scope) · post_merge 'once per merge' conflicts with 'no driver state' and has no crash-safe record

A kill between post_merge and the closeout event repeats the command; trust boundary of a host command from .fr/triage.yaml; TriageConfig is extra=forbid (check_config_fresh, batch_dispatch.py:128).

<!-- fr:journal kind=finding scope=spec id=sr-9 created=2026-10-02T18:58:38+00:00 state=open review_scope=in -->
### sr-9 · finding [open] (reviewer: in scope) · Schema rules for judgements schema 3 and the facts schema change for R15 are unspecified

schema_ is Literal[1,2], JUDGEMENTS_SCHEMA is 2, save_batches stamps it (model.py:36-40,437,490); R15 needs a third ScopeKind and facts schema 4 (Facts is extra=forbid).

<!-- fr:journal kind=finding scope=spec id=sr-10 created=2026-10-02T18:58:38+00:00 state=open review_scope=in -->
### sr-10 · finding [open] (reviewer: in scope) · One spec carries three independent deliverables of very different size

The Design spans driver, runner contract, judgement model, origins, architecture, snapshots, tabs, groups and page reordering; delivery order must be fixed in the spec.

<!-- fr:journal kind=finding scope=spec id=sr-11 created=2026-10-02T18:58:38+00:00 state=open review_scope=in -->
### sr-11 · finding [open] (reviewer: in scope) · Requirements without Test Plan coverage

R2's --yes gate, R13, R12's gutter and theme variant, R18's six kinds, R17's retention and corrupt snapshot, R20's orderings, the clock seam and the exit-code vocabulary.

<!-- fr:journal kind=finding scope=spec id=sr-12 created=2026-10-02T18:58:38+00:00 state=open review_scope=in -->
### sr-12 · finding [open] (reviewer: in scope) · Archive-PR lookup and the close-out's end are left to guess

Real heads are chore/archive-<plan>, chore/closeout-<run-id>, chore/closeout-<branch-slug> (closeout.py:169-178); 'naming the batch' matches only the last.

<!-- fr:journal kind=finding scope=spec id=sr-13 created=2026-10-02T18:58:38+00:00 state=open review_scope=out -->
### sr-13 · finding [open] (reviewer: out of scope) · The herdr runner dispatches only inside a herdr session; the loop inherits this

preflight needs HERDR_ENV=1 and HERDR_WORKSPACE_ID (runner.py:106-116); pre-existing.

<!-- fr:journal kind=finding scope=spec id=sr-14 created=2026-10-02T18:58:38+00:00 state=open review_scope=out -->
### sr-14 · finding [open] (reviewer: out of scope) · Verified-correct claims: soft point, single-repo --repo today, no schema clash

triage_batch_cmd.py is the _SOFT_POINTS entry; --repo takes one OWNER/REPO (triage_cmd.py:67-90); git and process starts belong to seam/command modules.

<!-- fr:journal kind=finding scope=spec id=sr-1-resolved created=2026-10-02T18:58:38+00:00 state=fixed resolves=sr-1 -->
### sr-1-resolved · finding [fixed] · resolves sr-1: The pass reads stale facts; nothing in the design re-collects each pass

Fixed in the spec (revision committed after the review).

<!-- fr:journal kind=finding scope=spec id=sr-2-resolved created=2026-10-02T18:58:38+00:00 state=fixed resolves=sr-2 -->
### sr-2-resolved · finding [fixed] · resolves sr-2: merge_one is not blocking-free, and it can push to the PR branch

Fixed in the spec (revision committed after the review).

<!-- fr:journal kind=finding scope=spec id=sr-3-resolved created=2026-10-02T18:58:38+00:00 state=fixed resolves=sr-3 -->
### sr-3-resolved · finding [fixed] · resolves sr-3: 'Existing dispatch/merge path' is inline in Typer commands; per-repo checkouts unspecified

Fixed in the spec (revision committed after the review).

<!-- fr:journal kind=finding scope=spec id=sr-4-resolved created=2026-10-02T18:58:38+00:00 state=fixed resolves=sr-4 -->
### sr-4-resolved · finding [fixed] · resolves sr-4: Where a goal batch's run id for fr pickup comes from is unspecified

Fixed in the spec (revision committed after the review).

<!-- fr:journal kind=finding scope=spec id=sr-5-resolved created=2026-10-02T18:58:38+00:00 state=fixed resolves=sr-5 -->
### sr-5-resolved · finding [fixed] · resolves sr-5: The herdr agent_name and can_dispatch changes are unnecessary

Fixed in the spec (revision committed after the review).

<!-- fr:journal kind=finding scope=spec id=sr-6-resolved created=2026-10-02T18:58:38+00:00 state=fixed resolves=sr-6 -->
### sr-6-resolved · finding [fixed] · resolves sr-6: closed-out contradicts 'stage derivation unchanged'; partial is an unhandled dependency state

Fixed in the spec (revision committed after the review).

<!-- fr:journal kind=finding scope=spec id=sr-7-resolved created=2026-10-02T18:58:38+00:00 state=fixed resolves=sr-7 -->
### sr-7-resolved · finding [fixed] · resolves sr-7: Definition of 'unplaced' differs between R9/R18 and Design D

Fixed in the spec (revision committed after the review).

<!-- fr:journal kind=finding scope=spec id=sr-8-resolved created=2026-10-02T18:58:38+00:00 state=fixed resolves=sr-8 -->
### sr-8-resolved · finding [fixed] · resolves sr-8: post_merge 'once per merge' conflicts with 'no driver state' and has no crash-safe record

Fixed in the spec (revision committed after the review).

<!-- fr:journal kind=finding scope=spec id=sr-9-resolved created=2026-10-02T18:58:38+00:00 state=fixed resolves=sr-9 -->
### sr-9-resolved · finding [fixed] · resolves sr-9: Schema rules for judgements schema 3 and the facts schema change for R15 are unspecified

Fixed in the spec (revision committed after the review).

<!-- fr:journal kind=finding scope=spec id=sr-10-resolved created=2026-10-02T18:58:38+00:00 state=fixed resolves=sr-10 -->
### sr-10-resolved · finding [fixed] · resolves sr-10: One spec carries three independent deliverables of very different size

Fixed in the spec (revision committed after the review).

<!-- fr:journal kind=finding scope=spec id=sr-11-resolved created=2026-10-02T18:58:38+00:00 state=fixed resolves=sr-11 -->
### sr-11-resolved · finding [fixed] · resolves sr-11: Requirements without Test Plan coverage

Fixed in the spec (revision committed after the review).

<!-- fr:journal kind=finding scope=spec id=sr-12-resolved created=2026-10-02T18:58:38+00:00 state=fixed resolves=sr-12 -->
### sr-12-resolved · finding [fixed] · resolves sr-12: Archive-PR lookup and the close-out's end are left to guess

Fixed in the spec (revision committed after the review).

<!-- fr:journal kind=finding scope=spec id=sr-13-resolved created=2026-10-02T18:58:38+00:00 state=open resolves=sr-13 out_of_scope=true -->
### sr-13-resolved · finding [out-of-scope] · resolves sr-13: The herdr runner dispatches only inside a herdr session; the loop inherits this

True, but not caused by this change.

<!-- fr:journal kind=finding scope=spec id=sr-14-resolved created=2026-10-02T18:58:38+00:00 state=open resolves=sr-14 out_of_scope=true -->
### sr-14-resolved · finding [out-of-scope] · resolves sr-14: Verified-correct claims: soft point, single-repo --repo today, no schema clash

Informational; no change needed.

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-10-02-wave-driver-p2 created=2026-10-02T19:00:19+00:00 -->
### phase-split-2026-10-02-wave-driver-p2 · decision · ask: the driver is its own ask (R2-R8, R13, R14) after the schema ask of phase 1

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-10-02-wave-driver-p3 created=2026-10-02T19:00:19+00:00 -->
### phase-split-2026-10-02-wave-driver-p3 · decision · ask: repo groups are their own ask (R15); they change collect and Facts, so they land before any view

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-10-02-wave-driver-p4 created=2026-10-02T19:00:20+00:00 -->
### phase-split-2026-10-02-wave-driver-p4 · decision · ask: the decision views are their own ask (R9, R16-R20) and reuse the driver's pure functions

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-10-02-wave-driver-p5 created=2026-10-02T19:00:21+00:00 -->
### phase-split-2026-10-02-wave-driver-p5 · decision · ask: defect origins is its own ask (R10): a new engine, verbs and skill

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-10-02-wave-driver-p6 created=2026-10-02T19:00:22+00:00 -->
### phase-split-2026-10-02-wave-driver-p6 · decision · ask: the architecture page is its own ask (R11, R12) and reuses the snapshots and tabs

<!-- fr:journal kind=decision scope=spec id=tier-2026-10-02-wave-driver-p2 created=2026-10-02T19:00:22+00:00 -->
### tier-2026-10-02-wave-driver-p2 · decision · hard: the driver changes the merge and dispatch path every batch relies on, and adds an unattended loop that merges PRs

<!-- fr:journal kind=finding scope=spec id=sr-13-resolved-2 created=2026-10-03T18:39:52+00:00 state=open resolves=sr-13 tracked_by=#878 -->
### sr-13-resolved-2 · finding [deferred → #878] · resolves sr-13: The herdr runner dispatches only inside a herdr session; the loop inherits this

Filed at closeout as #878.

<!-- fr:journal kind=finding scope=spec id=sr-14-resolved-2 created=2026-10-03T18:39:53+00:00 state=open resolves=sr-14 tracked_by=#879 -->
### sr-14-resolved-2 · finding [deferred → #879] · resolves sr-14: Verified-correct claims: soft point, single-repo --repo today, no schema clash

Filed at closeout as #879.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: ran

Step: **Waves and dependencies (R1).** `wave` and `after` round-trip through schema 3; schemas 1 and 2 load, with `kind` and `features` on any version, and a write stamps 3; an unknown id, a self-dependency and a cycle are refused with exit 2 and the file unchanged.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-2 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-2 · discovery · Test Plan step 2: ran

Step: **The pass (R2, R3, R6, R13).** Without `--yes` a pass prints its plan and exits, loop mode included; each pass re-collects. The same action reads the same line in `--once` and loop mode. With six batches in two waves and `--max-inflight 4`: four dispatch in wave order; a batch whose dependency is unmerged is skipped; a merge in the same pass frees a slot that is used in that pass; a cancelled, abandoned or `partial` dependency yields `blocked`.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-3 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-3 · discovery · Test Plan step 3: ran

Step: **Merge rule (R4).** A draft PR, a pending check, a failing check and a moved head are never merged; a ready green PR is; a failing check warns once per head sha; a PR behind its base is updated and merged on a later pass, and the pass never blocks on checks; a `ci none` repo merges on non-draft alone. No call to ready, approve or update a PR is ever made.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-4 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-4 · discovery · Test Plan step 4: ran

Step: **Close-out (R5).** One close-out is dispatched per merged batch with the right `fr pickup` flag for goal and debug batches; none on a second pass; none before the release commit or the ten-minute fallback (the clock is injected); the run id comes from the cursor naming the batch branch, else `--branch` is used; none for a batch whose added run artifacts are all archived, wave or no wave (amended 2026-10-03); a batch archived by hand, or with an open or merged PR on its own close-out head, is recorded once and never closed out again (amended 2026-10-04); an archive PR merges only when ready, green and attributed to the batch.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-5 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-5 · discovery · Test Plan step 5: ran

Step: **Resume and lock (R6, R7).** Killing between any two actions and running again repeats nothing the file can show (an existing close-out tab is recorded, not re-dispatched; `post_merge` is at-least-once); a second driver refuses; `--once` exit codes are 0, 3 and 2 in their cases, with 1 for a failed forge write and 2 for a runner preflight refusal reported once.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-6 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-6 · discovery · Test Plan step 6: ran

Step: **Harness neutrality (R8).** `batch_drive.py` imports no `fr_dispatch` or harness module (the import-direction tripwire), and the skill-neutrality tripwire passes on the edited and new skills.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-7 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-7 · discovery · Test Plan step 7: ran

Step: **Herdr close-out (R5).** Characterisation tests: `agent_name` for a close-out item is unique per batch and stable; `can_dispatch` accepts `payload.kind: closeout`; `payload.model` and `payload.checkout` are filled from `resolve_launch` and the checkout map.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-8 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-8 · discovery · Test Plan step 8: ran

Step: **Board section (R9).** A judgements fixture renders the waves, features and parked tables; `check` reports an unplaced issue; a file with no `kind` renders as before.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-9 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-9 · discovery · Test Plan step 9: ran

Step: **Origins (R10).** A fixture of fifteen issues classifies into the six categories; the render's counts, per-day buckets and median time to fix match a hand computation; `check` lists an unclassified issue.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-10 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-10 · discovery · Test Plan step 10: ran

Step: **Architecture page (R11, R12).** Every generated page has a 16px side gutter at 400px and defines the light, dark and explicit-theme token variants. A fixture repo with two refs yields correct line counts per subsystem; a fragment is inlined in manifest order; a malformed fragment is refused; every page has a `<title>` and the three theme blocks.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-11 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-11 · discovery · Test Plan step 11: ran

Step: **post_merge (R14).** The command runs once per merged batch, after the release commit and before the close-out; a failing command holds the close-out and is reported each pass; a repo without one runs nothing.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-12 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-12 · discovery · Test Plan step 12: ran

Step: **Scope groups (R15).** `collect`, `check`, `render` and `drive` work over a two-repo group with different owners; the state directory name is stable; a group with a repeated repo name is refused with nothing written.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-13 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-13 · discovery · Test Plan step 13: ran

Step: **Views (R16–R20).** The first render has no snapshot and says so, and a corrupt snapshot is treated as absent; retention keeps the latest 30; a second render after a fixture change shows exactly the changed items; **Needs you now** lists each of its kinds (a green draft PR, failing CI on a batch PR, a stale dispatch, a blocked batch, a `post_merge` that has not succeeded) and an unplaced issue, reads the same facts the driver reads, and never shows an operator-answer row (no deterministic signal exists), and nothing for a healthy fixture; **Next up** matches the order a `drive` plan prints; the wave tabs preselect the most recent wave, switch by keyboard, and show every wave with scripts disabled; the sections each page showed before are all still present; the board, architecture and origins pages are in the order R20 gives, and the origins conclusion links each cause to a batch.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-14 created=2026-11-28T19:12:29+00:00 -->
### test-plan-step-14 · discovery · Test Plan step 14: ran

Step: **Mirrors and install.** Both mirror tripwires, the agent-mirror test and the install tests pass with the new skill.

Evidence: Automated (CI) step, as the spec's Test Plan files it. Proven by PR #876's own CI, green at merge on head 5f708dc8f: ci-ok, lint, typecheck, validate-artifacts and every test shard SUCCESS (read with gh pr view on 2026-11-28).

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-15 created=2026-11-28T19:12:32+00:00 -->
### test-plan-step-15 · discovery · Test Plan step 15: ran

Step: `fr triage batch drive --once` (no `--yes`) on this repo's judgements prints the plan the scratchpad script followed on 2026-10-02.

Evidence: Operator attestation 2026-11-28 (asked in this session): the driver's drive --once plan was checked against the 2026-10-02 scratchpad script's plan. On the operator's word; the script no longer exists, so this session could not re-run the comparison.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-16 created=2026-11-28T19:12:34+00:00 -->
### test-plan-step-16 · discovery · Test Plan step 16: ran

Step: A real wave of two small debug batches is driven from dispatch to archive without a hand step, with the PRs readied by the operator.

Evidence: Walk wave-driven-live (at 2026-11-17, recorded by #1784): wave 18's four batches were dispatched by the driver, ran to post_merge and closed out through merged close-out PRs #1526, #1528, #1530 and #1537, with no conflict or hand-back event. The operator confirmed that no hand step was taken beyond readying and approving.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-17 created=2026-11-28T19:12:37+00:00 -->
### test-plan-step-17 · discovery · Test Plan step 17: ran

Step: The three pages render from the triage state and publish without a hand patch.

Evidence: Operator attestation 2026-11-28 that the pages publish without a hand patch. Seen by this session on 2026-11-28: the live driver rewrote every page (backlog, issues, batches, history, architecture, origins) in the scope's state directory at 19:19Z with no hand step. The same pages rendered cleanly from the committed docs/triage state in a scratch directory.
