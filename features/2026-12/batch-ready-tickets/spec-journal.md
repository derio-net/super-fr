<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-ready-tickets

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-23T08:34:33+00:00 input=true -->
### brief · discovery · Operator brief

Batch `ready-tickets` of derio-net/super-fr: 1 issue, delivered as ONE pull request. S4-B: list ready tickets from any placement.
Only #2186, after #2174 lands because it edits the same ticket inputs. Operator decisions are recorded on #1656; do not ask them again. Read #1656, its design journal and the issue first. The container VM has 2 CPUs and 2 GiB: pytest -n 2 at most, one run at a time; CI is the suite evidence. New sessions on Opus only. Keep docs stamps minimal. Leave the PR draft; never approve or merge.

super-fr#2186, S4-B: list the ready tickets of every live run from any placement, read only. Part of #1656, which records the operator decisions. Needs nothing else.

Outcome. From the base clone, one command lists each live run's next ticket, its station, whether it can start here or elsewhere, and the exact reason when it cannot. It writes nothing.

- `decide` takes its inputs from a source: the checkout, as today, or a commit of the placement and product refs. One decision, two readers.
- Share the rule for "live, claimed, not merged" with quiet plan discovery. No second scanner. An unreadable run is named, never dropped.
- Two answers per ticket: local (this host has the workspace) and remote (state and code are published). Stealth is always local only.
- `RunSource` implements the `Source` protocol of `fr_dispatch` and reads again only when a tip moves.
- Runs on schema-1 workflows, paused runs and solo runs are listed but never offered.

Start with new modules. Edit `run/ticket_inputs.py` only after #2174 has landed. No edits in `fr/triage` or `fr/isolation`.

<!-- fr:journal kind=decision scope=spec id=q-command created=2026-12-23T08:34:33+00:00 decided_by=operator -->
### q-command · decision · The command is fr run ready

Question 1. It sits beside `fr run status`, which reads one run. Spec R1.

<!-- fr:journal kind=decision scope=spec id=q-fetch created=2026-12-23T08:34:33+00:00 decided_by=operator -->
### q-fetch · decision · The command fetches first, with --no-fetch to skip

Question 2. The operator chose this over the recommended comparison without a fetch, knowing that it moves this clone's remote-tracking refs; "it writes nothing" therefore means nothing but those refs. Spec R8, R10.

<!-- fr:journal kind=decision scope=spec id=q-delivered created=2026-12-23T08:34:33+00:00 decided_by=operator -->
### q-delivered · decision · Delivered runs that wait for their merge are counted and named in one closing line

Question 3. `--json` has them in full. Spec R9.

<!-- fr:journal kind=decision scope=spec id=q-verification created=2026-12-23T08:34:33+00:00 decided_by=operator -->
### q-verification · decision · Strategy candidate for every row, gate developer

Question 4. Nothing is left for after the merge. Spec Verification.

<!-- fr:journal kind=discovery scope=spec id=d-2174-landed created=2026-12-23T08:34:33+00:00 -->
### d-2174-landed · discovery · #2174 landed as PR #2191 before this branch was cut

The branch starts at v11.1.3, which contains it, so `run/ticket_inputs.py` may be edited.

<!-- fr:journal kind=discovery scope=spec id=d-shape-light created=2026-12-23T08:34:33+00:00 -->
### d-shape-light · discovery · The run takes the light shape

The listing, its source and the split of the decision's inputs are one reviewable ask, so the plan has one agentic phase.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-23T08:34:33+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · A run that cannot be read must be named, never dropped or read as merged, across many failing reads

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-ready-tickets--batch-ready-tickets-p1 created=2026-12-23T08:37:38+00:00 -->
### tier-2026-12-batch-ready-tickets--batch-ready-tickets-p1 · decision · tier: the phase changes the decision every solo dispatch, return and pickup relies on

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · A copy of one feature's directory does not hold everything the decision reads

check: codebase
target: spec, plan
evidence: layout.py:806-813 held_here over own_parts (clean_layout.py:820-832); clean_layout.py:1101-1117 emitted() of old paths into other features or repo/; view.py:162-168 refuses binaries
scope: the published source is new in this change
Ownership checks look in every part of a multi-part feature. Kept old paths point into other features or repo/. A binary in the plan folder refuses. In each case the published read answers differently from the checkout. Copy all own_parts and the kept paths, and test a converted multi-part feature.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · Some reads the decision makes still use the product root and ignore the source

