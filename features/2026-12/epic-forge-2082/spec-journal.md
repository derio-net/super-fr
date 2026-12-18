<!-- fr:journal-schema=6 -->
# Journal: 2026-12-epic-forge-2082

<!-- fr:journal kind=discovery scope=spec id=issue-2082 created=2026-12-17T14:43:38+00:00 input=true -->
### issue-2082 · discovery · Epics 2/4: publish the issue index, link native children and protect open parents

Part of #1658 under #1652. [Design H, plan 2 — R12–R17](https://github.com/derio-net/super-fr/blob/fr/features/2026-11/epics-kind-and-verbs/spec.md). #1820 delivered the offline foundation, not this work. #1950 added quiet/stealth storage. Use today's layout and forge policies, not the pre-cutover paths in the original spec.

## Deliverable
- Implement the forge operations for attaching/listing children and reading a parent on both GitHub transports. On unsupported forges publish plain issues with explicit parent references and report unchecked links. Respect disabled issue writes.
- Preview and apply idempotent epic publication: create only missing issues and links, persist IDs, render a bounded index, preserve author text outside it, detect drift and refuse missing required relationships. Respect placement, write permissions and default-branch restrictions.
- Protect **any** parent with open children from direct closure and closing keywords across active brief, PR, deliver and close-out paths. Emit references instead. Reject treating parents or trusted epic indexes as deliverable run/batch members. Don't resurrect archive PR paths removed by #1952.

## Acceptance
Exercise both transports, unsupported and disabled modes, repeated publication and partial failure recovery. In a fixture based on #1189 and #1195, a child can ship but its open parent cannot be closed. Test the direct and keyword paths, including the final child case; no automatic parent closure. Cover epic-issue-index, epic-sub-issues and epic-close-invariant. Provide a usable parent/child read for plan 3 without relying on unshipped facts.

#1657 should reuse this port for **non-epic** splits. Keep #1658 open; the production publish walk belongs after plan 4.

<!-- fr:journal kind=decision scope=spec id=drift created=2026-12-17T14:43:38+00:00 decided_by=operator -->
### drift · decision · Stop on a third version

Round 1 question 1: stop. Show the difference; require explicit reconciliation before retrying.

<!-- fr:journal kind=decision scope=spec id=quiet created=2026-12-17T14:43:38+00:00 decided_by=operator -->
### quiet · decision · Restrict product default branch writes even in quiet

Round 1 question 2: restrict. Missing numbers require a known non-default branch; complete IDs permit refresh.

<!-- fr:journal kind=decision scope=spec id=verification created=2026-12-17T14:43:38+00:00 decided_by=operator -->
### verification · decision · Candidate with developer gate

Round 1 question 3: candidate. Focused offline tests here, installed walk owed on an authorized protected checkout before delivery. Production walk after plan 4 only.

<!-- fr:journal kind=discovery scope=spec id=s4-boundary created=2026-12-17T14:43:38+00:00 -->
### s4-boundary · discovery · S4 owns all 425 paths of #2080 at a64be175

Independent implementation first. No S4 path until landed and separately coordinated. Only private local quiet metadata, no publication, external writes, claims, driver or queue changes.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-17T14:51:14+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Branch-safety and clean-epic checks run "before saving numbers", after issues are already created

check: consistency
target: spec
evidence: spec §Requirements R12 ("… and unsafe writes before mutation. If IDs need saving, refuse on the product default branch or when branch safety is unknown"); §Design › Integration bullet 2 ("Reject an unknown or detached product branch before saving numbers"; "a clean committed epic for writeback"); bullet 3 preflight list ("existing IDs, permissions, body boundaries, drift and relationship conflicts before any creation"); decision `quiet`
scope: The change being specified orders its own refusals, so this is in scope.
R12 and decision `quiet` require a refusal before any mutation when numbers would need saving. The Design instead places the branch check "before saving numbers", and that step comes after the creates. The preflight list leaves out both branch safety and the clean, committed epic. As written, an implementation can create the parent and child issues, then refuse to persist them on the default branch or on a dirty or detached checkout, leaving orphan issues. Add "product branch known and not default (when any ID is missing)" and "epic clean and committed (repo) / source content readable (quiet)" to the preflight that runs before any creation, and drop the "before saving numbers" wording.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-17T14:51:14+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · "Absent block allowed for first publication only" is undefined for a retry after a partial publish

