<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-only-operator-approves

<!-- fr:journal kind=finding scope=spec id=ooa-hold-label-removed created=2026-12-26T09:16:20+00:00 state=open review_scope=out -->
### ooa-hold-label-removed · finding [open] (reviewer: out of scope) · Removing a held gate's label by hand opens the gate with no pass

super-fr#2006 asks that a post-merge pass label also has the fr:gate-pass comment. That does not cover the other way round: a session that removes `gate:tester` or `gate:ops-post` from a merged PR leaves no hold and no pass, so `fr.labels.release_holds` and `gate_held` read nothing held, the release stops waiting and the batch closes out. Only a run that published typed obligations (schema 2) still holds. Confirmed by reading main at bcf91c3ff8. fr itself tells a write-access holder to remove a label by hand in one case (`pass_spelling`, an environment name too long for a label). The decisions of 2026-12-22 name hand-added approval and pass labels, not removals.

<!-- fr:journal kind=finding scope=spec id=ooa-fold-pass-label created=2026-12-26T09:16:28+00:00 state=open review_scope=out -->
### ooa-fold-pass-label · finding [open] (reviewer: out of scope) · The acceptance matrix takes a gate's pass label without fr's comment

fr.acceptance.ledger_fold (`_labels_of`, `_missing`) lets an amendment that clears a gated row count once the merged PR carries `gate:<g>-passed`, with no check of who added the label or whether fr commented. super-fr#2006 and the decisions of 2026-12-22 name the release and gate readers (ops_pre_pass.py, release_forge.py), not the matrix. The fold reads merged PRs in bulk, so the check costs two more forge reads per gated feature. Confirmed by reading main at bcf91c3ff8.

<!-- fr:journal kind=discovery scope=spec id=ooa-guard-reach created=2026-12-26T09:16:36+00:00 -->
### ooa-guard-reach · discovery · Where the shell guard for approvals acts is not decided

The decisions of 2026-12-22 say a harness shell refuses `gh pr merge`, `gh pr ready` and hand-added approval or pass labels. They also say this guard is the same kind as the isolation guard, which acts only while a pipeline is live, and that the daily cost is that a session can no longer label or merge when asked. The two readings differ for a session with no pipeline (an orchestrator or triage session in the base clone, or a consumer repo that merges by hand through its agent).

<!-- fr:journal kind=discovery scope=spec id=ooa-brief created=2026-12-26T11:11:19+00:00 input=true -->
### ooa-brief · discovery · Operator's brief: batch only-operator-approves