check: consistency
target: spec, plan
evidence: tickets.py:551-556 project → model.py:912 load_run_state, steps.py:383 resolve_manifest_for_state; followup.py:107-113 policy(root) → load_settings; verification/exit.py:158
scope: R2's one decision over two sources is this change
The spec does not list load_run_state or resolve_manifest_for_state, and the plan does not either. Under repo, followup obligations read settings from the base clone's working tree instead of the branch commit. The spec also leaves out solo.require_inputs and verify_disk, which the plan includes.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · RunSource's digest misses state that changes the answer

check: consistency
target: spec, plan
evidence: publication.py:142-150 uncommitted cursor, :49-52 boundary-marker outstanding; degraded.py:86-95 protection answer chooses repo or shipped shape; unpruned refs stay after a branch is deleted
scope: R7's re-read rule is new here
Refs, workspace HEADs and record names do not move for an interrupted cursor write, a pending boundary, uncommitted repo workflows or settings, a protection change on the forge, a deleted origin branch, or a record whose content changed. Add each to the digest, or do not cache across them.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Elsewhere says yes for a branch the origin no longer has

check: consistency
target: spec
evidence: ticket_inputs.py:211-214 publication reads refs/remotes/origin/<branch>; R8 fetches without --prune
scope: R8's no-prune rule and R3's answer are this change's
The stale remote-tracking ref stays, so the shared publication check still reports the branch as published. The same goes for the published source's "product branch exists on the origin". The spec must say how the ls-remote answer reaches the decision. It must also say what --no-fetch claims about such a branch.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The here and elsewhere rules can say yes over a stale cursor or stale inputs

check: consistency
target: spec, plan
evidence: Design "The listing" step 3; plan P1.T4.S2 "behind" rule
scope: R3's answers are new
A row with no workspace is never compared with the local quiet fr checkout. If that checkout holds a newer unpushed or diverged cursor, elsewhere says yes over a stale published state. "Behind" also looks only at the cursor, so a newer published plan or spec still gives "here: yes". Compare every input and every row.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · Resolving the workflow under quiet calls the forge and fetches inside the read

check: codebase
target: spec, plan
evidence: degraded.py:86-95 usable_bytes → protection.py:375 protection_of, :459-546 fetch_tip (git fetch without --no-write-fetch-head)
scope: the read-only and --no-fetch promises are this change's
With a repo workflow shape, every decision asks the forge for protection and fetches fr-config. That writes FETCH_HEAD, which contradicts plan T5.S1's "no FETCH_HEAD" and "--no-fetch starts no network process". The spec must pass no_fetch through and pre-fetch fr-config with the origin.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · list_states drops unreadable workspace records silently, which hides stealth runs

check: codebase
target: spec, plan
evidence: isolation/types.py:299-320 skips a record that fails validation with a stderr warning
scope: R5's never-dropped rule is this change's; fr/isolation may not be edited
Stealth runs are found only through their workspaces. A record written by a newer fr removes the run and the command exits 0. ready.py must list the state directory itself and name every record it cannot read as unreadable.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · LiveFeatures' one forge loses quiet discovery's per-plan owner, and whole-branch refusals are not covered

check: codebase
target: spec, plan
evidence: dispatch.py:232-241 owner from plan.meta.target_repo when origin has no slug; dispatch.py:186-197 __init__ refuses all features; spec gives LiveFeatures(layout, product, forge) and also "takes the placement view"
scope: moving the rule must keep discovery's behaviour
With one forge, a local-origin batch reuses another plan's tracker. The spec names two different parameter lists. It does not say whether one feature's layout problem, or an unconverted branch, exits 2 or is named under R5.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · Under repo, an ignored cursor copy or an id-only landed test can drop a live run

check: consistency
target: spec
evidence: Design "Which runs are live", R4 repo rule, R5
scope: the repo live rule is new
A cursor whose branch field names a renamed or missing branch, or that cannot be parsed, is ignored as a copy, so the run is dropped rather than named. "Landed when the default ref holds a cursor of that id" does not compare the branch. Ignore a copy only when its named branch carries the cursor, and match the branch too.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The spec never says which state counts as delivered

check: consistency
target: spec, plan
evidence: R9; Design "The listing"; tickets.py:357-358 "complete"; plan P1.T4.S1
scope: R9 is this change
The Design never says which cursor state puts a run in the delivered list: the deliver step done, action complete, or later gate steps such as ops-post. The plan's test says only "delivered unmerged". Define the rule so that a run waiting at an ops-post gate is either a row or delivered, never both and never neither.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · T1.S1's layout_for monkeypatch cannot prove the source's layout is the only one read

check: plan
target: plan
evidence: module-level imports ticket_inputs.py:13, solo.py:5, followup.py:14, model.py:43, adopt.py:53
scope: the RED test is this plan's
Patching fr.artifacts.layout.layout_for does not reach these modules, which bound the name when imported. The test passes even if collect still builds its own layout. Patch each module's binding, or check that a sentinel layout is the one used.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The leak check names only _SOURCES, but _OBSERVED grows with each temporary read