check: consistency
target: spec
evidence: spec §Design › Independent decisions ("An absent block is allowed for first publication only, never a successful live check of an epic with an issue"); R12 ("a retry after partial success must not duplicate them"); §Test Plan epic-issue-index ("repeated publish and failure recovery at each write"); decision `drift`
scope: The ambiguity sits in the recovery path this change specifies. I am unsure which reading the operator intends, so I tagged it in.
Suppose a publish creates the parent, persists its number and then fails before the index patch. On the retry the epic names an issue and its body has no block. One reading of "first publication" (the epic names no issue) refuses this retry, which breaks R12 recovery and the Test Plan's "recovery at each write". The other reading (no block was ever written) cannot tell this case apart from an author who deleted the block, and decision `drift` says to stop on that. State how fr recognises a block it never wrote, for example via the parent's creation identity marker or the absence of any `fr-epic` marker in an issue fr created. Also state whether publish, unlike check, may write the block in that case.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-17T14:51:14+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · A transport-level close guard fires after callers have already commented on or relabelled the parent

check: codebase
target: spec
evidence: spec §Design › Integration bullet 4 ("Apply the same native read to both GitHub close methods before side effects, covering … tracker transition, debt, journal discharge, undispatch"); R16 ("refuse direct closure including close-with-comment"); packages/fr/src/fr/commands/journal_cmd.py:962-965 (comment_issue, then edit_issue_state); packages/fr/src/fr/commands/undispatch_cmd.py:121-129 (comment_issue, then edit_issue_state); packages/fr/src/fr/tracker/github.py:127-130 (edit_issue_labels to done, then edit_issue_state); packages/fr/src/fr/real_ghrestclient.py:1323-1325 (close_issue = comment_issue + edit_issue_state)
scope: The close invariant is this change's own requirement, and the gap is in how the spec places it.
Three of the listed callers issue their own write before the close method runs: the "Discharged:" comment, the undispatch comment, and the lifecycle labels. A guard inside `edit_issue_state` / `close_issue` refuses the close, but those writes have already landed on a parent with open children. For the tracker case that leaves an open issue labelled done. Specify that each listed caller reads native children before its first write, or that the transports expose one guard method for callers to call first. Specify too that the REST `close_issue` reads before its comment. Add a Test Plan case for a comment-then-close caller on a parent.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-17T14:51:14+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · The collected close-out PR path the spec says is gone still writes `Closes` lines today