Batch `only-operator-approves` of derio-net/super-fr: 2 issues (super-fr#1798, super-fr#2006), delivered as ONE pull request. Batch title: Only the operator can approve a merge.

super-fr#1798: Merge gate: a session's own identity can still approve a merge (#1129/#1194 remainder). Every session shares the operator's forge identity, so a label from any session approves. Push-after-approval is already voided by patch-id pinning; what is left is the identity, the never-filed merge-gate design (signed approvals, second identity, credential injection) and a tripwire for ready/merge instructions.

super-fr#2006: Restrict who can push to the fr branch. The forge reports `fr` unprotected with no effective branch rules. Decide deletion, force-push and writer policy without blocking legitimate concurrent appends.

Why these belong together: PRs 2 and 6 of the plan, in one PR. A reviewed approvers: list in .fr/triage.yaml; only a label by a listed login approves, and the adder is checked on every pass; --preapproved counts only while an approver's preapproved-fr label is on the PR; without the list the behaviour stays as it is. The tripwire and a harness shell guard also cover gh pr ready, gh pr merge and hand-added approval or pass labels. #2006: a post-merge pass label also needs the fr:gate-pass comment, except with forge.comments off. The login switch itself happens after this is released and is not part of this PR. The design is decided: read the operator decisions of 2026-12-22 and do not reopen them. Line numbers are from v11.1.0, so confirm each defect on main first; one that is gone gets evidence, not code. Fix small findings in this PR instead of filing them. Ask the operator only for a real product decision, in one round, after the finding is on record. pytest -n 4 at most, one run at a time; CI is the suite evidence. New sessions on Opus only. Change no login, token, role or ruleset. Leave the PR draft; never approve or merge.

<!-- fr:journal kind=decision scope=spec id=ooa-d1-guard-sessions created=2026-12-26T11:11:19+00:00 decided_by=operator -->
### ooa-d1-guard-sessions · decision · The shell guard refuses only sessions that work on a run

Decider: operator, round 1 question 1 and round 2 question 1. Round 1: the orchestrator's job will be to merge if asked; this belongs with Stations vs Solo; he might agree on Solo, but an Orchestrator station must be able to merge if asked, the permission may have to be codified, and forbidding it directly is not the intended way. Round 2: only sessions working on a run are refused; an orchestrator session can merge when asked; super-fr#1730 gets a note that the station needs this permission written down. This narrows the decision of 2026-12-22 that every harness shell refuses.

<!-- fr:journal kind=decision scope=spec id=ooa-d2-gaps created=2026-12-26T11:11:19+00:00 decided_by=operator -->
### ooa-d2-gaps · decision · Both related gaps are fixed in this PR

Decider: operator, round 1 question 2 (fix-both): the guard also refuses removing a post-merge gate's label, and the acceptance matrix applies the same pass-label rule as the release.

<!-- fr:journal kind=decision scope=spec id=ooa-d3-verification created=2026-12-26T11:11:19+00:00 decided_by=operator -->
### ooa-d3-verification · decision · Verified before the merge only, by scripted scenarios

Decider: operator, round 1 question 3 (candidate): scenarios install this build and run it against a fake forge with two logins. No tester gate; the operator checks the real thing when he switches the logins.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-26T11:11:19+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The change decides who may approve a merge and which evidence opens a gate

<!-- fr:journal kind=finding scope=spec id=ooa-hold-label-removed-resolved created=2026-12-26T11:11:19+00:00 state=fixed resolves=ooa-hold-label-removed answered_by=operator -->
### ooa-hold-label-removed-resolved · finding [fixed] · resolves ooa-hold-label-removed: Removing a held gate's label by hand opens the gate with no pass

The operator chose to fix it here. R9 refuses the removal in a session that works on a run, and the docs state the rest.

<!-- fr:journal kind=finding scope=spec id=ooa-fold-pass-label-resolved created=2026-12-26T11:11:19+00:00 state=fixed resolves=ooa-fold-pass-label answered_by=operator -->
### ooa-fold-pass-label-resolved · finding [fixed] · resolves ooa-fold-pass-label: The acceptance matrix takes a gate's pass label without fr's comment

The operator chose to fix it here. R8 covers the acceptance matrix.

<!-- fr:journal kind=decision scope=spec id=gate-question-rounds-brainstorm created=2026-12-26T11:12:28+00:00 -->
### gate-question-rounds-brainstorm · decision · Operator gate `brainstorm` took two question rounds

Trigger: answer-reopened-scope — claimed (fr cannot read the offered options). The free-text answer to question 1 rejected refusing every agent session and asked that an orchestrator be able to merge when asked, which reopened whom the shell guard applies to.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Re-checking what was labelled on every pass reads the activity log each time and can block a good recorded approval for good

check: codebase
target: spec
evidence: spec §"Who approved" ("What was labelled comes from labelled_head.first_head", "two forge reads per labelled PR per pass"); packages/fr/src/fr/triage/labelled_head.py:62-66,82-83; packages/fr/src/fr/ghclient.py:109,136-185; packages/fr/src/fr/triage/label_trust.py:137-151
scope: the change adds the every-pass check, so its cost and its failure modes are this change's
`first_head` needs `head_changes`. That call pages the repository activity log back to the PR's creation, up to `ACTIVITY_PAGE_CAP = 30` pages. It returns None, and so `Refused`, once the log no longer reaches that far. Run on every pass, the check costs far more than "two forge reads". A long-queued approval in a busy repo also becomes "cannot be told" on every later pass, and labelling again does not help. Run `first_head` again only when the label's newest `labeled` event comes after the record's `at`. Otherwise the record already says which head was labelled. Then correct the cost sentence.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The approval table counts any login's label under preapproval, but R4 counts only fr's own

check: consistency
target: spec
evidence: spec §"Who approved" table row "another login, with a counting preapproved-fr | any | judged by the record, as today" vs R4 ("an approved-fr that fr's own login added counts"); packages/fr/src/fr/triage/approval.py:376-397 (a First is recorded at the labelled head whatever its checks)
scope: the table is new in this spec and disagrees with its own requirement
The row lets a label added by any unlisted login count while `preapproved-fr` counts. With no record yet, that label is recorded as a First at a head the driver never checked as green or free of conflicts. `_preapprove` (operator_entries.py:246-309) does check those things. Change the row to "fr's own login (viewer_login)". Add a row that refuses other unlisted logins, as "another login" does.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · R8's "also when the gate label it replaced is gone" cannot work for the waiting list, because nothing lists PRs that carry only a pass label

check: codebase
target: spec
evidence: R8; packages/fr/src/fr/triage/collect.py:1231-1253 (`_gate_label_names`: "A `-passed` label ... not read"), 1266-1277; packages/fr/src/fr/triage/gated_merged.py:91-110 (landed batch PRs read with `labels = []`)
scope: R8 promises this behaviour and the design does not provide it
collect finds merged PRs only through their hold labels. A PR whose hold was swapped by hand for `gate:<g>-passed` is in neither `gated_prs` nor `passed_prs`. `gated_reads` reads landed batch PRs with no labels at all. So `without_unvouched_passes` putting the hold back never gets to run for these PRs on the waiting list. The design must say how such PRs are found: list the pass labels too, limited to the window since the last final, and accept the truncation that brings.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The gate walkers and the board lanes still read a hand-added pass label as passed

check: codebase
target: spec
evidence: R8 reader list; packages/fr/src/fr/tester/gate.py:196-207 (`held_instances`), 593; packages/fr/src/fr/ops/gate.py:2873-2874 (`_pass_labelled`), 2971; packages/fr/src/fr/triage/lanes.py:118-121 (`gated_pr_lane` from raw labels); packages/fr/src/fr/triage/batch_drive.py:157-167 (`is_gated`, read by the board from facts labels)
scope: R8 makes the release hold such a gate, so readers that say it passed now contradict R8
With a hand-passed instance, `fr tester gate` reports "no tester instance is held; there is nothing to walk", and the ops stage 6 pass check reads it as done. Meanwhile the release, queue and close-out hold it by R8. The gate is stuck, and only `fr gate pass` says why. List these readers in R8 and the Design. Each should apply the same rule, or at least tell the reader to restore the hold.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The train's release path writes and reads `passesVouched` too, and the spec does not name it

check: codebase
target: spec
evidence: spec §"Pass labels (R7, R8)" (release_forge reports adder and comment separately; `--from-json` applies the rule); packages/fr/src/fr/triage/release_facts.py:31,174-178; packages/fr/src/fr/triage/queue_release.py:81-86; packages/fr/src/fr/commands/release_cmd.py:117-119,134-138
scope: the spec changes the facts shape that a third producer also writes
`release_facts.py` writes `passesVouched` from `vouched_passes` for the train's release program, and `queue_release._Forge` reads it. If release_forge.py's records change to separate adder and comment facts, and `FactsReleaseForge` applies the rule, there are two record shapes under one key. Name release_facts.py and queue_release.py, and give one record shape that all three must share. The existing test that holds the readers to the same answers should cover the train path too.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The spec does not say where `fr release status --from-json` reads `forge.comments`, so under quiet every pass can read as unknown

check: codebase
target: spec
evidence: R7 ("When the comments or the setting cannot be read, whether the gate passed is unknown"); scripts/release_forge.py:52-75 (`--from-json` runs credential-free, cwd = the release checkout); packages/fr/src/fr/commands/release_cmd.py:1-11
scope: the new rule depends on a setting this credential-free path may not be able to read
Under the quiet placement (this repo's), `forge.comments` lives on `fr-config`. The release checkout may not hold that branch, and `--from-json` has no credential to fetch it. If the setting reads as unknown, R7 makes every merged PR with a pass label hold the final. Pick one: release_forge.py reads the setting with its token and puts it in the facts, or `--from-json` reads a named local source. State what happens when that source is missing.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The acceptance fold's forge cannot read label events or comments

check: codebase
target: spec
evidence: spec §"Pass labels" ledger_fold paragraph; packages/fr/src/fr/acceptance/ledger_fold.py:271-313; packages/fr/src/fr/placement/merged.py:78-81 (`MergedPrs` has only `merged_prs(branch)`), 873-915 (`ClientMergedPrs`), 921-937 (`forge_for`); other implementations at packages/fr/src/fr/closeout.py:787, packages/fr/src/fr/triage/ledger.py:270, packages/fr/src/fr/run/ready/published.py:47
scope: decision ooa-d2-gaps puts the fold in this PR, and the design leaves out the interface it needs
"It asks the same rule" needs label events, permissions, comments and the repo's comments setting. The protocol the fold gets offers only merged PRs with their labels. Name the protocol change in the Design and the shape, and say what each existing `MergedPrs` implementation does. They could all gain the reads, or a pass label read through one that cannot answer could count as "not read", as an unread label does today.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · The new refusal from `fr gate pass` would tell a session to remove a pass that counts

check: consistency
target: spec
evidence: spec §"Pass labels" (`fr gate pass` "refusal now says: remove that label, put the gate:… label back, and pass the gate again"); packages/fr/src/fr/commands/gate_cmd.py:335-356 (`_require_fr_pass`: only a comment whose author == viewer_login); R7 (a comment by any login with write access)
scope: the spec rewrites this refusal, and after the planned login switch it would misfire
The retry check accepts only the viewer's own marker. R7 accepts one by any login with write access. Say the operator passes a gate under his login and a session then retries under the second login. The session gets "not set by fr gate pass" plus the new instruction to remove a pass label that does count by R7. Make `_require_fr_pass` use the R7 rule (`parse_gate_pass` and write access), so the command and the readers agree.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · fr's own messages tell the reader to add a pass label or remove a hold by hand, which R9 now refuses

check: consistency
target: spec
evidence: packages/fr/src/fr/ops/gate.py:1614-1617, 1628-1632 (`gh pr edit {pr} --add-label gate:ops-pre-passed`), 1636-1639, 1874; packages/fr/src/fr/labels.py:306-311 (`pass_spelling`: "a write-access holder removes `{held}` from the PR"); R9; R10 (scans skills, agents, rules and briefs only)
scope: R9 is new in this change and refuses the very step these messages prescribe
The DevOps stage runs in a session that works on a run, and when a label write fails, fr tells it to run `gh pr edit … --add-label gate:ops-pre-passed`. The R9 guard refuses exactly that. The long-environment remedy for an ops-post hold has the same problem. R10's tripwire never sees these messages, because they are Python strings. Reword them as the operator's step, or as a re-run of the stage. Name them in the Design, and either extend R10 to cover them or say why it does not.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · On Hermes no session can merge or label from an fr-enabled repo, so "any other session may" does not hold there

check: codebase
target: spec
evidence: R9 ("Any other session may run these commands, so an orchestrator can merge"); acceptance row approval-shell-guard ("while a session that works on no run can"); plugins/super-fr/hooks/hermes/fr-isolation-guard.sh:82-97 (blocks `gh pr|issue … merge|edit|ready` in any fr-enabled base clone, for every session)
scope: R9's Hermes rule combined with the existing Hermes guard leaves no allowed place, which the spec and its row both deny
Hermes's isolation guard depends on where the command runs, not on the session. It already refuses these gh mutations in a base clone without a marker. R9 adds a refusal inside every workspace. So on Hermes an orchestrator can merge only from outside any fr-enabled repo, or with FR_BASE_OK=1. Either state this in R9, R11 and the row, or define the Hermes rule so that an orchestrator has somewhere allowed to run.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · Common forms slip past the guard's matcher, including fr's own exec bridge

check: consistency
target: spec
evidence: spec §"The shell guard" (matcher positions; "fr's own commands … stay allowed everywhere"); .claude/rules fr-isolation-required ("`fr isolation exec -- 'a && b'`, a legitimate and common shape"); plugins/super-fr/hooks/hermes/fr-isolation-guard.sh:92-93
scope: the spec defines the matcher, and these gaps are in its definition
(1) `fr isolation exec -- 'gh pr merge 5'` is an fr command, and fr's commands are allowed everywhere. The `gh` is inside a quoted shell string, so it sits at none of the listed positions. Devcontainer sessions run all of their gh calls this way. (2) `gh label delete gate:tester` and `gh label edit gate:tester --name …` remove a hold from every PR at once, and they are not `gh pr`, `gh issue` or `gh api`. (3) A REST `PUT …/labels` that replaces the whole set drops a hold without naming it. A GraphQL `removeLabelsFromLabelable` is not in the refused mutations either. (4) A gh called by its absolute path is not covered. Decide each of these. The quoted exec form at least should be judged like `sh -c`. Have R11 list what stays open, and say that glab and tea are not covered.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · R6's page design covers only batches' first labels, not recorded approvals or operator entries

check: codebase
target: spec
evidence: R6; spec §"Pages (R6)"; packages/fr/src/fr/triage/board_reads.py:74-79 (`BoardReads.counted` passes every non-First verdict through), 212-247 (`_approvals` iterates `pr_open_queue` batch entries only, typed `First | Unlabelled`); packages/fr/src/fr/triage/wave_queue.py:1557-1564 (`operator_readiness` from recorded queue approvals); packages/fr/src/fr/triage/lanes.py:104-110
scope: R6 promises the queue list and the board agree with the driver, and the named change does not reach these readers
Making `_approvals` judge recorded approvals is not enough on its own. `counted` returns recorded `Approved` verdicts unchanged, and `approvals` has no type for them. A PR the operator added to the queue is judged from its recorded `QueueApprovalEvent`s, and `_approvals` never reads it. Name `counted`, the approvals type, and how operator entries and lanes get the same answer.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · R10's tripwire would catch prose that tells a session to use fr's own merge and pass commands, which R9 allows

check: consistency
target: spec
evidence: R9 ("fr's own commands … stay allowed everywhere"); R10 ("fails when a skill … tells a session to merge a PR … or add one of R9's labels"); tests/unit/test_tripwire_approval_label_prose.py (`_ASKS`, `_EXEMPT` = never|do not|don't|operator)
scope: the two new requirements disagree about fr's own commands
Shipped skills tell sessions to run `fr gate pass`, `fr ops gate` (which adds `gate:ops-pre-passed`) and `fr triage batch merge`. Under R10 as written, those sentences fail unless they mention the operator. Say whether an instruction to run an fr command is exempt. If it is, the patterns should match the gh, glab and tea forms and the label names, not the word "merge".

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · The list "only ever narrows" only while the configuration branch is protected

check: consistency
target: spec
evidence: R1 ("The list only ever narrows … so fr obeys it even while the configuration branch is unprotected"); spec §"The list (R1)"; packages/fr/src/fr/config/protection.py:64-79; packages/fr/src/fr/triage/collect.py:1514-1533 (`_guarded`)
scope: unsure — the threat model is a careless session, but the claim as written is false and R11 has to describe the limit
On an unprotected `fr-config` (quiet), anyone with write access can add their own login to `approvers:` or delete the key. Deleting it returns the repo to R5, where any write-access login approves. Obeying the list there is right. But R11 should say the list is only as strong as the pull-request rule on the configuration branch. `fr triage check` could also say when the list was read from an unprotected branch.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-26T11:27:17+00:00 state=open review_scope=out -->
### s15 · finding [open] (reviewer: out of scope) · Removing gate:ops-pre from an operator-added PR opens its pre-merge gate

check: codebase
target: spec
evidence: packages/fr/src/fr/triage/readiness.py:235-256 (`plan_holds`: "An operator entry has no run, so its label is its whole hold"); R9 refuses removing post-merge holds only
scope: this predates the change, and the decisions (ooa-d2-gaps) name only post-merge gates
For a PR the operator added to the queue, the `gate:ops-pre` label is the whole pre-merge hold, so a session that removes it lets the queue take the PR without the DevOps stage. R9 could refuse this removal like the post-merge ones, or it could be filed.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-26T11:27:17+00:00 state=open review_scope=in -->
### s16 · finding [open] (reviewer: in scope) · The design shape leaves out files the Design changes or needs

check: consistency
target: spec
evidence: spec §"Design shape" vs §Design; plugins/super-fr/hooks/hooks.json:67 (registration); packages/fr/src/fr/harness/observe.py:56-58,91 (parity cells derived from hooks.json and .hermes/config.snippet.yaml); packages/fr/src/fr/commands/triage_queue_cmd.py (help text of `queue add`); packages/fr/src/fr/triage/batch_dispatch.py:176-180 (NO_APPROVAL_LINE); tests/unit/test_tripwire_approval_label_prose.py
scope: the shape has to draw what the Design describes
The new hooks need entries in hooks.json and .hermes/config.snippet.yaml, or the parity check derives "absent". The shape also leaves out the queue-add help text, NO_APPROVAL_LINE, the tripwire test, and the readers in s3–s7 (collect.py, gated_merged.py, release_facts.py, queue_release.py, placement/merged.py, tester/gate.py, ops/gate.py). `ensure_approval_label` (approval.py:935-938) takes no config, so "in a repo that has a list" also needs a signature change.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-26T11:27:17+00:00 -->
### spec-review · review · independent spec review: 16 findings

verified:
- packages/fr/src/fr/triage/model.py:814 — TriageConfig (no approvers yet; lenient top-level keys, model.py:895-903)
- packages/fr/src/fr/triage/model.py:1086 — Facts.config_for
- packages/fr/src/fr/config/protection.py:64 — GUARDED_TRIAGE_KEYS
- packages/fr/src/fr/triage/config_trust.py:107 — shared_view excludes only guarded keys, so approvers survives
- packages/fr/src/fr/triage/collect.py:1408 — read_config_lenient: a bad value refuses the repo
- packages/fr/src/fr/triage/label_trust.py:60,105,157,174 — Trusted, TrustReader, author_trusted, label_trusted
- packages/fr/src/fr/triage/labelled_head.py:41,48 — Refused(why) only; first_head
- packages/fr/src/fr/triage/approval.py:265 — judge_approval (patch-id pinning)
- packages/fr/src/fr/triage/approval.py:303,434,449,472,499,935 — settle_approvals, labelled_first, first_refusal, _end, settle_entry_approval, ensure_approval_label
- packages/fr/src/fr/triage/operator_entries.py:246 — _preapprove (fr's own label via self_trusted)
- packages/fr/src/fr/triage/board_reads.py:53,212 — NOT_READ, _approvals
- packages/fr/src/fr/triage/views.py:312 — fact_approvals
- packages/fr/src/fr/triage/wave_driver_snapshot.py:182-189 — the snapshot uses judge_approval and first_refusal
- packages/fr/src/fr/triage/wave_driver_reach.py:214 — WaveDriver.trust
- packages/fr/src/fr/triage/ops_pre_pass.py:86 — vouched_passes (adder only)
- packages/fr/src/fr/labels.py:133,258,269,413,438 — APPROVED_FR, post_merge_passes, without_unvouched_passes (drops only), gate_held, release_holds
- packages/fr/src/fr/verification/labels.py:393,481 — parse_gate_pass; pass_gate comments before labelling
- packages/fr/src/fr/release_status.py:65 — _verified_pass
- scripts/release_forge.py:495 — gate_passes_vouched; :52 the --from-json call
- packages/fr/src/fr/acceptance/ledger_fold.py:280,740 — _labels_of, _missing
- packages/fr/src/fr/commands/gate_cmd.py:335 — _require_fr_pass
- packages/fr/src/fr/triage/batch_dispatch.py:176 — NO_APPROVAL_LINE
- tests/unit/test_tripwire_approval_label_prose.py — exists, with the operator/never exemption
- packages/fr/src/fr/harness/parity.yaml:198 — row format (fr-merged-pr-push-guard)
- plugins/super-fr/hooks/lib/fr-isolation-decision.sh — shared bash library location
- plugins/super-fr/hooks/fr-isolation-guard.sh:45-50 — sentinel per session_id on Claude Code
- packages/fr-harness-core/src/sentinel.ts, binding.ts — sentinel and binding readable on OpenCode and omp (boundWorktree)
- packages/fr-omp-extension/src/index.ts:366,391,534 — gatingSession, boundWorktree, user_bash event
- plugins/super-fr/hooks/hermes/fr-isolation-guard.sh:1-9 — Hermes has no sentinel; decides by marker and cwd
- features/2026-12/batch-only-operator-approves/acceptance.yaml — rows linked to R1–R11; Test Plan heading exact
- journal decisions ooa-d1-guard-sessions, ooa-d2-gaps, ooa-d3-verification — honoured by R9, R8/R9 and Verification

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-26T11:27:17+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · Unread label events, comments and settings now decide approvals and gate passes on every pass

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-26T11:27:17+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · The shell guard must behave the same on four harnesses, in two matchers

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2026-12-26T11:27:17+00:00 lens=docs-accuracy step=spec-review -->
### lens-docs-accuracy-1 · lens · The docs tell the operator how to restrict approvals and what stays open

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Re-checking what was labelled on every pass reads the activity log each time and can block a good recorded approval for good

Part right. The push read asks for the PR's own branch (real_ghclient._activity_route has ref=), so it is one page, not thirty; the spec now says so and gives the cost. The check stays on every pass, because a record's own time is as easy to plant as the record. Where the push record cannot tell, a first approval cannot be recorded today either, so nothing that could be approved before is blocked.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The approval table counts any login's label under preapproval, but R4 counts only fr's own

R4 and the table now count fr's own login only, and only with a live record the driver made after its own checks. Every other unlisted login is refused. The preapproval path now checks and records even when an uncounted label is already on the PR.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: R8's "also when the gate label it replaced is gone" cannot work for the waiting list, because nothing lists PRs that carry only a pass label

collect also lists merged PRs that carry a pass label; a read that hits its limit before the last final makes the repo unread.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The gate walkers and the board lanes still read a hand-added pass label as passed

R8 names every reader, and the design gives each one its way to the rule: the walkers' labels(), collect's answer for the board, close-out and dependencies.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The train's release path writes and reads `passesVouched` too, and the spec does not name it

release_facts.py and queue_release.py are named. The record key passesVouched keeps its shape and means the passes that count, so there is one shape.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The spec does not say where `fr release status --from-json` reads `forge.comments`, so under quiet every pass can read as unknown

release_forge.py applies the rule itself with its token and reads forge.comments from origin/fr-config, as release_check.py reads its key; a missing branch is unknown.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The acceptance fold's forge cannot read label events or comments

No protocol change: ClientMergedPrs fills MergedPr.labels with the counted labels, and a failed read is None, not read, as today.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: The new refusal from `fr gate pass` would tell a session to remove a pass that counts

fr gate pass asks the R7 rule instead of looking for the viewer's own comment.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: fr's own messages tell the reader to add a pass label or remove a hold by hand, which R9 now refuses

R10 covers fr's printed messages; the design names the ones in ops/gate.py and pass_spelling and how they are reworded.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: On Hermes no session can merge or label from an fr-enabled repo, so "any other session may" does not hold there

R9 now says where an orchestrator runs these commands on Hermes: from outside a checkout, because Hermes' isolation guard already refuses them in the base clone.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: Common forms slip past the guard's matcher, including fr's own exec bridge

The matcher now covers the quoted form of fr isolation exec, gh by its full path, gh label delete and edit, a PUT that replaces the labels, and the GraphQL label mutations. What stays open is listed for the docs.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: R6's page design covers only batches' first labels, not recorded approvals or operator entries

The pages section now covers recorded approvals, operator entries, counted, the type and the lanes.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: R10's tripwire would catch prose that tells a session to use fr's own merge and pass commands, which R9 allows

R10 exempts fr's own commands and matches forge commands and label names, not the word merge.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: The list "only ever narrows" only while the configuration branch is protected

R1 no longer claims that; R11 says the list is only as safe as the review rule on its branch.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-26T11:27:17+00:00 state=fixed resolves=s16 -->
### s16-resolved · finding [fixed] · resolves s16: The design shape leaves out files the Design changes or needs

The shape lists the hook registrations and every reader file.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-26T11:27:17+00:00 state=open resolves=s15 out_of_scope=true -->
### s15-resolved · finding [out-of-scope] · resolves s15: Removing gate:ops-pre from an operator-added PR opens its pre-merge gate

True and older than this change: for a PR the operator added to the queue, the gate:ops-pre label is the whole pre-merge hold. R9 now refuses removing any gate label in a session that works on a run, because one pattern covers them all. What stays is the forge side: the queue notices no removal.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-26T11:27:56+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  approval-prose-check: none
  approval-shell-guard: none
  approver-docs: none
  approver-list-decides: none
  approver-pages-agree: none
  approver-preapproval-label: none
  gate-pass-needs-comment: none
row_kinds:
  approval-prose-check: none
  approval-shell-guard: candidate
  approver-docs: none
  approver-list-decides: candidate
  approver-pages-agree: candidate
  approver-preapproval-label: candidate
  gate-pass-needs-comment: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-only-operator-approves--only-operator-approves-p2 created=2026-12-26T11:31:56+00:00 -->
### phase-split-2026-12-batch-only-operator-approves--only-operator-approves-p2 · decision · ask: super-fr#2006, which gate passes count, is its own ask with its own requirements (R7, R8)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-only-operator-approves--only-operator-approves-p3 created=2026-12-26T11:32:18+00:00 -->
### phase-split-2026-12-batch-only-operator-approves--only-operator-approves-p3 · decision · ask: the shell guard and the check over fr's text (R9, R10) are their own ask, on other files and another tier

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-only-operator-approves--only-operator-approves-p1 created=2026-12-26T11:32:54+00:00 -->
### tier-2026-12-batch-only-operator-approves--only-operator-approves-p1 · decision · The approval verdict is a gate every merge relies on; a mistake lets a session approve or blocks every merge

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-only-operator-approves--only-operator-approves-p2 created=2026-12-26T11:33:11+00:00 -->
### tier-2026-12-batch-only-operator-approves--only-operator-approves-p2 · decision · The pass rule is read by the release, the queue and the close-out; a mistake releases too early or never

<!-- fr:journal kind=decision scope=spec id=leftovers-feat-batch-only-operator-approves-bb46486894d9-6aa6afd6 created=2026-12-27T05:35:08+00:00 decided_by=operator -->
### leftovers-feat-batch-only-operator-approves-bb46486894d9-6aa6afd6 · decision · Hand off leftovers-feat-batch-only-operator-approves-bb46486894d9-6aa6afd6

The operator: one follow-up issue for the GitLab and Gitea label reads (phase2-round-10); this change moves on.

<!-- fr:journal kind=decision scope=spec id=leftovers-feat-batch-only-operator-approves-bb46486894d9-6aa6afd6-2 created=2026-12-27T06:41:27+00:00 decided_by=operator -->
### leftovers-feat-batch-only-operator-approves-bb46486894d9-6aa6afd6-2 · decision · Hand off

One follow-up issue for the GitLab and Gitea label reads (phase2-round-10). The operator was asked twice, because leftovers-feat-batch-only-operator-approves-bb46486894d9-6aa6afd6 was recorded under a title fr does not read.

<!-- fr:journal kind=finding scope=spec id=s15-resolved-2 created=2026-12-27T10:44:54+00:00 state=open resolves=s15 tracked_by=https://github.com/derio-net/super-fr/issues/2276 -->
### s15-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2276] · resolves s15: Removing gate:ops-pre from an operator-added PR opens its pre-merge gate

Filed at deliver as https://github.com/derio-net/super-fr/issues/2276.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-27T10:58:25+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the scenarios run the built fr against a fake forge with two logins, and the operator sees the real thing when he switches the logins, which is not part of this change.

Reason: the step declares nothing to walk (recorded at deliver, R10)