check: plan
target: plan
evidence: run/model.py:810, :907 _OBSERVED keyed by resolved path, cleared per CLI call (:831); clean_index.py:366 _WRITES, :469 _CACHE
scope: R10 and the plan's "polls for days" are this change
Each read of a temporary cursor adds an entry that a long-lived RunSource never clears. Clear these caches at the end of the published context, and include them in T2.S1's assertion.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · Tasks 1, 2, 3 and 5 have no refactor step and no reason for one

check: plan
target: plan
evidence: 01.yaml P1.T1, P1.T2, P1.T3, P1.T5
scope: TDD shape of the one agentic phase
Only task 4 has a REFACTOR step. Add one to each of the others, or record why it has none.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · The plan's no-origin case is not in the spec, and the fetch refspec is unstated

check: consistency
target: spec, plan
evidence: R8; plan P1.T5.S1 "a repo with no origin lists its workspaces"
scope: R8 is this change
R8 says a failed origin fetch exits 2. The plan adds a no-origin behaviour the spec does not state. Fetching named branches without `+` refspecs fails on any force-pushed feature branch, which turns the whole listing into exit 2. State both in the spec.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · The Design shape leaves out the callers and the protocol docstring the plan edits

check: consistency
target: spec
evidence: Design shape diff vs plan files push_cmd.py, run_cmd.py, returns.py, plan_table.py, fr_dispatch/protocols.py
scope: the shape is this spec's picture
The Design says callers pass checkout(root), and the plan migrates push_cmd, run_cmd, returns and plan_table and rewrites the Source docstring. The picture shows none of them, and it says run_cmd "does not grow" without showing that it changes.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-23T08:50:04+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · The scenario's local bare remotes give RunSource no owner/name

check: plan
target: plan
evidence: work_item.py:150 run_item_id; spec "a repo with no owner/name cannot be composed and raises"; plan P1.T6.S1
scope: unsure, tagged in; the ready-tickets-source row depends on it
With a file-path origin, RunSource may raise before it can show "no second read until a ref moves". T6.S1 must say how the scenario gets an owner/name origin, for example url.insteadOf pointing at the bare repository.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-1 created=2026-12-23T08:50:04+00:00 -->
### spec-plan-review-1 · review · independent spec and plan review: 16 findings (s1-s16)

decisions: q-command, q-fetch, q-delivered and q-verification are honoured; fr/triage and fr/isolation are not edited.
verified:
- packages/fr/src/fr/placement/dispatch.py:93,151,216,266,285 — _unclaimed, _landed, QuietPlans.live, _graph, _waits
- packages/fr/src/fr/run/ticket_inputs.py:22,207,260 — cause, Inputs.publication, collect
- packages/fr/src/fr/run/tickets.py:90,98,235,280,370,514,551 — verify_cursor, verify_disk, next_unit, _blockers, decide, refresh_gate, project
- packages/fr/src/fr/run/steps.py:254,332,383 — group_phases, phase_tier, resolve_manifest_for_state
- packages/fr/src/fr/run/adopt.py:300 — plan_phase_tags
- packages/fr/src/fr/run/brief.py:327,1007 — dispatch_tier, manual_placement_errors
- packages/fr/src/fr/run/solo.py:36,44,57 — require_inputs, require_owned, check_member_stop
- packages/fr/src/fr/run/publication.py:155 — waiting
- packages/fr/src/fr/run/followup.py:267 — obligations(layout=)
- packages/fr/src/fr/isolation/types.py:299 — list_states; acts_for field
- packages/fr/src/fr/placement/modes.py:31 — READS
- packages/fr/src/fr/placement/view.py:66,128 — PlacementView.dispatch_files
- packages/fr/src/fr/artifacts/view.py:624 — write_below (module function)
- packages/fr/src/fr/artifacts/clean_layout.py:1716 — clean_over(pushed=, pushed_base=)
- packages/fr/src/fr/artifacts/layout.py:905,1017 — layout_for, layout_at
- packages/fr-dispatch/src/fr_dispatch/protocols.py:354 — Source; work_item.py:150,220 — run_item_id, WorkItem
- packages/fr/src/fr/workflow/model.py:167 — staffing Literal["solo"] (a model_copy is needed to reach stations)
- tests/unit/test_{solo_tickets,ops_run_source,triage_planless_debug,dispatch_pin,vk_bridge_discover,placement_quiet_edges,reachability,fold_git_calls,run_writes_layering,tripwire_tick_source_neutral}.py — exist
- scripts/sync-readme.py, docs/reference/{cli,dispatch-lifecycle}.md — exist
- the five Verification rows are all in the phase's acceptance list; the heading is exactly `## Test Plan`