check: codebase
target: spec
evidence: spec §Design › Integration bullet 4 ("No collected archive PR path: S4's `triage/batch_closeout.py` uses in-process placement close-out"); packages/fr/src/fr/triage/batch_closeout.py:352-357 (plan_lines "Closes {ref} when the PR merges"), :367-369 (closes_from_body), :381-398 (pr_body writes `Closes {ref}`), :593 (pr_body used); packages/fr/src/fr/commands/triage_batch_cmd.py:2308 (plan_lines); git log of batch_closeout.py: added by acbe507fd/aeb07240e (2026-12-08), not by #2080
scope: The spec decides that this writer is out of the rule. If that assumption is wrong, R16 has a hole.
On the current tree the collected close-out still opens a housekeeping PR. That PR carries one `Closes` line per passed-gate issue, and its plan and body readers parse those lines. The in-process close-out is quiet-only. Original R16 named this writer and its trust rule. The new spec drops it on the strength of an unverified future state of S4 (#2080). Either list `batch_closeout.plan_lines`/`pr_body`/`closes_from_body` among the writers that receive the open-children decision, or make "S4 removed the collected PR path" an explicit check in the Integration recheck. If that check fails, apply the rule to these writers.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-17T14:51:14+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The close guard's behaviour on unsupported forges (GitLab, Gitea) is unstated and conflicts with "unknown cannot authorize closure"

check: consistency
target: spec
evidence: spec R16 ("For any issue with open children, refuse direct closure … Unknown native state cannot authorize closure"); R14 ("Unsupported forges … report unchecked links, not failure"); §Design › Integration bullet 4 ("both GitHub close methods"); packages/fr/src/fr/real_glabclient.py:297, packages/fr/src/fr/real_teaclient.py:216 (close paths); packages/fr/src/fr/ghclient.py:645 (_unsupported)
scope: The rule's reach on every forge is this change's decision. I am unsure of the intended answer, so I tagged it in.
R16 covers "any issue", and on a forge without native relationships the state is never known. A literal reading refuses every close on GitLab and Gitea: debt, tracker, undispatch and discharge. The Design guards only the GitHub methods, which leaves a parent with `Part of` children unprotected there. State the rule for unsupported forges explicitly. Either the guard does not apply and the gap is reported (mirroring R14's "unchecked"), or it reads `Part of` references. Add the chosen behaviour to the `epic-close-invariant` Test Plan item.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-17T14:51:14+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · deliver's forbidden-reference check returns early when the matrix cites no issue, so a parent keyword would go unchecked

check: codebase
target: spec
evidence: spec §Design › Integration bullet 4 ("Pass the decision to … `run/deliver.py`'s required and forbidden references … preserve other holds"); R16 ("reject closing keywords in a live PR at deliver"); packages/fr/src/fr/run/deliver.py:494-518 (refuse_premature_closes returns when `not any(row.issues …) and not narrowings`, and takes its identity from the matrix via resolve_identity); :398 (its only call)
scope: The keyword rejection is a requirement of this change, and the obvious integration point silently skips it.
If the open-children decision is threaded in as another hold through `premature_closes`, every repo or run whose acceptance matrix cites no issue skips it entirely. #1195 closing #1189 is exactly a PR whose keyword is unrelated to any matrix row. Specify that the parent check reads every closing reference in the live body (`closing_refs(as_github=True)` normalised against the origin identity). It must run independently of the matrix gate, under full and minimal bodies and under every placement whose PR reaches the forge.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-17T14:51:14+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The new relationship reads must also be classified in the preview guard

check: codebase
target: spec
evidence: spec §Design › Integration bullet 1 ("Register the attach write in the stealth guard, preview guard and forge-write tripwire"); packages/fr/src/fr/archive_preview.py:23-25 ("Every `GhClient` method is in exactly one set (a test pins it)"), READS :25, WRITES :76; tests/unit/test_archive_dry_run.py:50-51
scope: The new port methods are added by this change. The omission is small but real.
`PreviewForge` records any method in neither set as REFUSED, and the pinned test fails on an unclassified `GhClient` method. The archive dry run also passes through the close paths that will now read children. Say that the child-listing and parent-lookup reads go into `archive_preview.READS` beside the attach write going into `WRITES`.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-17T14:51:14+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · Verification claims epics.sh "exercises a fixture forge", but today it reaches no forge, and the walk's content is unspecified

check: consistency
target: spec
evidence: spec §Verification ("The installed candidate scenario `tests/scenarios/epics.sh` exercises a fixture forge"); tests/scenarios/epics.sh:1-8 ("offline halves … Nothing reaches a forge"); fr/features/2026-12/epic-forge-2082/acceptance.yaml (all three rows `verify: candidate`, `scenario: tests/scenarios/epics.sh`); existing fake-gh pattern tests/scenarios/_placement_walk.sh:15-29, tests/scenarios/fixtures/*/bin/gh
scope: The candidate walk is this run's own verification, and nothing in the spec says it must be built.
All three rows are verified by a candidate walk of epics.sh, but the scenario has no fake `gh` today. The Design's "Coordinate … `tests/scenarios/epics.sh`" does not say it gains one. The Test Plan lists behaviours per row without saying which belong to unit tests and which the installed walk must show. Say that epics.sh gains a fake-forge fixture (sub-issue add, list and parent reads, and issue create, edit and close logging). Name the steps it walks for each row: publish twice, drift refusal, keyword refusal on the parent, last-child close leaving the parent open.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-17T14:51:14+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · Design shape draws one "persist IDs" step after all creates; the Design persists before dependent writes

check: consistency
target: spec
evidence: spec §Design shape ("create missing issues → persist IDs → reconcile links"); §Design › Integration bullet 3 ("Create the parent first then children … Persist acknowledged numbers before dependent writes"; "On unsupported forges ensure an explicit parent line"); packages/fr/src/fr/epic/root.py:252 (commit_epic: one pushed commit per call)
scope: The picture and the text describe this change differently. I am unsure whether a per-issue persist is intended, so I tagged it in.
On unsupported forges a child's body carries `Part of <parent>`, which is a write that depends on the parent's number. The text therefore implies persisting the parent before the children are created, while the shape persists once after all creates. Under quiet each persist is a pushed `commit_epic` commit, so the granularity also decides how many commits a publish makes. State whether there is one persist after all creates (with marker recovery covering the gap) or a persist after the parent. Make the shape match.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-17T14:51:14+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · "Coordination is explicit" is an integration precondition with no observable test

check: consistency
target: spec
evidence: spec §Design › "Integration after S4 lands and coordination is explicit" ("Never edit an S4-owned file before both conditions hold"); spec-journal discovery `s4-boundary`
scope: This is the gate on most of this change's work. I am unsure the operator wants it pinned in the spec, so I tagged it in.
An executor can check "S4 landed" (#2080 merged) and the path union. It cannot evaluate "coordination is explicit": the spec does not say who gives it or where it is recorded. It also does not say what the run does while the condition is unmet (stop the run, or hold at a named step). Name the evidence, for example #2080 merged plus an operator `decision` entry in this spec journal. Also name the stop behaviour, so the plan's phase gate is checkable.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-17T14:51:14+00:00 state=open review_scope=out -->
### s11 · finding [open] (reviewer: out of scope) · GithubTracker.link_parent still says GitHub has no native parent link

check: codebase
target: spec
evidence: packages/fr/src/fr/tracker/github.py:133-143 (link_parent raises NotImplementedError: "GitHub has no native parent link")
scope: This is pre-existing and adjacent. The spec does not use the tracker's link_parent.
Once this change ships native attach on both GitHub transports, the docstring and refusal are no longer true. A follow-up could implement link_parent over the new port (#1657's non-epic splits are the natural consumer), or at least correct the message.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-17T14:51:14+00:00 -->
### spec-review · review · independent spec review: 11 findings

verified:
- packages/fr/src/fr/epic/model.py:74 — `Epic` (issue, decisions, sub_features, open_questions, sections)
- packages/fr/src/fr/epic/model.py:21-28 — SECTIONS include Brief, Open questions, Non-goals
- packages/fr/src/fr/epic/model.py:47-61 — Decision(id, text), SubFeature(id, issue, needs)
- packages/fr/src/fr/epic/model.py:281 — `brief_first_paragraph`
- packages/fr/src/fr/epic/root.py:252 — `commit_epic(repo_root, build, message, *, retry)`, locked, CAS push, rebuilds on retry
- packages/fr/src/fr/epic/root.py:62-85 — `home` refuses under repo (epic is a branch file there)
- packages/fr/src/fr/commands/epic_cmd.py:1-7 — render/publish not yet registered; arrive with this plan
- packages/fr/src/fr/commands/epic_cmd.py:47-49,116-145 — `check [slug] --offline`, every live epic without a slug
- packages/fr/src/fr/commands/epic_cmd.py:55-59 — `_make_gh_client` → packages/fr/src/fr/hostclient.py:326 `client_for`
- packages/fr/src/fr/settings/__init__.py:160 — `require_forge(repo_root, *kinds)`
- packages/fr/src/fr/ghclient.py:258,497,645 — GhClient.close_issue, closing_ref, `_unsupported`
- packages/fr/src/fr/real_ghclient.py:287-299,325,710 — GraphQL edit_issue_state, close_issue, closing_ref
- packages/fr/src/fr/real_ghrestclient.py:1323-1325 — REST close_issue
- packages/fr/src/fr/real_glabclient.py:297, packages/fr/src/fr/real_teaclient.py:216 — GitLab/Gitea clients exist
- packages/fr/src/fr/placement/forge_guard.py:24 — stealth guard WRITE_METHODS
- packages/fr/src/fr/archive_preview.py:25,76 — preview guard READS/WRITES
- tests/unit/test_tripwire_forge_writes.py:25 — forge-write tripwire
- packages/fr/src/fr/gh.py:371 — gh.py close_issue path
- packages/fr/src/fr/apply.py:81; packages/fr/src/fr/tracker/github.py:130; packages/fr/src/fr/commands/debt_cmd.py:217-219; packages/fr/src/fr/commands/journal_cmd.py:965; packages/fr/src/fr/commands/undispatch_cmd.py:129; packages/fr/src/fr/gatebackfill/apply.py:119; packages/fr/src/fr/gatebackfill/close.py:413 — every close call site the Design lists
- packages/fr/src/fr/triage/intake.py:61; packages/fr/src/fr/triage/claims.py:46,176 — intake author trust rule
- packages/fr/src/fr/triage/batch_dispatch.py:240-293,818 — brief closing lines from `closing_ref`
- packages/fr/src/fr/commands/journal_cmd.py:906 — generated `Closes` instruction
- packages/fr/src/fr/record/pr_body.py:316,564,780 — `closing_refs`, `held_issues`, owed render with held map
- packages/fr/src/fr/run/deliver.py:420,494 — required (`refuse_unclosed_owed`) and forbidden (`refuse_premature_closes`) references
- packages/fr/src/fr/commands/run_cmd.py:1289,1311 — `fr run start --issue`
- packages/fr/src/fr/commands/triage_batch_cmd.py:727,779 — batch create/edit
- tests/scenarios/epics.sh, tests/scenarios/epics-quiet.sh, docs/epics.md:132, docs/reference/cli.md:263 — exist
- fr/features/2026-11/epics-kind-and-verbs/acceptance.yaml:52,67,80,107 — rows epic-issue-index, epic-sub-issues, epic-close-invariant, epic-forge-live
- fr/features/2026-12/epic-forge-2082/acceptance.yaml — amendments for the three rows, verify candidate, not claiming completion
- decisions `drift`, `quiet`, `verification` — honoured by R13 + Design (bounded diff, no force), R12, and §Verification (strategy candidate, gate developer) respectively
- spec headings — `## Test Plan` exact; no rollout/after-merge prose outside Test Plan/Verification

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-17T14:51:14+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · Verify absence, unsupported reads and interrupted publication are distinct.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-17T14:51:14+00:00 lens=security step=spec-review -->
### lens-security-1 · lens · Review marker injection, author trust, recovery adoption and forge guards.

<!-- fr:journal kind=decision scope=spec id=phase-split-epic-forge-p1 created=2026-12-17T14:51:14+00:00 -->
### phase-split-epic-forge-p1 · decision · risk-first: isolate bounded index, recoverable ID changes and parent decisions before shared S4 callers.

<!-- fr:journal kind=decision scope=spec id=phase-split-epic-forge-p2 created=2026-12-17T14:51:14+00:00 -->
### phase-split-epic-forge-p2 · decision · tier: native operations and guarded quiet commits require hard integration after S4 coordination.

<!-- fr:journal kind=decision scope=spec id=phase-split-epic-forge-p3 created=2026-12-17T14:51:14+00:00 -->
### phase-split-epic-forge-p3 · decision · review-size: separate closure and admission across existing command, tracker, batch and PR paths from publishing.

<!-- fr:journal kind=decision scope=spec id=tier-epic-forge-p3 created=2026-12-17T14:51:14+00:00 -->
### tier-epic-forge-p3 · decision · Cross-cutting closure and admission gates must agree for real and generated PRs and direct callers.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-17T14:51:14+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Branch-safety and clean-epic checks run "before saving numbers", after issues are already created

Require clean committed or fetched source and non-default attached product branch before first mutation.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-17T14:51:14+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: "Absent block allowed for first publication only" is undefined for a retry after a partial publish

Only a wholly absent block can be initialized, including interrupted first publication; observed disappearance stops the operation.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-17T14:51:14+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: A transport-level close guard fires after callers have already commented on or relabelled the parent

Check before caller comments and labels as well as native closure; test absence of side effects.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-17T14:51:14+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: The collected close-out PR path the spec says is gone still writes `Closes` lines today

Require a landed-tree check for surviving writers and readers. The reviewed S4 head removes the collected path; never restore it.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-17T14:51:14+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The close guard's behaviour on unsupported forges (GitLab, Gitea) is unstated and conflicts with "unknown cannot authorize closure"

Explicitly unsupported native reads report unchecked, unlike failed supported reads; plain text is not native evidence.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-17T14:51:14+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: deliver's forbidden-reference check returns early when the matrix cites no issue, so a parent keyword would go unchecked

Guard all live keywords independently of the matrix and narrowing early returns.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-17T14:51:14+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The new relationship reads must also be classified in the preview guard

Classify both reads in READS and attach in WRITES.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-17T14:51:14+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: Verification claims epics.sh "exercises a fixture forge", but today it reaches no forge, and the walk's content is unspecified

Require extension of the offline scenario and enumerate installed forge assertions.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-17T14:51:14+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: Design shape draws one "persist IDs" step after all creates; the Design persists before dependent writes

Diagram and prose now persist each ID before the next dependent write.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-17T14:51:14+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: "Coordination is explicit" is an integration precondition with no observable test

Stop before phase two until merged and separate operator coordination recorded.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-17T14:51:14+00:00 state=open resolves=s11 out_of_scope=true -->
### s11-resolved · finding [out-of-scope] · resolves s11: GithubTracker.link_parent still says GitHub has no native parent link

Existing tracker method is not the GhClient relationship port; changing the tracker contract is outside plan 2, adjacent to #1657.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-17T14:51:24+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  epic-publication-recovery: developer
row_kinds:
  epic-publication-recovery: candidate
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=private-p2-coordination created=2026-12-17T17:43:55+00:00 -->
### private-p2-coordination · decision · Private P2 clearance: disjoint transport work only

t4d coordinated after #2080 merged at e0413fc79e9d; product prepared at 4b98f2a29a14. Main through 2fef9bec8c82 changes 31 paths; no transport overlap. Reserve the #2054 queue, git, placement, fold, CI, tests and shared pages including fr-wave-driver. #2093 owns all cli.md, debt_cmd, archive_followups, debt and CI quiet-read tests. No generation or command changes, extra paths require clearance. No publication or external writes.

<!-- fr:journal kind=decision scope=spec id=phase-split-epic-forge-p3-1 created=2026-12-17T17:44:00+00:00 -->
### phase-split-epic-forge-p3-1 · decision · tier: preserve the guarded placement and publication integration as its own hard phase until required CLI generation is clear.

<!-- fr:journal kind=decision scope=spec id=phase-split-epic-forge-p4 created=2026-12-17T17:44:05+00:00 -->
### phase-split-epic-forge-p4 · decision · tier: keep the original hard admission and closure gate review separate after publication because it touches all direct and keyword paths.

<!-- fr:journal kind=decision scope=spec id=phase-split-epic-forge-p3-2 created=2026-12-17T17:44:53+00:00 -->
### phase-split-epic-forge-p3-2 · decision · review-size: retain original phase 3 for closure and admission; no phase split on the coordination hold.

Supersedes the proposed phase 3/4 split (no fourth phase). t4d explicitly cleared only P2.T1 and its captures in tests/fixtures/github_rest. Keep T2 in phase 2 unchanged and unticked; no generation, shared stamps or delivery. Stop with an incomplete phase.

<!-- fr:journal kind=decision scope=spec id=private-p2-t2-clearance created=2026-12-17T18:10:35+00:00 -->
### private-p2-t2-clearance · decision · Resume only P2.T2 and formal P2 review on private #2093 base

t4d cleared the prior publication inventory including normal CLI reference generation after ab0596442f68, merged privately as 53567bb0008d. Preserve the hand-owned debt issue note. T1 recheck: 295 passed, one APFS skip. All #2054 reservations, P3 and publication holds remain. The pinned release change to 10.0.0rc1 in this worktree was explicitly confirmed.

<!-- fr:journal kind=finding scope=spec id=s11-resolved-2 created=2026-12-18T10:47:59+00:00 state=fixed resolves=s11 -->
### s11-resolved-2 · finding [fixed] · resolves s11: GithubTracker.link_parent still says GitHub has no native parent link

f28f18f808 distinguishes the unsupported tracker operation from native GitHub sub-issues in the refusal, protocol and matching test docstring. GithubTracker.link_parent still raises NotImplementedError. All 36 tests in tests/unit/test_tracker.py passed.

<!-- fr:journal kind=finding scope=spec id=s11-resolved-3 created=2026-12-18T11:31:38+00:00 state=fixed resolves=s11 answered_by=operator -->
### s11-resolved-3 · finding [fixed] · resolves s11: GithubTracker.link_parent still says GitHub has no native parent link

Operator approved including s11 in #2082: f28f18f808 distinguishes the unsupported tracker operation from native GitHub sub-issues in the refusal, protocol and test wording; unchanged NotImplementedError, 36 tracker tests passed.