<!-- fr:journal kind=decision scope=spec id=d-spec-over-plan created=2026-12-23T08:50:04+00:00 -->
### d-spec-over-plan · decision · The reviewed spec supersedes these statements of the plan

P1.T1.S1: hand decide a sentinel layout and patch each module's own binding of layout_for, not only fr.artifacts.layout's. T2: copy own_parts and repo/ as bytes, with a converted multi-part feature among the cases; the leak test also covers model._OBSERVED and the clean_index caches. T3: LiveFeatures(view).state(feature, merged_prs). T4: behind, ahead and diverged compare the whole feature and the product branch, for runs without a workspace too; unread state records are named. T5: the digest is R7's; no read fetches fr-config; refspecs are forced. T6: the scenario's quiet origin has an owner/name.

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-23T08:50:04+00:00 lens=tests step=spec-plan-review -->
### lens-tests-1 · lens · The spec reviewer found red steps that cannot fail for the reason they name

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: A copy of one feature's directory does not hold everything the decision reads

Design, published(). Every own_parts and repo/ are copied as bytes; only links and submodules refuse. An old path into another feature is unowned in a checkout too (held_here), so both readers agree.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: Some reads the decision makes still use the product root and ignore the source

Design. project loads the cursor and the manifest through the source, obligations gets config_root, and require_inputs and verify_disk are listed.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: RunSource's digest misses state that changes the answer

R7 and The source. Uncommitted fr files, record bytes, the origin's branch list and fr-config are in the digest; a read over an unfinished local publication is not kept. A protection-only change is stated as the limit, since the decision is made again at dispatch.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Elsewhere says yes for a branch the origin no longer has

R8 and Design. The source carries the origin's branch list and both publication answers ask it first; R8 says what --no-fetch claims.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The here and elsewhere rules can say yes over a stale cursor or stale inputs

R3 and step 3 of The listing. The whole feature is compared, for every run with or without a workspace, as behind, ahead or diverged.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: Resolving the workflow under quiet calls the forge and fetches inside the read

Design. The command records the fetched, or deliberately not fetched, fr-config tip with fr.config.protection, so no read fetches. R8 says that the forge is still asked.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: list_states drops unreadable workspace records silently, which hides stealth runs

R5 and step 1 of The listing. Each record file list_states did not return is named.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: LiveFeatures' one forge loses quiet discovery's per-plan owner, and whole-branch refusals are not covered

Design. LiveFeatures(view).state(feature, merged_prs) is the one parameter list, with the forge reader per question; QuietPlans keeps its constructor checks. R5 says that an old-layout branch exits 2, and one feature's problem is that run's.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: Under repo, an ignored cursor copy or an id-only landed test can drop a live run

R4 and Design. Landed compares id and branch; a cursor is a copy only when its named branch carries it or it landed, else it is named, as is one that does not parse.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The spec never says which state counts as delivered

R9 and step 4. Delivered is the decision's action complete on an unmerged run, whatever gate its pull request waits for.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: T1.S1's layout_for monkeypatch cannot prove the source's layout is the only one read

d-spec-over-plan. The test hands in a sentinel layout and patches each module's own binding.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The leak check names only _SOURCES, but _OBSERVED grows with each temporary read

R10 and Design name what the process remembers; d-spec-over-plan extends the leak test to those caches.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-23T08:50:04+00:00 state=refuted resolves=s13 -->
### s13-resolved · finding [refuted] · resolves s13: Tasks 1, 2, 3 and 5 have no refactor step and no reason for one

A refactor reason is a field of the phase's step record, checked when the phase resolves; fr-plan calls it a guess at plan time. The executor records one for each task that has no refactor step.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: The plan's no-origin case is not in the spec, and the fetch refspec is unstated

R8 says a repo with no origin lists its workspaces; the Design states forced refspecs.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: The Design shape leaves out the callers and the protocol docstring the plan edits

The Design shape names the callers, protection.py, followup.py and protocols.py.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-23T08:50:04+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: The scenario's local bare remotes give RunSource no owner/name

Verification says the fixture's origin has an owner/name; d-spec-over-plan repeats it for the scenario.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-23T08:50:26+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  ready-tickets-listed: developer
  ready-tickets-one-decision: developer
  ready-tickets-read-only: developer
  ready-tickets-source: developer
  ready-tickets-unreadable-named: developer
row_kinds:
  ready-tickets-listed: candidate
  ready-tickets-one-decision: candidate
  ready-tickets-read-only: candidate
  ready-tickets-source: candidate
  ready-tickets-unreadable-named: candidate
run_gate: developer
run_kind: candidate
```
